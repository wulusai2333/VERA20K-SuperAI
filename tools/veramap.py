# -*- coding: utf-8 -*-
"""Low-level helpers for Yuri's Revenge / VERA20k map and rules files.

A .yrm/.mmx/.map file is a plain INI.  The only binary payload is
``[IsoMapPack5]``: every isometric cell is an 11-byte record, compressed with
LZO1X in 8 KiB chunks and stored as base64 lines.

``encode_terrain`` defaults to FinalAlert 2's own layout (70-character lines,
no end record, LZO streams that start with a byte <= 17); ``style="legacy"``
keeps the older 120-character/``lzokay`` writer for byte-identical rebuilds.
VERA20K reads both, the official editor only the FA2 one.

Everything else here is text manipulation that keeps CRLF line endings intact.
"""
from __future__ import annotations

import base64
import re
import struct

try:
    import lzokay
except ImportError:  # map rebuilds need it; read-only checks must not.
    lzokay = None


def _require_lzokay(action: str) -> None:
    """Raise a clear error only when terrain (de)compression is requested."""
    if lzokay is None:
        raise RuntimeError(
            "lzokay is required to %s; install it with "
            "`python -m pip install -r tools/requirements.txt`" % action
        )

BLOCK = 8192
RECORD_SIZE = 11
BASE64_LINE = 120

#: Sections that hold map-authored objects.  Removing them leaves pure terrain.
OBJECT_SECTIONS = (
    "OverlayPack",
    "OverlayDataPack",
    "Terrain",
    "Structures",
    "Units",
    "Infantry",
    "Aircraft",
    "Smudge",
    "CellTags",
    "Preview",
    "PreviewPack",
)


#: Sections that hold the spectator trigger block.
TRIGGER_SECTIONS = ("Triggers", "Events", "Actions", "Tags")


# --------------------------------------------------------------------- text
def read_text(path: str) -> str:
    return open(path, "rb").read().decode("latin-1")


def write_text(path: str, text: str) -> None:
    open(path, "wb").write(text.encode("latin-1"))


def section_span(text: str, name: str):
    """Return (header_start, section_end) for ``[name]`` or None."""
    m = re.search(r"(?mi)^\[%s\][ \t]*\r?\n" % re.escape(name), text)
    if not m:
        return None
    nxt = re.search(r"(?m)^\[[^\]]+\]", text[m.end():])
    end = m.end() + nxt.start() if nxt else len(text)
    return m.start(), end


def has_section(text: str, name: str) -> bool:
    return section_span(text, name) is not None


def section_body(text: str, name: str) -> str:
    span = section_span(text, name)
    if not span:
        raise KeyError("missing section [%s]" % name)
    start, end = span
    header_end = text.find("\n", start) + 1
    return text[header_end:end]


def drop_sections(text: str, names, separator: str = "") -> str:
    """Remove whole sections.

    With ``separator=""`` the section body is cut out and the surrounding
    blank lines stay.  Passing a line ending also swallows the break before
    the header and writes ``separator`` there, which keeps CRLF files tidy.
    """
    for name in names:
        while True:
            span = section_span(text, name)
            if not span:
                break
            start, end = span
            if separator:
                if text[start - 2:start] == "\r\n":
                    start -= 2
                elif text[start - 1:start] == "\n":
                    start -= 1
            text = text[:start] + separator + text[end:]
    return text


#: Sections whose keys describe the stored minimap bitmap, not the map.  A
#: retail-derived map may carry ``[Preview] Size=`` *before* ``[Map] Size=``
#: (e.g. ``maps/SuperAI-IceLake-1v7.yrm:26`` vs ``:4657``), so any "first
#: ``Size=`` in the file" read reports the preview image's size as the
#: playfield.  These sections must never answer a map-metadata lookup.
PREVIEW_SECTIONS = ("Preview", "PreviewPack")


def section_at(text: str, position: int) -> str:
    """Name of the section that contains ``position`` (``""`` before any)."""
    name = ""
    for m in re.finditer(r"(?m)^\[([^\]]+)\]", text):
        if m.start() > position:
            break
        name = m.group(1)
    return name


def get_value(text: str, key: str, default=None):
    """First ``key=`` line, ignoring ``[Preview]``/``[PreviewPack]`` bodies."""
    preview = {name.lower() for name in PREVIEW_SECTIONS}
    for m in re.finditer(r"(?mi)^%s=(.*?)\s*$" % re.escape(key), text):
        if section_at(text, m.start()).lower() in preview:
            continue
        return m.group(1)
    return default


def set_value(text: str, key: str, value: str) -> str:
    """Replace the first ``key=`` line, preserving its line ending."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith(key + "="):
            eol = "\r\n" if line.endswith("\r\n") else "\n"
            lines[i] = "%s=%s%s" % (key, value, eol)
            return "".join(lines)
    raise KeyError("missing key %s=" % key)


def set_name(text: str, name: str, free_radar: bool = False) -> str:
    """Set the map's display name; optionally force ``FreeRadar=yes``."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("Name="):
            eol = "\r\n" if line.endswith("\r\n") else "\n"
            lines[i] = "Name=%s%s" % (name, eol)
            if free_radar and not any(l.startswith("FreeRadar=") for l in lines):
                lines.insert(i + 1, "FreeRadar=yes" + eol)
            return "".join(lines)
    raise KeyError("missing Name=")


def ensure_value(text: str, key: str, value: str) -> str:
    """Set ``key=value``; insert it after ``Name=`` when the key is absent."""
    if re.search(r"(?mi)^%s=" % re.escape(key), text):
        return set_value(text, key, value)
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("Name="):
            eol = "\r\n" if line.endswith("\r\n") else "\n"
            lines.insert(i + 1, "%s=%s%s" % (key, value, eol))
            return "".join(lines)
    raise KeyError("missing Name= (cannot insert %s)" % key)


# ------------------------------------------------------------------ coords
def pack_cell(x: int, y: int) -> int:
    """Waypoint packing used by the map format (x must be < 1000)."""
    if not 0 <= x < 1000:
        raise ValueError("cell x out of range: %d" % x)
    return y * 1000 + x


def unpack_cell(packed: int):
    return packed % 1000, packed // 1000


def map_geometry_value(text: str, key: str):
    """Value of ``key`` from ``[Map]``, falling back to ``[Basic]``.

    Both sections own map metadata; ``[Preview]`` owns the bitmap and is
    deliberately not consulted (its ``Size=`` is the preview image's).  Returns
    ``None`` when neither section carries the key.
    """
    for name in ("Map", "Basic"):
        span = section_span(text, name)
        if not span:
            continue
        m = re.search(r"(?mi)^%s=\s*(.*?)\s*$" % re.escape(key),
                      text[span[0]:span[1]])
        if m:
            return m.group(1)
    return None


