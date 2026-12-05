#!/usr/bin/env python3
"""Verify the ra2-yr-vera20k-ini deliverables and data snapshot.

Checks (all must pass for exit 0):
  1. the skill lives at <repo>/.dsh/skills/ra2-yr-vera20k-ini
  2. every architecture/script file listed in REQUIRED_FILES exists
     (the reported count is len(REQUIRED_FILES))
  3. MANIFEST.json matches every source file under data/ (size + SHA256) and
     covers it; the derived data/index/, data/reports/ and data/modenc/ runs
     are excluded
  4. steam-source.json has 16/16 equal MIX hashes
  5. core 6 retail INIs equal the recorded lightning hashes
  6. data/retail holds 29 INIs and the manifest records them all
  7. data/ is git-ignored
  8. data/ is absent from git status
  9. supported-keys-raw.json has entries
 10. data/vera20k/docs holds 153 .md files
 11. SKILL.md has YAML frontmatter with name/description
 12. git status shows no changes under mod/ or maps/
 13. data/index/ holds 29 per-file JSON + summary.json, keys > 0, and every
     unparsed line is recorded with line/text (retail quirks are listed, not
     silently dropped)
 14. data/reports/key-coverage.json is self-consistent (retail = intersection
     + retail_only, engine = intersection + engine_only, intersection > 0) and
     matches a recomputation from the index and the engine key set
 15. data/modenc/flags.json + target-keys.json agree: parsed + no_template +
     failed == matched == target count, entries count == parsed, every entry
     carries key/title/pageid/params and matches its target, keys are unique,
     and the wikitext cache covers every parsed entry
  16. data/reports/field-catalog.json merges the retail index, the engine key
      scan and ModEnc flags into one sorted entry per key; the five provenance
      invariants hold, source refs resolve, counts agree with their sources,
      and references/01+02 carry the R/E/M legend and table markers
  17. scripts/lookup.py explains keys from the catalog (Verses = R+E+M,
      043f40bc-g = R only, --missing = 1815 official retail keys without a
      ModEnc page) and degrades to runtime_check=unavailable when asset.exe is
      absent instead of failing the lookup
  18. scripts/sections.py passes its selftest and a fixture extraction, and
      references/11-evidence-first-lookup.md contains no concrete unit/weapon
      names (the generic template stays decoupled)

Standard library only. Prints PASS/FAIL per check; exit 1 on any FAIL.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]


def find_repo_root() -> Path:
    """Locate the git root; .dsh/skills/<name> has the repo two levels up."""
    proc = subprocess.run(
        ["git", "-C", str(SKILL_DIR), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip())
    return SKILL_DIR.parents[2]


REPO_ROOT = find_repo_root()
DATA_DIR = SKILL_DIR / "data"
DATA_REL = DATA_DIR.relative_to(REPO_ROOT).as_posix()

REQUIRED_FILES = [
    "SKILL.md",
    "README.md",
    "docs/data-sources.md",
    "references/00-index.md",
    "references/01-syntax-and-load-order.md",
    "references/02-global-sections.md",
    "references/03-techno-types.md",
    "references/04-weapons-warheads.md",
    "references/05-artmd.md",
    "references/06-aimd.md",
    "references/07-vera20k-deltas.md",
    "references/08-map-ini.md",
    "references/11-evidence-first-lookup.md",
    "scripts/README.md",
    "scripts/build_field_catalog.py",
    "scripts/collect_data.ps1",
    "scripts/fetch_modenc.py",
    "scripts/ini_index.py",
    "scripts/lookup.py",
    "scripts/scan_engine_keys.py",
    "scripts/sections.py",
    "scripts/verify_data.py",
]

CORE6 = ("rulesmd.ini", "artmd.ini", "aimd.ini", "soundmd.ini", "evamd.ini", "thememd.ini")
EXPECTED_RETAIL_INIS = 29
EXPECTED_DOCS_MD = 153
# The skill's gate protects only the product dirs. Repo-wide cleanups under
# docs/ and tools/ are legitimate and must not fail this skill's own checks.
GIT_SCOPE_DIRS = ("mod/", "maps/")
# Stage 2A/2B derived outputs; they live under data/ but are not part of the
# collected snapshot recorded in MANIFEST.json. data/modenc/page-index.json is
# collected metadata and stays in the manifest; the fetch run under
# data/modenc/pages/ and its JSON/Markdown reports are derived.
DERIVED_PREFIXES = ("data/index/", "data/reports/")
DERIVED_MODENC_PREFIX = "data/modenc/pages/"
DERIVED_MODENC_FILES = (
    "data/modenc/target-keys.json",
    "data/modenc/flags.json",
    "data/modenc/fetch-report.md",
)
MODENC_TARGET_FIELDS = ("key", "title", "pageid", "url")
MODENC_ENTRY_FIELDS = ("key", "title", "pageid", "url", "params")
INDEX_STAT_FIELDS = (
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

RESULTS: list[tuple[bool, str, str]] = []


def record(ok: bool, name: str, detail: str = "") -> None:
    RESULTS.append((ok, name, detail))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def console_safe(text: str) -> str:
    """Escape characters the Windows console codec cannot encode (e.g. U+0092)."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def porcelain_lines() -> list[str]:
    proc = git("status", "--porcelain")
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def check_required_files() -> None:
    missing = [rel for rel in REQUIRED_FILES if not (SKILL_DIR / rel).is_file()]
    if missing:
        record(False, "files", "missing: " + ", ".join(missing))
    else:
        record(True, "files", f"{len(REQUIRED_FILES)}/{len(REQUIRED_FILES)} present")


def is_derived(rel: str) -> bool:
    return (
        rel.startswith(DERIVED_PREFIXES)
        or rel.startswith(DERIVED_MODENC_PREFIX)
        or rel in DERIVED_MODENC_FILES
    )


def data_files_on_disk() -> list[str]:
    files = []
    for path in DATA_DIR.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(SKILL_DIR).as_posix()
        if rel in ("data/MANIFEST.json", "data/MANIFEST.md"):
            continue
        if is_derived(rel):
            continue
        if ".staging/" in rel or rel.endswith("/.staging"):
            continue
        files.append(rel)
    return sorted(files)


