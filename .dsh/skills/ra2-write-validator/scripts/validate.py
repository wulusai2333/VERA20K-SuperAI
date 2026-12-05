#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static acceptance gate for YR/VERA20K maps and INI data.

The structural engine lives in ``tools/ini_validator`` -- the same package the
``tools/check_ini.py`` gate runs -- so this script is a thin adapter:

* map/trigger/geometry, registry/reference and aimd-chain problems come from
  ``ini_validator.api.validate_text``/``validate_texts`` and are re-emitted with
  the historical ``Issue`` shape and check names;
* only the extra layers this skill owns stay local: case expectations
  (``--expect``), the reviewed-artifact fingerprint (``--baseline``), the
  embedded-section audit against ``rulesmd.ini`` and the ``[Terrain]`` payload
  diagnostics that no other consumer reports;
* ``provenance`` (license / GPL / retail-data boundary) is unrelated to the INI
  engine and remains local.

Subcommands:

    map        generic map checks (+ optional --expect / --baseline)
    unit       rulesmd/artmd registries, image/weapon/warhead/projectile links
    ai         aimd TeamType -> TaskForce -> ScriptType links
    all        map (if --src) + unit + ai
    mod        compatibility alias for unit + ai
    provenance license/GPL/data-boundary audit (alias: --license)

Dependency: ``tools/veramap.py`` and ``lzokay`` for ``[IsoMapPack5]``
(``python -m pip install -r tools/requirements.txt``).

Exit codes: 0 = pass; 1 = gate failure; 2 = usage or missing dependency.
``--fail-on {error,warn,never}`` picks the gate threshold: ``error`` (default)
fails only on errors, ``warn`` also fails on warnings (``--strict`` is its alias
and wins when both are given), ``never`` always exits 0 and only reports.  The
default reproduces the historical error-only behavior for existing callers.
Errors render as ``file:line: check: message``; warnings/info add a marker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

try:
    import tomllib
except ImportError:  # pragma: no cover - Python < 3.11
    tomllib = None


# ---------------------------------------------------------------------------
# repository root, tools/veramap.py and the shared ini_validator engine
# ---------------------------------------------------------------------------
def find_repo_root(start=None) -> Path:
    here = Path(start or __file__).resolve()
    for parent in [here.parent] + list(here.parents):
        if (parent / "tools" / "veramap.py").is_file():
            return parent
    if len(here.parents) > 4:
        return here.parents[4]
    return here.parent


REPO_ROOT = find_repo_root()
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

try:
    import veramap as vm
except Exception as exc:  # pragma: no cover
    vm = None
    VM_IMPORT_ERROR = exc
else:
    VM_IMPORT_ERROR = None

#: The shared engine is imported from ``tools/`` (not through ``tools.``) so
#: ``ini_validator.checks_map`` can import ``veramap`` as a top-level module,
#: exactly like ``tools/check_ini.py`` does.
try:
    from ini_validator.api import validate_text, validate_texts
except Exception as exc:  # pragma: no cover - dependency guard
    validate_text = None
    validate_texts = None
    API_IMPORT_ERROR = exc
else:
    API_IMPORT_ERROR = None

DEPENDENCY_HINT = (
    "validate.py needs tools/veramap.py and the lzokay package for "
    "[IsoMapPack5]. Install it with:\n"
    "    python -m pip install -r tools/requirements.txt"
)
ENGINE_HINT = (
    "validate.py delegates the structural checks to tools/ini_validator. "
    "Run it from a full repository checkout (tools/ini_validator/api.py)."
)

# ---------------------------------------------------------------------------
# static tables kept for the local-only layers
# ---------------------------------------------------------------------------
#: gate thresholds accepted by ``--fail-on``; mirrors tools/check_ini.py.
FAIL_ON_CHOICES = ("error", "warn", "never")

#: sections that belong to a map file, not to rulesmd.ini.
META_SECTIONS = {
    "basic",
    "map",
    "header",
    "lighting",
    "waypoints",
    "terrain",
    "isomappack5",
    "overlaypack",
    "overlaydatapack",
    "preview",
    "previewpack",
    "triggers",
    "events",
    "actions",
    "tags",
    "structures",
    "units",
    "infantry",
    "aircraft",
    "smudge",
    "celltags",
    "briefing",
    "digest",
}

#: map-local AI/structural sections that are not supposed to live in rulesmd.
MAP_LOCAL_SECTIONS = {
    "taskforces",
    "teamtypes",
    "scripttypes",
    "triggertypes",
    "aitriggertypes",
    "aitriggertypesenable",
    "houses",
    "specialflags",
}

#: buildings whose ProduceCash keys can be overridden by a map.
ECONOMY_SECTIONS = {
    "garefn",
    "narefn",
    "yarefn",
    "gacnst",
    "nacnst",
    "yacnst",
}

#: checks a matching --baseline may downgrade to info.  These are the
#: pre-existing deviations of reviewed legacy maps, nothing structural.
BASELINE_DOWNGRADES = frozenset({
    "map/waypoint-outside-playfield",
    "map/waypoint-not-deployable",
})

#: INI names that identify retail-extracted data when tracked outside mod/.
RETAIL_INI_NAMES = frozenset({
    "rules.ini",
    "rulesmd.ini",
    "art.ini",
    "artmd.ini",
    "ai.ini",
    "aimd.ini",
    "sound.ini",
    "soundmd.ini",
    "eva.ini",
    "evamd.ini",
    "theme.ini",
    "thememd.ini",
    "ra2.ini",
    "ra2md.ini",
    "mpmodesmd.ini",
    "mapselmd.ini",
    "coopcamp.ini",
})

#: license headers that must not be copied into skill files.  The literals are
#: split so this checker does not trip over its own source.
FORBIDDEN_SKILL_MARKERS = (
    "GNU GENERAL " + "PUBLIC LICENSE",
    "Copyright (C) 2007 " + "Free Software Foundation",
)

#: markers the repository LICENSE/NOTICE must carry (case-insensitive).
LICENSE_REQUIRED = (
    ("VERA20K", ("VERA20K",)),
    ("GPL", ("GPL", "GNU General Public License")),
    ("trademark / no affiliation", ("trademark", "not affiliated", "商标")),
)


# ---------------------------------------------------------------------------
# INI parsing helpers (local layers only: expect, embedded sections, terrain)
# ---------------------------------------------------------------------------
@dataclass
class Item:
    key: str
    value: str
    line: int


@dataclass
class Section:
    name: str
    line: int
    items: list = field(default_factory=list)


_HEADER_RE = re.compile(r"^\s*\[([^\]]+)")


def parse_ini(text: str):
    """Parse an INI into ordered sections; ``[Name] ; comment`` is supported."""
    sections = []
    current = None
    for lineno, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(";"):
            continue
        header = _HEADER_RE.match(raw)
        if header:
            current = Section(name=header.group(1).strip(), line=lineno)
            sections.append(current)
            continue
        if current is None or "=" not in raw:
            continue
        key, value = raw.split("=", 1)
        key = key.strip()
        if key:
            current.items.append(Item(key=key, value=value.strip(), line=lineno))
    return sections


def clean(value: str) -> str:
    return value.split(";", 1)[0].strip()


def find_section(sections, name):
    lowered = name.lower()
    for section in sections:
        if section.name.lower() == lowered:
            return section
    return None


def find_item(section, key):
    lowered = key.lower()
    result = None
    for item in section.items:
        if item.key.lower() == lowered:
            result = item
    return result


def int_item(section, key):
    item = find_item(section, key)
    if item is None:
        return None, None
    try:
        return int(clean(item.value)), item
    except ValueError:
        return None, item


# ---------------------------------------------------------------------------
# result model
# ---------------------------------------------------------------------------
@dataclass
class Issue:
    file: str
    line: int
    severity: str
    check: str
    message: str

    def to_dict(self):
        return {
            "file": self.file,
            "line": self.line,
            "severity": self.severity,
            "check": self.check,
            "message": self.message,
        }

    def render(self):
        if self.severity == "error":
            return "%s:%d: %s: %s" % (self.file, self.line, self.check, self.message)
        return "%s:%d: %s: %s: %s" % (
            self.file, self.line, self.severity, self.check, self.message
        )


class Report:
    def __init__(self):
        self.issues = []

    def add(self, file, line, severity, check, message):
        try:
            line = int(line)
        except (TypeError, ValueError):
            line = 1
        self.issues.append(Issue(file, max(line, 1), severity, check, message))

    def extend(self, other):
        self.issues.extend(other.issues)

    def count(self, severity):
        return sum(1 for issue in self.issues if issue.severity == severity)

    @property
    def errors(self):
        return self.count("error")

    @property
    def warnings(self):
        return self.count("warning")

    @property
    def infos(self):
        return self.count("info")

    def ok(self, fail_on="error"):
        """Gate result for a threshold (``error``/``warn``/``never``).

        ``True``/``False`` are still accepted and mean ``warn``/``error`` so the
        historical callers keep their behavior; ``never`` is report-only.
        """
        if fail_on is True:
            fail_on = "warn"
        elif fail_on is False or fail_on is None:
            fail_on = "error"
        if fail_on == "never":
            return True
        if self.errors:
            return False
        return not (fail_on == "warn" and self.warnings)


