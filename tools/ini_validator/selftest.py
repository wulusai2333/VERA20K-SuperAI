# -*- coding: utf-8 -*-
"""Run the in-package self-tests; no repository data is required."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import tempfile
from pathlib import Path

from . import cli

_MODULES = ("selftest_structure", "selftest_rules", "selftest_aimd", "selftest_map")


def _cli_cases() -> list[str]:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        clean = root / "clean.ini"
        clean.write_text("[A]\nX=1\n", encoding="latin-1")
        broken = root / "broken.ini"
        broken.write_text("[A]\n=1\n", encoding="latin-1")
        warned = root / "warn.ini"
        warned.write_text("[A]\nX=1\nX=2\n", encoding="latin-1")

        with contextlib.redirect_stdout(io.StringIO()):
            if cli.main([str(clean)]) != 0:
                failures.append("cli: clean file should exit 0")
            if cli.main([str(broken)]) != 1:
                failures.append("cli: broken file should exit 1")
            if cli.main([str(warned)]) != 0:
                failures.append("cli: warning-only file should exit 0 by default")
            if cli.main([str(warned), "--strict"]) != 1:
                failures.append("cli: --strict should fail on warnings")

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli.main([str(broken), "--json"])
        if code != 1:
            failures.append("cli: --json broken file should exit 1")
        try:
            payload = json.loads(buffer.getvalue())
        except json.JSONDecodeError as exc:
            failures.append("cli: --json is not valid JSON: %s" % exc)
        else:
            if payload.get("ok") is not False:
                failures.append("cli: --json ok should be false for a broken file")

        with contextlib.redirect_stderr(io.StringIO()):
            result = cli.main([str(root / "missing.ini")])
        if result != 2:
            failures.append("cli: missing path should exit 2, got %r" % (result,))
    return failures


def run() -> list[str]:
    failures: list[str] = []
    for name in _MODULES:
        try:
            module = importlib.import_module("." + name, __package__)
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures.append("%s: cannot import (%s)" % (name, exc))
            continue
        failures.extend(module.run())
    failures.extend(_cli_cases())
    return failures
