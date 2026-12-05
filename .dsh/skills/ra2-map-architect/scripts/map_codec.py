# -*- coding: utf-8 -*-
"""Generic ``.yrm`` text composition on top of ``tools/veramap.py``.

A map file is one INI text file; the only binary payload is ``[IsoMapPack5]``
(11-byte iso cells, LZO1X in 8 KiB blocks).  ``tools/veramap.py`` already
decodes/encodes that payload, mirrors the engine's playfield diamond
(``PlayfieldBounds::from_map_header``) and builds trigger blocks, so this module
only orders sections, keeps CRLF intact and offers section-level read/write
helpers.  It knows no theater, size, player count or case: callers pass those.

Format facts come from ``docs/map-format.md`` and the engine's own readers; no
VERA20K source or docs text is copied here.
"""
from __future__ import annotations

import os
import re
import sys

# scripts/ -> ra2-map-architect/ -> skills/ -> .dsh/ -> repository root
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(SCRIPT_DIR))))
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import veramap as vm  # noqa: E402  (path set above)

NEWLINE = "\r\n"

#: Sections that hold map-authored objects or image blobs.  Writing any of them
#: back into a fresh map would resurrect ore/roads/preview pixels.
OBJECT_SECTIONS = vm.OBJECT_SECTIONS
TRIGGER_SECTIONS = vm.TRIGGER_SECTIONS


# --------------------------------------------------------------------- files
def read_map(path: str) -> str:
    return vm.read_text(path)


