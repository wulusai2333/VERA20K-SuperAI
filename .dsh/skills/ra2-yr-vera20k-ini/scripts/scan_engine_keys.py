#!/usr/bin/env python3
"""Scan VERA20K's ``src/rules`` tree for INI key literals.

Stage-one scope: only call sites whose first argument is a string literal are
recorded. Dynamic keys (variables, constants, ``format!()``) are skipped on
purpose -- the JSON is evidence for "which keys does the engine read by name",
not a complete key list.

Output: ``data/vera20k/supported-keys-raw.json`` (key / reader / file / line
plus summary statistics). Standard library only; no network; read-only source.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SRC_ROOT = Path(os.environ.get("VERA20K_SRC", ""))
RULES_DIR = SRC_ROOT / "src" / "rules"
OUT_PATH = Path(__file__).resolve().parents[1] / "data" / "vera20k" / "supported-keys-raw.json"

# Same literal-call shape used by the stage-one recon; the extra group captures
# the reader name (e.g. read_string) so entries stay self-describing.
CALL_RE = re.compile(r'\.(read_[a-z0-9_]+)\s*\(\s*"([^"]+)"')


def is_test_file(path: Path) -> bool:
    name = path.name
    return name.endswith("_tests.rs") or name == "tests.rs"


def main() -> int:
    if not os.environ.get("VERA20K_SRC"):
        raise SystemExit("set VERA20K_SRC to the VERA20K source tree")
    if not RULES_DIR.is_dir():
        print(f"FAIL missing rules dir: {RULES_DIR}")
        return 1

    all_files = sorted(p for p in RULES_DIR.rglob("*.rs") if p.is_file())
    excluded = [p for p in all_files if is_test_file(p)]
    files = [p for p in all_files if not is_test_file(p)]

    entries: list[dict[str, object]] = []
    for path in files:
        rel = path.relative_to(SRC_ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in CALL_RE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            entries.append(
                {
                    "key": match.group(2),
                    "reader": match.group(1),
                    "file": rel,
                    "line": line,
                }
            )

    keys = Counter(e["key"] for e in entries)
    readers = Counter(e["reader"] for e in entries)
    by_file = Counter(e["file"] for e in entries)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_root": str(SRC_ROOT),
        "rules_dir": str(RULES_DIR),
        "pattern": r'\.read_[a-z0-9_]+\s*\(\s*"([^"]+)"',
        "note": "只有首参为字符串字面量的 .read_* 调用被记录；动态键不在本索引内。",
        "files_scanned": len(files),
        "files_excluded_as_tests": sorted(p.relative_to(SRC_ROOT).as_posix() for p in excluded),
        "entries_total": len(entries),
        "unique_keys": len(keys),
        "entries": entries,
        "stats": {
            "by_reader": dict(readers.most_common()),
            "by_key_top": dict(keys.most_common(100)),
            "by_file_top": dict(by_file.most_common(50)),
            "unique_keys": sorted(keys),
        },
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(
        "OK scan_engine_keys: "
        f"files={len(files)} excluded_tests={len(excluded)} "
        f"entries={len(entries)} unique_keys={len(keys)} -> {OUT_PATH}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