def exit_code(report, fail_on="error"):
    return 0 if report.ok(fail_on) else 1


def resolve_fail_on(args):
    """Threshold from the CLI: ``--strict`` (warn) wins over ``--fail-on``."""
    if getattr(args, "strict", False):
        return "warn"
    return getattr(args, "fail_on", None) or "error"


# ---------------------------------------------------------------------------
# shared engine adapter
# ---------------------------------------------------------------------------
#: severity names differ between the engine (error/warn/note) and this gate
#: (error/warning/info); the mapping is the only translation done here.
SEVERITY_MAP = {"error": "error", "warn": "warning", "note": "info"}


def _norm_label(label):
    """Normalise a label the same way ``Path`` does before parsing text."""
    return str(Path(label))


def _engine_issues(ini_report, labels, downgrade=frozenset()):
    """Convert shared ``Problem`` objects into local ``Issue`` objects.

    ``labels`` maps ``str(Path(label))`` back to the caller's display label, so
    a driver that validated several documents keeps its own file strings
    instead of the platform-normalised paths the engine stores.
    """
    issues = []
    fallback = next(iter(labels.values()), "<memory>")
    for problem in ini_report.problems:
        severity = SEVERITY_MAP.get(problem.severity.value, "info")
        message = problem.message
        if problem.code in downgrade:
            severity = "info"
            message = "BASELINE (sha256-pinned): " + message
        issues.append(Issue(labels.get(str(problem.path), fallback),
                            max(int(problem.line or 1), 1),
                            severity, problem.code, message))
    return issues


def _append_engine_issues(rep, ini_report, labels, downgrade=frozenset()):
    for issue in _engine_issues(ini_report, labels, downgrade):
        rep.issues.append(issue)


def _require_engine():
    if validate_text is None:  # pragma: no cover - import guard
        raise RuntimeError("tools/ini_validator is unavailable: %s"
                           % API_IMPORT_ERROR)


# ---------------------------------------------------------------------------
# case expectations (--expect <toml>)
# ---------------------------------------------------------------------------
@dataclass
class MapExpect:
    source: str = ""
    players: int | None = None
    layout: dict | None = None
    ore: str | None = None
    flat: bool | None = None
    gamemodes: list | None = None
    barriers_count: int | None = None
    barriers_regions: int | None = None
    require_4conn: bool = True
    economy_sections: list | None = None
    economy_any: bool = False
    economy_delay: int | None = None
    economy_amount: int | None = None
    terrain_outside: str | None = None


#: preset-shaped keys a case file may carry that this validator does not use.
EXPECT_IGNORED_KEYS = {
    "name",
    "out",
    "source_map",
    "size",
    "local_size",
    "header",
    "theater",
    "terrain",
    "fallback_terrain",
    "lighting",
    "triggers",
    "rules_gate",
    "preset",
    "description",
    "comment",
}


def _as_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r"\d+", value.strip()):
        return int(value)
    return None


def parse_expect(data, source="<expect>"):
    """Turn a decoded TOML case into MapExpect; returns (expect, notes).

    Accepts a flat expectation table, or the ``[build]``/``[expect]`` layout
    used by ``cases/*/expect.toml``: build-facing values (players, layout,
    barriers, economy, game_modes) are read from ``[build]`` when the
    ``[expect]`` table does not override them, so the whole case is checked
    without importing the map skill's code.
    """
    notes = []

    def note(severity, check, message):
        notes.append((severity, check, message))

    scope = {}
    if "expect" in data:
        if isinstance(data["expect"], dict):
            scope.update(data["expect"])
        else:
            note("error", "expect-invalid", "[expect] must be a TOML table")
    build = data.get("build")
    if build is not None and not isinstance(build, dict):
        note("error", "expect-invalid", "[build] must be a TOML table")
        build = None
    for key, value in data.items():
        if key in ("build", "expect"):
            continue
        scope.setdefault(key, value)
    if isinstance(build, dict):
        for target, source_key in (
                ("players", "players"),
                ("gamemodes", "game_modes"),
                ("layout", "layout"),
                ("barriers", "barriers"),
                ("economy", "economy")):
            if target not in scope and source_key in build:
                scope[target] = build[source_key]
        economy = scope.get("economy")
        if isinstance(economy, dict):
            economy = dict(economy)
            nested = build.get("economy")
            keys = nested.get("keys") if isinstance(nested, dict) else None
            if isinstance(keys, dict):
                if "delay" not in economy:
                    economy["delay"] = keys.get("ProduceCashDelay")
                if "amount" not in economy:
                    economy["amount"] = keys.get("ProduceCashAmount")
            scope["economy"] = economy

    expect = MapExpect(source=source)
    known = set()

    def take(*names):
        found = []
        for name in names:
            if name in scope:
                known.add(name)
                found.append(scope[name])
        return found

    values = take("players", "maxplayers")
    for value in values:
        if isinstance(value, dict):
            value = value.get("max", value.get("count"))
        number = _as_int(value)
        if number is None:
            note("error", "expect-invalid", "players must be an integer")
        else:
            expect.players = number

    values = take("flat")
    if values:
        expect.flat = bool(values[-1])
    else:
        terrain = scope.get("terrain") if isinstance(scope.get("terrain"), dict) else {}
        if "flat" in terrain:
            known.add("terrain")
            expect.flat = bool(terrain["flat"])

    values = take("ore", "overlay")
    for value in values:
        if isinstance(value, bool):
            expect.ore = "present" if value else "absent"
        elif isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("absent", "none", "no", "off", "empty"):
                expect.ore = "absent"
            elif lowered in ("present", "yes", "on", "ore"):
                expect.ore = "present"
            elif lowered == "any":
                expect.ore = "any"
            else:
                note("error", "expect-invalid",
                     "ore must be absent/present/any, got %r" % value)
    if "no_overlay" in scope:
        known.add("no_overlay")
        if bool(scope["no_overlay"]):
            expect.ore = "absent"

    values = take("gamemodes", "game_modes")
    for value in values:
        if isinstance(value, str):
            names = [part.strip() for part in value.split(",") if part.strip()]
        elif isinstance(value, list) and all(isinstance(part, str) for part in value):
            names = [part.strip() for part in value if part.strip()]
        else:
            note("error", "expect-invalid", "gamemodes must be a list or comma string")
            names = []
        if names:
            expect.gamemodes = names

    values = take("layout")
    for value in values:
        layout = {}
        if isinstance(value, str):
            match = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)(?:\s*[xX×]\s*(\d+))?\s*",
                                 value)
            if not match:
                note("error", "expect-invalid",
                     "layout string must look like 3x8x5 or 3x40")
                continue
            layout["groups"] = int(match.group(1))
            if match.group(3) is None:
                layout["group_size"] = int(match.group(2))
            else:
                layout["cols"] = int(match.group(2))
                layout["rows"] = int(match.group(3))
        elif isinstance(value, dict):
            for key in ("groups", "cols", "columns", "rows", "group_size", "order"):
                if key in value:
                    layout[key] = value[key]
            if "columns" in layout and "cols" not in layout:
                layout["cols"] = layout.pop("columns")
        else:
            note("error", "expect-invalid", "layout must be a table or a 'GxCxR' string")
            continue
        if "groups" not in layout:
            note("error", "expect-invalid", "layout needs groups")
            continue
        if "group_size" not in layout and not ("cols" in layout and "rows" in layout):
            note("error", "expect-invalid", "layout needs cols+rows or group_size")
            continue
        layout["groups"] = _as_int(layout["groups"]) or 0
        layout["order"] = str(layout.get("order", "column")).lower()
        if "group_size" in layout:
            layout["group_size"] = _as_int(layout["group_size"]) or 0
        if "cols" in layout:
            layout["cols"] = _as_int(layout["cols"]) or 0
        if "rows" in layout:
            layout["rows"] = _as_int(layout["rows"]) or 0
        if layout["groups"] < 1:
            note("error", "expect-invalid", "layout groups must be positive")
            continue
        expect.layout = layout

    values = take("barriers", "barrier_count")
    for value in values:
        if isinstance(value, bool):
            expect.barriers_count = 1 if value else 0
        elif isinstance(value, int):
            expect.barriers_count = value
        elif isinstance(value, dict):
            if "count" not in value:
                note("error", "expect-invalid", "barriers table needs count")
                continue
            expect.barriers_count = _as_int(value.get("count"))
            if "regions" in value:
                expect.barriers_regions = _as_int(value.get("regions"))
            if "require_4conn" in value:
                expect.require_4conn = bool(value.get("require_4conn"))
        else:
            note("error", "expect-invalid", "barriers must be an integer or table")
    for value in take("regions"):
        expect.barriers_regions = _as_int(value)

    values = take("economy")
    for value in values:
        if isinstance(value, bool):
            expect.economy_any = value
        elif isinstance(value, dict):
            sections = value.get("sections", value.get("buildings"))
            if isinstance(sections, str):
                sections = [part.strip() for part in sections.split(",") if part.strip()]
            if isinstance(sections, list) and all(isinstance(part, str) for part in sections):
                expect.economy_sections = [part.strip() for part in sections
                                           if part.strip()]
            elif sections is not None:
                note("error", "expect-invalid",
                     "economy.sections/buildings must be a list of section names")
            keys = value.get("keys") if isinstance(value.get("keys"), dict) else {}
            if "delay" in value:
                expect.economy_delay = _as_int(value.get("delay"))
            elif "ProduceCashDelay" in keys:
                expect.economy_delay = _as_int(keys.get("ProduceCashDelay"))
            if "amount" in value:
                expect.economy_amount = _as_int(value.get("amount"))
            elif "ProduceCashAmount" in keys:
                expect.economy_amount = _as_int(keys.get("ProduceCashAmount"))
            if not expect.economy_sections and expect.economy_delay is None \
                    and expect.economy_amount is None:
                expect.economy_any = True
        else:
            note("error", "expect-invalid", "economy must be a table or boolean")

    for value in take("terrain_outside_playfield", "terrain_outside"):
        lowered = str(value).strip().lower()
        if lowered in ("error", "warning", "warn", "allow", "info"):
            expect.terrain_outside = "warning" if lowered == "warn" else lowered
        else:
            note("error", "expect-invalid",
                 "terrain_outside_playfield must be error/warning/allow")

    for key in scope:
        if key in known or key in EXPECT_IGNORED_KEYS:
            continue
        note("info", "expect-ignored", "expectation key %r is not checked" % key)

    return expect, notes


