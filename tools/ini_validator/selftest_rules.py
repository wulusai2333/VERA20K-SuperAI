# -*- coding: utf-8 -*-
"""Self-tests for rules registry and reference checks."""
from __future__ import annotations

from pathlib import Path

from .api import validate_documents
from .model import parse_text


def _problems(rules_text: str, art_text: str | None = None):
    documents = [parse_text(rules_text, Path("rulesmd.ini"))]
    roles = {"rulesmd.ini": "rules"}
    if art_text is not None:
        documents.append(parse_text(art_text, Path("artmd.ini")))
        roles["artmd.ini"] = "art"
    report = validate_documents(documents, profile="auto", fail_on="never",
                                roles=roles)
    return report.problems


def _has(problems, code: str) -> bool:
    return any(problem.code == code for problem in problems)


def _levels(problems, code: str) -> set[str]:
    return {problem.severity.value for problem in problems if problem.code == code}


def _check(failures: list[str], name: str, condition: bool, detail="") -> None:
    if not condition:
        failures.append("%s%s" % (name, ": " + str(detail) if detail else ""))


def run() -> list[str]:
    failures: list[str] = []

    duplicate = _problems("[VehicleTypes]\n1=MTNK\n1=MTNK\n[MTNK]\nStrength=100\n")
    _check(failures, "duplicate registry index", _has(duplicate, "registry/duplicate-index"),
           [problem.code for problem in duplicate])
    _check(failures, "duplicate registry index is an error",
           _levels(duplicate, "registry/duplicate-index") == {"error"},
           _levels(duplicate, "registry/duplicate-index"))

    missing_weapon = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nPrimary=NoSuchWeapon\n")
    _check(failures, "missing weapon", _has(missing_weapon, "ref/weapon"),
           [problem.code for problem in missing_weapon])
    _check(failures, "missing weapon is an error",
           _levels(missing_weapon, "ref/weapon") == {"error"},
           _levels(missing_weapon, "ref/weapon"))

    missing_warhead = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nWarhead=NoSuchWarhead\n")
    _check(failures, "missing warhead", _has(missing_warhead, "ref/warhead"),
           [problem.code for problem in missing_warhead])
    _check(failures, "missing warhead is a warning",
           _levels(missing_warhead, "ref/warhead") == {"warn"},
           _levels(missing_warhead, "ref/warhead"))

    sentinel = _problems("[VehicleTypes]\n1=MTNK\n[MTNK]\nPrimary=none\n")
    _check(failures, "none sentinel", not _has(sentinel, "ref/weapon"),
           [problem.code for problem in sentinel])

    generic = _problems("[VehicleTypes]\n1=MTNK\n[MTNK]\nPrerequisite=RADAR\n")
    _check(failures, "generic prerequisite", not _has(generic, "ref/prerequisite"),
           [problem.code for problem in generic])

    unknown_pre = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nPrerequisite=UNKNOWN_TOKEN\n")
    _check(failures, "unknown prerequisite", _has(unknown_pre, "ref/prerequisite"),
           [problem.code for problem in unknown_pre])
    _check(failures, "unknown prerequisite is a warning",
           _levels(unknown_pre, "ref/prerequisite") == {"warn"},
           _levels(unknown_pre, "ref/prerequisite"))

    dock = _problems("[VehicleTypes]\n1=MTNK\n[MTNK]\nDock=NOBUILDING\n")
    _check(failures, "missing dock building", _has(dock, "ref/dock"),
           [problem.code for problem in dock])
    _check(failures, "missing dock building is an error",
           _levels(dock, "ref/dock") == {"error"}, _levels(dock, "ref/dock"))

    extra_key = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nSomeNewKey=1\n")
    _check(failures, "unknown key is legal", not extra_key,
           [problem.code for problem in extra_key])

    unregistered = _problems(
        "[WeaponTypes]\n1=OtherWeapon\n[OtherWeapon]\nDamage=1\n"
        "[Gun]\nDamage=1\n[VehicleTypes]\n1=MTNK\n[MTNK]\nPrimary=Gun\n")
    _check(failures, "unregistered weapon", _has(unregistered, "ref/unregistered"),
           [problem.code for problem in unregistered])
    _check(failures, "unregistered weapon is a warning",
           _levels(unregistered, "ref/unregistered") == {"warn"},
           _levels(unregistered, "ref/unregistered"))
    _check(failures, "existing weapon section is not a missing weapon",
           not _has(unregistered, "ref/weapon"),
           [problem.code for problem in unregistered])

    absent_registry = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nPrimary=Gun\n[Gun]\nDamage=1\n")
    _check(failures, "absent weapon registry is not an error",
           not _has(absent_registry, "ref/unregistered") and
           not _has(absent_registry, "ref/weapon"),
           [problem.code for problem in absent_registry])

    art_missing = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nStrength=100\n",
        art_text="[OTHER]\nCameo=OTHER\n")
    _check(failures, "art coverage", _has(art_missing, "art/missing"),
           [problem.code for problem in art_missing])

    image_missing = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nImage=NOART\n",
        art_text="[OTHER]\nCameo=OTHER\n")
    _check(failures, "missing image", _has(image_missing, "ref/image"),
           [problem.code for problem in image_missing])

    registered_warhead = _problems(
        "[Warheads]\n1=WH\n[WH]\nVerses=100%\n[VehicleTypes]\n1=MTNK\n"
        "[MTNK]\nWarhead=WH\n")
    _check(failures, "registered warhead",
           not _has(registered_warhead, "ref/warhead") and
           not _has(registered_warhead, "ref/unregistered"),
           [problem.code for problem in registered_warhead])

    absent_warhead_registry = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nWarhead=WH\n[WH]\nVerses=100%\n")
    _check(failures, "absent warhead registry is not a registration error",
           not _has(absent_warhead_registry, "ref/unregistered") and
           not _has(absent_warhead_registry, "ref/warhead"),
           [problem.code for problem in absent_warhead_registry])

    no_art = _problems(
        "[VehicleTypes]\n1=MTNK\n[MTNK]\nImage=NOART\n")
    _check(failures, "no art context is a note",
           _has(no_art, "context/no-art") and not _has(no_art, "ref/image"),
           [problem.code for problem in no_art])

    return failures
