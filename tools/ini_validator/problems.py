# -*- coding: utf-8 -*-
"""Problems and reports for the shared INI validator."""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path


class Severity(str, Enum):
    ERROR = "error"
    WARN = "warn"
    NOTE = "note"


_RANK = {Severity.ERROR: 0, Severity.WARN: 1, Severity.NOTE: 2}


class ValidationError(Exception):
    """Unreadable input, bad usage, or an inconsistent rule set."""


@dataclass(frozen=True)
class Problem:
    severity: Severity
    code: str
    message: str
    path: Path | None = None
    line: int | None = None
    section: str | None = None
    key: str | None = None
    ref: str | None = None

    def where(self) -> str:
        if self.path is None:
            return "<memory>"
        if self.line is None:
            return str(self.path)
        return f"{self.path}:{self.line}"

    def to_dict(self) -> dict:
        return {
            "severity": self.severity.value,
            "code": self.code,
            "path": str(self.path) if self.path is not None else None,
            "line": self.line,
            "section": self.section,
            "key": self.key,
            "ref": self.ref,
            "message": self.message,
        }


@dataclass
class Report:
    profile: str = "auto"
    files: list[Path] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    fail_on: str = "error"
    _seen: set[tuple] = field(default_factory=set, repr=False, compare=False)

    def add(self, problem: Problem) -> None:
        if problem.key and problem.message.startswith(problem.key + ": "):
            problem = replace(problem, message=problem.message[len(problem.key) + 2:])
        identity = (
            str(problem.path) if problem.path is not None else "",
            problem.line or 0,
            problem.code,
            problem.section or "",
            problem.key or "",
        )
        if identity in self._seen:
            return
        self._seen.add(identity)
        self.problems.append(problem)

    def apply_severity(self, mapping: Mapping[str, str | Severity] | None) -> None:
        if not mapping:
            return
        updated: list[Problem] = []
        for problem in self.problems:
            level = mapping.get(problem.code)
            if level is not None:
                if isinstance(level, str):
                    try:
                        level = Severity(level)
                    except ValueError as exc:
                        raise ValidationError(
                            "invalid severity %r for %s" % (level, problem.code)
                        ) from exc
                problem = replace(problem, severity=level)
            updated.append(problem)
        self.problems = updated

    def counts(self) -> dict[str, int]:
        result = {"error": 0, "warn": 0, "note": 0}
        for problem in self.problems:
            result[problem.severity.value] += 1
        return result

    def ok(self, fail_on: str | None = None) -> bool:
        threshold = fail_on or self.fail_on
        if threshold == "never":
            return True
        blocking = {Severity.ERROR}
        if threshold == "warn":
            blocking.add(Severity.WARN)
        return not any(problem.severity in blocking for problem in self.problems)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok(),
            "profile": self.profile,
            "fail_on": self.fail_on,
            "files": [str(path) for path in self.files],
            "counts": self.counts(),
            "problems": [problem.to_dict() for problem in self._sorted()],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def _sorted(self) -> list[Problem]:
        return sorted(
            self.problems,
            key=lambda problem: (
                str(problem.path or ""),
                problem.line or 0,
                _RANK[problem.severity],
                problem.code,
            ),
        )

    def render(self, max_examples: int = 10, show_notes: bool = False) -> str:
        counts = self.counts()
        lines: list[str] = []
        shown: dict[str, int] = {}
        omitted: dict[str, int] = {}
        for problem in self._sorted():
            if problem.severity is Severity.NOTE and not show_notes:
                continue
            if problem.severity is Severity.WARN:
                used = shown.get(problem.code, 0)
                if used >= max_examples:
                    omitted[problem.code] = omitted.get(problem.code, 0) + 1
                    continue
                shown[problem.code] = used + 1
            location = ""
            if problem.section:
                location += "[%s] " % problem.section
            if problem.key:
                location += "%s: " % problem.key
            ref = " (ref: %s)" % problem.ref if problem.ref else ""
            lines.append(
                "%s: %s [%s] %s%s%s"
                % (
                    problem.where(),
                    problem.severity.value,
                    problem.code,
                    location,
                    problem.message,
                    ref,
                )
            )
        for code, count in sorted(omitted.items()):
            lines.append("... %d more %s" % (count, code))
        lines.append(
            "%d error, %d warn, %d note"
            % (counts["error"], counts["warn"], counts["note"])
        )
        lines.append("PASS" if self.ok() else "FAIL")
        return "\n".join(lines)
