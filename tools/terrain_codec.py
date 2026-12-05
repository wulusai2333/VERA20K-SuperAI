# -*- coding: utf-8 -*-
"""Terrain codec, patcher, query and verifier for ``.yrm`` / ``.map`` / ``.mpr``.

This module was renamed from ``map_codec``; ``tools/map_codec.py`` is a
compatibility shim that re-exports it.  The map file is one INI text; the only
binary payload handled here is
``[IsoMapPack5]`` (11-byte iso records, LZO1X in 8 KiB blocks).  The low-level
LZO/base64/text helpers live in :mod:`veramap` and are reused, not copied.

Coordinate model (SPEC section 2, the only authority)::

    display cell (x, y):  0 <= x < W, 0 <= y < H
    iso record (iso_x, iso_y): the [IsoMapPack5] space
    x = (iso_x - iso_y + (W - 1)) // 2
    y = (iso_x + iso_y - (W + 1)) // 2
    ground inverse: iso_x = x + y + 1, iso_y = y - x + W

A display cell carries one or two records: ``ground`` (``iso_x = x+y+1``) and
``pair`` (``iso_x = x+y+2``).  Maps do not have to fill the whole ``Size=``
diamond: a cell may have no record at all (lead-approved extension; e.g.
``maps/SuperAI-Desert500-120-Air.yrm``).  In that case ``MapCell.ground`` and
``MapCell.pair`` are ``None``; the cell still exists so exports and lookups can
address it, but imports never invent a record for it.

``tile == 65535`` means "no tile": the engine falls back to ClearTile, so the
tile alone does **not** block.  The cell can still become ``BLOCKED_HEIGHT``
when a 4-neighbour differs by ``|dz| >= 2``.  ``BLOCKED_WATER`` /
``BLOCKED_CLIFF`` / ``BLOCKED_HEIGHT`` are the only blocked hints; everything
else is a communication aid, not an engine pathfinding replica.

Exit codes: 0 success, 2 input/format error, 3 verification failure,
4 overwrite protection.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import veramap as vm  # noqa: E402  (tools/ is on sys.path just above)

#: Wire schema name.  Kept as ``map_codec/v1`` so existing JSON consumers do
#: not need a migration; the implementation module is ``terrain_codec``.
SCHEMA = "map_codec/v1"
DEFAULT_SECTOR_SIZE = 16
#: Deprecated alias kept for old ``from map_codec import SECTOR_SIZE`` callers;
#: per-map code must use ``MapTerrain.sector_size`` instead.
SECTOR_SIZE = DEFAULT_SECTOR_SIZE
TILE_NONE = 65535

EXIT_OK = 0
EXIT_INPUT = 2
EXIT_VERIFY = 3
EXIT_OVERWRITE = 4


class CodecError(Exception):
    """An actionable input/format error carrying its process exit code."""

    def __init__(self, message: str, exit_code: int = EXIT_INPUT):
        super().__init__(message)
        self.exit_code = exit_code


# ===========================================================================
# terrain table
# ===========================================================================
#
# Generated once from the retail TEMPERATE tile control data: 82 TileSet
# sections, 838 tiles, 64 non-empty ranges.  The literal table is embedded so
# normal use never reads that file; `--theater-ini PATH` re-parses one.
#
# Tuple layout: (first_tile, last_tile, SetName, terrain_tag).

TEMPERATE_RANGES = (
    (0, 0, "Lat Grass", "GRASS"),
    (1, 1, "Blank", "BLANK"),
    (2, 21, "ZMM Ramps", "RAMP"),
    (22, 28, "Obsolete Height Pieces", "HEIGHT"),
    (29, 48, "Ramps", "RAMP"),
    (49, 88, "Cliff Set", "CLIFF"),
    (89, 130, "Shore Pieces", "SHORE"),
    (131, 131, "LAT Grass, thick", "GRASS"),
    (132, 147, "GrassThick Idividual", "GRASS"),
    (148, 175, "Cliff/Water pieces", "CLIFF"),
    (176, 199, "DirtRoads Bendy", "ROAD"),
    (200, 210, "DirtRoads Junctions", "ROAD"),
    (211, 276, "DirtRoads Straight", "ROAD"),
    (277, 292, "Bridges", "BRIDGE"),
    (293, 313, "Paved Roads", "ROAD"),
    (314, 327, "Water", "WATER"),
    (328, 367, "ZMM Cliff Set", "CLIFF"),
    (368, 375, "DirtRoads Slopes", "RAMP"),
    (376, 383, "ZMM Dirt Road Slopes", "RAMP"),
    (384, 393, "Slope Set Pieces", "RAMP"),
    (394, 403, "ZSlope Set Pieces", "RAMP"),
    (404, 413, "New MM Height Pieces", "HEIGHT"),
    (414, 417, "Waterfalls", "WATERFALL"),
    (418, 418, "LAT Grass Rough", "ROUGH_GRASS"),
    (419, 434, "GrassRough Individual", "ROUGH_GRASS"),
    (435, 444, "Farm Crops", "CROPS"),
    (445, 448, "Paved Road Ends", "ROAD"),
    (449, 462, "Pavement", "ROAD"),
    (463, 478, "Pavement Individual", "ROAD"),
    (479, 492, "Paved road bits", "ROAD"),
    (493, 493, "LAT Sand", "SAND"),
    (494, 509, "Sand Individual", "SAND"),
    (510, 521, "Ramp edge fixup", "RAMP"),
    (522, 533, "Ramp edge fixup - Marble Madness", "RAMP"),
    (534, 534, "LAT Pavement", "ROAD"),
    (535, 538, "Paved Road Slopes", "RAMP"),
    (539, 542, "Waterfalls-B", "WATERFALL"),
    (543, 546, "Waterfalls-C", "WATERFALL"),
    (547, 550, "Waterfalls-D", "WATERFALL"),
    (551, 565, "Newest MM Height", "HEIGHT"),
    (566, 569, "Tunnel Floor", "TUNNEL"),
    (570, 571, "Tunnel Side", "TUNNEL"),
    (572, 573, "Destroyable Cliffs", "CLIFF"),
    (574, 577, "Water Caves", "WATER"),
    (578, 601, "ZMM Bendy Dirt Roads", "ROAD"),
    (602, 612, "ZMM Dirt Road Junctions", "ROAD"),
    (613, 678, "ZMM Straight Dirt Roads", "ROAD"),
    (679, 720, "ZMM Shore Pieces", "SHORE"),
    (721, 724, "ZMM Waterfalls", "WATERFALL"),
    (725, 728, "ZMM Waterfalls-B", "WATERFALL"),
    (729, 732, "ZMM Waterfalls-C", "WATERFALL"),
    (733, 736, "ZMM Waterfalls-D", "WATERFALL"),
    (737, 740, "ZMM Water Caves", "WATER"),
    (741, 768, "ZMMCliff/Water pieces", "CLIFF"),
    (769, 782, "ZMM Water", "WATER"),
    (783, 786, "DirtTunnel Floor", "TUNNEL"),
    (787, 787, "Sand (beach)", "SAND"),
    (788, 803, "Sand (beach) Transitions", "SAND"),
    (804, 805, "Water bridge", "BRIDGE"),
    (806, 813, "RA2 rubble farm", "OTHER"),
    (814, 815, "RA2 rubble mobile", "OTHER"),
    (816, 820, "RA2 rubble mexican", "OTHER"),
    (821, 836, "Wood Bridges", "BRIDGE"),
    (837, 837, "RA2 uss arizona", "OTHER"),
)

#: Exact SetName -> tag overrides.  These pin the SPEC section 6.1 table and a
#: few names where a keyword guess would be wrong (`Water bridge` is passable,
#: `RA2 rubble farm` is rubble rather than crops).
_SET_TAGS = {
    "lat grass": "GRASS",
    "blank": "BLANK",
    "zmm ramps": "RAMP",
    "obsolete height pieces": "HEIGHT",
    "ramps": "RAMP",
    "cliff set": "CLIFF",
    "shore pieces": "SHORE",
    "cliff/water pieces": "CLIFF",
    "bridges": "BRIDGE",
    "paved roads": "ROAD",
    "water": "WATER",
    "zmm cliff set": "CLIFF",
    "new mm height pieces": "HEIGHT",
    "waterfalls": "WATERFALL",
    "lat grass rough": "ROUGH_GRASS",
    "grassrough individual": "ROUGH_GRASS",
    "farm crops": "CROPS",
    "lat sand": "SAND",
    "sand individual": "SAND",
    "pavement": "ROAD",
    "pavement individual": "ROAD",
    "paved road bits": "ROAD",
    "zmm shore pieces": "SHORE",
    "zmm water": "WATER",
    "sand (beach)": "SAND",
    "sand (beach) transitions": "SAND",
    "newest mm height": "HEIGHT",
    "water caves": "WATER",
    "water bridge": "BRIDGE",
    "ra2 rubble farm": "OTHER",
}

#: Order matters: `Waterfalls` must win over `Water`, `Shore` over `Water`.
_KEYWORD_TAGS = (
    ("waterfall", "WATERFALL"),
    ("height", "HEIGHT"),
    ("ramp", "RAMP"),
    ("slope", "RAMP"),
    ("cliff", "CLIFF"),
    ("shore", "SHORE"),
    ("beach", "SHORE"),
    ("water", "WATER"),
    ("bridge", "BRIDGE"),
    ("road", "ROAD"),
    ("pave", "ROAD"),
    ("tunnel", "TUNNEL"),
    ("rough", "ROUGH_GRASS"),
    ("crop", "CROPS"),
    ("grass", "GRASS"),
    ("sand", "SAND"),
    ("blank", "BLANK"),
)

_TABLES = {"TEMPERATE": TEMPERATE_RANGES}


def _classify_set_name(name: str) -> str:
    lowered = name.strip().casefold()
    if lowered in _SET_TAGS:
        return _SET_TAGS[lowered]
    for needle, tag in _KEYWORD_TAGS:
        if needle in lowered:
            return tag
    return "OTHER"


def _parse_tileset_ini(path: str):
    """Parse ``[TileSetNNNN]`` ranges from a retail tile control file."""
    try:
        text = open(path, "rb").read().decode("latin-1")
    except OSError as exc:
        raise CodecError("%s: cannot read theater INI: %s" % (path, exc)) from exc

    entries = []
    current = None
    current_line = 0
    for line_no, line in enumerate(text.splitlines(), 1):
        header = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
        if header:
            name = header.group(1)
            current = {"name": name, "fields": {}, "line": line_no}
            entries.append(current)
            current_line = line_no
            continue
        if current is None:
            continue
        field = re.match(r"^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if field:
            current["fields"][field.group(1).casefold()] = field.group(2)
    tile_sets = [entry for entry in entries
                 if re.fullmatch(r"(?i)tileset\d+", entry["name"])]
    if not tile_sets:
        raise CodecError("%s: no [TileSetNNNN] sections" % path)

    ranges = []
    start = 0
    for entry in tile_sets:
        raw = entry["fields"].get("tilesinset", "0")
        try:
            count = int(raw or "0")
        except ValueError as exc:
            raise CodecError("%s:%d: TilesInSet=%r is not an integer"
                             % (path, entry["line"], raw)) from exc
        if count < 0:
            raise CodecError("%s:%d: TilesInSet must be >= 0, got %d"
                             % (path, entry["line"], count))
        name = entry["fields"].get("setname", "")
        if count:
            ranges.append((start, start + count - 1, name,
                           _classify_set_name(name)))
        start += count
    if not ranges:
        raise CodecError("%s: every TileSet has TilesInSet=0" % path)
    return tuple(ranges)


def _tag_with_table(table, tile):
    """Return ``(terrain_set, terrain_tag)`` for one tile using ``table``."""
    if tile == TILE_NONE:
        return "UNPAINTED", "CLEAR_UNPAINTED"
    if tile is None:
        return "UNKNOWN", "UNKNOWN"
    try:
        value = int(tile)
    except (TypeError, ValueError):
        return "UNKNOWN", "UNKNOWN"
    if value < 0:
        return "UNKNOWN", "UNKNOWN"
    for first, last, name, tag in table:
        if first <= value <= last:
            if tag == "OTHER":
                return name, "OTHER"
            return tag, tag
    return "UNKNOWN", "UNKNOWN"


def tag_for_tile(tile: int, theater: str = "TEMPERATE"):
    """Return ``(terrain_set, terrain_tag)`` for one tile number.

    ``65535`` is the engine's no-tile value and maps to
    ``("UNPAINTED", "CLEAR_UNPAINTED")``.  Unknown theater names use the
    embedded TEMPERATE table; :func:`load_terrain` emits the warning.
    """
    table = _TABLES.get(str(theater).upper(), TEMPERATE_RANGES)
    return _tag_with_table(table, tile)


# ===========================================================================
# model
# ===========================================================================
@dataclass
class IsoRecord:
    rec: int
    iso_x: int
    iso_y: int
    tile: int
    sub: int
    z: int
    legacy: int


@dataclass
class MapCell:
    x: int
    y: int
    sector_id: str
    ground: "IsoRecord | None"
    pair: "IsoRecord | None"
    effective_tile: int
    effective_sub: int
    effective_z: int
    terrain_set: str
    terrain_tag: str
    passable_hint: str


@dataclass
class MapTerrain:
    path: str
    width: int
    height: int
    local_size: tuple
    theater: str
    style: str
    newline: str
    cells: dict
    records: list
    warnings: list = field(default_factory=list)
    text: str = ""
    section_span: tuple = ()
    terrain_table: tuple = TEMPERATE_RANGES
    sector_size: int = DEFAULT_SECTOR_SIZE


# ===========================================================================
# coordinate / sector helpers
# ===========================================================================
def _cell_of_iso(iso_x: int, iso_y: int, width: int):
    return ((iso_x - iso_y + (width - 1)) // 2,
            (iso_x + iso_y - (width + 1)) // 2)


def _ground_iso(x: int, y: int, width: int):
    return x + y + 1, y - x + width


def _sector_label(column: int) -> str:
    label = ""
    value = column
    while value >= 0:
        label = chr(ord("A") + value % 26) + label
        value = value // 26 - 1
    return label


def _sector_id(x: int, y: int, size: int) -> str:
    return "%s%d" % (_sector_label(x // size), y // size + 1)


def _parse_sector_id(sector: str):
    match = re.fullmatch(r"\s*([A-Za-z]+)(\d+)\s*", sector or "")
    if not match:
        raise CodecError("invalid sector %r; expected forms like E1 or AA12"
                         % (sector,))
    letters, row_text = match.group(1).upper(), match.group(2)
    column = 0
    for char in letters:
        column = column * 26 + (ord(char) - ord("A") + 1)
    column -= 1
    row = int(row_text)
    if row < 1 or column < 0:
        raise CodecError("invalid sector %r" % (sector,))
    return column, row - 1


def sector_bounds(mt: MapTerrain, sector_id: str):
    """Inclusive ``(x0, y0, x1, y1)`` for a sector, clipped to the map."""
    column, row = _parse_sector_id(sector_id)
    size = mt.sector_size
    x0 = column * size
    y0 = row * size
    if x0 >= mt.width or y0 >= mt.height:
        raise CodecError(
            "sector %r starts at x=%d y=%d, outside map %dx%d"
            % (sector_id, x0, y0, mt.width, mt.height))
    return (x0, y0,
            min(mt.width - 1, x0 + size - 1),
            min(mt.height - 1, y0 + size - 1))


def neighbors4(mt: MapTerrain, cell: MapCell):
    """Existing 4-neighbours in ``left, right, up, down`` order."""
    result = []
    for x, y in ((cell.x - 1, cell.y), (cell.x + 1, cell.y),
                 (cell.x, cell.y - 1), (cell.x, cell.y + 1)):
        other = mt.cells.get((x, y))
        if other is not None:
            result.append(other)
    return result


def neighbors8(mt: MapTerrain, cell: MapCell):
    """Existing 8-neighbours in row-major order (center excluded)."""
    result = []
    for y in range(cell.y - 1, cell.y + 2):
        for x in range(cell.x - 1, cell.x + 2):
            if (x, y) == (cell.x, cell.y):
                continue
            other = mt.cells.get((x, y))
            if other is not None:
                result.append(other)
    return result


# ===========================================================================
# text / section / encoding helpers
# ===========================================================================
def _section(text: str, name: str):
    span = vm.section_span(text, name)
    if span is None:
        raise CodecError("missing [%s] section" % name)
    return span


def _detect_style(text: str) -> str:
    body = vm.section_body(text, "IsoMapPack5")
    widths = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        if "=" in line:
            line = line.split("=", 1)[1].strip()
        if line:
            widths.append(len(line))
    return "fa2" if (max(widths) if widths else 0) <= 80 else "legacy"


def _detect_newline(text: str) -> str:
    span = vm.section_span(text, "IsoMapPack5")
    segment = text[span[0]:span[1]] if span else text
    crlf = segment.count("\r\n")
    lf = segment.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def _newline_name(newline: str) -> str:
    return "crlf" if newline == "\r\n" else "lf"


def _newline_value(name: str) -> str:
    if name == "auto":
        return "\n"  # callers replace this with the detected value
    return "\r\n" if name == "crlf" else "\n"


def _record_lists(records):
    return [[r.iso_x, r.iso_y, r.tile, r.sub, r.z, r.legacy]
            for r in records]


def _replace_iso_body(text: str, records, newline: str, style: str) -> str:
    """Replace only the data rows of ``[IsoMapPack5]``.

    The header line and the section's trailing blank lines keep their original
    bytes; ``veramap.encode_terrain`` owns LZO/base64 and the two writer styles.
    """
    if style not in vm.TERRAIN_STYLES:
        raise CodecError("unknown terrain encoding style %r" % (style,))
    span = _section(text, "IsoMapPack5")
    start, end = span
    header_end = text.find("\n", start) + 1
    if header_end <= start:
        raise CodecError("malformed [IsoMapPack5] header")
    body = text[header_end:end]
    lines = body.splitlines(keepends=True)
    keep = len(lines)
    while keep and not lines[keep - 1].strip():
        keep -= 1
    suffix = "".join(lines[keep:])
    try:
        encoded = vm.encode_terrain(_record_lists(records),
                                    newline=newline, style=style)
    except RuntimeError as exc:
        raise CodecError("%s; install it with "
                         "`python -m pip install -r tools/requirements.txt`"
                         % exc) from exc
    split = encoded.find("\n")
    if split < 0:
        raise CodecError("encoder returned no newline")
    return text[:header_end] + encoded[split + 1:] + suffix + text[end:]


def _assert_writable(src_text: str, new_text: str, records,
                     width: int, height: int) -> None:
    """The four pre-write assertions (SPEC section 8)."""
    # 1. rec indices reconstruct the original stream exactly.
    recs = [record.rec for record in records]
    if recs != list(range(len(records))):
        raise CodecError(
            "record indices are not 0..N-1 after import/patch; "
            "cannot restore the original stream")

    # 2. tile i32 / sub,z,legacy byte ranges and the cell/role invariants.
    _validate_records(records, width, height, "before write")

    # 3. decode(encode(records)) must equal the in-memory record stream.
    try:
        decoded = vm.decode_terrain(new_text)
    except Exception as exc:  # noqa: BLE001 - contextualise, do not hide
        raise CodecError("encoded [IsoMapPack5] cannot be decoded: %s" % exc) from exc
    if decoded != _record_lists(records):
        raise CodecError(
            "encoded [IsoMapPack5] does not decode back to the same "
            "records (order or fields changed)")

    # 4. Bytes outside the section must be byte-for-byte identical.
    src_span = vm.section_span(src_text, "IsoMapPack5")
    new_span = vm.section_span(new_text, "IsoMapPack5")
    if src_span is None or new_span is None:
        raise CodecError("missing [IsoMapPack5] while checking non-terrain bytes")
    src_outside = src_text[:src_span[0]] + src_text[src_span[1]:]
    new_outside = new_text[:new_span[0]] + new_text[new_span[1]:]
    if src_outside != new_outside:
        raise CodecError("bytes outside [IsoMapPack5] changed; refusing to write")


def _validate_records(records, width: int, height: int, where: str) -> None:
    """Validate record stream + per-cell ground/pair invariants."""
    if not records:
        return
    recs = [record.rec for record in records]
    if recs != list(range(len(records))):
        raise CodecError("%s: record indices must be 0..%d, got %r"
                         % (where, len(records) - 1, recs[:8]))
    seen_iso = set()
    by_cell = {}
    for record in records:
        if not (-32768 <= record.iso_x <= 32767
                and -32768 <= record.iso_y <= 32767):
            raise CodecError("%s: record %d: iso (%d,%d) does not fit int16"
                             % (where, record.rec, record.iso_x, record.iso_y))
        if not (0 <= record.sub <= 255 and 0 <= record.z <= 255
                and 0 <= record.legacy <= 255):
            raise CodecError(
                "%s: record %d: sub/z/legacy must be 0..255, got %d/%d/%d"
                % (where, record.rec, record.sub, record.z, record.legacy))
        if not (-(2 ** 31) <= record.tile < 2 ** 31):
            raise CodecError("%s: record %d: tile %d does not fit i32"
                             % (where, record.rec, record.tile))
        iso = (record.iso_x, record.iso_y)
        if iso in seen_iso:
            raise CodecError("%s: record %d: duplicate iso (%d,%d)"
                             % (where, record.rec, record.iso_x, record.iso_y))
        seen_iso.add(iso)
        x, y = _cell_of_iso(record.iso_x, record.iso_y, width)
        if not (0 <= x < width and 0 <= y < height):
            raise CodecError(
                "%s: record %d: iso (%d,%d) projects to cell (%d,%d), "
                "outside %dx%d"
                % (where, record.rec, record.iso_x, record.iso_y, x, y,
                   width, height))
        ground = (record.iso_x == x + y + 1
                  and record.iso_y == y - x + width)
        pair = (record.iso_x == x + y + 2
                and record.iso_y == y - x + width)
        if not (ground or pair):
            raise CodecError(
                "%s: record %d: iso (%d,%d) is neither ground nor pair of "
                "cell (%d,%d)"
                % (where, record.rec, record.iso_x, record.iso_y, x, y))
        roles = by_cell.setdefault((x, y), {})
        role = "ground" if ground else "pair"
        if role in roles:
            raise CodecError(
                "%s: record %d: cell (%d,%d) already has a %s record"
                % (where, record.rec, x, y, role))
        roles[role] = record
    for (x, y), roles in by_cell.items():
        if len(roles) == 2:
            ground, pair = roles["ground"], roles["pair"]
            if ground.iso_y != pair.iso_y or abs(ground.iso_x - pair.iso_x) != 1:
                raise CodecError(
                    "%s: cell (%d,%d): paired records must share iso_y and "
                    "differ by one iso_x, got (%d,%d) and (%d,%d)"
                    % (where, x, y, ground.iso_x, ground.iso_y,
                       pair.iso_x, pair.iso_y))


# ===========================================================================
# passability
# ===========================================================================
def _is_empty_cell(cell: MapCell) -> bool:
    return cell.ground is None and cell.pair is None


def _blocked_by_terrain(cell: MapCell) -> bool:
    if _is_empty_cell(cell):
        return False
    return cell.terrain_tag in ("WATER", "WATERFALL", "CLIFF")


def _height_delta(mt: MapTerrain, cell: MapCell):
    """Largest ``|effective_z - neighbour|`` over *recorded* 4-neighbours.

    Cells with no ``IsoMapPack5`` record have no meaningful z; including their
    sentinel z=0 would paint a phantom cliff along every coverage gap.
    """
    deltas = [abs(other.effective_z - cell.effective_z)
              for other in neighbors4(mt, cell)
              if not _is_empty_cell(other)]
    return max(deltas) if deltas else 0


def is_blocked(mt: MapTerrain, cell: MapCell) -> bool:
    """Conservative blocked test: water/waterfall, cliff, or |dz| >= 2.

    ``tile == 65535`` (and a cell with no record) falls back to ClearTile and
    is **not** blocked.  This is a communication/rendering hint, not the
    engine's own pathfinder.
    """
    if cell is None or _is_empty_cell(cell):
        return False
    if _blocked_by_terrain(cell):
        return True
    return _height_delta(mt, cell) >= 2


def _diagonal_pinch(mt: MapTerrain, cell: MapCell) -> bool:
    """A diagonal 2x2 pinch, or a one-cell-wide corridor.

    The corridor case is the one that actually shows up on narrow ridge maps:
    the cell is
    passable but both opposite 4-neighbours (east+west, or north+south) are
    blocked, so only a single file can squeeze through.
    """
    if is_blocked(mt, cell):
        return False
    x, y = cell.x, cell.y

    def blocked_at(dx, dy):
        other = mt.cells.get((x + dx, y + dy))
        return other is not None and not _is_empty_cell(other) \
            and is_blocked(mt, other)

    if (blocked_at(-1, 0) and blocked_at(1, 0)) \
            or (blocked_at(0, -1) and blocked_at(0, 1)):
        return True

    corners = [mt.cells.get((x, y)), mt.cells.get((x + 1, y)),
               mt.cells.get((x, y + 1)), mt.cells.get((x + 1, y + 1))]
    if any(corner is None or _is_empty_cell(corner) for corner in corners):
        return False
    blocked = [is_blocked(mt, corner) for corner in corners]
    diag_a = not blocked[0] and not blocked[3]  # (x,y) + (x+1,y+1)
    diag_b = not blocked[1] and not blocked[2]  # (x+1,y) + (x,y+1)
    if diag_a and not diag_b:
        return blocked[1] and blocked[2]
    if diag_b and not diag_a:
        return blocked[0] and blocked[3]
    return False


def _passable_hint(mt: MapTerrain, cell: MapCell) -> str:
    if _is_empty_cell(cell):
        return "PASSABLE"
    tag = cell.terrain_tag
    if tag in ("WATER", "WATERFALL"):
        return "BLOCKED_WATER"
    if tag == "CLIFF":
        return "BLOCKED_CLIFF"
    delta = _height_delta(mt, cell)
    if delta >= 2:
        return "BLOCKED_HEIGHT"
    if _diagonal_pinch(mt, cell):
        return "DIAGONAL_PINCH"
    if delta == 1:
        return "Z_JUMP_EDGE"
    if tag == "RAMP":
        return "RAMP"
    if tag == "SHORE":
        return "SHORE"
    return "PASSABLE"


def _apply_effective(cell: MapCell, table) -> None:
    if _is_empty_cell(cell):
        cell.effective_tile = TILE_NONE
        cell.effective_sub = 0
        cell.effective_z = 0
        cell.terrain_set = "UNPAINTED"
        cell.terrain_tag = "CLEAR_UNPAINTED"
        return
    if cell.pair is not None and cell.pair.tile != TILE_NONE:
        chosen = cell.pair
    else:
        chosen = cell.ground if cell.ground is not None else cell.pair
    cell.effective_tile = chosen.tile
    cell.effective_sub = chosen.sub
    cell.effective_z = chosen.z
    cell.terrain_set, cell.terrain_tag = _tag_with_table(table,
                                                         cell.effective_tile)


def _refresh(mt: MapTerrain) -> None:
    table = mt.terrain_table or TEMPERATE_RANGES
    for cell in mt.cells.values():
        _apply_effective(cell, table)
    for cell in mt.cells.values():
        cell.passable_hint = _passable_hint(mt, cell)


# ===========================================================================
# load
# ===========================================================================
def load_terrain(path: str, *, theater_ini: str = None,
                 sector_size: int = DEFAULT_SECTOR_SIZE) -> MapTerrain:
    """Decode a map into the :class:`MapTerrain` model.

    ``sector_size`` is the edge of one ``sector_id`` block (1..256, default 16)
    and is carried on the model so lookup/export/render agree on A1/E1 labels.
    Structural violations raise :class:`CodecError` (exit 2).  Under-coverage
    (records/cells fewer than the ``Size=`` diamond) is only recorded in
    ``mt.warnings``; ``verify --strict`` turns it into a failure.
    """
    path = os.path.abspath(path)
    try:
        sector_size = int(sector_size)
    except (TypeError, ValueError) as exc:
        raise CodecError("sector_size must be an integer in 1..256, got %r"
                         % (sector_size,)) from exc
    if not 1 <= sector_size <= 256:
        raise CodecError("sector_size must be 1..256, got %d" % sector_size)
    if not os.path.isfile(path):
        raise CodecError("%s: file not found" % path)
    try:
        text = vm.read_text(path)
    except OSError as exc:
        raise CodecError("%s: cannot read map: %s" % (path, exc)) from exc
    try:
        width, height = vm.map_size(text)
        local = vm.local_size(text)
    except ValueError as exc:
        raise CodecError("%s: %s" % (path, exc)) from exc
    if width <= 0 or height <= 0:
        raise CodecError("%s: invalid map size %dx%d" % (path, width, height))

    span = _section(text, "IsoMapPack5")
    theater = (vm.map_geometry_value(text, "Theater") or "TEMPERATE").strip().upper()
    warnings = []
    if theater_ini:
        table = _parse_tileset_ini(theater_ini)
        warnings.append("terrain table: parsed from %s" % theater_ini)
    elif theater in _TABLES:
        table = _TABLES[theater]
    else:
        table = TEMPERATE_RANGES
        warnings.append(
            "theater %r has no built-in table; falling back to TEMPERATE"
            % theater)

    try:
        raw = vm.decode_terrain(text)
    except Exception as exc:  # noqa: BLE001 - add path context, do not hide
        raise CodecError("%s: cannot decode [IsoMapPack5]: %s"
                         % (path, exc)) from exc

    records = [IsoRecord(index, row[0], row[1], row[2], row[3],
                         row[4], row[5])
               for index, row in enumerate(raw)]
    _validate_records(records, width, height, "%s: [IsoMapPack5]" % path)

    cells = {}
    for y in range(height):
        for x in range(width):
            cells[(x, y)] = MapCell(
                x=x, y=y, sector_id=_sector_id(x, y, sector_size),
                ground=None, pair=None,
                effective_tile=TILE_NONE, effective_sub=0, effective_z=0,
                terrain_set="UNPAINTED", terrain_tag="CLEAR_UNPAINTED",
                passable_hint="PASSABLE")

    for record in records:
        x, y = _cell_of_iso(record.iso_x, record.iso_y, width)
        cell = cells[(x, y)]
        if record.iso_x == x + y + 1:
            cell.ground = record
        else:
            cell.pair = record

    mt = MapTerrain(
        path=path, width=width, height=height, local_size=tuple(local),
        theater=theater,
        style=_detect_style(text), newline=_detect_newline(text),
        cells=cells, records=records, warnings=warnings,
        text=text, section_span=span, terrain_table=table,
        sector_size=sector_size)

    _refresh(mt)
    _add_coverage_warning(mt)
    unknown = sorted({record.tile for record in records
                      if record.tile != TILE_NONE
                      and _tag_with_table(table, record.tile)[1] == "UNKNOWN"})
    if unknown:
        warnings.append("unknown tile numbers: %s"
                        % ", ".join(str(tile) for tile in unknown[:20]))
    return mt


def _coverage(mt: MapTerrain):
    covered = sum(1 for cell in mt.cells.values()
                  if not _is_empty_cell(cell))
    return covered, mt.width * mt.height


def _add_coverage_warning(mt: MapTerrain) -> None:
    covered, total = _coverage(mt)
    expected = mt.height * (2 * mt.width - 1)
    if covered != total or len(mt.records) != expected:
        mt.warnings.append(
            "coverage: %d/%d display cells have records, %d/%d expected "
            "records" % (covered, total, len(mt.records), expected))


# ===========================================================================
# CSV / JSON tables
# ===========================================================================
CSV_CELL_HEADER = (
    "x,y,sector_id,rec,iso_x,iso_y,tile_num,sub_tile,z,legacy,"
    "pair_rec,pair_iso_x,pair_iso_y,pair_tile_num,pair_sub_tile,pair_z,"
    "pair_legacy,effective_tile_num,terrain_set,terrain_tag,passable_hint"
).split(",")

CSV_RECORD_HEADER = (
    "rec,iso_x,iso_y,tile_num,sub_tile,z,legacy,x,y,sector_id"
).split(",")

DIFF_HEADER = (
    "x,y,sector_id,layer,rec,iso_x,iso_y,tile_old,tile_new,sub_old,sub_new,"
    "z_old,z_new,legacy_old,legacy_new"
).split(",")


def _atomic_write_text(path: str, text: str, encoding: str = "utf-8") -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    handle, temp_path = tempfile.mkstemp(prefix=".terrain_codec-", suffix=".tmp",
                                         dir=directory)
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline="") as stream:
            stream.write(text)
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def _check_target(src: str, out: str, force: bool) -> None:
    if os.path.normcase(os.path.abspath(out)) == \
            os.path.normcase(os.path.abspath(src)):
        raise CodecError("refusing to overwrite the source map: %s" % out,
                         EXIT_OVERWRITE)
    if os.path.exists(out) and not force:
        raise CodecError("target exists: %s (use --force to overwrite)" % out,
                         EXIT_OVERWRITE)


def _default_dir(src: str) -> str:
    """Per-map scratch directory under the OS temp dir (never in the repo).

    ``MAP_CODEC_TMP`` overrides the temp root (useful for CI sandboxes);
    ``--out`` still wins over this default for every command.
    """
    stem = os.path.splitext(os.path.basename(src))[0]
    root = os.environ.get("MAP_CODEC_TMP") or tempfile.gettempdir()
    return os.path.join(root, "map_codec", stem)


def _out_path(src: str, out, default_name: str) -> str:
    if out is None:
        return os.path.join(_default_dir(src), default_name)
    if os.path.isdir(out) or out.endswith(("\\", "/")):
        return os.path.join(out, default_name)
    return out


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _record_dict(record: IsoRecord):
    if record is None:
        return None
    return {"rec": record.rec, "iso": [record.iso_x, record.iso_y],
            "tile": record.tile, "sub": record.sub, "z": record.z,
            "legacy": record.legacy}


def _export_json(mt: MapTerrain):
    cells = []
    for y in range(mt.height):
        for x in range(mt.width):
            cell = mt.cells[(x, y)]
            cells.append({
                "x": x, "y": y, "sector_id": cell.sector_id,
                "ground": _record_dict(cell.ground),
                "pair": _record_dict(cell.pair),
                "effective_tile": cell.effective_tile,
                "terrain_set": cell.terrain_set,
                "terrain_tag": cell.terrain_tag,
                "passable_hint": cell.passable_hint,
            })
    return {
        "schema": SCHEMA,
        "map": {
            "path": mt.path, "width": mt.width, "height": mt.height,
            "local_size": list(mt.local_size), "theater": mt.theater,
            "terrain_style": mt.style,
            "newline": _newline_name(mt.newline),
            "records": len(mt.records),
            "sector_size": mt.sector_size,
        },
        "cells": cells,
    }


def write_cells_csv(path: str, mt: MapTerrain) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_CELL_HEADER)
    for y in range(mt.height):
        for x in range(mt.width):
            cell = mt.cells[(x, y)]
            ground, pair = cell.ground, cell.pair
            writer.writerow([
                x, y, cell.sector_id,
                ground.rec if ground else "",
                ground.iso_x if ground else "",
                ground.iso_y if ground else "",
                ground.tile if ground else "",
                ground.sub if ground else "",
                ground.z if ground else "",
                ground.legacy if ground else "",
                pair.rec if pair else "",
                pair.iso_x if pair else "",
                pair.iso_y if pair else "",
                pair.tile if pair else "",
                pair.sub if pair else "",
                pair.z if pair else "",
                pair.legacy if pair else "",
                cell.effective_tile, cell.terrain_set, cell.terrain_tag,
                cell.passable_hint,
            ])
    _atomic_write_text(path, buffer.getvalue(), "utf-8")


def write_records_csv(path: str, mt: MapTerrain) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_RECORD_HEADER)
    for record in mt.records:
        x, y = _cell_of_iso(record.iso_x, record.iso_y, mt.width)
        writer.writerow([record.rec, record.iso_x, record.iso_y,
                         record.tile, record.sub, record.z, record.legacy,
                         x, y, _sector_id(x, y, mt.sector_size)])
    _atomic_write_text(path, buffer.getvalue(), "utf-8")


def write_table_json(path: str, mt: MapTerrain) -> None:
    text = json.dumps(_export_json(mt), ensure_ascii=False, indent=2) + "\n"
    _atomic_write_text(path, text, "utf-8")


# ===========================================================================
# whole-map view: one IsoMapPack5 record per grid cell
# ===========================================================================
#
# The editor treats every [IsoMapPack5] record as one cell.  Folding ground and
# pair records through the old projection halves runs of river/road records.
# This view therefore iterates ``mt.records`` directly: CSV columns are iso_x,
# rows are iso_y; HTML is one inline SVG; both PNGs use the same 2:1 iso
# projection.  A grid position with no record is OUTSIDE, while a real tile
# 65535 is CLEAR_UNPAINTED.
MAP_TAG_CODES = (
    ("CLEAR_UNPAINTED", "."),
    ("GRASS", "G"),
    ("CLEAR", "G"),
    ("ROUGH_GRASS", "g"),
    ("WATER", "W"),
    ("CLIFF", "C"),
    ("RAMP", "R"),
    ("SHORE", "S"),
    ("SAND", "s"),
    ("ROAD", "="),
    ("HEIGHT", "H"),
    ("BRIDGE", "B"),
    ("TUNNEL", "T"),
    ("WATERFALL", "F"),
    ("BLANK", "b"),
    ("PAVEMENT", "p"),
    ("CROPS", "c"),
    ("ICE", "i"),
    ("ROCK", "k"),
    ("UNKNOWN", "?"),
    ("OTHER", "#"),
)
_MAP_CODE_BY_TAG = dict(MAP_TAG_CODES)
MAP_OUTSIDE_TAG = "OUTSIDE"
#: HTML inlines a pre-rendered iso PNG; --map-scale does not affect it.
MAP_HTML_IMAGE_SCALE = 2

#: Pale backgrounds keep the dark cell text readable (light theme only).
MAP_TAG_COLORS = {
    "GRASS": "#d9f2d9",
    "CLEAR": "#d9f2d9",
    "CLEAR_UNPAINTED": "#e8ead8",
    "ROUGH_GRASS": "#e6f0c0",
    "WATER": "#cfe8ff",
    "WATERFALL": "#d6ecff",
    "CLIFF": "#ffd6d6",
    "RAMP": "#ffe0b3",
    "SHORE": "#d0f0f0",
    "SAND": "#f5e6c8",
    "ROAD": "#e0e0e0",
    "PAVEMENT": "#e0e0e0",
    "HEIGHT": "#f0d0e0",
    "BRIDGE": "#e6d9c0",
    "TUNNEL": "#dccfc0",
    "UNKNOWN": "#ffd6ff",
    "OTHER": "#eeeeee",
    "BLANK": "#f2f2f2",
    "CROPS": "#f0f0c8",
    "ICE": "#e4f7ff",
    "ROCK": "#e4dcdc",
}


def iter_iso_cells(mt: MapTerrain):
    """Yield ``(iso_x, iso_y, tile, z, tag)`` for every IsoMapPack5 record."""
    for record in mt.records:
        _terrain_set, tag = _tag_with_table(mt.terrain_table, record.tile)
        yield record.iso_x, record.iso_y, record.tile, record.z, tag


def _iso_grid(mt: MapTerrain):
    """Return ``(min_x, min_y, max_x, max_y, cells)`` in iso-record space."""
    cells = {}
    min_x = min_y = max_x = max_y = None
    for iso_x, iso_y, tile, z, tag in iter_iso_cells(mt):
        cells[(iso_x, iso_y)] = (tile, z, tag)
        if min_x is None:
            min_x = max_x = iso_x
            min_y = max_y = iso_y
        else:
            min_x = min(min_x, iso_x)
            max_x = max(max_x, iso_x)
            min_y = min(min_y, iso_y)
            max_y = max(max_y, iso_y)
    if not cells:
        raise CodecError("%s: no [IsoMapPack5] records to export" % mt.path)
    return min_x, min_y, max_x, max_y, cells


def _iso_cell_token(cell, token: str = "full") -> str:
    """CSV token for one iso grid position; ``None`` means OUTSIDE."""
    if cell is None:
        return "--" if token == "compact" else MAP_OUTSIDE_TAG
    _tile, z, tag = cell
    if token == "full":
        return "%s:%d" % (tag, z)
    return "%s%02d" % (_MAP_CODE_BY_TAG.get(tag, "?"), z)


def _iso_color(tag: str) -> str:
    return MAP_TAG_COLORS.get(tag, MAP_TAG_COLORS["UNKNOWN"])


def write_map_csv(path: str, mt: MapTerrain, token: str = "full") -> None:
    """Write the record grid as ``H_iso`` rows x ``W_iso`` tokens.

    One [IsoMapPack5] record is one cell, so a run of nine consecutive records
    stays nine columns.  There is no header/comment; the grid is deliberately
    import-hostile because ``import --table`` expects an x,y or rec table.
    """
    if token not in ("compact", "full"):
        raise CodecError("map token must be 'compact' or 'full', got %r"
                         % (token,))
    min_x, min_y, max_x, max_y, cells = _iso_grid(mt)
    rows = []
    for iso_y in range(min_y, max_y + 1):
        rows.append(",".join(_iso_cell_token(cells.get((iso_x, iso_y)), token)
                             for iso_x in range(min_x, max_x + 1)))
    _atomic_write_text(path, "\n".join(rows) + "\n", "utf-8")


def _iso_geometry(mt: MapTerrain, scale: int):
    """Return ``(hw, hh, back_to_front_diamonds, bounds)``."""
    hw, hh = 2 * scale, scale
    geometry = []
    min_x = min_y = max_x = max_y = None
    for iso_x, iso_y, _tile, z, tag in iter_iso_cells(mt):
        sx = (iso_x - iso_y) * hw
        sy = (iso_x + iso_y) * hh - z * hh
        geometry.append((iso_x + iso_y, iso_x, iso_y, z, tag, sx, sy))
        low_x, high_x = sx - hw, sx + hw
        low_y, high_y = sy - hh, sy + hh
        if min_x is None:
            min_x, max_x, min_y, max_y = low_x, high_x, low_y, high_y
        else:
            min_x = min(min_x, low_x)
            max_x = max(max_x, high_x)
            min_y = min(min_y, low_y)
            max_y = max(max_y, high_y)
    if not geometry:
        raise CodecError("%s: no [IsoMapPack5] records to export" % mt.path)
    geometry.sort(key=lambda item: (item[0], item[1]))
    return hw, hh, geometry, (min_x, min_y, max_x, max_y)


def _iso_render(mt: MapTerrain, scale: int):
    """Render the iso diamond image and return its geometry/placement."""
    Image, ImageDraw = _pillow_modules()
    scale = _map_scale_value(scale)
    hw, hh, geometry, bounds = _iso_geometry(mt, scale)
    min_x, min_y, max_x, max_y = bounds
    margin = 4
    left, top = min_x - margin, min_y - margin
    width = (max_x - min_x) + 2 * margin + 1
    height = (max_y - min_y) + 2 * margin + 1
    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    for _depth, _iso_x, _iso_y, _z, tag, sx, sy in geometry:
        color = _hex_rgb(_iso_color(tag))
        points = [
            (sx - left, sy - hh - top),
            (sx + hw - left, sy - top),
            (sx - left, sy + hh - top),
            (sx - hw - left, sy - top),
        ]
        draw.polygon(points, fill=color, outline=color)
    return image, hw, hh, geometry, bounds, left, top, width, height


_HTML_JS = """const DATA_B64="__DATA__";
const TAGS=__TAGS__;
const N=__N__, MIN_U=__MIN_U__, MIN_V=__MIN_V__, LEFT=__LEFT__, TOP=__TOP__, HW=__HW__, HH=__HH__, WIDTH=__WIDTH__, HEIGHT=__HEIGHT__;
const ISO_X0=__ISO_X0__, ISO_Y0=__ISO_Y0__, ISO_W=__ISO_W__, ISO_H=__ISO_H__, ZMAX=__ZMAX__;
const raw=atob(DATA_B64);
const data=new Uint8Array(raw.length);
for(let i=0;i<raw.length;i++) data[i]=raw.charCodeAt(i);
const hit=document.getElementById("hit");
const tip=document.getElementById("tip");
const GRID=new Int32Array(ISO_W*ISO_H);
GRID.fill(-1);
for(let i=0;i<N;i++){
  const o=i*6;
  const ix=data[o]|(data[o+1]<<8);
  const iy=data[o+2]|(data[o+3]<<8);
  GRID[(iy-ISO_Y0)*ISO_W+(ix-ISO_X0)]=i;
}
function findCell(px,py){
  const u=(px+LEFT)/HW;
  let best=-1, bestDist=Infinity;
  for(let z=0;z<=ZMAX;z++){
    const v=(py+TOP+z*HH)/HH;
    const x0=Math.round((u+v)/2);
    const y0=Math.round((v-u)/2);
    for(let dx=-1;dx<=1;dx++){
      for(let dy=-1;dy<=1;dy++){
        const x=x0+dx, y=y0+dy;
        if(x<ISO_X0||y<ISO_Y0||x>=ISO_X0+ISO_W||y>=ISO_Y0+ISO_H) continue;
        const i=GRID[(y-ISO_Y0)*ISO_W+(x-ISO_X0)];
        if(i<0) continue;
        const o=i*6;
        const ix=data[o]|(data[o+1]<<8);
        const iy=data[o+2]|(data[o+3]<<8);
        const iz=data[o+4];
        const cx=(ix-iy)*HW-LEFT;
        const cy=(ix+iy)*HH-iz*HH-TOP;
        const dist=Math.abs(px-cx)/HW+Math.abs(py-cy)/HH;
        if(dist<=1.05 && dist<bestDist){ bestDist=dist; best=i; }
      }
    }
  }
  return best;
}
let raf=0, pending=null, currentText="", currentCell=null, copyTimer=0, selectable=null;
function hide(){
  currentText=""; currentCell=null;
  if(copyTimer){ clearTimeout(copyTimer); copyTimer=0; }
  tip.textContent=""; tip.style.display="none";
}
function removeSelectable(){
  if(!selectable) return;
  const ta=selectable; selectable=null;
  document.removeEventListener("pointerdown", outsideSelect, true);
  if(ta.parentNode) ta.parentNode.removeChild(ta);
}
function outsideSelect(e){
  if(selectable && e.target!==selectable){ removeSelectable(); hide(); }
}
function selectableCopy(text){
  removeSelectable();
  const ta=document.createElement("textarea");
  ta.value=text;
  ta.setAttribute("readonly","");
  ta.style.position="fixed";
  ta.style.left="8px";
  ta.style.top="8px";
  ta.style.width="520px";
  ta.style.height="48px";
  ta.style.font="12px/1.4 Consolas,'Courier New',monospace";
  ta.style.zIndex="20";
  ta.style.background="#fff";
  ta.style.color="#000";
  ta.style.border="1px solid #888";
  ta.style.padding="4px";
  ta.style.boxShadow="0 2px 8px rgba(0,0,0,.3)";
  document.body.appendChild(ta);
  selectable=ta;
  ta.addEventListener("blur",function(){ if(selectable===ta){ removeSelectable(); hide(); } });
  document.addEventListener("pointerdown", outsideSelect, true);
  ta.focus();
  ta.select();
  ta.setSelectionRange(0, ta.value.length);
}
function show(x,y){
  const r=hit.getBoundingClientRect();
  const px=Math.floor((x-r.left)*hit.width/r.width);
  const py=Math.floor((y-r.top)*hit.height/r.height);
  if(px<0||py<0||px>=WIDTH||py>=HEIGHT){ hide(); return; }
  const i=findCell(px,py);
  if(i<0){ hide(); return; }
  const o=i*6;
  const ix=data[o]|(data[o+1]<<8);
  const iy=data[o+2]|(data[o+3]<<8);
  const z=data[o+4];
  const tag=TAGS[data[o+5]];
  const u=ix-iy, v=ix+iy;
  currentText="screen x="+(u-MIN_U)+" y="+(v-MIN_V)+" | iso x="+ix+" y="+iy+" | "+tag+" z="+z;
  currentCell={x:ix,y:iy,z:z,tag:tag};
  if(!copyTimer) tip.textContent=currentText+"  (click to copy)";
  tip.style.display="block";
  let tx=x+12, ty=y+12;
  if(tx+tip.offsetWidth>innerWidth) tx=x-tip.offsetWidth-12;
  if(ty+tip.offsetHeight>innerHeight) ty=y-tip.offsetHeight-12;
  tip.style.left=tx+"px"; tip.style.top=ty+"px";
}
function fallbackCopy(text){
  const ta=document.createElement("textarea");
  ta.value=text;
  ta.setAttribute("readonly","");
  ta.style.position="fixed";
  ta.style.left="-9999px";
  ta.style.top="0";
  document.body.appendChild(ta);
  ta.select();
  ta.setSelectionRange(0,ta.value.length);
  let ok=false;
  try{ ok=document.execCommand("copy"); }catch(e){ ok=false; }
  document.body.removeChild(ta);
  return ok;
}
function copyText(text, done){
  if(fallbackCopy(text)){ done(true); return; }
  if(navigator.clipboard && navigator.clipboard.writeText){
    let settled=false;
    const timer=setTimeout(function(){ if(!settled){ settled=true; done(false); } },300);
    try{
      navigator.clipboard.writeText(text).then(
        function(){ if(!settled){ settled=true; clearTimeout(timer); done(true); } },
        function(){ if(!settled){ settled=true; clearTimeout(timer); done(false); } });
      return;
    }catch(e){}
    if(!settled){ settled=true; clearTimeout(timer); done(false); }
    return;
  }
  done(false);
}
function showCopied(ok,text){
  if(copyTimer){ clearTimeout(copyTimer); copyTimer=0; }
  if(ok){
    removeSelectable();
    tip.textContent="已复制: "+text;
    tip.style.display="block";
    copyTimer=setTimeout(function(){ copyTimer=0; if(currentText){ tip.textContent=currentText+"  (click to copy)"; }else{ tip.style.display="none"; } },1200);
  }else{
    tip.textContent="复制失败，已选中，按 Ctrl+C";
    tip.style.display="block";
    selectableCopy(text);
  }
}
hit.addEventListener("pointermove",function(e){
  pending={x:e.clientX,y:e.clientY};
  if(raf) return;
  raf=requestAnimationFrame(function(){ raf=0; if(pending) show(pending.x,pending.y); });
});
hit.addEventListener("pointerleave",function(){ pending=null; hide(); });
hit.addEventListener("click",function(e){
  removeSelectable();
  show(e.clientX,e.clientY);
  if(!currentText) return;
  const text=currentText;
  copyText(text,function(ok){ showCopied(ok,text); });
});
"""

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"></head><body style="margin:0"><div id="wrap" style="position:relative;display:inline-block"><img alt="" width="__WIDTH__" height="__HEIGHT__" style="display:block" src="data:image/png;base64,__IMAGE__"><canvas id="hit" width="__WIDTH__" height="__HEIGHT__" style="position:absolute;left:0;top:0;width:100%;height:100%;cursor:copy"></canvas></div><div id="tip" style="position:fixed;display:none;pointer-events:none;background:rgba(0,0,0,.78);color:#fff;font:12px/1.4 Consolas,'Courier New',monospace;padding:4px 8px;border-radius:3px;white-space:nowrap;z-index:10"></div><script>
__JS__
</script></body></html>
"""


