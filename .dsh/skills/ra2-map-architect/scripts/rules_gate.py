# -*- coding: utf-8 -*-
"""Map-embedded unit gate: disable combat units outside an explicit whitelist.

The map INI is processed after ``rulesmd.ini`` and its mode layer, and each
later layer overrides only the keys it names, so ``[APOC]`` + ``TechLevel=-1``
disables one unit without touching its other stats.  That is the only portable
way to express "this map plays with a restricted army" inside a ``.yrm``.

There is deliberately **no default whitelist**: a gate that silently activates
with one caller's policy would be a trap for the next map.  Callers pass
``--whitelist`` (or a case's ``[build.rules_gate]`` table); without one this
module refuses to produce sections or verification.

What is never touched: the ``[BuildingTypes]`` registry.  Buildings (power,
refineries, factories, radar, air force commands, battle labs, repair depots,
walls) keep their retail ``TechLevel``; callers additionally pass a ``keep``
list for support units a base needs (construction vehicles, harvesters,
engineers) and an ``aliases`` map when a design id differs from the retail
section id.

    python rules_gate.py --rules <rulesmd.ini> --whitelist ORCA,BEAG [--keep ...]
    python rules_gate.py --rules <rulesmd.ini> --expect <case>/expect.toml --map <map.yrm>
    python rules_gate.py --selftest
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

CATEGORIES = ("vehicletypes", "infantrytypes", "aircrafttypes")
BUILDING_CATEGORY = "buildingtypes"

#: Sections a map file owns itself; anything else is an embedded rule override
#: and belongs to this gate's checks.
MAP_SECTIONS = {
    "basic", "map", "lighting", "header", "waypoints", "isomappack5", "terrain",
    "triggers", "events", "actions", "tags", "preview", "previewpack",
    "structures", "units", "infantry", "aircraft", "smudge", "celltags",
    "overlaypack", "overlaydatapack", "terraintypes", "aitriggertypesenable",
    "specialflags", "houses", "countries", "taskforces", "teams", "scripts",
    "aitriggertypes", "teamtypes", "randommap", "veteranvoices",
}


# ------------------------------------------------------------------ parsing
def parse_rules_text(text: str):
    """``{lowercase section: {lowercase key: value}}`` the way the engine reads.

    ``;`` cuts a line anywhere (retail writes ``AMCV;Allied MCV`` in
    ``[VehicleTypes]``), a later duplicate does not replace the first, and an
    empty value does not exist.  Only what this gate needs is modelled.
    """
    sections = {}
    current = None
    for raw in text.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and "]" in line:
            current = line[1:line.index("]")].strip().lower()
            sections.setdefault(current, {})
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip().lower(), value.strip()
        if key and value:
            sections[current].setdefault(key, value)
    return sections


def load_rules(path: str):
    try:
        with open(path, "rb") as handle:
            text = handle.read().decode("latin-1")
    except OSError as exc:
        raise SystemExit("rules_gate: cannot read %s: %s" % (path, exc))
    return parse_rules_text(text)


def category_units(rules):
    """``{category: [unit ids]}`` in registry order, comments already cut."""
    return {category: [value.strip() for value in rules.get(category, {}).values()
                       if value.strip()]
            for category in CATEGORIES}


def _require_whitelist(whitelist):
    if not whitelist:
        raise SystemExit("rules_gate: refusing to run without an explicit "
                         "whitelist (pass --whitelist or a case --expect)")
    return tuple(name.strip().upper() for name in whitelist if name.strip())


def _expanded_whitelist(whitelist, aliases):
    aliases = {key.upper(): value.upper() for key, value in (aliases or {}).items()}
    resolved, notes = set(), {}
    for name in whitelist:
        upper = name.upper()
        if upper in aliases:
            resolved.add(aliases[upper])
            notes[upper] = "alias -> %s" % aliases[upper]
        else:
            resolved.add(upper)
    return resolved, notes


# ------------------------------------------------------------------- build
def build_sections(rules_path, whitelist, keep=(), aliases=None):
    """Return ``(sections, report)`` for a map's trailing rule overrides.

    ``whitelist`` is required; ``keep`` and ``aliases`` are optional case data.
    """
    whitelist = _require_whitelist(whitelist)
    keep = tuple(name.strip().upper() for name in (keep or ()) if name.strip())
    rules = load_rules(rules_path)
    units = category_units(rules)
    buildings = {value.strip().upper()
                 for value in rules.get(BUILDING_CATEGORY, {}).values()}

    allowed, alias_notes = _expanded_whitelist(whitelist, aliases)
    keep_set = set(keep)

    verification = {}
    for name in whitelist:
        upper = name.upper()
        if upper in alias_notes:
            verification[upper] = alias_notes[upper]
        elif any(upper == unit.strip().upper()
                 for group in units.values() for unit in group):
            verification[upper] = "in type registry"
        elif upper.lower() in rules:
            verification[upper] = "section only (not in a type registry)"
        else:
            verification[upper] = "UNRESOLVED"

    listed, seen = [], set()
    for category in CATEGORIES:
        for unit in units[category]:
            upper = unit.strip().upper()
            if upper in seen:
                continue
            seen.add(upper)
            listed.append((category, unit.strip(), upper))

    disabled, already_disabled, missing = [], [], []
    for _category, _unit, upper in listed:
        if upper in allowed or upper in keep_set:
            continue
        section = rules.get(upper.lower())
        if section is None:
            missing.append(upper)
            continue
        if upper in buildings:                       # never a unit; be explicit
            missing.append(upper + " (building)")
            continue
        tech = section.get("techlevel")
        if tech is None:
            missing.append(upper + " (no TechLevel)")
            continue
        if tech == "-1":
            already_disabled.append(upper)
            continue
        disabled.append(upper)

    sections = [(unit, ["TechLevel=-1"]) for unit in disabled]
    report = {
        "rules": os.path.abspath(rules_path),
        "disabled": disabled,
        "already_disabled": len(already_disabled),
        "missing": missing,
        "keep": list(keep),
        "whitelist": sorted(allowed),
        "whitelist_verification": verification,
        "units_in_registry": len(listed),
        "buildings_in_registry": len(buildings),
    }
    return sections, report


# ------------------------------------------------------------------ verify
def _map_sections(map_text):
    """``{lowercase name: {lowercase key: value}}`` for map sections."""
    sections = {}
    current = None
    for raw in map_text.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and "]" in line:
            current = line[1:line.index("]")].strip().lower()
            sections.setdefault(current, {})
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        sections[current].setdefault(key.strip().lower(), value.strip())
    return sections


def verify_embedded(map_text, rules_path, whitelist, keep=(), aliases=None):
    """Problems with the map's trailing rule sections (empty list is good)."""
    problems = []
    try:
        expected, report = build_sections(rules_path, whitelist, keep, aliases)
    except SystemExit as exc:                     # missing retail file/whitelist
        return [str(exc)]

    embedded = _map_sections(map_text)
    rules = load_rules(rules_path)
    buildings = {value.strip().upper()
                 for value in rules.get(BUILDING_CATEGORY, {}).values()}
    unit_ids = {value.strip().upper()
                for category in CATEGORIES
                for value in rules.get(category, {}).values()}
    keep_set = {name.upper() for name in (keep or ()) if name.strip()}

    expected_ids = {name for name, _rows in expected}
    for unit in expected_ids:
        section = embedded.get(unit.lower())
        if section is None:
            problems.append("rule gate: [%s] TechLevel=-1 is missing" % unit)
        elif section.get("techlevel") != "-1":
            problems.append("rule gate: [%s] TechLevel=%r, expected -1"
                            % (unit, section.get("techlevel")))

    for name, section in embedded.items():
        upper = name.upper()
        if upper in buildings:
            if section.get("techlevel") is not None:
                problems.append("rule gate: [%s] is a building and must not be "
                                "disabled" % name)
            continue
        if section.get("techlevel") != "-1":
            continue
        if upper in report["whitelist"]:
            problems.append("rule gate: whitelisted [%s] is disabled" % name)
        elif upper in keep_set:
            problems.append("rule gate: kept prerequisite [%s] is disabled" % name)
        elif upper not in unit_ids:
            problems.append("rule gate: [%s] TechLevel=-1 is not a combat unit"
                            % name)

    return problems


