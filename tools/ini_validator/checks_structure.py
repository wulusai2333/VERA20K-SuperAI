# -*- coding: utf-8 -*-
"""Generic structure checks, independent of any one data pack."""
from __future__ import annotations

from .model import IniDocument
from .problems import Problem, Report, Severity
from .spec import DEFAULT_RULESET, RuleSet

_MAP_TRIGGER_SECTIONS = {"triggers", "events", "actions", "tags"}

#: The engine keeps one INI value to 511 bytes; longer text is truncated.
#: This is the single place the value cap is defined for the validator.
_MAX_VALUE_BYTES = 511


def check_document(document: IniDocument, role: str, report: Report,
                   ruleset: RuleSet = DEFAULT_RULESET) -> None:
    if document.bom == "utf-8":
        report.add(Problem(Severity.ERROR, "structure/bom",
                           "UTF-8 BOM is not part of the ANSI format",
                           path=document.path, line=1))
    elif document.bom == "utf-16":
        report.add(Problem(Severity.ERROR, "structure/utf16",
                           "UTF-16 BOM is not part of the ANSI format",
                           path=document.path, line=1))
    if document.nul:
        report.add(Problem(Severity.ERROR, "structure/nul",
                           "NUL byte in text input",
                           path=document.path, line=1))

    for line, raw in document.bad_headers:
        report.add(Problem(Severity.ERROR, "structure/section-header",
                           "unterminated or malformed section header",
                           path=document.path, line=line, ref=raw.strip()[:60]))
    for line, raw in document.keys_before_section:
        report.add(Problem(Severity.ERROR, "structure/no-section",
                           "key before the first section",
                           path=document.path, line=line, ref=raw.strip()[:60]))
    for line, raw in document.empty_keys:
        report.add(Problem(Severity.ERROR, "structure/empty-key",
                           "empty key",
                           path=document.path, line=line))

    for line, raw in document.stray_lines:
        if raw.lstrip().startswith("//"):
            report.add(Problem(Severity.NOTE, "structure/comment-line",
                               "non-standard comment line",
                               path=document.path, line=line, ref=raw.strip()[:60]))
        else:
            report.add(Problem(Severity.WARN, "structure/stray-line",
                               "line is neither a comment nor a key/value pair",
                               path=document.path, line=line, ref=raw.strip()[:60]))

    for name, line in document.duplicate_sections:
        report.add(Problem(Severity.WARN, "structure/duplicate-section",
                           "section appears more than once",
                           path=document.path, line=line, section=name))

    for section in document.sections.values():
        first_line: dict[str, int] = {}
        for entry in section.entries:
            folded = entry.key.casefold()
            if folded in first_line:
                report.add(Problem(Severity.WARN, "structure/duplicate-key",
                                   "duplicate key; first at line %d" % first_line[folded],
                                   path=document.path, line=entry.line,
                                   section=section.name, key=entry.key))
            else:
                first_line[folded] = entry.line

    if document.eol == "mixed":
        report.add(Problem(Severity.NOTE, "structure/mixed-eol",
                           "CRLF and LF line endings are mixed",
                           path=document.path, line=1))

    for section in document.sections.values():
        for entry in section.entries:
            size = len(entry.value.encode("latin-1", "replace"))
            if size <= _MAX_VALUE_BYTES:
                continue
            if role == "map" and section.name.casefold() in _MAP_TRIGGER_SECTIONS:
                report.add(Problem(Severity.ERROR, "map/value-too-long",
                                   "value is %d bytes, above the %d-byte limit"
                                   % (size, _MAX_VALUE_BYTES),
                                   path=document.path, line=entry.line,
                                   section=section.name, key=entry.key))
            else:
                report.add(Problem(Severity.WARN, "structure/long-value",
                                   "value is %d bytes, above the %d-byte limit"
                                   % (size, _MAX_VALUE_BYTES),
                                   path=document.path, line=entry.line,
                                   section=section.name, key=entry.key))
