# -*- coding: utf-8 -*-
"""Self-tests for map checks."""
from __future__ import annotations

import base64
import struct
from dataclasses import replace
from pathlib import Path

from . import checks_map
from .api import validate_documents
from .model import parse_text
from .spec import DEFAULT_RULESET

#: 20x20 playfield: waypoint 0 at cell (10, 21) is inside the diamond and can
#: deploy a construction yard, so the base text is clean under geometry too.
_BASE = """[Basic]
Name=Test
MaxPlayer=1
GameMode=standard
[Map]
Theater=TEMPERATE
Size=0,0,20,20
LocalSize=0,0,20,20
[Waypoints]
0=21010
[Triggers]
01000000=Americans,<none>,T,0,1,1,1,0
[Events]
01000000=1,13,0,1
[Actions]
01000000=1,16,0,0,0,0,0,0,0
[Tags]
TAGKEY=0,T,01000000
"""


def _with_object(row: str, section: str = "Structures") -> str:
    """Append one map-authored object row (field 7 is the tag)."""
    return _BASE + "\n[%s]\n0=%s\n" % (section, row)


def _problems(text: str, legacy: bool = False):
    document = parse_text(text, Path("map.yrm"))
    ruleset = replace(DEFAULT_RULESET, legacy=True) if legacy else None
    report = validate_documents([document], profile="auto", fail_on="never", ruleset=ruleset)
    return report.problems


def _codes(text: str, legacy: bool = False) -> set[str]:
    return {problem.code for problem in _problems(text, legacy)}


def _check(failures: list[str], name: str, condition: bool, detail="") -> None:
    if not condition:
        failures.append("%s%s" % (name, ": " + str(detail) if detail else ""))