def _parse_rect(value: str, key: str):
    fields = [field.strip() for field in value.split(",")]
    if len(fields) < 4 or not all(re.fullmatch(r"-?\d+", f) for f in fields[:4]):
        raise ValueError("malformed %s=%r" % (key, value))
    return tuple(int(f) for f in fields[:4])


def local_size(text: str):
    """Return (left, top, width, height) from ``[Map] LocalSize=``.

    ``[Basic]`` is the fallback (the two are written together today, but the
    section-aware read keeps ``[Preview]`` from ever answering this).
    """
    value = map_geometry_value(text, "LocalSize")
    if value is None:
        raise ValueError("missing LocalSize= in [Map]/[Basic]")
    return _parse_rect(value, "LocalSize")


def count_waypoints(text: str) -> int:
    body = section_body(text, "Waypoints")
    return len(re.findall(r"(?m)^\d+=", body))


def set_waypoint(text: str, index: int, packed: int) -> str:
    span = section_span(text, "Waypoints")
    if not span:
        raise KeyError("missing [Waypoints]")
    start, end = span
    header_end = text.find("\n", start) + 1
    body = text[header_end:end]
    new_body, count = re.subn(
        r"(?m)^%d=.*$" % index, "%d=%d" % (index, packed), body, count=1
    )
    if count != 1:
        raise KeyError("waypoint %d not found" % index)
    return text[:header_end] + new_body + text[end:]


# ------------------------------------------------------------- playfield
def map_size(text: str):
    """Return (width, height) from ``[Map] Size=``, falling back to ``[Basic]``.

    The global-first ``Size=`` read was wrong: ``[Preview] Size=`` is the size of
    the stored minimap image and sits earlier in several retail-derived maps, so
    it was reporting e.g. 360x120 for a 180x120 playfield.
    """
    value = map_geometry_value(text, "Size")
    if value is None:
        raise ValueError("missing Size= in [Map]/[Basic]")
    fields = _parse_rect(value, "Size")
    return fields[2], fields[3]


def playfield_bounds(text: str):
    """Mirror ``PlayfieldBounds::from_map_header``: (W, H, left, top, span_x, span_y).

    The playfield is the diamond ``MapClass::IsCellInPlayfield`` accepts, not
    the ``LocalSize`` rectangle: the bottom-left corner of that rectangle is
    outside it.  Units seed and buildings deploy only inside the diamond.
    """
    width, height = map_size(text)
    left, top, local_w, local_h = local_size(text)
    left = max(left, 0)
    top = max(top, 0)
    local_w = min(local_w, width - left)
    local_h = min(local_h, height - top)
    left = max(left, 2)
    top = max(top, 2)
    return (width, height, left, top,
            min(local_w, width - left - 2), min(local_h, height - top - 6))


def in_playfield(bounds, x: int, y: int, level: int = 4, margin: int = 0) -> bool:
    """``IsCellInPlayfield`` at one cell; ``margin`` shrinks it for clearance.

    Cell coordinates live in the map's diamond, so they run past ``Size=``:
    a 250x250 map addresses cells up to roughly ``(250+2*250)`` on either axis.
    """
    width, height, left, top, span_x, span_y = bounds
    total = x + y
    difference = x - y
    low = width + top * 2 + level
    high = width + 2 + (span_y + top) * 2 + level
    right = (span_x + left) * 2 - width
    left_limit = width - left * 2
    return (low + margin) < total <= (high - margin) \
        and difference < (right - margin) \
        and -difference < (left_limit - margin)


def deploy_cell(text: str, deploy: int = 4, margin: int = 2, rim: int = 2,
                level: int = 4):
    """Bottom-left cell where a ``deploy``x``deploy`` building fits.

    A deployed yard lands at ``cell - (1, 1)`` (``deploy_origin_from_unit_cell``),
    so every cell of that footprint must pass ``in_playfield``; ``margin``
    additionally shrinks the search block for clearance and ``rim`` keeps the
    footprint off the map's last rows.  The winner is the cell furthest to the
    bottom-left of the screen: smallest ``x - y``, then largest ``x + y``.
    """
    bounds = playfield_bounds(text)
    width, height = bounds[0], bounds[1]
    reach = width + 2 * height
    span = deploy + 2 * margin
    best = None
    for y in range(2, height - 3 - rim):
        for x in range(2, reach):
            origin = (x - 1 - margin, y - 1 - margin)
            if all(in_playfield(bounds, origin[0] + i, origin[1] + j, level, 0)
                   for i in range(span) for j in range(span)):
                key = (x - y, -(x + y))
                if best is None or key < best[0]:
                    best = (key, x, y)
    if best is None:
        raise ValueError("no deployable corner cell")
    return best[1], best[2]


def starts_deployable(bounds, cell, deploy: int = 4) -> bool:
    """True when a ``deploy``x``deploy`` yard fits with this start cell as the MCV.

    A deployed yard lands at ``cell - (1, 1)`` (``deploy_origin_from_unit_cell``),
    so the footprint is the ``deploy`` square from ``(x-1, y-1)``.  This is the
    rule [`deploy_cell`] scans for, applied to a start handed to the engine: a
    start that fails it cannot place its MCV on the playfield, which is what
    leaves a computer house without the construction yard that turns its
    production on.  ``deploy_cell`` picks such a cell; this checks one.
    """
    x, y = cell
    return all(in_playfield(bounds, x - 1 + i, y - 1 + j)
               for i in range(deploy) for j in range(deploy))


def nearest_enemy_seats(points, teams):
    """The seats whose nearest enemy is ``points[0]``, the player.

    ``teams[i]`` is house ``i``'s team, or ``None`` for a house on its own
    (a teamless house is nobody's ally).  Two houses are enemies when their
    teams differ.  The metric is the engine's ``AINearestEnemy`` one -- the
    squared cell distance between base centres, where a house's base centre is
    the start it was given -- and an equal distance goes to the earlier house,
    which the player is.  Returns seat indices into ``points``, ascending.
    """
    def squared(a, b):
        return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2

    seats = []
    for i in range(1, len(points)):
        best = None
        for j in range(len(points)):
            if j == i:
                continue
            if teams[j] is not None and teams[j] == teams[i]:
                continue
            key = (squared(points[i], points[j]), j)
            if best is None or key < best[0]:
                best = (key, j)
        if best is not None and best[1] == 0:
            seats.append(i)
    return seats


