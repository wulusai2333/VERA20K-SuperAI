#!/usr/bin/env python3
"""Query the retail INI index and cross-check it against VERA20K reader keys.

Inputs
------
* ``data/index/*.json`` produced by ``scripts/ini_index.py``.
* ``data/vera20k/supported-keys-raw.json`` produced by
  ``scripts/scan_engine_keys.py``.

Modes
-----
* Filtered lookup (``--section`` / ``--key`` / ``--file`` / ``--value``):
  case-insensitive by default; ``--exact`` switches to case-sensitive
  comparison and makes ``--value`` an exact match instead of a substring.
  Every hit carries ``file:line`` and ``status``:
  - ``engine_read``: the key appears in the VERA20K literal-key set;
  - ``retail_only``: retail has it, no engine ``read_*`` literal does.
* ``--coverage``: global retail-vs-engine key coverage. Also classifies
  ``engine_only`` keys by reader prefix (``read_ares_*`` / ``read_phobos_*`` /
  ``other``, exclusive, ares > phobos > other) and writes deterministic
  ``data/reports/key-coverage.json`` + ``key-coverage.md``.
* Key explanation: every ``--key`` query adds ``key_summary`` from
  ``data/reports/field-catalog.json`` -- R/E/M markers, engine readers, ModEnc
  default/values, authority fields and source refs. ``--explain-only`` prints
  just that summary and skips the retail hit list.
* ``--missing``: every official retail key without a ModEnc explanation
  (``official_retail=true`` and ``modenc.documented=false``), with sections and
  up to 3 ``file:line`` samples per entry.
* ``--runtime-check``: thin wrapper around ``asset ini-get`` (requires
  ``--section`` + ``--key``). The engine's own accessor is the only runtime
  authority here; this script never reimplements INI parsing. A missing binary,
  timeout, non-zero exit or non-JSON stdout is reported as
  ``unavailable``/``error`` and the lookup still exits 0.

Exit codes
----------
0 on success, including "no matches" and an unavailable runtime check; 2 on bad
arguments or missing inputs (run the indexer / scanner first).

Standard library only; read-only except the coverage reports.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_INDEX_DIR = SKILL_DIR / "data" / "index"
DEFAULT_ENGINE_KEYS = SKILL_DIR / "data" / "vera20k" / "supported-keys-raw.json"
DEFAULT_REPORTS_DIR = SKILL_DIR / "data" / "reports"
DEFAULT_CATALOG = DEFAULT_REPORTS_DIR / "field-catalog.json"
DEFAULT_ASSET_EXE = Path(os.environ.get("VERA20K_ASSET", ""))

TOP_N = 50
GROUP_TOP_N = 25
RUNTIME_TIMEOUT = 120


class CliError(Exception):
    """A missing input or unusable index; reported with exit code 2."""


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(SKILL_DIR.resolve()).as_posix()
    except ValueError:
        return path.name


def render_json(obj: object, *, ensure_ascii: bool = False) -> str:
    return json.dumps(obj, ensure_ascii=ensure_ascii, indent=2) + "\n"


def console_safe(text: str) -> str:
    """Escape characters the Windows console codec cannot encode (e.g. U+0092)."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


def load_index_docs(index_dir: Path) -> list[dict]:
    if not index_dir.is_dir():
        raise CliError(f"index directory not found: {index_dir} (run ini_index.py)")
    paths = sorted(
        (p for p in index_dir.glob("*.json") if p.name != "summary.json"),
        key=lambda p: p.name,
    )
    if not paths:
        raise CliError(f"no per-file index JSON under {index_dir} (run ini_index.py)")
    docs = []
    for path in paths:
        try:
            docs.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            raise CliError(f"cannot read index {path}: {exc}") from exc
    return docs


def load_engine_keys(path: Path) -> tuple[dict, dict[str, list[dict]]]:
    if not path.is_file():
        raise CliError(f"engine key index not found: {path} (run scan_engine_keys.py)")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(f"cannot read engine key index {path}: {exc}") from exc
    entries = payload.get("entries") or []
    if not entries:
        raise CliError(f"engine key index has no entries: {path}")
    by_key: dict[str, list[dict]] = {}
    for entry in entries:
        key = str(entry.get("key", ""))
        if key:
            by_key.setdefault(key.lower(), []).append(entry)
    return payload, by_key