def load_expect(path):
    """Read a TOML expectation file; returns (MapExpect|None, Report)."""
    rep = Report()
    label = display_path(path)
    if tomllib is None:
        rep.add(label, 1, "error", "expect-parse",
                "TOML expectations need Python 3.11+ (tomllib)")
        return None, rep
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        rep.add(label, 1, "error", "expect-read", "cannot read expectation: %s" % exc)
        return None, rep
    try:
        data = tomllib.loads(text)
    except Exception as exc:
        rep.add(label, 1, "error", "expect-parse", "invalid TOML: %s" % exc)
        return None, rep
    if not isinstance(data, dict):
        rep.add(label, 1, "error", "expect-parse", "expectation must be a TOML table")
        return None, rep
    expect, notes = parse_expect(data, label)
    for severity, check, message in notes:
        rep.add(label, 1, severity, check, message)
    if rep.errors:
        return None, rep
    return expect, rep


# ---------------------------------------------------------------------------
# map geometry helpers (case expectations only)
# ---------------------------------------------------------------------------
EIGHT_NEIGHBOURS = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0), (1, 0),
    (-1, 1), (0, 1), (1, 1),
)
FOUR_NEIGHBOURS = ((0, -1), (0, 1), (-1, 0), (1, 0))


def _components(cells, neighbours):
    remaining = set(cells)
    components = []
    while remaining:
        start = remaining.pop()
        component = {start}
        stack = [start]
        while stack:
            x, y = stack.pop()
            for dx, dy in neighbours:
                candidate = (x + dx, y + dy)
                if candidate in remaining:
                    remaining.discard(candidate)
                    component.add(candidate)
                    stack.append(candidate)
        components.append(component)
    return components


def _long_thin(component):
    if len(component) < 10:
        return False
    hs = [x - y for x, y in component]
    vs = [x + y for x, y in component]
    h_span = max(hs) - min(hs)
    v_span = max(vs) - min(vs)
    return v_span >= 20 and v_span >= 4 * max(h_span, 1)


def _is_4_connected(component):
    if len(component) <= 1:
        return True
    start = next(iter(component))
    seen = {start}
    stack = [start]
    while stack:
        x, y = stack.pop()
        for dx, dy in FOUR_NEIGHBOURS:
            candidate = (x + dx, y + dy)
            if candidate in component and candidate not in seen:
                seen.add(candidate)
                stack.append(candidate)
    return len(seen) == len(component)


def _free_regions(records, bounds, obstacles):
    """8-neighbour flood-fill of free playfield cells (conservative anti-leak)."""
    cells = set()
    for record in records:
        x, y = record[0], record[1]
        if vm.in_playfield(bounds, x, y):
            cells.add((x, y))
    free = cells - obstacles
    sizes = []
    seen = set()
    for start in free:
        if start in seen:
            continue
        seen.add(start)
        size = 0
        stack = [start]
        while stack:
            x, y = stack.pop()
            size += 1
            for dx, dy in EIGHT_NEIGHBOURS:
                candidate = (x + dx, y + dy)
                if candidate in free and candidate not in seen:
                    seen.add(candidate)
                    stack.append(candidate)
        sizes.append(size)
    return sizes


def _check_expect_layout(rep, label, points, layout):
    groups = layout["groups"]
    if "group_size" in layout:
        size = layout.get("group_size") or 0
        if size < 1:
            rep.add(label, 1, "error", "expect-invalid",
                    "layout group_size must be positive")
            return
    else:
        size = (layout.get("cols") or 0) * (layout.get("rows") or 0)
        if size < 1:
            rep.add(label, 1, "error", "expect-invalid",
                    "layout cols/rows must be positive")
            return
    order = layout.get("order", "column")
    column_major = order in ("column", "column-first", "col", "h")
    total = groups * size
    count = len(points)
    if total != count:
        rep.add(label, 1, "error", "expect-layout",
                "expected %dx%d = %d starts but the map has %d waypoints"
                % (groups, size, total, count))
        return
    problems = 0
    for block in range(groups):
        indices = list(range(block * size, (block + 1) * size))
        if column_major:
            keys = [(points[i][0] - points[i][1], points[i][0] + points[i][1])
                    for i in indices]
        else:
            keys = [(points[i][0] + points[i][1], points[i][0] - points[i][1])
                    for i in indices]
        for i in range(len(keys) - 1):
            if keys[i] > keys[i + 1]:
                rep.add(label, 1, "error", "expect-layout",
                        "group %d is not ordered %s: waypoint %d follows %d"
                        % (block, "by (h, v)" if column_major else "by (v, h)",
                           indices[i + 1], indices[i]))
                problems += 1
                break
    bands = []
    for block in range(groups):
        hs = [points[i][0] - points[i][1]
              for i in range(block * size, (block + 1) * size)]
        bands.append((min(hs), max(hs)))
    for block in range(groups - 1):
        if bands[block][1] >= bands[block + 1][0]:
            rep.add(label, 1, "error", "expect-layout",
                    "group %d h-range %s overlaps group %d h-range %s"
                    % (block, bands[block], block + 1, bands[block + 1]))
            problems += 1
    if not problems:
        if "cols" in layout and "rows" in layout:
            shape = "%d groups x %d cols x %d rows" % (groups, layout["cols"],
                                                       layout["rows"])
        else:
            shape = "%d groups x %d starts" % (groups, size)
        rep.add(label, 1, "info", "expect-layout",
                "%s ordered by %s (group h-bands %s)"
                % (shape, "column (h, v)" if column_major else "row (v, h)",
                   bands))


