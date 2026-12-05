# -*- coding: utf-8 -*-
"""Self-tests for AIMD chain checks."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .api import validate_documents
from .model import parse_text
from .spec import DEFAULT_RULESET

MASK = "0" * 64

_HEADER = """[TeamTypes]
0=T1
[TaskForces]
0=TF1
[ScriptTypes]
0=S1
[AITriggerTypes]
"""

_BODY = """[T1]
TaskForce=TF1
Script=S1
Max=1
[TF1]
0=1,MTNK
[S1]
0=0
"""


def _trigger(name: str = "Name", team: str = "T1", fields: int = 18) -> str:
    tokens = [name, team, "<all>", "0", "1", "MTNK", MASK, "1.0",
              "0", "0", "0", "0", "1", "0", "0", "1", "1", "1"]
    return ",".join(tokens[:fields])


def _codes(text: str, rules: str | None = None, legacy: bool = False) -> set[str]:
    documents = [parse_text(text, Path("aimd.ini"))]
    if rules is not None:
        documents.append(parse_text(rules, Path("rulesmd.ini")))
    ruleset = replace(DEFAULT_RULESET, legacy=True) if legacy else None
    report = validate_documents(documents, profile="auto", fail_on="never", ruleset=ruleset)
    return {problem.code for problem in report.problems}


def _check(failures: list[str], name: str, condition: bool, detail="") -> None:
    if not condition:
        failures.append("%s%s" % (name, ": " + str(detail) if detail else ""))


def run() -> list[str]:
    failures: list[str] = []

    clean = _codes(_HEADER + "T1=" + _trigger() + "\n" + _BODY)
    _check(failures, "clean aimd has no error codes",
           not (clean & {"aimd/trigger-fields", "aimd/unknown-team",
                         "aimd/unknown-taskforce", "aimd/unknown-script"}),
           sorted(clean))

    codes = _codes(_HEADER + "T1=" + _trigger(fields=17) + "\n" + _BODY)
    _check(failures, "17 fields", "aimd/trigger-fields" in codes, sorted(codes))

    codes = _codes(_HEADER + "T1=" + _trigger(team="T9") + "\n" + _BODY)
    _check(failures, "unknown team", "aimd/unknown-team" in codes, sorted(codes))

    no_tf = _BODY.replace("TaskForce=TF1\n", "")
    codes = _codes(_HEADER + "T1=" + _trigger() + "\n" + no_tf)
    _check(failures, "missing taskforce", "aimd/unknown-taskforce" in codes, sorted(codes))

    codes = _codes(_HEADER + "T1=" + _trigger() + "\nT1=" + _trigger() + "\n" + _BODY)
    _check(failures, "duplicate trigger key", "aimd/duplicate-name" in codes, sorted(codes))

    rules = "[VehicleTypes]\n1=MTNK\n[MTNK]\nStrength=100\n"
    bad_unit = _BODY.replace("0=1,MTNK", "0=1,GHOST")
    codes = _codes(_HEADER + "T1=" + _trigger() + "\n" + bad_unit, rules=rules)
    _check(failures, "unknown unit", "aimd/unknown-unit" in codes, sorted(codes))

    orphan = _HEADER.replace("0=T1\n", "0=T1\n1=T2\n") + "T1=" + _trigger() + "\n" + _BODY
    orphan += "[T2]\nTaskForce=TF1\nScript=S1\nMax=1\n"
    codes = _codes(orphan)
    _check(failures, "orphan team is a note", "aimd/orphan" in codes, sorted(codes))

    missing = _codes("[TeamTypes]\n0=T1\n")
    _check(failures, "missing required section", "aimd/missing-section" in missing, sorted(missing))

    return failures
