# -*- coding: utf-8 -*-
"""Map checks: required sections, waypoints, trigger closure and IsoMapPack5."""
from __future__ import annotations

import base64
import struct
import sys
from pathlib import Path

from .context import Context
from .model import IniDocument
from .problems import Problem, Report, Severity
from .spec import DEFAULT_RULESET, RuleSet

#: Geometry lives in ``tools/veramap.py``; the CLI already puts ``tools/`` on
#: ``sys.path``, but direct imports of the package may not.  Geometry is an
#: optional extra: a missing veramap (or its LZO dependency) must degrade to a
#: warning, never crash the map gate.
try:
    import veramap as vm
except Exception:  # noqa: BLE001 - optional dependency
    _TOOLS = Path(__file__).resolve().parent.parent
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    try:
        import veramap as vm
    except Exception:  # noqa: BLE001 - optional dependency
        vm = None

_ISO_LIMIT = 8192
_TRIGGER_SECTIONS = ("Triggers", "Events", "Actions", "Tags")
#: Map-authored object rows.  Field 7 of these rows names a trigger tag.
_OBJECT_SECTIONS = ("Structures", "Units", "Infantry", "Aircraft")


def _tokens(entry) -> list[str]:
    return [token.strip() for token in entry.value.split(",")]


def _add(report: Report, severity: Severity, code: str, message: str,
         document: IniDocument, line: int | None = None,
         section: str | None = None, key: str | None = None,
         ref: str | None = None) -> None:
    report.add(Problem(severity, code, message, path=document.path, line=line,
                      section=section, key=key, ref=ref))


def _duplicate_keys(report: Report, document: IniDocument, section) -> None:
    seen: dict[str, int] = {}
    for entry in section.entries:
        folded = entry.key.casefold()
        if folded in seen:
            _add(report, Severity.ERROR, "map/duplicate-id",
                 "id %r appears at lines %d and %d" % (entry.key, seen[folded], entry.line),
                 document, entry.line, section.name, entry.key)
        else:
            seen[folded] = entry.line


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _waypoint_index(token: str) -> int | None:
    """Decode an action waypoint token: ``A``=0, ``AA``=26, ``AB``=27.

    Returns ``None`` for an empty or non-letter token.  Pure digits are the
    retail literal form and are reported by the caller as a note, not parsed.
    """
    token = token.strip().upper()
    if not token:
        return None
    if len(token) == 1 and "A" <= token <= "Z":
        return ord(token) - ord("A")
    if len(token) == 2 and "A" <= token[0] <= "Z" and "A" <= token[1] <= "Z":
        return 26 * (ord(token[0]) - ord("A")) + (ord(token[1]) - ord("A")) + 26
    return None


def _check_action_waypoints(report: Report, document: IniDocument,
                            actions, waypoints) -> None:
    """Action parameter 8 is a waypoint reference for waypoint actions.

    Retail maps also write the bare index (``0``) there; that is accepted as a
    note so existing maps do not start failing.  A letter token that names a
    missing ``[Waypoints]`` key is a real reference error.
    """
    if actions is None:
        return
    keys: set[int] = set()
    if waypoints is not None:
        for entry in waypoints.entries:
            if entry.key.isdigit():
                keys.add(int(entry.key))
    for entry in actions.entries:
        tokens = _tokens(entry)
        count = _parse_int(tokens[0]) if tokens else None
        if count is None or count < 1 or len(tokens) != 1 + 8 * count:
            # Shape problems are already reported by the action-token check.
            continue
        for block in range(count):
            token = tokens[1 + 8 * block + 7]
            if token.isdigit():
                _add(report, Severity.NOTE, "map/action-waypoint-literal",
                     "action %s stores the literal %r instead of a waypoint letter"
                     % (entry.key, token), document, entry.line, "Actions",
                     entry.key, token)
                continue
            index = _waypoint_index(token)
            if index is None:
                continue
            if index not in keys:
                _add(report, Severity.ERROR, "map/action-waypoint",
                     "action %s references waypoint %d (%r), which does not exist"
                     % (entry.key, index, token), document, entry.line,
                     "Actions", entry.key, token)