def write_map(path: str, text: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    vm.write_text(path, text)


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# ------------------------------------------------------------------- read INI
def section_names(text: str):
    return [match.group(1) for match in re.finditer(r"(?m)^\[([^\]]+)\]", text)]


def section_rows(text: str, name: str):
    """The ``key=value`` rows of ``[name]``, comments and blanks dropped."""
    body = vm.section_body(text, name)
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        rows.append(line)
    return rows


def section_values(text: str, name: str):
    """``{lowercase key: value}`` for one section; first occurrence wins."""
    values = {}
    for row in section_rows(text, name):
        if "=" not in row:
            continue
        key, value = row.split("=", 1)
        values.setdefault(key.strip().lower(), value.strip())
    return values


def value(text: str, key: str, default=None):
    return vm.get_value(text, key, default)


def append_section(text: str, name: str, rows=()) -> str:
    """Append a new section at EOF with no extra blank-line noise.

    Used only where creating the section is the point of the verb (a map with
    no ``[Terrain]`` gaining its first object); generic ``set`` still refuses
    to invent sections, so a typo cannot silently add a block.
    """
    eol = newline_of(text)
    body = text if text.endswith(("\n",)) else text + eol
    lines = ["[%s]" % name]
    lines.extend(str(row) for row in rows)
    return body + eol.join(lines) + eol


def set_section_key(text: str, section: str, key: str, value,
                    create: bool = False) -> str:
    """Set one ``key=value`` inside ``[section]``, preserving the line ending.

    Adds the key before the section's trailing blank lines when it is absent.
    Refuses to create the section unless ``create=True``: a typo in a section
    name must not silently append a new block to the map.
    """
    eol = newline_of(text)
    span = vm.section_span(text, section)
    if span is None:
        if not create:
            raise KeyError("missing section [%s]" % section)
        return append_section(text, section, ["%s=%s" % (key, value)])
    start, end = span
    lines = text[start:end].splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.rstrip("\r\n").startswith(key + "="):
            lines[index] = "%s=%s%s" % (key, value, newline_of(line))
            return text[:start] + "".join(lines) + text[end:]
    insert_at = len(lines)
    while insert_at > 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    if insert_at and not lines[insert_at - 1].endswith(("\n",)):
        lines[insert_at - 1] = lines[insert_at - 1] + eol
    lines.insert(insert_at, "%s=%s%s" % (key, value, eol))
    return text[:start] + "".join(lines) + text[end:]


def remove_section_row(text: str, section: str, key: str) -> str:
    """Remove one ``key=...`` row from ``[section]``.

    When that was the section's last row the whole section is removed (its
    header included), so ``objects --add`` followed by ``objects --remove``
    restores the original bytes instead of leaving an empty ``[Terrain]``
    behind.  A section that still has rows keeps its header.
    """
    span = vm.section_span(text, section)
    if span is None:
        raise KeyError("missing section [%s]" % section)
    start, end = span
    lines = text[start:end].splitlines(keepends=True)
    kept = [line for line in lines if not line.rstrip("\r\n").startswith(key + "=")]
    if len(kept) == len(lines):
        raise KeyError("missing %s= in [%s]" % (key, section))
    rows = [line for line in kept[1:]
            if line.strip() and not line.strip().startswith(";")]
    if not rows:
        # The span already includes the trailing blank line before the next
        # header (or the file end), so cutting it out restores the original.
        return text[:start] + text[end:]
    return text[:start] + "".join(kept) + text[end:]


# ---------------------------------------------------------------- playfield
def bounds_for(size, local_size):
    """``playfield_bounds`` for a header a caller is about to write.

    Feeding a two-section stub through ``veramap.playfield_bounds`` keeps the
    diamond arithmetic in exactly one place: the same function the engine
    mirror uses after the map is loaded.
    """
    stub = "[Map]\nSize=%d,%d,%d,%d\nLocalSize=%d,%d,%d,%d\n" % (
        size[0], size[1], size[2], size[3],
        local_size[0], local_size[1], local_size[2], local_size[3],
    )
    return vm.playfield_bounds(stub)


def playfield_cells(bounds, level: int = 4):
    """Every ``(x, y)`` cell the engine accepts, in diamond order.

    ``in_playfield`` is the AUTHORITY; this enumerates the (h, u) diamond it
    describes instead of probing a generous square, so callers can check that
    ``[IsoMapPack5]`` covers all of it and nothing outside it.
    """
    width, height, left, top, span_x, span_y = bounds
    low = width + top * 2 + level
    high = width + 2 + (span_y + top) * 2 + level
    right = (span_x + left) * 2 - width
    limit = width - left * 2
    cells = []
    for u in range(low + 1, high + 1):
        for h in range(-limit + 1, right):
            if (h - u) % 2:
                continue
            x = (u + h) // 2
            y = (u - h) // 2
            if vm.in_playfield(bounds, x, y, level):
                cells.append((x, y))
    return cells


def header_cell(x: int, y: int):
    """``[Header] WaypointN`` projection: half-tile diamond coordinates."""
    return ((x - y) + 512) // 2, ((x + y) + 1) // 2


def header_rows(points, width=None, height=None):
    """``[Header]`` rows mirroring ``[Waypoints]``.

    ``StartX``/``StartY`` are the playfield's minimum projected screen position
    (the staging the lobby projects its start markers through); deriving them
    from the starts keeps the lobby and the map in the same frame.
    """
    projected = [header_cell(x, y) for x, y in points]
    rows = ["StartX=%d" % min(x for x, _y in projected),
            "StartY=%d" % min(y for _x, y in projected)]
    if width is not None:
        rows.append("Width=%d" % width)
    if height is not None:
        rows.append("Height=%d" % height)
    rows.append("NumberStartingPoints=%d" % len(points))
    for index, (hx, hy) in enumerate(projected, start=1):
        rows.append("Waypoint%d=%d,%d" % (index, hx, hy))
    return rows


# ----------------------------------------------------------------- terrain
def terrain_records(source_text: str, bounds, tile: int, sub: int, z: int):
    """The donor's ``[IsoMapPack5]`` cells inside ``bounds``, flattened.

    Only the cell coordinates are taken from the donor: every record is
    rewritten to one ``(tile, sub, z)``.  Callers decide whether that target is
    one flat height or a real terrain (a flat target has ``max(z)==min(z)``).
    """
    records = []
    for rx, ry, _tile, _sub, _z, _legacy in vm.decode_terrain(source_text):
        if vm.in_playfield(bounds, rx, ry):
            records.append([rx, ry, tile, sub, z, 0])
    return records


def iso_map_pack_rows(records, newline: str = NEWLINE):
    """``[IsoMapPack5]`` body rows for ``records`` (header line dropped)."""
    block = vm.encode_terrain(records, newline=newline)
    lines = block.split(newline)
    if lines and lines[0].strip().lower() == "[isomappack5]":
        lines = lines[1:]
    return [line for line in lines if line.strip()]


# ---------------------------------------------------------------- compose
def compose(sections) -> str:
    """Render ``[(name, [rows])]`` as one INI text with a blank line between."""
    chunks = []
    for name, rows in sections:
        lines = ["[%s]" % name]
        lines.extend(rows)
        chunks.append(NEWLINE.join(lines))
    return (NEWLINE + NEWLINE).join(chunks) + NEWLINE * 2


def append_sections(text: str, sections) -> str:
    """Append extra sections (map-embedded rules) at the end of a map file."""
    body = text.rstrip("\r\n")
    return body + NEWLINE + NEWLINE + compose(sections).rstrip("\r\n") + NEWLINE
