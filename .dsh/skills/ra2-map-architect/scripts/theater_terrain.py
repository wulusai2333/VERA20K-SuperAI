#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Theater tile bands and the cliff-piece table, for map work that needs them.

A retail theater INI says which tile *group* is the clear tile, the water set,
the cliff set and so on; a map's ``[IsoMapPack5]`` stores absolute tile ids.
The bridge between the two is the running sum of ``TilesInSet`` over the
``[TileSetNNNN]`` groups, so this module resolves a group ordinal to the
absolute ``lo..hi`` a map actually contains.

Why a cache file: those INIs live in
``.dsh/skills/ra2-yr-vera20k-ini/data/retail/``, which ``.gitignore:29``
excludes.  A checkout without the retail data still has to answer "what is
snow's cliff range", so ``references/theater-tilesets.toml`` carries the
answers; it is a *cache*, never the source of truth -- ``--verify-cache``
re-parses the INI and fails on drift.

The cliff table is the RMG (random map generator) selector, transcribed from
the engine's ``cliff_materialization.rs``.  It is a diagnostic model, not the
rule FA2's hand-drawn maps follow; see ``cliff_oracle.py`` for the scoring that
says by how much they disagree.

    python theater_terrain.py --selftest
    python theater_terrain.py --dump-bands --theater snow
    python theater_terrain.py --verify-cache
    python theater_terrain.py --emit-toml
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402

vm = mc.vm

SKILL_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))
CACHE_PATH = os.path.join(SKILL_DIR, "references", "theater-tilesets.toml")
INI_DIR = os.path.join(
    REPO_ROOT, ".dsh", "skills", "ra2-yr-vera20k-ini", "data", "retail")

#: Canonical theater names, and the INI that defines each one.
THEATER_INI = {
    "snow": "snowmd.ini",
    "temperate": "temperatmd.ini",
    "desert": "desertmd.ini",
    "urban": "urbanmd.ini",
}
THEATERS = tuple(THEATER_INI)
THEATER_ALIASES = {name: name for name in THEATERS}
THEATER_ALIASES["temperat"] = "temperate"  # the engine's own spelling

#: ``bands()`` key -> ``[General]`` key, in output order.  The last four are the
#: LAT ground tiles: they are ordinary groups, and keeping them here is what
#: lets :func:`lat_windows` *compute* its spans instead of hardcoding them.
BAND_KEYS = (
    ("clear", "cleartile"),
    ("water", "waterset"),
    ("cliff", "cliffset"),
    ("water_cliff", "watercliffs"),
    ("cliff_ramp", "clifframps"),
    ("shore", "shorepieces"),
    ("ramp_base", "rampbase"),
    ("ramp_smooth", "rampsmooth"),
    ("rough", "roughtile"),
    ("sand", "sandtile"),
    ("green", "greentile"),
    ("pave", "pavetile"),
)

#: ``lat_windows()`` order: ground name -> (base tile key, LAT set key).
LAT_KEYS = (
    ("rough", "roughtile", "cleartoroughlat"),
    ("sand", "sandtile", "cleartosandlat"),
    ("green", "greentile", "cleartogreenlat"),
    ("pave", "pavetile", "cleartopavelat"),
)
LAT_ORDER = ("rough", "sand", "green", "pave", "ramp_base", "ramp_smooth")

# Offsets the load-time fixup uses; src/map/lat.rs:18, :23-24.
LAT_LAST_OFFSET = 15
RAMP_BASE_LAST_OFFSET = 19
RAMP_SMOOTH_LAST_OFFSET = 11

#: A theater declares at most a few hundred groups; this only bounds the probe
#: for the first missing ``[TileSetNNNN]`` on a truncated file.
_MAX_GROUPS = 4096

#: One row per direction: name, mask bit, cell step.  The bit layout is
#: ``1 << ((dir + 7) % 8)`` over the N,NE,E,SE,S,SW,W,NW order, so N is the
#: high bit and NE the low one (src/map/rmg/phases/island_passes.rs:88-95).
DIRECTIONS = (
    ("N", 0x80, 0, -1),
    ("NE", 0x01, 1, -1),
    ("E", 0x02, 1, 0),
    ("SE", 0x04, 1, 1),
    ("S", 0x08, 0, 1),
    ("SW", 0x10, -1, 1),
    ("W", 0x20, -1, 0),
    ("NW", 0x40, -1, -1),
)
BIT_OF = {name: bit for name, bit, _dx, _dy in DIRECTIONS}

#: Canonical piece per neighbour pattern: the piece the RMG selector picks when
#: exactly those neighbours sit one step (z + 4) higher.  Transcribed from
#: src/map/rmg/phases/cliff_materialization.rs:123-181, which tests the patterns
#: in this order -- the order matters, because a cell can match several.
CLIFF_PIECES = {
    "N": 8,
    "E": 38,
    "S": 26,
    "W": 18,
    "N|W": 34,
    "N|E": 39,
    "E|S": 33,
    "S|W": 40,
    "NE": 2,
    "SE": 29,
    "SW": 22,
    "NW": 12,
}

