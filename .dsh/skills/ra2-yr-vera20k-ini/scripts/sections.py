#!/usr/bin/env python3
"""Extract selected sections/keys from one INI file (read-only).

`lookup.py` answers "what is this key" from the catalog. This script answers
"what does this file say for these sections/keys" without reading the whole
file, which is the evidence-first lookup path: list the sections and keys you
need, then extract them in one call.

Parsing is delegated to ``ini_index.parse_ini_bytes`` so the lossless rules
stay in one place: duplicate sections and duplicate keys are kept as separate
occurrences, values stop at the first inline ``;``, line numbers are 1-based,
and bytes are decoded as latin-1 (the retail snapshot's encoding).

CLI
---
``--file <INI_PATH>``       file to read (required unless ``--selftest``)
``--sections S1,S2``        section names; case-insensitive by default
``--keys K1,K2``            key names; case-insensitive by default
``--exact``                 match section/key names case-sensitively
``--json``                  emit one JSON object instead of text
``--list-sections``         list section names and lines, no keys
``--selftest``              run the built-in fixture and exit 0/1

Exit codes: 0 for a successful read (including "no matches"), 2 for bad
arguments or an unreadable file, 1 for a failed selftest.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
# Import the shared lossless parser from the sibling script. Running this file
# directly puts scripts/ first on sys.path; the insert also covers imports
# through a symlink or a different working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ini_index import parse_ini_bytes  # noqa: E402


def split_list(value: str | None) -> list[str]:
    """Split a comma-separated CLI value, dropping empty entries."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def matches(name: str, wanted: list[str], exact: bool) -> bool:
    """Whether ``name`` is in ``wanted``; an empty list matches everything."""
    if not wanted:
        return True
    if exact:
        return name in wanted
    lowered = name.lower()
    return any(lowered == item.lower() for item in wanted)


def extract(
    doc: dict, section_names: list[str], key_names: list[str], exact: bool
) -> list[dict]:
    """Filter a parsed INI document down to the requested sections/keys.

    A section is kept when it matches and (it has at least one matching key,
    or no key filter was given). Duplicate sections/keys stay separate.
    """
    out: list[dict] = []
    for section in doc.get("sections", []):
        if not matches(str(section.get("name", "")), section_names, exact):
            continue
        rows = [
            {
                "key": str(row.get("key", "")),
                "value": str(row.get("value", "")),
                "line": int(row.get("line", 0)),
            }
            for row in section.get("keys", [])
            if matches(str(row.get("key", "")), key_names, exact)
        ]
        if rows or not key_names:
            out.append(
                {
                    "name": str(section.get("name", "")),
                    "line": int(section.get("line", 0)),
                    "keys": rows,
                }
            )
    return out


def list_sections(doc: dict, section_names: list[str], exact: bool) -> list[dict]:
    """Return section names/lines, optionally filtered by ``--sections``."""
    return [
        {"name": str(section.get("name", "")), "line": int(section.get("line", 0))}
        for section in doc.get("sections", [])
        if matches(str(section.get("name", "")), section_names, exact)
    ]


def render_text(sections: list[dict], list_mode: bool) -> str:
    """Human-readable rendering: one section header, then its keys."""
    lines: list[str] = []
    for section in sections:
        lines.append(f"[{section['name']}] (line {section['line']})")
        if list_mode:
            continue
        for row in section.get("keys", []):
            lines.append(f"  {row['key']} = {row['value']}    (line {row['line']})")
    return "\n".join(lines)


def render_json(
    path: Path, sections: list[dict], list_mode: bool
) -> dict:
    """Stable JSON payload; ``count`` is keys normally, sections in list mode."""
    if list_mode:
        count = len(sections)
    else:
        count = sum(len(section.get("keys", [])) for section in sections)
    payload: dict = {
        "file": path.name,
        "count": count,
        "section_count": len(sections),
        "sections": sections,
    }
    if list_mode:
        payload["list_mode"] = True
    if count == 0:
        payload["message"] = "no matches"
    return payload


