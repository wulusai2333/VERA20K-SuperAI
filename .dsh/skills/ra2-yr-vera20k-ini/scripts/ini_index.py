#!/usr/bin/env python3
"""Build a lossless structural index of the retail YR INI snapshot (stage 2A).

Design rules
------------
* latin-1 only: the retail snapshot is CP1252-ish bytes; latin-1 round-trips
  every byte, so no character is lost or silently replaced.
* Lossless: every section occurrence and every key line is kept in source
  order. Duplicate sections stay separate entries; duplicate keys stay
  separate key rows. Nothing is merged, overridden or normalised.
* Deterministic: no timestamps, fixed key order, ``indent=2``,
  ``ensure_ascii=False``, UTF-8 + LF output. Two runs over the same input
  produce byte-identical files; ``--check`` recomputes and compares.
* Only two interpretations are made:
  - section header: ``^\\s*\\[([^\\]]+)\\]\\s*(;.*)?$`` (name is stripped);
    a retail quirk fallback also accepts a trailing ``//`` comment, e.g.
    ``[MirageWH]\\t// Supposed to be a heat ray.``.
  - key line: split at the first ``=``; ``key`` is the left side stripped,
    ``raw`` is everything after ``=`` unchanged, ``value`` is ``raw`` up to
    the first ``;`` trimmed, ``comment`` is that ``;`` comment right-trimmed.
  - blank lines, full-line ``;`` comments and full-line ``//`` comments are
    ignored. Everything else is recorded in ``unparsed`` with line + text.
* Keys outside a section, and lines with an empty key (``=value``), are
  recorded as unparsed instead of being attached to an arbitrary section.

Output
------
``<out-dir>/<ini-basename>.json`` (e.g. ``rulesmd.ini.json``) for every
``*.ini`` plus ``<out-dir>/summary.json``.

CLI
---
``--retail-dir``, ``--out-dir``, ``--check`` (recompute and compare, exit 1 on
mismatch), ``--selftest`` (assert duplicate section/key, empty value, inline
comment, CRLF, BOM, latin-1 non-ASCII, determinism).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RETAIL_DIR = SKILL_DIR / "data" / "retail"
DEFAULT_OUT_DIR = SKILL_DIR / "data" / "index"

SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(;.*)?$")
SECTION_SLASH_RE = re.compile(r"^\s*\[([^\]]+)\]\s*//.*$")

# Stats that are summed into summary.json totals (all are per-file counts;
# unique_* are summed per file, not deduplicated across files).
STAT_FIELDS = (
    "sections",
    "unique_sections",
    "duplicate_sections",
    "keys",
    "unique_keys",
    "duplicate_keys",
    "empty_values",
    "inline_comments",
    "unparsed_lines",
)


def render_json(obj: object) -> str:
    """Canonical JSON text: stable key order, 2-space indent, UTF-8, trailing LF."""
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def display_path(path: Path) -> str:
    """Record a path without machine-specific prefixes when possible."""
    try:
        return path.resolve().relative_to(SKILL_DIR.resolve()).as_posix()
    except ValueError:
        return path.name


def parse_ini_bytes(data: bytes, name: str) -> dict:
    """Parse one INI file's bytes into the lossless per-file index object."""
    bom = data.startswith(b"\xef\xbb\xbf")
    payload = data[3:] if bom else data
    text = payload.decode("latin-1")
    crlf = b"\r\n" in data
    non_ascii = any(ord(ch) > 0x7F for ch in text)
    # Split on CR/LF only. Python's str.splitlines() also splits on U+0085
    # (NEL), which is byte 0x85 in the CP1252 retail text (an ellipsis); using
    # it would invent line breaks and shift every following line number.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if lines and lines[-1] == "":
        lines.pop()

    sections: list[dict] = []
    unparsed: list[dict] = []
    format_notes: list[dict] = []
    current: dict | None = None
    pair_counts: dict[tuple[str, str], int] = {}
    key_count = 0
    empty_values = 0
    inline_comments = 0

    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(";") or stripped.startswith("//"):
            continue

        header = SECTION_RE.match(line)
        if header is None:
            header = SECTION_SLASH_RE.match(line)
            if header is not None:
                format_notes.append(
                    {"line": lineno, "note": "section header carries a // comment"}
                )
        if header is not None:
            current = {"name": header.group(1).strip(), "line": lineno, "keys": []}
            sections.append(current)
            continue

        if "=" in line:
            left, raw = line.split("=", 1)
            key = left.strip()
            if not key:
                unparsed.append(
                    {"line": lineno, "text": line, "reason": "empty key before '='"}
                )
                continue
            if current is None:
                unparsed.append(
                    {"line": lineno, "text": line, "reason": "key outside any section"}
                )
                continue

            semicolon = raw.find(";")
            if semicolon >= 0:
                comment = raw[semicolon:].rstrip()
                value = raw[:semicolon].strip()
                inline_comments += 1
            else:
                comment = ""
                value = raw.strip()
            if value == "":
                empty_values += 1

            current["keys"].append(
                {
                    "key": key,
                    "key_lower": key.lower(),
                    "line": lineno,
                    "raw": raw,
                    "value": value,
                    "comment": comment,
                }
            )
            key_count += 1
            pair = (current["name"].lower(), key.lower())
            pair_counts[pair] = pair_counts.get(pair, 0) + 1
            continue

        unparsed.append(
            {
                "line": lineno,
                "text": line,
                "reason": "not a section header or key line",
            }
        )

    unique_sections = len({section["name"].lower() for section in sections})
    stats = {
        "sections": len(sections),
        "unique_sections": unique_sections,
        "duplicate_sections": len(sections) - unique_sections,
        "keys": key_count,
        "unique_keys": len(pair_counts),
        "duplicate_keys": key_count - len(pair_counts),
        "empty_values": empty_values,
        "inline_comments": inline_comments,
        "unparsed_lines": len(unparsed),
    }

    return {
        "file": name,
        "bytes": len(data),
        "lines": len(lines),
        "bom": bom,
        "crlf": crlf,
        "non_ascii": non_ascii,
        "stats": stats,
        "format_notes": format_notes,
        "sections": sections,
        "unparsed": unparsed,
    }


