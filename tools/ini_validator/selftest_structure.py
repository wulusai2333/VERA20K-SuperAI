# -*- coding: utf-8 -*-
"""Self-tests for structure and CLI behaviour."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path

from .api import validate_documents, validate_paths
from .model import parse_ini, parse_text
from .problems import Severity


def _codes(text: str, profile: str = "generic") -> set[str]:
    document = parse_text(text, Path("case.ini"))
    report = validate_documents([document], profile=profile, fail_on="never")
    return {problem.code for problem in report.problems}


def _check(failures: list[str], name: str, condition: bool, detail: str = "") -> None:
    if not condition:
        failures.append("%s%s" % (name, ": " + detail if detail else ""))


def run() -> list[str]:
    failures: list[str] = []

    clean = _codes("[A]\nX=1\n")
    _check(failures, "clean file has no problems", not clean, sorted(clean))

    codes = _codes("[A]\nX=1\nX=2\n")
    _check(failures, "duplicate key", "structure/duplicate-key" in codes, sorted(codes))

    codes = _codes("[A]\nX=1\n[A]\nY=2\n")
    _check(failures, "duplicate section", "structure/duplicate-section" in codes, sorted(codes))

    codes = _codes("[A]\n=1\n")
    _check(failures, "empty key", "structure/empty-key" in codes, sorted(codes))

    codes = _codes("X=1\n[A]\nY=2\n")
    _check(failures, "key before section", "structure/no-section" in codes, sorted(codes))

    codes = _codes("[A]\nlone line\n")
    _check(failures, "stray line", "structure/stray-line" in codes, sorted(codes))

    codes = _codes("[A]\n// a comment\n")
    _check(failures, "slash comment is a note", "structure/comment-line" in codes, sorted(codes))

    codes = _codes("[A]\r\nX=1\n")
    _check(failures, "mixed line endings", "structure/mixed-eol" in codes, sorted(codes))

    codes = _codes("[A]\nX=" + "a" * 600 + "\n")
    _check(failures, "long value", "structure/long-value" in codes, sorted(codes))

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        utf16 = root / "utf16.ini"
        utf16.write_bytes("\ufeff[A]\nX=1\n".encode("utf-16"))
        document = parse_ini(utf16)
        report = validate_documents([document], profile="generic", fail_on="never")
        _check(failures, "utf-16 bom", "structure/utf16" in {p.code for p in report.problems},
               sorted({p.code for p in report.problems}))

        utf8 = root / "utf8.ini"
        utf8.write_bytes(b"\xef\xbb\xbf[A]\nX=1\n")
        document = parse_ini(utf8)
        report = validate_documents([document], profile="generic", fail_on="never")
        _check(failures, "utf-8 bom", "structure/bom" in {p.code for p in report.problems},
               sorted({p.code for p in report.problems}))

        nul = root / "nul.ini"
        nul.write_bytes(b"[A]\nX=1\x00\n")
        document = parse_ini(nul)
        report = validate_documents([document], profile="generic", fail_on="never")
        _check(failures, "nul byte", "structure/nul" in {p.code for p in report.problems},
               sorted({p.code for p in report.problems}))

        clean_path = root / "clean.ini"
        clean_path.write_text("[A]\nX=1\n", encoding="latin-1")
        broken_path = root / "broken.ini"
        broken_path.write_text("[A]\n=1\n", encoding="latin-1")

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = validate_paths([str(clean_path)], profile="generic", fail_on="error")
        _check(failures, "clean path ok", code.ok(), buffer.getvalue())

        bad = validate_paths([str(broken_path)], profile="generic", fail_on="error")
        _check(failures, "broken path fails", not bad.ok(), bad.render())

        payload = json.loads(bad.to_json())
        _check(failures, "json reports failure", payload["ok"] is False, payload.get("counts"))
        _check(failures, "json has error", payload["counts"]["error"] >= 1, payload.get("counts"))

    return failures