def _iso_html_data(mt: MapTerrain):
    """Return the base64 image, packed record data and JS constants for HTML."""
    image, hw, hh, geometry, _bounds, left, top, width, height = \
        _iso_render(mt, MAP_HTML_IMAGE_SCALE)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image_b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
    tags = []
    tag_index = {}
    raw = bytearray()
    min_u = min_v = None
    iso_x0 = iso_y0 = iso_x1 = iso_y1 = None
    zmax = 0
    for _depth, iso_x, iso_y, z, tag, _sx, _sy in geometry:
        index = tag_index.get(tag)
        if index is None:
            index = len(tags)
            tag_index[tag] = index
            tags.append(tag)
        raw.extend((iso_x & 255, (iso_x >> 8) & 255,
                    iso_y & 255, (iso_y >> 8) & 255,
                    z & 255, index & 255))
        iso_x0 = iso_x if iso_x0 is None else min(iso_x0, iso_x)
        iso_x1 = iso_x if iso_x1 is None else max(iso_x1, iso_x)
        iso_y0 = iso_y if iso_y0 is None else min(iso_y0, iso_y)
        iso_y1 = iso_y if iso_y1 is None else max(iso_y1, iso_y)
        zmax = max(zmax, z)
        u, v = iso_x - iso_y, iso_x + iso_y
        min_u = u if min_u is None else min(min_u, u)
        min_v = v if min_v is None else min(min_v, v)
    return {
        "image": image_b64,
        "data": base64.b64encode(bytes(raw)).decode("ascii"),
        "tags": tags,
        "n": len(geometry),
        "min_u": min_u,
        "min_v": min_v,
        "hw": hw,
        "hh": hh,
        "left": left,
        "top": top,
        "width": width,
        "height": height,
        "iso_x0": iso_x0,
        "iso_y0": iso_y0,
        "iso_w": iso_x1 - iso_x0 + 1,
        "iso_h": iso_y1 - iso_y0 + 1,
        "zmax": zmax,
    }