def sorted_inis(retail_dir: Path) -> list[Path]:
    return sorted(retail_dir.glob("*.ini"), key=lambda p: (p.name.lower(), p.name))


def make_summary(retail_dir: Path, docs: list[tuple[str, dict]]) -> dict:
    totals: dict[str, int] = {"files": len(docs), "lines": 0}
    for field in STAT_FIELDS:
        totals[field] = 0

    rows: list[dict] = []
    for _filename, doc in docs:
        row = {
            "file": doc["file"],
            "bytes": doc["bytes"],
            "lines": doc["lines"],
            "bom": doc["bom"],
            "crlf": doc["crlf"],
            "non_ascii": doc["non_ascii"],
        }
        for field in STAT_FIELDS:
            row[field] = doc["stats"][field]
            totals[field] += doc["stats"][field]
        totals["lines"] += doc["lines"]
        rows.append(row)

    return {
        "source": {"retail_dir": display_path(retail_dir), "encoding": "latin-1"},
        "totals": totals,
        "files": rows,
    }


def build_docs(retail_dir: Path) -> list[tuple[str, dict]]:
    return [
        (path.name + ".json", parse_ini_bytes(path.read_bytes(), path.name))
        for path in sorted_inis(retail_dir)
    ]


def write_index(retail_dir: Path, out_dir: Path) -> tuple[list[tuple[str, dict]], dict, list[str]]:
    docs = build_docs(retail_dir)
    summary = make_summary(retail_dir, docs)
    out_dir.mkdir(parents=True, exist_ok=True)

    expected = {filename for filename, _doc in docs} | {"summary.json"}
    removed: list[str] = []
    # Only clean stale per-file index JSON; never touch unrelated JSON (e.g.
    # data/MANIFEST.json if someone points --out-dir at data/).
    for stale in sorted(out_dir.glob("*.ini.json")):
        if stale.name not in expected:
            stale.unlink()
            removed.append(stale.name)

    for filename, doc in docs:
        (out_dir / filename).write_text(render_json(doc), encoding="utf-8", newline="\n")
    (out_dir / "summary.json").write_text(
        render_json(summary), encoding="utf-8", newline="\n"
    )
    return docs, summary, removed