def configure_stdout() -> None:
    """Emit UTF-8 through pipes so CJK text survives capture; consoles keep theirs."""
    stream = sys.stdout
    if getattr(stream, "isatty", lambda: True)():
        return
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass


def printable(text: str) -> str:
    """Keep UTF-8 text when the stream can carry it; escape otherwise."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        text.encode(encoding)
    except (LookupError, UnicodeEncodeError):
        return console_safe(text)
    return text


def load_catalog(path: Path) -> dict[str, dict]:
    """Load field-catalog.json as {key_lower: entry}; missing input is not fatal."""
    if not path.is_file():
        print(
            console_safe(
                f"warning: field catalog not found: {path} "
                "(key_summary unavailable; run build_field_catalog.py)"
            ),
            file=sys.stderr,
        )
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(
            console_safe(
                f"warning: cannot read field catalog {path}: {exc} "
                "(key_summary unavailable)"
            ),
            file=sys.stderr,
        )
        return {}
    entries = payload.get("entries") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        print(
            console_safe(
                f"warning: field catalog has no entries: {path} "
                "(key_summary unavailable)"
            ),
            file=sys.stderr,
        )
        return {}
    by_key: dict[str, dict] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key_lower = str(entry.get("key_lower") or entry.get("key") or "").lower()
        if key_lower:
            by_key[key_lower] = entry
    return by_key


def build_key_summary(entry: dict) -> dict:
    """Project one catalog entry down to the fields an INI reader needs."""
    engine = entry.get("engine") if isinstance(entry.get("engine"), dict) else {}
    modenc = entry.get("modenc") if isinstance(entry.get("modenc"), dict) else {}
    retail = entry.get("retail") if isinstance(entry.get("retail"), dict) else {}
    readers = []
    for reader in engine.get("readers") or []:
        if not isinstance(reader, dict):
            continue
        readers.append(
            {
                "key": reader.get("key"),
                "reader": reader.get("reader"),
                "file": reader.get("file"),
                "line": reader.get("line"),
            }
        )
    return {
        "key": entry.get("key"),
        "official_retail": bool(entry.get("official_retail")),
        "status": entry.get("status"),
        "markers": list(entry.get("markers") or []),
        # Not part of the provenance contract: the occurrence count/files make
        # the one-line human summary print ``retail=116`` without a second read.
        "retail": {
            "present": bool(retail.get("present")),
            "occurrences": retail.get("occurrences", 0),
            "files": list(retail.get("files") or []),
        },
        "engine": {
            "read": bool(engine.get("read")),
            "extension": engine.get("extension"),
            "readers": readers,
        },
        "modenc": {
            "documented": bool(modenc.get("documented")),
            "default": modenc.get("default"),
            "values": modenc.get("values"),
            "ra2": modenc.get("ra2"),
            "yr": modenc.get("yr"),
            "ares": modenc.get("ares"),
            "url": modenc.get("url"),
        },
        "value_authority": entry.get("value_authority"),
        "explanation_authority": entry.get("explanation_authority"),
        "sources": list(entry.get("sources") or []),
    }


def reader_label(summary: dict) -> str:
    names: list[str] = []
    for reader in summary["engine"]["readers"]:
        name = str(reader.get("reader") or "")
        if name and name not in names:
            names.append(name)
    return "+".join(names) if names else "none"


def split_source(source: dict) -> tuple[str, str]:
    kind = str(source.get("kind") or "?")
    ref = str(source.get("ref") or "")
    if kind == "retail" and ref.startswith("data/retail/"):
        ref = ref[len("data/retail/") :]
    return kind, ref


def render_key_summary(summary: dict) -> list[str]:
    markers = "+".join(summary["markers"]) or "?"
    lines = [
        f"KEY {summary['key']}  {markers}  status={summary['status']}  "
        f"retail={summary['retail']['occurrences']}  engine={reader_label(summary)}"
    ]
    modenc = summary["modenc"]
    if modenc["documented"]:
        default = modenc.get("default")
        lines.append(f"  ModEnc: 默认 {default}" if default else "  ModEnc: 默认 (未标注)")
    else:
        lines.append("  ModEnc: (未收录)")
    groups: dict[str, list[str]] = {}
    for source in summary["sources"]:
        if not isinstance(source, dict):
            continue
        kind, ref = split_source(source)
        groups.setdefault(kind, []).append(ref)
    if groups:
        order = ["retail", "engine", "modenc"]
        order += [kind for kind in groups if kind not in order]
        body = " | ".join(
            f"{kind} {', '.join(groups[kind])}" for kind in order if kind in groups
        )
        lines.append(f"  sources: {body}")
    else:
        lines.append("  sources: (none)")
    return lines


def build_missing_entries(catalog: dict[str, dict]) -> list[dict]:
    """Retail keys with no ModEnc page: official_retail=true, modenc.documented=false."""
    entries: list[dict] = []
    for key_lower in sorted(catalog):
        entry = catalog[key_lower]
        modenc = entry.get("modenc") if isinstance(entry.get("modenc"), dict) else {}
        if entry.get("official_retail") is not True or modenc.get("documented") is not False:
            continue
        retail = entry.get("retail") if isinstance(entry.get("retail"), dict) else {}
        samples: list[str] = []
        for sample in retail.get("samples") or []:
            if not isinstance(sample, dict):
                continue
            file_name = sample.get("file")
            line = sample.get("line")
            if file_name and isinstance(line, int):
                samples.append(f"{file_name}:{line}")
            if len(samples) == 3:
                break
        entries.append(
            {
                "key": entry.get("key", key_lower),
                "official_retail": True,
                "markers": list(entry.get("markers") or []),
                "sections": list(retail.get("sections") or []),
                "samples": samples,
                "modenc": {"documented": False},
            }
        )
    return entries


def tail_text(text: str, limit: int = 600) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) > limit:
        compact = compact[-limit:]
    return console_safe(compact)


def _absolute_if_exists(value: str | None) -> str | None:
    """Resolve an existing relative path before forwarding it to asset.

    ``asset`` resolves ``--map`` against the retail root, not this process's
    cwd, so a relative caller path that exists here must be made absolute.
    """
    if value is None:
        return None
    path = Path(value)
    return str(path.resolve()) if path.exists() else value


def run_runtime_check(args: argparse.Namespace) -> dict:
    """Run the engine's own ``asset ini-get``; never reimplement its parsing."""
    command = [
        _absolute_if_exists(str(args.asset_exe)) or str(args.asset_exe),
        "ini-get",
        args.section,
        args.key,
        "--domain",
        args.domain,
        "--reader",
        args.reader,
    ]
    if args.default is not None:
        command += ["--default", str(args.default)]
    if args.capacity is not None:
        command += ["--capacity", str(args.capacity)]
    if args.map is not None:
        command += ["--map", _absolute_if_exists(args.map) or args.map]
    if args.mode_id is not None:
        command += ["--mode-id", str(args.mode_id)]
    if args.ra2_dir is not None:
        command += ["--ra2-dir", _absolute_if_exists(args.ra2_dir) or args.ra2_dir]

    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUNTIME_TIMEOUT,
        )
    except FileNotFoundError:
        return {
            "status": "unavailable",
            "command": command,
            "reason": f"asset executable not found: {args.asset_exe}",
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "unavailable",
            "command": command,
            "reason": f"asset timed out after {RUNTIME_TIMEOUT}s",
        }
    except OSError as exc:
        return {
            "status": "unavailable",
            "command": command,
            "reason": f"cannot run asset: {exc}",
        }

    if proc.returncode != 0:
        return {
            "status": "error",
            "command": command,
            "reason": f"asset exited {proc.returncode}",
            "stderr": tail_text(proc.stderr),
        }
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "command": command,
            "reason": "asset stdout is not JSON",
            "stdout": tail_text(proc.stdout),
            "stderr": tail_text(proc.stderr),
        }
    return {"status": "ok", "command": command, "report": report}