# --------------------------------------------------------------- terrain
def decode_terrain(text: str):
    """Decode [IsoMapPack5] into a list of [x, y, tile, sub, z, legacy]."""
    _require_lzokay("decode [IsoMapPack5] terrain")
    body = section_body(text, "IsoMapPack5")
    parts = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        if "=" in line:
            line = line.split("=", 1)[1].strip()
        if line:
            parts.append(line)
    data = base64.b64decode("".join(parts))

    raw = bytearray()
    pos = 0
    while pos + 4 <= len(data):
        src_len, dst_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if src_len == 0 and dst_len == 0:
            break
        raw.extend(lzokay.decompress(data[pos:pos + src_len], dst_len))
        pos += src_len

    records = []
    offset = 0
    while offset + RECORD_SIZE <= len(raw):
        x, y = struct.unpack_from("<hh", raw, offset)
        if x == 0 and y == 0:
            break
        tile, sub, z, legacy = struct.unpack_from("<iBBB", raw, offset + 4)
        records.append([x, y, tile, sub, z, legacy])
        offset += RECORD_SIZE
    return records


#: FinalAlert 2 writes 70-character base64 lines; the legacy repository layout
#: uses 120.  Both decode; FA2 rejects the legacy streams (see encode_terrain).
FA2_BASE64_LINE = 70
#: ``style=`` of the legacy repository layout kept for byte-identical rebuilds.
TERRAIN_STYLES = ("fa2", "legacy")


def _fa2_write_vle(out: bytearray, extra: int) -> None:
    """LZO1X run-length extension: a 0x00 byte per 255, then the remainder."""
    while extra > 255:
        out.append(0)
        extra -= 255
    out.append(extra)


def _fa2_lzo1x_stream(block: bytes, search_matches: bool = True) -> bytes:
    """One LZO1X-1 stream in the shape FinalAlert 2 writes.

    Ported from VERA20K ``src/util/lzo.rs::lzo1x_stream`` (greedy hash match,
    M2/M3 encodings, state bits) with one deliberate difference: the first
    literal run never uses LZO1X's ``17 + count`` form, so every chunk starts
    with a byte <= 17 exactly like every stream FA2 itself writes.  FA2's
    reader rejects the ``>17`` form (a map re-compressed by ``lzokay`` makes
    the editor report "corrupt" or exit), while VERA20K decodes both.
    """
    table = [None] * (1 << 13)
    out = bytearray()
    state_at = None
    literals_from = 0

    def hash_at(at: int) -> int:
        group = block[at] | (block[at + 1] << 8) | (block[at + 2] << 16)
        return ((group * 0x9E3779B1) & 0xFFFFFFFF) >> (32 - 13)

    def write_literals(run_start: int, run_end: int) -> None:
        nonlocal state_at
        count = run_end - run_start
        if count == 0:
            return
        if state_at is not None and count <= 3:
            out[state_at] |= count
        elif not out:  # first run: never the 17 + count form
            if count <= 18:
                if count < 3:
                    raise AssertionError("first literal run shorter than 3")
                out.append(count - 3)
            else:
                out.append(0)
                _fa2_write_vle(out, count - 18)
        elif count > 18:
            out.append(0)
            _fa2_write_vle(out, count - 18)
        else:
            out.append(count - 3)
        out.extend(block[run_start:run_end])
        state_at = None

    at = 3 if (search_matches and len(block) >= 3) else 0
    while search_matches and at + 3 <= len(block):
        slot = hash_at(at)
        candidate = table[slot]
        table[slot] = at
        if (candidate is None or at - candidate > 16384
                or block[candidate:candidate + 3] != block[at:at + 3]):
            at += 1
            continue
        distance = at - candidate
        length = 3
        while at + length < len(block) and block[candidate + length] == block[at + length]:
            length += 1
        write_literals(literals_from, at)
        if length <= 8 and distance <= 2048:
            state_at = len(out)
            out.append(((length - 1) << 5) | (((distance - 1) & 7) << 2))
            out.append((distance - 1) >> 3)
        else:
            if length - 2 <= 31:
                out.append(32 | (length - 2))
            else:
                out.append(32)
                _fa2_write_vle(out, length - 2 - 31)
            state_at = len(out)
            out.extend((((distance - 1) << 2) & 0xFFFF).to_bytes(2, "little"))
        for covered in range(at + 1, min(at + length, len(block) - 2)):
            table[hash_at(covered)] = covered
        at += length
        literals_from = at
    write_literals(literals_from, len(block))
    out.extend(b"\x11\x00\x00")
    return bytes(out)


def _fa2_compress_chunks(raw: bytes, block_size: int = BLOCK) -> bytes:
    """``[u16 src][u16 dst][stream]`` chunks with FA2-shaped LZO streams."""
    packed = bytearray()
    for offset in range(0, len(raw), block_size):
        chunk = raw[offset:offset + block_size]
        stream = _fa2_lzo1x_stream(chunk, True)
        if len(stream) > len(chunk):
            literal = _fa2_lzo1x_stream(chunk, False)
            if len(literal) < len(stream):
                stream = literal
        if len(stream) > 0xFFFF:
            raise ValueError("compressed block exceeds 64 KiB")
        packed.extend(struct.pack("<HH", len(stream), len(chunk)))
        packed.extend(stream)
    return bytes(packed)


