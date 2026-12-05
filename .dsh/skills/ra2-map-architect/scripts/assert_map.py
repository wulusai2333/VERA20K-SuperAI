# -*- coding: utf-8 -*-
"""Assert a ``.yrm`` map: generic legality first, optional case expectations.

Two layers, deliberately separate:

* **generic** (``check_generic``, no arguments beyond the map text) — things a
  map of any theatre/size/player count must get right to load and play: header
  numbers parse, starts are unique and stand on deployable playfield cells, the
  terrain diamond exists, trigger rows are well formed.  It never requires a
  flat map, a specific tile, six lobby filters or "no overlay".
* **case** (``check_case`` + ``--expect``) — one case's exact contract from its
  ``expect.toml``: grid layout, barriers and ground regions, economy overrides,
  embedded unit gate, lobby filters.  Nothing here is a skill default; the
  numbers live in ``cases/<name>/``.

``--probe`` additionally asks VERA20k to load the map (through
``tools/check.py``) when ``--game-dir`` points at an installation; engine load
is not in-game verification.

    python assert_map.py --src maps/<map>.yrm
    python assert_map.py --src maps/<map>.yrm --expect cases/<name>
    python assert_map.py --src maps/<map>.yrm --probe --game-dir <游戏目录>
    python assert_map.py --selftest
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import map_codec as mc  # noqa: E402
from ini_validator.api import validate_text  # noqa: E402  (tools/ on sys.path)
from ini_validator.problems import Severity  # noqa: E402

vm = mc.vm

RULESMD = os.path.join(mc.REPO_ROOT, ".dsh", "skills", "ra2-yr-vera20k-ini",
                       "data", "retail", "rulesmd.ini")
CHECK_PY = os.path.join(mc.REPO_ROOT, "tools", "check.py")

#: Trigger-block codes owned by ``tools/ini_validator``.  This gate reports
#: them as generation-side assertions; every other code belongs to another
#: layer (geometry, [Terrain], embedded sections) and is asserted elsewhere.
TRIGGER_CODE_PREFIXES = ("map/trigger-", "map/event-", "map/action-",
                         "map/tag-", "map/orphan-")
TRIGGER_CODES = frozenset({"map/duplicate-id", "map/value-too-long"})


# ------------------------------------------------------------------ helpers
def read_waypoints(text):
    """``[(index, (x, y))]`` for every numeric ``[Waypoints]`` row."""
    rows = []
    for row in mc.section_rows(text, "Waypoints"):
        if "=" not in row:
            continue
        key, value = row.split("=", 1)
        if not key.strip().isdigit() or not value.strip().isdigit():
            continue
        rows.append((int(key.strip()), vm.unpack_cell(int(value.strip()))))
    rows.sort()
    return rows


def terrain_objects(text):
    """``[(x, y, name)]`` for every ``[Terrain]`` row."""
    objects = []
    for row in mc.section_rows(text, "Terrain"):
        if "=" not in row:
            continue
        key, value = row.split("=", 1)
        if not key.strip().isdigit():
            continue
        x, y = vm.unpack_cell(int(key.strip()))
        objects.append((x, y, value.strip()))
    return objects


def flood_fill(cells, diagonals=True):
    """Component labels for a set of open cells (8-neighbour by default)."""
    cells = set(cells)
    labels = {}
    component = 0
    steps = ([(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
              if (dx, dy) != (0, 0)] if diagonals
             else [(1, 0), (-1, 0), (0, 1), (0, -1)])
    for start in sorted(cells):
        if start in labels:
            continue
        component += 1
        stack = [start]
        labels[start] = component
        while stack:
            x, y = stack.pop()
            for dx, dy in steps:
                neighbour = (x + dx, y + dy)
                if neighbour in cells and neighbour not in labels:
                    labels[neighbour] = component
                    stack.append(neighbour)
    return labels, component


# ----------------------------------------------------------------- generic
def check_generic(text):
    """Return ``(passed, problems, notes)`` for map-legal basics only.

    ``notes`` are consistency observations that do not stop a map from loading
    (a stale lobby start marker on a legacy map); ``problems`` are fatal.
    """
    passed, problems, notes = [], [], []

    def expect(ok, label):
        (passed if ok else problems).append(label)

    try:
        size = vm.map_size(text)
        expect(size[0] > 0 and size[1] > 0, "Size is %dx%d" % size)
    except ValueError as exc:
        problems.append("[Map] Size: %s" % exc)
        return passed, problems, notes
    try:
        local = vm.local_size(text)
    except ValueError as exc:
        problems.append("[Map] LocalSize: %s" % exc)
        return passed, problems, notes
    expect(local[2] > 0 and local[3] > 0, "LocalSize is %s" % (local,))
    expect(local[0] >= 0 and local[1] >= 0
           and local[0] + local[2] <= size[0]
           and local[1] + local[3] <= size[1],
           "LocalSize %s fits inside Size %dx%d" % (local, size[0], size[1]))

    bounds = mc.bounds_for((0, 0, size[0], size[1]), local)

    waypoints = read_waypoints(text)
    expect(bool(waypoints), "has waypoints")
    indices = [index for index, _cell in waypoints]
    cells = [cell for _index, cell in waypoints]
    expect(len(set(indices)) == len(indices), "waypoint indices are unique")
    expect(len(set(cells)) == len(cells), "waypoint cells are unique")
    outside = [cell for cell in cells if not vm.in_playfield(bounds, *cell)]
    expect(not outside, "every waypoint is inside the playfield")
    undeployable = [cell for cell in cells if not vm.starts_deployable(bounds, cell)]
    expect(not undeployable,
           "every waypoint can deploy a construction yard")

    if vm.has_section(text, "Header"):
        header = mc.section_values(text, "Header")
        declared = header.get("numberstartingpoints")
        if declared is not None:
            expect(declared.isdigit() and int(declared) == len(waypoints),
                   "Header NumberStartingPoints matches [Waypoints]")
        mismatched = [index for index, (x, y) in enumerate(cells, start=1)
                      if ("waypoint%d" % index) in header
                      and header["waypoint%d" % index].strip()
                      != "%d,%d" % mc.header_cell(x, y)]
        # A stale projection only misplaces a lobby marker on legacy maps; it
        # does not stop the map from loading, so it is a note, not a failure.
        if mismatched:
            notes.append("Header Waypoint%s projection differs from [Waypoints] "
                         "(legacy/stale lobby marker; not a load error)"
                         % ", ".join(str(index) for index in mismatched))
        else:
            passed.append("Header WaypointN projection matches [Waypoints]")

    if vm.has_section(text, "Basic"):
        basic = mc.section_values(text, "Basic")
        declared = basic.get("maxplayers")
        if declared is not None and declared.isdigit():
            expect(len(cells) <= int(declared),
                   "[Basic] MaxPlayers=%s can hold %d starts"
                   % (declared, len(cells)))

    if vm.has_section(text, "IsoMapPack5"):
        records = vm.decode_terrain(text)
        record_cells = {(x, y) for x, y, _t, _s, _z, _l in records}
        expect(bool(records), "has terrain cells")
        expect(len(record_cells) == len(records), "terrain cells are unique")
        missing = [cell for cell in cells if cell not in record_cells]
        expect(not missing, "every start stands on a terrain cell")
    else:
        problems.append("missing [IsoMapPack5]")

    problems.extend(_trigger_problems(text))
    return passed, problems, notes


def _is_trigger_code(code):
    return code.startswith(TRIGGER_CODE_PREFIXES) or code in TRIGGER_CODES


def _trigger_problems(text):
    """Trigger-block problems, delegated to the shared INI validator.

    Row shapes (8 fields, 1+3*N, 1+8*N), duplicate ids, orphan tags/events/
    actions, action waypoints and the 511-byte value cap all live in
    ``tools/ini_validator``; duplicating them here is what let this gate and
    the shared gate disagree.  Only error/warning severities fail a map: a
    retail map may store a literal waypoint column, which the engine accepts
    and the validator reports as a note.
    """
    report = validate_text(text, path="<memory>", profile="map")
    problems = []
    for problem in report.problems:
        if problem.severity is Severity.NOTE or not _is_trigger_code(problem.code):
            continue
        location = ""
        if problem.section:
            location += "[%s] " % problem.section
        if problem.key:
            location += "%s: " % problem.key
        problems.append("%s%s: %s" % (location, problem.code, problem.message))
    return problems


# -------------------------------------------------------------------- case
def check_case(text, build, expect=None, report=None):
    """Generic legality plus one case's contract from ``expect.toml``."""
    expect = expect or {}
    passed, problems, notes = check_generic(text)
    if problems:
        return [], problems, notes               # do not pile case noise on a broken map

    def expect_ok(ok, label):
        (passed if ok else problems).append(label)

    players = int(build["players"])
    size = tuple(build["size"])
    local = tuple(build["local_size"])
    bounds = mc.bounds_for(size, local)
    layout = build["layout"]
    terrain = build["terrain"]
    header = build.get("header", {})
    economy = build.get("economy", {})
    barrier = build.get("barriers", {})

    expect_ok(vm.map_size(text) == (size[2], size[3]),
              "Size is %d,%d" % (size[2], size[3]))
    expect_ok(vm.local_size(text) == local, "LocalSize is %s" % (local,))
    expect_ok(mc.section_values(text, "Map").get("theater", "").lower()
              == str(terrain["theater"]).lower(),
              "Theater is %s" % terrain["theater"])

    basic = mc.section_values(text, "Basic")
    for key, value in build.get("basic", {}).items():
        expect_ok(basic.get(key.lower()) == str(value),
                  "[Basic] %s=%s" % (key, value))
    modes = {name.strip() for name in str(build.get("game_modes", "")).split(",")
             if name.strip()}
    present = {name.strip() for name in basic.get("gamemode", "").split(",")}
    for name in sorted(modes):
        expect_ok(name in present, "GameMode filter %s" % name)

    waypoints = read_waypoints(text)
    cells = [cell for _index, cell in waypoints]
    expect_ok(len(cells) == players, "waypoint count is %d" % players)
    expect_ok([index for index, _cell in waypoints] == list(range(players)),
              "waypoint keys are 0..%d" % (players - 1))

    if header:
        expect_ok(basic.get("maxplayers") in (None, str(players)),
                  "[Basic] MaxPlayers holds the case's starts")
        values = mc.section_values(text, "Header")
        if "width" in header:
            expect_ok(values.get("width") == str(header["width"]),
                      "Header Width is %s" % header["width"])
        if "height" in header:
            expect_ok(values.get("height") == str(header["height"]),
                      "Header Height is %s" % header["height"])
        mismatched = [index for index, (x, y) in enumerate(cells, start=1)
                      if values.get("waypoint%d" % index, "").strip()
                      != "%d,%d" % mc.header_cell(x, y)]
        expect_ok(not mismatched, "Header Waypoint1..%d match [Waypoints]" % players)

    # -- terrain: flat target, exact diamond, one tile
    records = vm.decode_terrain(text)
    record_cells = {(x, y) for x, y, _t, _s, _z, _l in records}
    playfield = set(mc.playfield_cells(bounds))
    expect_ok(record_cells == playfield,
              "terrain covers the playfield diamond (%d cells)" % len(playfield))
    tile, sub, z = (int(terrain["tile"]), int(terrain["sub"]),
                    int(terrain["z"]))
    wrong = [record for record in records
             if (record[2], record[3], record[4]) != (tile, sub, z)]
    expect_ok(not wrong, "every cell is tile %d/%d at height %d"
              % (tile, sub, z))
    if expect.get("flat", True):
        heights = {record[4] for record in records}
        expect_ok(heights == {z}, "max(z) - min(z) == 0 (flat)")
    expect_ok(all(cell in record_cells for cell in cells),
              "every start stands on a terrain cell")

    # -- layout: groups x columns x rows, column-first
    chosen = None
    for spacing in [layout["dx"]] + list(layout.get("spacings", [])):
        period = (layout["cols"] - 1) * spacing + layout["group_gap"]
        by_index = [(x - y, x + y) for x, y in cells]
        h0, u0 = by_index[0]
        good = True
        for index, (h, u) in enumerate(by_index):
            column, row = divmod(index, layout["rows"])
            group, in_group = divmod(column, layout["cols"])
            want_h = h0 + group * period + in_group * spacing
            want_u = u0 + row * spacing
            if (h, u) != (want_h, want_u):
                good = False
                break
        if good:
            chosen = spacing
            break
    expect_ok(chosen is not None,
              "starts form %d groups x %d columns x %d rows, column-first"
              % (layout["groups"], layout["cols"], layout["rows"]))
    if report is not None:
        expect_ok(report.get("spacing") == chosen,
                  "builder and checker agree on spacing %s" % chosen)

    # -- barriers and ground regions
    objects = terrain_objects(text)
    object_cells = {(x, y) for x, y, _name in objects}
    if barrier.get("count"):
        expect_ok(all(name.lower() == str(barrier["object"]).lower()
                      for _x, _y, name in objects),
                  "every [Terrain] object is %s" % barrier["object"])
        expect_ok(len(objects) == len(object_cells),
                  "[Terrain] cells are unique (%d)" % len(objects))
        expect_ok(object_cells <= playfield,
                  "barrier cells are inside the playfield")
        expect_ok(not (object_cells & set(cells)),
                  "no barrier sits on a start")
        barrier_labels, _count = flood_fill(object_cells, diagonals=False)
        chains = len(set(barrier_labels.values()))
        expect_ok(chains == int(barrier["count"]),
                  "%d barrier chain(s), expected %d"
                  % (chains, int(barrier["count"])))
        us = [x + y for x, y in playfield]
        spans = []
        for label in set(barrier_labels.values()):
            chain = [cell for cell, other in barrier_labels.items()
                     if other == label]
            spans.append((min(x + y for x, y in chain),
                          max(x + y for x, y in chain)))
        expect_ok(all(span[0] <= min(us) + 1 and span[1] >= max(us) - 1
                      for span in spans),
                  "each barrier spans the playfield's full u range")
        labels, region_count = flood_fill(playfield - object_cells)
        wanted = int(expect.get("regions", chains + 1))
        expect_ok(region_count == wanted,
                  "8-neighbour ground regions == %d (got %d)"
                  % (wanted, region_count))
        group_regions = []
        block = layout["cols"] * layout["rows"]
        for group in range(layout["groups"]):
            start = group * block
            region = labels.get(cells[start])
            same = all(labels.get(cells[index]) == region
                       for index in range(start, start + block))
            expect_ok(same, "group %d starts share one ground region" % (group + 1))
            group_regions.append(region)
        expect_ok(len(set(group_regions)) == layout["groups"],
                  "the %d groups sit in different ground regions"
                  % layout["groups"])

    # -- no ore/overlay when the case says so
    if expect.get("no_overlay", False):
        leftovers = [name for name in ("OverlayPack", "OverlayDataPack")
                     if vm.has_section(text, name)]
        expect_ok(not leftovers, "no ore/overlay sections%s"
                  % ("" if not leftovers else " (found %s)" % ", ".join(leftovers)))

    # -- economy overrides and immortal objects
    for building in economy.get("buildings", []):
        values = mc.section_values(text, building)
        for key, want in economy.get("keys", {}).items():
            expect_ok(values.get(key.lower()) == str(want),
                      "[%s] %s=%s" % (building, key, want))
    for name in economy.get("immortal", []):
        values = mc.section_values(text, name)
        for key, want in economy.get("immortal_keys", {"Immune": "yes"}).items():
            expect_ok(values.get(key.lower()) == str(want),
                      "[%s] %s=%s" % (name, key, want))

    # -- spectator triggers
    triggers = build.get("triggers", {})
    trigger_rows = mc.section_rows(text, "Triggers") if vm.has_section(
        text, "Triggers") else []
    if triggers.get("reveal"):
        expect_ok(any("RevealAll" in row for row in trigger_rows),
                  "RevealAll trigger")
    if triggers.get("hunt"):
        hunts = [row for row in trigger_rows if "AIHunt" in row]
        wanted = players - 1 if triggers.get("hunt_per_house") else 1
        expect_ok(len(hunts) == wanted, "%d AIHunt triggers" % wanted)
    if not expect.get("flat", True):
        passed.append("terrain flatness not asserted (case allows heights)")

    # -- embedded unit gate
    gate = build.get("rules_gate", {})
    if gate.get("enabled"):
        try:
            import rules_gate
        except ImportError:
            rules_gate = None
        if rules_gate is not None and os.path.exists(RULESMD):
            gate_problems = rules_gate.verify_embedded(
                text, RULESMD, whitelist=gate.get("whitelist"),
                keep=gate.get("keep", ()), aliases=gate.get("aliases", {}))
            if gate_problems:
                problems.extend(gate_problems)
            else:
                passed.append("rule gate: explicit whitelist kept, other "
                              "combat units TechLevel=-1")

    return passed, problems, notes