def matches(text: str, wanted: str, exact: bool) -> bool:
    if exact:
        return text == wanted
    return text.lower() == wanted.lower()


def value_matches(text: str, wanted: str, exact: bool) -> bool:
    if exact:
        return text == wanted
    return wanted.lower() in text.lower()


def run_lookup(
    docs: list[dict],
    engine_by_key: dict[str, list[dict]],
    *,
    section: str | None,
    key: str | None,
    file: str | None,
    value: str | None,
    exact: bool,
) -> list[dict]:
    results: list[dict] = []
    for doc in docs:
        if file is not None and not matches(doc.get("file", ""), file, exact):
            continue
        for sec in doc.get("sections", []):
            if section is not None and not matches(sec.get("name", ""), section, exact):
                continue
            for row in sec.get("keys", []):
                if key is not None and not matches(row.get("key", ""), key, exact):
                    continue
                if value is not None and not value_matches(
                    row.get("value", ""), value, exact
                ):
                    continue
                key_lower = row.get("key_lower") or row.get("key", "").lower()
                results.append(
                    {
                        "file": doc.get("file", ""),
                        "line": row.get("line"),
                        "section": sec.get("name", ""),
                        "key": row.get("key", ""),
                        "value": row.get("value", ""),
                        "raw": row.get("raw", ""),
                        "comment": row.get("comment", ""),
                        "status": (
                            "engine_read" if key_lower in engine_by_key else "retail_only"
                        ),
                    }
                )
    return results