#: The RNG branch of each pattern: the engine draws ``uniform(0, 5)`` and picks
#: from these, so any of them is a legal answer.  Keys are the *mask* that
#: reaches the branch, not the canonical key of :data:`CLIFF_PIECES`, because a
#: variant needs an extra neighbour bit set (``N|NE`` is 5/6/7 while plain ``N``
#: is 8).  ``N|W`` is special: 34 needs one of the two outer neighbours set
#: (south's W bit or east's N bit), otherwise the same pattern falls to 9..11.
PIECE_VARIANTS = {
    "N|NE": (5, 6, 7),
    "SW|W": (15, 16, 17),
    "SE|S": (23, 24, 25),
    "E|SE": (35, 36, 37),
    "S": (21,),
    "E": (1,),
    "SE": (29, 30),
    "NW": (12, 13, 14),
    "N|W": (9, 10, 11),
}

#: Piece 32 is never selected, but the placement origin it was initialised with
#: is not (0,0) like the other 39 (cliff_materialization.rs:183-188).
PIECE_ANCHOR = {32: (1, 0)}

#: 1..40 minus everything the selector above can return.  A map that uses one of
#: these is outside the RMG model, which is a fact about the model, not a bug.
UNREACHABLE = (3, 4, 19, 20, 27, 28, 31, 32)

#: Snow is the theater every local SuperAI map uses, so its numbers are frozen
#: here as a regression baseline (measured from data/retail/snowmd.ini).
SNOW_KNOWN = {
    "clear": 0,
    "water": (314, 327),
    "cliff": (49, 88),
    "water_cliff": (148, 175),
    "cliff_ramp": (384, 393),
    "shore": (89, 130),
    "ramp_base": (29, 48),
    "ramp_smooth": (444, 455),
}
SNOW_LAT_KNOWN = ((131, 147), (696, 712), (713, 729), (734, 764),
                  (29, 48), (444, 455))
#: First tile of each LAT ground group on snow: RoughTile=13, SandTile=62,
#: GreenTile=64, PaveTile=68 in ``snowmd.ini``, accumulated over the groups
#: before them.  These bases are what ``lat_windows`` starts from.
SNOW_GROUND_KNOWN = {"rough": 131, "sand": 696, "green": 713, "pave": 734}

try:
    import tomllib
except ImportError:  # python < 3.11; the repo asks for 3.11+
    tomllib = None