def run() -> list[str]:
    failures: list[str] = []

    clean = _codes(_BASE)
    _check(failures, "clean map has no error codes",
           not (clean & {"map/missing-section", "map/orphan-tag",
                         "map/event-tokens", "map/action-tokens"}),
           sorted(clean))
    _check(failures, "clean map has no geometry errors",
           not (clean & {"map/waypoint-outside-playfield",
                         "map/waypoint-not-deployable",
                         "map/action-waypoint"}),
           sorted(clean))
    _check(failures, "string tag key is accepted", "map/orphan-tag" not in clean, sorted(clean))

    codes = _codes(_BASE.replace("TAGKEY=0,T,01000000", "TAGKEY=0,T,01000002"))
    _check(failures, "orphan tag", "map/orphan-tag" in codes, sorted(codes))

    # -- object rows: the 7th field names a [Tags] key.  `None` is the engine's
    # "no tag" sentinel and must not be reported as a dangling tag name.
    clean_object = _codes(_with_object("Neutral,GACNST,256,10,21,0,TAGKEY"))
    _check(failures, "object tag resolves to a string [Tags] key",
           "map/object-tag-dangling" not in clean_object, sorted(clean_object))

    numeric_tags = _BASE.replace("[Tags]\n", "[Tags]\n01000001=0,T,01000000\n")
    numeric_object = _codes(numeric_tags + "\n[Structures]\n"
                            "0=Neutral,GACNST,256,10,21,0,01000001\n")
    _check(failures, "object tag resolves to a numeric [Tags] key",
           "map/object-tag-dangling" not in numeric_object,
           sorted(numeric_object))

    dangling = _problems(_with_object("Neutral,GACNST,256,10,21,0,TAGMISSING"))
    codes = {problem.code for problem in dangling}
    _check(failures, "dangling object tag",
           "map/object-tag-dangling" in codes, sorted(codes))
    levels = {problem.severity.value for problem in dangling
              if problem.code == "map/object-tag-dangling"}
    _check(failures, "dangling object tag is an error", levels == {"error"}, levels)

    for section in ("Units", "Infantry", "Aircraft"):
        codes = _codes(_with_object("Neutral,MTNK,256,10,21,0,TAGMISSING",
                                    section))
        _check(failures, "dangling object tag in [%s]" % section,
               "map/object-tag-dangling" in codes, sorted(codes))

    none_object = _codes(_with_object("Neutral,GACNST,256,10,21,0,None"))
    _check(failures, "literal None object tag is skipped",
           "map/object-tag-dangling" not in none_object, sorted(none_object))

    empty_object = _codes(_with_object("Neutral,GACNST,256,10,21,0,"))
    _check(failures, "empty object tag is skipped",
           "map/object-tag-dangling" not in empty_object, sorted(empty_object))

    celltag = _codes(_BASE + "\n[CellTags]\n0=TAGMISSING\n")
    _check(failures, "[CellTags] is not an object tag reference",
           "map/object-tag-dangling" not in celltag, sorted(celltag))

    codes = _codes(_BASE.replace("01000000=1,13,0,1", "01000000=1,13,0"))
    _check(failures, "event token count", "map/event-tokens" in codes, sorted(codes))

    codes = _codes(_BASE.replace("01000000=1,16,0,0,0,0,0,0,0", "01000000=1,16"))
    _check(failures, "action token count", "map/action-tokens" in codes, sorted(codes))

    codes = _codes(_BASE.replace("0=21010", "x=21010"))
    _check(failures, "waypoint key", "map/waypoint-key" in codes, sorted(codes))

    long_map = _BASE.replace("[Triggers]\n", "[Triggers]\nX=" + "a" * 600 + "\n")
    problems = _problems(long_map)
    codes = {problem.code for problem in problems}
    _check(failures, "long trigger value", "map/value-too-long" in codes, sorted(codes))
    levels = {problem.severity.value for problem in problems
              if problem.code == "map/value-too-long"}
    _check(failures, "long trigger value is an error", levels == {"error"}, levels)

    codes = _codes(_BASE + "\n[IsoMapPack5]\n1=!!!\n")
    _check(failures, "bad base64", "map/isomap-base64" in codes, sorted(codes))

    frame = struct.pack("<HH", 1, 1) + b"x" + struct.pack("<HH", 0, 0)
    blob = base64.b64encode(frame).decode("ascii")
    valid = _codes(_BASE + "\n[IsoMapPack5]\n1=" + blob + "\n")
    _check(failures, "valid isomap frame",
           not (valid & {"map/isomap-base64", "map/isomap-frame"}), sorted(valid))

    seven = _BASE.replace("01000000=Americans,<none>,T,0,1,1,1,0",
                          "01000000=Americans,<none>,T,0,1,1,1")
    codes = _codes(seven)
    _check(failures, "7 fields are strict by default", "map/trigger-fields" in codes, sorted(codes))
    legacy = _codes(seven, legacy=True)
    _check(failures, "legacy trigger fields", "map/trigger-fields-legacy" in legacy, sorted(legacy))
    _check(failures, "legacy has no strict error", "map/trigger-fields" not in legacy, sorted(legacy))

    # -- geometry: cell (10, 20) is inside the diamond but a 4x4 yard starting
    # there pokes out of the playfield, so only the deploy rule may fail.
    vm = getattr(checks_map, "vm", None)
    if vm is None:
        print("selftest_map: SKIP waypoint geometry cases (veramap unavailable)")
    else:
        outside = _codes(_BASE.replace("0=21010", "0=999999"))
        _check(failures, "waypoint outside the playfield",
               "map/waypoint-outside-playfield" in outside, sorted(outside))

        undeployable = _codes(_BASE.replace("0=21010", "0=20010"))
        _check(failures, "waypoint cannot deploy",
               "map/waypoint-not-deployable" in undeployable, sorted(undeployable))
        _check(failures, "undeployable waypoint is still inside",
               "map/waypoint-outside-playfield" not in undeployable,
               sorted(undeployable))

    # -- action waypoint references: letter codes are checked, digits are the
    # retail literal form and must stay a note.
    missing = _BASE.replace("01000000=1,16,0,0,0,0,0,0,0",
                            "01000000=1,16,0,0,0,0,0,0,B")
    codes = _codes(missing)
    _check(failures, "action references a missing waypoint",
           "map/action-waypoint" in codes, sorted(codes))

    literal = _BASE.replace("01000000=1,16,0,0,0,0,0,0,0",
                            "01000000=1,16,0,0,0,0,0,0,1")
    problems = _problems(literal)
    codes = {problem.code for problem in problems}
    _check(failures, "numeric action waypoint is a note",
           "map/action-waypoint-literal" in codes, sorted(codes))
    _check(failures, "numeric action waypoint is not an error",
           "map/action-waypoint" not in codes, sorted(codes))
    levels = {problem.severity.value for problem in problems
              if problem.code == "map/action-waypoint-literal"}
    _check(failures, "numeric action waypoint note level", levels == {"note"}, levels)

    # -- a missing veramap (or its LZO dependency) must warn, never crash.
    saved = checks_map.vm
    try:
        checks_map.vm = None
        try:
            codes = _codes(_BASE)
        except Exception as exc:  # noqa: BLE001 - the point is that it does not raise
            failures.append("missing veramap crashed the map check: %s" % exc)
        else:
            _check(failures, "missing veramap warns instead of crashing",
                   "map/geometry-unavailable" in codes, sorted(codes))
    finally:
        checks_map.vm = saved

    return failures