# ---------------------------------------------------------------------------
# map checks: shared engine + local expect/embedded/terrain layers
# ---------------------------------------------------------------------------
def check_map_text(text, label, rules_sections=None, expect=None, baseline=None):
    """Generic map checks plus optional case expectations.

    Generic structure, trigger closure and waypoint geometry come from
    ``tools/ini_validator`` (profile ``map``); this function adds only what no
    other consumer reports: the baseline fingerprint, the embedded-section
    audit against ``rulesmd.ini``, the ``[Terrain]`` payload diagnostics and the
    ``--expect`` contract.  Generic mode deliberately does not require six
    GameMode names, ore-free overlays, a flat height map or an embedded economy:
    those are case expectations and only enforced through ``--expect``.
    """
    rep = Report()
    labels = {_norm_label(label): label}
    downgrade = frozenset()

    if baseline:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", baseline):
            rep.add(label, 1, "error", "baseline-format",
                    "baseline must be a 64-character sha256 hex digest")
        else:
            actual = hashlib.sha256(text.encode("latin-1")).hexdigest()
            if actual.lower() == baseline.lower():
                downgrade = BASELINE_DOWNGRADES
                rep.add(label, 1, "info", "baseline",
                        "sha256 matches %s; baseline downgrades active" % actual)
            else:
                rep.add(label, 1, "error", "baseline-mismatch",
                        "baseline %s does not match map sha256 %s; map changed, "
                        "re-check it as a new artifact"
                        % (baseline.lower(), actual))

    _require_engine()
    _append_engine_issues(rep, validate_text(text, path=label, profile="map"),
                          labels, downgrade)

    sections = parse_ini(text)
    basic = find_section(sections, "Basic")

    # ---- MaxPlayers: only the --expect contract needs it locally ---------
    maxplayers = None
    max_item = None
    max_section = None
    for candidate in ("Basic", "Map"):
        section = find_section(sections, candidate)
        if section is not None:
            item = find_item(section, "MaxPlayers")
            if item is not None:
                max_item, max_section = item, section
                break
    expected_players = expect.players if expect is not None else None
    if max_item is None:
        if expected_players is not None:
            rep.add(label, basic.line if basic else 1, "error", "expect-players",
                    "expectation requires MaxPlayers=%d but [Basic] MaxPlayers is "
                    "missing" % expected_players)
    else:
        maxplayers, _item = int_item(max_section, "MaxPlayers")
        if maxplayers is not None and expected_players is not None \
                and maxplayers != expected_players:
            rep.add(label, max_item.line, "error", "expect-players",
                    "MaxPlayers=%d, expected %d" % (maxplayers, expected_players))

    # ---- waypoints (values only; keys/geometry belong to the engine) -----
    points = {}
    waypoints = find_section(sections, "Waypoints")
    if waypoints is not None:
        for item in waypoints.items:
            if not re.fullmatch(r"\d+", item.key):
                continue
            try:
                packed = int(clean(item.value))
            except ValueError:
                continue
            if packed < 0:
                continue
            x, y = vm.unpack_cell(packed)
            if x >= 1000 or int(item.key) in points:
                continue
            points[int(item.key)] = (x, y)

    # ---- GameMode (case expectation only) --------------------------------
    if expect is not None and expect.gamemodes is not None:
        gamemode_item = find_item(basic, "GameMode") if basic else None
        if gamemode_item is None:
            rep.add(label, basic.line if basic else 1, "error", "expect-gamemodes",
                    "expectation requires GameMode, but [Basic] has none")
        else:
            names = [part.strip() for part in clean(gamemode_item.value).split(",")
                     if part.strip()]
            wanted = [name.lower() for name in expect.gamemodes]
            actual = [name.lower() for name in names]
            if sorted(actual) != sorted(wanted):
                rep.add(label, gamemode_item.line, "error", "expect-gamemodes",
                        "GameMode %s, expected %s" % (names, expect.gamemodes))
            elif any(name != name.lower() for name in names):
                rep.add(label, gamemode_item.line, "error", "expect-gamemodes",
                        "GameMode names must be lowercase: %s" % names)
            else:
                rep.add(label, gamemode_item.line, "info", "expect-gamemodes",
                        "GameMode matches %s" % expect.gamemodes)

    # ---- terrain payload / flatness -------------------------------------
    records = None
    iso = find_section(sections, "IsoMapPack5")
    if iso is not None:
        try:
            records = vm.decode_terrain(text)
        except Exception as exc:
            rep.add(label, iso.line, "error", "terrain-decode",
                    "cannot decode [IsoMapPack5]: %s" % exc)
        if records is not None and not records:
            rep.add(label, iso.line, "error", "terrain-empty",
                    "[IsoMapPack5] decoded to zero cells")
    if records and expect is not None and expect.flat is not None:
        heights = [record[4] for record in records]
        flat = max(heights) - min(heights) == 0
        if flat != expect.flat:
            rep.add(label, iso.line if iso else 1, "error", "expect-flat",
                    "map is %s but expectation says flat=%s"
                    % ("flat" if flat else "not flat",
                       "true" if expect.flat else "false"))
        else:
            rep.add(label, iso.line if iso else 1, "info", "expect-flat",
                    "flat=%s matches" % expect.flat)

    # ---- overlays (case expectation only) --------------------------------
    overlay_data = {}
    for name in ("OverlayPack", "OverlayDataPack"):
        section = find_section(sections, name)
        if section is None:
            continue
        data_lines = [item for item in section.items if clean(item.value)]
        if data_lines:
            overlay_data[name] = (section, len(data_lines))
    if expect is not None and expect.ore in ("absent", "present"):
        if expect.ore == "absent":
            if overlay_data:
                rep.add(label, next(iter(overlay_data.values()))[0].line, "error",
                        "expect-ore",
                        "expected no ore overlay, but %s carry data"
                        % ", ".join("%s(%d lines)" % (name, count)
                                    for name, (_section, count)
                                    in overlay_data.items()))
            else:
                rep.add(label, 1, "info", "expect-ore",
                        "no ore overlay present, as expected")
        elif not overlay_data:
            rep.add(label, 1, "error", "expect-ore",
                    "expected an ore overlay, but no OverlayPack/OverlayDataPack data")
        else:
            rep.add(label, 1, "info", "expect-ore", "ore overlay present: %s"
                    % ", ".join(overlay_data))

    # ---- embedded economy (case expectation only) ------------------------
    if expect is not None and (expect.economy_sections is not None
                               or expect.economy_any):
        economy_sections = [section for section in sections
                            if section.name.lower() in ECONOMY_SECTIONS]
        if expect.economy_any and not economy_sections:
            rep.add(label, 1, "error", "expect-economy",
                    "expectation requires an embedded ProduceCash economy, but the "
                    "map embeds no refinery/construction-yard section")
        for name in expect.economy_sections or []:
            section = find_section(sections, name)
            if section is None:
                rep.add(label, 1, "error", "expect-economy",
                        "expected embedded [%s] with ProduceCash keys" % name)
                continue
            for key, wanted in (("ProduceCashDelay", expect.economy_delay),
                                ("ProduceCashAmount", expect.economy_amount)):
                value, item = int_item(section, key)
                if item is None:
                    rep.add(label, section.line, "error", "expect-economy",
                            "[%s] has no %s=" % (section.name, key))
                elif value is None:
                    rep.add(label, item.line, "error", "expect-economy",
                            "[%s] %s=%r is not an integer"
                            % (section.name, key, item.value))
                elif wanted is not None and value != wanted:
                    rep.add(label, item.line, "error", "expect-economy",
                            "[%s] %s=%d, expected %d"
                            % (section.name, key, value, wanted))
                else:
                    rep.add(label, item.line, "info", "expect-economy",
                            "[%s] %s=%s" % (section.name, key, value))

    # ---- [Terrain] payload: keys, object names, playfield, barriers -----
    bounds = None
    try:
        bounds = vm.playfield_bounds(text)
    except Exception:
        bounds = None

    terrain = find_section(sections, "Terrain")
    terrain_objects = {}
    obstacles = set()
    if terrain is not None:
        for item in terrain.items:
            if not re.fullmatch(r"\d+", item.key):
                rep.add(label, item.line, "error", "terrain-key",
                        "[Terrain] key is not a packed cell: %r" % item.key)
                continue
            packed = int(item.key)
            x, y = vm.unpack_cell(packed)
            obj = clean(item.value)
            terrain_objects[(x, y)] = obj
            if x >= 1000:
                rep.add(label, item.line, "error", "terrain-cell",
                        "[Terrain] cell packs x=%d (cap 999)" % x)
                continue
            if rules_sections is not None and obj and obj.lower() not in rules_sections:
                rep.add(label, item.line, "error", "terrain-object-unknown",
                        "[Terrain] object %r has no section in rulesmd.ini" % obj)
            if bounds is not None and not vm.in_playfield(bounds, x, y):
                # The engine still loads such a map: a terrain object one or two
                # cells past the diamond is inert, not a load failure.  Generic
                # mode warns; a case may promote it to error (or allow it).
                outside_severity = "warning"
                if expect is not None and expect.terrain_outside:
                    outside_severity = expect.terrain_outside
                rep.add(label, item.line, outside_severity,
                        "terrain-outside-playfield",
                        "[Terrain] obstacle %r at (%d,%d) is outside the playfield"
                        % (obj, x, y))
                continue
            obstacles.add((x, y))

        if expect is not None and expect.barriers_count is not None:
            clusters = _components(obstacles, EIGHT_NEIGHBOURS) if obstacles else []
            barriers = [cluster for cluster in clusters if _long_thin(cluster)]
            regions = None
            if obstacles and len(obstacles) >= 20 and records and bounds is not None:
                regions = _free_regions(records, bounds, obstacles)
            if expect.barriers_count == 0:
                if obstacles:
                    rep.add(label, terrain.line, "error", "expect-barriers",
                            "expected no isolation barriers, but [Terrain] has %d "
                            "obstacle(s)" % len(obstacles))
                else:
                    rep.add(label, terrain.line, "info", "expect-barriers",
                            "no isolation barriers, as expected")
            else:
                if len(barriers) != expect.barriers_count:
                    rep.add(label, terrain.line, "error", "expect-barriers",
                            "%d long thin barrier cluster(s), expected %d"
                            % (len(barriers), expect.barriers_count))
                else:
                    rep.add(label, terrain.line, "info", "expect-barriers",
                            "%d barrier cluster(s)" % len(barriers))
                if expect.require_4conn:
                    for cluster in barriers:
                        if not _is_4_connected(cluster):
                            cell = sorted(cluster)[0]
                            rep.add(label, terrain.line, "error", "expect-barriers",
                                    "barrier at h=%d is not 4-connected (diagonal "
                                    "leak)" % (cell[0] - cell[1]))
                wanted_regions = expect.barriers_regions
                if wanted_regions is None and expect.barriers_count >= 2:
                    wanted_regions = 3
                if wanted_regions is not None:
                    if regions is None:
                        rep.add(label, terrain.line, "error", "expect-barriers",
                                "cannot evaluate free regions (terrain/decode "
                                "unavailable)")
                    elif len(regions) != wanted_regions:
                        rep.add(label, terrain.line, "error", "expect-barriers",
                                "8-neighbour flood-fill found %d free region(s) %s, "
                                "expected %d" % (len(regions),
                                                 sorted(regions, reverse=True)[:6],
                                                 wanted_regions))
                    else:
                        rep.add(label, terrain.line, "info", "expect-barriers",
                                "%d free region(s), as expected" % len(regions))
    elif expect is not None and expect.barriers_count not in (None, 0):
        rep.add(label, 1, "error", "expect-barriers",
                "expected %d isolation barrier(s), but the map has no [Terrain]"
                % expect.barriers_count)

    if expect is not None and expect.layout is not None and points:
        _check_expect_layout(rep, expect.source or label,
                             {index: points[index] for index in sorted(points)},
                             expect.layout)

    # ---- embedded section names -----------------------------------------
    warned_rules = False
    terrain_object_names = {obj.lower() for obj in terrain_objects.values() if obj}
    for section in sections:
        lowered = section.name.lower()
        if lowered in META_SECTIONS or lowered in MAP_LOCAL_SECTIONS:
            continue
        if rules_sections is None:
            if not warned_rules:
                warned_rules = True
                rep.add(label, 1, "warning", "rules-unavailable",
                        "rulesmd.ini unavailable; embedded sections and [Terrain] "
                        "objects not verified")
            continue
        if lowered not in rules_sections:
            rep.add(label, section.line, "error", "embedded-section-unknown",
                    "[%s] is not a section in rulesmd.ini" % section.name)
            continue
        if lowered in terrain_object_names:
            immune = find_item(section, "Immune")
            if immune is not None and clean(immune.value).lower() in ("yes", "true", "1"):
                rep.add(label, immune.line, "info", "terrain-object-immune",
                        "[%s] sets Immune=yes (informational)" % section.name)

    return rep