def check_manifest() -> None:
    manifest_path = DATA_DIR / "MANIFEST.json"
    if not manifest_path.is_file():
        record(False, "manifest", "data/MANIFEST.json missing")
        return
    manifest = load_json(manifest_path)
    entries = manifest.get("entries", [])
    if not entries:
        record(False, "manifest", "no entries")
        return

    problems: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        rel = entry.get("path", "")
        seen.add(rel)
        path = SKILL_DIR / rel
        if not path.is_file():
            problems.append(f"missing {rel}")
            continue
        if path.stat().st_size != entry.get("bytes"):
            problems.append(f"size {rel}: {path.stat().st_size} != {entry.get('bytes')}")
        actual = sha256(path)
        if actual != str(entry.get("sha256", "")).lower():
            problems.append(f"sha256 {rel}")

    on_disk = set(data_files_on_disk())
    for rel in sorted(on_disk - seen):
        problems.append(f"not in manifest {rel}")
    for rel in sorted(seen - on_disk):
        problems.append(f"stale manifest entry {rel}")

    if problems:
        record(False, "manifest", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(True, "manifest", f"{len(entries)} entries match size+sha256 and cover data/")


def check_steam_source() -> None:
    path = DATA_DIR / "steam-source.json"
    if not path.is_file():
        record(False, "steam-source", "missing")
        return
    payload = load_json(path)
    mixes = payload.get("mixes", [])
    count = payload.get("count", len(mixes))
    unequal = [m.get("name") for m in mixes if not m.get("equal")]
    if count != 16 or len(mixes) != 16:
        record(False, "steam-source", f"count={count} mixes={len(mixes)} (want 16)")
    elif unequal:
        record(False, "steam-source", "unequal: " + ", ".join(str(n) for n in unequal))
    elif payload.get("all_equal") is not True:
        record(False, "steam-source", "all_equal is not true")
    else:
        record(True, "steam-source", "16/16 MIX Steam == GameData")


def check_core6() -> None:
    path = DATA_DIR / "crosscheck" / "hashes.json"
    if not path.is_file():
        record(False, "core6", "data/crosscheck/hashes.json missing")
        return
    payload = load_json(path)
    lightning = {f["name"].lower(): f for f in payload.get("lightning", {}).get("files", [])}
    problems: list[str] = []
    for name in CORE6:
        retail_path = DATA_DIR / "retail" / name
        if not retail_path.is_file():
            problems.append(f"{name}: retail missing")
            continue
        recorded = lightning.get(name)
        if recorded is None:
            problems.append(f"{name}: no lightning record")
            continue
        actual = sha256(retail_path)
        if actual != str(recorded.get("sha256", "")).lower():
            problems.append(f"{name}: retail {actual[:12]} != lightning {str(recorded.get('sha256'))[:12]}")
    if problems:
        record(False, "core6", "; ".join(problems))
    else:
        record(True, "core6", "6/6 retail == lightning")


def check_retail_count() -> None:
    retail = DATA_DIR / "retail"
    inis = sorted(retail.glob("*.ini")) if retail.is_dir() else []
    if len(inis) != EXPECTED_RETAIL_INIS:
        record(False, "retail-count", f"{len(inis)} INIs (want {EXPECTED_RETAIL_INIS})")
        return
    manifest = load_json(DATA_DIR / "MANIFEST.json")
    manifest_retail = [e for e in manifest.get("entries", []) if e.get("path", "").startswith("data/retail/")]
    disk_retail = sorted(p for p in retail.iterdir() if p.is_file())
    if len(manifest_retail) != len(disk_retail):
        record(
            False,
            "retail-count",
            f"manifest {len(manifest_retail)} != disk {len(disk_retail)}",
        )
    else:
        record(True, "retail-count", f"{len(inis)} INIs + log recorded ({len(manifest_retail)} entries)")


def check_location() -> None:
    actual = (SKILL_DIR.parent.parent.name, SKILL_DIR.parent.name, SKILL_DIR.name)
    expected = (".dsh", "skills", "ra2-yr-vera20k-ini")
    if actual != expected:
        record(False, "location", f"unexpected skill path: {SKILL_DIR}")
    else:
        record(True, "location", "skill lives at .dsh/skills/ra2-yr-vera20k-ini")


def check_gitignore() -> None:
    proc = git("check-ignore", "-q", f"{DATA_REL}/MANIFEST.json")
    if proc.returncode == 0:
        record(True, "gitignore", "data/ is ignored")
    else:
        record(False, "gitignore", "data/ is NOT ignored")


def check_git_status_data() -> None:
    hits = [line for line in porcelain_lines() if DATA_REL in line]
    if hits:
        record(False, "git-status-data", "data/ appears in git status: " + "; ".join(hits[:5]))
    else:
        record(True, "git-status-data", "data/ absent from git status")


def check_supported_keys() -> None:
    path = DATA_DIR / "vera20k" / "supported-keys-raw.json"
    if not path.is_file():
        record(False, "supported-keys", "missing")
        return
    payload = load_json(path)
    entries = payload.get("entries", [])
    total = payload.get("entries_total", len(entries))
    unique = payload.get("unique_keys", 0)
    if total <= 0 or len(entries) <= 0 or unique <= 0:
        record(False, "supported-keys", f"entries={len(entries)} total={total} unique={unique}")
    else:
        record(True, "supported-keys", f"{total} call sites / {unique} unique keys")


def check_docs() -> None:
    docs = DATA_DIR / "vera20k" / "docs"
    count = len(list(docs.rglob("*.md"))) if docs.is_dir() else 0
    if count != EXPECTED_DOCS_MD:
        record(False, "docs", f"{count} md files (want {EXPECTED_DOCS_MD})")
    elif not (docs / "_config.yml").is_file():
        record(False, "docs", "_config.yml missing")
    else:
        record(True, "docs", f"{count} md + _config.yml")


def check_frontmatter() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        record(False, "frontmatter", "SKILL.md does not start with ---")
        return
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        record(False, "frontmatter", "unterminated frontmatter")
        return
    block = lines[1:end]
    if "name: ra2-yr-vera20k-ini" not in block:
        record(False, "frontmatter", "name missing/wrong")
        return
    desc_index = next((i for i, line in enumerate(block) if line.startswith("description:")), None)
    if desc_index is None:
        record(False, "frontmatter", "description missing")
        return
    if desc_index + 1 < len(block) and block[desc_index + 1].startswith((" ", "\t")):
        record(False, "frontmatter", "description is not a single line")
        return
    record(True, "frontmatter", "name + single-line description")


def check_git_scope() -> None:
    offenders: list[str] = []
    for line in porcelain_lines():
        raw = line[3:].strip()
        if " -> " in raw:
            paths = [part.strip() for part in raw.split(" -> ")]
        else:
            paths = [raw]
        for path in paths:
            cleaned = path.strip('"')
            if cleaned.startswith(GIT_SCOPE_DIRS):
                offenders.append(cleaned)
    if offenders:
        record(False, "git-scope", "changes under protected product dirs: " + ", ".join(offenders[:10]))
    else:
        record(True, "git-scope", "mod/, maps/ unchanged")


def check_index() -> None:
    """Stage 2A: the lossless per-file index and its summary exist and agree."""
    index_dir = DATA_DIR / "index"
    summary_path = index_dir / "summary.json"
    retail = DATA_DIR / "retail"
    inis = sorted(retail.glob("*.ini")) if retail.is_dir() else []
    if not summary_path.is_file():
        record(False, "index", "data/index/summary.json missing (run ini_index.py)")
        return

    summary = load_json(summary_path)
    totals = summary.get("totals", {})
    problems: list[str] = []
    actual = sorted(p.name for p in index_dir.glob("*.json") if p.name != "summary.json")
    expected = sorted(path.name + ".json" for path in inis)
    if actual != expected:
        problems.append(f"index files {len(actual)} != {len(expected)} (want {len(inis)} INIs)")
    if len(summary.get("files", [])) != len(inis):
        problems.append(f"summary.files {len(summary.get('files', []))} != {len(inis)}")
    if not isinstance(totals.get("keys"), int) or totals.get("keys", 0) <= 0:
        problems.append("summary totals.keys <= 0")

    sums = {field: 0 for field in INDEX_STAT_FIELDS}
    lines_sum = 0
    unparsed_all: list[str] = []
    for ini in inis:
        doc_path = index_dir / (ini.name + ".json")
        if not doc_path.is_file():
            continue
        doc = load_json(doc_path)
        stats = doc.get("stats", {})
        sections = doc.get("sections", [])
        key_rows = sum(len(section.get("keys", [])) for section in sections)
        if stats.get("keys") != key_rows:
            problems.append(
                f"{doc_path.name}: stats.keys {stats.get('keys')} != {key_rows} rows"
            )
        unparsed = doc.get("unparsed", [])
        if stats.get("unparsed_lines") != len(unparsed):
            problems.append(f"{doc_path.name}: stats.unparsed_lines != unparsed[] length")
        for entry in unparsed:
            line = entry.get("line")
            text = entry.get("text")
            if not isinstance(line, int) or not isinstance(text, str):
                problems.append(f"{doc_path.name}: malformed unparsed entry {entry!r}")
                continue
            unparsed_all.append(f"{doc.get('file', doc_path.name)}:{line} {text.strip()[:60]}")
        for field in INDEX_STAT_FIELDS:
            value = stats.get(field)
            if not isinstance(value, int):
                problems.append(f"{doc_path.name}: stats.{field} missing/not int")
            else:
                sums[field] += value
        lines_sum += doc.get("lines", 0)

    for field, expected_sum in sums.items():
        if totals.get(field) != expected_sum:
            problems.append(f"summary totals.{field} {totals.get(field)} != {expected_sum}")
    if totals.get("lines") != lines_sum:
        problems.append(f"summary totals.lines {totals.get('lines')} != {lines_sum}")

    if problems:
        record(False, "index", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
        return

    detail = (
        f"{len(inis)} indexes, {totals['sections']} sections, {totals['keys']} keys; "
        f"dup_sections={totals['duplicate_sections']}, "
        f"dup_keys={totals['duplicate_keys']}, "
        f"empty={totals['empty_values']}, inline={totals['inline_comments']}, "
        f"unparsed={totals['unparsed_lines']}"
    )
    if unparsed_all:
        detail += " | unparsed: " + "; ".join(unparsed_all)
    record(True, "index", detail)


def check_coverage() -> None:
    """Stage 2A: key-coverage report is self-consistent and freshly recomputable."""
    report_path = DATA_DIR / "reports" / "key-coverage.json"
    md_path = DATA_DIR / "reports" / "key-coverage.md"
    if not report_path.is_file():
        record(False, "coverage", "data/reports/key-coverage.json missing (run lookup.py --coverage)")
        return

    report = load_json(report_path)
    problems: list[str] = []
    if not md_path.is_file():
        problems.append("key-coverage.md missing")

    retail_unique = report.get("retail_unique")
    engine_unique = report.get("engine_unique")
    intersection = report.get("intersection")
    retail_only = (report.get("retail_only") or {}).get("count")
    engine_only = (report.get("engine_only") or {}).get("count")
    counters = (retail_unique, engine_unique, intersection, retail_only, engine_only)
    if not all(isinstance(value, int) for value in counters):
        problems.append("report is missing integer counters")
    else:
        if retail_unique != intersection + retail_only:
            problems.append(
                f"retail_unique {retail_unique} != intersection {intersection} "
                f"+ retail_only {retail_only}"
            )
        if engine_unique != intersection + engine_only:
            problems.append(
                f"engine_unique {engine_unique} != intersection {intersection} "
                f"+ engine_only {engine_only}"
            )
        if intersection <= 0:
            problems.append("intersection <= 0")

        index_paths = sorted(
            p for p in (DATA_DIR / "index").glob("*.json") if p.name != "summary.json"
        )
        engine_path = DATA_DIR / "vera20k" / "supported-keys-raw.json"
        if not index_paths:
            problems.append("index JSON missing; cannot recompute coverage")
        elif not engine_path.is_file():
            problems.append("supported-keys-raw.json missing; cannot recompute coverage")
        else:
            retail_keys: set[str] = set()
            for path in index_paths:
                doc = load_json(path)
                for section in doc.get("sections", []):
                    for row in section.get("keys", []):
                        key = row.get("key_lower") or str(row.get("key", "")).lower()
                        if key:
                            retail_keys.add(key)
            engine_payload = load_json(engine_path)
            engine_keys = {
                str(entry.get("key", "")).lower()
                for entry in engine_payload.get("entries", [])
                if entry.get("key")
            }
            recomputed = {
                "retail_unique": len(retail_keys),
                "engine_unique": len(engine_keys),
                "intersection": len(retail_keys & engine_keys),
                "retail_only": len(retail_keys - engine_keys),
                "engine_only": len(engine_keys - retail_keys),
            }
            reported_counts = {
                "retail_unique": retail_unique,
                "engine_unique": engine_unique,
                "intersection": intersection,
                "retail_only": retail_only,
                "engine_only": engine_only,
            }
            for name, actual_value in recomputed.items():
                if reported_counts[name] != actual_value:
                    problems.append(
                        f"{name} reported {reported_counts[name]} "
                        f"!= recomputed {actual_value}"
                    )
            groups = (report.get("engine_only") or {}).get("by_reader_group") or {}
            group_sum = sum(
                payload.get("count", 0)
                for payload in groups.values()
                if isinstance(payload, dict)
            )
            if group_sum != engine_only:
                problems.append(
                    f"engine_only groups sum {group_sum} != engine_only {engine_only}"
                )

    if problems:
        record(False, "coverage", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(
            True,
            "coverage",
            f"retail={retail_unique} engine={engine_unique} "
            f"intersection={intersection} retail_only={retail_only} "
            f"engine_only={engine_only}",
        )


def check_modenc() -> None:
    """Stage 2B: ModEnc {{Flag}} fetch/parse outputs agree with their targets."""
    modenc = DATA_DIR / "modenc"
    flags_path = modenc / "flags.json"
    targets_path = modenc / "target-keys.json"
    if not flags_path.is_file():
        record(False, "modenc", "data/modenc/flags.json missing (run fetch_modenc.py)")
        return
    if not targets_path.is_file():
        record(False, "modenc", "data/modenc/target-keys.json missing (run fetch_modenc.py)")
        return

    flags = load_json(flags_path)
    target_doc = load_json(targets_path)
    problems: list[str] = []

    targets = target_doc.get("targets")
    if not isinstance(targets, list):
        targets = []
        problems.append("target-keys.json targets is not a list")
    target_keys = flags.get("target_keys")
    matched = flags.get("matched")
    parsed = flags.get("parsed")
    no_template = flags.get("no_template")
    failed = flags.get("failed")
    counters = (target_keys, matched, parsed, no_template, failed)
    if not all(isinstance(value, int) and value >= 0 for value in counters):
        record(False, "modenc", "flags.json counters missing or not non-negative ints")
        return

    if parsed + no_template + failed != matched:
        problems.append(
            f"parsed {parsed} + no_template {no_template} + failed {failed} != matched {matched}"
        )
    if target_keys != len(targets):
        problems.append(f"target_keys {target_keys} != targets[] length {len(targets)}")
    if target_keys <= 0:
        problems.append("target_keys <= 0")
    if matched != target_keys:
        problems.append(f"matched {matched} != target_keys {target_keys} (incomplete run?)")

    entries = flags.get("entries")
    if not isinstance(entries, dict):
        problems.append("entries is not an object")
        entries = {}
    if len(entries) != parsed:
        problems.append(f"entries {len(entries)} != parsed {parsed}")

    key_order = list(entries)
    if key_order != sorted(key_order):
        problems.append("entries keys are not sorted")

    target_by_key: dict[str, dict] = {}
    for target in targets:
        if not isinstance(target, dict):
            problems.append(f"malformed target {target!r}")
            continue
        key = target.get("key")
        if not isinstance(key, str) or not key:
            problems.append(f"target without key: {target!r}")
            continue
        if key in target_by_key:
            problems.append(f"duplicate target key {key}")
        target_by_key[key] = target
        for field in MODENC_TARGET_FIELDS:
            if field not in target:
                problems.append(f"target {key} missing {field}")
    if list(target_by_key) != sorted(target_by_key):
        problems.append("targets are not sorted by key")

    for key, entry in entries.items():
        if not isinstance(entry, dict):
            problems.append(f"entry {key} is not an object")
            continue
        if entry.get("key") != key:
            problems.append(f"entry {key} repeats a different key {entry.get('key')!r}")
        for field in MODENC_ENTRY_FIELDS:
            if field not in entry:
                problems.append(f"entry {key} missing {field}")
        if not isinstance(entry.get("pageid"), int):
            problems.append(f"entry {key} pageid is not an int")
        if not isinstance(entry.get("params"), dict):
            problems.append(f"entry {key} params is not an object")
        target = target_by_key.get(key)
        if target is None:
            problems.append(f"entry {key} has no target")
        elif (
            entry.get("title") != target.get("title")
            or entry.get("pageid") != target.get("pageid")
        ):
            problems.append(f"entry {key} does not match its target title/pageid")

    unmatched = flags.get("unmatched_keys")
    if not isinstance(unmatched, list):
        problems.append("unmatched_keys is not a list")
    else:
        if unmatched != sorted(unmatched):
            problems.append("unmatched_keys are not sorted")
        if len(unmatched) != failed:
            problems.append(f"unmatched_keys {len(unmatched)} != failed {failed}")
        outside_targets = set(unmatched) - set(target_by_key)
        if outside_targets:
            problems.append(
                "unmatched_keys outside targets: " + ", ".join(sorted(outside_targets)[:5])
            )
        overlap_entries = set(unmatched) & set(entries)
        if overlap_entries:
            problems.append(
                "unmatched_keys overlap entries: " + ", ".join(sorted(overlap_entries)[:5])
            )

    pages_dir = modenc / "pages"
    cache_count = len(list(pages_dir.glob("*.wikitext"))) if pages_dir.is_dir() else 0
    if cache_count < parsed:
        problems.append(f"wikitext cache {cache_count} < parsed {parsed}")
    else:
        for key, entry in entries.items():
            if not isinstance(entry, dict):
                continue
            pageid = entry.get("pageid")
            if isinstance(pageid, int) and not (pages_dir / f"{pageid}.wikitext").is_file():
                problems.append(f"cache missing for {key} (pageid {pageid})")
                break

    if problems:
        record(False, "modenc", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(
            True,
            "modenc",
            f"{target_keys} targets, parsed={parsed}, no_template={no_template}, "
            f"failed={failed}, unmatched={len(unmatched) if isinstance(unmatched, list) else '?'}, "
            f"cached={cache_count}",
        )


def _split_ref(ref: str) -> tuple[str, int] | None:
    path, _, raw_line = ref.rpartition(":")
    try:
        line = int(raw_line)
    except ValueError:
        return None
    return path, line


def check_catalog() -> None:
    """Stage 2C: field catalog provenance, invariants and reference tables."""
    catalog_path = DATA_DIR / "reports" / "field-catalog.json"
    if not catalog_path.is_file():
        record(False, "catalog", "data/reports/field-catalog.json missing (run build_field_catalog.py)")
        return
    try:
        payload = load_json(catalog_path)
    except (OSError, json.JSONDecodeError) as exc:
        record(False, "catalog", f"cannot read catalog: {exc}")
        return
    entries = payload.get("entries")
    if not isinstance(entries, list) or not entries:
        record(False, "catalog", "catalog has no entries")
        return

    problems: list[str] = []

    # --- Recompute the three sources -------------------------------------
    retail_keys: set[str] = set()
    line_counts: dict[str, int] = {}
    index_dir = DATA_DIR / "index"
    index_paths = sorted(p for p in index_dir.glob("*.json") if p.name != "summary.json")
    for path in index_paths:
        doc = load_json(path)
        file_name = str(doc.get("file", ""))
        try:
            line_counts[file_name] = int(doc.get("lines", 0) or 0)
        except (TypeError, ValueError):
            line_counts[file_name] = 0
        for section in doc.get("sections", []):
            for row in section.get("keys", []):
                key_lower = str(row.get("key_lower") or str(row.get("key", "")).lower())
                if key_lower:
                    retail_keys.add(key_lower)

    engine_path = DATA_DIR / "vera20k" / "supported-keys-raw.json"
    engine_payload = load_json(engine_path) if engine_path.is_file() else {}
    engine_keys: set[str] = set()
    engine_refs: set[tuple[str, int]] = set()
    for entry in engine_payload.get("entries", []):
        key = str(entry.get("key", "")).lower()
        if key:
            engine_keys.add(key)
        file_name = str(entry.get("file", ""))
        try:
            line = int(entry.get("line", 0) or 0)
        except (TypeError, ValueError):
            continue
        if file_name and line > 0:
            engine_refs.add((file_name, line))

    flags_path = DATA_DIR / "modenc" / "flags.json"
    flags = load_json(flags_path) if flags_path.is_file() else {}
    modenc_entries = flags.get("entries") if isinstance(flags.get("entries"), dict) else {}
    union = retail_keys | engine_keys | set(modenc_entries)
    if len(entries) != len(union):
        problems.append(f"entries {len(entries)} != retail∪engine∪modenc {len(union)}")

    statuses = (
        "retail_and_engine",
        "retail_only",
        "engine_only",
        "modenc_only",
        "unknown",
    )
    official_statuses = {"retail_and_engine", "retail_only"}
    status_counts: Counter = Counter()
    kind_counts: Counter = Counter()
    marker_counts: Counter = Counter()
    extension_counts: Counter = Counter()
    lower_keys: list[str] = []

    for entry in entries:
        key_lower = str(entry.get("key_lower", ""))
        lower_keys.append(key_lower)
        key = key_lower or "?"
        status = entry.get("status")
        official = entry.get("official_retail")
        retail = entry.get("retail") if isinstance(entry.get("retail"), dict) else {}
        engine = entry.get("engine") if isinstance(entry.get("engine"), dict) else {}
        modenc = entry.get("modenc") if isinstance(entry.get("modenc"), dict) else {}
        markers = entry.get("markers")
        if not isinstance(markers, list):
            problems.append(f"{key}: markers is not a list")
            markers = []

        if status not in statuses:
            problems.append(f"{key}: unknown status {status!r}")
        status_counts[status] += 1
        kind_counts[entry.get("kind")] += 1

        # 1. official_retail == retail status.
        if official is not (status in official_statuses):
            problems.append(f"invariant1 {key}: official={official!r} status={status!r}")

        # 2. Non-official entries carry no retail values.
        if "value" in retail:
            problems.append(f"invariant2 {key}: retail.value exists")
        if official:
            if retail.get("present") is not True:
                problems.append(f"invariant2 {key}: official but retail.present != true")
            if not isinstance(retail.get("occurrences"), int) or retail["occurrences"] <= 0:
                problems.append(f"invariant2 {key}: official but occurrences <= 0")
            samples = retail.get("samples")
            if not isinstance(samples, list) or not samples or len(samples) > 5:
                problems.append(f"invariant2 {key}: official but samples missing/>5")
            else:
                for sample in samples:
                    if not isinstance(sample, dict):
                        problems.append(f"invariant2 {key}: malformed sample")
                        continue
                    for field in ("file", "line", "section", "value"):
                        if field not in sample:
                            problems.append(f"invariant2 {key}: sample missing {field}")
                    sample_file = str(sample.get("file", ""))
                    try:
                        sample_line = int(sample.get("line", 0) or 0)
                    except (TypeError, ValueError):
                        sample_line = 0
                    if sample_file not in line_counts:
                        problems.append(f"invariant2 {key}: sample file {sample_file!r} missing")
                    elif not (1 <= sample_line <= line_counts[sample_file]):
                        problems.append(f"invariant2 {key}: sample line out of range")
            for field in ("files", "sections"):
                if not isinstance(retail.get(field), list) or not retail[field]:
                    problems.append(f"invariant2 {key}: retail.{field} empty")
        else:
            if retail.get("present") is not False:
                problems.append(f"invariant2 {key}: official=false but retail.present")
            if retail.get("occurrences") or retail.get("files") or retail.get("sections"):
                problems.append(f"invariant2 {key}: official=false but retail counters")
            if retail.get("samples"):
                problems.append(f"invariant2 {key}: official=false but retail.samples")

        # 3. modenc.default stays in the modenc namespace.
        if "default" in retail:
            problems.append(f"invariant3 {key}: retail.default exists")
        if "default" in entry or "value" in entry:
            problems.append(f"invariant3 {key}: entry root carries default/value")
        if "default" in engine:
            problems.append(f"invariant3 {key}: engine.default exists")

        # 4. Every source ref resolves.
        sources = entry.get("sources")
        if not isinstance(sources, list):
            problems.append(f"invariant4 {key}: sources is not a list")
            sources = []
        kinds = set()
        for source in sources:
            if not isinstance(source, dict):
                problems.append(f"invariant4 {key}: malformed source")
                continue
            kind = source.get("kind")
            kinds.add(kind)
            ref = str(source.get("ref", ""))
            if not source.get("authority"):
                problems.append(f"invariant4 {key}: source without authority")
            if kind == "retail":
                parsed = _split_ref(ref)
                if parsed is None or not parsed[0].startswith("data/retail/"):
                    problems.append(f"invariant4 {key}: bad retail ref {ref!r}")
                    continue
                name = parsed[0][len("data/retail/"):]
                if name not in line_counts:
                    problems.append(f"invariant4 {key}: retail file {name!r} missing")
                elif not (1 <= parsed[1] <= line_counts[name]):
                    problems.append(f"invariant4 {key}: retail line {parsed[1]} out of range")
            elif kind == "engine":
                parsed = _split_ref(ref)
                if parsed is None or parsed not in engine_refs:
                    problems.append(f"invariant4 {key}: engine ref not in scan {ref!r}")
            elif kind == "modenc":
                if not ref.startswith("https://modenc.renegadeprojects.com/"):
                    problems.append(f"invariant4 {key}: modenc ref not a URL {ref!r}")
            else:
                problems.append(f"invariant4 {key}: unknown source kind {kind!r}")
        if official and "retail" not in kinds:
            problems.append(f"invariant4 {key}: official without retail source")
        if engine.get("read") and "engine" not in kinds:
            problems.append(f"invariant4 {key}: engine.read without engine source")
        if modenc.get("documented") and "modenc" not in kinds:
            problems.append(f"invariant4 {key}: documented without modenc source")

        # 5. markers are exactly derived from R/E/M.
        expected_markers = []
        if official:
            expected_markers.append("R")
        if engine.get("read"):
            expected_markers.append("E")
        if modenc.get("documented"):
            expected_markers.append("M")
        if markers != expected_markers:
            problems.append(f"invariant5 {key}: markers {markers!r} != {expected_markers!r}")
        for marker in markers:
            marker_counts[marker] += 1

        # Auxiliary structural checks.
        if entry.get("kind") not in ("field", "registry_index"):
            problems.append(f"{key}: unknown kind {entry.get('kind')!r}")
        is_numeric = bool(re.fullmatch(r"[0-9]+", key_lower))
        if is_numeric is not (entry.get("kind") == "registry_index"):
            problems.append(f"{key}: registry_index kind does not match numeric key")
        readers = engine.get("readers")
        if not isinstance(readers, list):
            problems.append(f"{key}: engine.readers is not a list")
            readers = []
        if engine.get("read") is not bool(readers):
            problems.append(f"{key}: engine.read != bool(readers)")
        names = [str(reader.get("reader", "")) for reader in readers if isinstance(reader, dict)]
        if any(not isinstance(reader, dict) or not reader.get("file") or not reader.get("line") for reader in readers):
            problems.append(f"{key}: malformed engine reader")
        if status != "engine_only" or not readers:
            extension = None
        elif any(name.startswith("read_ares_") for name in names):
            extension = "ares"
        elif any(name.startswith("read_phobos_") for name in names):
            extension = "phobos"
        else:
            extension = "engine_unclassified"
        if engine.get("extension") != extension:
            problems.append(f"{key}: extension {engine.get('extension')!r} != {extension!r}")
        if engine.get("extension") is not None and status != "engine_only":
            problems.append(f"{key}: non-engine_only key carries an extension")
        if status == "engine_only" and extension is None:
            problems.append(f"{key}: engine_only key without extension")
        if extension is not None:
            extension_counts[extension] += 1
        if modenc.get("documented"):
            if not str(modenc.get("url", "")).startswith("https://modenc.renegadeprojects.com/"):
                problems.append(f"{key}: modenc.documented without URL")
            if not isinstance(modenc.get("pageid"), int):
                problems.append(f"{key}: modenc.pageid is not an int")
            for field in ("default", "values"):
                cleaned_field = modenc.get(field)
                raw_field = modenc.get(f"{field}_raw")
                if field not in modenc or f"{field}_raw" not in modenc:
                    problems.append(f"{key}: modenc.{field}/_raw missing")
                    continue
                if cleaned_field is not None:
                    if not isinstance(cleaned_field, str):
                        problems.append(f"{key}: modenc.{field} is not a string")
                        continue
                    if len(cleaned_field) > 120:
                        problems.append(f"{key}: modenc.{field} longer than 120 chars")
                    if re.search(r"&(?:[a-zA-Z]+|#\d+);", cleaned_field):
                        problems.append(
                            f"{key}: modenc.{field} still carries an HTML entity"
                        )
                    for token in ("[[", "{{", "<"):
                        if token in cleaned_field:
                            problems.append(
                                f"{key}: modenc.{field} still contains {token!r}"
                            )
                if raw_field is not None and not isinstance(raw_field, str):
                    problems.append(f"{key}: modenc.{field}_raw is not a string")
        else:
            for field in ("default", "default_raw", "values", "values_raw"):
                if modenc.get(field) is not None:
                    problems.append(f"{key}: undocumented modenc carries {field}")
        if entry.get("fa2") != {"documented": False, "hint": None}:
            problems.append(f"{key}: fa2 must stay unparsed")
        if entry.get("value_authority") != ("official_retail" if official else "none"):
            problems.append(f"{key}: wrong value_authority")
        if entry.get("explanation_authority") != (
            "community_modenc" if modenc.get("documented") else "none"
        ):
            problems.append(f"{key}: wrong explanation_authority")

    if lower_keys != sorted(lower_keys):
        problems.append("entries are not sorted by key_lower")
    if len(set(lower_keys)) != len(lower_keys):
        problems.append("duplicate key_lower entries")

    # --- Summary agrees with the recomputed sources -----------------------
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    expected_status = {status: status_counts.get(status, 0) for status in statuses}
    if summary.get("status") != expected_status:
        problems.append(f"summary.status {summary.get('status')} != {expected_status}")
    expected_kind = {
        "field": kind_counts.get("field", 0),
        "registry_index": kind_counts.get("registry_index", 0),
    }
    if summary.get("kind") != expected_kind:
        problems.append(f"summary.kind {summary.get('kind')} != {expected_kind}")
    if summary.get("entries") != len(entries):
        problems.append("summary.entries mismatch")
    if summary.get("official_retail") != len(retail_keys):
        problems.append("summary.official_retail != retail unique keys")
    if summary.get("engine_read") != len(engine_keys):
        problems.append("summary.engine_read != engine unique keys")
    if summary.get("modenc_documented") != len(modenc_entries):
        problems.append("summary.modenc_documented != flags entries")
    marker_summary = summary.get("markers") if isinstance(summary.get("markers"), dict) else {}
    if marker_summary.get("R") != marker_counts.get("R", 0):
        problems.append("summary.markers.R mismatch")
    if marker_summary.get("E") != marker_counts.get("E", 0):
        problems.append("summary.markers.E mismatch")
    if marker_summary.get("M") != marker_counts.get("M", 0):
        problems.append("summary.markers.M mismatch")
    expected_extension = {
        extension: extension_counts.get(extension, 0)
        for extension in ("ares", "phobos", "engine_unclassified")
    }
    if summary.get("extension") != expected_extension:
        problems.append(
            f"summary.extension {summary.get('extension')} != {expected_extension}"
        )
    inputs = payload.get("inputs") if isinstance(payload.get("inputs"), dict) else {}
    if (inputs.get("retail") or {}).get("unique_keys") != len(retail_keys):
        problems.append("inputs.retail.unique_keys mismatch")
    if (inputs.get("engine") or {}).get("unique_keys") != len(engine_keys):
        problems.append("inputs.engine.unique_keys mismatch")
    if (inputs.get("modenc") or {}).get("documented") != len(modenc_entries):
        problems.append("inputs.modenc.documented mismatch")
    text = catalog_path.read_text(encoding="utf-8")
    if "generated_at" in text or '"timestamp"' in text:
        problems.append("catalog contains a timestamp")

    # --- references/01 and references/02 carry legend + tables -----------
    reference_texts = {}
    for rel in ("references/01-syntax-and-load-order.md", "references/02-global-sections.md"):
        path = SKILL_DIR / rel
        if not path.is_file():
            problems.append(f"{rel} missing")
            continue
        content = path.read_text(encoding="utf-8")
        reference_texts[rel] = content
        for marker in ("R", "E", "M"):
            if f"`{marker}`" not in content:
                problems.append(f"{rel} missing legend marker `{marker}`")
        if "\n| " not in content:
            problems.append(f"{rel} has no table")
    reference02 = reference_texts.get("references/02-global-sections.md", "")
    if "| Key |" not in reference02:
        problems.append("references/02 missing global section table header")
    for line in reference02.splitlines():
        if re.match(r"^\| `[0-9]+` \|", line):
            problems.append("references/02 mixes a registry_index numeric key")
            break

    if problems:
        record(False, "catalog", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(
            True,
            "catalog",
            f"{len(entries)} entries; "
            + ", ".join(f"{status}={expected_status[status]}" for status in statuses)
            + f"; registry_index={expected_kind['registry_index']}; "
            f"engine={len(engine_keys)}; modenc={len(modenc_entries)}; "
            f"extension="
            + ",".join(
                f"{name}={expected_extension[name]}"
                for name in ("ares", "phobos", "engine_unclassified")
            )
            + f"; unexplained retail={summary.get('markers', {}).get('R_without_explanation')}",
        )


def check_lookup() -> None:
    """Stage 2E: lookup.py explains keys and degrades gracefully without asset.exe."""
    script = SKILL_DIR / "scripts" / "lookup.py"

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def payload_of(proc: subprocess.CompletedProcess[str], label: str) -> dict:
        if proc.returncode != 0:
            problems.append(f"{label}: exit {proc.returncode}")
            return {}
        try:
            parsed = json.loads(proc.stdout)
        except json.JSONDecodeError:
            problems.append(f"{label}: stdout is not JSON")
            return {}
        return parsed if isinstance(parsed, dict) else {}

    problems: list[str] = []
    missing_count = 0

    verses = payload_of(run("--key", "Verses", "--json"), "lookup --key Verses")
    summary = verses.get("key_summary")
    if not isinstance(summary, dict):
        problems.append("Verses: key_summary missing")
        summary = {}
    if summary.get("markers") != ["R", "E", "M"]:
        problems.append(f"Verses: markers {summary.get('markers')!r} != ['R','E','M']")
    modenc = summary.get("modenc") if isinstance(summary.get("modenc"), dict) else {}
    if modenc.get("documented") is not True:
        problems.append("Verses: modenc.documented is not true")
    engine = summary.get("engine") if isinstance(summary.get("engine"), dict) else {}
    readers = engine.get("readers")
    if not isinstance(readers, list) or not readers:
        problems.append("Verses: engine.readers is empty")
    sources = summary.get("sources")
    kinds = {
        source.get("kind") for source in sources if isinstance(source, dict)
    } if isinstance(sources, list) else set()
    for kind in ("retail", "engine", "modenc"):
        if kind not in kinds:
            problems.append(f"Verses: sources missing {kind}")

    unexplained = payload_of(
        run("--key", "043f40bc-g", "--json"), "lookup --key 043f40bc-g"
    )
    summary = unexplained.get("key_summary")
    if not isinstance(summary, dict):
        problems.append("043f40bc-g: key_summary missing")
        summary = {}
    if summary.get("markers") != ["R"]:
        problems.append(f"043f40bc-g: markers {summary.get('markers')!r} != ['R']")
    if summary.get("explanation_authority") != "none":
        problems.append("043f40bc-g: explanation_authority is not 'none'")

    missing = payload_of(run("--missing", "--json"), "lookup --missing")
    entries = missing.get("entries")
    if not isinstance(entries, list):
        problems.append("lookup --missing: entries is not a list")
        entries = []
    missing_count = missing.get("count") if isinstance(missing.get("count"), int) else -1
    if missing_count != 1815:
        problems.append(f"lookup --missing: count {missing_count} != 1815")
    if len(entries) != missing_count:
        problems.append(f"lookup --missing: entries {len(entries)} != count {missing_count}")
    for entry in entries:
        if not isinstance(entry, dict):
            problems.append("lookup --missing: malformed entry")
            break
        if entry.get("official_retail") is not True:
            problems.append(f"lookup --missing: {entry.get('key')!r} is not official retail")
            break
        entry_modenc = entry.get("modenc") if isinstance(entry.get("modenc"), dict) else {}
        if entry_modenc.get("documented") is not False:
            problems.append(f"lookup --missing: {entry.get('key')!r} is documented")
            break

    absent = SKILL_DIR / "scripts" / "__no_such_asset__.exe"
    runtime = payload_of(
        run(
            "--section",
            "SonicWarhead",
            "--key",
            "Verses",
            "--runtime-check",
            "--asset-exe",
            str(absent),
            "--domain",
            "rules",
            "--reader",
            "raw",
            "--json",
        ),
        "lookup --runtime-check",
    )
    runtime_check = runtime.get("runtime_check")
    if not isinstance(runtime_check, dict):
        problems.append("lookup --runtime-check: runtime_check missing")
    elif runtime_check.get("status") != "unavailable":
        problems.append(
            f"lookup --runtime-check: status {runtime_check.get('status')!r} != 'unavailable'"
        )

    if problems:
        record(False, "lookup", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(
            True,
            "lookup",
            f"Verses R+E+M; 043f40bc-g R; missing={missing_count}; "
            "runtime unavailable degrades",
        )


def check_sections() -> None:
    """Stage 2F: sections.py selftest/fixture and references/11 decoupling."""
    script = SKILL_DIR / "scripts" / "sections.py"
    doc_path = SKILL_DIR / "references" / "11-evidence-first-lookup.md"
    problems: list[str] = []

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    selftest = run("--selftest")
    if selftest.returncode != 0:
        problems.append(
            f"selftest exit {selftest.returncode}: {selftest.stdout.strip()[:120]}"
        )

    with tempfile.TemporaryDirectory(prefix="sections-fixture-") as tmp:
        fixture = Path(tmp) / "fixture.ini"
        fixture.write_bytes(
            b"[SecA]\r\n"
            b"Key1=one\r\n"
            b"Key1=two\r\n"
            b"Key2 = value ; note\r\n"
            b"[SecB]\r\n"
            b"Key1=three\r\n"
        )
        proc = run(
            "--file", str(fixture), "--sections", "seca", "--keys", "key1", "--json"
        )
        if proc.returncode != 0:
            problems.append(f"fixture exit {proc.returncode}: {proc.stderr.strip()[:120]}")
        else:
            try:
                payload = json.loads(proc.stdout)
            except json.JSONDecodeError:
                problems.append("fixture stdout is not JSON")
                payload = {}
            if payload.get("count") != 2:
                problems.append(f"fixture count {payload.get('count')!r} != 2")
            if payload.get("section_count") != 1:
                problems.append(
                    f"fixture section_count {payload.get('section_count')!r} != 1"
                )
            sections = payload.get("sections") or [{}]
            rows = sections[0].get("keys") or []
            if [row.get("value") for row in rows] != ["one", "two"]:
                problems.append("fixture values/order mismatch")
            if [row.get("line") for row in rows] != [2, 3]:
                problems.append("fixture line numbers mismatch")

    if not doc_path.is_file():
        problems.append("references/11-evidence-first-lookup.md missing")
    else:
        text = doc_path.read_text(encoding="utf-8").lower()
        banned = (
            "yuri",
            "yuripr",
            "ptroop",
            "mindcontrol",
            "super mindcontrol",
            "mindcontrole",
            "veteransight",
        )
        hits = [term for term in banned if term in text]
        if hits:
            problems.append("concrete names in references/11: " + ", ".join(hits))

    if problems:
        record(False, "sections", f"{len(problems)} problem(s): " + "; ".join(problems[:8]))
    else:
        record(
            True,
            "sections",
            "selftest OK, fixture extraction OK, references/11 decoupled",
        )


def main() -> int:
    check_location()
    check_required_files()
    check_manifest()
    check_steam_source()
    check_core6()
    check_retail_count()
    check_gitignore()
    check_git_status_data()
    check_supported_keys()
    check_docs()
    check_frontmatter()
    check_git_scope()
    check_index()
    check_coverage()
    check_modenc()
    check_catalog()
    check_lookup()
    check_sections()

    failed = 0
    for ok, name, detail in RESULTS:
        status = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        print(console_safe(f"{status} {name}: {detail}"))

    if failed:
        print(f"FAILED {failed}/{len(RESULTS)} checks")
        return 1
    print(f"OK {len(RESULTS)} checks passed; data snapshot verified at {DATA_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
