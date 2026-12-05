#!/usr/bin/env python3
"""Seed the spectator's in-playfield survival anchor into a map.

The anchor is the dedicated ``ZAIKEEP`` building (a SpySat clone, see
``build_mass_skirmish``), pre-placed as a ``Neutral`` structure and transferred
to start slot 0 by a map trigger at 0 s.  This avoids both hard failures seen
in game:

* ``[Structures]`` owned by ``Americans`` is skipped before constructor
  resolution (the runtime house does not exist at map load), while ``Neutral``
  does exist and spawns;
* an out-of-playfield entity is not counted by ``HouseTracking``/``game_alive``,
  so the anchor is always inside the playfield.

The transfer uses TAction 14 (change house of tagged objects) with the literal
target ``0x117B`` = 4475 = player-at-slot-0, so it does not depend on the
player's country name.  Action 14 changes only objects whose tag lists this
trigger, so no other ``Neutral`` object is touched.

Usage:
    python tools/add_spectator_anchor.py --all --out maps
    python tools/add_spectator_anchor.py maps/SuperAI-FlatSnow-120-Center.yrm \
        --out maps/SuperAI-FlatSnow-120-Center.yrm
    python tools/add_spectator_anchor.py --all --out maps --dry-run

A write runs only with an explicit ``--out``, including an in-place rewrite
(``--out`` naming the input is allowed: writing the anchor back into ``maps/``
is the documented re-seed step); pass ``--dry-run`` to preview.  With several
inputs ``--out`` is the destination directory.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veramap as vm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANCHOR_TYPE = "ZAIKEEP"
ANCHOR_OWNER = "Neutral"
ANCHOR_HEALTH = 600
TRIGGER_ID = "01000030"
TAG_KEY = "ZAIKEEPANCHOR"
# 0x117B: HouseType player-at selectors start; +0 is start slot 0.
PLAYER_SLOT_0 = 0x117B


def _terrain_cells(text: str) -> set[tuple[int, int]]:
    return {(x, y) for x, y, *_ in vm.decode_terrain(text)}


def choose_cell(text: str) -> tuple[int, int]:
    """A buildable-looking playfield cell away from the AI starts."""
    bounds = vm.playfield_bounds(text)
    cells = _terrain_cells(text)
    waypoints = []
    for line in vm.section_body(text, "Waypoints").splitlines():
        match = re.match(r"^\s*(\d+)\s*=\s*(\d+)\s*$", line)
        if match:
            waypoints.append((int(match.group(1)), vm.unpack_cell(int(match.group(2)))))
    if not waypoints:
        raise SystemExit("map has no waypoints")
    waypoint0 = next((cell for index, cell in waypoints if index == 0), None)
    if waypoint0 is None:
        raise SystemExit("map has no waypoint 0")
    ai_starts = [cell for index, cell in waypoints if index != 0]

    def chebyshev(a: tuple[int, int], b: tuple[int, int]) -> int:
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    candidates = [
        cell for cell in cells
        if vm.in_playfield(bounds, *cell)
        and 3 <= chebyshev(cell, waypoint0) <= 8
        and 0 <= cell[0] < 1000 and 0 <= cell[1] < 1000
    ]
    if not candidates:
        # Ice Lake's spectator start (180,27) is itself outside the diamond.
        # Take a cell from the same 2x2 bottom-left clear block as the base.
        try:
            corner = vm.deploy_cell(text, deploy=2, margin=2, rim=2)
        except ValueError:
            corner = None
        if corner is not None:
            candidates = [
                (corner[0] + i, corner[1] + j)
                for i in range(-1, 3) for j in range(-1, 3)
                if (corner[0] + i, corner[1] + j) in cells
                and vm.in_playfield(bounds, corner[0] + i, corner[1] + j)
            ]
    if not candidates:
        candidates = [
            cell for cell in cells
            if vm.in_playfield(bounds, *cell)
            and 0 <= cell[0] < 1000 and 0 <= cell[1] < 1000
        ]
    if not candidates:
        raise SystemExit("map has no playfield cell for the anchor")

    def score(cell: tuple[int, int]) -> tuple[int, int, int]:
        ai_clearance = min((chebyshev(cell, start) for start in ai_starts), default=0)
        return (ai_clearance, -chebyshev(cell, waypoint0), -cell[0] - cell[1])

    return max(candidates, key=score)


def _upsert_line(text: str, section: str, key: str, line: str) -> str:
    span = vm.section_span(text, section)
    if not span:
        if not text.endswith(("\r\n", "\n")):
            text += "\r\n"
        return text + "[%s]\r\n%s\r\n" % (section, line)
    start, end = span
    header_end = text.find("\n", start) + 1
    rows = [row for row in text[header_end:end].splitlines() if row.strip()]
    rows = [row for row in rows if not re.match(r"^\s*%s\s*=" % re.escape(key), row)]
    rows.append(line)
    return text[:header_end] + "\r\n".join(rows) + "\r\n" + text[end:]


def _remove_key(text: str, section: str, key: str) -> str:
    span = vm.section_span(text, section)
    if not span:
        return text
    start, end = span
    header_end = text.find("\n", start) + 1
    rows = [
        row for row in text[header_end:end].splitlines()
        if row.strip() and not re.match(r"^\s*%s\s*=" % re.escape(key), row)
    ]
    return text[:header_end] + "\r\n".join(rows) + ("\r\n" if rows else "") + text[end:]


def _strip_old_anchor(text: str) -> str:
    if vm.has_section(text, "Structures"):
        start, end = vm.section_span(text, "Structures")
        header_end = text.find("\n", start) + 1
        rows = [row for row in text[header_end:end].splitlines()
                if row.strip() and ANCHOR_TYPE not in row]
        text = text[:header_end] + "\r\n".join(rows) + ("\r\n" if rows else "") + text[end:]
    text = _remove_key(text, "Waypoints", "120")
    return text


def add_anchor(text: str) -> tuple[str, tuple[int, int]]:
    cell = choose_cell(text)
    text = _strip_old_anchor(text)

    # A Neutral structure exists at map load (Ice Lake's CAMACH proves it);
    # field 6 is the object's tag key.
    structure = "%s,%s,%d,%d,%d,0,%s" % (
        ANCHOR_OWNER, ANCHOR_TYPE, ANCHOR_HEALTH, cell[0], cell[1], TAG_KEY,
    )
    numbers = []
    # A map may have no [Structures] at all (the generated Desert map): the
    # first anchor creates the section, so treat it as empty instead of raising.
    body = vm.section_body(text, "Structures") if vm.has_section(text, "Structures") else ""
    for row in body.splitlines():
        match = re.match(r"^\s*(\d+)\s*=", row)
        if match and ANCHOR_TYPE not in row:
            numbers.append(int(match.group(1)))
    structure_key = max(numbers) + 1 if numbers else 0
    text = _upsert_line(text, "Structures", str(structure_key),
                        "%d=%s" % (structure_key, structure))

    text = _upsert_line(text, "Tags", TAG_KEY,
                        "%s=0,ObserverAnchor,%s" % (TAG_KEY, TRIGGER_ID))
    text = _upsert_line(
        text, "Triggers", TRIGGER_ID,
        "%s=<none>,<none>,ObserverAnchor,0,1,1,1,0" % TRIGGER_ID,
    )
    text = _upsert_line(text, "Events", TRIGGER_ID, "%s=1,13,0,0" % TRIGGER_ID)
    text = _upsert_line(
        text, "Actions", TRIGGER_ID,
        "%s=1,14,0,%d,0,0,0,0,A" % (TRIGGER_ID, PLAYER_SLOT_0),
    )
    return text, cell


def _destination(path: str, out: str, directory_mode: bool) -> str:
    """``out`` as a file (one input) or as a directory (several inputs)."""
    out = os.path.abspath(out)
    if directory_mode or os.path.isdir(out):
        return os.path.join(out, os.path.basename(path))
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps", nargs="*", help="map files")
    parser.add_argument("--all", action="store_true", help="every maps/*.yrm")
    parser.add_argument("--out", default=None,
                        help="写模式必填：单输入为输出地图（可与输入相同，即原地重写），"
                             "多输入为输出目录；只预览用 --dry-run")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    files = list(args.maps)
    if args.all:
        files.extend(sorted(glob.glob(os.path.join(ROOT, "maps", "*.yrm"))))
    if not files:
        parser.error("give map files or --all")

    # Deduplicate before resolving destinations, so --all plus an explicit
    # name does not write the same map twice.
    seen = set()
    unique = []
    for path in files:
        path = os.path.abspath(path)
        if path not in seen:
            seen.add(path)
            unique.append(path)
    files = unique

    targets = [None] * len(files)
    if not args.dry_run:
        if not args.out:
            parser.error("写模式必须显式 --out（预览用 --dry-run）")
        out_root = os.path.abspath(args.out)
        directory_mode = len(files) > 1 or args.out.endswith((os.sep, "/", "\\"))
        if len(files) > 1 and os.path.exists(out_root) \
                and not os.path.isdir(out_root):
            parser.error("多个输入时 --out 必须是目录：%s" % out_root)
        for index, path in enumerate(files):
            target = _destination(path, out_root, directory_mode)
            directory = os.path.dirname(os.path.abspath(target))
            if directory:
                os.makedirs(directory, exist_ok=True)
            targets[index] = target

    for path, target in zip(files, targets):
        text = vm.read_text(path)
        updated, cell = add_anchor(text)
        bounds = vm.playfield_bounds(updated)
        x, y = cell
        assert vm.in_playfield(bounds, x, y), (path, x, y)
        assert (x, y) in _terrain_cells(updated), (path, x, y)
        body = vm.section_body(updated, "Structures")
        assert "%s,%s,%d,%d,%d,0,%s" % (
            ANCHOR_OWNER, ANCHOR_TYPE, ANCHOR_HEALTH, x, y, TAG_KEY
        ) in body, (path, "anchor row missing")
        print(
            "%s: %s (Neutral) at (%d,%d) tag %s trigger %s target %d "
            "in_playfield=%s%s"
            % (os.path.basename(path), ANCHOR_TYPE, x, y, TAG_KEY, TRIGGER_ID,
               PLAYER_SLOT_0, vm.in_playfield(bounds, x, y),
               (" -> %s" % target) if target else " (dry-run)")
        )
        if target:
            vm.write_text(target, updated)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