def collect_retail_keys(docs: list[dict]) -> tuple[set[str], Counter, dict[str, str], int]:
    keys: set[str] = set()
    occurrences: Counter = Counter()
    display: dict[str, str] = {}
    total = 0
    for doc in docs:
        for sec in doc.get("sections", []):
            for row in sec.get("keys", []):
                key_lower = row.get("key_lower") or row.get("key", "").lower()
                if not key_lower:
                    continue
                keys.add(key_lower)
                occurrences[key_lower] += 1
                display.setdefault(key_lower, row.get("key", key_lower))
                total += 1
    return keys, occurrences, display, total


def reader_group(readers: set[str]) -> str:
    if any(reader.startswith("read_ares_") for reader in readers):
        return "read_ares_*"
    if any(reader.startswith("read_phobos_") for reader in readers):
        return "read_phobos_*"
    return "other"


def top_entries(
    keys: set[str],
    display: dict[str, str],
    weight: Counter,
    limit: int,
    weight_name: str,
) -> list[dict]:
    ordered = sorted(keys, key=lambda k: (-weight.get(k, 0), k))
    return [
        {"key": display.get(k, k), weight_name: weight.get(k, 0)}
        for k in ordered[:limit]
    ]


def build_coverage(
    docs: list[dict], engine_payload: dict, engine_by_key: dict[str, list[dict]]
) -> tuple[dict, str]:
    retail_keys, retail_occurrences, retail_display, retail_total = collect_retail_keys(
        docs
    )
    engine_keys = set(engine_by_key)
    intersection = retail_keys & engine_keys
    retail_only = retail_keys - engine_keys
    engine_only = engine_keys - retail_keys

    engine_call_sites: Counter = Counter(
        {key: len(entries) for key, entries in engine_by_key.items()}
    )
    engine_display: dict[str, str] = {}
    for key, entries in engine_by_key.items():
        engine_display.setdefault(key, entries[0].get("key", key))

    groups: dict[str, set[str]] = {
        "read_ares_*": set(),
        "read_phobos_*": set(),
        "other": set(),
    }
    for key in engine_only:
        readers = {str(entry.get("reader", "")) for entry in engine_by_key[key]}
        groups[reader_group(readers)].add(key)

    group_payload = {
        group: {
            "count": len(keys),
            "top": top_entries(
                keys, engine_display, engine_call_sites, GROUP_TOP_N, "call_sites"
            ),
        }
        for group, keys in groups.items()
    }
    group_sum = sum(len(keys) for keys in groups.values())

    retail_unique = len(retail_keys)
    engine_unique = len(engine_keys)
    report = {
        "retail_unique": retail_unique,
        "engine_unique": engine_unique,
        "intersection": len(intersection),
        "retail_only": {
            "count": len(retail_only),
            "top": top_entries(
                retail_only, retail_display, retail_occurrences, TOP_N, "occurrences"
            ),
        },
        "engine_only": {
            "count": len(engine_only),
            "by_reader_group": group_payload,
            "top": top_entries(
                engine_only, engine_display, engine_call_sites, TOP_N, "call_sites"
            ),
        },
        "engine_unique_reported": engine_payload.get("unique_keys"),
        "engine_entries": len(engine_payload.get("entries") or []),
        "retail": {
            "files": len(docs),
            "total_keys": retail_total,
            "unique_keys": retail_unique,
        },
        "engine": {
            "call_sites": len(engine_payload.get("entries") or []),
            "unique_keys_reported": engine_payload.get("unique_keys"),
            "unique_keys_case_insensitive": engine_unique,
        },
        "self_check": {
            "retail_equation": retail_unique
            == len(intersection) + len(retail_only),
            "engine_equation": engine_unique
            == len(intersection) + len(engine_only),
            "group_sum": group_sum == len(engine_only),
        },
    }

    markdown = render_coverage_markdown(report)
    return report, markdown