def check_index(retail_dir: Path, out_dir: Path) -> list[str]:
    """Recompute in memory and compare with what is on disk; return problems."""
    docs = build_docs(retail_dir)
    expected = {filename: render_json(doc) for filename, doc in docs}
    expected["summary.json"] = render_json(make_summary(retail_dir, docs))

    problems: list[str] = []
    if not out_dir.is_dir():
        return [f"output directory missing: {out_dir}"]

    on_disk = {path.name: path for path in out_dir.glob("*.json")}
    for filename in sorted(set(expected) - set(on_disk)):
        problems.append(f"missing {filename}")
    for filename in sorted(set(on_disk) - set(expected)):
        problems.append(f"unexpected {filename}")
    for filename in sorted(set(expected) & set(on_disk)):
        actual = on_disk[filename].read_bytes().decode("utf-8")
        if actual != expected[filename]:
            problems.append(f"content differs: {filename}")
    return problems


def selftest() -> int:
    checks = 0

    def expect(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)

    try:
        with tempfile.TemporaryDirectory(prefix="ini_index_selftest_") as tmp:
            root = Path(tmp)
            retail = root / "retail"
            out1 = root / "out1"
            out2 = root / "out2"
            retail.mkdir()

            body = (
                "[Foo]\r\n"
                "Key=first\r\n"
                "Key=second ; inline note\r\n"
                "Empty=\r\n"
                "Note=caf\xe9 ; comment\r\n"
                "=oops\r\n"
                "junk line\r\n"
                "[Foo]\r\n"
                "Other=1\r\n"
            )
            (retail / "selftest.ini").write_bytes(
                b"\xef\xbb\xbf" + body.encode("latin-1")
            )
            (retail / "plain.ini").write_bytes(b"[Bar]\nValue=x\n")

            doc = parse_ini_bytes(
                (retail / "selftest.ini").read_bytes(), "selftest.ini"
            )
            stats = doc["stats"]

            expect(doc["bom"] is True, "BOM not detected")
            expect(doc["crlf"] is True, "CRLF not detected")
            expect(doc["non_ascii"] is True, "latin-1 non-ASCII not detected")
            expect(stats["sections"] == 2, f"sections={stats['sections']}")
            expect(stats["unique_sections"] == 1, "unique_sections")
            expect(stats["duplicate_sections"] == 1, "duplicate_sections")
            expect(stats["keys"] == 5, f"keys={stats['keys']}")
            expect(stats["unique_keys"] == 4, "unique_keys")
            expect(stats["duplicate_keys"] == 1, "duplicate_keys")
            expect(stats["empty_values"] == 1, "empty_values")
            expect(stats["inline_comments"] == 2, "inline_comments")
            expect(stats["unparsed_lines"] == 2, "unparsed_lines")

            sections = doc["sections"]
            expect(sections[0]["line"] == 1, "first section line")
            expect(sections[1]["line"] == 8, "duplicate section line")
            keys = sections[0]["keys"]
            expect([row["line"] for row in keys] == [2, 3, 4, 5], "key line numbers")
            expect(keys[1]["raw"] == "second ; inline note", "raw preserved")
            expect(keys[1]["value"] == "second", "inline comment stripped from value")
            expect(keys[1]["comment"] == "; inline note", "comment captured")
            expect(keys[1]["key_lower"] == "key", "key_lower")
            expect(keys[2]["key"] == "Empty" and keys[2]["value"] == "", "empty value")
            expect(keys[3]["value"] == "caf\xe9", "latin-1 value preserved")
            expect(keys[3]["comment"] == "; comment", "latin-1 comment captured")
            expect(sections[1]["keys"][0]["line"] == 9, "key after duplicate section")

            unparsed = doc["unparsed"]
            expect(unparsed[0]["line"] == 6, "empty-key line recorded")
            expect("empty key" in unparsed[0]["reason"], "empty-key reason")
            expect(unparsed[1]["line"] == 7, "junk line recorded")

            plain = parse_ini_bytes(
                (retail / "plain.ini").read_bytes(), "plain.ini"
            )
            expect(plain["bom"] is False, "plain BOM false")
            expect(plain["crlf"] is False, "plain CRLF false")
            expect(plain["non_ascii"] is False, "plain non_ascii false")
            expect(plain["stats"]["sections"] == 1, "plain sections")
            expect(plain["stats"]["keys"] == 1, "plain keys")

            docs1, summary1, _removed = write_index(retail, out1)
            docs2, summary2, _removed = write_index(retail, out2)
            expect(render_json(summary1) == render_json(summary2), "summary deterministic")
            for filename, _doc in docs1:
                expect(
                    (out1 / filename).read_bytes() == (out2 / filename).read_bytes(),
                    f"deterministic {filename}",
                )
            expect(check_index(retail, out1) == [], "check passes on fresh output")

            tampered = out1 / "selftest.ini.json"
            tampered.write_text(
                tampered.read_text(encoding="utf-8") + " ",
                encoding="utf-8",
                newline="\n",
            )
            expect(bool(check_index(retail, out1)), "check detects tampering")
    except AssertionError as exc:
        print(f"selftest: FAIL - {exc}")
        return 1

    print(f"selftest: PASS ({checks} assertions)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Index the retail YR INI snapshot losslessly."
    )
    parser.add_argument("--retail-dir", type=Path, default=DEFAULT_RETAIL_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--check",
        action="store_true",
        help="recompute and compare with out-dir; exit 1 on mismatch",
    )
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    if not args.retail_dir.is_dir():
        print(f"error: retail directory not found: {args.retail_dir}", file=sys.stderr)
        return 2
    inis = sorted_inis(args.retail_dir)
    if not inis:
        print(f"error: no *.ini files under {args.retail_dir}", file=sys.stderr)
        return 2

    if args.check:
        problems = check_index(args.retail_dir, args.out_dir)
        if problems:
            print(f"CHECK FAILED ({len(problems)} problem(s))")
            for problem in problems[:20]:
                print(f"  - {problem}")
            if len(problems) > 20:
                print(f"  ... {len(problems) - 20} more")
            return 1
        print(f"OK index matches: {len(inis)} INIs + summary.json under {args.out_dir}")
        return 0

    docs, summary, removed = write_index(args.retail_dir, args.out_dir)
    for _filename, doc in docs:
        stats = doc["stats"]
        print(
            f"{doc['file']}: sections={stats['sections']} keys={stats['keys']} "
            f"dup_sections={stats['duplicate_sections']} dup_keys={stats['duplicate_keys']} "
            f"empty={stats['empty_values']} inline={stats['inline_comments']} "
            f"unparsed={stats['unparsed_lines']}"
        )
    totals = summary["totals"]
    print(
        f"TOTAL: {totals['files']} files, {totals['lines']} lines, "
        f"{totals['sections']} sections, {totals['keys']} keys, "
        f"dup_sections={totals['duplicate_sections']}, dup_keys={totals['duplicate_keys']}, "
        f"empty={totals['empty_values']}, inline={totals['inline_comments']}, "
        f"unparsed={totals['unparsed_lines']}"
    )
    print(f"wrote {len(docs)} per-file JSON + summary.json to {args.out_dir}")
    if removed:
        print(f"removed {len(removed)} stale JSON file(s): {', '.join(removed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