# ---------------------------------------------------------------------------
# unit / ai checks: thin conversions of the shared report
# ---------------------------------------------------------------------------
def check_unit_text(rules_text, art_text, rules_label="rulesmd.ini",
                    art_label="artmd.ini"):
    """Registry and reference checks for rulesmd.ini + artmd.ini.

    Whole-domain logic (registry indexes/values, weapon/warhead/projectile,
    Image and Art coverage) lives in ``tools/ini_validator``; retail-derived
    exceptions are encoded in its shared spec, so no local whitelist exists.
    """
    _require_engine()
    labels = {_norm_label(rules_label): rules_label,
              _norm_label(art_label): art_label}
    ini_report = validate_texts(
        [(rules_text, rules_label, "rules"), (art_text, art_label, "art")],
        profile="auto")
    rep = Report()
    _append_engine_issues(rep, ini_report, labels)
    return rep


def check_ai_text(aimd_text, rules_text, aimd_label="aimd.ini",
                  rules_label="rulesmd.ini"):
    """AIMD four-level chain checks through the shared validator.

    TeamTypes/TaskForces/ScriptTypes/AITriggerTypes closure, task-force unit
    links and script bodies are checked by ``tools/ini_validator``.
    """
    _require_engine()
    labels = {_norm_label(aimd_label): aimd_label,
              _norm_label(rules_label): rules_label}
    ini_report = validate_texts(
        [(aimd_text, aimd_label, "aimd"), (rules_text, rules_label, "rules")],
        profile="auto")
    rep = Report()
    _append_engine_issues(rep, ini_report, labels)
    return rep


# ---------------------------------------------------------------------------
# provenance / license audit
# ---------------------------------------------------------------------------
def _provenance_path_issues(paths):
    """Issues for a list of repo-relative tracked paths."""
    issues = []
    for raw in paths:
        path = raw.replace("\\", "/")
        parts = PurePosixPath(path).parts
        if "data" in parts:
            issues.append(("error", "provenance-data-dir",
                           "tracked file under data/: %s" % path))
        if path.lower().endswith(".mix"):
            issues.append(("error", "provenance-mix",
                           "tracked .mix asset: %s" % path))
        if parts and parts[-1].lower() in RETAIL_INI_NAMES \
                and not path.startswith("mod/"):
            issues.append(("error", "provenance-retail-ini",
                           "retail-extracted INI tracked outside mod/: %s" % path))
    return issues


def _skill_text_issues(name, text):
    """Issues for one skill file's text (license headers / Rust doc code)."""
    issues = []
    for marker in FORBIDDEN_SKILL_MARKERS:
        if marker in text:
            issues.append(("error", "provenance-license-header",
                           "%s contains %r" % (name, marker)))
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("//!"):
            issues.append(("error", "provenance-rust-doc",
                           "%s:%d contains a Rust //! code line" % (name, lineno)))
    return issues


def _license_marker_issues(text):
    normalized = " ".join(text.split())
    lowered = normalized.lower()
    missing = []
    for label, markers in LICENSE_REQUIRED:
        if not any(marker.lower() in lowered for marker in markers):
            missing.append(label)
    return missing


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo)] + list(args),
                          capture_output=True, check=False)


def check_provenance(repo_root=None, tracked_paths=None):
    rep = Report()
    repo = Path(repo_root or REPO_ROOT)
    git_label = "git ls-files"

    if tracked_paths is None:
        result = _git(repo, "ls-files", "-z")
        if result.returncode != 0:
            rep.add(git_label, 1, "error", "provenance-git",
                    "git ls-files failed: %s"
                    % result.stderr.decode("utf-8", "replace").strip())
            return rep
        tracked_paths = [part for part in
                         result.stdout.decode("utf-8", "replace").split("\0")
                         if part]

    for severity, check, message in _provenance_path_issues(tracked_paths):
        rep.add(git_label, 1, severity, check, message)
    rep.add(git_label, 1, "info", "provenance-tracked",
            "%d tracked files audited" % len(tracked_paths))

    # skill files: tracked plus untracked (but not gitignored) under .dsh/skills
    skill_files = [path for path in tracked_paths
                   if path.replace("\\", "/").startswith(".dsh/skills/")]
    others = _git(repo, "ls-files", "--others", "--exclude-standard", "-z",
                  "--", ".dsh/skills")
    if others.returncode == 0:
        for path in others.stdout.decode("utf-8", "replace").split("\0"):
            if path and path not in skill_files:
                skill_files.append(path)
    scanned = 0
    for path in skill_files:
        full = repo / path
        if not full.is_file() or full.stat().st_size > 2 * 1024 * 1024:
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            rep.add(path, 1, "error", "provenance-read",
                    "cannot read skill file: %s" % exc)
            continue
        scanned += 1
        for severity, check, message in _skill_text_issues(path, text):
            rep.add(path, 1, severity, check, message)
    rep.add(".dsh/skills", 1, "info", "provenance-skills",
            "%d skill files scanned for license headers/verbatim Rust docs"
            % scanned)

    license_texts = []
    for name in ("LICENSE", "NOTICE"):
        path = repo / name
        if path.is_file():
            license_texts.append(path.read_text(encoding="utf-8", errors="replace"))
        elif name == "LICENSE":
            rep.add(name, 1, "error", "provenance-license",
                    "LICENSE is missing")
    if license_texts:
        missing = _license_marker_issues("\n".join(license_texts))
        if missing:
            rep.add("LICENSE", 1, "error", "provenance-license",
                    "LICENSE/NOTICE lacks: %s" % ", ".join(missing))
        else:
            rep.add("LICENSE", 1, "info", "provenance-license",
                    "VERA20K / GPL / trademark notices present")

    ignore_candidates = [
        ".dsh/skills/ra2-yr-vera20k-ini/data/vera20k",
        "data/vera20k",
    ]
    ignored = []
    for candidate in ignore_candidates:
        result = _git(repo, "check-ignore", "-q", "--", candidate)
        if result.returncode == 0:
            ignored.append(candidate)
    if ignored:
        rep.add(".gitignore", 1, "info", "provenance-ignore",
                "gitignored data snapshot path(s): %s" % ", ".join(ignored))
    else:
        rep.add(".gitignore", 1, "error", "provenance-ignore",
                "none of %s is gitignored" % ", ".join(ignore_candidates))
    return rep