def _emit(text: str) -> None:
    """Print without crashing on a console codec that lacks a character."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "backslashreplace").decode("ascii"))


def selftest() -> int:
    """Fixture covering BOM, CRLF, duplicates, inline comments and empty values."""
    fixture = (
        "[SecA]\r\n"
        "Key1=one\r\n"
        "Key1=two\r\n"
        "Key2 = value ; note\r\n"
        "Key3=\r\n"
        "[SecB]\r\n"
        "Key1=three\r\n"
        "[SecA]\r\n"
        "Key4=four\r\n"
    )
    data = b"\xef\xbb\xbf" + fixture.encode("latin-1")
    doc = parse_ini_bytes(data, "fixture.ini")
    problems: list[str] = []

    def check(ok: bool, label: str) -> None:
        if not ok:
            problems.append(label)

    check(len(doc.get("sections", [])) == 3, "expected 3 section occurrences")
    first = doc["sections"][0]
    check(first["name"] == "SecA", "first section is SecA")
    check(first["line"] == 1, "first section line is 1")
    check(len(first["keys"]) == 4, "SecA has 4 keys")
    check(first["keys"][0]["value"] == "one", "Key1 first value")
    check(first["keys"][1]["value"] == "two", "Key1 duplicate value")
    check(first["keys"][2]["value"] == "value", "inline comment is stripped")
    check(first["keys"][2]["comment"] == "; note", "inline comment is kept")
    check(first["keys"][3]["value"] == "", "empty value is kept")
    check(doc["sections"][1]["name"] == "SecB", "second section is SecB")
    check(doc["sections"][2]["name"] == "SecA", "third section is duplicate SecA")
    check(doc["sections"][2]["line"] == 8, "duplicate section line is 8")

    both = extract(doc, ["seca"], ["key1"], exact=False)
    check(len(both) == 1, "only the first SecA carries Key1")
    check(sum(len(section["keys"]) for section in both) == 2, "2 Key1 rows in that SecA")
    check(
        len(extract(doc, [], ["key1"], exact=False)) == 2,
        "Key1 also matches SecB, so 2 sections",
    )
    check(
        sum(len(section["keys"]) for section in extract(doc, [], ["key1"], False)) == 3,
        "3 Key1 rows across all sections",
    )
    check(len(extract(doc, ["seca"], [], exact=False)) == 2, "duplicate SecA kept as 2")
    check(extract(doc, ["seca"], ["key1"], exact=True) == [], "exact is case-sensitive")
    check(len(extract(doc, ["SecA"], ["Key1"], exact=True)) == 1, "exact SecA keeps 1")
    check(len(extract(doc, ["Nope"], [], exact=False)) == 0, "unknown section is empty")
    check(len(extract(doc, [], ["Key4"], exact=False)) == 1, "Key4 found without section filter")
    check(len(list_sections(doc, [], False)) == 3, "list_sections returns 3")
    check(len(list_sections(doc, ["SecB"], False)) == 1, "list_sections filters SecB")

    payload = render_json(Path("fixture.ini"), both, False)
    check(payload["count"] == 2, "json count is 2 keys")
    check(payload["section_count"] == 1, "json section_count is 1")
    check(payload["file"] == "fixture.ini", "json file is the basename")
    check(json.loads(json.dumps(payload)) == payload, "json is round-trippable")

    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("selftest OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Extract selected sections/keys from one INI file. "
            "Read-only; parsing is shared with ini_index.py."
        )
    )
    parser.add_argument("--file", help="INI file to read (required unless --selftest)")
    parser.add_argument("--sections", default="", help="comma-separated section names")
    parser.add_argument("--keys", default="", help="comma-separated key names")
    parser.add_argument("--exact", action="store_true", help="case-sensitive matching")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument(
        "--list-sections", action="store_true", help="list section names and lines"
    )
    parser.add_argument("--selftest", action="store_true", help="run the built-in fixture")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if not args.file:
        parser.error("--file is required (or use --selftest)")
    if args.list_sections and args.keys:
        parser.error("--list-sections cannot be combined with --keys")

    path = Path(args.file)
    try:
        data = path.read_bytes()
    except OSError as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2

    doc = parse_ini_bytes(data, path.name)
    section_names = split_list(args.sections)
    key_names = split_list(args.keys)

    if args.list_sections:
        sections = list_sections(doc, section_names, args.exact)
    else:
        sections = extract(doc, section_names, key_names, args.exact)

    if args.json:
        _emit(json.dumps(render_json(path, sections, args.list_sections), ensure_ascii=False, indent=2))
        return 0

    if not sections:
        _emit("no matches")
        return 0
    _emit(render_text(sections, args.list_sections))
    return 0


if __name__ == "__main__":
    sys.exit(main())