def write_map_html(path: str, mt: MapTerrain) -> None:
    """Write the whole record grid as a pre-rendered PNG + canvas hit layer."""
    payload = _iso_html_data(mt)
    js = _HTML_JS
    for name, value in (
            ("__DATA__", payload["data"]),
            ("__TAGS__", json.dumps(payload["tags"])),
            ("__N__", str(payload["n"])),
            ("__MIN_U__", str(payload["min_u"])),
            ("__MIN_V__", str(payload["min_v"])),
            ("__LEFT__", str(payload["left"])),
            ("__TOP__", str(payload["top"])),
            ("__HW__", str(payload["hw"])),
            ("__HH__", str(payload["hh"])),
            ("__WIDTH__", str(payload["width"])),
            ("__HEIGHT__", str(payload["height"])),
            ("__ISO_X0__", str(payload["iso_x0"])),
            ("__ISO_Y0__", str(payload["iso_y0"])),
            ("__ISO_W__", str(payload["iso_w"])),
            ("__ISO_H__", str(payload["iso_h"])),
            ("__ZMAX__", str(payload["zmax"]))):
        js = js.replace(name, value)
    text = _HTML_TEMPLATE
    for name, value in (
            ("__IMAGE__", payload["image"]),
            ("__WIDTH__", str(payload["width"])),
            ("__HEIGHT__", str(payload["height"])),
            ("__JS__", js)):
        text = text.replace(name, value)
    _atomic_write_text(path, text, "utf-8")