def render_coverage_markdown(report: dict) -> str:
    lines = [
        "# Retail INI ↔ VERA20K key coverage",
        "",
        "Deterministic report generated by `scripts/lookup.py --coverage`; no timestamps.",
        "",
        "## Summary",
        "",
        "| metric | value |",
        "| --- | ---: |",
        f"| retail unique keys | {report['retail_unique']} |",
        f"| engine unique keys (case-insensitive) | {report['engine_unique']} |",
        f"| intersection | {report['intersection']} |",
        f"| retail only | {report['retail_only']['count']} |",
        f"| engine only | {report['engine_only']['count']} |",
        f"| engine unique keys (as reported) | {report['engine_unique_reported']} |",
        "",
        "## engine-only keys by reader prefix",
        "",
        "| group | keys |",
        "| --- | ---: |",
    ]
    for group, payload in report["engine_only"]["by_reader_group"].items():
        lines.append(f"| `{group}` | {payload['count']} |")
    lines.extend(
        [
            "",
            f"## Top {len(report['retail_only']['top'])} retail-only keys (by retail occurrences)",
            "",
            "| key | occurrences |",
            "| --- | ---: |",
        ]
    )
    for row in report["retail_only"]["top"]:
        lines.append(f"| `{row['key']}` | {row['occurrences']} |")
    lines.extend(
        [
            "",
            f"## Top {len(report['engine_only']['top'])} engine-only keys (by engine call sites)",
            "",
            "| key | call sites |",
            "| --- | ---: |",
        ]
    )
    for row in report["engine_only"]["top"]:
        lines.append(f"| `{row['key']}` | {row['call_sites']} |")
    lines.append("")
    return "\n".join(lines)


def write_coverage(reports_dir: Path, report: dict, markdown: str) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "key-coverage.json"
    md_path = reports_dir / "key-coverage.md"
    json_path.write_text(render_json(report), encoding="utf-8", newline="\n")
    md_path.write_text(markdown, encoding="utf-8", newline="\n")
    return json_path, md_path


def format_value(value: str, limit: int = 200) -> str:
    text = value.replace("\r", " ").replace("\n", " ")
    text = text if len(text) <= limit else text[:limit] + "..."
    return console_safe(text)