# ---------------------------------------------------------------------- CLI
def _split(text):
    return tuple(part.strip() for part in (text or "").split(",") if part.strip())


def _case_gate(path):
    """``[build.rules_gate]`` of a case's ``expect.toml``."""
    import tomllib

    with open(path, "rb") as handle:
        case = tomllib.load(handle)
    gate = case.get("build", {}).get("rules_gate", {})
    return (gate.get("whitelist"), gate.get("keep", ()), gate.get("aliases", {}))


def cmd_selftest(_args):
    sample = (
        "[VehicleTypes]\n1=AMCV;Allied MCV\n2=HTNK\n3=ORCA\n4=ZEP\n"
        "[InfantryTypes]\n1=GGI\n2=TANY\n3=ENGINEER\n"
        "[AircraftTypes]\n1=ORCA\n"
        "[BuildingTypes]\n1=GAPOWR\n"
        "[AMCV]\nTechLevel=10\n[HTNK]\nTechLevel=2\n[ORCA]\nTechLevel=3\n"
        "[ZEP]\nTechLevel=10\n[GGI]\nTechLevel=2\n[TANY]\nTechLevel=1\n"
        "[ENGINEER]\nTechLevel=1\n[GAPOWR]\nTechLevel=1\n"
    )
    rules = parse_rules_text(sample)
    if category_units(rules)["vehicletypes"] != ["AMCV", "HTNK", "ORCA", "ZEP"]:
        raise SystemExit("selftest: type list parse is wrong")
    try:
        build_sections_sample = _require_whitelist(())
        raise SystemExit("selftest: empty whitelist accepted: %r"
                         % (build_sections_sample,))
    except SystemExit as exc:
        if "refusing" not in str(exc):
            raise
    import tempfile
    handle, path = tempfile.mkstemp(suffix=".ini")
    os.close(handle)
    try:
        with open(path, "w", encoding="latin-1") as out:
            out.write(sample)
        sections, report = build_sections(path, whitelist=("ORCA", "KIROV"),
                                          keep=("AMCV", "ENGINEER"),
                                          aliases={"KIROV": "ZEP"})
        if sorted(name for name, _rows in sections) != ["GGI", "HTNK", "TANY"]:
            raise SystemExit("selftest: gate disabled %r"
                             % [name for name, _rows in sections])
        if report["whitelist_verification"]["KIROV"] != "alias -> ZEP":
            raise SystemExit("selftest: alias whitelist id not resolved")
        problem = verify_embedded("[Basic]\n[HTNK]\nTechLevel=2\n", path,
                                  whitelist=("ORCA",), keep=("AMCV",),
                                  aliases={})
        if not problem:
            raise SystemExit("selftest: stale TechLevel not detected")
    finally:
        os.remove(path)
    print("selftest PASS: explicit whitelist, keep/building/verify behaviour")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", default=None)
    parser.add_argument("--map", default=None)
    parser.add_argument("--expect", default=None,
                        help="case expect.toml carrying [build.rules_gate]")
    parser.add_argument("--whitelist", default=None,
                        help="comma-separated unit ids; required unless --expect")
    parser.add_argument("--keep", default=None,
                        help="comma-separated support units always kept")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return cmd_selftest(args)
    if not args.rules:
        parser.error("--rules is required (or --selftest)")
    if args.expect:
        whitelist, keep, aliases = _case_gate(args.expect)
        if args.whitelist:
            whitelist = _split(args.whitelist)
        if args.keep:
            keep = _split(args.keep)
    else:
        whitelist, keep, aliases = _split(args.whitelist), _split(args.keep), {}
    if not whitelist:
        parser.error("refusing to gate without --whitelist or --expect")
    sections, report = build_sections(args.rules, whitelist, keep, aliases)
    payload = {"sections": [name for name, _rows in sections], **report}
    problems = []
    if args.map:
        with open(args.map, "rb") as handle:
            problems = verify_embedded(handle.read().decode("latin-1"),
                                       args.rules, whitelist, keep, aliases)
        payload = {"map": os.path.abspath(args.map), "problems": problems, **payload}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print("units in registry : %d" % report["units_in_registry"])
        print("disabled units    : %d" % len(report["disabled"]))
        print("already TechLevel=-1: %d" % report["already_disabled"])
        print("whitelist         : %s" % ", ".join(report["whitelist"]))
        for name, note in report["whitelist_verification"].items():
            print("  %-8s %s" % (name, note))
        if report["missing"]:
            print("unparsed/inert  : %s" % ", ".join(report["missing"]))
        for problem in problems:
            print("FAIL %s" % problem)
    if problems:
        raise SystemExit("rules_gate: %d problem(s)" % len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