# ---------------------------------------------------------------------------
# rendering / loading helpers
# ---------------------------------------------------------------------------
def display_path(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path)


def load_text(path):
    return Path(path).read_bytes().decode("latin-1")


def render_report(rep, fail_on, command, label=None):
    lines = [issue.render() for issue in rep.issues]
    counts = "error %d, warning %d, info %d" % (
        rep.errors, rep.warnings, rep.infos)
    lines.append("%s: %s" % (label, counts) if label else "%s: %s" % (command, counts))
    lines.append("RESULT: %s" % ("PASS" if rep.ok(fail_on) else "FAIL"))
    return "\n".join(lines)


def report_json(rep, fail_on, command, label=None, expect=None, baseline=None):
    return {
        "command": command,
        "file": label,
        "strict": fail_on == "warn",
        "fail_on": fail_on,
        "expect": expect,
        "baseline": baseline,
        "ok": rep.ok(fail_on),
        "exit": exit_code(rep, fail_on),
        "counts": {
            "error": rep.errors,
            "warning": rep.warnings,
            "info": rep.infos,
        },
        "issues": [issue.to_dict() for issue in rep.issues],
    }


def rules_section_names(rules_dir):
    path = Path(rules_dir) / "rulesmd.ini"
    if not path.is_file():
        return None
    return {section.name.lower() for section in parse_ini(load_text(path))}


# ---------------------------------------------------------------------------
# command runners
# ---------------------------------------------------------------------------
def _expect_for(args, rep):
    if not getattr(args, "expect", None):
        return None
    expect, issues = load_expect(args.expect)
    rep.extend(issues)
    return expect


def run_map(args, rep=None):
    rep = rep or Report()
    label = display_path(args.src)
    try:
        text = load_text(args.src)
    except OSError as exc:
        rep.add(label, 1, "error", "map-read", "cannot read map: %s" % exc)
        return rep
    expect = _expect_for(args, rep)
    rules = rules_section_names(args.rules_dir)
    rep.extend(check_map_text(text, label, rules_sections=rules,
                              expect=expect,
                              baseline=getattr(args, "baseline", None)))
    return rep


def _read_pair(args, names):
    rep = Report()
    texts = {}
    labels = {}
    for key, filename in names:
        path = Path(args.rules_dir) / filename
        labels[key] = display_path(str(path))
        if not path.is_file():
            rep.add(labels[key], 1, "error", "mod-file-missing",
                    "required file is missing: %s" % labels[key])
            texts[key] = ""
        else:
            texts[key] = load_text(path)
    return rep, texts, labels


def run_unit(args, rep=None):
    rep = rep or Report()
    missing, texts, labels = _read_pair(args, (("rules", "rulesmd.ini"),
                                               ("art", "artmd.ini")))
    rep.extend(missing)
    if missing.errors:
        return rep
    rep.extend(check_unit_text(texts["rules"], texts["art"],
                               rules_label=labels["rules"],
                               art_label=labels["art"]))
    return rep


def run_ai(args, rep=None):
    rep = rep or Report()
    missing, texts, labels = _read_pair(args, (("rules", "rulesmd.ini"),
                                               ("aimd", "aimd.ini")))
    rep.extend(missing)
    if missing.errors:
        return rep
    rep.extend(check_ai_text(texts["aimd"], texts["rules"],
                             aimd_label=labels["aimd"],
                             rules_label=labels["rules"]))
    return rep


def run_provenance(args, rep=None):
    return check_provenance(REPO_ROOT)


# ---------------------------------------------------------------------------
# selftest fixtures
# ---------------------------------------------------------------------------
FIXTURE_RULES = {"srock01", "garefn", "gacnst"}
FIXTURE_GAMEMODE = "standard, teamgame, megawealth, duel, meatgrind, navalwar"


def _fixture_prefix(maxplayers, gamemode, extra_basic=""):
    lines = ["[Basic]", "Name=Validator Fixture",
             "MaxPlayers=%s" % ("" if maxplayers is None else maxplayers),
             "GameMode=%s" % gamemode]
    if extra_basic:
        lines.append(extra_basic)
    lines += ["", "[Map]", "Theater=TEMPERATE", "Size=0,0,64,64",
              "LocalSize=2,2,60,60", ""]
    return "\r\n".join(lines) + "\r\n"


def _plane_cells(bounds, z=4, alternate=False):
    cells = []
    for v in range(60, 200):
        for h in range(-70, 71):
            if (h + v) & 1:
                continue
            x = (v + h) // 2
            y = (v - h) // 2
            if x < 0 or y < 0:
                continue
            if vm.in_playfield(bounds, x, y):
                height = z + (v % 2) if alternate else z
                cells.append([x, y, 493, 0, height, 0])
    return cells


def _band_cells(bounds, h0, width=2):
    cells = set()
    for v in range(60, 200):
        for offset in range(width):
            h = h0 + offset
            if (h + v) & 1:
                continue
            x = (v + h) // 2
            y = (v - h) // 2
            if x < 0 or y < 0:
                continue
            if vm.in_playfield(bounds, x, y):
                cells.add((x, y))
    return cells


def _diagonal_cells(bounds, h0):
    cells = set()
    for v in range(60, 200):
        if (h0 + v) & 1:
            continue
        x = (v + h0) // 2
        y = (v - h0) // 2
        if x < 0 or y < 0:
            continue
        if vm.in_playfield(bounds, x, y):
            cells.add((x, y))
    return cells


def _pick_starts(bounds, cells, obstacles, count, h_low=None, h_high=None):
    chosen = []
    for x, y, *_ in cells:
        if (x, y) in obstacles:
            continue
        h = x - y
        if h_low is not None and not (h_low <= h <= h_high):
            continue
        if not vm.starts_deployable(bounds, (x, y), 4):
            continue
        if all(max(abs(x - a), abs(y - b)) >= 8 for a, b in chosen):
            chosen.append((x, y))
        if len(chosen) == count:
            break
    if len(chosen) != count:
        raise RuntimeError("fixture could not place %d deployable starts" % count)
    return chosen


def fixture_map(starts, maxplayers, gamemode=FIXTURE_GAMEMODE, barriers=(),
                economy=True, economy_keys=("ProduceCashDelay", "ProduceCashAmount"),
                overlay=False, extra_basic="", alternate_z=False, z=4,
                extra_terrain=()):
    prefix = _fixture_prefix(maxplayers, gamemode, extra_basic)
    bounds = vm.playfield_bounds(prefix)
    cells = _plane_cells(bounds, z=z, alternate=alternate_z)
    obstacles = set()
    for barrier in barriers:
        obstacles |= barrier
    terrain_cells = set(obstacles) | set(extra_terrain)

    lines = ["[Waypoints]"] + [
        "%d=%d" % (index, vm.pack_cell(x, y))
        for index, (x, y) in sorted(starts.items())
    ]
    lines += [""]
    if terrain_cells:
        lines += ["[Terrain]"] + [
            "%d=SROCK01" % vm.pack_cell(x, y) for x, y in sorted(terrain_cells)
        ] + [""]
    if economy:
        lines += ["[GAREFN]"]
        lines += ["%s=%d" % (key, 15 if key == "ProduceCashDelay" else 100)
                  for key in economy_keys]
        lines += [""]
    if overlay:
        lines += ["[OverlayPack]", "1=AAAA", ""]
    text = prefix + "\r\n".join(lines) + "\r\n"
    return text + vm.encode_terrain(cells, newline="\r\n")


def _fixture_parts(maxplayers=4, gamemode=FIXTURE_GAMEMODE):
    prefix = _fixture_prefix(maxplayers, gamemode)
    bounds = vm.playfield_bounds(prefix)
    return bounds, _plane_cells(bounds)


