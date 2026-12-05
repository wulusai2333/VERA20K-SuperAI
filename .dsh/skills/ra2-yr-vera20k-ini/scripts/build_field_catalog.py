#!/usr/bin/env python3
"""Merge the retail INI index, the VERA20K reader index and ModEnc flags.

The catalog is the single machine-readable answer to "what does this key mean,
who documents it, does the engine read it, and where is the retail sample?".
It merges three local snapshots into one entry per case-insensitive key:

* ``data/index/*.json`` — the authoritative retail INI index (Stage 2A);
* ``data/vera20k/supported-keys-raw.json`` — the VERA20K ``.read_*`` literal
  key scan (Stage 1);
* ``data/modenc/flags.json`` — parsed ModEnc ``{{Flag}}`` fields (Stage 2B).

FA2 is third-party free text and is deliberately *not* parsed: every entry
carries ``fa2.documented = false`` / ``fa2.hint = null`` so the provenance gap
is visible instead of guessed.

Provenance is graded, not blended:

* ``R`` official retail sample          -> value authority
* ``E`` VERA20K implementation           -> shows what the engine reads
* ``M`` ModEnc community documentation   -> explanation only, never values
* ``F`` FA2 third-party hints            -> not an authority (not parsed here)
* ``C`` cross-check                      -> a process, not a source

The hard invariants enforced by ``catalog_problems`` (and checked by
``verify_data.py``) are:

1. ``official_retail == (status in {retail_and_engine, retail_only})``;
2. non-official entries carry no retail value/samples (empty retail block);
3. ``modenc.default`` lives only in the ``modenc`` namespace;
4. every ``sources[].ref`` resolves (retail file+line, engine call site in the
   frozen scan, or a ModEnc URL);
5. ``markers`` is exactly derived from R/E/M.

Outputs (deterministic, no timestamps, UTF-8 + LF, ``ensure_ascii=False``):

* ``data/reports/field-catalog.json`` — 4348 entries sorted by ``key_lower``;
* ``data/reports/field-catalog.md`` — summary + one line per key;
* ``data/reports/provenance-legend.md`` — R/E/M/F/C definitions and rules;
* with ``--references``: ``references/02-global-sections.md``.

Standard library only. ``--offline`` is the default; the script never networks.
Exit codes: 0 success, 1 self-test / invariant / ``--check`` failure, 2 missing
input.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_INDEX_DIR = SKILL_DIR / "data" / "index"
DEFAULT_ENGINE_KEYS = SKILL_DIR / "data" / "vera20k" / "supported-keys-raw.json"
DEFAULT_MODENC_FLAGS = SKILL_DIR / "data" / "modenc" / "flags.json"
DEFAULT_REPORTS_DIR = SKILL_DIR / "data" / "reports"
REFERENCES_DIR = SKILL_DIR / "references"

SCHEMA = "ra2-yr-vera20k-ini/field-catalog"
SCHEMA_VERSION = 1
GENERATED_BY = "scripts/build_field_catalog.py"
MODENC_URL_PREFIX = "https://modenc.renegadeprojects.com/"

STATUS_ORDER = (
    "retail_and_engine",
    "retail_only",
    "engine_only",
    "modenc_only",
    "unknown",
)
OFFICIAL_STATUSES = frozenset(("retail_and_engine", "retail_only"))
EXTENSIONS = ("ares", "phobos", "engine_unclassified")

# Global rules sections that are not per-object definitions. Keep the order
# stable: it is the order of the generated reference tables.
GLOBAL_SECTIONS = (
    "General",
    "CombatDamage",
    "AI",
    "AudioVisual",
    "CrateRules",
    "MultiplayerDialogSettings",
    "MultiplayerDefaults",
    "Powerups",
    "SpecialWeapons",
    "Maximums",
    "Colors",
    "Countries",
    "Sides",
    "Houses",
    "IQ",
    "ElevationModel",
    "JumpjetControls",
    "WallModel",
)

DIGITS = re.compile(r"^[0-9]+$")

# ModEnc {{Flag}} parameters are wikitext fragments, not plain display text.
# The catalog keeps the raw parameter in ``*_raw`` and stores a cleaned value
# for humans and Markdown: no comments, refs, tags, links or templates.
WIKI_COMMENT = re.compile(r"<!--.*?-->", re.S)
WIKI_REF = re.compile(r"<ref\b[^>]*/>|<ref\b[^>]*>.*?</ref>", re.S | re.I)
WIKI_BR = re.compile(r"<br\s*/?>", re.I)
WIKI_TAG = re.compile(r"<[^>]+>")
WIKI_IMAGE_LINK = re.compile(r"\[\[\s*(?:Image|File)\s*:[^\]]*\]\]", re.I)
WIKI_LINK_TEXT = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")
WIKI_LINK_PLAIN = re.compile(r"\[\[([^\]]+)\]\]")
WIKI_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
WIKI_EMPHASIS = re.compile(r"'{2,5}")
WIKI_EMPTY_PARENS = re.compile(r"\(\s*[/,;]?\s*\)")
CLEAN_LIMIT = 120


def clean_wiki(value: object) -> str | None:
    """Turn a ModEnc wikitext parameter into display text (or None)."""
    if value is None:
        return None
    text = str(value)
    text = WIKI_COMMENT.sub("", text)
    text = WIKI_REF.sub("", text)
    text = WIKI_BR.sub(" ", text)
    text = re.sub(r"<none>", "none", text, flags=re.I)
    text = WIKI_TAG.sub("", text)
    text = WIKI_IMAGE_LINK.sub("", text)
    text = WIKI_LINK_TEXT.sub(r"\2", text)
    text = WIKI_LINK_PLAIN.sub(r"\1", text)
    previous = None
    while previous != text:  # templates can nest; peel inner ones first
        previous = text
        text = WIKI_TEMPLATE.sub("", text)
    text = WIKI_EMPHASIS.sub("", text)
    text = html.unescape(text)
    text = text.replace("\u2212", "-")  # HTML &minus; -> ASCII hyphen
    text = re.sub(r"\s+", " ", text).strip()
    text = WIKI_EMPTY_PARENS.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("<", "")  # residual comparison signs must not leak markup
    text = text.strip(" ,;/")
    if len(text) > CLEAN_LIMIT:
        text = text[: CLEAN_LIMIT - 1] + "…"
    return text


class CatalogError(Exception):
    """Missing or unusable input, reported with exit code 2."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def console_safe(text: str) -> str:
    """Escape characters the Windows console codec cannot encode."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"cannot read {path}: {exc}") from exc


def load_index_docs(index_dir: Path) -> list[dict]:
    if not index_dir.is_dir():
        raise CatalogError(f"index directory not found: {index_dir} (run ini_index.py)")
    paths = sorted(
        (p for p in index_dir.glob("*.json") if p.name != "summary.json"),
        key=lambda p: p.name,
    )
    if not paths:
        raise CatalogError(f"no per-file index JSON under {index_dir} (run ini_index.py)")
    docs = []
    for path in paths:
        doc = load_json(path)
        if not isinstance(doc.get("sections"), list):
            raise CatalogError(f"index {path} has no sections array")
        docs.append(doc)
    return docs


def load_engine_keys(path: Path) -> tuple[dict, dict[str, list[dict]]]:
    payload = load_json(path)
    entries = payload.get("entries") or []
    if not entries:
        raise CatalogError(f"engine key index has no entries: {path}")
    by_key: dict[str, list[dict]] = {}
    for entry in entries:
        key = str(entry.get("key", ""))
        if not key:
            continue
        by_key.setdefault(key.lower(), []).append(
            {
                "key": key,
                "reader": str(entry.get("reader", "")),
                "file": str(entry.get("file", "")),
                "line": int(entry.get("line", 0) or 0),
            }
        )
    return payload, by_key


def load_modenc_flags(path: Path) -> tuple[dict, dict[str, dict]]:
    payload = load_json(path)
    entries = payload.get("entries")
    if not isinstance(entries, dict):
        raise CatalogError(f"{path} has no entries object")
    return payload, entries


# ---------------------------------------------------------------------------
# Merge
# ---------------------------------------------------------------------------


def classify_status(has_retail: bool, has_engine: bool, has_modenc: bool) -> str:
    if has_retail and has_engine:
        return "retail_and_engine"
    if has_retail:
        return "retail_only"
    if has_engine:
        return "engine_only"
    if has_modenc:
        return "modenc_only"
    return "unknown"


def extension_for(status: str, readers: list[dict]) -> str | None:
    """Classify an engine-only key's reader set; retail keys have no extension.

    ``extension`` answers "this key is an engine extension, not retail", so a
    retail key that happens to be read by an Ares/Phobos reader stays ``null``;
    the reader itself is still listed in ``engine.readers``.
    """
    if status != "engine_only" or not readers:
        return None
    names = [reader["reader"] for reader in readers]
    if any(name.startswith("read_ares_") for name in names):
        return "ares"
    if any(name.startswith("read_phobos_") for name in names):
        return "phobos"
    return "engine_unclassified"


def empty_modenc() -> dict:
    return {
        "documented": False,
        "title": None,
        "pageid": None,
        "url": None,
        "files": [],
        "types": [],
        "default": None,
        "default_raw": None,
        "values": None,
        "values_raw": None,
        "ra2": None,
        "yr": None,
        "ares": None,
    }


def build_catalog(
    docs: list[dict],
    engine_payload: dict,
    engine_by_key: dict[str, list[dict]],
    modenc_payload: dict,
    modenc_entries: dict[str, dict],
) -> dict:
    records: dict[str, dict] = {}

    def record(key_lower: str) -> dict:
        return records.setdefault(
            key_lower,
            {
                "key_lower": key_lower,
                "retail_key": None,
                "engine_key": None,
                "modenc_title": None,
                "occurrences": 0,
                "files": set(),
                "file_lines": {},
                "sections": set(),
                "samples": [],
                "readers": [],
                "modenc": None,
            },
        )

    retail_rows = 0
    for doc in docs:  # file order is deterministic (sorted basenames)
        file_name = str(doc.get("file", ""))
        for section in doc.get("sections", []):
            section_name = str(section.get("name", ""))
            for row in section.get("keys", []):
                key = str(row.get("key", ""))
                key_lower = str(row.get("key_lower") or key.lower())
                if not key_lower:
                    continue
                rec = record(key_lower)
                if rec["retail_key"] is None:
                    rec["retail_key"] = key
                line = int(row.get("line", 0) or 0)
                rec["occurrences"] += 1
                rec["files"].add(file_name)
                rec["sections"].add(f"[{section_name}]")
                rec["file_lines"].setdefault(file_name, line)
                rec["file_lines"][file_name] = min(rec["file_lines"][file_name], line)
                rec["samples"].append(
                    {
                        "file": file_name,
                        "line": line,
                        "section": section_name,
                        "value": str(row.get("value", "")),
                    }
                )
                retail_rows += 1

    engine_sites = sorted(
        (
            (str(entry.get("key", "")), entry)
            for entries in engine_by_key.values()
            for entry in entries
            if entry.get("key")
        ),
        key=lambda pair: (
            pair[1]["file"],
            pair[1]["line"],
            pair[1]["reader"],
            pair[0],
        ),
    )
    for key, entry in engine_sites:
        key_lower = key.lower()
        rec = record(key_lower)
        if rec["engine_key"] is None:
            rec["engine_key"] = key
        rec["readers"].append(entry)

    for key_lower in sorted(modenc_entries):
        rec = record(key_lower)
        rec["modenc"] = modenc_entries[key_lower]
        if rec["modenc_title"] is None:
            rec["modenc_title"] = rec["modenc"].get("title")

    entries = []
    for key_lower in sorted(records):
        rec = records[key_lower]
        has_retail = rec["occurrences"] > 0
        has_engine = bool(rec["readers"])
        has_modenc = rec["modenc"] is not None
        status = classify_status(has_retail, has_engine, has_modenc)
        official = status in OFFICIAL_STATUSES
        kind = "registry_index" if DIGITS.match(key_lower) else "field"

        if has_retail:
            retail_block = {
                "present": True,
                "occurrences": rec["occurrences"],
                "files": sorted(rec["files"]),
                "sections": sorted(rec["sections"]),
                "samples": rec["samples"][:5],
            }
        else:
            retail_block = {
                "present": False,
                "occurrences": 0,
                "files": [],
                "sections": [],
                "samples": [],
            }

        readers = sorted(
            rec["readers"],
            key=lambda reader: (reader["file"], reader["line"], reader["reader"]),
        )
        extension = extension_for(status, readers)
        engine_block = {
            "read": has_engine,
            "extension": extension,
            "readers": readers,
        }

        modenc_block = empty_modenc()
        if has_modenc:
            raw = rec["modenc"]
            modenc_block = {
                "documented": True,
                "title": raw.get("title"),
                "pageid": raw.get("pageid"),
                "url": raw.get("url"),
                "files": list(raw.get("files") or []),
                "types": list(raw.get("types") or []),
                "default": clean_wiki(raw.get("default")),
                "default_raw": raw.get("default"),
                "values": clean_wiki(raw.get("values")),
                "values_raw": raw.get("values"),
                "ra2": raw.get("ra2"),
                "yr": raw.get("yr"),
                "ares": raw.get("ares"),
            }

        sources = []
        if has_retail:
            for file_name in sorted(rec["file_lines"]):
                sources.append(
                    {
                        "kind": "retail",
                        "authority": "official_retail",
                        "ref": f"data/retail/{file_name}:{rec['file_lines'][file_name]}",
                    }
                )
        for reader in readers:
            sources.append(
                {
                    "kind": "engine",
                    "authority": "engine_implementation",
                    "ref": f"{reader['file']}:{reader['line']}",
                }
            )
        if has_modenc and modenc_block["url"]:
            sources.append(
                {
                    "kind": "modenc",
                    "authority": "community_modenc",
                    "ref": modenc_block["url"],
                }
            )

        markers = []
        if official:
            markers.append("R")
        if has_engine:
            markers.append("E")
        if has_modenc:
            markers.append("M")

        entries.append(
            {
                "key": rec["retail_key"] or rec["engine_key"] or rec["modenc_title"] or key_lower,
                "key_lower": key_lower,
                "kind": kind,
                "official_retail": official,
                "status": status,
                "retail": retail_block,
                "engine": engine_block,
                "modenc": modenc_block,
                "fa2": {"documented": False, "hint": None},
                "sources": sources,
                "value_authority": "official_retail" if official else "none",
                "explanation_authority": "community_modenc" if has_modenc else "none",
                "markers": markers,
            }
        )

    status_counts = Counter(entry["status"] for entry in entries)
    kind_counts = Counter(entry["kind"] for entry in entries)
    marker_counts = Counter(
        marker for entry in entries for marker in entry["markers"]
    )
    summary = {
        "entries": len(entries),
        "status": {status: status_counts.get(status, 0) for status in STATUS_ORDER},
        "kind": {
            "field": kind_counts.get("field", 0),
            "registry_index": kind_counts.get("registry_index", 0),
        },
        "official_retail": sum(1 for entry in entries if entry["official_retail"]),
        "engine_read": sum(1 for entry in entries if entry["engine"]["read"]),
        "modenc_documented": sum(
            1 for entry in entries if entry["modenc"]["documented"]
        ),
        "markers": {
            "R": marker_counts.get("R", 0),
            "E": marker_counts.get("E", 0),
            "M": marker_counts.get("M", 0),
            "R_only": sum(1 for entry in entries if entry["markers"] == ["R"]),
            "R_without_explanation": sum(
                1
                for entry in entries
                if entry["official_retail"] and not entry["modenc"]["documented"]
            ),
        },
        "extension": {
            extension: sum(
                1
                for entry in entries
                if entry["status"] == "engine_only"
                and entry["engine"]["extension"] == extension
            )
            for extension in EXTENSIONS
        },
    }

    retail_unique = sum(1 for entry in entries if entry["retail"]["present"])
    engine_unique = len(engine_by_key)
    modenc_unique = len(modenc_entries)
    payload = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "generated_by": GENERATED_BY,
        "offline": True,
        "notes": [
            "One entry per case-insensitive key. entries are sorted by key_lower.",
            "R=official retail, E=engine implementation, M=ModEnc explanation; "
            "FA2 is not parsed and stays documented=false.",
            "modenc.default is community documentation, never a retail value.",
            "modenc.default/values are wiki-cleaned for display; "
            "default_raw/values_raw keep the source parameter.",
            "engine.extension is set only for engine_only keys; retail keys keep null.",
            "engine.read covers .read_* string-literal call sites only; "
            "table-driven reads are not in the scan.",
        ],
        "inputs": {
            "retail": {
                "path": "data/index/",
                "files": len(docs),
                "rows": retail_rows,
                "unique_keys": retail_unique,
            },
            "engine": {
                "path": "data/vera20k/supported-keys-raw.json",
                "call_sites": len(engine_payload.get("entries") or []),
                "unique_keys": engine_unique,
                "reported_unique_keys": engine_payload.get("unique_keys"),
            },
            "modenc": {
                "path": "data/modenc/flags.json",
                "matched": modenc_payload.get("matched"),
                "parsed": modenc_payload.get("parsed"),
                "documented": modenc_unique,
            },
            "fa2": {"parsed": False},
        },
        "summary": summary,
        "entries": entries,
    }
    return payload


def retail_line_counts(docs: list[dict]) -> dict[str, int]:
    counts = {}
    for doc in docs:
        name = str(doc.get("file", ""))
        try:
            counts[name] = int(doc.get("lines", 0) or 0)
        except (TypeError, ValueError):
            counts[name] = 0
    return counts


def engine_ref_set(engine_payload: dict) -> set[tuple[str, int]]:
    refs = set()
    for entry in engine_payload.get("entries") or []:
        file_name = str(entry.get("file", ""))
        try:
            line = int(entry.get("line", 0) or 0)
        except (TypeError, ValueError):
            continue
        if file_name and line > 0:
            refs.add((file_name, line))
    return refs


# ---------------------------------------------------------------------------
# Invariants
# ---------------------------------------------------------------------------


def _source_ref(ref: str) -> tuple[str, int] | None:
    if ":" not in ref:
        return None
    path, _, raw_line = ref.rpartition(":")
    try:
        line = int(raw_line)
    except ValueError:
        return None
    return path, line


def catalog_problems(
    catalog: dict,
    line_counts: dict[str, int],
    engine_refs: set[tuple[str, int]],
) -> list[str]:
    """Return every violated hard invariant; an empty list means clean."""
    problems: list[str] = []
    entries = catalog.get("entries")
    if not isinstance(entries, list):
        return ["catalog.entries is not a list"]

    lower_keys = [str(entry.get("key_lower", "")) for entry in entries]
    if lower_keys != sorted(lower_keys):
        problems.append("order: entries are not sorted by key_lower")
    if len(set(lower_keys)) != len(lower_keys):
        problems.append("order: duplicate key_lower entries")

    for entry in entries:
        key = entry.get("key_lower", "?")
        status = entry.get("status")
        official = entry.get("official_retail")
        retail = entry.get("retail") or {}
        engine = entry.get("engine") or {}
        modenc = entry.get("modenc") or {}
        markers = entry.get("markers") or []

        # 1. official_retail is exactly the two retail statuses.
        if official is not (status in OFFICIAL_STATUSES):
            problems.append(
                f"invariant1: {key} official_retail={official!r} status={status!r}"
            )

        # 2. Non-official entries carry no retail value or samples.
        if not official:
            if retail.get("present") is not False:
                problems.append(f"invariant2: {key} official=false but retail.present")
            if retail.get("samples"):
                problems.append(f"invariant2: {key} official=false but retail.samples")
            if retail.get("occurrences", 0) or retail.get("files") or retail.get("sections"):
                problems.append(f"invariant2: {key} official=false but retail counters")
        if "value" in retail:
            problems.append(f"invariant2: {key} retail.value exists")
        if "default" in retail:
            problems.append(f"invariant3: {key} retail.default exists")

        # 3. ModEnc default stays in the modenc namespace.
        if "default" in entry or "value" in entry:
            problems.append(f"invariant3: {key} entry root carries default/value")
        if modenc.get("documented") and modenc.get("default") is None:
            pass  # documented pages may have no default; that is not a default leak.

        # 4. Every source ref resolves.
        sources = entry.get("sources") or []
        for source in sources:
            ref = str(source.get("ref", ""))
            kind = source.get("kind")
            if kind == "retail":
                parsed = _source_ref(ref)
                if parsed is None:
                    problems.append(f"invariant4: {key} malformed retail ref {ref!r}")
                    continue
                path, line = parsed
                prefix = "data/retail/"
                if not path.startswith(prefix):
                    problems.append(f"invariant4: {key} retail ref outside data/retail {ref!r}")
                    continue
                name = path[len(prefix):]
                if name not in line_counts:
                    problems.append(f"invariant4: {key} retail file missing {name!r}")
                elif not (1 <= line <= line_counts[name]):
                    problems.append(
                        f"invariant4: {key} retail line {line} outside 1..{line_counts[name]}"
                    )
            elif kind == "engine":
                parsed = _source_ref(ref)
                if parsed is None or parsed not in engine_refs:
                    problems.append(f"invariant4: {key} engine ref not in scan {ref!r}")
            elif kind == "modenc":
                if not ref.startswith(MODENC_URL_PREFIX):
                    problems.append(f"invariant4: {key} modenc ref not a URL {ref!r}")
            else:
                problems.append(f"invariant4: {key} unknown source kind {kind!r}")

        # 5. markers are exactly derived from R/E/M.
        expected = []
        if official:
            expected.append("R")
        if engine.get("read"):
            expected.append("E")
        if modenc.get("documented"):
            expected.append("M")
        if markers != expected:
            problems.append(f"invariant5: {key} markers {markers!r} != {expected!r}")

        if entry.get("kind") == "registry_index" and not DIGITS.match(key):
            problems.append(f"kind: {key} registry_index but not numeric")
        if DIGITS.match(key) and entry.get("kind") != "registry_index":
            problems.append(f"kind: {key} numeric but not registry_index")

    return problems


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def md_cell(text: object, limit: int = 80) -> str:
    value = str(text if text is not None else "")
    value = value.replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    if len(value) > limit:
        value = value[: limit - 3] + "..."
    return value


def entry_markers(entry: dict, *, display: bool = False) -> str:
    markers = list(entry.get("markers") or [])
    if not display:
        return "".join(markers)
    parts = []
    if "R" in markers:
        parts.append("R")
    if "E" in markers:
        parts.append("E")
    if "M" in markers:
        parts.append("M")
    if "R" in markers and "M" not in markers:
        parts.append("?")
    return "+".join(parts)


def render_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render_catalog_markdown(payload: dict) -> str:
    summary = payload["summary"]
    inputs = payload["inputs"]
    lines = [
        "# 字段目录（field catalog）",
        "",
        f"由 `{GENERATED_BY}` 生成；无时间戳，可重复生成。",
        "",
        "三源合并：零售 INI 索引（R）、VERA20K `.read_*` 扫描（E）、ModEnc "
        "`{{Flag}}` 解析（M）。FA2 未解析（F，非权威）。",
        "",
        "## 输入",
        "",
        "| 来源 | 条目 |",
        "| --- | ---: |",
        f"| 零售 INI（{inputs['retail']['files']} 个文件） | {inputs['retail']['rows']} 行 / "
        f"{inputs['retail']['unique_keys']} 键 |",
        f"| VERA20K 读取点 | {inputs['engine']['call_sites']} 处 / "
        f"{inputs['engine']['unique_keys']} 键（source 报告 "
        f"{inputs['engine']['reported_unique_keys']}） |",
        f"| ModEnc 已解析 | {inputs['modenc']['documented']} 键"
        f"（matched {inputs['modenc']['matched']}） |",
        "",
        "## 状态计数",
        "",
        "| status | 条目 |",
        "| --- | ---: |",
    ]
    for status in STATUS_ORDER:
        lines.append(f"| `{status}` | {summary['status'][status]} |")
    lines.extend(
        [
            "",
            "| 指标 | 值 |",
            "| --- | ---: |",
            f"| entries | {summary['entries']} |",
            f"| kind=field | {summary['kind']['field']} |",
            f"| kind=registry_index | {summary['kind']['registry_index']} |",
            f"| official_retail | {summary['official_retail']} |",
            f"| engine.read | {summary['engine_read']} |",
            f"| modenc.documented | {summary['modenc_documented']} |",
            f"| extension=ares（仅 engine_only） | {summary['extension']['ares']} |",
            f"| extension=phobos（仅 engine_only） | {summary['extension']['phobos']} |",
            f"| extension=engine_unclassified | {summary['extension']['engine_unclassified']} |",
            f"| 无解释零售键（有 R、无 M） | {summary['markers']['R_without_explanation']} |",
            f"| 只有 R（无 E/M） | {summary['markers']['R_only']} |",
            "",
            "标记：`R` 官方零售 · `E` 引擎实现 · `M` ModEnc 社区；组合用 `+` 连接，"
            "如 `R+E+M`、`R+M`、`E`、`R+?`（零售无解释）、`R+E+?`（有 R+E 但无 M）。"
            "JSON 中 `markers` 不含 `?`，例如 `[\"R\"]` 或 `[\"R\",\"E\"]`。"
            "详见 `provenance-legend.md`。",
            "",
            "## 全量条目",
            "",
            "| Key | kind | status | 标记 | 零售出现 | 零售文件 | 引擎读取器 | ModEnc |",
            "| --- | --- | --- | --- | ---: | --- | --- | --- |",
        ]
    )
    for entry in payload["entries"]:
        retail = entry["retail"]
        engine = entry["engine"]
        modenc = entry["modenc"]
        readers = sorted({reader["reader"] for reader in engine["readers"]})
        reader_text = ", ".join(readers) if readers else "—"
        if engine["extension"] in ("ares", "phobos"):
            reader_text += f"（{engine['extension']}）"
        elif engine["extension"] == "engine_unclassified":
            reader_text += "（unclassified）"
        files = retail["files"]
        file_text = ", ".join(files[:3]) + (f" +{len(files) - 3}" if len(files) > 3 else "")
        if not file_text:
            file_text = "—"
        if modenc["documented"]:
            if modenc["default"] is not None:
                modenc_text = f"默认 {md_cell(modenc['default'], 32)}"
            else:
                modenc_text = "已收录"
            if modenc["types"]:
                modenc_text += "；" + ", ".join(str(t) for t in modenc["types"])
        else:
            modenc_text = "—"
        lines.append(
            "| `{}` | {} | `{}` | {} | {} | {} | {} | {} |".format(
                md_cell(entry["key"], 60),
                entry["kind"],
                entry["status"],
                entry_markers(entry, display=True),
                retail["occurrences"],
                md_cell(file_text, 60),
                md_cell(reader_text, 60),
                md_cell(modenc_text, 60),
            )
        )
    lines.append("")
    return "\n".join(lines)


def example_entry(payload: dict, key: str) -> dict | None:
    lowered = key.lower()
    for entry in payload["entries"]:
        if entry["key_lower"] == lowered:
            return entry
    return None


def first_entry(payload: dict, predicate) -> dict | None:
    for entry in payload["entries"]:
        if predicate(entry):
            return entry
    return None


def render_legend(payload: dict, modenc_attribution: str | None) -> str:
    examples = []
    picks = [
        ("Verses", example_entry(payload, "Verses")),
        ("AALimit", example_entry(payload, "AALimit")),
        (
            "engine_only/ares 示例",
            first_entry(
                payload,
                lambda entry: entry["status"] == "engine_only"
                and entry["engine"]["extension"] == "ares",
            ),
        ),
        (
            "registry_index 示例",
            first_entry(payload, lambda entry: entry["kind"] == "registry_index"),
        ),
    ]
    for label, entry in picks:
        if entry is None:
            continue
        sources = entry["sources"]
        if entry["retail"]["present"]:
            ref = next(
                (source["ref"] for source in sources if source["kind"] == "retail"),
                "—",
            )
        else:
            wanted = entry["engine"]["extension"]
            hint = f"/{wanted}_" if wanted in ("ares", "phobos") else ""
            ref = next(
                (
                    source["ref"]
                    for source in sources
                    if source["kind"] == "engine" and hint in source["ref"]
                ),
                next(
                    (source["ref"] for source in sources if source["kind"] == "engine"),
                    "—",
                ),
            )
        examples.append(
            "| {} | `{}` | `{}` | {} | {} | {} |".format(
                label,
                entry["key"],
                entry["status"],
                entry_markers(entry, display=True),
                entry["value_authority"],
                md_cell(ref, 64),
            )
        )

    lines = [
        "# 来源分级与权威顺序（provenance legend）",
        "",
        "本文件解释 `field-catalog.json` 的 `sources` / `markers` / "
        "`*_authority` 字段，以及改 INI 时的取信顺序。",
        "",
        "## 标记",
        "",
        "| 标记 | 来源 | 权威 | 能证明 | 不能证明 |",
        "| --- | --- | --- | --- | --- |",
        "| `R` | 官方零售 INI（`data/retail/`，29 个文件） | official_retail | "
        "该键在零售中出现、行号与值可查 | 引擎是否读取、语义 |",
        "| `E` | VERA20K 实现（`src/rules/**` 的 `.read_*` 调用点） | "
        "engine_implementation | 引擎读取该键（快照扫描范围内） | 原版行为、默认值 |",
        "| `M` | ModEnc `{{Flag}}` 社区文档 | community_modenc | 社区解释、默认值、"
        "适用文件/类型 | 零售当前值、引擎是否实现 |",
        "| `F` | FA2 / 第三方自由文本（`data/fa2/`） | 无 | 线索、找键名的入口 | "
        "任何权威事实；本 catalog 不解析 FA2 |",
        "| `C` | 交叉核对（R 与 E 对照） | 过程，不是来源 | 发现“零售有但引擎没读”/"
        "“引擎读但零售没有” | 单独作为值来源 |",
        "",
        "`R+?` 是**展示标记**：有官方零售样本但 ModEnc 未收录解释。人读表的标记用 `+` "
        "连接：`R+E+M`（零售+引擎+解释）、`R+M`、`R+?`（无解释零售）、`R+E+?`（有 R+E "
        "但无 M）、`E`（纯引擎）。JSON `markers` 不含 `?`，例如 `[\"R\"]` 或 "
        "`[\"R\",\"E\"]`。此时不得用 Engine/FA2/记忆补默认值。",
        "",
        "## 权威顺序",
        "",
        "1. **改零售值/结构**：只信 `R`（`value_authority=official_retail`）。"
        "零售没有的键、值、默认值，不因 `E`/`M`/`F` 存在就当成原版。",
        "2. **判断引擎行为**：`E` 是 VERA20K 实现事实，但只覆盖 `.read_*` 字面量扫描；"
        "`engine_only` 表示“零售没有、引擎读”，**不得冒充原版**。",
        "3. **理解语义**：`M` 只解释；`modenc.default` 是社区记录的默认值，"
        "永不写入 `retail`，也不等于零售当前值。",
        "4. **FA2**：`F` 不参与判定，本 catalog 恒为 `fa2.documented=false`；"
        "不得把 FA2 文本当值来源或权威。",
        "5. **冲突**：以 `R` 为准；`R` 缺失/歧义时标 `R+?` 并记录待核，不编造。"
        "`C` 只用于暴露差异。",
        "",
        "## 使用规则",
        "",
        "- 改零售 INI：入口键必须有 `R`；样本 `file:line` 回读到 `data/retail/` 原文。",
        "- 新增引擎扩展键：标 `E` + `extension=ares|phobos|engine_unclassified`；"
        "写进 mod 时说明“非原版”。",
        "- 查社区解释：用 `M` 的 `title`/`url`/`default`/`types`，不把 `default` "
        "抄成零售值。`default`/`values` 是清洗后的展示文本（HTML/链接/模板/标签已去，"
        "`default` 截断 120 字符）；原始参数在 `default_raw`/`values_raw`。",
        "- `engine.extension` 只为 `engine_only` 键设置；retail 键即使被 Ares/Phobos "
        "reader 读取也为 `null`，reader 仍在 `engine.readers`。",
        "- 无解释零售键：显示 `R+?`，只引用零售样本本身。",
        "- 每条 `sources[]` 都是可回查的 `ref`（零售 `file:line`、引擎调用点、ModEnc URL）。",
        "",
        "## 示例行",
        "",
        "| 例子 | Key | status | 标记 | value_authority | 首个 ref |",
        "| --- | --- | --- | --- | --- | --- |",
        *examples,
        "",
    ]
    if modenc_attribution:
        lines.extend(
            [
                "## 许可与署名",
                "",
                "ModEnc 正文为 Public Domain，引用/派生必须署名："
                f"{modenc_attribution}。",
                "",
            ]
        )
    return "\n".join(lines)


def render_reference02(docs: list[dict], payload: dict) -> str:
    by_lower = {entry["key_lower"]: entry for entry in payload["entries"]}
    rulesmd = next((doc for doc in docs if str(doc.get("file", "")).lower() == "rulesmd.ini"), None)
    if rulesmd is None:
        raise CatalogError("rulesmd.ini index missing; cannot build reference 02")
    sections = {}
    for section in rulesmd.get("sections", []):
        sections.setdefault(str(section.get("name", "")), section)

    lines = [
        "# 02 · 全局节（generated）",
        "",
        f"由 `{GENERATED_BY} --references` 从 `data/index/rulesmd.ini.json` + "
        "`data/reports/field-catalog.json` 生成；不要手改。",
        "",
        "标记（`+` 连接）：`R` 官方零售 · `E` 引擎实现 · `M` ModEnc 社区 · "
        "`R+?` 零售无解释 · `R+E+?` 有 R+E 但无 M · `F` FA2（不作权威）· `C` 交叉核对。"
        "`registry_index`（数字键）不进入字段表，见 catalog 的 `kind=registry_index`。",
        "",
        "列含义：`类型/读取器` 来自 VERA20K `.read_*` 扫描；`官方零售样本` 是 "
        "`rulesmd.ini:line` 的值；`ModEnc 默认/解释` 只解释、不是零售值（已去 wikitext）；"
        "`扩展` 只对 `engine_only` 键显示 `ares`/`phobos`/`engine_unclassified`，"
        "零售键一律 `—`（reader 仍见 catalog 的 `engine.readers`）。",
        "",
    ]
    for name in GLOBAL_SECTIONS:
        section = sections.get(name)
        lines.extend([f"## [{name}]", ""])
        if section is None:
            lines.extend(
                [
                    f"零售 `rulesmd.ini` 没有 `[{name}]` 节；不要凭记忆补。",
                    "",
                ]
            )
            continue
        rows = 0
        table_rows = []
        for row in section.get("keys", []):
            key_lower = str(row.get("key_lower") or str(row.get("key", "")).lower())
            if DIGITS.match(key_lower):
                continue
            entry = by_lower.get(key_lower)
            if entry is None:
                continue
            readers = sorted({reader["reader"] for reader in entry["engine"]["readers"]})
            reader_text = ", ".join(readers) if readers else "—"
            sample = "`rulesmd.ini:{}` = {}".format(
                row.get("line", 0), md_cell(row.get("value", ""), 32)
            )
            modenc = entry["modenc"]
            if modenc["documented"]:
                parts = []
                if modenc["default"] is not None:
                    parts.append(f"默认 `{md_cell(modenc['default'], 24)}`")
                if modenc["types"]:
                    parts.append("/".join(str(t) for t in modenc["types"]))
                modenc_text = "；".join(parts) if parts else "已收录"
            else:
                modenc_text = "—"
            table_rows.append(
                "| `{}` | {} | {} | {} | {} | {} |".format(
                    md_cell(entry["key"], 60),
                    md_cell(reader_text, 48),
                    sample,
                    md_cell(modenc_text, 48),
                    entry["engine"]["extension"] or "—",
                    entry_markers(entry, display=True),
                )
            )
            rows += 1
        if rows:
            lines.extend(
                [
                    "| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |",
                    "| --- | --- | --- | --- | --- | --- |",
                    *table_rows,
                ]
            )
        else:
            lines.append(
                f"`[{name}]` 在零售 `rulesmd.ini` 中只有 `registry_index` 数字键，"
                "按规则不进入字段表；用 `field-catalog.json` 过滤 `kind=registry_index` 查询。"
            )
        lines.append("")

    lines.extend(
        [
            "## 说明",
            "",
            "- 本表按 `rulesmd.ini` 的节内行序排列，只收 `kind=field` 的键；"
            "数字键（注册表索引）不混入。",
            "- 零售样本只证明“该值在零售出现”，不证明引擎读取；`E` 来自 "
            "`supported-keys-raw.json` 的 `.read_*` 字面量扫描，表驱动读取可能不在其中。",
            "- `[MultiplayerDefaults]`/`[Houses]` 等未出现的节：零售快照中没有，"
            "不要凭记忆补；`[Countries]` 只有数字键。",
            "- 加载顺序与覆盖规则见 `references/01-syntax-and-load-order.md`；"
            "完整来源规则见 `data/reports/provenance-legend.md`。",
            "",
        ]
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------


def _fixture() -> tuple[list[dict], dict, dict[str, list[dict]], dict, dict[str, dict]]:
    docs = [
        {
            "file": "rulesmd.ini",
            "lines": 50,
            "sections": [
                {
                    "name": "General",
                    "line": 1,
                    "keys": [
                        {
                            "key": "Verses",
                            "key_lower": "verses",
                            "line": 10,
                            "value": "100%,50%",
                            "raw": "100%,50%",
                            "comment": "",
                        },
                        {
                            "key": "AALimit",
                            "key_lower": "aalimit",
                            "line": 11,
                            "value": "10",
                            "raw": "10",
                            "comment": "",
                        },
                        {
                            "key": "NoExplain",
                            "key_lower": "noexplain",
                            "line": 12,
                            "value": "1",
                            "raw": "1",
                            "comment": "",
                        },
                        {
                            "key": "0",
                            "key_lower": "0",
                            "line": 13,
                            "value": "index",
                            "raw": "index",
                            "comment": "",
                        },
                        {
                            "key": "BothExt",
                            "key_lower": "bothext",
                            "line": 14,
                            "value": "x",
                            "raw": "x",
                            "comment": "",
                        },
                    ],
                }
            ],
        }
    ]
    engine_entries = [
        {"key": "Verses", "reader": "read_list", "file": "src/rules/warhead_type.rs", "line": 845},
        {"key": "AALimit", "reader": "read_int", "file": "src/rules/ai.rs", "line": 10},
        {"key": "OnlyAres", "reader": "read_ares_bool", "file": "src/rules/ares_x.rs", "line": 11},
        {"key": "OnlyPhobos", "reader": "read_phobos_int", "file": "src/rules/phobos_x.rs", "line": 12},
        {"key": "OnlyPlain", "reader": "read_int", "file": "src/rules/plain.rs", "line": 13},
        {"key": "BothExt", "reader": "read_ares_int", "file": "src/rules/ares_both.rs", "line": 20},
        {"key": "BothExt", "reader": "read_phobos_int", "file": "src/rules/phobos_both.rs", "line": 21},
        {"key": "DualExt", "reader": "read_ares_int", "file": "src/rules/ares_dual.rs", "line": 30},
        {"key": "DualExt", "reader": "read_phobos_int", "file": "src/rules/phobos_dual.rs", "line": 31},
    ]
    engine_payload = {
        "entries": engine_entries,
        "entries_total": len(engine_entries),
        "unique_keys": len({entry["key"].lower() for entry in engine_entries}),
    }
    engine_by_key: dict[str, list[dict]] = {}
    for entry in engine_entries:
        engine_by_key.setdefault(entry["key"].lower(), []).append(
            {
                "key": entry["key"],
                "reader": entry["reader"],
                "file": entry["file"],
                "line": entry["line"],
            }
        )
    modenc_payload = {"matched": 3, "parsed": 3}
    modenc_entries = {
        "verses": {
            "key": "verses",
            "title": "Verses",
            "pageid": 1,
            "url": MODENC_URL_PREFIX + "Verses",
            "files": ["rules"],
            "types": ["Warhead"],
            "default": "100%",
            "ra2": "yes",
            "yr": "yes",
            "ares": None,
        },
        "aalimit": {
            "key": "aalimit",
            "title": "AALimit",
            "pageid": 2,
            "url": MODENC_URL_PREFIX + "AALimit",
            "files": ["rules"],
            "types": ["AI"],
            "default": "10",
            "ra2": "yes",
            "yr": "yes",
            "ares": None,
        },
        "onlymodenc": {
            "key": "onlymodenc",
            "title": "OnlyModEnc",
            "pageid": 3,
            "url": MODENC_URL_PREFIX + "OnlyModEnc",
            "files": ["rules"],
            "types": [],
            "default": "0",
            "ra2": "yes",
            "yr": "yes",
            "ares": None,
        },
    }
    return docs, engine_payload, engine_by_key, modenc_payload, modenc_entries


def _validate_fixture(
    payload: dict, docs: list[dict], engine_payload: dict
) -> list[str]:
    return catalog_problems(
        payload, retail_line_counts(docs), engine_ref_set(engine_payload)
    )


def _tamper_and_expect(payload: dict, docs: list[dict], engine_payload: dict) -> list[str]:
    import copy

    problems: list[str] = []
    base = _validate_fixture(payload, docs, engine_payload)
    if base:
        problems.append(f"clean fixture has problems: {base[:3]}")
        return problems

    def entry(key: str) -> dict:
        return next(item for item in copy.deepcopy(payload["entries"]) if item["key_lower"] == key)

    cases = {
        "invariant1": ("verses", lambda item: item.update(official_retail=False)),
        "invariant2": ("verses", lambda item: item.update(status="engine_only", official_retail=False)),
        "invariant3": ("verses", lambda item: item["retail"].update(default="10")),
        "invariant4": (
            "verses",
            lambda item: item["sources"].__setitem__(
                0, {"kind": "retail", "authority": "official_retail", "ref": "data/retail/nope.ini:1"}
            ),
        ),
        "invariant5": ("noexplain", lambda item: item["markers"].append("M")),
    }
    for label, (key, mutate) in cases.items():
        item = entry(key)
        mutate(item)
        tampered = copy.deepcopy(payload)
        tampered["entries"] = [
            item if candidate["key_lower"] == key else candidate
            for candidate in payload["entries"]
        ]
        found = _validate_fixture(tampered, docs, engine_payload)
        if not any(problem.startswith(label + ":") for problem in found):
            problems.append(f"tamper {label} was not detected (got {found[:2]})")
    return problems


def run_selftest() -> int:
    failures: list[str] = []
    docs, engine_payload, engine_by_key, modenc_payload, modenc_entries = _fixture()
    payload = build_catalog(
        docs, engine_payload, engine_by_key, modenc_payload, modenc_entries
    )
    entries = {entry["key_lower"]: entry for entry in payload["entries"]}

    def check(ok: bool, label: str, detail: str = "") -> None:
        print(console_safe(f"{'PASS' if ok else 'FAIL'} selftest {label}: {detail}"))
        if not ok:
            failures.append(label)

    check(len(payload["entries"]) == 10, "merge", f"entries={len(payload['entries'])}")
    check(
        payload["summary"]["status"]
        == {
            "retail_and_engine": 3,
            "retail_only": 2,
            "engine_only": 4,
            "modenc_only": 1,
            "unknown": 0,
        },
        "status",
        str(payload["summary"]["status"]),
    )
    check(entries["verses"]["status"] == "retail_and_engine", "status/retail+engine")
    check(entries["noexplain"]["status"] == "retail_only", "status/retail_only")
    check(entries["onlyares"]["status"] == "engine_only", "status/engine_only")
    check(entries["onlymodenc"]["status"] == "modenc_only", "status/modenc_only")
    check(
        classify_status(False, False, False) == "unknown",
        "status/unknown",
    )
    check(entries["onlyares"]["engine"]["extension"] == "ares", "extension/ares")
    check(entries["onlyphobos"]["engine"]["extension"] == "phobos", "extension/phobos")
    check(
        entries["onlyplain"]["engine"]["extension"] == "engine_unclassified",
        "extension/unclassified",
    )
    check(
        entries["dualext"]["engine"]["extension"] == "ares",
        "extension/precedence ares>phobos",
        entries["dualext"]["engine"]["extension"],
    )
    check(
        entries["bothext"]["engine"]["extension"] is None,
        "extension/retail+engine null",
        str(entries["bothext"]["engine"]["extension"]),
    )
    check(entries["verses"]["engine"]["extension"] is None, "extension/retail null")
    check(
        payload["summary"]["extension"]
        == {"ares": 2, "phobos": 1, "engine_unclassified": 1},
        "extension counts",
        str(payload["summary"]["extension"]),
    )
    check(
        entry_markers(entries["verses"], display=True) == "R+E+M"
        and entry_markers(entries["noexplain"], display=True) == "R+?"
        and entry_markers(entries["onlyares"], display=True) == "E"
        and entry_markers(entries["bothext"], display=True) == "R+E+?",
        "marker rendering",
    )
    wikitext = "10([[Image:Tssmall.png]]), 5([[Image:Fssmall.png]]), 3({{yro}})"
    cleaned = clean_wiki(wikitext)
    check(
        cleaned is not None
        and cleaned.startswith("10")
        and "Image:" not in cleaned
        and "[[" not in cleaned
        and "{{" not in cleaned,
        "clean_wiki",
        repr(cleaned),
    )
    check(clean_wiki("<none>") == "none", "clean_wiki/angle text", repr(clean_wiki("<none>")))
    check(
        clean_wiki("100%<!-- x -->") == "100%",
        "clean_wiki/comment",
        repr(clean_wiki("100%<!-- x -->")),
    )
    long_cleaned = clean_wiki("x" * 200) or ""
    check(
        len(long_cleaned) == CLEAN_LIMIT and long_cleaned.endswith("…"),
        "clean_wiki/truncate",
        str(len(long_cleaned)),
    )
    check(entries["0"]["kind"] == "registry_index", "kind/registry_index")
    check(not entries["0"]["retail"]["samples"] == [], "kind/registry keeps retail")
    check(
        entries["noexplain"]["markers"] == ["R"]
        and entries["noexplain"]["official_retail"]
        and entries["noexplain"]["value_authority"] == "official_retail",
        "no-explanation retail key",
        str(entries["noexplain"]["markers"]),
    )
    check(
        entries["aalimit"]["modenc"]["default"] == "10"
        and "default" not in entries["aalimit"]["retail"],
        "modenc default namespace",
    )
    invariant_problems = _validate_fixture(payload, docs, engine_payload)
    check(not invariant_problems, "five invariants", "; ".join(invariant_problems[:3]))
    tamper_problems = _tamper_and_expect(payload, docs, engine_payload)
    check(not tamper_problems, "invariant detectors", "; ".join(tamper_problems[:3]))
    first = render_json(payload)
    second = render_json(
        build_catalog(docs, engine_payload, engine_by_key, modenc_payload, modenc_entries)
    )
    check(first == second, "determinism", "two builds byte-identical")
    check(
        render_catalog_markdown(payload).count("\n| `") >= 9,
        "markdown rows",
    )
    check("`R`" in render_legend(payload, "ModEnc") and "`F`" in render_legend(payload, "ModEnc"), "legend tokens")
    reference = render_reference02(docs, payload)
    check("| Key |" in reference and "`R`" in reference, "reference02 table")

    if failures:
        print(console_safe(f"FAILED {len(failures)} selftest check(s)"))
        return 1
    print("OK field-catalog selftest passed")
    return 0


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def output_paths(reports_dir: Path) -> dict[str, Path]:
    return {
        "catalog_json": reports_dir / "field-catalog.json",
        "catalog_md": reports_dir / "field-catalog.md",
        "legend": reports_dir / "provenance-legend.md",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Merge retail / VERA20K / ModEnc into the field catalog."
    )
    parser.add_argument("--selftest", action="store_true", help="run synthetic invariant tests")
    parser.add_argument("--check", action="store_true", help="compare rendered outputs to disk")
    parser.add_argument(
        "--references",
        action="store_true",
        help="also (re)generate references/02-global-sections.md",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        default=True,
        help="pure local mode (default; the script never networks)",
    )
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--engine-keys", type=Path, default=DEFAULT_ENGINE_KEYS)
    parser.add_argument("--modenc-flags", type=Path, default=DEFAULT_MODENC_FLAGS)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument(
        "--references-dir", type=Path, default=REFERENCES_DIR
    )
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    try:
        docs = load_index_docs(args.index_dir)
        engine_payload, engine_by_key = load_engine_keys(args.engine_keys)
        modenc_payload, modenc_entries = load_modenc_flags(args.modenc_flags)
    except CatalogError as exc:
        print(console_safe(f"error: {exc}"), file=sys.stderr)
        return 2

    payload = build_catalog(
        docs, engine_payload, engine_by_key, modenc_payload, modenc_entries
    )
    problems = catalog_problems(
        payload, retail_line_counts(docs), engine_ref_set(engine_payload)
    )
    if problems:
        for problem in problems[:20]:
            print(console_safe(f"FAIL invariant: {problem}"), file=sys.stderr)
        return 1

    paths = output_paths(args.reports_dir)
    texts = {
        "catalog_json": render_json(payload),
        "catalog_md": render_catalog_markdown(payload),
        "legend": render_legend(payload, modenc_payload.get("attribution")),
    }
    if args.references:
        texts["references"] = render_reference02(docs, payload)
        paths["references"] = args.references_dir / "02-global-sections.md"

    if args.check:
        problems = []
        for name, path in paths.items():
            if not path.is_file():
                problems.append(f"missing {path}")
            elif path.read_text(encoding="utf-8") != texts[name]:
                problems.append(f"outdated {path}")
        if problems:
            for problem in problems:
                print(console_safe(f"FAIL check: {problem}"), file=sys.stderr)
            return 1
        print(console_safe(f"OK check: {len(paths)} files match"))
        return 0

    for name, path in paths.items():
        write_text(path, texts[name])

    summary = payload["summary"]
    print(
        "catalog: entries={} status={} kind={} official_retail={} "
        "engine_read={} modenc={} R_without_explanation={}".format(
            summary["entries"],
            ",".join(f"{key}={value}" for key, value in summary["status"].items()),
            summary["kind"],
            summary["official_retail"],
            summary["engine_read"],
            summary["modenc_documented"],
            summary["markers"]["R_without_explanation"],
        )
    )
    for path in paths.values():
        print(console_safe(f"wrote {path}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
