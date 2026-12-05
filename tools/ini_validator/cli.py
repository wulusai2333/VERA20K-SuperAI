# -*- coding: utf-8 -*-
"""Command line entry point for the shared INI validator."""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace

from .api import validate_paths
from .problems import ValidationError
from .spec import DEFAULT_RULESET

_PROFILES = ("auto", "rules", "art", "aimd", "map", "all", "generic")
_LEVELS = ("error", "warn", "note")


def use_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _summary(report) -> str:
    counts = report.counts()
    state = "PASS" if report.ok() else "FAIL"
    return "%s: %d error, %d warn, %d note" % (
        state, counts["error"], counts["warn"], counts["note"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_ini.py",
        description="Static INI/map validator for YR and VERA20K data.",
    )
    parser.add_argument("paths", nargs="*", help="files or directories to validate")
    parser.add_argument("--profile", choices=_PROFILES, default="auto",
                        help="校验视角。rules/map/aimd（以及 art/generic）强制该角色；"
                             "auto（默认）先按文件名（rulesmd*/rules*、artmd*/art*、"
                             "aimd*/ai.ini、.yrm/.map/.mpr），再按内容"
                             "（[Basic]+[Map]→map，AITriggerTypes/TeamTypes/"
                             "TaskForces/ScriptTypes→aimd，单位注册表→rules，"
                             "否则 generic）逐个判定；all 与 auto 相同")
    parser.add_argument("--as", dest="as_role",
                        choices=("rules", "art", "aimd", "map"), default=None)
    parser.add_argument("--strict", action="store_true",
                        help="same as --fail-on warn")
    parser.add_argument("--legacy", action="store_true",
                        help="accept old map trigger rows with 7 fields")
    parser.add_argument("--fail-on", choices=("error", "warn", "never"),
                        default="error")
    parser.add_argument("--severity", action="append", default=[],
                        metavar="CODE=LEVEL",
                        help="override one check level (repeatable)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--notes", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--max-examples", type=int, default=10)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    use_utf8_stdout()

    if args.selftest:
        from . import selftest

        failures = selftest.run()
        if failures:
            for failure in failures:
                print("SELFTEST FAIL: %s" % failure, file=sys.stderr)
            return 2
        print("selftest OK")
        return 0

    if not args.paths:
        parser.error("no paths given (or use --selftest)")
    if args.as_role and len(args.paths) != 1:
        parser.error("--as accepts exactly one path")

    severity: dict[str, str] = {}
    for item in args.severity:
        code, separator, level = item.partition("=")
        if not separator or not code or level not in _LEVELS:
            parser.error("--severity expects CODE=error|warn|note, got %r" % item)
        severity[code] = level

    ruleset = DEFAULT_RULESET
    if args.legacy:
        ruleset = replace(ruleset, legacy=True)
    fail_on = "warn" if args.strict else args.fail_on

    try:
        report = validate_paths(args.paths, profile=args.profile,
                                fail_on=fail_on, ruleset=ruleset,
                                severity=severity, as_role=args.as_role)
    except (ValidationError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        print(report.to_json())
    elif args.quiet:
        print(_summary(report))
    else:
        print(report.render(max_examples=args.max_examples,
                            show_notes=args.notes))
    return 0 if report.ok() else 1