def _check_object_tags(report: Report, document: IniDocument, tags,
                       ruleset: RuleSet) -> None:
    """An object row's 7th field names a ``[Tags]`` key.

    Row layout: ``Owner,Type,Health,X,Y,Facing,Tag,...``.  ``None`` is the
    engine's "no tag" sentinel (13 of IceLake's 14 neutral buildings use it), so
    an empty field and the usual sentinels are not references.  Only object ->
    tag is checked: a tag does not need an object (Desert500 declares 120
    trigger tags and has zero object rows, so the reverse rule would flag every
    one).  ``[CellTags]`` stores a cell -> tag association instead of naming a
    tag on an object row, and the section is empty or absent in every shipped
    map, so it is deliberately outside this check.
    """
    tag_keys = ({entry.key.casefold() for entry in tags.entries}
                if tags is not None else set())
    for name in _OBJECT_SECTIONS:
        section = document.section(name)
        if section is None:
            continue
        for entry in section.entries:
            tokens = _tokens(entry)
            if len(tokens) < 7:
                # No tag field; another check owns the row shape.
                continue
            tag = tokens[6].strip()
            if not tag or tag.casefold() in ruleset.sentinels:
                continue
            if tag.casefold() not in tag_keys:
                _add(report, Severity.ERROR, "map/object-tag-dangling",
                     "object tag %r on a [%s] row is not defined in [Tags]"
                     % (tag, section.name), document, entry.line, section.name,
                     entry.key, tag)


def _check_geometry(report: Report, document: IniDocument, waypoints) -> None:
    """Waypoint cells must sit in the playfield and fit a deployed yard.

    The diamond and the deploy rule come from ``tools/veramap.py`` -- the same
    functions ``ra2-map-architect`` asserts with -- so the static gate and the
    map skill cannot drift apart.
    """
    if vm is None:
        _add(report, Severity.WARN, "map/geometry-unavailable",
             "veramap is unavailable; waypoint geometry was not checked",
             document, 1)
        return
    if waypoints is None:
        return
    try:
        bounds = vm.playfield_bounds(document.text)
    except (KeyError, ValueError) as exc:
        _add(report, Severity.WARN, "map/geometry-unavailable",
             "cannot compute the playfield: %s" % exc, document, 1)
        return
    for entry in waypoints.entries:
        if not entry.key.isdigit():
            continue
        packed = _parse_int(entry.value)
        if packed is None or packed < 0:
            continue
        x, y = vm.unpack_cell(packed)
        if not vm.in_playfield(bounds, x, y):
            _add(report, Severity.ERROR, "map/waypoint-outside-playfield",
                 "waypoint %s at (%d, %d) is outside the playfield"
                 % (entry.key, x, y), document, entry.line, "Waypoints",
                 entry.key, entry.value)
        if not vm.starts_deployable(bounds, (x, y)):
            _add(report, Severity.ERROR, "map/waypoint-not-deployable",
                 "waypoint %s at (%d, %d) cannot deploy a construction yard"
                 % (entry.key, x, y), document, entry.line, "Waypoints",
                 entry.key, entry.value)


def _check_isomap(report: Report, document: IniDocument) -> None:
    iso = document.section("IsoMapPack5")
    if iso is None:
        _add(report, Severity.NOTE, "map/isomap-missing",
             "no [IsoMapPack5] section", document, 1)
        return
    blob = "".join(entry.value.strip() for entry in iso.entries if entry.key.isdigit())
    try:
        data = base64.b64decode(blob, validate=True)
    except Exception as exc:  # noqa: BLE001 - report and stop
        _add(report, Severity.ERROR, "map/isomap-base64",
             "IsoMapPack5 is not valid base64: %s" % exc, document, iso.line)
        return
    position = 0
    while position + 4 <= len(data):
        source, target = struct.unpack_from("<HH", data, position)
        position += 4
        if source == 0 and target == 0:
            break
        if source == 0 or target == 0 or target > _ISO_LIMIT or position + source > len(data):
            _add(report, Severity.ERROR, "map/isomap-frame",
                 "invalid IsoMapPack5 frame at offset %d" % (position - 4),
                 document, iso.line)
            return
        position += source
    if position != len(data):
        _add(report, Severity.ERROR, "map/isomap-frame",
             "IsoMapPack5 has %d trailing bytes" % (len(data) - position),
             document, iso.line)