def _selftest_map_texts():
    """Synthetic maps whose only waypoints sit inside the playfield diamond.

    Every fixture except the deliberate out-of-playfield case is chosen from
    ``_pick_starts`` (in-playfield + deployable), so a geometry failure means a
    real detector regression rather than a bad fixture.
    """
    bounds, cells = _fixture_parts()
    legal_starts = _pick_starts(bounds, cells, set(), 4, h_low=-18, h_high=19)

    legal = fixture_map(
        {index: cell for index, cell in enumerate(legal_starts)},
        maxplayers=4, economy=False)

    legacy = fixture_map({0: legal_starts[0], 1: (300, 300)}, maxplayers=2,
                         economy=False)

    bad_trigger = legal.rstrip("\r\n") + (
        "\r\n\r\n[Triggers]\r\n01000000=<none>,<none>,Broken,0,1,1\r\n")

    bad_barriers = [_diagonal_cells(bounds, -20), _band_cells(bounds, 20)]
    for cell in legal_starts:
        if cell in set().union(*bad_barriers):
            raise RuntimeError("fixture start landed on a barrier")
    expect_fail = fixture_map(
        {index: cell for index, cell in enumerate(legal_starts)},
        maxplayers=4, gamemode="standard, duel", barriers=bad_barriers,
        economy=False, overlay=True, alternate_z=True)

    outside_cell = next(iter(
        (x, y) for x in range(120) for y in range(120)
        if not vm.in_playfield(bounds, x, y)))
    terrain_outside = fixture_map(
        {index: cell for index, cell in enumerate(legal_starts)},
        maxplayers=4, economy=False, extra_terrain=[outside_cell])

    return {
        "legal": legal,
        "legacy": legacy,
        "bad_trigger": bad_trigger,
        "expect_fail": expect_fail,
        "terrain_outside": terrain_outside,
    }


def _selftest_unit_case():
    """rules/art fixture: one missing weapon section, one missing art section."""
    rules = """[InfantryTypes]
1=E1
2=ALPHA
[VehicleTypes]
[AircraftTypes]
[BuildingTypes]
[Warheads]
1=HE
[WeaponTypes]
1=GOODWEAP
[E1]
Primary=BADWEAPON
[GOODWEAP]
Damage=10
Warhead=HE
[HE]
Verses=100%
[ALPHA]
Image=NOIMAGE
"""
    art = "[E1]\r\nCameo=GIICON\r\n"
    return rules, art


def _selftest_ai_case():
    """aimd fixture: one TeamType pointing at an unregistered TF and script."""
    aimd = """[AITriggerTypes]
[AITriggerTypesEnable]
[TeamTypes]
1=TT1
[TaskForces]
1=TF1
[ScriptTypes]
1=SC1
[TT1]
TaskForce=TF_MISSING
Script=SC_MISSING
Max=1
[TF1]
0=1,E1
[SC1]
0=0,5
"""
    rules = "[InfantryTypes]\r\n1=E1\r\n[E1]\r\n"
    return aimd, rules


def _expect_from_toml(text):
    if tomllib is None:
        return MapExpect(), []
    data = tomllib.loads(text)
    return parse_expect(data, "fixture/expect.toml")


def run_selftest(as_json=False):
    cases = []
    failures = []
    texts = _selftest_map_texts()

    def record(name, ok, detail, report=None):
        cases.append((name, ok, detail))
        if not ok and report is not None:
            failures.append("%s\n%s" % (name, render_report(report, True, "selftest")))

    def codes(report, severity=None):
        return {issue.check for issue in report.issues
                if severity is None or issue.severity == severity}

    # 1. a legal map has no error (its waypoints are in-playfield/deployable)
    legal = check_map_text(texts["legal"], "fixture-legal.yrm",
                           rules_sections=FIXTURE_RULES)
    record("map/legal", legal.errors == 0,
           "errors=%d warnings=%d infos=%d"
           % (legal.errors, legal.warnings, legal.infos), legal)

    # 2. a waypoint outside the diamond is an error (engine geometry code)
    outside = check_map_text(texts["legacy"], "fixture-legacy.yrm",
                             rules_sections=FIXTURE_RULES)
    record("map/waypoint-outside",
           "map/waypoint-outside-playfield" in codes(outside, "error"),
           "errors=%d checks=%s" % (outside.errors, sorted(codes(outside, "error"))),
           outside)

    # 3. a malformed trigger row is an error (trigger closure code)
    broken = check_map_text(texts["bad_trigger"], "fixture-trigger.yrm",
                            rules_sections=FIXTURE_RULES)
    record("map/trigger-shape",
           {"map/trigger-fields"} <= codes(broken, "error"),
           "errors=%d missing=%s"
           % (broken.errors, sorted({"map/trigger-fields"} - codes(broken, "error"))),
           broken)

    # 4. expectation families fire on a map built to break them
    expect, _notes = _expect_from_toml("""
players = 5
flat = true
ore = "absent"
gamemodes = ["standard", "teamgame", "megawealth", "duel", "meatgrind", "navalwar"]
barriers = { count = 2, regions = 3 }
economy = { sections = ["GAREFN"], delay = 60, amount = 100 }
""")
    expect_bad = check_map_text(texts["expect_fail"], "fixture-expect-fail.yrm",
                                rules_sections=FIXTURE_RULES, expect=expect)
    wanted = {"expect-players", "expect-flat", "expect-ore", "expect-gamemodes",
              "expect-barriers", "expect-economy"}
    record("map/expect-fail",
           expect_bad.errors > 0 and not (wanted - codes(expect_bad, "error")),
           "errors=%d missing=%s"
           % (expect_bad.errors, sorted(wanted - codes(expect_bad, "error"))),
           expect_bad)

    # 5. baseline: a matching digest downgrades geometry, an edit fails
    digest = hashlib.sha256(texts["legacy"].encode("latin-1")).hexdigest()
    pinned = check_map_text(texts["legacy"], "fixture-legacy.yrm",
                            rules_sections=FIXTURE_RULES, baseline=digest)
    degraded = {issue.check for issue in pinned.issues if issue.severity == "info"
                and issue.check in BASELINE_DOWNGRADES}
    wrong = hashlib.sha256(b"changed").hexdigest()
    edited = check_map_text(texts["legacy"], "fixture-legacy.yrm",
                            rules_sections=FIXTURE_RULES, baseline=wrong)
    record("map/baseline",
           pinned.errors == 0 and pinned.ok(True) and bool(degraded)
           and "baseline-mismatch" in codes(edited, "error"),
           "pinned=%d errors, degraded=%d, edited=%d errors"
           % (pinned.errors, len(degraded), edited.errors),
           pinned if pinned.errors or not degraded else edited)

    # 6. [Terrain] objects outside the diamond: generic warning, case decides
    outside_generic = check_map_text(texts["terrain_outside"],
                                     "fixture-terrain-outside.yrm",
                                     rules_sections=FIXTURE_RULES)
    expect_error, _ = _expect_from_toml('terrain_outside_playfield = "error"')
    outside_strict = check_map_text(texts["terrain_outside"],
                                    "fixture-terrain-outside.yrm",
                                    rules_sections=FIXTURE_RULES,
                                    expect=expect_error)
    expect_allow, _ = _expect_from_toml('terrain_outside_playfield = "allow"')
    outside_allowed = check_map_text(texts["terrain_outside"],
                                     "fixture-terrain-outside.yrm",
                                     rules_sections=FIXTURE_RULES,
                                     expect=expect_allow)
    terrain_codes = [issue for issue in outside_generic.issues
                     if issue.check == "terrain-outside-playfield"]
    record("map/terrain-outside",
           outside_generic.errors == 0
           and len(terrain_codes) == 1
           and terrain_codes[0].severity == "warning"
           and "terrain-outside-playfield" in codes(outside_strict, "error")
           and outside_allowed.errors == 0
           and outside_allowed.warnings == 0,
           "generic e=%d w=%d, expect-error=%d, allow w=%d"
           % (outside_generic.errors, outside_generic.warnings,
              len([issue for issue in outside_strict.issues
                   if issue.check == "terrain-outside-playfield"
                   and issue.severity == "error"]),
              outside_allowed.warnings),
           outside_strict if outside_generic.errors else None)

    # 7. unit links: shared engine reports the broken weapon and Image link
    rules_text, art_text = _selftest_unit_case()
    unit = check_unit_text(rules_text, art_text, rules_label="fixture/rulesmd.ini",
                           art_label="fixture/artmd.ini")
    record("unit/links",
           "ref/weapon" in codes(unit, "error")
           and "ref/image" in codes(unit),
           "errors=%d missing=%s"
           % (unit.errors,
              sorted({"ref/weapon", "ref/image"}
                     - ({issue.check for issue in unit.issues
                         if issue.severity in ("error", "warning")}))),
           unit)

    # 8. ai links: shared engine reports the unregistered TF and script
    aimd_text, ai_rules = _selftest_ai_case()
    ai = check_ai_text(aimd_text, ai_rules, aimd_label="fixture/aimd.ini",
                       rules_label="fixture/rulesmd.ini")
    record("ai/links",
           {"aimd/unknown-taskforce", "aimd/unknown-script"} <= codes(ai, "error"),
           "errors=%d missing=%s"
           % (ai.errors,
              sorted({"aimd/unknown-taskforce", "aimd/unknown-script"}
                     - codes(ai, "error"))),
           ai)

    # 9. provenance helpers
    path_issues = _provenance_path_issues([
        "mod/MassSkirmish/rulesmd.ini",
        "docs/a.md",
        "data/retail/rulesmd.ini",
        "maps/x.mix",
        "tools/rulesmd.ini",
    ])
    path_checks = {check for _severity, check, _message in path_issues}
    clean_text = "plain documentation, GPL-3.0 referenced by name only\n"
    dirty_text = ("GNU GENERAL " "PUBLIC LICENSE\n"
                  "//! copied Rust module docs\n"
                  "Copyright (C) 2007 " "Free Software Foundation\n")
    clean_ok = not _skill_text_issues("clean.md", clean_text)
    dirty_checks = {check for _severity, check, _message
                    in _skill_text_issues("dirty.md", dirty_text)}
    license_ok = not _license_marker_issues(
        "MIT ... VERA20K ... GNU General Public License ... trademark ... "
        "not affiliated")
    license_bad = bool(_license_marker_issues("MIT only"))
    record("provenance/helpers",
           path_checks == {"provenance-data-dir", "provenance-mix",
                           "provenance-retail-ini"}
           and clean_ok and license_ok and license_bad
           and {"provenance-license-header", "provenance-rust-doc"} <= dirty_checks,
           "path=%s dirty=%s" % (sorted(path_checks), sorted(dirty_checks)))

    # 10. --fail-on thresholds: default error-only, warn=--strict, never=report
    gate_warn = Report()
    gate_warn.add("fixture", 1, "warning", "fixture/warn", "warning only")
    gate_error = Report()
    gate_error.add("fixture", 1, "error", "fixture/error", "error only")
    parser = build_parser()
    plain = parser.parse_args(["unit"])
    explicit = parser.parse_args(["unit", "--fail-on", "error"])
    strict = parser.parse_args(["unit", "--strict"])
    never = parser.parse_args(["unit", "--fail-on", "never"])
    record("gate/fail-on",
           gate_warn.ok() and not gate_warn.ok("warn") and gate_warn.ok("never")
           and not gate_error.ok("error") and gate_error.ok("never")
           and resolve_fail_on(plain) == "error"
           and resolve_fail_on(explicit) == "error"
           and resolve_fail_on(strict) == "warn"
           and resolve_fail_on(never) == "never",
           "warn-only e=%s w=%s n=%s; strict->%s"
           % (gate_warn.ok("error"), gate_warn.ok("warn"),
              gate_warn.ok("never"), resolve_fail_on(strict)),
           gate_warn if not gate_warn.ok("never") else None)

    passed = not failures
    if as_json:
        print(json.dumps({
            "command": "selftest",
            "ok": passed,
            "cases": [{"name": name, "ok": ok, "detail": detail}
                      for name, ok, detail in cases],
            "failures": failures,
        }, ensure_ascii=False, indent=2))
    else:
        for name, ok, detail in cases:
            print("selftest %-20s %s  (%s)"
                  % (name, "PASS" if ok else "FAIL", detail))
        print("selftest: %s" % ("PASS" if passed else "FAIL"))
        for failure in failures:
            print(failure)
    return 0 if passed else 1