def fail(msg):
    print("theater_terrain: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)


# ------------------------------------------------------------------ INI parse
def _general_values(text):
    """``{lowercase key: value}`` for ``[General]`` only.

    A theater INI repeats keys in the ``[TileSetNNNN]`` sections, so a global
    "first ``Key=`` in the file" read would answer from the wrong section.
    """
    values = {}
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            inside = stripped.lower() == "[general]"
            continue
        if not inside or stripped.startswith(";") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values.setdefault(key.strip().lower(), value.strip())
    return values


def _tile_starts(text):
    """``(starts, counts)`` for the ``[TileSetNNNN]`` groups.

    The engine walks the groups from 0000 upwards and stops at the first one it
    cannot find (snowmd.ini's own header comment says so).  A gap therefore ends
    the list: later groups are not addressable, and must not shift the running
    sum that every absolute tile id is derived from.
    """
    counts = []
    for index in range(_MAX_GROUPS):
        match = re.search(r"(?mi)^\s*\[TileSet%04d\]" % index, text)
        if not match:
            break
        rest = text[match.end():]
        nxt = re.search(r"(?mi)^\s*\[", rest)
        body = rest[:nxt.start()] if nxt else rest
        found = re.search(r"(?mi)^\s*TilesInSet\s*=\s*(\d+)", body)
        counts.append(int(found.group(1)) if found else 0)
    starts, total = [], 0
    for count in counts:
        starts.append(total)
        total += count
    return starts, counts


def _band(starts, counts, group):
    """Absolute ``(lo, hi)`` of one group; ``hi < lo`` means an empty group.

    Desert declares ``WaterCliffs`` with ``TilesInSet=0``, so an empty range is a
    real answer and must not be widened into a one-tile band.
    """
    lo = starts[group]
    return (lo, lo + counts[group] - 1)


def _parse_ini_text(text, label):
    """Resolve one theater INI into ``{bands, lat, counts, starts, label}``."""
    general = _general_values(text)
    starts, counts = _tile_starts(text)
    if not starts:
        fail("%s has no [TileSetNNNN] sections" % label)

    bands = {}
    for key, ini_key in BAND_KEYS:
        if ini_key not in general:
            fail("%s has no [General] %s=" % (label, ini_key))
        group = _int(general[ini_key], label, ini_key)
        if group >= len(starts):
            fail("%s points %s at group %d, but only %d [TileSet] groups exist"
                 % (label, ini_key, group, len(starts)))
        if key == "clear":
            bands[key] = starts[group]
        else:
            bands[key] = _band(starts, counts, group)

    lat = {}
    for name, base_key, lat_key in LAT_KEYS:
        for ini_key in (base_key, lat_key):
            if ini_key not in general:
                fail("%s has no [General] %s=" % (label, ini_key))
        # The ground group's absolute base is already in ``bands``; the LAT set
        # is the other half.  TileRange::new(first, last_offset) plus the base
        # tile itself (lat.rs:42-47, :76-80) means the union {base} +
        # [lat, lat+15], reported as one enclosing span because callers ask
        # "which tiles may the load-time fixup rewrite".
        base = bands[name][0]
        lat_base = starts[_int(general[lat_key], label, lat_key)]
        lat[name] = (min(base, lat_base), max(base, lat_base + LAT_LAST_OFFSET))
    lat["ramp_base"] = (bands["ramp_base"][0],
                        bands["ramp_base"][0] + RAMP_BASE_LAST_OFFSET)
    lat["ramp_smooth"] = (bands["ramp_smooth"][0],
                          bands["ramp_smooth"][0] + RAMP_SMOOTH_LAST_OFFSET)
    return {"bands": bands,
            "lat": tuple(lat[name] for name in LAT_ORDER),
            "lat_by_name": lat,
            "counts": counts,
            "starts": starts,
            "label": label}


def _int(value, label, key):
    try:
        return int(value.split(";")[0].strip())
    except ValueError:
        fail("%s: %s= is not an integer (%r)" % (label, key, value))


# --------------------------------------------------------------------- cache
def _cache_data():
    if tomllib is None:
        fail("reading %s needs tomllib (python 3.11+)" % CACHE_PATH)
    if not os.path.isfile(CACHE_PATH):
        fail("no theater ini cache at %s" % CACHE_PATH)
    try:
        with open(CACHE_PATH, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, ValueError) as exc:
        fail("cannot parse %s: %s" % (CACHE_PATH, exc))
    return data


def _cache_theater(name):
    """Cached resolution for ``name``, or ``None`` when the cache lacks it."""
    theater = _cache_data().get("theaters", {}).get(name)
    if not theater:
        return None
    bands = {}
    for key, _ini_key in BAND_KEYS:
        if key not in theater:
            fail("%s is missing theaters.%s.%s" % (CACHE_PATH, name, key))
        value = theater[key]
        bands[key] = value if key == "clear" else tuple(value)
    lat = []
    lat_table = theater.get("lat", {})
    for key in LAT_ORDER:
        if key not in lat_table:
            fail("%s is missing theaters.%s.lat.%s" % (CACHE_PATH, name, key))
        lat.append(tuple(lat_table[key]))
    return {"bands": bands,
            "lat": tuple(lat),
            "counts": None,
            "starts": None,
            "label": "%s (cache, source %s)"
                     % (CACHE_PATH, theater.get("source", "?"))}


def _default_ini(name):
    return os.path.join(INI_DIR, THEATER_INI[name])


def _normalize_theater(name):
    raw = (name or "").strip().lower()
    resolved = THEATER_ALIASES.get(raw)
    if resolved is None:
        fail("unknown theater %r; known: %s" % (name, ", ".join(THEATERS)))
    return resolved


def _resolve(theater, ini_path=None):
    """``{bands, lat, ...}`` from the INI when possible, else from the cache."""
    name = _normalize_theater(theater)
    if ini_path:
        if not os.path.isfile(ini_path):
            fail("theater ini not found: %s" % ini_path)
        with open(ini_path, "rb") as handle:
            return _parse_ini_text(handle.read().decode("latin-1"), ini_path)
    default = _default_ini(name)
    if os.path.isfile(default):
        with open(default, "rb") as handle:
            return _parse_ini_text(handle.read().decode("latin-1"), default)
    cached = _cache_theater(name)
    if cached is not None:
        return cached
    fail("no tile bands for theater %r; looked for\n"
         "  ini : %s\n  cache: %s"
         % (name, default, CACHE_PATH))


# ------------------------------------------------------------------ public API
def bands(theater, ini_path=None):
    """Absolute tile ranges per ``[General]`` group for one theater.

    ``ini_path`` overrides discovery; otherwise ``data/retail/<theater>md.ini``
    wins and ``references/theater-tilesets.toml`` is the fallback.  ``clear`` is
    the group's first tile (an int); every other value is ``(lo, hi)``, and
    ``hi < lo`` marks a group the theater declares with zero tiles.

    Keys: clear, water, cliff, water_cliff, cliff_ramp, shore, ramp_base,
    ramp_smooth, and the four LAT ground sets rough/sand/green/pave.
    """
    return dict(_resolve(theater, ini_path)["bands"])


def ini_path(theater):
    """Absolute retail theater INI path (may not exist on this machine)."""
    return _default_ini(_normalize_theater(theater))


def lat_windows(theater):
    """Tile spans the load-time LAT/slope fixup may rewrite, in fixed order:
    rough, sand, green, pave, ramp_base, ramp_smooth.

    Computed, never tabulated: the base tile of each span is the first tile of
    the ``RoughTile``/``SandTile``/``GreenTile``/``PaveTile`` group that
    :func:`bands` already resolved, and the rest comes from the matching
    ``ClearTo<ground>Lat`` group plus the engine's own offsets -- see
    ``<VERA20K-src>\\src\\map\\lat.rs:110-169`` (``from_tile_ids``) and
    ``lat.rs:18``, ``:23-24``, ``:42-47``, ``:76-80`` for ``LAT_LAST_OFFSET=0xF``,
    ``RAMP_BASE_LAST_OFFSET=19``, ``RAMP_SMOOTH_LAST_OFFSET=11`` and
    ``TileRange::new(first, last_offset)``.

    Each span *encloses* the ground tile and its ``ClearTo*Lat`` set
    (``lat.rs:76-80``): ``{base}`` plus ``[lat, lat+15]``.  Where the LAT group
    sits below the ground group (temperate/desert/urban pave) the enclosing span
    also covers the groups in between, so treat it as "may be rewritten", not as
    "is exactly this set".
    """
    return list(_resolve(theater)["lat"])


def theater_of(text):
    """Normalize ``[Map] Theater=`` to snow/temperate/desert/urban.

    Read through the ``[Map]`` section, never a whole-file search: retail maps
    carry ``[Preview] Size=`` before ``[Map]``, and the same trap exists for any
    key that both sections can hold.
    """
    try:
        values = mc.section_values(text, "Map")
    except KeyError:
        fail("map has no [Map] section, so no Theater= to read")
    raw = values.get("theater")
    if raw is None:
        fail("map has no [Map] Theater=")
    name = THEATER_ALIASES.get(raw.strip().lower())
    if name is None:
        fail("[Map] Theater=%r is not one of: %s"
             % (raw, ", ".join(THEATERS)))
    return name


def records_of(text):
    """``[IsoMapPack5]`` as decoded by ``vm.decode_terrain``, verbatim.

    Same order, same mutable ``[x, y, tile, sub, z, legacy]`` lists: callers can
    edit them in place and hand them to :func:`set_records`.
    """
    try:
        return vm.decode_terrain(text)
    except RuntimeError as exc:  # lzokay missing is a setup error, not a crash
        fail(str(exc))


def _body_newline_counts(text, name):
    """``(crlf, bare_lf)`` over the content lines of ``[name]``.

    The blank line before the next header is a boundary byte, not content, so it
    is dropped instead of counted: ``section_span`` ends at that header, and in a
    mixed-ending map the separator is spelled with the other style.
    """
    span = vm.section_span(text, name)
    if span is None:
        return (0, 0)
    start = text.find("\n", span[0]) + 1
    lines = text[start:span[1]].splitlines(keepends=True)
    while lines and not lines[-1].strip():
        lines.pop()
    joined = "".join(lines)
    crlf = joined.count("\r\n")
    return crlf, joined.count("\n") - crlf


def _section_newline(text, name, fallback=None):
    """Line ending used inside ``[name]``, or ``fallback`` when undecidable."""
    crlf, bare = _body_newline_counts(text, name)
    if crlf:
        return "\r\n"
    if bare:
        return "\n"
    if fallback in ("\r\n", "\n"):
        return fallback
    return mc.newline_of(text)


def newline_for_section(text, name):
    """The line ending ``[name]`` itself uses, not the file's average.

    Why per section: a map is not line-ending uniform.  On the IceLake copy the
    ``[IsoMapPack5]`` payload is pure LF (3635 LF, 0 CRLF) while Structures,
    Waypoints and Triggers are CRLF, so ``map_codec.newline_of`` -- "does this
    file contain CRLF anywhere" -- answers CRLF for the whole map.  Re-encoding
    with that answer turned every payload line into CRLF (1969 CRLF, 0 bare LF)
    and left a mixed-ending file nobody asked for.  Only the section's own bytes
    are evidence; a one-line body has none, so it falls back to the file.
    """
    return _section_newline(text, name)


def set_records(text, records, newline=None):
    """Replace ``[IsoMapPack5]`` with ``records``, keeping every other byte.

    ``veramap.encode_terrain`` owns the chunking and base64 layout.  Three local
    decisions: the line ending comes from the payload section itself
    (:func:`newline_for_section`), so a mixed-ending map is not silently
    normalised to CRLF; the trailing blank line is restored from the original
    section's own byte count, because ``veramap.section_span`` stops at the next
    header and would otherwise drop it; and the rewrite is decoded and compared
    before returning, so a bad record shape fails here instead of in the game.

    ``newline`` survives only as the fallback for a payload with no line break
    of its own -- the section wins whenever it can answer, so a caller that
    derived its newline from the whole file (``map_codec.newline_of``) cannot
    rewrite the section's endings by accident.
    """
    span = vm.section_span(text, "IsoMapPack5")
    if span is None:
        fail("map has no [IsoMapPack5] section")
    start, end = span
    eol = _section_newline(text, "IsoMapPack5", newline)
    block = vm.encode_terrain(records, eol)
    if not block.endswith(eol):
        block += eol
    tail = text[start:end]
    # The block already ends with one line ending; put back whatever the
    # original section had after it (the blank line, or nothing), byte for byte,
    # so the boundary is not re-spelled either -- a mixed-ending map keeps its
    # CRLF separator even when the payload itself is LF.
    trailing = tail[len(tail.rstrip("\r\n")):]
    if trailing.startswith("\r\n"):
        block += trailing[2:]
    elif trailing:
        block += trailing[1:]
    rewritten = text[:start] + block + text[end:]
    want = [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in records]
    got = records_of(rewritten)
    if got != want:
        fail("re-encoded terrain does not decode back to the input (%d vs %d "
             "records)" % (len(got), len(want)))
    return rewritten


def record_map(records):
    """``{(x, y): (tile, sub, z)}`` for assertions; a repeat keeps the last.

    ``legacy`` is dropped on purpose: it is a loader hint, not geometry, so a
    diff over two grids should not trip on it.
    """
    return {(r[0], r[1]): (r[2], r[3], r[4]) for r in records}


def diff_records(before, after):
    """``[(x, y, old, new)]`` for cells that moved, sorted by (y, x).

    ``old``/``new`` are ``(tile, sub, z)`` or ``None`` for a cell that only
    exists on one side.  Used to assert "outside the footprint nothing changed":
    an empty list is the proof.
    """
    old_map, new_map = record_map(before), record_map(after)
    changed = []
    for cell in set(old_map) | set(new_map):
        old, new = old_map.get(cell), new_map.get(cell)
        if old != new:
            changed.append((cell[0], cell[1], old, new))
    changed.sort(key=lambda item: (item[1], item[0]))
    return changed


def cliff_pieces():
    """Canonical cliff piece per neighbour pattern (RMG selector table).

    ``mask`` bit set = that neighbour sits one level (``+4``) higher
    (``island_passes.rs:48, :59-70``); the map stores ``cliff_set + piece - 1``
    (``cliff_materialization.rs:190``).

    Variant triples -- the engine draws ``uniform(0, 5)`` per cell, so a pattern
    can also land on a sibling piece.  A variant needs one more neighbour bit
    set than its canonical row (:data:`PIECE_VARIANTS`):

      ``N|NE`` -> 5/6/7   ``SW|W`` -> 15/16/17   ``SE|S`` -> 23/24/25
      ``E|SE`` -> 35/36/37 (an E face is 38 unless the SE corner is free)
      ``S`` -> 21   ``E`` -> 1   ``SE`` -> 30   ``NW`` -> 13/14
      ``N|W`` -> 9/10/11, and 34 only when the cell south carries W or the cell
      east carries N (the "inside corner" test); with neither set it is 9..11.

    Piece 32 is never selected and only exists as a placement-anchor quirk
    (:data:`PIECE_ANCHOR`); pieces :data:`UNREACHABLE` cannot be produced by this
    selector at all, so meeting one in a hand-drawn map means the map follows a
    different convention rather than being wrong.
    """
    return dict(CLIFF_PIECES)


def piece_candidates(mask, neighbor_mask=None):
    """Pieces the RMG selector may pick for ``mask``; ``()`` when none.

    ``neighbor_mask(bit)`` returns the mask of the neighbour one step in the
    direction whose bit is ``bit`` (0x08 S, 0x02 E, 0x04 SE).  Omit it when the
    outer neighbours are unknown: that means "not set", which is also the plain
    pattern.  Element 0 is the deterministic choice; the rest are the RNG
    branch (``choice % 3`` / ``choice & 1``) in ascending order.
    """
    if neighbor_mask is None:
        neighbor_mask = lambda _bit: 0
    if mask & 0xA0 == 0xA0:
        south, east = neighbor_mask(0x08), neighbor_mask(0x02)
        if south & 0x20 or east & 0x80:
            return (34,)
        return (9, 10, 11)
    if mask & 0x82 == 0x82:
        return (39,)
    if mask & 0x0A == 0x0A:
        return (33,)
    if mask & 0x28 == 0x28:
        return (40,)
    if mask & 0x02:
        south, southeast = neighbor_mask(0x08), neighbor_mask(0x04)
        if mask & 0x04 and not mask & 0x18 and south & 0x0A != 0x0A:
            return (38, 35, 36, 37)
        if not mask & 0x0C and not southeast & 0x02:
            return (38, 1)
        return (38,)
    if mask & 0x20:
        south = neighbor_mask(0x08)
        if mask & 0x10 and not mask & 0x0C and south & 0x28 != 0x28:
            return (18, 15, 16, 17)
        return (18,)
    if mask & 0x08:
        east, southeast = neighbor_mask(0x02), neighbor_mask(0x04)
        if mask & 0x04 and not mask & 0x03 and east & 0x0A != 0x0A:
            return (26, 23, 24, 25)
        if not mask & 0x06 and not southeast & 0x08:
            return (26, 21)
        return (26,)
    if mask & 0x80:
        east = neighbor_mask(0x02)
        if mask & 0x01 and not mask & 0x06 and east & 0x82 != 0x82:
            return (8, 5, 6, 7)
        return (8,)
    if mask & 0x01:
        return (2,)
    if mask & 0x04:
        return (29, 30)
    if mask & 0x10:
        return (22,)
    if mask & 0x40:
        return (12, 13, 14)
    return ()


# ----------------------------------------------------------------------- CLI
def _format_band(value):
    if isinstance(value, int):
        return str(value)
    lo, hi = value
    if hi < lo:
        return "%d..%d (empty)" % (lo, hi)
    return "%d..%d (%d)" % (lo, hi, hi - lo + 1)


def _clear_is_loose(bands_table, lat):
    """True when the clear tile falls in no band and no LAT window.

    This is the precondition for treating ``ClearTile`` as a plain, always-safe
    ground tile (``format_shore.py`` does): if the clear tile were itself a
    ground/LAT/shore tile, a "clear" write could be silently re-skinned by the
    load-time fixup.
    """
    clear = bands_table["clear"]
    spans = [value for key, value in bands_table.items() if key != "clear"]
    return not any(lo <= clear <= hi for lo, hi in list(spans) + list(lat))


def _assert_known(theater, resolved, where):
    """Freeze the numbers the local maps were measured against."""
    if theater != "snow":
        return False
    got = resolved["bands"]
    for key, want in SNOW_KNOWN.items():
        if got.get(key) != want:
            fail("%s: snow %s = %r, frozen baseline is %r"
                 % (where, key, got.get(key), want))
    for key, want in SNOW_GROUND_KNOWN.items():
        if got.get(key, (None, None))[0] != want:
            fail("%s: snow %s starts at %r, frozen baseline is %r"
                 % (where, key, got.get(key, (None, None))[0], want))
    if tuple(resolved["lat"]) != SNOW_LAT_KNOWN:
        fail("%s: snow lat windows = %r, frozen baseline is %r"
             % (where, tuple(resolved["lat"]), SNOW_LAT_KNOWN))
    if not _clear_is_loose(got, resolved["lat"]):
        fail("%s: snow clear tile 0 falls inside a band or LAT window" % where)
    return True


def _dump_bands(args):
    theater = _normalize_theater(args.theater)
    resolved = _resolve(theater, args.ini)
    print("theater     : %s" % theater)
    print("source      : %s" % resolved["label"])
    if resolved["counts"] is not None:
        print("tilesets    : %d groups, %d tiles"
              % (len(resolved["counts"]), sum(resolved["counts"])))
    for key, _ini_key in BAND_KEYS:
        print("%-12s: %s" % (key, _format_band(resolved["bands"][key])))
    print("lat_windows : %s" % "; ".join(
        "%s %s" % (name, _format_band(window))
        for name, window in zip(LAT_ORDER, resolved["lat"])))
    loose = _clear_is_loose(resolved["bands"], resolved["lat"])
    print("clear_loose : %s (clear tile %d is %s every band and LAT window)"
          % ("yes" if loose else "NO", resolved["bands"]["clear"],
             "outside" if loose else "INSIDE"))
    if _assert_known(theater, resolved, "dump-bands"):
        print("ASSERT: PASS (snow bands + lat windows match the frozen baseline)")
    else:
        print("ASSERT: n/a (no frozen baseline for %s)" % theater)
    return 0


def _emit_toml():
    """Print the cache this code would generate, for ``--verify-cache`` runs."""
    lines = [
        "# Theater tileset cache for the ra2-map-architect skill.",
        "#",
        "# Generated by `python scripts/theater_terrain.py --emit-toml` from the",
        "# retail INIs, then confirmed with `--verify-cache`.  Do not hand-tune:",
        "# the INI is the source of truth and this file only survives because",
        "# `.gitignore:29` keeps that INI out of the repository.",
        "#",
        "# clear/water/cliff/... = absolute tile range of that [General] group,",
        "# i.e. the running sum of TilesInSet over the [TileSetNNNN] groups",
        "# before it (ascending, stopping at the first missing index).",
        "# rough/sand/green/pave are the LAT ground groups (RoughTile,",
        "# SandTile, GreenTile, PaveTile); lat_windows starts from their bases.",
        "# hi < lo is an EMPTY group (desert declares WaterCliffs with 0 tiles).",
        "# [theaters.<name>.lat] = enclosing span the load-time LAT/slope fixup",
        "# may rewrite: {ground tile} plus [ClearTo<ground>Lat, +15]",
        "# (src/map/lat.rs:18, :23-24, :76-80).",
        "",
        "schema = 1",
    ]
    for theater in THEATERS:
        resolved = _resolve(theater)
        print("", file=sys.stderr)
        print(".. %s from %s" % (theater, resolved["label"]), file=sys.stderr)
        lines.append("")
        lines.append("[theaters.%s]" % theater)
        lines.append('source = "retail/%s"' % THEATER_INI[theater])
        for key, _ini_key in BAND_KEYS:
            value = resolved["bands"][key]
            lines.append("%s = %s" % (key, value if isinstance(value, int)
                                      else "[%d, %d]" % value))
        lines.append("")
        lines.append("[theaters.%s.lat]" % theater)
        for key, window in zip(LAT_ORDER, resolved["lat"]):
            lines.append("%s = [%d, %d]" % (key, window[0], window[1]))
    print("\n".join(lines))
    return 0


def _verify_cache():
    """Re-parse each retail INI and diff it against the checked-in cache."""
    drift, checked, skipped = [], 0, []
    for theater in THEATERS:
        ini = _default_ini(theater)
        cached = _cache_theater(theater)
        if cached is None:
            fail("cache has no theaters.%s" % theater)
        if not os.path.isfile(ini):
            skipped.append(theater)
            continue
        with open(ini, "rb") as handle:
            live = _parse_ini_text(handle.read().decode("latin-1"), ini)
        checked += 1
        for key, _ini_key in BAND_KEYS:
            if live["bands"][key] != cached["bands"][key]:
                drift.append("%s.%s ini=%r cache=%r"
                             % (theater, key, live["bands"][key],
                                cached["bands"][key]))
        if tuple(live["lat"]) != tuple(cached["lat"]):
            drift.append("%s.lat ini=%r cache=%r"
                         % (theater, tuple(live["lat"]), tuple(cached["lat"])))
        print("%-10s: %s" % (theater, "OK" if not drift else "drift"))
    if drift:
        fail("cache drift:\n  " + "\n  ".join(drift))
    print("cache      : %d theater(s) re-checked against the retail INI, 0 drift"
          % checked)
    if skipped:
        print("skipped    : %s (retail INI absent)" % ", ".join(skipped))
    return 0


def _roundtrip_check(text, want):
    """Re-decode a rewritten map and compare; the sole terrain encode gate."""
    return records_of(text) == want


def selftest():
    """No map is read: the INI parser, the codec wrapper and the table only."""
    checks = []

    def check(name, condition):
        if not condition:
            fail("selftest: %s" % name)
        checks.append(name)

    def expect_exit(name, func, code=2):
        try:
            func()
        except SystemExit as exc:
            if exc.code != code:
                fail("selftest: %s exited %r, expected %r"
                     % (name, exc.code, code))
            checks.append(name)
            return
        fail("selftest: %s did not exit %d" % (name, code))

    sample = ("[General]\n"
              "ClearTile = 0\n"
              "WaterSet = 2\n"
              "CliffSet = 1\n"
              "WaterCliffs = 3\n"
              "CliffRamps = 4\n"
              "ShorePieces = 5\n"
              "RampBase = 6\n"
              "RampSmooth = 7\n"
              "RoughTile = 2\n"
              "ClearToRoughLat = 4\n"
              "SandTile = 3\n"
              "ClearToSandLat = 5\n"
              "GreenTile = 6\n"
              "ClearToGreenLat = 7\n"
              "PaveTile = 5\n"
              "ClearToPaveLat = 3\n"
              "[TileSet0000]\nTilesInSet = 1\n"
              "[TileSet0001]\nTilesInSet = 10\n"
              "[TileSet0002]\nTilesInSet = 16\n"
              "[TileSet0003]\nTilesInSet = 16\n"
              "[TileSet0004]\nTilesInSet = 16\n"
              "[TileSet0005]\nTilesInSet = 16\n"
              "[TileSet0006]\nTilesInSet = 8\n"
              "[TileSet0007]\nTilesInSet = 2\n"
              "[TileSet0009]\nTilesInSet = 99\n")
    parsed = _parse_ini_text(sample, "<synthetic>")
    check("clear starts at the ClearTile group", parsed["bands"]["clear"] == 0)
    check("cliff band is group 1 start..count",
          parsed["bands"]["cliff"] == (1, 10))
    check("a zero-count group is a real empty range",
          _band([0, 5], [0, 3], 0) == (0, -1))
    check("the first missing TileSet ends the walk (group 9 ignored)",
          len(parsed["counts"]) == 8 and sum(parsed["counts"]) == 85)
    check("the LAT ground groups are bands too",
          parsed["bands"]["rough"] == (11, 26)
          and parsed["bands"]["pave"] == (59, 74))
    check("lat span encloses base tile and 16 LAT ids",
          parsed["lat_by_name"]["rough"] == (11, 58))
    check("lat span orders a LAT set that sits below the ground tile",
          parsed["lat_by_name"]["pave"] == (27, 59))
    check("ramp windows use lat.rs offsets 19/11",
          parsed["lat_by_name"]["ramp_base"] == (75, 94)
          and parsed["lat_by_name"]["ramp_smooth"] == (83, 94))
    check("clear tile is outside every band and LAT window",
          _clear_is_loose(parsed["bands"], parsed["lat"]))

    cached = _cache_theater("snow")
    check("cache resolves snow without the retail INI", cached is not None)
    check("cached snow bands match the measured baseline",
          all(cached["bands"].get(key) == want
              for key, want in SNOW_KNOWN.items()))
    check("cached snow LAT ground bases match the measured baseline",
          all(cached["bands"].get(key, (None, None))[0] == want
              for key, want in SNOW_GROUND_KNOWN.items()))
    check("cached snow lat windows match the measured baseline",
          tuple(cached["lat"]) == SNOW_LAT_KNOWN)
    check("lat_windows returns six windows in fixed order",
          len(cached["lat"]) == 6)
    loose = [name for name in THEATERS
             if _clear_is_loose(_cache_theater(name)["bands"],
                                _cache_theater(name)["lat"])]
    check("clear tile is loose on all four theaters", len(loose) == 4)
    check("bands() exposes the LAT ground groups",
          set(SNOW_GROUND_KNOWN) <= set(bands("snow")))
    ini = _default_ini("snow")
    if os.path.isfile(ini):
        _assert_known("snow", _parse_ini_text(
            open(ini, "rb").read().decode("latin-1"), ini), "selftest")
        checks.append("snow INI re-parses to the frozen baseline")
    else:
        print("selftest: retail INI absent, INI-vs-cache drift check skipped")

    map_text = ("[Preview]\nSize=360,120\n"
                "[Basic]\nName=probe\n"
                "[Map]\nSize=0,0,60,40\nTheater= SNOW\n")
    check("theater_of reads [Map], not [Preview]",
          theater_of(map_text) == "snow")
    check("theater_of normalizes a stray alias spelling",
          theater_of("[Map]\nTheater=Temperat\n") == "temperate")
    expect_exit("theater_of rejects an unknown theater",
                lambda: theater_of("[Map]\nTheater=Lunar\n"))
    expect_exit("theater_of rejects a map with no [Map]",
                lambda: theater_of("[Basic]\nName=x\n"))
    expect_exit("bands() names every path it tried",
                lambda: bands("urban", os.path.join(HERE, "no-such.md.ini")))

    if vm is not None and getattr(vm, "lzokay", None) is not None:
        records = [[10, 5, 49, 0, 4, 0], [11, 5, 418, 0, 4, 0]]
        block = vm.encode_terrain(records, "\n")
        text = "; header\n" + block + "\n[Terrain]\n1=SROCK01\n"
        check("records_of keeps order and the six-field record shape",
              records_of(text) == records)
        swapped = [[10, 5, 50, 0, 8, 0], [11, 5, 418, 0, 4, 0]]
        rewritten = set_records(text, swapped, "\n")
        check("set_records round-trips the payload it encodes",
              _roundtrip_check(rewritten, swapped))
        check("set_records keeps the blank line before the next section",
              "[Terrain]\n" in rewritten and rewritten.endswith("1=SROCK01\n"))
        check("set_records leaves the bytes outside the section alone",
              rewritten.startswith("; header\n")
              and rewritten.endswith("[Terrain]\n1=SROCK01\n"))
        check("record_map keys cells and drops legacy",
              record_map(swapped)[(10, 5)] == (50, 0, 8))
        check("diff_records reports only the moved cell",
              diff_records(records, swapped) == [(10, 5, (49, 0, 4), (50, 0, 8))])

        # Mixed-ending maps are why newline_for_section exists: this is the
        # IceLake shape (LF payload inside a CRLF file) and its mirror.
        lf_file = ("[Basic]\r\nName=x\r\n\r\n"
                   + vm.encode_terrain(records, "\n")
                   + "\r\n[Terrain]\r\n1=SROCK01\r\n")
        check("newline_for_section follows the section, not the file",
              newline_for_section(lf_file, "IsoMapPack5") == "\n"
              and mc.newline_of(lf_file) == "\r\n")
        lf_out = set_records(lf_file, swapped, "\r\n")  # the caller's guess
        # Measure the payload lines only: the blank line before [Terrain] is a
        # boundary byte and keeps whichever style it had.
        lf_crlf, lf_bare = _body_newline_counts(lf_out, "IsoMapPack5")
        check("an LF payload stays LF even when the caller says CRLF",
              lf_crlf == 0 and lf_bare > 0)
        check("the LF rewrite keeps the CRLF bytes around it",
              lf_out.startswith("[Basic]\r\nName=x\r\n\r\n")
              and lf_out.endswith("\r\n[Terrain]\r\n1=SROCK01\r\n"))
        crlf_file = ("[Basic]\nName=x\n\n"
                     + vm.encode_terrain(records, "\r\n")
                     + "\n[Terrain]\n1=SROCK01\n")
        check("newline_for_section answers per section inside one file",
              newline_for_section(crlf_file, "IsoMapPack5") == "\r\n"
              and newline_for_section(crlf_file, "Terrain") == "\n")
        crlf_out = set_records(crlf_file, swapped, "\n")
        crlf_crlf, crlf_bare = _body_newline_counts(crlf_out, "IsoMapPack5")
        check("a CRLF payload stays CRLF even when the caller says LF",
              crlf_crlf > 0 and crlf_bare == 0)
        check("a one-line section falls back to the caller's newline",
              newline_for_section("[Map]\r\nSize=1\r\n[IsoMapPack5]",
                                  "IsoMapPack5") == "\r\n")
    else:
        print("selftest: lzokay absent, terrain codec checks skipped")

    table = cliff_pieces()
    check("cliff table has the twelve canonical patterns", len(table) == 12)
    check("cliff table values are pieces 1..40",
          all(1 <= value <= 40 for value in table.values()))
    for name, value in table.items():
        mask = 0
        for part in name.split("|"):
            mask |= BIT_OF[part]
        plain = piece_candidates(mask)
        full = piece_candidates(mask, lambda _bit: 0xFF)
        check("TABLE %s -> %d is reachable" % (name, value),
              value in plain or value in full)
        check("TABLE %s -> %d is the deterministic pick" % (name, value),
              (plain and plain[0] == value) or (full and full[0] == value))
    for name, variants in PIECE_VARIANTS.items():
        mask = 0
        for part in name.split("|"):
            mask |= BIT_OF[part]
        seen = set(piece_candidates(mask)) | set(
            piece_candidates(mask, lambda _bit: 0xFF))
        check("VARIANTS %s all reachable" % name, set(variants) <= seen)
    reachable = set()
    for mask in range(256):
        reachable.update(piece_candidates(mask, lambda _bit: 0))
        reachable.update(piece_candidates(mask, lambda _bit: 0xFF))
    check("unreachable pieces are really unreachable",
          not (set(UNREACHABLE) & reachable))
    check("every other piece is reachable",
          reachable == set(range(1, 41)) - set(UNREACHABLE))
    check("piece 32 keeps its (1,0) anchor", PIECE_ANCHOR[32] == (1, 0))
    check("N|W is 34 only with an outer neighbour, else 9..11",
          piece_candidates(BIT_OF["N"] | BIT_OF["W"],
                           lambda _bit: 0)[0] == 9
          and piece_candidates(BIT_OF["N"] | BIT_OF["W"],
                               lambda _bit: 0xFF)[0] == 34)
    check("direction bits are the island_passes layout",
          BIT_OF["N"] == 0x80 and BIT_OF["NE"] == 0x01 and BIT_OF["W"] == 0x20)
    check("no piece is selected for an empty mask",
          piece_candidates(0) == ())

    print("selftest: %d checks PASS" % len(checks))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--dump-bands", action="store_true",
                        help="print one theater's bands; needs --theater")
    parser.add_argument("--theater", help=", ".join(THEATERS))
    parser.add_argument("--ini", help="theater INI to parse instead of discovery")
    parser.add_argument("--verify-cache", action="store_true",
                        help="diff the checked-in cache against the retail INI")
    parser.add_argument("--emit-toml", action="store_true",
                        help="print the cache body this code would generate")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.dump_bands:
        if not args.theater:
            parser.error("--dump-bands needs --theater")
        return _dump_bands(args)
    if args.verify_cache:
        return _verify_cache()
    if args.emit_toml:
        return _emit_toml()
    parser.error("nothing to do; pass --selftest, --dump-bands, "
                 "--verify-cache or --emit-toml")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
