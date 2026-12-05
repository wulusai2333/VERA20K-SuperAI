# -*- coding: utf-8 -*-
"""Case-driven map builder: assemble a ``.yrm`` from a case's ``expect.toml``.

There is no default case and no hard-coded theater, size or player count: every
number comes from the case.  This module is the one generator the skill has;
``map_edit.py build`` is a thin command over it (no second terrain pipeline).

    python build_map.py build --case cases/<name> --out <path>
    python build_map.py verify --src <map> --case cases/<name>
    python build_map.py --selftest --case cases/<name>

``build`` requires an explicit ``--out``: a case's ``build.out`` points at a
tracked map, so falling back to it would overwrite ``maps/*.yrm`` by accident.

Exit codes: 0 success, 1 assertion failure, 2 usage/IO failure.
"""
from __future__ import annotations

import argparse
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import map_codec as mc  # noqa: E402
import assert_map  # noqa: E402

vm = mc.vm

#: Retail rules baseline used by the optional rule gate.  The INI skill keeps it.
RULESMD = os.path.join(mc.REPO_ROOT, ".dsh", "skills", "ra2-yr-vera20k-ini",
                       "data", "retail", "rulesmd.ini")


# --------------------------------------------------------------------- paths
def repo_path(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(mc.REPO_ROOT, path)


def case_path(name: str) -> str:
    """Resolve a case directory, a path to ``expect.toml``, or a bare name.

    A bare name is looked up next to this skill (``cases/<name>``) first, then
    from the repository root, so both ``--case cases/x`` and
    ``--case <repo>/cases/x`` work from any working directory.
    """
    candidates = [name, repo_path(name),
                  os.path.join(HERE, "..", "cases", name),
                  os.path.join(HERE, "..", "cases", os.path.basename(name))]
    for candidate in candidates:
        path = os.path.abspath(candidate)
        if os.path.isdir(path):
            path = os.path.join(path, "expect.toml")
        if os.path.isfile(path):
            return path
    raise SystemExit("case not found: %s (tried %s)"
                     % (name, ", ".join(os.path.abspath(c) for c in candidates)))


def load_case(name: str):
    """``(build, expect)`` tables from a case's ``expect.toml``."""
    path = case_path(name)
    try:
        with open(path, "rb") as handle:
            case = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SystemExit("cannot read case %s: %s" % (path, exc))
    if "build" not in case:
        raise SystemExit("%s: missing [build] table" % path)
    build = case["build"]
    expect = case.get("expect", {})
    build["_path"] = path
    build["_dir"] = os.path.dirname(path)
    return build, expect


# -------------------------------------------------------------------- layout
def layout_cells(origin, layout, spacing: int):
    """``groups`` blocks of ``cols`` x ``rows`` starts, column-first.

    Coordinates are the diamond's own screen axes: ``h = x - y`` runs
    screen-right, ``u = x + y`` screen-down, so the block layout is a plain
    rectangle there.  Columns are the outer loop: one column's seats are
    contiguous, which keeps a team's seats contiguous when the lobby deals
    teams in seat order.
    """
    groups, cols, rows = layout["groups"], layout["cols"], layout["rows"]
    gap = layout["group_gap"]
    period = (cols - 1) * spacing + gap
    h0, u0 = origin
    cells = []
    for group in range(groups):
        for column in range(cols):
            for row in range(rows):
                h = h0 + group * period + column * spacing
                u = u0 + row * spacing
                cells.append(((u + h) // 2, (u - h) // 2))
    return cells


def choose_layout(bounds, layout):
    """Search an origin whose whole grid can deploy; then try tighter spacings.

    A start is where the MCV lands and a 4x4 construction yard must fit from
    ``cell - (1, 1)``; a start outside that diamond leaves the computer house
    without a yard.  Candidates are visited from the centred ideal outwards so
    the grid stays symmetric when the playfield allows it.
    """
    groups, cols, rows = layout["groups"], layout["cols"], layout["rows"]
    gap = layout["group_gap"]
    spacings = [layout["dx"]] + [value for value in layout.get("spacings", [])
                                 if value != layout["dx"]]

    cells = mc.playfield_cells(bounds)
    us = [x + y for x, y in cells]
    hs = [x - y for x, y in cells]
    u_min, u_max = min(us), max(us)
    h_min, h_max = min(hs), max(hs)

    tried = {}
    for spacing in spacings:
        period = (cols - 1) * spacing + gap
        span_h = (groups - 1) * period + (cols - 1) * spacing
        span_u = (rows - 1) * spacing
        ideal_h = -(span_h // 2)
        ideal_u = int(round((u_min + u_max) / 2.0 - span_u / 2.0))
        candidates = []
        for h0 in range(h_min, h_max - span_h + 1, 2):
            for u0 in range(u_min, u_max - span_u + 1, 2):
                if (h0 - u0) % 2:
                    continue
                candidates.append((abs(h0 - ideal_h) + abs(u0 - ideal_u), h0, u0))
        candidates.sort()
        for _score, h0, u0 in candidates:
            cells_out = layout_cells((h0, u0), layout, spacing)
            if all(vm.starts_deployable(bounds, cell) for cell in cells_out):
                tried[spacing] = [h0, u0]
                return cells_out, spacing, (h0, u0), tried
        tried[spacing] = None
    raise SystemExit("no origin holds %d starts in this playfield (tried %s)"
                     % (groups * cols * rows, sorted(tried)))


def barrier_positions(origin, layout, spacing: int):
    """The ``h`` of the middle of each inter-group gap (one per seam)."""
    groups, cols, gap = layout["groups"], layout["cols"], layout["group_gap"]
    period = (cols - 1) * spacing + gap
    h0 = origin[0]
    return [h0 + group * period + (cols - 1) * spacing
            + ((period - (cols - 1) * spacing) // 2)
            for group in range(groups - 1)]


def barrier_cells(bounds, seam_h: int):
    """One 4-connected staircase from the bottom of the diamond to the top.

    Alternating ``seam_h`` / ``seam_h + 1`` by ``u`` parity makes consecutive
    cells share an edge (``(h+1, u+1)`` is ``(x+1, y)``), so the wall has no
    diagonal gap an 8-neighbour walk could slip through.  It must cover the
    playfield's whole ``u`` span, or ground can walk around its end.
    """
    cells = mc.playfield_cells(bounds)
    us = [x + y for x, y in cells]
    cells_out = []
    for u in range(min(us) - 4, max(us) + 5):
        h = seam_h if (seam_h - u) % 2 == 0 else seam_h + 1
        cell = ((u + h) // 2, (u - h) // 2)
        if vm.in_playfield(bounds, *cell):
            cells_out.append(cell)
    return cells_out


# -------------------------------------------------------------------- build
def _rows(table_or_list):
    """INI rows from a case table: ``{key: value}`` -> ``key=value`` rows."""
    if isinstance(table_or_list, dict):
        return ["%s=%s" % (key, value) for key, value in table_or_list.items()]
    return [str(item) for item in table_or_list]


def build_text(build, expect=None, rules_path=None):
    """Assemble the whole map in memory and assert it before anyone writes."""
    size = tuple(build["size"])
    local = tuple(build["local_size"])
    players = int(build["players"])
    bounds = mc.bounds_for(size, local)
    header = build.get("header", {})

    terrain = build["terrain"]
    theater = terrain["theater"]
    tile, sub, z = int(terrain["tile"]), int(terrain["sub"]), int(terrain["z"])
    source = mc.read_map(repo_path(build["source_map"]))
    records = mc.terrain_records(source, bounds, tile, sub, z)
    expected_cells = {(x, y) for x, y in mc.playfield_cells(bounds)}
    got = {(record[0], record[1]) for record in records}
    if got != expected_cells:
        raise SystemExit("terrain does not match the playfield: %d missing, "
                         "%d outside (donor %s)"
                         % (len(expected_cells - got), len(got - expected_cells),
                            build["source_map"]))

    points, spacing, origin, tried = choose_layout(bounds, build["layout"])
    if len(set(points)) != len(points):
        raise SystemExit("layout produced duplicate starts")
    if not all(vm.in_playfield(bounds, x, y) for x, y in points):
        raise SystemExit("a start sits outside the playfield")

    barrier = build.get("barriers", {})
    objects = []
    seams = []
    if barrier.get("count"):
        seams = barrier_positions(origin, build["layout"], spacing)
        if len(seams) != int(barrier["count"]):
            raise SystemExit("%d seams for %d barriers"
                             % (len(seams), barrier["count"]))
        for seam in seams:
            for cell in barrier_cells(bounds, seam):
                objects.append((cell[0], cell[1], barrier["object"]))
        if len({(x, y) for x, y, _name in objects}) != len(objects):
            raise SystemExit("barrier cells overlap between seams")
        if {(x, y) for x, y, _name in objects} & set(points):
            raise SystemExit("a barrier cell sits on a start")

    basic_rows = _rows(build.get("basic", {}))
    modes = str(build.get("game_modes", "")).strip()
    if modes and not any(row.lower().startswith("gamemode=") for row in basic_rows):
        basic_rows.append("GameMode=%s" % modes)
    sections = [
        ("Basic", basic_rows),
        ("Map", ["Theater=%s" % theater,
                 "Size=%d,%d,%d,%d" % size,
                 "LocalSize=%d,%d,%d,%d" % local]),
    ]
    if build.get("lighting"):
        sections.append(("Lighting", ["%s=%s" % (key, value)
                                      for key, value in build["lighting"].items()]))
    sections.append(("Header", mc.header_rows(points,
                                              header.get("width"),
                                              header.get("height"))))
    sections.append(("Waypoints", ["%d=%d" % (index, vm.pack_cell(x, y))
                                   for index, (x, y) in enumerate(points)]))
    sections.append(("IsoMapPack5", mc.iso_map_pack_rows(records)))
    sections.append(("Terrain", ["%d=%s" % (vm.pack_cell(x, y), name)
                                 for x, y, name in objects]))
    text = mc.compose(sections)

    triggers = build.get("triggers", {})
    if triggers.get("reveal") or triggers.get("hunt"):
        text = vm.add_triggers(text, vm.trigger_block(
            players,
            reveal=bool(triggers.get("reveal", False)),
            hunt=bool(triggers.get("hunt", False)),
            hunt_per_house=bool(triggers.get("hunt_per_house", False)),
            hunt_interval=int(triggers.get("hunt_interval", 60)),
            hunt_stagger=int(triggers.get("hunt_stagger", 0)),
            newline=mc.NEWLINE,
        ))

    extras = []
    economy = build.get("economy", {})
    for building in economy.get("buildings", []):
        extras.append((building, _rows(economy.get("keys", {}))))
    for name in economy.get("immortal", []):
        extras.append((name, _rows(economy.get("immortal_keys", {"Immune": "yes"}))))

    report = {
        "theater": theater, "tile": tile, "sub": sub, "z": z,
        "terrain_cells": len(records), "players": players,
        "spacing": spacing,
        "spacing_fallbacks": {str(k): v for k, v in tried.items()},
        "origin": list(origin), "seams": seams,
        "barrier_cells": len(objects), "points": points, "objects": objects,
    }

    gate = build.get("rules_gate", {})
    if gate.get("enabled"):
        try:
            import rules_gate
        except ImportError:
            rules_gate = None
        if rules_gate is None:
            report["rules_gate"] = {"skipped": "rules_gate.py not available"}
        else:
            gate_sections, gate_report = rules_gate.build_sections(
                rules_path or RULESMD,
                whitelist=gate.get("whitelist"),
                keep=gate.get("keep"),
                aliases=gate.get("aliases"),
            )
            extras.extend(gate_sections)
            report["rules_gate"] = gate_report

    if extras:
        text = mc.append_sections(text, extras)

    passed, problems, notes = assert_map.check_case(text, build, expect or {},
                                                   report)
    report["checks_passed"] = passed
    report["notes"] = notes
    return text, report, problems


# ------------------------------------------------------------------- output
def print_report(report, problems):
    print("theater/tile : %s tile=%d sub=%d z=%d" %
          (report["theater"], report["tile"], report["sub"], report["z"]))
    print("terrain      : %d cells" % report["terrain_cells"])
    print("starts       : %d, spacing %d, origin h,u=%s, fallbacks tried %s"
          % (report["players"], report["spacing"], report["origin"],
             report["spacing_fallbacks"]))
    if report["seams"]:
        print("barriers     : %d seam(s) %s, %d cells"
              % (len(report["seams"]), report["seams"], report["barrier_cells"]))
    gate = report.get("rules_gate", {})
    if "disabled" in gate:
        print("rules gate   : %d units disabled (whitelist %s)"
              % (len(gate["disabled"]), ",".join(gate["whitelist"])))
    elif gate:
        print("rules gate   : %s" % gate)
    print("checks       : %d passed, %d failed"
          % (len(report.get("checks_passed", [])), len(problems)))
    for problem in problems:
        print("FAIL %s" % problem)


def cmd_build(args):
    if not args.out:
        # The case's build.out names a tracked map (maps/*.yrm); writing it as
        # an implicit default is how a test build overwrote the real map.
        print("build: case 的 build.out 指向仓库内地图，必须显式 --out（"
              "如 --out build/<name>.yrm）", file=sys.stderr)
        return 2
    build, expect = load_case(args.case)
    text, report, problems = build_text(build, expect, rules_path=args.rules)
    print_report(report, problems)
    if problems:
        raise SystemExit("build assertions failed: %s" % "; ".join(problems[:4]))
    out = repo_path(args.out)
    mc.write_map(out, text)
    print("written %s (%d bytes)" % (out, len(text)))
    return 0


def cmd_verify(args):
    build, expect = load_case(args.case)
    src = repo_path(args.src)
    text = mc.read_map(src)
    passed, problems, notes = assert_map.check_case(text, build, expect)
    for label in passed:
        print("PASS %s" % label)
    for note in notes:
        print("NOTE %s" % note)
    for problem in problems:
        print("FAIL %s" % problem)
    if problems:
        raise SystemExit("verify failed: %d assertion(s)" % len(problems))
    print("verified %s: %d case assertions" % (src, len(passed)))
    return 0


def cmd_selftest(args):
    if not args.case:
        raise SystemExit("--selftest needs --case (there is no default case)")
    build, expect = load_case(args.case)
    text, report, problems = build_text(build, expect, rules_path=args.rules)
    if problems:
        raise SystemExit("selftest build failed: %s" % problems[0])
    if "[IsoMapPack5]" not in text:
        raise SystemExit("selftest: map text has no terrain")
    print("selftest PASS: %d starts, %d terrain cells, %d checks"
          % (report["players"], report["terrain_cells"],
             len(report["checks_passed"])))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", default=None,
                        help="rulesmd.ini the optional rule gate reads")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--case", default=None,
                        help="case directory or expect.toml (no default)")
    sub = parser.add_subparsers(dest="command")

    build = sub.add_parser("build", help="assemble and assert a case map")
    build.add_argument("--case", default=argparse.SUPPRESS)
    build.add_argument("--out", default=None,
                       help="output map (required: the case's build.out points "
                            "at a tracked map)")
    build.set_defaults(func=cmd_build)

    verify = sub.add_parser("verify", help="assert an existing map against a case")
    verify.add_argument("--src", required=True)
    verify.add_argument("--case", default=argparse.SUPPRESS)
    verify.set_defaults(func=cmd_verify)

    args = parser.parse_args(argv)
    if args.selftest:
        return cmd_selftest(args)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    if not args.case:
        parser.error("--case is required (there is no default case)")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