# ---------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------
def build_parser():
    parser = argparse.ArgumentParser(
        prog="validate.py",
        description="Shared static gate for RA2/YR maps and INI data.",
    )
    parser.add_argument("--selftest", action="store_true",
                        help="run the in-memory fixtures")
    parser.add_argument("--license", action="store_true",
                        help="alias for the provenance subcommand")
    parser.add_argument("--strict", action="store_true",
                        help="alias for --fail-on warn (treat warnings as failures)")
    parser.add_argument("--fail-on", choices=FAIL_ON_CHOICES, default="error",
                        help="gate threshold: error (default), warn (= --strict), "
                             "never (report only, exit 0)")
    parser.add_argument("--json", action="store_true",
                        help="machine-readable output")
    parser.set_defaults(command=None, strict=False, json=False)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--strict", action="store_true", default=argparse.SUPPRESS,
                        help="alias for --fail-on warn (treat warnings as failures)")
    common.add_argument("--fail-on", choices=FAIL_ON_CHOICES,
                        default=argparse.SUPPRESS,
                        help="gate threshold: error (default), warn (= --strict), "
                             "never (report only, exit 0)")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine-readable output")

    default_rules = str(REPO_ROOT / "mod" / "MassSkirmish")
    subs = parser.add_subparsers(dest="command")

    map_parser = subs.add_parser("map", parents=[common],
                                 help="generic map checks (+ --expect/--baseline)")
    map_parser.add_argument("--src", required=True, help="map file to check")
    map_parser.add_argument("--rules-dir", default=default_rules,
                            help="directory with rulesmd.ini")
    map_parser.add_argument("--expect", default=None,
                            help="TOML case expectations")
    map_parser.add_argument("--baseline", default=None,
                            help="sha256 of a reviewed legacy map")

    unit_parser = subs.add_parser("unit", parents=[common],
                                  help="unit registries and reference links")
    unit_parser.add_argument("--rules-dir", default=default_rules,
                             help="directory with rulesmd.ini and artmd.ini")

    ai_parser = subs.add_parser("ai", parents=[common],
                                help="aimd TeamType/TaskForce/ScriptType links")
    ai_parser.add_argument("--rules-dir", default=default_rules,
                           help="directory with aimd.ini and rulesmd.ini")

    all_parser = subs.add_parser("all", parents=[common],
                                 help="map (optional) + unit + ai")
    all_parser.add_argument("--src", default=None, help="map file to check")
    all_parser.add_argument("--rules-dir", default=default_rules,
                            help="directory with rulesmd/artmd/aimd INI files")
    all_parser.add_argument("--expect", default=None,
                            help="TOML case expectations")
    all_parser.add_argument("--baseline", default=None,
                            help="sha256 of a reviewed legacy map")

    mod_parser = subs.add_parser("mod", parents=[common],
                                 help="compatibility alias: unit + ai, or all with --src")
    mod_parser.add_argument("--src", default=None, help="map file to check (then = all)")
    mod_parser.add_argument("--rules-dir", default=default_rules,
                            help="directory with rulesmd/artmd/aimd INI files")
    mod_parser.add_argument("--expect", default=None,
                            help="TOML case expectations (with --src)")
    mod_parser.add_argument("--baseline", default=None,
                            help="sha256 of a reviewed legacy map (with --src)")

    subs.add_parser("provenance", parents=[common],
                    help="license / GPL / data-boundary audit")
    return parser


def main(argv=None):
    if vm is None:
        sys.stderr.write("validate.py: cannot import tools/veramap.py (%s)\n%s\n"
                         % (VM_IMPORT_ERROR, DEPENDENCY_HINT))
        return 2
    if validate_text is None:
        sys.stderr.write(
            "validate.py: cannot import tools/ini_validator/api.py (%s)\n%s\n"
            % (API_IMPORT_ERROR, ENGINE_HINT))
        return 2
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return run_selftest(args.json)
    if args.license:
        args.command = "provenance"
    command = args.command

    rep = Report()
    label = None
    expect_path = getattr(args, "expect", None)
    baseline = getattr(args, "baseline", None)
    if command == "map":
        rep = run_map(args)
        label = display_path(args.src)
    elif command == "unit":
        rep = run_unit(args)
        label = display_path(args.rules_dir)
    elif command == "ai":
        rep = run_ai(args)
        label = display_path(args.rules_dir)
    elif command in ("all", "mod"):
        if getattr(args, "src", None):
            rep = run_map(args)
            label = display_path(args.src)
        else:
            label = display_path(args.rules_dir)
        rep = run_unit(args, rep)
        rep = run_ai(args, rep)
    elif command == "provenance":
        rep = run_provenance(args)
        label = "provenance"
    else:
        parser.print_help(sys.stderr)
        return 2

    fail_on = resolve_fail_on(args)
    if args.json:
        print(json.dumps(report_json(rep, fail_on, command, label,
                                     expect=expect_path,
                                     baseline=baseline),
                         ensure_ascii=False, indent=2))
    else:
        print(render_report(rep, fail_on, command, label))
    return exit_code(rep, fail_on)


if __name__ == "__main__":
    sys.exit(main())