def repo_path(path):
    return path if os.path.isabs(path) else os.path.join(mc.REPO_ROOT, path)


def load_case(name):
    """Resolve a case directory / ``expect.toml`` / bare name (skill-relative)."""
    candidates = [name, repo_path(name),
                  os.path.join(HERE, "..", "cases", name),
                  os.path.join(HERE, "..", "cases", os.path.basename(name))]
    chosen = None
    for candidate in candidates:
        path = os.path.abspath(candidate)
        if os.path.isdir(path):
            path = os.path.join(path, "expect.toml")
        if os.path.isfile(path):
            chosen = path
            break
    if chosen is None:
        raise SystemExit("case not found: %s" % name)
    with open(chosen, "rb") as handle:
        case = tomllib.load(handle)
    if "build" not in case:
        raise SystemExit("%s: missing [build] table" % chosen)
    return case["build"], case.get("expect", {}), chosen


def probe_map(src, game_dir):
    """Load the map in VERA20k through tools/check.py; return problem strings."""
    if not game_dir:
        return ["probe: pass --game-dir (the installation root with vera20k.exe)"]
    if not os.path.isfile(CHECK_PY):
        return ["probe: %s is missing" % CHECK_PY]
    result = subprocess.run(
        [sys.executable, CHECK_PY, "--game-dir", os.path.abspath(game_dir),
         "--only-map", os.path.abspath(src)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=300)
    output = (result.stdout or "") + (result.stderr or "")
    print(output.rstrip())
    if result.returncode != 0:
        return ["probe: engine could not load %s" % os.path.basename(src)]
    return []


def cmd_selftest(_args):
    size, local = (0, 0, 36, 36), (2, 2, 32, 32)
    bounds = mc.bounds_for(size, local)
    cells = mc.playfield_cells(bounds)
    start = next(cell for cell in cells if vm.starts_deployable(bounds, cell))
    records = [[x, y, 418, 0, 4, 0] for x, y in cells]
    text = mc.compose([
        ("Basic", ["MaxPlayers=2"]),
        ("Map", ["Theater=TEMPERATE", "Size=%d,%d,%d,%d" % size,
                 "LocalSize=%d,%d,%d,%d" % local]),
        ("Header", mc.header_rows([start])),
        ("Waypoints", ["0=%d" % vm.pack_cell(*start)]),
        ("IsoMapPack5", mc.iso_map_pack_rows(records)),
    ])
    passed, problems, notes = check_generic(text)
    if problems:
        raise SystemExit("selftest: synthetic map failed generic: %s"
                         % problems[:3])
    broken = text.replace("[Waypoints]", "[Waypoints]\n1=%d" % 999999)
    _passed, broken_problems, _notes = check_generic(broken)
    if not broken_problems:
        raise SystemExit("selftest: out-of-playfield start not detected")

    # Trigger rows are owned by tools/ini_validator now; pin the codes this
    # gate surfaces and prove a legal block is not rejected.  Section names are
    # capitalised in real maps but the parser is case-insensitive, so a
    # lowercase block must be checked the same way.
    multi = mc.compose([
        ("Waypoints", ["0=0"]),
        ("Triggers", ["01000000=<none>,<none>,Multi,0,1,1,1,0"]),
        ("Events", ["01000000=2,13,0,1,13,0,2"]),
        ("Actions", ["01000000=2,16,0,0,0,0,0,0,0,14,0,1,0,0,0,0,A"]),
        ("Tags", ["01000001=0,Multi,01000000"]),
    ])
    found = _trigger_problems(multi)
    if found:
        raise SystemExit("selftest: valid multi event/action rows rejected: %s"
                         % found[:3])
    valid_triggers = "01000000=<none>,<none>,X,0,1,1,1,0"
    shapes = {
        "events 1+3N": "map/event-tokens",
        "triggers 8 fields": "map/trigger-fields",
        "actions 1+8N": "map/action-tokens",
        "tags 511 bytes": "map/value-too-long",
        "tags missing trigger": "map/orphan-tag",
    }
    fixtures = {
        "events 1+3N": [("Triggers", [valid_triggers]),
                        ("Events", ["01000000=2,13,0,1"])],
        "triggers 8 fields": [("Triggers",
                               ["01000000=<none>,<none>,X,0,1,1,0"])],
        "actions 1+8N": [("Triggers", [valid_triggers]),
                         ("Actions", ["01000000=1,16,0"])],
        "tags 511 bytes": [("Triggers", [valid_triggers]),
                           ("Tags", ["01000001=0,%s,01000000" % ("x" * 600)])],
        "tags missing trigger": [("Triggers", [valid_triggers]),
                                 ("Tags", ["01000001=0,Multi,01FFFFFF"])],
    }
    for label, expected in shapes.items():
        found = _trigger_problems(mc.compose(fixtures[label]))
        if not any(expected in problem for problem in found):
            raise SystemExit("selftest: %s expected %s, got %r"
                             % (label, expected, found))
    lower = _trigger_problems(mc.compose([("triggers",
                                           ["01000000=<none>,<none>,X,0,1,1"])]))
    if not any("map/trigger-fields" in problem for problem in lower):
        raise SystemExit("selftest: lowercase [triggers] must be checked too")
    print("selftest PASS: generic checks (%d, %d note(s)); broken start and "
          "shared trigger codes detected" % (len(passed), len(notes)))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", default=None)
    parser.add_argument("--expect", default=None,
                        help="case directory or expect.toml (optional)")
    parser.add_argument("--probe", action="store_true",
                        help="load the map with VERA20k through tools/check.py")
    parser.add_argument("--game-dir", default=None,
                        help="VERA20k installation root (for --probe)")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return cmd_selftest(args)
    if not args.src:
        parser.error("--src is required (or --selftest)")

    text = mc.read_map(repo_path(args.src))
    if args.expect:
        build, expect, case_file = load_case(args.expect)
        passed, problems, notes = check_case(text, build, expect)
        print("case: %s" % case_file)
    else:
        passed, problems, notes = check_generic(text)
        print("case: none (generic checks only)")
    for label in passed:
        print("PASS %s" % label)
    for note in notes:
        print("NOTE %s" % note)
    for problem in problems:
        print("FAIL %s" % problem)
    if args.probe:
        problems = problems + probe_map(repo_path(args.src), args.game_dir)
    if problems:
        raise SystemExit("assert_map: %d failure(s)" % len(problems))
    print("assert_map: %d assertions PASS" % len(passed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
