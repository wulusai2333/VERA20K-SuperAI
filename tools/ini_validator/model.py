# -*- coding: utf-8 -*-
"""Line-aware INI reader for YR / VERA20K data.

The engine reads these files as ANSI bytes and tolerates duplicate keys and
duplicate sections.  A dict-shaped reader throws away the line numbers that a
validator needs to point at the offending entry, so this module keeps every
entry, every duplicate, and the raw line for diagnostics.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:(?:;|//).*)?$")


@dataclass(frozen=True)
class Entry:
    key: str
    value: str
    line: int
    raw: str


@dataclass
class Section:
    name: str
    line: int
    entries: list[Entry] = field(default_factory=list)

    def get(self, key: str, default: str | None = None) -> str | None:
        """Last value wins, matching the engine's overwrite behaviour."""
        found = default
        folded = key.casefold()
        for entry in self.entries:
            if entry.key.casefold() == folded:
                found = entry.value
        return found

    def all(self, key: str) -> list[Entry]:
        folded = key.casefold()
        return [entry for entry in self.entries if entry.key.casefold() == folded]

    def keys(self) -> list[str]:
        return [entry.key for entry in self.entries]


@dataclass
class IniDocument:
    path: Path
    sections: dict[str, Section] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    duplicate_sections: list[tuple[str, int]] = field(default_factory=list)
    stray_lines: list[tuple[int, str]] = field(default_factory=list)
    bad_headers: list[tuple[int, str]] = field(default_factory=list)
    keys_before_section: list[tuple[int, str]] = field(default_factory=list)
    empty_keys: list[tuple[int, str]] = field(default_factory=list)
    eol: str = "lf"
    bom: str | None = None
    nul: bool = False
    #: Original text, kept for checks that need the raw layout (map geometry
    #: reads ``[Map]``/``[Waypoints]`` through ``tools/veramap.py``).
    text: str = ""

    def section(self, name: str) -> Section | None:
        return self.sections.get(name.casefold())

    def has(self, name: str) -> bool:
        return name.casefold() in self.sections

    def names(self) -> set[str]:
        return set(self.sections)

    def registry(self, name: str) -> dict[int, str]:
        section = self.section(name)
        if section is None:
            return {}
        result: dict[int, str] = {}
        for entry in section.entries:
            if entry.key.isdigit():
                result[int(entry.key)] = entry.value
        return result


def _decode(data: bytes) -> tuple[str, str | None]:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        # The engine expects ANSI; decoding as UTF-16 keeps the diagnostics
        # readable while the BOM is still reported as a hard error.
        return data.decode("utf-16"), "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8"
    return data.decode("latin-1"), None


def _line_endings(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf and (lf or cr):
        return "mixed"
    if crlf:
        return "crlf"
    return "lf"


def parse_text(text: str, path: str | Path = "<text>") -> IniDocument:
    """Parse INI text, keeping duplicates and source line numbers."""
    document = IniDocument(path=Path(path), text=text)
    document.eol = _line_endings(text)
    if text.startswith("\ufeff"):
        text = text[1:]
    current: str | None = None
    for lineno, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("//"):
            # Not a standard comment, but common in inherited data.  Keep it
            # so the structure check can report it without losing the line.
            document.stray_lines.append((lineno, raw))
            continue
        header = SECTION_RE.match(raw)
        if header:
            name = header.group(1).strip()
            folded = name.casefold()
            if folded in document.sections:
                document.duplicate_sections.append((name, lineno))
            else:
                document.sections[folded] = Section(name=name, line=lineno)
                document.order.append(folded)
            current = folded
            continue
        if "=" in raw:
            key, value = raw.split("=", 1)
            key = key.strip()
            value = value.split(";", 1)[0].strip()
            if not key:
                document.empty_keys.append((lineno, raw))
                continue
            if current is None:
                document.keys_before_section.append((lineno, raw))
                continue
            document.sections[current].entries.append(Entry(key, value, lineno, raw))
            continue
        if raw.lstrip().startswith("["):
            document.bad_headers.append((lineno, raw))
        else:
            document.stray_lines.append((lineno, raw))
    return document


def parse_ini(path: str | Path) -> IniDocument:
    data = Path(path).read_bytes()
    text, bom = _decode(data)
    document = parse_text(text, path)
    document.bom = bom
    document.nul = "\x00" in text
    return document
