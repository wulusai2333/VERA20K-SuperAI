#!/usr/bin/env python3
"""Fetch ModEnc flag pages and parse their ``{{Flag}}`` templates (stage 2B).

What this does
--------------
* Targets: retail INI unique keys (``data/index/*.json``, ``key_lower``)
  intersected with ModEnc page titles from ``data/modenc/page-index.json``,
  case-insensitively. Case-variant titles (e.g. ``Underwater`` / ``UnderWater``)
  collapse to one page: prefer the spelling that matches the retail key, else
  the oldest (smallest) pageid. Targets are written to
  ``data/modenc/target-keys.json``.
* Fetch: MediaWiki API ``action=query&prop=revisions&rvprop=content&rvslots=main``
  in batches of at most 50 titles, ``formatversion=2``, ``maxlag=5``, with a
  custom User-Agent that names this skill and credits ModEnc. At most one
  request per ``--sleep`` seconds (default 1.0); the throttle also applies to
  retries. Batch/page failures are recorded and the run continues.
* Cache: raw wikitext per page at ``data/modenc/pages/<pageid>.wikitext``.
  An existing file is reused, so an interrupted run resumes where it stopped;
  ``--offline`` parses only the cache and never touches the network.
* Parse: the first ``{{Flag...}}`` template on the page (case-insensitive
  template name). The template body is split on top-level ``|`` (nested
  ``{{...}}`` and ``[[...]]`` are respected, ``\\|`` is a literal pipe, not a
  separator). Top-level ``name=...`` parameters become ``params``; ``files``
  and ``types`` are expanded into lists (``{{Categ|ini=...}}`` and
  ``{{Categ|Type}}`` first arguments, plus plain comma/space separated names,
  with HTML comments and wikilinks handled). Pages without a Flag template are
  counted as ``no_template`` and get no entry.

Output (deterministic: sorted keys, no timestamps, UTF-8 + LF)
--------------------------------------------------------------
* ``data/modenc/target-keys.json``
* ``data/modenc/flags.json``
    ``{source, license, attribution, target_keys, matched, parsed,
    no_template, failed, entries: {key: {...}}, unmatched_keys: []}``
    ``unmatched_keys`` lists target keys whose page content could not be
    obtained (network/API failure or a page missing from the response); it is
    empty on a complete run and equals ``failed`` in size.
* ``data/modenc/fetch-report.md``

License: ModEnc content is Public Domain, but attribution to ModEnc
(https://modenc.renegadeprojects.com) is required where it is reused.

CLI
---
``--limit N`` (smoke run over the first N targets), ``--offline`` (cache only),
``--selftest`` (template parser assertions), ``--sleep SECONDS``,
``--timeout SECONDS``, plus path overrides for tests.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = SKILL_DIR / "data"
DEFAULT_INDEX_DIR = DATA_DIR / "index"
DEFAULT_MODENC_DIR = DATA_DIR / "modenc"

API_URL = "https://modenc.renegadeprojects.com/api.php"
SOURCE_LABEL = "ModEnc MediaWiki API"
LICENSE_LABEL = "Public Domain"
ATTRIBUTION = "ModEnc (https://modenc.renegadeprojects.com), content Public Domain"
USER_AGENT = (
    "ra2-yr-vera20k-ini/0.1 (DSH skill fetch_modenc.py; "
    "ModEnc content is Public Domain; attribution: https://modenc.renegadeprojects.com)"
)
BATCH_SIZE = 50
DEFAULT_SLEEP = 1.0
DEFAULT_TIMEOUT = 30.0
MAXLAG_RETRY_SLEEP = 5.0

PAGES_DIRNAME = "pages"

# {{Flag ...}} / {{flag ...}} but not e.g. {{Flagged}}. The template name must be
# followed by a pipe, the template close, or a line break (parameters may start
# on their own line).
FLAG_RE = re.compile(r"\{\{\s*[Ff][Ll][Aa][Gg]\s*(?=[|}\n\r])")
CATEG_RE = re.compile(r"\{\{\s*[Cc][Aa][Tt][Ee][Gg]\s*\|")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
LINK_RE = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")
# Plain-text leftovers are only accepted when they look like a ModEnc type
# name (CamelCase). This drops prose fragments such as "or"/"only" that survive
# when a value mixes {{Categ|...}} with explanatory text.
PLAIN_TYPE_RE = re.compile(r"[A-Z][A-Za-z0-9_]*")
FILE_NAME_RE = re.compile(r"[A-Za-z0-9_().\-]+\.ini")


class FetchError(Exception):
    """A batch could not be fetched (network, HTTP, API error or bad JSON)."""


# ---------------------------------------------------------------------------
# deterministic output
# ---------------------------------------------------------------------------


def render_json(obj: object) -> str:
    """Canonical JSON text: insertion order preserved, 2-space indent, UTF-8, LF."""
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def console_safe(text: str) -> str:
    return text.encode("ascii", "backslashreplace").decode("ascii")


# ---------------------------------------------------------------------------
# wikitext helpers
# ---------------------------------------------------------------------------


def strip_comments(text: str) -> str:
    return COMMENT_RE.sub("", text)


def find_balanced(text: str, start: int) -> int:
    """Return the index just past the ``}}`` that closes the ``{{`` at *start*.

    Returns ``len(text)`` when the template is unterminated.
    """
    depth = 0
    i = start
    while i < len(text):
        pair = text[i : i + 2]
        if pair == "{{":
            depth += 1
            i += 2
            continue
        if pair == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
            continue
        i += 1
    return len(text)


def split_top_level(text: str, sep: str) -> list[str]:
    """Split on *sep* only outside ``{{...}}`` / ``[[...]]``; unescape ``\\|``."""
    parts: list[str] = []
    buf: list[str] = []
    curly = 0
    link = 0
    i = 0
    while i < len(text):
        pair = text[i : i + 2]
        if pair == "{{":
            curly += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "}}":
            if curly:
                curly -= 1
            buf.append(pair)
            i += 2
            continue
        if pair == "[[":
            link += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "]]":
            if link:
                link -= 1
            buf.append(pair)
            i += 2
            continue
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] == sep:
            # Escaped pipe: literal character, never a separator.
            buf.append(sep)
            i += 2
            continue
        if ch == sep and curly == 0 and link == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def split_first_top_level(text: str, sep: str) -> tuple[str, bool, str]:
    parts = split_top_level(text, sep)
    if len(parts) == 1:
        return parts[0], False, ""
    return parts[0], True, sep.join(parts[1:])


def add_unique(items: list[str], value: str) -> None:
    if value and value not in items:
        items.append(value)


def remove_ranges(text: str, ranges: list[tuple[int, int]]) -> str:
    """Remove [start, end) spans, keeping the rest of the text."""
    if not ranges:
        return text
    out: list[str] = []
    pos = 0
    for start, end in sorted(ranges):
        if start < pos:
            continue
        out.append(text[pos:start])
        pos = end
    out.append(text[pos:])
    return "".join(out)


def strip_links(text: str) -> str:
    """``[[Target|display]]`` -> display, ``[[Target]]`` -> Target."""

    def replace(match: re.Match[str]) -> str:
        target = match.group(1).strip()
        display = (match.group(2) or "").strip()
        return display or target

    return LINK_RE.sub(replace, text)


def remove_balanced_parens(text: str) -> str:
    """Drop balanced ``(...)`` groups, e.g. the ``(RA)`` / ``(TS to YR)`` qualifiers.

    Only used for plain-text ``types=`` leftovers; ``files=`` values such as
    ``rules(md).ini`` legitimately contain parentheses and are left alone.
    """
    out: list[str] = []
    starts: list[int] = []
    for char in text:
        if char == "(":
            starts.append(len(out))
            out.append(char)
        elif char == ")" and starts:
            del out[starts.pop() :]
        else:
            out.append(char)
    return "".join(out)


def categ_templates(text: str) -> list[tuple[int, int, list[str]]]:
    """Locate ``{{Categ|...}}`` templates; return (start, end, top-level args)."""
    found: list[tuple[int, int, list[str]]] = []
    pos = 0
    while True:
        match = CATEG_RE.search(text, pos)
        if match is None:
            break
        end = find_balanced(text, match.start())
        if end <= match.start():
            break
        body = text[match.start() + 2 : end - 2]
        args = [part.strip() for part in split_top_level(body, "|")[1:]]
        found.append((match.start(), end, args))
        pos = end
    return found


# ---------------------------------------------------------------------------
# {{Flag}} parsing
# ---------------------------------------------------------------------------


def find_flag_template(text: str) -> str | None:
    """Return the first ``{{Flag...}}`` template on the page, or None."""
    match = FLAG_RE.search(text)
    if match is None:
        return None
    end = find_balanced(text, match.start())
    if end <= match.start():
        return None
    return text[match.start() : end]


def parse_params(body: str) -> dict[str, str]:
    """Parse top-level ``|name=value`` parameters of a template body.

    Positional parameters are stored under ``"1"``, ``"2"``, ... in order.
    Later duplicates of the same named parameter win (MediaWiki semantics).
    """
    params: dict[str, str] = {}
    positional = 0
    for raw in split_top_level(body, "|")[1:]:
        piece = raw.strip()
        if not piece:
            continue
        left, found, right = split_first_top_level(piece, "=")
        if found:
            name = left.strip()
            if name:
                params[name] = right.strip()
        else:
            positional += 1
            params[str(positional)] = piece
    return params


def get_param(params: dict[str, str], name: str) -> str | None:
    """Case-insensitive named parameter lookup (first spelling wins)."""
    wanted = name.lower()
    for key, value in params.items():
        if key.lower() == wanted:
            return value
    return None


def parse_files(value: str | None) -> list[str]:
    """Expand a ``files=`` value into a list of file/category labels."""
    if value is None:
        return []
    text = strip_comments(value)
    out: list[str] = []
    ranges: list[tuple[int, int]] = []
    for start, end, args in categ_templates(text):
        ranges.append((start, end))
        if not args:
            continue
        first = args[0]
        if first.lower().startswith("ini="):
            for piece in re.split(r"[,;/]", first[4:]):
                piece = piece.strip()
                if piece:
                    add_unique(out, piece)
        elif "=" not in first:
            for piece in re.split(r"[,;]", first):
                piece = piece.strip()
                if piece:
                    add_unique(out, piece)
    remainder = strip_links(remove_ranges(text, ranges))
    for fragment in re.split(r"[,;]", remainder):
        fragment = fragment.strip(" \t\r\n()[]'\",")
        if FILE_NAME_RE.fullmatch(fragment):
            add_unique(out, fragment)
    return out


def parse_types(value: str | None) -> list[str]:
    """Expand a ``types=`` value into a list of ModEnc type categories."""
    if value is None:
        return []
    text = strip_comments(value)
    out: list[str] = []
    ranges: list[tuple[int, int]] = []
    for start, end, args in categ_templates(text):
        ranges.append((start, end))
        if not args:
            continue
        first = args[0]
        if "=" in first:
            continue
        # {{Categ|Mission Control}} and friends: category names may contain
        # spaces, so accept the first argument as-is instead of requiring an
        # identifier shape. Comma-separated categories are split.
        for piece in re.split(r"[,;]", first):
            piece = piece.strip(" \t")
            if piece:
                add_unique(out, piece)
    remainder = strip_links(remove_balanced_parens(remove_ranges(text, ranges)))
    for fragment in re.split(r"[,;]", remainder):
        fragment = fragment.strip(" \t\r\n()[]'\",")
        if PLAIN_TYPE_RE.fullmatch(fragment):
            add_unique(out, fragment)
    return out


def parse_flag(template: str, title: str = "") -> dict[str, object]:
    """Parse one ``{{Flag...}}`` template into a flag record."""
    body = template[2:-2] if template.endswith("}}") else template[2:]
    params = parse_params(body)
    values = get_param(params, "values")
    return {
        "params": params,
        "files": parse_files(get_param(params, "files")),
        "types": parse_types(get_param(params, "types")),
        "values": values,
        "default": get_param(params, "default"),
        "ra2": get_param(params, "ra2"),
        "yr": get_param(params, "yr"),
        "ares": get_param(params, "ares"),
    }


# ---------------------------------------------------------------------------
# targets
# ---------------------------------------------------------------------------


def load_retail_keys(index_dir: Path) -> dict[str, str]:
    """Map lower-case retail key -> first-seen original spelling."""
    keys: dict[str, str] = {}
    paths = sorted(p for p in index_dir.glob("*.json") if p.name != "summary.json")
    if not paths:
        raise SystemExit(f"error: no index JSON under {index_dir}; run ini_index.py first")
    for path in paths:
        doc = json.loads(path.read_text(encoding="utf-8"))
        for section in doc.get("sections", []):
            for row in section.get("keys", []):
                key = row.get("key_lower") or str(row.get("key", "")).lower()
                if not key:
                    continue
                original = row.get("key") or key
                if key not in keys:
                    keys[key] = str(original)
    return keys


def load_page_candidates(page_index_path: Path) -> dict[str, dict[int, dict[str, object]]]:
    """Map lower-case title -> {pageid: page} across all ModEnc categories."""
    payload = json.loads(page_index_path.read_text(encoding="utf-8"))
    if payload.get("status") != "ok":
        raise SystemExit(
            f"error: ModEnc page index is not ok ({payload.get('status')!r}); "
            "rerun collect_data.ps1 to refresh it"
        )
    by_title: dict[str, dict[int, dict[str, object]]] = {}
    for category in payload.get("categories", []):
        if category.get("status") not in (None, "ok"):
            continue
        for page in category.get("pages", []):
            title = page.get("title")
            pageid = page.get("pageid")
            if not isinstance(title, str) or not title or not isinstance(pageid, int):
                continue
            by_title.setdefault(title.lower(), {}).setdefault(
                pageid,
                {
                    "title": title,
                    "pageid": pageid,
                    "url": page.get("url") or "",
                },
            )
    return by_title


def build_targets(
    retail_keys: dict[str, str],
    by_title: dict[str, dict[int, dict[str, object]]],
) -> tuple[list[dict[str, object]], list[str], list[dict[str, object]]]:
    """Intersect retail keys with page titles; deterministic on case variants."""
    targets: list[dict[str, object]] = []
    unmatched: list[str] = []
    conflicts: list[dict[str, object]] = []
    for key in sorted(retail_keys):
        variants = by_title.get(key)
        if not variants:
            unmatched.append(key)
            continue
        spelling = retail_keys[key]
        candidates = sorted(
            variants.values(),
            key=lambda page: (page["title"] != spelling, page["pageid"]),
        )
        chosen = candidates[0]
        target: dict[str, object] = {
            "key": key,
            "title": chosen["title"],
            "pageid": chosen["pageid"],
            "url": chosen["url"],
        }
        if len(candidates) > 1:
            variants_sorted = [
                {"title": page["title"], "pageid": page["pageid"]}
                for page in sorted(candidates, key=lambda page: page["pageid"])
            ]
            target["title_variants"] = variants_sorted
            conflicts.append(
                {
                    "key": key,
                    "chosen": chosen["title"],
                    "variants": variants_sorted,
                }
            )
        targets.append(target)
    return targets, unmatched, conflicts


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------


class ThrottledClient:
    """One HTTP request per *sleep* seconds; single retry on maxlag/5xx."""

    def __init__(self, timeout: float, sleep: float, user_agent: str = USER_AGENT) -> None:
        self.timeout = timeout
        self.sleep = max(0.0, sleep)
        self.user_agent = user_agent
        self.requests = 0
        self._last = 0.0

    def _throttle(self) -> None:
        if self._last:
            remaining = self.sleep - (time.monotonic() - self._last)
            if remaining > 0:
                time.sleep(remaining)
        self._last = time.monotonic()

    def fetch_batch(self, titles: list[str]) -> list[dict[str, object]]:
        query = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(titles),
            "format": "json",
            "formatversion": "2",
            "maxlag": "5",
        }
        url = API_URL + "?" + urllib.parse.urlencode(query)
        last_error: Exception | None = None
        for attempt in range(2):
            self._throttle()
            self.requests += 1
            request = urllib.request.Request(
                url, headers={"User-Agent": self.user_agent, "Accept": "application/json"}
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(max(self.sleep, MAXLAG_RETRY_SLEEP))
                    continue
                raise FetchError(f"HTTP {exc.code} {exc.reason}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(max(self.sleep, MAXLAG_RETRY_SLEEP))
                    continue
                raise FetchError(f"network error: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise FetchError(f"invalid JSON: {exc}") from exc
            error = payload.get("error") if isinstance(payload, dict) else None
            if error:
                code = str(error.get("code", "unknown"))
                if code in ("maxlag", "ratelimited") and attempt == 0:
                    last_error = FetchError(f"API {code}: {error.get('info', '')}")
                    time.sleep(max(self.sleep, MAXLAG_RETRY_SLEEP))
                    continue
                raise FetchError(f"API {code}: {error.get('info', '')}")
            pages = (payload.get("query") or {}).get("pages")
            if not isinstance(pages, list):
                raise FetchError("API response has no query.pages list")
            return pages
        raise FetchError(f"fetch failed: {last_error}")


def page_content(page: dict[str, object]) -> str | None:
    revisions = page.get("revisions")
    if not isinstance(revisions, list) or not revisions:
        return None
    slots = revisions[0].get("slots") if isinstance(revisions[0], dict) else None
    if not isinstance(slots, dict):
        return None
    main = slots.get("main")
    if not isinstance(main, dict):
        return None
    content = main.get("content")
    return content if isinstance(content, str) else None


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


def plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def run(
    *,
    index_dir: Path,
    modenc_dir: Path,
    limit: int | None,
    offline: bool,
    sleep: float,
    timeout: float,
) -> int:
    page_index_path = modenc_dir / "page-index.json"
    if not page_index_path.is_file():
        print(f"error: {page_index_path} missing", file=sys.stderr)
        return 2
    if not index_dir.is_dir():
        print(f"error: {index_dir} missing; run ini_index.py first", file=sys.stderr)
        return 2

    started = time.monotonic()
    retail_keys = load_retail_keys(index_dir)
    by_title = load_page_candidates(page_index_path)
    targets, retail_only, conflicts = build_targets(retail_keys, by_title)
    if limit is not None:
        if limit <= 0:
            print("error: --limit must be positive", file=sys.stderr)
            return 2
        targets = targets[:limit]

    target_doc = {
        "source": SOURCE_LABEL,
        "license": LICENSE_LABEL,
        "attribution": ATTRIBUTION,
        "retail_unique_keys": len(retail_keys),
        "retail_only_count": len(retail_only),
        "count": len(targets),
        "targets": targets,
        "title_conflicts": conflicts,
    }
    target_path = modenc_dir / "target-keys.json"
    write_text(target_path, render_json(target_doc))

    pages_dir = modenc_dir / PAGES_DIRNAME
    pages_dir.mkdir(parents=True, exist_ok=True)

    client = ThrottledClient(timeout=timeout, sleep=sleep)
    entries: dict[str, dict[str, object]] = {}
    parsed = 0
    no_template = 0
    failed = 0
    failed_details: list[dict[str, str]] = []
    no_template_keys: list[str] = []
    requests = 0

    def record_result(target: dict[str, object], content: str | None, error: str | None) -> None:
        nonlocal parsed, no_template, failed
        key = str(target["key"])
        if content is None:
            failed += 1
            failed_details.append(
                {"key": key, "title": str(target["title"]), "error": error or "no content"}
            )
            return
        template = find_flag_template(content)
        if template is None:
            no_template += 1
            no_template_keys.append(key)
            return
        record = parse_flag(template, str(target["title"]))
        entry = {
            "key": key,
            "title": target["title"],
            "pageid": target["pageid"],
            "url": target["url"],
            "params": record["params"],
            "files": record["files"],
            "types": record["types"],
            "values": record["values"],
            "default": record["default"],
            "ra2": record["ra2"],
            "yr": record["yr"],
            "ares": record["ares"],
        }
        entries[key] = entry
        parsed += 1

    # Cached pages first: reuse everything already on disk (resume / offline).
    pending: list[dict[str, object]] = []
    for target in targets:
        cache_path = pages_dir / f"{target['pageid']}.wikitext"
        if cache_path.is_file():
            try:
                content = cache_path.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError):
                pending.append(target)
                continue
            record_result(target, content, None)
        else:
            pending.append(target)

    batch_errors = 0
    if offline:
        for target in pending:
            record_result(target, None, "no cached wikitext (offline)")
    else:
        for offset in range(0, len(pending), BATCH_SIZE):
            batch = pending[offset : offset + BATCH_SIZE]
            titles = [str(target["title"]) for target in batch]
            try:
                pages = client.fetch_batch(titles)
            except FetchError as exc:
                batch_errors += 1
                for target in batch:
                    record_result(target, None, f"batch failed: {exc}")
                continue
            returned: dict[str, dict[str, object]] = {}
            for page in pages:
                title = page.get("title")
                if isinstance(title, str):
                    returned[title.lower()] = page
            for target in batch:
                page = returned.get(str(target["title"]).lower())
                if page is None or page.get("missing"):
                    record_result(target, None, "page missing from API response")
                    continue
                content = page_content(page)
                if content is None:
                    record_result(target, None, "page has no main-slot content")
                    continue
                try:
                    write_bytes(
                        pages_dir / f"{target['pageid']}.wikitext",
                        content.encode("utf-8"),
                    )
                except OSError as exc:
                    record_result(target, None, f"cache write failed: {exc}")
                    continue
                record_result(target, content, None)

    requests = client.requests
    matched = parsed + no_template + failed
    elapsed = time.monotonic() - started
    unmatched_keys = sorted(str(item["key"]) for item in failed_details)

    flags_doc = {
        "source": f"{SOURCE_LABEL} ({API_URL})",
        "license": LICENSE_LABEL,
        "attribution": ATTRIBUTION,
        "target_keys": len(targets),
        "matched": matched,
        "parsed": parsed,
        "no_template": no_template,
        "failed": failed,
        "entries": entries,
        "unmatched_keys": unmatched_keys,
    }
    flags_path = modenc_dir / "flags.json"
    write_text(flags_path, render_json(flags_doc))

    cache_count = len(list(pages_dir.glob("*.wikitext")))
    report_lines = [
        "# ModEnc {{Flag}} fetch report",
        "",
        f"- Source: [{SOURCE_LABEL}]({API_URL})",
        f"- License: {LICENSE_LABEL} — attribution to {ATTRIBUTION}",
        "- Generated by `scripts/fetch_modenc.py`; no timestamps, deterministic.",
        f"- Mode: {'offline (cache only)' if offline else 'network fetch'}",
        "",
        "## Counts",
        "",
        f"- Retail unique keys: {len(retail_keys)}",
        f"- Target keys (retail ∩ ModEnc page titles): {len(targets)}",
        f"- Retail keys without a ModEnc page: {len(retail_only)}",
        f"- Matched (targets processed): {matched}",
        f"- Parsed `{{{{Flag}}}}` templates: {parsed}",
        f"- No `{{{{Flag}}}}` template: {no_template}",
        f"- Failed: {failed}",
        f"- Cached wikitext pages: {cache_count}",
        f"- Parse rate: {parsed}/{matched} = "
        + (f"{(parsed / matched) * 100:.1f}%" if matched else "n/a"),
        "",
    ]
    if conflicts:
        report_lines += ["## Case-variant title conflicts", ""]
        for conflict in conflicts:
            variants = ", ".join(
                f"{item['title']} (#{item['pageid']})" for item in conflict["variants"]
            )
            report_lines.append(f"- `{conflict['key']}` → chose {conflict['chosen']}; {variants}")
        report_lines.append("")
    report_lines += [f"## Failed pages ({len(failed_details)})", ""]
    if failed_details:
        for item in failed_details:
            report_lines.append(f"- `{item['key']}` ({item['title']}): {item['error']}")
    else:
        report_lines.append("- none")
    report_lines += ["", f"## Unmatched keys — top 30 of {len(unmatched_keys)}", ""]
    if unmatched_keys:
        for key in unmatched_keys[:30]:
            report_lines.append(f"- `{key}`")
    else:
        report_lines.append("- none")
    report_lines += ["", f"## Pages without a Flag template ({len(no_template_keys)})", ""]
    if no_template_keys:
        for key in no_template_keys[:30]:
            report_lines.append(f"- `{key}`")
        if len(no_template_keys) > 30:
            report_lines.append(f"- ... {len(no_template_keys) - 30} more")
    else:
        report_lines.append("- none")
    report_lines += [
        "",
        "## License and attribution",
        "",
        "ModEnc content is **Public Domain**; attribution to ModEnc "
        "(https://modenc.renegadeprojects.com) is required where it is reused.",
        "Only the raw wikitext needed to extract flag metadata was fetched, at most "
        "one request per second.",
        "",
    ]
    report_path = modenc_dir / "fetch-report.md"
    write_text(report_path, "\n".join(report_lines))

    print(
        console_safe(
            f"targets: {len(targets)} of {len(retail_keys)} retail keys "
            f"({len(retail_only)} without a ModEnc page)"
        )
    )
    print(
        console_safe(
            f"parsed: {parsed}, no_template: {no_template}, failed: {failed}, "
            f"cache: {cache_count}"
        )
    )
    print(
        console_safe(
            f"requests: {requests} (batch <= {BATCH_SIZE}, sleep {sleep:g}s"
            f"{', offline' if offline else ''}), elapsed: {elapsed:.1f}s"
        )
    )
    print(console_safe(f"wrote {target_path.name}, {flags_path.name}, {report_path.name}"))
    if batch_errors:
        print(console_safe(f"WARN: {plural(batch_errors, 'batch')} failed; rerun to resume"))
    return 0


# ---------------------------------------------------------------------------
# selftest
# ---------------------------------------------------------------------------


def selftest() -> int:
    checks = 0

    def expect(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)

    standard = (
        "{{Flag\n"
        "|name={{PAGENAME}}\n"
        "|files={{Categ|ini=rules}}\n"
        "|types={{Categ|AircraftTypes}}\n"
        "|values={{Values|Booleans}}\n"
        "|default=no\n"
        "|ra2=yes\n"
        "|yr=yes\n"
        "|ares=yes\n"
        "}}"
    )
    record = parse_flag(find_flag_template(standard) or "")
    expect(record["files"] == ["rules"], f"files: {record['files']}")
    expect(record["types"] == ["AircraftTypes"], f"types: {record['types']}")
    expect(record["values"] == "{{Values|Booleans}}", f"values: {record['values']}")
    expect(record["default"] == "no", "default")
    expect((record["ra2"], record["yr"], record["ares"]) == ("yes", "yes", "yes"), "game flags")

    nested = (
        "{{Flag\n"
        "|files={{Categ|ini=rules}} for [[VoxelAnims]], {{Categ|ini=art}} for [[Animations]]\n"
        "|types={{Categ|VoxelAnims}}[[#bugs|{{sup|1}}]], {{Categ|Animations}}\n"
        "}}"
    )
    record = parse_flag(find_flag_template(nested) or "")
    expect(record["files"] == ["rules", "art"], f"nested files: {record['files']}")
    expect(record["types"] == ["VoxelAnims", "Animations"], f"nested types: {record['types']}")

    empty = parse_flag(find_flag_template("{{Flag|LeftSidebarUp}}") or "")
    expect(empty["params"] == {"1": "LeftSidebarUp"}, f"positional params: {empty['params']}")
    expect(empty["files"] == [] and empty["types"] == [], "empty lists")
    expect(empty["values"] is None and empty["default"] is None, "empty scalars")

    multiple = "intro\n{{Flag|first=1}}\n\n== Second ==\n{{Flag|second=2}}\n"
    template = find_flag_template(multiple)
    expect(template is not None and "first=1" in template, "first Flag wins")
    expect("second=2" not in (template or ""), "second Flag ignored")

    expect(find_flag_template("No template here, just prose.") is None, "no Flag -> None")
    expect(find_flag_template("{{Flagged|no}}") is None, "{{Flagged}} is not Flag")

    escaped = parse_flag(find_flag_template("{{Flag|values=a\\|b|default=c}}") or "")
    expect(escaped["values"] == "a|b", f"escaped pipe: {escaped['values']}")
    expect(escaped["default"] == "c", f"param after escaped pipe: {escaped['params']}")

    lowercase = parse_flag(find_flag_template("{{flag|name=X|yr=yes}}") or "")
    expect(lowercase["yr"] == "yes", "lower-case template name")

    commented = parse_flag(
        find_flag_template("{{Flag|types={{Categ|VehicleTypes}}<!-- note -->|ra2=yes}}") or ""
    )
    expect(commented["types"] == ["VehicleTypes"], f"comment: {commented['types']}")
    expect(commented["ra2"] == "yes", "param after comment")

    display = parse_flag(
        find_flag_template("{{Flag|types={{Categ|Weapon|Weapons}}, {{Categ|General|[General]}}}}")
        or ""
    )
    expect(display["types"] == ["Weapon", "General"], f"display args: {display['types']}")

    plain = parse_flag(
        find_flag_template("{{Flag|files=rules(md).ini|types=VehicleTypes, AircraftTypes}}") or ""
    )
    expect(plain["files"] == ["rules(md).ini"], f"plain files: {plain['files']}")
    expect(plain["types"] == ["VehicleTypes", "AircraftTypes"], f"plain types: {plain['types']}")

    wikilink = parse_flag(find_flag_template("{{Flag|types=[[BuildingTypes]]}}") or "")
    expect(wikilink["types"] == ["BuildingTypes"], f"wikilink types: {wikilink['types']}")

    qualifier = parse_flag(
        find_flag_template(
            "{{Flag|types={{Categ|General}} (RA), {{Categ|CombatDamage}} (TS - YR)}}"
        )
        or ""
    )
    expect(
        qualifier["types"] == ["General", "CombatDamage"],
        f"parenthetical qualifiers: {qualifier['types']}",
    )

    prose = parse_flag(
        find_flag_template(
            "{{Flag|types={{Categ|AudioVisual}} or {{Categ|TechnoTypes}}}}"
        )
        or ""
    )
    expect(
        prose["types"] == ["AudioVisual", "TechnoTypes"],
        f"prose leftovers dropped: {prose['types']}",
    )

    expect(render_json({"b": 1, "a": 2}) == render_json({"b": 1, "a": 2}), "render deterministic")

    print(f"selftest: PASS ({checks} assertions)")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch ModEnc flag pages and parse {{Flag}} templates (stage 2B).",
    )
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--modenc-dir", type=Path, default=DEFAULT_MODENC_DIR)
    parser.add_argument("--limit", type=int, default=None, help="smoke run: first N targets")
    parser.add_argument("--offline", action="store_true", help="parse cached wikitext only")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--sleep", type=float, default=DEFAULT_SLEEP, help="seconds per request")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="request timeout")
    args = parser.parse_args(argv)

    if args.selftest:
        try:
            return selftest()
        except AssertionError as exc:
            print(f"selftest: FAIL - {exc}")
            return 1
    return run(
        index_dir=args.index_dir,
        modenc_dir=args.modenc_dir,
        limit=args.limit,
        offline=args.offline,
        sleep=args.sleep,
        timeout=args.timeout,
    )


if __name__ == "__main__":
    sys.exit(main())