def encode_terrain(records, newline: str = "\n", style: str = "fa2") -> str:
    """Encode records into an ``[IsoMapPack5]`` section.

    ``style="fa2"`` (default) matches FinalAlert 2's own writer: 70-character
    base64 lines, no trailing ``(0, 0)`` end record, and LZO streams whose
    first literal run avoids the ``17 + count`` form.  ``style="legacy"`` is
    the older repository layout (120-character lines, end record, and
    ``lzokay.compress`` streams); VERA20K reads both, FA2 only the FA2 one.
    """
    if style not in TERRAIN_STYLES:
        raise ValueError("unknown terrain encoding style %r" % (style,))
    _require_lzokay("encode [IsoMapPack5] terrain")
    raw = bytearray()
    for x, y, tile, sub, z, legacy in records:
        raw.extend(struct.pack("<hh iBBB", x, y, tile, sub, z, legacy))

    if style == "legacy":
        raw.extend(b"\x00\x00\x00\x00")
        packed = bytearray()
        for offset in range(0, len(raw), BLOCK):
            chunk = bytes(raw[offset:offset + BLOCK])
            compressed = lzokay.compress(chunk)
            if len(compressed) > 0xFFFF:
                raise ValueError("compressed block exceeds 64 KiB")
            packed.extend(struct.pack("<HH", len(compressed), len(chunk)))
            packed.extend(compressed)
        width = BASE64_LINE
    else:
        packed = _fa2_compress_chunks(bytes(raw))
        width = FA2_BASE64_LINE

    b64 = base64.b64encode(bytes(packed)).decode("ascii")
    lines = ["[IsoMapPack5]"]
    for offset in range(0, len(b64), width):
        lines.append("%d=%s" % (offset // width + 1, b64[offset:offset + width]))
    return newline.join(lines) + newline


def uniform_terrain(text: str, tile: int = 418, sub: int = 0, z: int = 4,
                    newline: str = "\n", style: str = "fa2"):
    """Rewrite every cell to one tile at one height.  Returns (text, count)."""
    records = decode_terrain(text)
    for record in records:
        record[2] = tile
        record[3] = sub
        record[4] = z
        record[5] = 0
    span = section_span(text, "IsoMapPack5")
    new_section = encode_terrain(records, newline, style)
    return text[:span[0]] + new_section + text[span[1]:], len(records)


# --------------------------------------------------------- diamond geometry
#
# The iso grid is a diamond in (x, y): screen-right is ``h = x - y`` and
# screen-down is ``v = x + y``.  Working in (h, v) makes "keep this corner for
# the player, put the computers over there" a plain 2-D layout problem.
def hv_to_cell(h: int, v: int):
    """``(h, v)`` -> ``(x, y)``; both sums must share parity to be a cell."""
    if (h + v) % 2 != 0:
        raise ValueError("h=%d and v=%d have different parity" % (h, v))
    return (v + h) // 2, (v - h) // 2


def cell_to_hv(x: int, y: int):
    return x - y, x + y


def resolve_waypoints(layout, spacing: int = 0):
    """Turn an ``(h, v)`` wish list into cells, keeping them apart.

    ``spacing`` rejects a candidate that sits inside the ``spacing`` x ``spacing``
    square around an already accepted point -- i.e. close on **both** axes.
    Requiring separation on both axes would be wrong: two starts in the same
    ``v`` row may legitimately sit far apart along ``h``.
    """
    chosen = []
    for h, v in layout:
        if any(abs(h - oh) < spacing and abs(v - ov) < spacing for oh, ov in chosen):
            continue
        chosen.append((h, v))
    return chosen


def replace_waypoints(text: str, cells, newline: str = "\r\n") -> str:
    """Replace ``[Waypoints]`` with ``0..n-1`` mapped to ``cells``."""
    span = section_span(text, "Waypoints")
    if span is None:
        raise KeyError("missing [Waypoints]")
    lines = ["[Waypoints]"]
    for index, (x, y) in enumerate(cells):
        lines.append("%d=%d" % (index, pack_cell(x, y)))
    body = newline.join(lines) + newline
    return text[:span[0]] + body + newline + text[span[1]:]


# --------------------------------------------------------------- triggers
def trigger_block(
    player_count: int,
    reveal: bool = True,
    iron_curtain: bool = False,
    iron_curtain_initial: bool = False,
    hunt: bool = True,
    hunt_chunk: int = 10,
    newline: str = "\n",
    hunt_prefix: str = "03",
    hunt_name: str = None,
    hunt_interval: int = 60,
    hunt_per_house: bool = False,
    hunt_stagger: int = 0,
) -> str:
    """Build a trigger block for a spectator map.

    * ``RevealAll``   - action 16, one second after start.
    * ``IronCurtain`` - optional legacy action 109 at waypoint 0 every 10 s
      (default off; the observer ``ZAIKEEP`` anchor replaces it).
    * ``AIHuntNN``    - action 6 (All to Hunt) for slots 1..player_count-1,
      every 60 s by default (``hunt_interval``).  Ares ``Player @ X`` selectors
      are ``0x117B + slot``.
    * ``hunt_per_house`` - one trigger per computer slot instead of one per
      ``hunt_chunk``; ``hunt_stagger`` adds ``(slot % 30) * hunt_stagger``
      seconds to each house's timer so the whole map does not turn at once.

    All triggers are logic tags (timer event 13), so they do not need to be
    attached to a house on the map.
    """
    slots = list(range(1, player_count))
    if hunt_per_house:
        chunks = [[slot] for slot in slots]
    else:
        chunks = [slots[i:i + hunt_chunk] for i in range(0, len(slots), hunt_chunk)]
    if hunt_name is None and len(chunks) == 1 and not hunt_per_house:
        # Single-chunk maps (<= 11 players) use the compact 02xxxxxx block.
        hunt_prefix, hunt_name = "02", "AIHuntAll"

    triggers, events, actions, tags = [], [], [], []
    if reveal:
        triggers.append("01000000=Americans,<none>,RevealAll,0,1,1,1,0")
        events.append("01000000=1,13,0,1")
        actions.append("01000000=1,16,0,0,0,0,0,0,0")
        tags.append("01000001=0,RevealAll,01000000")
    if iron_curtain:
        if iron_curtain_initial:
            # Cover the MCV/base during the first ten seconds.
            triggers.append("01000020=Americans,<none>,IronCurtainStart,0,1,1,1,0")
            events.append("01000020=1,13,0,1")
            actions.append("01000020=1,109,0,0,0,0,0,0,A")
            tags.append("01000021=0,IronCurtainStart,01000020")
        triggers.append("01000010=Americans,<none>,IronCurtain,0,1,1,1,0")
        events.append("01000010=1,13,0,10")
        actions.append("01000010=1,109,0,0,0,0,0,0,A")
        tags.append("01000011=2,IronCurtain,01000010")
    if hunt:
        for index, chunk in enumerate(chunks):
            tid = hunt_prefix + "%06X" % (index * 0x10)
            label = ("AIHunt%03d" % index) if hunt_per_house else \
                (hunt_name or ("AIHunt%02d" % index))
            timer = (hunt_interval + (chunk[0] % 30) * hunt_stagger
                     if hunt_per_house else hunt_interval)
            triggers.append("%s=<none>,<none>,%s,0,1,1,1,0" % (tid, label))
            events.append("%s=1,13,0,%d" % (tid, timer))
            body = ",".join("6,0,%d,0,0,0,0,A" % (0x117B + slot) for slot in chunk)
            actions.append("%s=%d,%s" % (tid, len(chunk), body))
            tags.append("%s=2,%s,%s" % (hunt_prefix + "%06X" % (index * 0x10 + 1), label, tid))

    lines = ["[Triggers]"] + triggers + [""]
    lines += ["[Events]"] + events + [""]
    lines += ["[Actions]"] + actions + [""]
    lines += ["[Tags]"] + tags + [""]
    return newline.join(lines) + newline


def add_triggers(text: str, block: str) -> str:
    """Insert a trigger block before [Waypoints].  Refuses to merge blocks."""
    if has_section(text, "Triggers"):
        raise ValueError("map already has a [Triggers] section")
    anchor = re.search(r"(?m)^\[Waypoints\]", text)
    position = anchor.start() if anchor else len(text)
    return text[:position] + block + text[position:]


# ------------------------------------------------- one trigger, four sections
#
# ``add_triggers`` owns an empty map's trigger block; ``append_trigger`` adds
# one trigger to a map that already has the four sections (the case after
# ``retrigger`` or ``add_spectator_anchor.py``).  It only inserts one line per
# section: every existing byte outside those four insertions is kept, including
# each section's own line ending (a map may mix CRLF and LF between sections).
#: The engine keeps one INI value to 512 bytes and truncates longer text; the
#: shared map gate uses the stricter 511, so the writer refuses at 511.
TRIGGER_VALUE_LIMIT = 511

#: One ``[Actions]`` row is ``<count>`` followed by ``count`` blocks of 8 tokens
#: (``KIND,P1..P6,WAYPOINT``); the first number is the block count, not a kind.
ACTION_TOKEN_COUNT = 8


def _require_ascii(value: str, what: str) -> None:
    """Reject what ``latin-1`` cannot round-trip and the engine would miscount."""
    for index, char in enumerate(value):
        if not 0x20 <= ord(char) <= 0x7E:
            raise ValueError(
                "%s contains a non-ASCII or control character at offset %d: %r"
                % (what, index, char))


def _require_key(value: str, what: str) -> None:
    _require_ascii(value, what)
    if not re.fullmatch(r"[0-9A-Za-z_.-]+", value):
        raise ValueError("%s %r must use only letters, digits, '_', '.' or '-'"
                         % (what, value))


def _row_keys(text: str, section: str) -> set:
    """Casefolded keys of a section's ``key=value`` rows."""
    keys = set()
    if not has_section(text, section):
        return keys
    for line in section_body(text, section).splitlines():
        line = line.strip()
        if not line or line.startswith(";") or "=" not in line:
            continue
        keys.add(line.split("=", 1)[0].strip().casefold())
    return keys


def _row_values(text: str, section: str, position: int) -> set:
    """Casefolded field ``position`` (0-based, after ``=``) of a section's rows."""
    values = set()
    if not has_section(text, section):
        return values
    for line in section_body(text, section).splitlines():
        line = line.strip()
        if not line or line.startswith(";") or "=" not in line:
            continue
        fields = [field.strip() for field in line.split("=", 1)[1].split(",")]
        if len(fields) > position:
            values.add(fields[position].casefold())
    return values


def _waypoint_keys(text: str) -> set:
    if not has_section(text, "Waypoints"):
        raise ValueError("map has no [Waypoints] section; an action cannot "
                         "reference a start that does not exist")
    keys = set()
    for line in section_body(text, "Waypoints").splitlines():
        line = line.strip()
        if not line or line.startswith(";") or "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if key.isdigit():
            keys.add(int(key))
    return keys


def _teamtype_names(text: str) -> set:
    """TeamType names declared by the map's own ``[TeamTypes]`` registry.

    ``add_drop.py`` registers each team as ``[TeamTypes] <n>=<name>`` and then
    defines the embedded ``[<name>]`` section; the registry entry is the
    authoritative name.  A bare ``[Basic]``/``[Map]``/``[Tags]`` section is not
    a TeamType (the old "any section header is a team" rule let action 80 point
    at ``[Basic]`` and pass silently).  A non-numeric key is also accepted as a
    name for hand-written registries.
    """
    names = set()
    if not has_section(text, "TeamTypes"):
        return names
    for line in section_body(text, "TeamTypes").splitlines():
        line = line.strip()
        if not line or line.startswith(";") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value:
            names.add(value.casefold())
        if key and not key.isdigit():
            names.add(key.casefold())
    return names


def _parse_action_blocks(text: str, actions) -> list:
    """Parse ``<count>,<8 tokens per action>`` rows into a flat block list."""
    entries = actions if isinstance(actions, (list, tuple)) else [actions]
    if not entries:
        raise ValueError("spec['actions'] needs at least one action row "
                         "(e.g. '1,16,0,0,0,0,0,0,A')")
    blocks = []
    for entry in entries:
        if not isinstance(entry, str):
            raise ValueError("each action must be a comma-separated string; got %r"
                             % (entry,))
        _require_ascii(entry, "action")
        tokens = [token.strip() for token in entry.split(",")]
        if not tokens[0] or not tokens[0].isdigit():
            raise ValueError(
                "action row %r must start with its action count (e.g. "
                "'1,16,0,...' is one action, not 16)" % entry)
        count = int(tokens[0])
        if count < 1:
            raise ValueError("action row %r declares %d actions" % (entry, count))
        expected = 1 + ACTION_TOKEN_COUNT * count
        if len(tokens) != expected:
            raise ValueError(
                "action row %r has %d tokens for %d action(s); expected %d "
                "(the count plus 8 tokens per action)" % (entry, len(tokens),
                                                           count, expected))
        for index in range(count):
            block = tokens[1 + index * ACTION_TOKEN_COUNT:
                           1 + (index + 1) * ACTION_TOKEN_COUNT]
            if any(not token for token in block):
                raise ValueError("action %d of %r has an empty field"
                                 % (index + 1, entry))
            if not re.fullmatch(r"-?\d+", block[0]):
                raise ValueError("action kind %r is not an integer" % block[0])
            blocks.append(block)

    waypoints = _waypoint_keys(text)
    teams = _teamtype_names(text)
    for block in blocks:
        token = block[7].upper()
        if not token.isdigit():
            # Retail maps also store the bare index; check_ini reports that as
            # a note, so a literal is accepted here unchanged.  A letter token
            # must resolve to an existing [Waypoints] key.
            if re.fullmatch(r"[A-Z]", token):
                waypoint = ord(token) - ord("A")
            elif re.fullmatch(r"[A-Z][A-Z]", token):
                waypoint = (26 * (ord(token[0]) - ord("A"))
                            + ord(token[1]) - ord("A") + 26)
            else:
                raise ValueError(
                    "action waypoint %r is not a letter (A..Z/AA..ZZ) or a "
                    "literal index" % block[7])
            if waypoint not in waypoints:
                raise ValueError(
                    "action waypoint %r resolves to waypoint %d, which this map "
                    "does not have; use a stored waypoint or add it first"
                    % (block[7], waypoint))

        if int(block[0]) == 80:
            # P1 is the parameter type: 1 = Team, and P2 then names the team.
            # Writing 80,<Team> parses "80" with atoi -> 0 and silently fails.
            if block[1] != "1":
                raise ValueError(
                    "action 80 has parameter type %r; it must be '1' (Team) with "
                    "the TeamType in P2 (one action recipe in references/triggers.md)"
                    % block[1])
            team = block[2]
            if team.casefold() not in teams:
                raise ValueError(
                    "action 80 references TeamType %r, which this map does not "
                    "define; build the map-embedded TeamType/TaskForce/ScriptTypes "
                    "block with .dsh/skills/ra2-map-architect/scripts/add_drop.py "
                    "first" % team)
    return blocks


def _event_fields(event):
    """Return ``(kind, param_type, value)``; default is timer 13 at 1 second.

    The map stores event 13's value in **seconds**; the engine multiplies it by
    15 frames internally (docs/map-format.md 5.2, references/triggers.md 2), so
    this writer must not pre-convert to frames.
    """
    if event is None:
        return 13, 0, 1
    if isinstance(event, int):
        return event, 0, 1
    if isinstance(event, str):
        parts = [part.strip() for part in event.split(":")]
        if len(parts) == 1:
            parts.append("1")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("event %r must be KIND or KIND:SECONDS (e.g. 13:60)"
                             % event)
        return int(parts[0]), 0, int(parts[1])
    if isinstance(event, dict):
        kind = event.get("kind", 13)
        param = event.get("param_type", 0)
        value = event.get("value", event.get("seconds", 1))
        if not isinstance(kind, int) or not isinstance(param, int) \
                or not isinstance(value, int) or kind < 0 or param < 0 or value < 0:
            raise ValueError("event fields must be non-negative integers: %r" % (event,))
        return kind, param, value
    raise ValueError("event must be None, an int, 'KIND:SECONDS' or a dict; got %r"
                     % (event,))


def _section_eol(text: str, section: str) -> str:
    """The line ending this section's header uses (its own insertion style).

    Sections may disagree with each other and with their data rows: Flat120 has
    an LF ``[Triggers]`` header while the rest of the file is CRLF.  Reading the
    header keeps the insertion local instead of forcing the file-wide EOL.
    """
    span = section_span(text, section)
    if span is None:
        raise ValueError("map has no [%s] section" % section)
    newline = text.find("\n", span[0])
    return "\r\n" if newline > span[0] and text[newline - 1] == "\r" else "\n"


def _insert_section_row(text: str, section: str, row: str) -> str:
    """Insert ``row`` after the section's last data row, keeping every byte."""
    span = section_span(text, section)
    if span is None:
        raise ValueError("map has no [%s] section" % section)
    start, end = span
    body = text[start:end]
    header_end = body.find("\n") + 1
    header, rest = body[:header_end], body[header_end:]
    eol = _section_eol(text, section)
    lines = rest.splitlines(keepends=True)
    insert_at = len(lines)
    while insert_at and not lines[insert_at - 1].strip():
        insert_at -= 1
    prefix = "".join(lines[:insert_at])
    suffix = "".join(lines[insert_at:])
    if prefix and not prefix.endswith("\n"):
        prefix += eol
    return text[:start] + header + prefix + row + eol + suffix + text[end:]


def plan_trigger(text: str, spec: dict) -> dict:
    """Validate ``spec`` and return the four rows and the allocated id/tag.

    ``spec`` keys:

    * ``name`` (required) - trigger name; must be unique among the map's
      trigger and tag names and contain no comma.
    * ``actions`` (required) - one row string or a list of row strings, each
      ``"<count>,<8 tokens per action>"``.  Action 80 needs ``P1="1"`` and an
      existing TeamType in P2 (see ``add_drop.py``).
    * ``event`` - ``None`` (timer 13, 1 s), an int kind, ``"KIND:SECONDS"`` or
      ``{"kind", "value"/"seconds", "param_type"}``.  Event 13's value is
      seconds; the engine converts to frames itself.
    * ``repeat`` - tag repeat flag; ``0`` (once, default) or ``2`` (repeat);
      ``1`` is a special flag, not a loop.
    * ``house`` - trigger owner (default ``<none>``).
    * ``id`` / ``tag`` - optional overrides.  The default id is the highest
      numeric key in [Triggers]/[Events]/[Actions], parsed as hex, rounded up
      to a multiple of 0x10 and then advanced by 0x10; the default tag key is
      that id + 1 (hex), or ``name`` for a non-hex id.

    Raises ``ValueError`` with an actionable message; the returned rows are not
    written until ``append_trigger`` runs.
    """
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    if not has_section(text, "Triggers"):
        raise ValueError(
            "map has no [Triggers] section; create the four sections first "
            "(`python tools/build_maps.py retrigger --src <map> --out <map>`)")
    for section in ("Events", "Actions", "Tags"):
        if not has_section(text, section):
            raise ValueError(
                "map has no [%s] section (a trigger needs all four; run "
                "`python tools/build_maps.py retrigger` first)" % section)

    name = spec.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("trigger name must be a non-empty string")
    _require_ascii(name, "trigger name")
    if "," in name:
        raise ValueError("trigger name %r contains ',', which splits the row"
                         % name)
    existing_names = (_row_values(text, "Triggers", 2)
                      | _row_values(text, "Tags", 1))
    if name.casefold() in existing_names:
        raise ValueError("trigger/tag name %r already exists in this map"
                         % name)

    house = spec.get("house", "<none>")
    if not isinstance(house, str) or not house.strip():
        raise ValueError("house must be a non-empty string")
    _require_ascii(house, "house")
    if "," in house:
        raise ValueError("house %r contains ',', which splits the row" % house)

    repeat = spec.get("repeat", 0)
    if repeat not in (0, 2):
        raise ValueError("tag repeat must be 0 (once) or 2 (repeatable); "
                         "1 is a special flag, not a loop")

    kind, param_type, value = _event_fields(spec.get("event"))
    blocks = _parse_action_blocks(text, spec.get("actions"))

    used_ids = set()
    for section in ("Triggers", "Events", "Actions"):
        used_ids |= _row_keys(text, section)
    explicit_id = spec.get("id")
    if explicit_id is not None:
        if not isinstance(explicit_id, str) or not explicit_id:
            raise ValueError("trigger id must be a non-empty string")
        _require_key(explicit_id, "trigger id")
        if explicit_id.casefold() in used_ids:
            raise ValueError("trigger id %r already exists in "
                             "[Triggers]/[Events]/[Actions]" % explicit_id)
        trigger_id = explicit_id
    else:
        numbers = []
        for section in ("Triggers", "Events", "Actions"):
            for key in _row_keys(text, section):
                if re.fullmatch(r"[0-9A-Fa-f]+", key):
                    numbers.append(int(key, 16))
        highest = max(numbers) if numbers else 0
        aligned = ((highest + 0x0F) // 0x10) * 0x10
        trigger_id = "%08X" % (aligned + 0x10)

    tag_keys = _row_keys(text, "Tags")
    explicit_tag = spec.get("tag")
    if explicit_tag is not None:
        if not isinstance(explicit_tag, str) or not explicit_tag:
            raise ValueError("tag key must be a non-empty string")
        _require_key(explicit_tag, "tag key")
        if explicit_tag.casefold() in tag_keys:
            raise ValueError("tag key %r already exists in [Tags]" % explicit_tag)
        tag_key = explicit_tag
    else:
        if re.fullmatch(r"[0-9A-Fa-f]+", trigger_id):
            tag_key = "%08X" % (int(trigger_id, 16) + 1)
        else:
            tag_key = name
        _require_key(tag_key, "default tag key")
        if tag_key.casefold() in tag_keys:
            raise ValueError("default tag key %r already exists in [Tags]; "
                             "pass spec['tag']/--tag" % tag_key)

    action_value = "%d,%s" % (
        len(blocks), ",".join(token for block in blocks for token in block))
    rows = {
        "Triggers": "%s=%s,<none>,%s,0,1,1,1,0" % (trigger_id, house, name),
        "Events": "%s=1,%d,%d,%d" % (trigger_id, kind, param_type, value),
        "Actions": "%s=%s" % (trigger_id, action_value),
        "Tags": "%s=%d,%s,%s" % (tag_key, repeat, name, trigger_id),
    }
    for section, row in rows.items():
        size = len(row.split("=", 1)[1].encode("latin-1"))
        if size > TRIGGER_VALUE_LIMIT:
            hint = ""
            if section == "Actions":
                hint = ("; split the actions across several triggers (one id per "
                        "row), or use add_drop.py for action-80 drops")
            raise ValueError(
                "[%s] value would be %d bytes, above the engine's %d-byte cap%s"
                % (section, size, TRIGGER_VALUE_LIMIT, hint))

    return {
        "id": trigger_id,
        "tag": tag_key,
        "name": name,
        "repeat": repeat,
        "event": {"kind": kind, "param_type": param_type, "value": value},
        "actions": blocks,
        "rows": rows,
        "eol": {section: _section_eol(text, section)
                for section in TRIGGER_SECTIONS},
        "value_bytes": {section: len(row.split("=", 1)[1].encode("latin-1"))
                        for section, row in rows.items()},
    }


def append_trigger(text: str, spec: dict) -> str:
    """Append one trigger to ``text``; existing lines stay byte-for-byte intact.

    Adds exactly one row to each of ``[Triggers]``, ``[Events]``, ``[Actions]``
    and ``[Tags]``.  The row uses its own section's line ending (the header's;
    Flat120's trigger headers are LF while the file is mostly CRLF), and it is
    inserted after the section's last data row, before any trailing blank lines,
    so a line diff shows exactly four insertions and no reordering.
    """
    plan = plan_trigger(text, spec)
    for section in TRIGGER_SECTIONS:
        text = _insert_section_row(text, section, plan["rows"][section])
    return text


def append_trigger_selftest() -> None:
    """Synthetic-text selftest for ``plan_trigger``/``append_trigger``.

    No map is read and no LZO dependency is needed.  Prints ``N checks PASS``.
    """
    failures = []
    checks = [0]

    def check(condition, label, detail=""):
        checks[0] += 1
        if not condition:
            failures.append("%s: %s" % (label, detail))

    def expect_error(call, needle, label):
        checks[0] += 1
        try:
            call()
        except ValueError as exc:
            if needle.casefold() not in str(exc).casefold():
                failures.append("%s: error %r does not mention %r"
                                % (label, str(exc), needle))
        else:
            failures.append("%s: no ValueError raised" % label)

    def section(name, rows, header_eol="\r\n", row_eol=None):
        row_eol = row_eol or header_eol
        return "[%s]%s%s%s%s" % (name, header_eol, row_eol.join(rows),
                                 row_eol, header_eol)

    def base_text():
        return "".join((
            section("Basic", ["Name=Selftest"]),
            section("Triggers", ["01000000=<none>,<none>,KEEP,0,1,1,1,0"]),
            section("Events", ["01000000=1,13,0,5"]),
            section("Actions", ["01000000=1,16,0,0,0,0,0,0,A"]),
            section("Tags", ["01000001=0,KEEP,01000000"]),
            section("Waypoints", ["0=209123", "1=217131"]),
            section("TeamTypes", ["1=DROP-A"]),
        ))

    def minus_lines(text, inserted):
        lines = text.splitlines(keepends=True)
        for row in inserted:
            for index, line in enumerate(lines):
                if line.rstrip("\r\n") == row:
                    del lines[index]
                    break
            else:
                return None
        return "".join(lines)

    reveal = ["1,16,0,0,0,0,0,0,A"]
    base = base_text()

    plan = plan_trigger(base, {"name": "NEW", "actions": reveal})
    check(plan["id"] == "01000010", "normal id allocation", plan["id"])
    check(plan["tag"] == "01000011", "default tag key", plan["tag"])
    check(plan["rows"]["Events"] == "01000010=1,13,0,1",
          "default timer event", plan["rows"]["Events"])
    check(plan["rows"]["Tags"].endswith(",NEW,01000010"),
          "tag points back at the trigger", plan["rows"]["Tags"])

    appended = append_trigger(base, {"name": "NEW", "actions": reveal})
    check(minus_lines(appended, list(plan["rows"].values())) == base,
          "only four lines were inserted (strip -> original bytes)")
    for name in TRIGGER_SECTIONS:
        check(len(_row_keys(appended, name)) == len(_row_keys(base, name)) + 1,
              "[%s] gained one row" % name)

    second = plan_trigger(appended, {"name": "NEW2", "actions": reveal})
    check(second["id"] == "01000020", "allocation keeps advancing", second["id"])

    explicit = plan_trigger(appended, {"name": "NEW3", "id": "01000050",
                                       "actions": reveal})
    check(explicit["id"] == "01000050" and explicit["tag"] == "01000051",
          "explicit id and its tag", (explicit["id"], explicit["tag"]))

    expect_error(lambda: plan_trigger(appended, {"name": "NEW", "actions": reveal}),
                 "already", "duplicate name")
    expect_error(lambda: plan_trigger(appended, {"name": "NEW4",
                                                 "id": "01000010",
                                                 "actions": reveal}),
                 "already", "duplicate id")
    expect_error(lambda: plan_trigger(base, {"name": "NEW5", "tag": "01000001",
                                             "actions": reveal}),
                 "already", "duplicate tag key")
    expect_error(lambda: plan_trigger(base, {"name": "KEEP", "actions": reveal}),
                 "already", "duplicate existing name")
    expect_error(lambda: plan_trigger(base, {"name": "", "actions": reveal}),
                 "non-empty", "empty name")
    expect_error(lambda: plan_trigger(base, {"name": "触发", "actions": reveal}),
                 "non-ascii", "non-ASCII name")
    expect_error(lambda: plan_trigger(base, {"name": "R1", "repeat": 1,
                                             "actions": reveal}),
                 "0", "repeat=1")
    expect_error(lambda: plan_trigger(
        base, {"name": "WP", "actions": ["1,109,0,0,0,0,0,0,Z"]}),
        "waypoint", "missing waypoint")
    expect_error(lambda: plan_trigger(
        base, {"name": "DROP", "actions": ["1,80,1,NOPE,0,0,0,0,A"]}),
        "add_drop", "action 80 without TeamType")
    expect_error(lambda: plan_trigger(
        base, {"name": "DROP2", "actions": ["1,80,0,DROP-A,0,0,0,0,A"]}),
        "must be", "action 80 without parameter type 1")
    expect_error(lambda: plan_trigger(
        base, {"name": "BASICTEAM", "actions": ["1,80,1,Basic,0,0,0,0,A"]}),
        "teamtype", "action 80 rejects a plain [Basic] section")
    expect_error(lambda: plan_trigger(
        base, {"name": "TAGSTEAM", "actions": ["1,80,1,Tags,0,0,0,0,A"]}),
        "teamtype", "action 80 rejects a plain [Tags] section")
    expect_error(lambda: plan_trigger(
        base, {"name": "DROPWP", "actions": ["1,80,1,DROP-A,0,0,0,0,ZZ"]}),
        "waypoint", "action 80 still checks the waypoint")
    expect_error(lambda: plan_trigger(
        base, {"name": "SHORT", "actions": ["2,16,0,0,0,0,0,0,A"]}),
        "expected", "action token count")
    expect_error(lambda: plan_trigger(
        "[Basic]\r\nName=X\r\n\r\n[Waypoints]\r\n0=209123\r\n",
        {"name": "NOPE", "actions": reveal}),
        "no [Triggers]", "missing [Triggers]")

    timer = plan_trigger(base, {"name": "TIMER", "event": "13:60",
                                "actions": reveal})
    check(timer["rows"]["Events"] == "01000010=1,13,0,60",
          "event 13 stores seconds (no frame conversion)",
          timer["rows"]["Events"])
    drop = plan_trigger(base, {"name": "DROP3",
                               "actions": ["1,80,1,DROP-A,0,0,0,0,A"]})
    check(drop["rows"]["Actions"].endswith(",80,1,DROP-A,0,0,0,0,A"),
          "action 80 with an existing TeamType", drop["rows"]["Actions"])
    literal_drop = plan_trigger(base, {"name": "DROP4",
                                       "actions": ["1,80,1,DROP-A,0,0,0,0,0"]})
    check(literal_drop["rows"]["Actions"].endswith(",80,1,DROP-A,0,0,0,0,0"),
          "action 80 is still validated with a literal waypoint",
          literal_drop["rows"]["Actions"])
    multi = plan_trigger(base, {"name": "MULTI",
                                "actions": ["2,16,0,0,0,0,0,0,A,"
                                            "16,0,0,0,0,0,0,B"]})
    check(multi["rows"]["Actions"].split("=", 1)[1].startswith("2,"),
          "multi-action row keeps its count", multi["rows"]["Actions"])

    long_block = "6,0," + "1" * 60 + ",0,0,0,0,A"
    over = "8," + ",".join([long_block] * 8)
    under = "6," + ",".join([long_block] * 6)
    check(len(under) < TRIGGER_VALUE_LIMIT,
          "511-byte test fixture is under the cap", len(under))
    expect_error(lambda: plan_trigger(base, {"name": "LONG", "actions": [over]}),
                 "511", "511-byte action value")
    fits = plan_trigger(base, {"name": "FITS", "actions": [under]})
    check(fits["value_bytes"]["Actions"] <= TRIGGER_VALUE_LIMIT,
          "multi-action under the cap is accepted", fits["value_bytes"]["Actions"])

    mixed = "".join((
        section("Basic", ["Name=Mixed"]),
        # Flat120's shape: LF header, CRLF rows.
        section("Triggers", ["01000000=<none>,<none>,KEEP,0,1,1,1,0"],
                "\n", "\r\n"),
        section("Events", ["01000000=1,13,0,5"]),
        section("Actions", ["01000000=1,16,0,0,0,0,0,0,A"]),
        section("Tags", ["01000001=0,KEEP,01000000"]),
        section("Waypoints", ["0=209123", "1=217131"]),
    ))
    mixed_plan = plan_trigger(mixed, {"name": "MIXED", "actions": reveal})
    check(mixed_plan["eol"]["Triggers"] == "\n",
          "per-section EOL follows the LF header", repr(mixed_plan["eol"]["Triggers"]))
    check(mixed_plan["eol"]["Events"] == "\r\n",
          "per-section EOL follows the CRLF header", repr(mixed_plan["eol"]["Events"]))
    mixed_new = append_trigger(mixed, {"name": "MIXED", "actions": reveal})
    trigger_eol = events_eol = None
    for line in mixed_new.splitlines(keepends=True):
        if line.rstrip("\r\n") == mixed_plan["rows"]["Triggers"]:
            trigger_eol = line[len(line.rstrip("\r\n")):]
        if line.rstrip("\r\n") == mixed_plan["rows"]["Events"]:
            events_eol = line[len(line.rstrip("\r\n")):]
    check(trigger_eol == "\n", "inserted [Triggers] row keeps the LF header EOL",
          repr(trigger_eol))
    check(events_eol == "\r\n", "inserted [Events] row keeps the CRLF EOL",
          repr(events_eol))
    check(minus_lines(mixed_new, list(mixed_plan["rows"].values())) == mixed,
          "mixed-EOL append leaves every original line untouched")

    if failures:
        for failure in failures:
            print("FAIL %s" % failure)
        raise AssertionError("%d of %d checks FAILED" % (len(failures), checks[0]))
    print("%d checks PASS" % checks[0])
