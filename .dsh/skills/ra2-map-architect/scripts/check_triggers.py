# -*- coding: utf-8 -*-
"""Check trigger reference closure in a ``.yrm`` / ``.map`` / ``.mpr`` map.

Closure spans four sections:

* every ``[Tags]`` row points at a trigger that exists;
* every trigger has ``[Events]`` and ``[Actions]`` rows with the same key;
* every ``[Actions]`` row declares the number of actions it actually carries;
* every waypoint letter in an action resolves to a key in ``[Waypoints]``.

The rules live in ``tools/ini_validator`` (``profile="map"``) -- the same engine
``tools/check_ini.py`` runs -- so this script is a thin wrapper that selects the
trigger-related codes, preserves this tool's exit codes and prints one line per
dangling reference.  The waypoint column is a letter (``A`` is 0; two letters
are ``26 * first + second + 26``); retail maps also write the bare ``0`` there,
which the engine accepts, so that case is reported as a note, not as an error.
A map without any trigger section is legal: it exits 0 with a message.

The map shape is checked before anything else: a file that lacks ``[Basic]`` or
``[Map]`` is not a map (an ``aimd.ini`` fed here by mistake), so it exits 2 with
``不是地图：<path>`` on stderr instead of silently passing.  ``[Header]`` is
optional: campaign maps such as ``all01t.map`` are real maps without one and
carry triggers worth checking.

Exit codes: 0 all references resolve, 1 dangling reference, 2 usage/IO error
or not a map.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import map_codec as mc  # noqa: E402  (path set above)
from ini_validator.api import validate_text  # noqa: E402  (tools/ on sys.path)
from ini_validator.problems import Severity  # noqa: E402

SECTIONS = ("Triggers", "Events", "Actions", "Tags")

#: A real map always carries these headers; a plain INI (e.g. ``aimd.ini``)
#: has none of them, so it cannot be checked as a map at all.  ``[Header]`` is
#: deliberately absent from this list: campaign maps (``all01t.map``) are maps
#: without a lobby header, and their trigger block is exactly what this tool
#: checks.
MAP_SHAPE_SECTIONS = ("Basic", "Map")

#: Trigger-block codes owned by the shared engine.  Everything else it reports
#: (waypoint geometry, [Terrain], embedded sections) is a different gate.
TRIGGER_CODE_PREFIXES = ("map/trigger-", "map/event-", "map/action-",
                         "map/tag-", "map/orphan-")
TRIGGER_CODES = frozenset({"map/duplicate-id", "map/value-too-long"})


def rows(text: str, name: str):
    """``{key: value}`` for one section, first occurrence wins."""
    out = {}
    for row in mc.section_rows(text, name):
        if "=" in row:
            key, value = row.split("=", 1)
            out.setdefault(key.strip(), value.strip())
    return out


def is_trigger_code(code: str) -> bool:
    return code.startswith(TRIGGER_CODE_PREFIXES) or code in TRIGGER_CODES


def missing_map_sections(text: str) -> list:
    """``[Basic]/[Map]/[Header]`` names the text does not have (case-blind)."""
    present = {name.lower() for name in mc.section_names(text)}
    return [name for name in MAP_SHAPE_SECTIONS if name.lower() not in present]


def check(text: str):
    """Return ``(problems, notes, counts)`` for the trigger block of one map."""
    report = validate_text(text, path="<memory>", profile="map")
    problems, notes = [], []
    for problem in report.problems:
        if not is_trigger_code(problem.code):
            continue
        location = ""
        if problem.section:
            location += "[%s] " % problem.section
        if problem.key:
            location += "%s: " % problem.key
        entry = "%s%s: %s" % (location, problem.code, problem.message)
        if problem.severity is Severity.NOTE:
            notes.append(entry)
        else:
            problems.append(entry)

    counts = {name.lower(): len(rows(text, name)) for name in SECTIONS}
    counts["waypoints"] = len(rows(text, "Waypoints"))
    return problems, notes, counts


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", required=True, help="map to check")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    try:
        text = mc.read_map(args.src)
    except OSError as exc:
        print("%s: %s" % (args.src, exc), file=sys.stderr)
        return 2

    missing = missing_map_sections(text)
    if missing:
        print("不是地图：%s（缺少 [%s]）" % (args.src, "] [".join(missing)),
              file=sys.stderr)
        return 2

    if not {name.lower() for name in mc.section_names(text)} & \
            {name.lower() for name in SECTIONS}:
        print("OK %s: no trigger sections" % args.src)
        return 0

    problems, notes, counts = check(text)
    if args.json:
        print(json.dumps({"file": args.src, "ok": not problems,
                          "counts": counts, "problems": problems,
                          "notes": notes}, ensure_ascii=False))
    else:
        for note in notes:
            print("info: %s" % note)
        for problem in problems:
            print(problem)
        if problems:
            print("FAIL %s: %d dangling reference(s)" % (args.src, len(problems)))
        else:
            print("OK %s: %d triggers, %d tags, %d waypoints"
                  % (args.src, counts["triggers"], counts["tags"],
                     counts["waypoints"]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