def check_map(context: Context, report: Report,
              ruleset: RuleSet = DEFAULT_RULESET,
              document: IniDocument | None = None) -> None:
    if document is None:
        return
    basic = document.section("Basic")
    map_section = document.section("Map")
    waypoints = document.section("Waypoints")

    for name, section in (("Basic", basic), ("Map", map_section), ("Waypoints", waypoints)):
        if section is None:
            _add(report, Severity.ERROR, "map/missing-section",
                 "missing [%s]" % name, document, 1)

    max_players: int | None = None
    if basic is not None:
        name = basic.get("Name")
        if not name or not name.strip():
            _add(report, Severity.ERROR, "map/basic-key",
                 "[Basic] Name is missing or empty", document, basic.line, "Basic", "Name")
        raw = basic.get("MaxPlayer")
        if raw is None:
            raw = basic.get("MaxPlayers")
        if raw is None:
            _add(report, Severity.WARN, "map/basic-optional",
                 "[Basic] has neither MaxPlayer nor MaxPlayers", document, basic.line)
        else:
            max_players = _parse_int(raw)
            if max_players is None or max_players <= 0:
                _add(report, Severity.WARN, "map/basic-optional",
                     "MaxPlayer/MaxPlayers is not a positive integer", document,
                     basic.line, "Basic", "MaxPlayer", raw)
                max_players = None
        if basic.get("GameMode") is None:
            _add(report, Severity.WARN, "map/basic-optional",
                 "[Basic] has no GameMode", document, basic.line)

    if map_section is not None:
        if not map_section.get("Theater"):
            _add(report, Severity.WARN, "map/basic-optional",
                 "[Map] has no Theater", document, map_section.line)
        for key in ("Size", "LocalSize"):
            raw = map_section.get(key)
            if raw is None:
                _add(report, Severity.ERROR, "map/map-key",
                     "[Map] is missing %s" % key, document, map_section.line, "Map", key)
                continue
            parts = [part.strip() for part in raw.split(",")]
            if len(parts) != 4 or any(_parse_int(part) is None for part in parts):
                _add(report, Severity.ERROR, "map/map-key",
                     "%s must be four integers, got %r" % (key, raw), document,
                     map_section.line, "Map", key, raw)
                continue
            width, height = _parse_int(parts[2]), _parse_int(parts[3])
            if width is None or height is None or width <= 0 or height <= 0:
                _add(report, Severity.ERROR, "map/map-key",
                     "%s has a non-positive size" % key, document,
                     map_section.line, "Map", key, raw)

    if waypoints is not None:
        keys: list[int] = []
        for entry in waypoints.entries:
            if not entry.key.isdigit():
                _add(report, Severity.ERROR, "map/waypoint-key",
                     "waypoint key %r is not a non-negative integer" % entry.key,
                     document, entry.line, "Waypoints", entry.key)
                continue
            index = int(entry.key)
            keys.append(index)
            packed = _parse_int(entry.value)
            if packed is None or packed < 0:
                _add(report, Severity.ERROR, "map/waypoint-value",
                     "waypoint value %r is not a non-negative integer" % entry.value,
                     document, entry.line, "Waypoints", entry.key, entry.value)
        if keys:
            ordered = sorted(set(keys))
            missing = [index for index in range(0, ordered[-1] + 1) if index not in set(ordered)]
            if missing:
                _add(report, Severity.WARN, "map/waypoint-gap",
                     "waypoint indexes are not contiguous: %s"
                     % ", ".join(str(index) for index in missing[:8]),
                     document, waypoints.line, "Waypoints")
            if max_players is not None and len(ordered) < max_players:
                _add(report, Severity.WARN, "map/waypoint-count",
                     "%d start waypoints for MaxPlayer=%d" % (len(ordered), max_players),
                     document, waypoints.line, "Waypoints")

    triggers = document.section("Triggers")
    events = document.section("Events")
    actions = document.section("Actions")
    tags = document.section("Tags")

    if triggers is None and any(section is not None for section in (events, actions, tags)):
        _add(report, Severity.ERROR, "map/missing-section",
             "trigger rows exist but [Triggers] is missing", document, 1)

    trigger_keys: set[str] = set()
    if triggers is not None:
        _duplicate_keys(report, document, triggers)
        for entry in triggers.entries:
            trigger_keys.add(entry.key.casefold())
            tokens = _tokens(entry)
            if len(tokens) == 8:
                pass
            elif len(tokens) == 7 and ruleset.legacy:
                _add(report, Severity.WARN, "map/trigger-fields-legacy",
                     "trigger row has 7 fields; legacy mode accepts it", document,
                     entry.line, "Triggers", entry.key)
            else:
                _add(report, Severity.ERROR, "map/trigger-fields",
                     "trigger row has %d fields, expected 8" % len(tokens),
                     document, entry.line, "Triggers", entry.key)
            if len(tokens) >= 3 and not tokens[2]:
                _add(report, Severity.WARN, "map/trigger-name",
                     "trigger name is empty", document, entry.line, "Triggers", entry.key)

    event_keys: set[str] = set()
    if triggers is not None and events is not None:
        _duplicate_keys(report, document, events)
        for entry in events.entries:
            key = entry.key.casefold()
            event_keys.add(key)
            if key not in trigger_keys:
                _add(report, Severity.ERROR, "map/orphan-event",
                     "event row has no matching [Triggers] id", document,
                     entry.line, "Events", entry.key)
            tokens = _tokens(entry)
            count = _parse_int(tokens[0]) if tokens else None
            if count is None or count < 1:
                _add(report, Severity.ERROR, "map/event-tokens",
                     "event count %r is not a positive integer"
                     % (tokens[0] if tokens else ""),
                     document, entry.line, "Events", entry.key)
                continue
            if len(tokens) != 1 + 3 * count:
                _add(report, Severity.ERROR, "map/event-tokens",
                     "event row has %d tokens for count=%d (expected %d)"
                     % (len(tokens), count, 1 + 3 * count),
                     document, entry.line, "Events", entry.key)
            if len(tokens) >= 2 and _parse_int(tokens[1]) is None:
                _add(report, Severity.ERROR, "map/event-tokens",
                     "event kind %r is not an integer" % tokens[1],
                     document, entry.line, "Events", entry.key)

    action_keys: set[str] = set()
    if triggers is not None and actions is not None:
        _duplicate_keys(report, document, actions)
        for entry in actions.entries:
            key = entry.key.casefold()
            action_keys.add(key)
            if key not in trigger_keys:
                _add(report, Severity.ERROR, "map/orphan-action",
                     "action row has no matching [Triggers] id", document,
                     entry.line, "Actions", entry.key)
            tokens = _tokens(entry)
            count = _parse_int(tokens[0]) if tokens else None
            if count is None or count < 1:
                _add(report, Severity.ERROR, "map/action-tokens",
                     "action count %r is not a positive integer"
                     % (tokens[0] if tokens else ""),
                     document, entry.line, "Actions", entry.key)
                continue
            if len(tokens) != 1 + 8 * count:
                _add(report, Severity.ERROR, "map/action-tokens",
                     "action row has %d tokens for count=%d (expected %d)"
                     % (len(tokens), count, 1 + 8 * count),
                     document, entry.line, "Actions", entry.key)
            if len(tokens) >= 2 and _parse_int(tokens[1]) is None:
                _add(report, Severity.ERROR, "map/action-tokens",
                     "action kind %r is not an integer" % tokens[1],
                     document, entry.line, "Actions", entry.key)

    _check_action_waypoints(report, document, actions, waypoints)

    if triggers is not None and tags is not None:
        _duplicate_keys(report, document, tags)
        for entry in tags.entries:
            tokens = _tokens(entry)
            if len(tokens) < 3:
                _add(report, Severity.ERROR, "map/orphan-tag",
                     "tag row needs repeat,name,trigger", document,
                     entry.line, "Tags", entry.key)
                continue
            repeat = _parse_int(tokens[0])
            if repeat is None or repeat not in (0, 1, 2):
                _add(report, Severity.WARN, "map/tag-repeat",
                     "repeat flag %r is not 0/1/2" % tokens[0], document,
                     entry.line, "Tags", entry.key)
            if not tokens[1]:
                _add(report, Severity.WARN, "map/tag-name",
                     "tag name is empty", document, entry.line, "Tags", entry.key)
            if tokens[2].casefold() not in trigger_keys:
                _add(report, Severity.ERROR, "map/orphan-tag",
                     "tag points at trigger %r, which does not exist" % tokens[2],
                     document, entry.line, "Tags", entry.key, tokens[2])

    _check_object_tags(report, document, tags, ruleset)

    if triggers is not None:
        active = event_keys | action_keys
        for entry in triggers.entries:
            if entry.key.casefold() not in active:
                _add(report, Severity.WARN, "map/inert-trigger",
                     "trigger has no [Events] or [Actions] row", document,
                     entry.line, "Triggers", entry.key)

    _check_isomap(report, document)
    # Geometry is the last layer: structure and trigger references must be
    # trustworthy before a cell-level failure is worth reporting.
    _check_geometry(report, document, waypoints)