def main(argv: list[str] | None = None) -> int:
    configure_stdout()
    parser = argparse.ArgumentParser(
        description="Query the retail INI index, explain keys from the field catalog, "
        "and optionally ask asset.exe for the VERA20K runtime accessor."
    )
    parser.add_argument("--section", help="exact section name")
    parser.add_argument("--key", help="exact key name")
    parser.add_argument("--file", help="exact INI file name, e.g. rulesmd.ini")
    parser.add_argument("--value", help="value substring (exact with --exact)")
    parser.add_argument(
        "--exact",
        action="store_true",
        help="case-sensitive comparison; --value becomes an exact match",
    )
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument(
        "--coverage", action="store_true", help="write retail-vs-engine coverage reports"
    )
    parser.add_argument(
        "--explain-only",
        action="store_true",
        help="print only key_summary (requires --key); no retail hit list",
    )
    parser.add_argument(
        "--missing",
        action="store_true",
        help="list official retail keys without a ModEnc explanation",
    )
    parser.add_argument(
        "--runtime-check",
        action="store_true",
        help="ask asset.exe ini-get for the runtime accessor (requires --section and --key)",
    )
    parser.add_argument(
        "--asset-exe",
        type=Path,
        default=DEFAULT_ASSET_EXE,
        help=f"asset executable for --runtime-check (default: {DEFAULT_ASSET_EXE})",
    )
    parser.add_argument("--ra2-dir", help="retail install root passed to asset")
    parser.add_argument(
        "--domain",
        choices=("rules", "art"),
        default="rules",
        help="asset ini-get domain (default: rules)",
    )
    parser.add_argument(
        "--reader",
        choices=("raw", "int", "bool", "double", "string", "range", "speed", "coord"),
        default="raw",
        help="asset ini-get accessor (default: raw)",
    )
    parser.add_argument("--map", help="map name/path passed to asset (required with --domain rules)")
    parser.add_argument("--mode-id", type=int, help="skirmish MPModesMD row passed to asset")
    parser.add_argument("--default", help="typed reader default passed to asset")
    parser.add_argument("--capacity", type=int, help="native string capacity passed to asset")
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--engine-keys", type=Path, default=DEFAULT_ENGINE_KEYS)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    args = parser.parse_args(argv)

    filters = {
        name: value
        for name in ("section", "key", "file", "value")
        if (value := getattr(args, name)) is not None
    }
    if args.coverage and (filters or args.missing or args.explain_only or args.runtime_check):
        parser.error(
            "--coverage cannot be combined with "
            "--section/--key/--file/--value/--missing/--explain-only/--runtime-check"
        )
    if args.missing and filters:
        parser.error("--missing cannot be combined with --section/--key/--file/--value")
    if args.missing and (args.explain_only or args.runtime_check):
        parser.error("--missing cannot be combined with --explain-only/--runtime-check")
    if args.explain_only and not args.key:
        parser.error("--explain-only requires --key")
    if args.explain_only and (args.section or args.file or args.value):
        parser.error("--explain-only only accepts --key")
    if args.runtime_check and not (args.section and args.key):
        parser.error("--runtime-check requires --section and --key")
    if args.runtime_check and str(args.asset_exe).strip() in ("", "."):
        parser.error("--runtime-check needs --asset (or set VERA20K_ASSET)")
    if not (args.coverage or args.missing or args.explain_only or filters):
        parser.error(
            "give at least one of --section/--key/--file/--value, or "
            "--coverage/--missing/--explain-only"
        )

    need_catalog = bool(args.key) or args.missing or args.explain_only
    catalog = load_catalog(args.catalog) if need_catalog else {}

    if args.explain_only:
        assert args.key is not None
        entry = catalog.get(args.key.lower())
        if entry is None:
            print(
                console_safe(f"warning: no catalog entry for key {args.key!r}"),
                file=sys.stderr,
            )
            key_summary = None
        else:
            key_summary = build_key_summary(entry)
        if args.as_json:
            payload = {"query": {"key": args.key}, "key_summary": key_summary}
            print(render_json(payload, ensure_ascii=True), end="")
            return 0
        if key_summary is None:
            print(printable(f"KEY {args.key}  (not in field catalog)"))
        else:
            for line in render_key_summary(key_summary):
                print(printable(line))
        return 0

    if args.missing:
        if not catalog:
            print(
                console_safe("error: field catalog unavailable; cannot list missing keys"),
                file=sys.stderr,
            )
            return 2
        missing_entries = build_missing_entries(catalog)
        if args.as_json:
            print(
                render_json(
                    {"count": len(missing_entries), "entries": missing_entries},
                    ensure_ascii=True,
                ),
                end="",
            )
            return 0
        print(printable(f"missing: {len(missing_entries)} official retail keys without ModEnc"))
        for entry in missing_entries:
            samples = ", ".join(entry["samples"]) if entry["samples"] else "-"
            print(
                printable(
                    f"{entry['key']}  sections={len(entry['sections'])}  samples: {samples}"
                )
            )
        return 0

    try:
        docs = load_index_docs(args.index_dir)
        engine_payload, engine_by_key = load_engine_keys(args.engine_keys)
    except CliError as exc:
        print(console_safe(f"error: {exc}"), file=sys.stderr)
        return 2

    if args.coverage:
        report, markdown = build_coverage(docs, engine_payload, engine_by_key)
        json_path, md_path = write_coverage(args.reports_dir, report, markdown)
        if args.as_json:
            print(render_json(report, ensure_ascii=True), end="")
        else:
            print(
                "coverage: "
                f"retail_unique={report['retail_unique']} "
                f"engine_unique={report['engine_unique']} "
                f"intersection={report['intersection']} "
                f"retail_only={report['retail_only']['count']} "
                f"engine_only={report['engine_only']['count']}"
            )
            groups = report["engine_only"]["by_reader_group"]
            print(
                "engine-only groups: "
                + ", ".join(f"{group}={payload['count']}" for group, payload in groups.items())
            )
            print(console_safe(f"wrote {json_path} and {md_path}"))
        return 0

    results = run_lookup(
        docs,
        engine_by_key,
        section=args.section,
        key=args.key,
        file=args.file,
        value=args.value,
        exact=args.exact,
    )
    status_counts = Counter(row["status"] for row in results)
    query = {
        "section": args.section,
        "key": args.key,
        "file": args.file,
        "value": args.value,
        "exact": args.exact,
    }

    key_summary = None
    if args.key is not None:
        entry = catalog.get(args.key.lower())
        if entry is None:
            print(
                console_safe(f"warning: no catalog entry for key {args.key!r}"),
                file=sys.stderr,
            )
        else:
            key_summary = build_key_summary(entry)

    runtime_check = run_runtime_check(args) if args.runtime_check else None

    if args.as_json:
        payload = {
            "query": query,
            "count": len(results),
            "status_counts": {
                "engine_read": status_counts.get("engine_read", 0),
                "retail_only": status_counts.get("retail_only", 0),
            },
            "results": results,
        }
        if args.key is not None:
            payload["key_summary"] = key_summary
        if runtime_check is not None:
            payload["runtime_check"] = runtime_check
        if not results:
            payload["message"] = "no matches"
            print("no matches", file=sys.stderr)
        print(render_json(payload, ensure_ascii=True), end="")
        return 0

    if key_summary is not None:
        for line in render_key_summary(key_summary):
            print(printable(line))

    if not results:
        print("no matches")
    else:
        print(
            f"matches: {len(results)} "
            f"(engine_read={status_counts.get('engine_read', 0)}, "
            f"retail_only={status_counts.get('retail_only', 0)})"
        )
        for row in results:
            print(
                console_safe(
                    f"{row['file']}:{row['line']}  [{row['status']}]  "
                    f"[{row['section']}] {row['key']} = {format_value(row['value'])}"
                )
            )

    if runtime_check is not None:
        print(printable(f"runtime: {runtime_check['status']}"))
        if runtime_check.get("reason"):
            print(printable(f"  reason: {runtime_check['reason']}"))
        print(printable(f"  command: {' '.join(runtime_check['command'])}"))
        if "report" in runtime_check:
            for line in json.dumps(
                runtime_check["report"], indent=2, ensure_ascii=False
            ).splitlines():
                print(printable(f"  {line}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
