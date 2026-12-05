#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Write an explicit, team-clustered start assignment into ``SkirmishSetups.ini``.

Why this exists: the lobby's Start column defaults to **Auto**, and Auto is
``random first seat + every later seat takes the free start farthest from the
taken ones`` (``scenario_bootstrap/start_positions.rs:713-749``).  That is the
opposite of clustering, and the Quick Team Setup deals teams onto *consecutive
seats*, so a match started on Auto always cuts each team across the map.  The
engine honours an explicit ``start=N`` (waypoint index, 0-based); this script
writes those numbers so a team's seats take one wedge of the map.

    python tools/team_setup.py --teams 3 --map SuperAI-FlatTemperate-120-Center.yrm
    python tools/team_setup.py --teams 3 --dry-run

The file is the game's own (``SkirmishSetups.ini`` beside the profile); it is
backed up before writing, and only ``Map=`` / ``Player=`` / ``SlotNN=`` are
rewritten -- every other option key is left byte-for-byte alone.

In-game alternative: press **Team Starts** instead.  That runs a UI optimizer
over the same start list; on this map's ring layout a clean sector split is
the obvious optimum, so it should cluster too -- but it is a heuristic above
eight starts, while an explicit start is not.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_maps as bm  # noqa: E402
import veramap as vm  # noqa: E402

DEFAULT_SETUPS = os.environ.get("SKIRMISH_SETUPS", "")


def map_key(name: str) -> str:
    """How the game spells a map file in ``Map=`` (saved_setups.rs map_key)."""
    out = []
    for byte in name.lower().encode("utf-8"):
        char = chr(byte)
        if char.isascii() and (char.isalnum() or char in "._-"):
            out.append(char)
        else:
            out.append("%%%02X" % byte)
    return "".join(out)


def slot_key(seat: int) -> str:
    return "Slot%02d" % seat if seat < 100 else "Slot%d" % seat


def build_rows(count: int, teams: int):
    """``(seat, start, team)`` for every computer seat, teams on seat blocks."""
    assignment = bm._seat_teams(count, teams)
    return [(seat, seat, assignment[seat]) for seat in range(1, count + 1)]


def rewrite(text: str, map_name: str, count: int, teams: int) -> str:
    """Replace Map/Player/SlotNN inside ``[Last Setup]``; keep everything else."""
    rows = build_rows(count, teams)
    lines = text.splitlines(keepends=True)
    out, in_last, done_map, done_player = [], False, False, False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            # Leaving the section: append the rows we owe before the next one.
            if in_last:
                if not done_player:
                    out.append("Player=2,-2,0,-2\n")
                out.extend("Slot%02d=%d,-2,-2,%d,%d\n" % (seat, 4, start, team)
                           for seat, start, team in rows)
            in_last = stripped.lower() == "[last setup]"
            out.append(line)
            continue
        if not in_last:
            out.append(line)
            continue
        key = stripped.split("=", 1)[0].strip().lower() if "=" in stripped else ""
        if key == "map":
            out.append("Map=%s\n" % map_key(map_name))
            done_map = True
        elif key == "player":
            out.append("Player=2,-2,0,-2\n")
            done_player = True
        elif re.fullmatch(r"slot\d+", key):
            continue                      # the old rows are replaced wholesale
        else:
            out.append(line)
    if in_last:
        if not done_player:
            out.append("Player=2,-2,0,-2\n")
        out.extend("Slot%02d=%d,-2,-2,%d,%d\n" % (seat, 4, start, team)
                   for seat, start, team in rows)
    if not any(line.strip().lower().startswith("[last setup]") for line in out):
        raise SystemExit("no [Last Setup] section in the setups file")
    return "".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--teams", type=int, choices=(2, 3, 4), required=True)
    parser.add_argument("--map", default="SuperAI-FlatTemperate-120-Center.yrm",
                        help="map file name as the game spells it in the lobby")
    parser.add_argument("--setups", default=DEFAULT_SETUPS)
    parser.add_argument("--count", type=int, default=119,
                        help="computer seats to write (default 119 of 120 starts)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.setups:
        raise SystemExit("--setups is required (or set SKIRMISH_SETUPS)")

    if not os.path.isfile(args.setups):
        raise SystemExit("%s not found; start the game once so it writes one"
                         % args.setups)
    text = open(args.setups, "r", encoding="utf-8", newline="").read()
    written = rewrite(text, args.map, args.count, args.teams)

    seats = build_rows(args.count, args.teams)
    blocks = [(team, sum(1 for _seat, _s, t in seats if t == team))
              for team in range(args.teams)]
    print("map   : %s" % map_key(args.map))
    print("seats : %d -> teams %s" % (args.count, blocks))
    print("start : seat i takes waypoint i (the map numbers them by sector)")
    if args.dry_run:
        print("dry run: %s left untouched" % args.setups)
        return 0

    backup = "%s.bak-%s" % (args.setups, time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(args.setups, backup)
    open(args.setups, "w", encoding="utf-8", newline="").write(written)
    print("backup: %s" % backup)
    print("wrote : %s" % args.setups)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