def _pillow_modules():
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise CodecError(
            "Pillow 不可导入（%s）；map PNG 需要 Pillow："
            "python -m pip install Pillow" % exc) from exc
    return Image, ImageDraw


def _hex_rgb(value: str):
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _map_scale_value(scale) -> int:
    try:
        scale = int(scale)
    except (TypeError, ValueError) as exc:
        raise CodecError("map scale must be a positive integer, got %r"
                         % (scale,)) from exc
    if scale < 1:
        raise CodecError("map scale must be a positive integer, got %d"
                         % scale)
    return scale


def _atomic_save_png(image, path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(directory, exist_ok=True)
        handle, temp_path = tempfile.mkstemp(prefix=".terrain_codec-",
                                             suffix=".png", dir=directory)
        os.close(handle)
    except OSError as exc:
        raise CodecError("%s: cannot create PNG target: %s"
                         % (path, exc)) from exc
    try:
        image.save(temp_path, format="PNG")
        os.replace(temp_path, path)
    except OSError as exc:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise CodecError("%s: cannot write PNG: %s" % (path, exc)) from exc


def write_map_png(path: str, mt: MapTerrain, scale: int = 6) -> None:
    """Rectangular PNG: one block per IsoMapPack5 record, white elsewhere."""
    Image, _draw = _pillow_modules()
    scale = _map_scale_value(scale)
    min_x, min_y, max_x, max_y, cells = _iso_grid(mt)
    width = max_x - min_x + 1
    height = max_y - min_y + 1
    pixels = [(255, 255, 255)] * (width * height)
    for (iso_x, iso_y), (_tile, _z, tag) in cells.items():
        pixels[(iso_y - min_y) * width + (iso_x - min_x)] = \
            _hex_rgb(_iso_color(tag))
    image = Image.new("RGB", (width, height))
    image.putdata(pixels)
    resample = getattr(Image, "Resampling", Image).NEAREST
    image = image.resize((width * scale, height * scale), resample)
    _atomic_save_png(image, path)


def write_map_iso_png(path: str, mt: MapTerrain, scale: int = 6) -> None:
    """Whole record grid in the engine projection: 2:1 diamonds, back-to-front.

    ``screen_x = (iso_x - iso_y) * hw`` and
    ``screen_y = (iso_x + iso_y) * hh - z * hh`` with ``hw = 2 * scale`` and
    ``hh = scale``; that is the in-game 2:1 diamond.  Records are sorted by
    ``(iso_x + iso_y, iso_x)`` so nearer diamonds paint over far ones.
    """
    image, _hw, _hh, _geometry, _bounds, _left, _top, _width, _height = \
        _iso_render(mt, scale)
    _atomic_save_png(image, path)


def _read_csv_rows(path: str):
    try:
        stream = open(path, "r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise CodecError("%s: cannot read table: %s" % (path, exc)) from exc
    rows = []
    with stream:
        reader = csv.reader(stream)
        for line_no, row in enumerate(reader, 1):
            if not row or all(not str(field).strip() for field in row):
                continue
            rows.append((line_no, row))
    return rows


def _header_index(header, path: str, line_no: int):
    index = {}
    for position, name in enumerate(header):
        key = str(name).strip().casefold()
        if key and key not in index:
            index[key] = position
    return index


def _int_field(row, index, name, where: str, required: bool = False,
               default=None):
    position = index.get(name)
    if position is None:
        if required:
            raise CodecError("%s: missing column %r" % (where, name))
        return default
    value = row[position] if position < len(row) else ""
    value = str(value).strip()
    if value == "":
        if required:
            raise CodecError("%s: column %r is empty" % (where, name))
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise CodecError("%s: column %r must be an integer, got %r"
                         % (where, name, value)) from exc


def _json_int(value, where: str, name: str, required: bool = False,
              default=None):
    if value is None or value == "":
        if required:
            raise CodecError("%s: %r is required" % (where, name))
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise CodecError("%s: %r must be an integer, got %r"
                         % (where, name, value)) from exc


def read_import_table(path: str, width: int, height: int):
    """Read a cell/record CSV or export JSON and return records sorted by rec."""
    suffix = os.path.splitext(path)[1].casefold()
    if suffix == ".json":
        return _read_import_json(path, width, height)
    try:
        with open(path, "rb") as stream:
            head = stream.read(4096).lstrip()
    except OSError as exc:
        raise CodecError("%s: cannot read table: %s" % (path, exc)) from exc
    if head[:1] in (b"{", b"["):
        return _read_import_json(path, width, height)
    return _read_import_csv(path, width, height)


def _read_import_csv(path: str, width: int, height: int):
    rows = _read_csv_rows(path)
    if not rows:
        raise CodecError("%s: empty table" % path)
    header_line, header = rows[0]
    normalized = [str(name).strip().casefold() for name in header]
    if not normalized or normalized[0] == "rec":
        return _read_record_csv(rows, width, height, path)
    if "x" not in normalized or "y" not in normalized:
        raise CodecError("%s:%d: table header needs x,y columns (cell grain) "
                         "or a leading rec column (record grain)"
                         % (path, header_line))
    index = _header_index(header, path, header_line)
    required = ["x", "y"]
    for name in required:
        if name not in index:
            raise CodecError("%s:%d: missing column %r"
                             % (path, header_line, name))
    if "rec" not in index and "pair_rec" not in index:
        raise CodecError(
            "%s:%d: cell table needs rec/pair_rec columns; a table with only "
            "x,y cannot restore any [IsoMapPack5] record"
            % (path, header_line))
    seen = {}
    records = []
    for line_no, row in rows[1:]:
        where = "%s:%d" % (path, line_no)
        x = _int_field(row, index, "x", where, required=True)
        y = _int_field(row, index, "y", where, required=True)
        if not (0 <= x < width and 0 <= y < height):
            raise CodecError("%s: cell (%d,%d) is outside %dx%d"
                             % (where, x, y, width, height))
        if (x, y) in seen:
            raise CodecError("%s: duplicate cell (%d,%d); first at line %d"
                             % (where, x, y, seen[(x, y)]))
        seen[(x, y)] = line_no
        for prefix, role in (("", "ground"), ("pair_", "pair")):
            rec = _int_field(row, index, prefix + "rec", where)
            if rec is None:
                continue
            values = [
                _int_field(row, index, prefix + "iso_x", where, True),
                _int_field(row, index, prefix + "iso_y", where, True),
                _int_field(row, index, prefix + "tile_num", where, True),
                _int_field(row, index, prefix + "sub_tile", where, True),
                _int_field(row, index, prefix + "z", where, True),
                _int_field(row, index, prefix + "legacy", where, True),
            ]
            ground_x, ground_y = _ground_iso(x, y, width)
            expected = (ground_x, ground_y) if role == "ground" \
                else (ground_x + 1, ground_y)
            if (values[0], values[1]) != expected:
                raise CodecError(
                    "%s: %s record of cell (%d,%d) must be iso (%d,%d), "
                    "got (%d,%d)"
                    % (where, role, x, y, expected[0], expected[1],
                       values[0], values[1]))
            records.append(IsoRecord(rec, values[0], values[1],
                                     values[2], values[3], values[4],
                                     values[5]))
    missing = [(x, y) for y in range(height) for x in range(width)
               if (x, y) not in seen]
    if missing:
        sample = ", ".join("(%d,%d)" % cell for cell in missing[:8])
        raise CodecError(
            "%s: table covers %d/%d display cells; missing %d cells "
            "(first: %s)" % (path, len(seen), width * height, len(missing),
                             sample))
    return _finish_records(records, width, height, path)


def _read_record_csv(rows, width: int, height: int, path: str):
    header_line, header = rows[0]
    index = _header_index(header, path, header_line)
    required = ["rec", "iso_x", "iso_y", "tile_num", "sub_tile", "z", "legacy"]
    for name in required:
        if name not in index:
            raise CodecError("%s:%d: missing column %r"
                             % (path, header_line, name))
    records = []
    for line_no, row in rows[1:]:
        where = "%s:%d" % (path, line_no)
        rec = _int_field(row, index, "rec", where, True)
        values = [_int_field(row, index, name, where, True)
                  for name in required[1:]]
        records.append(IsoRecord(rec, values[0], values[1], values[2],
                                 values[3], values[4], values[5]))
    return _finish_records(records, width, height, path)


def _finish_records(records, width: int, height: int, where: str):
    records.sort(key=lambda record: record.rec)
    _validate_records(records, width, height, where)
    return records


def _read_import_json(path: str, width: int, height: int):
    try:
        payload = json.loads(open(path, "rb").read().decode("utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CodecError("%s: cannot read JSON table: %s" % (path, exc)) from exc
    if isinstance(payload, dict):
        cells = payload.get("cells")
    elif isinstance(payload, list):
        cells = payload
    else:
        cells = None
    if not isinstance(cells, list):
        raise CodecError("%s: JSON table needs a 'cells' array" % path)
    seen = set()
    records = []
    for position, entry in enumerate(cells):
        where = "%s: cells[%d]" % (path, position)
        if not isinstance(entry, dict):
            raise CodecError("%s: cell entry must be an object" % where)
        x = _json_int(entry.get("x"), where, "x", True)
        y = _json_int(entry.get("y"), where, "y", True)
        if not (0 <= x < width and 0 <= y < height):
            raise CodecError("%s: cell (%d,%d) is outside %dx%d"
                             % (where, x, y, width, height))
        if (x, y) in seen:
            raise CodecError("%s: duplicate cell (%d,%d)" % (where, x, y))
        seen.add((x, y))
        ground_x, ground_y = _ground_iso(x, y, width)
        for key, expected in (("ground", (ground_x, ground_y)),
                              ("pair", (ground_x + 1, ground_y))):
            if key not in entry:
                raise CodecError("%s: missing %r key (use null for no record)"
                                 % (where, key))
            value = entry.get(key)
            if value is None:
                continue
            if not isinstance(value, dict):
                raise CodecError("%s: %r must be an object or null"
                                 % (where, key))
            rec = _json_int(value.get("rec"), where, key + ".rec", True)
            iso = value.get("iso")
            if not isinstance(iso, list) or len(iso) != 2:
                raise CodecError("%s: %s.iso must be [x, y]" % (where, key))
            iso_x = _json_int(iso[0], where, key + ".iso[0]", True)
            iso_y = _json_int(iso[1], where, key + ".iso[1]", True)
            if (iso_x, iso_y) != expected:
                raise CodecError(
                    "%s: %s record of cell (%d,%d) must be iso (%d,%d), "
                    "got (%d,%d)" % (where, key, x, y, expected[0], expected[1],
                                     iso_x, iso_y))
            tile = _json_int(value.get("tile"), where, key + ".tile", True)
            sub = _json_int(value.get("sub"), where, key + ".sub", True)
            z = _json_int(value.get("z"), where, key + ".z", True)
            legacy = _json_int(value.get("legacy"), where, key + ".legacy", True)
            records.append(IsoRecord(rec, iso_x, iso_y, tile, sub, z, legacy))
    missing = [(x, y) for y in range(height) for x in range(width)
               if (x, y) not in seen]
    if missing:
        sample = ", ".join("(%d,%d)" % cell for cell in missing[:8])
        raise CodecError("%s: table covers %d/%d display cells; missing %d "
                         "cells (first: %s)"
                         % (path, len(seen), width * height, len(missing),
                            sample))
    return _finish_records(records, width, height, path)


# ===========================================================================
# patch
# ===========================================================================
_PATCH_KEYS = ("tile_num", "sub_tile", "z", "legacy")


def _patch_scalar(value, where: str, name: str):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise CodecError("%s: %s must be an integer, got %r"
                         % (where, name, value)) from exc


def read_patch(path: str):
    suffix = os.path.splitext(path)[1].casefold()
    if suffix == ".json":
        return _read_patch_json(path)
    try:
        with open(path, "rb") as stream:
            head = stream.read(4096).lstrip()
    except OSError as exc:
        raise CodecError("%s: cannot read patch: %s" % (path, exc)) from exc
    if head[:1] in (b"{", b"["):
        return _read_patch_json(path)
    return _read_patch_csv(path)


def _read_patch_csv(path: str):
    rows = _read_csv_rows(path)
    if not rows:
        raise CodecError("%s: empty patch table" % path)
    header_line, header = rows[0]
    normalized = [str(name).strip().casefold() for name in header]
    if "x" in normalized and "y" in normalized:
        index = _header_index(header, path, header_line)
        data = rows[1:]
        mode = "header"
    else:
        index = {name: position for position, name in enumerate(
            ("x", "y", "tile_num", "sub_tile", "z", "legacy"))}
        data = rows
        mode = "positional"
    entries = []
    for line_no, row in data:
        where = "%s:%d" % (path, line_no)
        x = _int_field(row, index, "x", where, True)
        y = _int_field(row, index, "y", where, True)
        flat = {}
        for name in _PATCH_KEYS:
            value = _int_field(row, index, name, where)
            if value is not None:
                flat[name] = value
        if not flat:
            raise CodecError("%s: patch row has no tile_num/sub_tile/z/legacy"
                             % where)
        entries.append({"x": x, "y": y, "flat": flat, "where": where,
                        "mode": mode})
    return entries


_PATCH_ALIASES = {"tile_num": "tile", "sub_tile": "sub"}


def _patch_value(mapping, name: str):
    """Patch field lookup; export-cell JSON uses ``tile``/``sub``."""
    if name in mapping:
        return mapping[name]
    alias = _PATCH_ALIASES.get(name)
    if alias and alias in mapping:
        return mapping[alias]
    return None


def _read_patch_json(path: str):
    try:
        payload = json.loads(open(path, "rb").read().decode("utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CodecError("%s: cannot read JSON patch: %s" % (path, exc)) from exc
    if isinstance(payload, dict):
        entries = payload.get("cells")
    elif isinstance(payload, list):
        entries = payload
    else:
        entries = None
    if not isinstance(entries, list):
        raise CodecError("%s: JSON patch needs a 'cells' array" % path)
    result = []
    for position, entry in enumerate(entries):
        where = "%s: cells[%d]" % (path, position)
        if not isinstance(entry, dict):
            raise CodecError("%s: patch entry must be an object" % where)
        x = _json_int(entry.get("x"), where, "x", True)
        y = _json_int(entry.get("y"), where, "y", True)
        flat = {}
        for name in _PATCH_KEYS:
            value = _patch_scalar(_patch_value(entry, name), where, name)
            if value is not None:
                flat[name] = value
        nested = {}
        for layer in ("ground", "pair"):
            value = entry.get(layer)
            if value is None:
                continue
            if not isinstance(value, dict):
                raise CodecError("%s: %s must be an object" % (where, layer))
            fields = {}
            for name in _PATCH_KEYS:
                parsed = _patch_scalar(_patch_value(value, name), where,
                                       "%s.%s" % (layer, name))
                if parsed is not None:
                    fields[name] = parsed
            if fields:
                nested[layer] = fields
        if not flat and not nested:
            raise CodecError("%s: patch entry has no fields" % where)
        item = {"x": x, "y": y, "flat": flat, "where": where}
        item.update(nested)
        result.append(item)
    return result


def _patch_spec(entry, layer: str, where: str):
    flat = dict(entry.get("flat") or {})
    nested = entry.get(layer)
    if isinstance(nested, dict):
        merged = dict(flat)
        merged.update(nested)
        return merged
    return flat


def apply_patch(mt: MapTerrain, entries, layer: str = "both"):
    """Apply sparse patch entries in memory; return (changes, before_effective)."""
    if layer not in ("both", "ground", "pair"):
        raise CodecError("unknown layer %r" % (layer,))
    before = {}
    changes = {}
    for entry in entries:
        where = entry.get("where", "patch")
        x, y = entry["x"], entry["y"]
        if not (0 <= x < mt.width and 0 <= y < mt.height):
            raise CodecError("%s: cell (%d,%d) is outside %dx%d"
                             % (where, x, y, mt.width, mt.height))
        cell = mt.cells.get((x, y))
        if cell is None:
            raise CodecError("%s: cell (%d,%d) does not exist"
                             % (where, x, y))
        if _is_empty_cell(cell):
            raise CodecError(
                "%s: cell (%d,%d) has no IsoMapPack5 records; patch cannot "
                "create records" % (where, x, y))
        before.setdefault((x, y), (cell.effective_tile, cell.effective_z))
        applied = False
        layers = ("ground", "pair") if layer == "both" else (layer,)
        for layer_name in layers:
            record = getattr(cell, layer_name)
            if record is None:
                if layer == "both":
                    continue
                raise CodecError("%s: cell (%d,%d) has no %s record"
                                 % (where, x, y, layer_name))
            spec = _patch_spec(entry, layer_name, where)
            if not spec:
                continue
            applied = True
            old = (record.tile, record.sub, record.z, record.legacy)
            tile = spec.get("tile_num", old[0])
            sub = spec.get("sub_tile", old[1])
            z = spec.get("z", old[2])
            legacy = spec.get("legacy", old[3])
            if not (-(2 ** 31) <= tile < 2 ** 31):
                raise CodecError("%s: tile_num %d does not fit i32"
                                 % (where, tile))
            for name, value in (("sub_tile", sub), ("z", z), ("legacy", legacy)):
                if not (0 <= value <= 255):
                    raise CodecError("%s: %s must be 0..255, got %d"
                                     % (where, name, value))
            new = (tile, sub, z, legacy)
            if new == old:
                continue
            record.tile, record.sub, record.z, record.legacy = new
            key = (x, y, layer_name)
            if key in changes:
                changes[key]["new"] = new
            else:
                changes[key] = {
                    "x": x, "y": y, "sector_id": cell.sector_id,
                    "layer": layer_name, "rec": record.rec,
                    "iso_x": record.iso_x, "iso_y": record.iso_y,
                    "record": record, "old": old, "new": new,
                }
        if not applied:
            raise CodecError("%s: patch row for cell (%d,%d) has no fields "
                             "for layer %s" % (where, x, y, layer))
    _refresh(mt)
    return changes, before


def _diff_tuple(record):
    if record is None:
        return None
    return (record.tile, record.sub, record.z, record.legacy)


def _effective_from_records(records, width: int, height: int):
    """Per-cell ``(tile, z)`` from a raw record list, without changing the map."""
    grid = {}
    for record in records:
        x, y = _cell_of_iso(record.iso_x, record.iso_y, width)
        if not (0 <= x < width and 0 <= y < height):
            continue
        role = "ground" if record.iso_x == x + y + 1 else "pair"
        grid.setdefault((x, y), {})[role] = record
    effective = {}
    for cell, roles in grid.items():
        ground = roles.get("ground")
        pair = roles.get("pair")
        chosen = pair if pair is not None and pair.tile != TILE_NONE \
            else (ground if ground is not None else pair)
        effective[cell] = (chosen.tile, chosen.z)
    return effective


def diff_records(mt: MapTerrain, new_records):
    """Compare source and imported records by ``rec`` (iso is validated on read)."""
    old_by = {record.rec: record for record in mt.records}
    new_by = {record.rec: record for record in new_records}
    changes = {}
    for rec in sorted(set(old_by) | set(new_by)):
        old = old_by.get(rec)
        new = new_by.get(rec)
        if old is not None and new is not None and \
                (old.iso_x, old.iso_y, old.tile, old.sub, old.z, old.legacy) \
                == (new.iso_x, new.iso_y, new.tile, new.sub, new.z, new.legacy):
            continue
        reference = new if new is not None else old
        x, y = _cell_of_iso(reference.iso_x, reference.iso_y, mt.width)
        role = "ground" if reference.iso_x == x + y + 1 else "pair"
        changes[rec] = {
            "x": x, "y": y, "sector_id": _sector_id(x, y, mt.sector_size),
            "layer": role, "rec": rec,
            "iso_x": reference.iso_x, "iso_y": reference.iso_y,
            "old": _diff_tuple(old), "new": _diff_tuple(new),
        }
    return changes


def _print_changes(mt: MapTerrain, changes, before, after) -> None:
    """Print the per-cell change summary; ``after`` is a cell -> (tile,z) map."""
    changes_by_cell = {}
    for change in changes.values():
        changes_by_cell.setdefault((change["x"], change["y"]), []).append(change)
    changed_cells = sorted(changes_by_cell)
    print("changed cells=%d, changed records=%d"
          % (len(changed_cells), len(changes)))
    for index, (x, y) in enumerate(changed_cells):
        cell = mt.cells.get((x, y))
        sector = cell.sector_id if cell is not None else \
            _sector_id(x, y, mt.sector_size)
        old = before.get((x, y))
        new = after.get((x, y))
        if old == new:
            # A layer-only or field change can leave the effective pair alone.
            first = sorted(changes_by_cell[(x, y)],
                           key=lambda change: change["layer"])[0]
            old = (first["old"][0], first["old"][2]) \
                if first["old"] is not None else None
            new = (first["new"][0], first["new"][2]) \
                if first["new"] is not None else None
        old_tile, old_z = old if old is not None else (None, None)
        new_tile, new_z = new if new is not None else (None, None)
        line = ("%d,%d,%s z: %s->%s tile: %s->%s"
                % (x, y, sector,
                   "-" if old_z is None else old_z,
                   "-" if new_z is None else new_z,
                   "-" if old_tile is None else old_tile,
                   "-" if new_tile is None else new_tile))
        if index < 100:
            print(line)
    if len(changed_cells) > 100:
        print("... (%d more diff lines)" % (len(changed_cells) - 100))


def _write_diff_csv(path: str, changes) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(DIFF_HEADER)
    for change in sorted(changes.values(),
                         key=lambda item: (item["x"], item["y"], item["rec"])):
        old, new = change["old"], change["new"]

        def field(tuple_value, position):
            return "" if tuple_value is None else tuple_value[position]

        writer.writerow([change["x"], change["y"], change["sector_id"],
                         change["layer"], change["rec"],
                         change["iso_x"], change["iso_y"],
                         field(old, 0), field(new, 0),
                         field(old, 1), field(new, 1),
                         field(old, 2), field(new, 2),
                         field(old, 3), field(new, 3)])
    _atomic_write_text(path, buffer.getvalue(), "utf-8")


# ===========================================================================
# CLI helpers
# ===========================================================================
def _print_check(name: str, status: str, detail: str) -> None:
    print("%-4s %-22s %s" % (status, name, detail))


def _record_text(record: IsoRecord) -> str:
    if record is None:
        return "<none>"
    return ("rec=%d iso=(%d,%d) tile=%d sub=%d z=%d legacy=%d"
            % (record.rec, record.iso_x, record.iso_y, record.tile,
               record.sub, record.z, record.legacy))


def _cell_payload(cell: MapCell):
    return {
        "x": cell.x, "y": cell.y, "sector_id": cell.sector_id,
        "ground": _record_dict(cell.ground),
        "pair": _record_dict(cell.pair),
        "effective": {"tile": cell.effective_tile, "sub": cell.effective_sub,
                      "z": cell.effective_z},
        "terrain_set": cell.terrain_set, "terrain_tag": cell.terrain_tag,
        "passable_hint": cell.passable_hint,
    }


def _record_at_iso(mt: MapTerrain, iso_x: int, iso_y: int):
    for record in mt.records:
        if record.iso_x == iso_x and record.iso_y == iso_y:
            return record
    return None


def _lookup_json(payload):
    print(json.dumps({"schema": SCHEMA, "lookup": payload},
                     ensure_ascii=False, indent=2))


# ===========================================================================
# subcommands
# ===========================================================================
def _map_sibling(out: str, suffix: str) -> str:
    """``<stem>.map.csv`` -> ``<stem>.map<suffix>`` (or replace a non-.csv ext)."""
    base = out[:-4] if out.casefold().endswith(".csv") \
        else os.path.splitext(out)[0]
    return base + suffix


def _check_targets(src: str, targets, force: bool) -> None:
    """Check every target before the first write, and reject path collisions."""
    seen = {}
    for label, path in targets:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            raise CodecError("output paths collide: %s and %s both -> %s"
                             % (seen[key], label, path))
        seen[key] = label
    for _label, path in targets:
        _check_target(src, path, force)


def cmd_export(args) -> int:
    layout = getattr(args, "layout", "table")
    map_token = getattr(args, "map_token", None)
    map_html = getattr(args, "map_html", None)
    no_html = getattr(args, "no_html", False)
    map_png = getattr(args, "map_png", None)
    map_iso = getattr(args, "map_iso", None)
    no_png = getattr(args, "no_png", False)
    map_scale = getattr(args, "map_scale", None)
    map_only = {
        "--map-token": map_token is not None,
        "--map-html": map_html is not None,
        "--no-html": no_html,
        "--map-scale": map_scale is not None,
        "--map-png": map_png is not None,
        "--map-iso": map_iso is not None,
        "--no-png": no_png,
    }
    if layout == "map":
        if args.grain == "record":
            raise CodecError("--layout map does not support --grain record")
        if map_html is not None and no_html:
            raise CodecError("--map-html and --no-html are mutually exclusive")
        if no_png and (map_png is not None or map_iso is not None):
            raise CodecError("--map-png/--map-iso and --no-png are mutually "
                             "exclusive")
        if map_scale is not None and map_scale < 1:
            raise CodecError("--map-scale must be a positive integer, got %d"
                             % map_scale)
    else:
        used = [name for name, present in map_only.items() if present]
        if used:
            raise CodecError("%s require(s) --layout map" % "/".join(used))
    mt = load_terrain(args.src, theater_ini=args.theater_ini,
                      sector_size=args.sector_size)
    stem = os.path.splitext(os.path.basename(args.src))[0]
    if layout == "map":
        # --out is the CSV target only; the other three derive from its stem.
        out = _out_path(args.src, args.out, "%s.map.csv" % stem)
        token = map_token or "full"
        scale = map_scale if map_scale is not None else 6
        json_out = args.json_out
        targets = [("CSV", out)]
        html_path = None
        if not no_html:
            html_path = map_html or _map_sibling(out, ".html")
            targets.append(("HTML", html_path))
        png_path = iso_path = None
        if not no_png:
            png_path = map_png or _map_sibling(out, ".png")
            iso_path = map_iso or _map_sibling(out, ".iso.png")
            targets.append(("rect PNG", png_path))
            targets.append(("iso PNG", iso_path))
        if json_out:
            targets.append(("JSON", json_out))
        _check_targets(args.src, targets, args.force)
        write_map_csv(out, mt, token)
        print("export: map CSV -> %s" % out)
        if html_path:
            write_map_html(html_path, mt)
            print("export: map HTML -> %s" % html_path)
        if png_path:
            write_map_png(png_path, mt, scale)
            print("export: map PNG (rect) -> %s" % png_path)
        if iso_path:
            write_map_iso_png(iso_path, mt, scale)
            print("export: map PNG (iso) -> %s" % iso_path)
        if json_out:
            write_table_json(json_out, mt)
            print("export: JSON -> %s" % json_out)
        return EXIT_OK

    # --layout table: the original cell/record CSV behavior, untouched.
    default_name = ("%s.records.csv" % stem) if args.grain == "record" \
        else ("%s.cells.csv" % stem)
    json_out = None
    out = _out_path(args.src, args.out, default_name)
    if args.out and out.casefold().endswith(".json"):
        json_out, out = out, None
    if out:
        _check_target(args.src, out, args.force)
        if args.grain == "record":
            write_records_csv(out, mt)
        else:
            write_cells_csv(out, mt)
        print("export: %d cells, %d records -> %s"
              % (len(mt.cells), len(mt.records), out))
    if args.json_out:
        _check_target(args.src, args.json_out, args.force)
        write_table_json(args.json_out, mt)
        print("export: JSON -> %s" % args.json_out)
    if json_out:
        _check_target(args.src, json_out, args.force)
        write_table_json(json_out, mt)
        print("export: JSON -> %s" % json_out)
    return EXIT_OK


def cmd_import(args) -> int:
    mt = load_terrain(args.src, theater_ini=args.theater_ini)
    records = read_import_table(args.table, mt.width, mt.height)
    style = mt.style if args.style == "auto" else args.style
    newline = mt.newline if args.newline == "auto" else _newline_value(args.newline)
    changes = diff_records(mt, records)
    if not changes and args.style == "auto" and args.newline == "auto":
        # No-op import: copying the source text keeps every byte (including the
        # original base64 line wrapping).  Re-encoding an equivalent fa2 stream
        # can legitimately differ byte-wise, which would look like data loss.
        new_text = mt.text
    else:
        new_text = _replace_iso_body(mt.text, records, newline, style)
    _assert_writable(mt.text, new_text, records, mt.width, mt.height)

    before = {(x, y): (cell.effective_tile, cell.effective_z)
              for (x, y), cell in mt.cells.items()}
    after = _effective_from_records(records, mt.width, mt.height)
    _print_changes(mt, changes, before, after)
    print("non-terrain bytes: identical")
    print("[Digest] 未同步（既有行为）")

    default_name = "%s.import.yrm" % os.path.splitext(
        os.path.basename(args.src))[0]
    out = _out_path(args.src, args.out, default_name)
    diff_path = out + ".diff.csv"
    _check_target(args.src, out, args.force)
    if os.path.exists(diff_path) and not args.force:
        raise CodecError("target exists: %s (use --force to overwrite)"
                         % diff_path, EXIT_OVERWRITE)
    _write_diff_csv(diff_path, changes)
    _atomic_write_text(out, new_text, "latin-1")
    print("import: %d records, style=%s, newline=%s -> %s"
          % (len(records), style, _newline_name(newline), out))
    print("sha256: %s" % _sha256(out))
    print("diff.csv: %s (%d rows)" % (diff_path, len(changes)))
    return EXIT_OK


def cmd_patch(args) -> int:
    mt = load_terrain(args.src, theater_ini=args.theater_ini,
                      sector_size=args.sector_size)
    entries = read_patch(args.patch)
    changes, before = apply_patch(mt, entries, args.layer)
    new_text = _replace_iso_body(mt.text, mt.records, mt.newline, mt.style) \
        if changes else mt.text
    _assert_writable(mt.text, new_text, mt.records, mt.width, mt.height)
    changes_by_cell = {}
    for change in changes.values():
        changes_by_cell.setdefault((change["x"], change["y"]), []).append(change)
    changed_cells = sorted(changes_by_cell)
    print("changed cells=%d, changed records=%d"
          % (len(changed_cells), len(changes)))
    for index, (x, y) in enumerate(changed_cells):
        cell = mt.cells[(x, y)]
        old = before[(x, y)]
        new = (cell.effective_tile, cell.effective_z)
        if old == new:
            # A layer-only change can leave the effective pair untouched
            # (e.g. --layer ground under a non-65535 pair); show that record.
            cell_changes = sorted(changes_by_cell[(x, y)],
                                  key=lambda change: change["layer"])
            if cell_changes:
                change = cell_changes[0]
                old = (change["old"][0], change["old"][2])
                new = (change["new"][0], change["new"][2])
        line = ("%d,%d,%s z: %d->%d tile: %d->%d"
                % (x, y, cell.sector_id, old[1], new[1], old[0], new[0]))
        if index < 100:
            print(line)
    if len(changed_cells) > 100:
        print("... (%d more diff lines)" % (len(changed_cells) - 100))
    print("non-terrain bytes: identical")
    print("[Digest] 未同步（既有行为）")
    default_name = "%s.patched.yrm" % os.path.splitext(
        os.path.basename(args.src))[0]
    out = _out_path(args.src, args.out, default_name)
    diff_path = out + ".diff.csv"
    if os.path.normcase(os.path.abspath(out)) == \
            os.path.normcase(os.path.abspath(args.src)):
        raise CodecError("refusing to overwrite the source map: %s" % out,
                         EXIT_OVERWRITE)
    if args.dry_run:
        print("dry-run: no files written (target would be %s)" % out)
        return EXIT_OK
    _check_target(args.src, out, args.force)
    if os.path.exists(diff_path) and not args.force:
        raise CodecError("target exists: %s (use --force to overwrite)"
                         % diff_path, EXIT_OVERWRITE)
    _write_diff_csv(diff_path, changes)
    _atomic_write_text(out, new_text, "latin-1")
    print("sha256 src: %s" % _sha256(args.src))
    print("sha256 out: %s" % _sha256(out))
    print("diff.csv: %s (%d rows)" % (diff_path, len(changes)))
    return EXIT_OK


def cmd_lookup(args) -> int:
    mt = load_terrain(args.src, theater_ini=args.theater_ini,
                      sector_size=args.sector_size)
    if args.cell:
        try:
            x_text, y_text = args.cell.split(",")
            x, y = int(x_text), int(y_text)
        except ValueError as exc:
            raise CodecError("--cell must be X,Y") from exc
        if not (0 <= x < mt.width and 0 <= y < mt.height):
            raise CodecError("cell (%d,%d) is outside %dx%d"
                             % (x, y, mt.width, mt.height))
        cell = mt.cells[(x, y)]
        payload = {"cell": _cell_payload(cell),
                   "neighbors": [_cell_payload(other) for other in
                                 _neighbors_radius(mt, cell, args.radius)]}
        if args.json:
            _lookup_json(payload)
            return EXIT_OK
        print("cell: %d,%d sector: %s" % (x, y, cell.sector_id))
        print("effective: tile=%d sub=%d z=%d"
              % (cell.effective_tile, cell.effective_sub, cell.effective_z))
        print("ground: %s" % _record_text(cell.ground))
        print("pair:   %s" % _record_text(cell.pair))
        print("terrain: set=%s tag=%s passable=%s"
              % (cell.terrain_set, cell.terrain_tag, cell.passable_hint))
        print("neighbors (radius %d):" % args.radius)
        for other in _neighbors_radius(mt, cell, args.radius):
            print("  %d,%d sector=%s tile=%d z=%d tag=%s passable=%s"
                  % (other.x, other.y, other.sector_id,
                     other.effective_tile, other.effective_z,
                     other.terrain_tag, other.passable_hint))
        return EXIT_OK

    if args.sector:
        x0, y0, x1, y1 = sector_bounds(mt, args.sector)
        tag_counts = {}
        passable_counts = {}
        z_counts = {}
        empty = 0
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                cell = mt.cells[(x, y)]
                if _is_empty_cell(cell):
                    empty += 1
                tag_counts[cell.terrain_tag] = tag_counts.get(
                    cell.terrain_tag, 0) + 1
                passable_counts[cell.passable_hint] = passable_counts.get(
                    cell.passable_hint, 0) + 1
                z_counts[cell.effective_z] = z_counts.get(
                    cell.effective_z, 0) + 1
        payload = {
            "sector": args.sector.upper(),
            "bounds": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
            "cells": (x1 - x0 + 1) * (y1 - y0 + 1),
            "empty_cells": empty,
            "tags": dict(sorted(tag_counts.items())),
            "passable": dict(sorted(passable_counts.items())),
            "z": dict(sorted(z_counts.items())),
        }
        if args.json:
            _lookup_json(payload)
            return EXIT_OK
        print("sector: %s" % args.sector.upper())
        print("bounds: x=%d..%d y=%d..%d (%dx%d)"
              % (x0, x1, y0, y1, x1 - x0 + 1, y1 - y0 + 1))
        print("cells: %d, empty: %d" % (payload["cells"], empty))
        print("tags: %s" % dict(sorted(tag_counts.items())))
        print("passable: %s" % dict(sorted(passable_counts.items())))
        print("z histogram: %s" % dict(sorted(z_counts.items())))
        return EXIT_OK

    if args.iso:
        try:
            iso_x_text, iso_y_text = args.iso.split(",")
            iso_x, iso_y = int(iso_x_text), int(iso_y_text)
        except ValueError as exc:
            raise CodecError("--iso must be X,Y") from exc
        x, y = _cell_of_iso(iso_x, iso_y, mt.width)
        record = _record_at_iso(mt, iso_x, iso_y)
        payload = {
            "iso": [iso_x, iso_y],
            "cell": [x, y],
            "sector_id": _sector_id(x, y, mt.sector_size) if 0 <= x < mt.width
            and 0 <= y < mt.height else None,
            "inside": 0 <= x < mt.width and 0 <= y < mt.height,
            "record": _record_dict(record),
        }
        if args.json:
            _lookup_json(payload)
            return EXIT_OK
        print("iso: %d,%d" % (iso_x, iso_y))
        print("display: %d,%d" % (x, y))
        print("sector: %s" % (payload["sector_id"] or "<outside>"))
        print("record: %s" % _record_text(record))
        return EXIT_OK

    if args.packed is not None:
        if args.packed < 0:
            raise CodecError("--packed must be >= 0, got %d" % args.packed)
        iso_x, iso_y = vm.unpack_cell(args.packed)
        x, y = _cell_of_iso(iso_x, iso_y, mt.width)
        record = _record_at_iso(mt, iso_x, iso_y)
        payload = {
            "packed": args.packed, "iso": [iso_x, iso_y],
            "cell": [x, y],
            "sector_id": _sector_id(x, y, mt.sector_size) if 0 <= x < mt.width
            and 0 <= y < mt.height else None,
            "inside": 0 <= x < mt.width and 0 <= y < mt.height,
            "record": _record_dict(record),
        }
        if args.json:
            _lookup_json(payload)
            return EXIT_OK
        print("packed: %d" % args.packed)
        print("iso: %d,%d" % (iso_x, iso_y))
        print("display: %d,%d" % (x, y))
        print("sector: %s" % (payload["sector_id"] or "<outside>"))
        print("record: %s" % _record_text(record))
        return EXIT_OK

    raise CodecError("lookup needs one of --cell, --sector, --iso, --packed")


def _neighbors_radius(mt: MapTerrain, cell: MapCell, radius: int):
    result = []
    radius = max(1, int(radius))
    for y in range(cell.y - radius, cell.y + radius + 1):
        for x in range(cell.x - radius, cell.x + radius + 1):
            if (x, y) == (cell.x, cell.y):
                continue
            other = mt.cells.get((x, y))
            if other is not None:
                result.append(other)
    return result


def cmd_render(args) -> int:
    mt = load_terrain(args.src, theater_ini=args.theater_ini,
                      sector_size=args.sector_size)
    if args.center:
        try:
            cx_text, cy_text = args.center.split(",")
            cx, cy = int(cx_text), int(cy_text)
        except ValueError as exc:
            raise CodecError("--center must be X,Y") from exc
        radius = max(0, args.radius if args.radius is not None else 16)
        x0, y0 = max(0, cx - radius), max(0, cy - radius)
        x1 = min(mt.width - 1, cx + radius)
        y1 = min(mt.height - 1, cy + radius)
    elif args.sector:
        x0, y0, x1, y1 = sector_bounds(mt, args.sector)
    elif args.bbox:
        try:
            parts = [int(part) for part in args.bbox.split(",")]
        except ValueError as exc:
            raise CodecError("--bbox must be x0,y0,x1,y1") from exc
        if len(parts) != 4:
            raise CodecError("--bbox must be x0,y0,x1,y1")
        x0, y0, x1, y1 = parts
    else:
        x0, y0, x1, y1 = 0, 0, mt.width - 1, mt.height - 1
    x0 = max(0, min(x0, mt.width - 1))
    y0 = max(0, min(y0, mt.height - 1))
    x1 = max(0, min(x1, mt.width - 1))
    y1 = max(0, min(y1, mt.height - 1))
    if x0 > x1 or y0 > y1:
        raise CodecError("empty render region %d,%d..%d,%d"
                         % (x0, y0, x1, y1))
    default_name = "%s.png" % os.path.splitext(
        os.path.basename(args.src))[0]
    out = _out_path(args.src, args.out, default_name)
    _check_target(args.src, out, args.force)
    try:
        import terrain_render
    except ImportError as exc:
        raise CodecError(
            "terrain_render 模块不可导入（%s）；render 只调用 "
            "terrain_render.render_png，本工具不自行实现渲染" % exc) from exc
    title = args.title or ("%s %d,%d..%d,%d"
                           % (os.path.splitext(os.path.basename(args.src))[0],
                              x0, y0, x1, y1))
    try:
        result = terrain_render.render_png(
            mt, out, x0=x0, y0=y0, x1=x1, y1=y1, view=args.view,
            scale=args.scale, title=title,
            sector_size=args.sector_size, tick_step=args.tick_step,
            max_edge=args.max_edge)
    except (RuntimeError, ImportError, ValueError) as exc:
        message = str(exc)
        if "Pillow" in message or "PIL" in message:
            message += "；python -m pip install Pillow"
        raise CodecError("render failed: %s" % message) from exc
    info = getattr(terrain_render, "LAST_RENDER_INFO", {}) or {}
    print("render: %s" % (result or out))
    if info.get("scale"):
        print("render: view=%s scale=%s size=%s"
              % (args.view, info.get("scale"), info.get("size")))
    return EXIT_OK


def cmd_verify(args) -> int:
    checks = []

    def add(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    try:
        mt = load_terrain(args.src, theater_ini=args.theater_ini,
                          sector_size=args.sector_size)
    except CodecError as exc:
        add("load", "FAIL", str(exc))
        return _finish_verify(args, checks, None)

    expected = mt.height * (2 * mt.width - 1)
    covered, total = _coverage(mt)
    add("records", "OK" if len(mt.records) == expected else "WARN",
        "%d/%d" % (len(mt.records), expected))
    add("cells", "OK" if len(mt.cells) == total else "FAIL",
        "%d/%d" % (len(mt.cells), total))
    add("coverage", "OK" if covered == total else "WARN",
        "%d/%d cells covered" % (covered, total))
    try:
        _validate_records(mt.records, mt.width, mt.height, args.src)
        add("record-integrity", "OK",
            "rec 0..%d, unique iso, ground/pair relations" % (len(mt.records) - 1)
            if mt.records else "no records")
    except CodecError as exc:
        add("record-integrity", "FAIL", str(exc))
    z_bad = [record.rec for record in mt.records if not 0 <= record.z <= 255]
    add("z-range", "OK" if not z_bad else "FAIL",
        "0..255" if not z_bad else "bad records: %s" % z_bad[:8])
    tile_bad = [record.rec for record in mt.records
                if not -(2 ** 31) <= record.tile < 2 ** 31]
    add("tile-i32", "OK" if not tile_bad else "FAIL",
        "i32" if not tile_bad else "bad records: %s" % tile_bad[:8])
    if mt.warnings:
        add("warnings", "WARN", "; ".join(mt.warnings))

    if args.roundtrip:
        out_dir = args.out or _default_dir(args.src)
        os.makedirs(out_dir, exist_ok=True)
        # Keep the source extension: two maps can share a stem across the
        # .yrm / .mpr / .map extensions and would otherwise overwrite the same
        # roundtrip artifact.
        base = os.path.basename(args.src)
        out_path = os.path.join(out_dir, "%s.roundtrip.yrm" % base)
        try:
            new_text = _replace_iso_body(mt.text, mt.records, mt.newline,
                                         mt.style)
            _assert_writable(mt.text, new_text, mt.records,
                             mt.width, mt.height)
            _atomic_write_text(out_path, new_text, "latin-1")
            add("roundtrip-write", "OK", out_path)
        except CodecError as exc:
            add("roundtrip-write", "FAIL", str(exc))
            new_text = None
        if new_text is not None:
            try:
                roundtrip_text = vm.read_text(out_path)
                source_decoded = vm.decode_terrain(mt.text)
                roundtrip_decoded = vm.decode_terrain(roundtrip_text)
                same = roundtrip_decoded == source_decoded
                add("roundtrip-records", "OK" if same else "FAIL",
                    "%d records, order+6 fields %s"
                    % (len(roundtrip_decoded), "equal"
                       if same else "differ"))
                source_span = vm.section_span(mt.text, "IsoMapPack5")
                round_span = vm.section_span(roundtrip_text, "IsoMapPack5")
                outside_same = (
                    mt.text[:source_span[0]] + mt.text[source_span[1]:]
                    == roundtrip_text[:round_span[0]]
                    + roundtrip_text[round_span[1]:])
                add("roundtrip-outside", "OK" if outside_same else "FAIL",
                    "bytes outside [IsoMapPack5] %s"
                    % ("identical" if outside_same else "differ"))
            except CodecError as exc:
                add("roundtrip-records", "FAIL", str(exc))
    if args.strict:
        for check in checks:
            if check["name"] == "coverage" and check["status"] == "WARN":
                check["status"] = "FAIL"
                check["detail"] += " (--strict)"
    return _finish_verify(args, checks, mt)


def _finish_verify(args, checks, mt) -> int:
    failed = any(check["status"] == "FAIL" for check in checks)
    covered, total = (_coverage(mt) if mt is not None else (0, 0))
    if args.json:
        payload = {
            "schema": SCHEMA, "ok": not failed, "strict": bool(args.strict),
            "checks": checks,
            "coverage": {"covered": covered, "total": total,
                         "records": len(mt.records) if mt is not None else 0,
                         "expected_records": (mt.height * (2 * mt.width - 1)
                                              if mt is not None else 0)},
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for check in checks:
            _print_check(check["name"], check["status"], check["detail"])
        if mt is not None:
            print("coverage: %d/%d cells, %d/%d records"
                  % (covered, total, len(mt.records),
                     mt.height * (2 * mt.width - 1)))
        print("FAIL" if failed else "PASS")
    return EXIT_VERIFY if failed else EXIT_OK


def cmd_info(args) -> int:
    mt = load_terrain(args.src, theater_ini=args.theater_ini,
                      sector_size=args.sector_size)
    covered, total = _coverage(mt)
    tags = {}
    for cell in mt.cells.values():
        tags[cell.terrain_tag] = tags.get(cell.terrain_tag, 0) + 1
    payload = {
        "schema": SCHEMA,
        "path": mt.path,
        "width": mt.width, "height": mt.height,
        "local_size": list(mt.local_size),
        "theater": mt.theater, "terrain_style": mt.style,
        "newline": _newline_name(mt.newline),
        "sector_size": mt.sector_size,
        "records": len(mt.records),
        "expected_records": mt.height * (2 * mt.width - 1),
        "cells": len(mt.cells), "covered_cells": covered,
        "tags": dict(sorted(tags.items())),
        "warnings": mt.warnings,
        "sha256": _sha256(args.src),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK
    print("path: %s" % mt.path)
    print("size: %dx%d" % (mt.width, mt.height))
    print("local_size: %s" % (",".join(str(value) for value in mt.local_size)))
    print("theater: %s" % mt.theater)
    print("terrain_style: %s" % mt.style)
    print("newline: %s" % _newline_name(mt.newline))
    print("sector_size: %d" % mt.sector_size)
    print("records: %d/%d" % (len(mt.records),
                              mt.height * (2 * mt.width - 1)))
    print("cells: %d/%d (covered %d)" % (len(mt.cells), total, covered))
    print("tags: %s" % dict(sorted(tags.items())))
    for warning in mt.warnings:
        print("warning: %s" % warning)
    print("sha256: %s" % payload["sha256"])
    return EXIT_OK


# ===========================================================================
# argument parsing
# ===========================================================================
def _add_theater_ini(parser) -> None:
    parser.add_argument("--theater-ini",
                        help="parse [TileSetNNNN] ranges from a theater INI")


def _add_sector_size(parser) -> None:
    parser.add_argument("--sector-size", type=int, default=DEFAULT_SECTOR_SIZE,
                        help="sector edge in display cells (1..256, default 16)")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Terrain codec/patcher/query/verifier for YR .yrm/.map/.mpr "
                    "IsoMapPack5 (SPEC map_codec/v1).")
    sub = parser.add_subparsers(dest="command", required=True)

    export = sub.add_parser("export",
                            help="export display cells, records, or the whole map")
    export.add_argument("--src", required=True)
    export.add_argument("--out",
                        help="map layout: CSV path only (default <stem>.map.csv)")
    export.add_argument("--json", dest="json_out")
    export.add_argument("--grain", choices=("cell", "record"), default="cell")
    export.add_argument("--layout", choices=("table", "map"), default="table",
                        help="table = existing cell/record CSV (default); "
                             "map = whole-map CSV/HTML/PNG")
    export.add_argument("--map-token", choices=("compact", "full"),
                        default=None,
                        help="map layout CSV token: full TAG:z (default) or "
                             "compact W00")
    export.add_argument("--map-scale", type=int, default=None,
                        help="map layout PNG pixels per cell (default 6)")
    export.add_argument("--map-html", metavar="FILE", default=None,
                        help="map layout: HTML path (default <csv>.html)")
    export.add_argument("--map-png", metavar="FILE", default=None,
                        help="map layout: rectangular PNG (default <csv>.png)")
    export.add_argument("--map-iso", metavar="FILE", default=None,
                        help="map layout: iso PNG (default <csv>.iso.png)")
    export.add_argument("--no-html", action="store_true",
                        help="map layout: skip HTML")
    export.add_argument("--no-png", action="store_true",
                        help="map layout: skip both PNGs")
    _add_theater_ini(export)
    _add_sector_size(export)
    export.add_argument("--force", action="store_true")
    export.set_defaults(func=cmd_export)

    imp = sub.add_parser("import", help="import a CSV/JSON table into a map")
    imp.add_argument("--src", required=True)
    imp.add_argument("--table", required=True)
    imp.add_argument("--out")
    imp.add_argument("--style", choices=("auto", "fa2", "legacy"),
                     default="auto")
    imp.add_argument("--newline", choices=("auto", "lf", "crlf"),
                     default="auto")
    _add_theater_ini(imp)
    imp.add_argument("--force", action="store_true")
    imp.set_defaults(func=cmd_import)

    patch = sub.add_parser("patch", help="apply a sparse cell patch")
    patch.add_argument("--src", required=True)
    patch.add_argument("--patch", required=True)
    patch.add_argument("--out")
    patch.add_argument("--layer", choices=("both", "ground", "pair"),
                       default="both")
    _add_theater_ini(patch)
    _add_sector_size(patch)
    patch.add_argument("--dry-run", action="store_true")
    patch.add_argument("--force", action="store_true")
    patch.set_defaults(func=cmd_patch)

    lookup = sub.add_parser("lookup", help="query one cell/sector/iso/packed")
    lookup.add_argument("--src", required=True)
    group = lookup.add_mutually_exclusive_group(required=True)
    group.add_argument("--cell")
    group.add_argument("--sector")
    group.add_argument("--iso")
    group.add_argument("--packed", type=int)
    lookup.add_argument("--radius", type=int, default=1)
    lookup.add_argument("--json", action="store_true")
    _add_theater_ini(lookup)
    _add_sector_size(lookup)
    lookup.set_defaults(func=cmd_lookup)

    render = sub.add_parser("render",
                            help="render a region through terrain_render")
    render.add_argument("--src", required=True)
    render.add_argument("--out")
    region = render.add_mutually_exclusive_group()
    region.add_argument("--center")
    region.add_argument("--sector")
    region.add_argument("--bbox")
    render.add_argument("--radius", type=int, default=16)
    render.add_argument("--view", choices=("top", "iso", "both"), default="both")
    render.add_argument("--scale", type=int, default=12)
    render.add_argument("--title")
    _add_theater_ini(render)
    _add_sector_size(render)
    render.add_argument("--tick-step", type=int, default=4,
                        help="label every Nth display cell (default 4)")
    render.add_argument("--max-edge", type=int, default=6000,
                        help="downscale until the image fits this edge (default 6000)")
    render.add_argument("--force", action="store_true")
    render.set_defaults(func=cmd_render)

    verify = sub.add_parser("verify", help="verify invariants / roundtrip")
    verify.add_argument("--src", required=True)
    verify.add_argument("--roundtrip", action="store_true")
    verify.add_argument("--out")
    verify.add_argument("--json", action="store_true")
    verify.add_argument("--strict", action="store_true")
    _add_theater_ini(verify)
    _add_sector_size(verify)
    verify.set_defaults(func=cmd_verify)

    info = sub.add_parser("info", help="print map terrain metadata")
    info.add_argument("--src", required=True)
    info.add_argument("--json", action="store_true")
    _add_theater_ini(info)
    _add_sector_size(info)
    info.set_defaults(func=cmd_info)
    return parser


def main(argv=None) -> int:
    # Windows consoles may default to a legacy code page; keep Chinese hints
    # readable instead of turning them into mojibake.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CodecError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
