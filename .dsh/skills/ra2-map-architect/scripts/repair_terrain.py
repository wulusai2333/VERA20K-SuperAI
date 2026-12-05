#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Repair the terrain a 2x upscale leaves behind: strays, z, shore, lip, ramp.

A map doubled with a naive nearest-neighbour scale keeps every cell but not the
*structure* between cells: records land outside the playfield diamond, a terrace
edge becomes two rows of the same piece, a 2-wide cliff face becomes four rows of
face with no top under it, and a shore band three cells thick turns into a
staircase.  This tool rebuilds those structures from one measured donor instead
of inventing shapes, and every write is gated before the file is touched.

The repairs are independent and composable; they always run in this order:

  --drop-stray          remove records outside ``map_codec.playfield_cells()``
  --normalize-z         fold odd heights onto the map's two real levels
  --shore auto          quantise the shore band into clear land / first water
  --lip auto            rewrite every north-facing cliff lip run, cell by cell
  --ramp auto           cut the opening and stamp the 9x4 slope into it

WHY THE LIP IS PER CELL, NOT PER ROW: a playfield is a diamond, so a terrace
edge is a staircase, not one straight row of cells.  Stamping a horizontal run
puts top pieces where there is no plateau behind them ("a face with no top",
mirrored); this tool therefore walks the *lip cells* -- floor cells with terrace
directly north -- groups them into 8-connected runs, and writes each run's two
rows on their own coordinates.  Only north-facing lips are rewritten; cells that
face east or west are counted and reported, never touched.

WHY THE DUPLICATE PAIR IS SWEPT: a 2x upscale duplicates the pair itself, so the
old face sits one row under the new one and the old top one row above it.  Both
are cleared (their z kept: the old face becomes floor, the old top plateau), or
the map keeps two layers of lip under a freshly written one.  "Is this a cliff
piece" therefore covers BOTH piece families -- the theater bands and the lip
family 900..908, which no band lists -- which is why a band-only test left the
duplicate rows invisible.

WHY THE RAMP IS AUTO-PLACED: it needs nine lip cells in one row and five rows of
terrace above them.  Those exist only on a staircase tread that is at least nine
wide, which is a property of the map, not something the operator should hunt for
by hand.  --ramp auto picks the window closest to the lip's own centre (a window
in the middle of the cliff front, not at one end); --ramp X next to an explicit
--cliff-run stays available for a deliberate placement.

WHY THIS ORDER: the shore step must not run after the lip step.  A shore tile on
a cliff face would be turned into flat ground while the top row above it stays
at the terrace height, which is exactly the "step with no face" defect; the lip
and ramp are written last so they win.

WHY THE TEMPLATE IS DATA, NOT CODE: ``references/cliff-run-template.toml`` holds
cells read out of a working 1x map (the two lip rows at y=48/49, x=147..161 and
the ramp at x=176..184, y=44..47).  The middle of that lip is strictly period 2
in the absolute x, which is what lets it be extended to any length.  The ramp's
row heights are NOT flat per row: only the middle five columns descend one level
per row, and the shoulder columns are the cut faces on either side (z=5 then
z=1).  So the script copies ``cells`` verbatim and never re-derives a height; the
``profile`` field only describes the middle channel and is used as a check.

CLI:
  python repair_terrain.py --src in.yrm --out out.yrm \\
      [--drop-stray] [--normalize-z] [--shore auto|off] \\
      [--lip auto] [--ramp auto|X_CENTER] \\
      [--cliff-run <face_y>:<x0>:<x1>] \\
      [--name "<ASCII display name>"] [--dry-run] \\
      [--verify --before <src>] [--selftest]

Every gate runs before the file is written (exit 2, nothing written): cell set
equals the playfield after --drop-stray, z set inside {z_lo, z_hi} after
--normalize-z, no shore tile left after --shore, every lip run longer than the
caps matches the template cell for cell with the caps on its ends and no top
without a face directly south, the ramp window matches the template cell for
cell with a one-level middle channel, its terrace row at z_hi and its opening
row at z_lo, and no start's 4x4 deploy yard under the ramp.

    python repair_terrain.py --selftest
    python repair_terrain.py --src in.yrm --out out.yrm --drop-stray \\
        --normalize-z --shore auto --lip auto --ramp auto \\
        --name "Super AI Ice Lake 1v7 x2 FIXED"
"""
import argparse
import collections
import contextlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402

try:
    import theater_terrain as tt  # noqa: E402  a sibling skill script
except ImportError as exc:  # a missing neighbour is fatal, not a soft skip
    print("repair_terrain: FAIL cannot import theater_terrain.py next to this "
          "script (%s)" % exc, file=sys.stderr)
    raise SystemExit(2)

vm = mc.vm

SKILL_DIR = os.path.dirname(HERE)
TEMPLATE_PATH = os.path.join(SKILL_DIR, "references", "cliff-run-template.toml")

#: 4-connectivity, used by the z-block walk: a height block is a real region,
#: not a diagonal smear, so its cells must move together.
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))

#: Shore decisions may look this far out before giving up.  A shore cell whose
#: whole 64-cell ring is transition pieces is not a transition, it is a bug.
MAX_SHORE_RADIUS = 64

#: The two sides of the shore band.  Land is the theater ClearTile and water is
#: the first tile of the water band (format_shore.py's convention: ClearTile is
#: outside every LAT window, so the load-time rewrite leaves it alone).
SHORE_LAND = "land"
SHORE_WATER = "water"

#: The three cliff *face* groups.  Rewriting one without the top row above it is
#: what leaves the black hole this tool exists to remove, so every gate treats
#: them as one family.
CLIFF_FAMILY = ("cliff", "water_cliff", "cliff_ramp")

#: The lip template's own piece tiles (snow's lip family, used by the donor).
#: They are NOT in any theater band, which is why a band-only "is this a cliff
#: piece" test cannot see them.
LIP_PIECE_TILES = frozenset(range(900, 909))


def fail(msg):
    print("repair_terrain: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)


def _note(problems, message):
    """Collect a gate failure, capped: one bad row must not print 400 lines."""
    if len(problems) < 40:
        problems.append(message)


def _in_band(tile, band):
    low, high = band
    return low <= tile <= high


class Pieces:
    """Predicate for "is this tile a cliff piece", across both families.

    A snow map has two: the theater bands (``CliffSet``/``WaterCliffs``/
    ``CliffRamps``) and the lip family (900..908 plus whatever the template
    names).  A 2x upscale duplicates whichever was there, so a band-only test
    leaves the duplicated lip row invisible to the cleanup and to every gate --
    that is exactly how two top rows survive under a freshly written one.
    """

    def __init__(self, spans, tiles):
        self.spans = tuple(spans)
        self.tiles = frozenset(tiles)

    def __contains__(self, tile):
        if tile in self.tiles:
            return True
        return any(low <= tile <= high for low, high in self.spans)


def piece_family(bands):
    """``Pieces`` for this theater: the band spans plus the template's tiles.

    The ClearTile is removed from the set on purpose: the ramp template's corner
    cells are ClearTile, and letting it in would make every floor cell a cliff
    piece.
    """
    data = template()
    lip, ramp = data["lip"], data["ramp"]
    tiles = set(LIP_PIECE_TILES)
    for cell in lip["top_cells"] + lip["face_cells"]:
        tiles.add(cell[1])
    for cell in ramp["cells"]:
        tiles.add(cell[2])
    tiles.discard(int(bands["clear"]))
    return Pieces([bands[name] for name in CLIFF_FAMILY], tiles)


# ------------------------------------------------------------------ template
_CACHED = {}


def load_template(path=TEMPLATE_PATH):
    """Parse and self-check the donor template; a bad template must not run.

    The middle-period claim is verified here rather than trusted: if the literal
    donor rows do not follow the parity rule, the "extend to any length" premise
    is false and every longer run would be invented, not copied.
    """
    try:
        import tomllib
    except ImportError:  # python < 3.11; the repo asks for 3.11+
        fail("reading %s needs tomllib (python 3.11+)" % path)
    if not os.path.isfile(path):
        fail("no cliff-run template at %s" % path)
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, ValueError) as exc:
        fail("cannot parse %s: %s" % (path, exc))
    if data.get("schema") != 1:
        fail("%s has schema=%r, expected 1" % (path, data.get("schema")))
    lip = data.get("lip")
    ramp = data.get("ramp")
    if not lip or not ramp:
        fail("%s needs both [lip] and [ramp]" % path)

    total = len(lip["top_cells"])
    if len(lip["face_cells"]) != total:
        fail("%s: top_cells has %d cells, face_cells has %d"
             % (path, total, len(lip["face_cells"])))
    caps = lip["left_cap_len"] + lip["right_cap_len"]
    if caps + lip["period"] > total:
        fail("%s: caps %d + period %d exceed the %d literal cells"
             % (path, caps, lip["period"], total))
    for index in range(lip["left_cap_len"], total - lip["right_cap_len"]):
        top_x, top_tile, top_sub = lip["top_cells"][index][:3]
        face_x, face_tile, face_sub = lip["face_cells"][index][:3]
        if top_x != face_x:
            fail("%s: top_cells[%d] is x=%d but face_cells[%d] is x=%d"
                 % (path, index, top_x, index, face_x))
        want_top = 0 if top_x % 2 else 1
        want_face = 2 if top_x % 2 else 3
        if (top_tile, top_sub) != (lip["period_tile"], want_top):
            fail("%s: top_cells[%d] at x=%d is (%d,%d), the period rule says "
                 "(%d,%d)" % (path, index, top_x, top_tile, top_sub,
                              lip["period_tile"], want_top))
        if (face_tile, face_sub) != (lip["period_tile"], want_face):
            fail("%s: face_cells[%d] at x=%d is (%d,%d), the period rule says "
                 "(%d,%d)" % (path, index, face_x, face_tile, face_sub,
                              lip["period_tile"], want_face))

    width, rows = ramp["width"], ramp["rows"]
    if width < 1 or rows < 1:
        fail("%s: ramp is %dx%d" % (path, width, rows))
    if len(ramp["cells"]) != width * rows:
        fail("%s: ramp has %d cells, %dx%d needs %d"
             % (path, len(ramp["cells"]), width, rows, width * rows))
    seen = set()
    for dx, dy, tile, sub, z in ramp["cells"]:
        if not (0 <= dx < width and 0 <= dy < rows):
            fail("%s: ramp cell (dx=%d, dy=%d) is outside the %dx%d unit"
                 % (path, dx, dy, width, rows))
        if (dx, dy) in seen:
            fail("%s: ramp cell (dx=%d, dy=%d) appears twice" % (path, dx, dy))
        seen.add((dx, dy))
        if not 0 <= z <= 255:
            fail("%s: ramp cell (dx=%d, dy=%d) has z=%d" % (path, dx, dy, z))
    if width < 5:
        fail("%s: ramp width %d leaves no middle channel" % (path, width))
    channel = [ramp_z(ramp, dy) for dy in range(rows)]
    if channel != list(ramp["profile"]):
        fail("%s: middle channel z is %s but profile=[%s]"
             % (path, channel, ", ".join(str(value) for value in
                                         ramp["profile"])))
    return {"lip": lip, "ramp": ramp}


def template():
    if "data" not in _CACHED:
        _CACHED["data"] = load_template()
    return _CACHED["data"]


def is_period_cell(lip, x):
    """``(top_tile, top_sub, face_tile, face_sub)`` for one middle column.

    The parity is read off the ABSOLUTE x, not the offset inside the run: that
    is the property the donor proves, and it keeps the seam between two runs,
    or between a run and the map's own lip, aligned.
    """
    return (lip["period_tile"], 0 if x % 2 else 1,
            lip["period_tile"], 2 if x % 2 else 3)


def cliff_cells(lip, x0, x1):
    """``[(x, top_tile, top_sub, face_tile, face_sub)]`` for x0..x1 inclusive.

    Left cap = literal cells 0..left_cap_len-1, right cap = the literal last
    cell, middle = the period-2 rule.  The two caps cannot overlap because the
    run length is gated at ``left_cap_len + right_cap_len + period``.
    """
    n = x1 - x0 + 1
    cells = []
    for index, x in enumerate(range(x0, x1 + 1)):
        if index < lip["left_cap_len"]:
            top, face = lip["top_cells"][index], lip["face_cells"][index]
            cells.append((x, top[1], top[2], face[1], face[2]))
        elif index >= n - lip["right_cap_len"]:
            top, face = lip["top_cells"][-1], lip["face_cells"][-1]
            cells.append((x, top[1], top[2], face[1], face[2]))
        else:
            cells.append((x,) + is_period_cell(lip, x))
    return cells


def ramp_z(ramp, dy):
    """The one height the ramp's middle channel holds on row ``dy``."""
    width = ramp["width"]
    heights = {cell[4] for cell in ramp["cells"]
               if cell[1] == dy and 2 <= cell[0] <= width - 3}
    if len(heights) != 1:
        fail("ramp row dy=%d has middle-channel z %s, expected one value"
             % (dy, sorted(heights)))
    return heights.pop()


# ---------------------------------------------------------------------- grid
class Grid:
    """One terrain record per cell, addressable by ``(x, y)``.

    The list order is the source ``[IsoMapPack5]`` order.  The engine reads the
    payload as a sparse cell set, but re-ordering 160k records would make every
    diff unreadable, so writes mutate in place and a new cell is appended.
    """

    def __init__(self, records):
        self.records = [list(record) for record in records]
        self.index = {(record[0], record[1]): record
                      for record in self.records}

    def get(self, x, y):
        return self.index.get((x, y))

    def put(self, x, y, tile, sub, z):
        record = self.index.get((x, y))
        if record is None:
            record = [x, y, tile, sub, z, 0]
            self.records.append(record)
            self.index[(x, y)] = record
        else:
            record[2], record[3], record[4] = tile, sub, z
        return record

    def cells(self):
        return set(self.index)


def grid_from(records, label):
    """Grid plus the duplicate-cell gate: two records for one cell is a bug."""
    grid = Grid(records)
    if len(grid.index) != len(grid.records):
        counts = collections.Counter((r[0], r[1]) for r in grid.records)
        dup = sorted(cell for cell, count in counts.items() if count > 1)
        fail("%s has %d record(s) for %d cell(s); first duplicate %s"
             % (label, len(grid.records), len(grid.index), dup[0]))
    return grid


# ------------------------------------------------------------------- actions
def action_drop_stray(grid, playfield):
    """Drop every record whose cell the engine will not accept."""
    kept = [record for record in grid.records
            if (record[0], record[1]) in playfield]
    dropped = len(grid.records) - len(kept)
    grid.records = kept
    grid.index = {(record[0], record[1]): record for record in kept}
    return dropped


def cell_set_problems(grid, playfield):
    """The postcondition of --drop-stray: exactly the playfield, no more."""
    problems = []
    got = grid.cells()
    extra = got - playfield
    missing = playfield - got
    if extra:
        _note(problems, "%d record(s) outside the playfield, first %s"
              % (len(extra), min(extra)))
    if missing:
        _note(problems, "%d playfield cell(s) have no record, first %s"
              % (len(missing), min(missing)))
    return problems


def z_levels(records):
    """``(z_lo, z_hi, ranked)`` from the whole map's height histogram.

    z_lo is the most common height (the floor: it is most of any iso map) and
    z_hi the runner-up (the terrace).  Ordering the pair by value keeps the
    names meaningful; an equal count goes to the lower value so the answer does
    not depend on dict order.
    """
    counts = collections.Counter(record[4] for record in records)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    if len(ranked) == 1:
        return ranked[0][0], ranked[0][0], ranked
    return (min(ranked[0][0], ranked[1][0]),
            max(ranked[0][0], ranked[1][0]), ranked)


def same_z_components(grid, z_value):
    """4-connected blocks of ``z_value``; the unit --normalize-z moves."""
    cells = {cell for cell, record in grid.index.items() if record[4] == z_value}
    seen, components = set(), []
    for start in sorted(cells):
        if start in seen:
            continue
        stack, component = [start], []
        while stack:
            cell = stack.pop()
            if cell in seen:
                continue
            seen.add(cell)
            component.append(cell)
            for dx, dy in STEPS:
                other = (cell[0] + dx, cell[1] + dy)
                if other in cells and other not in seen:
                    stack.append(other)
        components.append(component)
    return components


def action_normalize_z(grid):
    """Fold every other height onto the nearest of the two real levels.

    The unit is the connected block, not the cell: a lone cell lifted out of a
    block would leave a one-cell dent that no cliff piece covers.  An exact tie
    (a block halfway between floor and terrace) goes UP, because a block pushed
    down would sit against a terrace with a 4-high step and no face -- the
    defect this tool exists to remove.
    """
    lo, hi, ranked = z_levels(grid.records)
    odd = sorted({record[4] for record in grid.records} - {lo, hi})
    moved = blocks = 0
    for z_value in odd:
        target = lo if abs(z_value - lo) < abs(z_value - hi) else hi
        for component in same_z_components(grid, z_value):
            blocks += 1
            for x, y in component:
                grid.index[(x, y)][4] = target
                moved += 1
    return lo, hi, ranked, moved, blocks


def z_set_problems(grid, lo, hi, exclude=()):
    """The --normalize-z postcondition, scoped past a stamped ramp.

    The ramp's own cells carry the donor's 5/4/3/2/1 profile, so they are the
    one place a map is *supposed* to hold a height between the two levels; the
    caller passes them as ``exclude``.
    """
    problems = []
    outside = sorted({record[4] for cell, record in grid.index.items()
                      if cell not in exclude and record[4] not in (lo, hi)})
    if outside:
        _note(problems, "z %s survives outside {%d, %d}"
              % (outside[:6], lo, hi))
    return problems


def window_cells(face_y, window, ramp):
    """Cells a ramp owns: its four rows plus the opening row."""
    if window is None or face_y is None:
        return set()
    return {(x, y) for x in range(window[0], window[1] + 1)
            for y in range(face_y - ramp["rows"], face_y + 1)}


def ring(radius):
    """Cells at Chebyshev distance exactly ``radius`` from the origin."""
    if radius < 1:
        return ()
    out = []
    for dx in range(-radius, radius + 1):
        out.append((dx, -radius))
        out.append((dx, radius))
    for dy in range(-radius + 1, radius):
        out.append((-radius, dy))
        out.append((radius, dy))
    return tuple(out)


def shore_plan(grid, playfield, bands, zmap):
    """``{cell: (tile, z)}`` for every shore cell, decided ring by ring.

    ``zmap`` converts the deciding cell's height into the final level (identity
    when --normalize-z already ran, nearest-level when re-checking a whole map).
    Decisions are computed from the untouched grid and applied afterwards: in
    place rewriting would let a rewritten cell decide its own neighbour's side,
    which is how a 3-row band collapses into a staircase.
    """
    shore_lo, shore_hi = bands["shore"]
    water_lo, water_hi = bands["water"]
    clear = int(bands["clear"])
    shore_cells = sorted(cell for cell, record in grid.index.items()
                         if shore_lo <= record[2] <= shore_hi
                         and cell in playfield)
    plan = {}
    for cell in shore_cells:
        x, y = cell
        side, chosen = None, None
        for radius in range(1, MAX_SHORE_RADIUS + 1):
            water = land = None
            for dx, dy in ring(radius):
                other = grid.index.get((x + dx, y + dy))
                if other is None:
                    continue
                tile = other[2]
                if shore_lo <= tile <= shore_hi:
                    continue  # still transition: keep looking outward
                if water_lo <= tile <= water_hi:
                    if water is None:
                        water = other
                elif land is None:
                    land = other
            if water is not None:
                # Same-ring water wins: a shore on the waterline is a coast,
                # and a coast drawn as land looks like a wall in the sea.
                side, chosen = SHORE_WATER, water
                break
            if land is not None:
                side, chosen = SHORE_LAND, land
                break
        if side is None:
            fail("shore cell (%d, %d) has no non-transition cell within %d "
                 "rings; it is a shore tile with no coast"
                 % (x, y, MAX_SHORE_RADIUS))
        tile = clear if side == SHORE_LAND else water_lo
        plan[cell] = (tile, zmap(chosen[4]))
    return plan


def action_shore(grid, playfield, bands):
    """Quantise the shore band: land -> ClearTile, water -> first water tile."""
    plan = shore_plan(grid, playfield, bands, lambda z: z)
    water = land = 0
    for (x, y), (tile, z) in plan.items():
        grid.put(x, y, tile, 0, z)
        if tile == int(bands["clear"]):
            land += 1
        else:
            water += 1
    return plan, land, water


def shore_problems(grid, bands):
    problems = []
    low, high = bands["shore"]
    left = [cell for cell, record in grid.index.items()
            if low <= record[2] <= high]
    if left:
        _note(problems, "%d shore tile(s) survive, first %s"
              % (len(left), sorted(left)[0]))
    return problems


def action_cliff_run(grid, bands, lip, segment):
    """Rewrite the lip's two rows across the segment, then clear stale faces.

    Row ``face_y-1`` becomes the top pieces at ``top_z`` and row ``face_y`` the
    face pieces at ``face_z``.  Row ``face_y+1`` is where a 2x upscale leaves a
    second copy of the face: a cliff-family tile there would be a face with no
    top behind it, so it becomes plain floor.
    """
    face_y, x0, x1 = segment
    clear = int(bands["clear"])
    pieces = piece_family(bands)
    cells = cliff_cells(lip, x0, x1)
    for x, top_tile, top_sub, face_tile, face_sub in cells:
        grid.put(x, face_y - 1, top_tile, top_sub, lip["top_z"])
        grid.put(x, face_y, face_tile, face_sub, lip["face_z"])
    cleared = 0
    for x in range(x0, x1 + 1):
        record = grid.get(x, face_y + 1)
        if record is not None and record[2] in pieces:
            grid.put(x, face_y + 1, clear, 0, lip["face_z"])
            cleared += 1
    return {"x": (x0, x1), "face_y": face_y, "cells": 2 * len(cells),
            "cleared": cleared, "top_z": lip["top_z"],
            "face_z": lip["face_z"]}


def cliff_problems(grid, bounds, lip, bands, segment, window, lo):
    """Every --cliff-run gate, evaluated on the grid as it stands.

    ``window`` is the ramp opening, when one was cut: the ramp owns both lip
    rows inside it (its own gate checks them cell for cell), so the lip is only
    required there to have become flat floor.
    """
    problems = []
    face_y, x0, x1 = segment
    n = x1 - x0 + 1
    need = lip["left_cap_len"] + lip["right_cap_len"] + lip["period"]
    if n < need:
        _note(problems, "cliff run x=%d..%d is %d cell(s); the template needs "
              "%d (left_cap %d + right_cap %d + period %d)"
              % (x0, x1, n, need, lip["left_cap_len"], lip["right_cap_len"],
                 lip["period"]))
    for x in range(x0, x1 + 1):
        for y in (face_y - 1, face_y, face_y + 1):
            if not vm.in_playfield(bounds, x, y):
                _note(problems, "cliff run cell (%d, %d) is outside the "
                      "playfield" % (x, y))
    clear = int(bands["clear"])
    opening = set(range(window[0], window[1] + 1)) if window else set()
    for x, top_tile, top_sub, face_tile, face_sub in cliff_cells(lip, x0, x1):
        face = grid.get(x, face_y)
        if x in opening:
            if face is None or (face[2], face[3], face[4]) != (clear, 0, lo):
                _note(problems, "opening floor cell (%d, %d) is %r, expected "
                      "(%d, 0, %d)"
                      % (x, face_y, None if face is None else face[2:5],
                         clear, lo))
            continue
        top = grid.get(x, face_y - 1)
        if top is None or (top[2], top[3], top[4]) != (top_tile, top_sub,
                                                       lip["top_z"]):
            _note(problems, "top cell (%d, %d) is %r, expected (%d, %d, %d)"
                  % (x, face_y - 1, None if top is None else top[2:5],
                     top_tile, top_sub, lip["top_z"]))
        if face is None or (face[2], face[3], face[4]) != (
                face_tile, face_sub, lip["face_z"]):
            _note(problems, "face cell (%d, %d) is %r, expected (%d, %d, %d)"
                  % (x, face_y, None if face is None else face[2:5],
                     face_tile, face_sub, lip["face_z"]))
    pieces = piece_family(bands)
    for x in range(x0, x1 + 1):
        record = grid.get(x, face_y + 1)
        if record is not None and record[2] in pieces:
            _note(problems, "row %d still carries cliff tile %d at x=%d"
                  % (face_y + 1, record[2], x))
    return problems


def start_cells(text):
    """Start cells from ``[Waypoints]``, same read as add_wall/format_shore."""
    cells = []
    for row in mc.section_rows(text, "Waypoints"):
        key, _, packed = row.partition("=")
        if key.strip().isdigit() and packed.strip().isdigit():
            cells.append(vm.unpack_cell(int(packed)))
    return cells


# --------------------------------------------------------------------- lip
#: A lip run is grouped with 8-adjacency.  A terrace edge is a staircase, and on
#: a staircase diagonal contact IS continuity: 4-adjacency would cut one edge
#: into a dozen runs and then leave the short ones unrepaired.  On the x2
#: IceLake map 8-adjacency happens to yield the same 23 runs as 4, because the
#: 2x scale spaces the treads by two rows; the grouping must not rely on that.
LIP_ADJACENCY = 8
LIP_OFFSETS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if dx or dy)


def yard_covered(starts, cells):
    """The start whose 4x4 deploy yard a cell set hits, or None.

    A yard deploys at cell-(1,1), so a start owns the 4x4 from there
    (add_wall.py:104-110 uses the same rule for its wall footprint).
    """
    for cell in starts:
        yard = {(cell[0] - 1 + i, cell[1] - 1 + j)
                for i in range(4) for j in range(4)}
        if yard & cells:
            return cell
    return None


def lip_cells(grid, playfield, lo, hi):
    """Cells at the floor height with terrace directly north of them.

    That is the whole definition of a north-facing lip: the piece at ``(x, y)``
    is the face, and ``(x, y-1)`` is the top it holds up.  East- and west-facing
    lips are intentionally not returned -- see :func:`side_lip_cells`.
    """
    cells = []
    for cell in playfield:
        record = grid.get(cell[0], cell[1])
        if record is None or record[4] != lo:
            continue
        north = grid.get(cell[0], cell[1] - 1)
        if north is not None and north[4] == hi:
            cells.append(cell)
    return sorted(cells)


def lip_components(cells):
    """8-connected runs of lip cells, each sorted by (x, y).

    A staircase edge reads as one run per tread; sorting by x puts the caps on
    the tread's ends, which is where the donor's own caps sit.
    """
    pool = set(cells)
    seen, runs = set(), []
    for start in sorted(pool):
        if start in seen:
            continue
        stack, run = [start], []
        while stack:
            cell = stack.pop()
            if cell in seen:
                continue
            seen.add(cell)
            run.append(cell)
            for dx, dy in LIP_OFFSETS:
                other = (cell[0] + dx, cell[1] + dy)
                if other in pool and other not in seen:
                    stack.append(other)
        runs.append(sorted(run))
    return runs


def lip_min_length(lip):
    """Shortest run that can carry both caps and a period cell.

    Shorter runs are still *repaired* (they are broken lip either way); they
    just cannot afford the cap pair and use period pieces all the way, which is
    self-consistent -- the caps are ends decoration, not structure.
    """
    return (lip["left_cap_len"] + lip["right_cap_len"] + lip["period"])


def lip_plan(lip, runs):
    """``(processed, skipped)``; processed is a list of per-cell expectations.

    Each expectation is ``(x, y, top_tile, top_sub, face_tile, face_sub)``.
    A run at least :func:`lip_min_length` long gets the donor's caps on its
    first ``left_cap_len`` cells and its last cell; every shorter run is period
    pieces throughout (a lone cell is still a valid face + top pair, so nothing
    is skipped -- ``skipped`` stays for callers and the report).
    """
    need = lip_min_length(lip)
    processed, skipped = [], []
    for run in runs:
        ordered = sorted(run)
        if not ordered:
            continue
        total = len(ordered)
        capped = total >= need
        cells = []
        for index, (x, y) in enumerate(ordered):
            if capped and index < lip["left_cap_len"]:
                top = lip["top_cells"][index]
                face = lip["face_cells"][index]
                cells.append((x, y, top[1], top[2], face[1], face[2]))
            elif capped and index >= total - lip["right_cap_len"]:
                top = lip["top_cells"][-1]
                face = lip["face_cells"][-1]
                cells.append((x, y, top[1], top[2], face[1], face[2]))
            else:
                cells.append((x, y) + is_period_cell(lip, x))
        processed.append(cells)
    return processed, skipped


def action_lip(grid, playfield, bands, lip, lo, hi):
    """Rewrite every north-facing lip run: one face cell, one top cell each.

    A 2x upscale duplicates the *pair*, so the leftover rows are the old face
    directly south (``(x, y+1)``) and the old top directly above the new one
    (``(x, y-2)``).  Both are cleared, with the cell's own z kept: the old face
    becomes floor and the old top becomes plateau.  Cells this run writes are
    excluded from the sweep -- a neighbouring run's correct pair must survive.
    """
    runs = lip_components(lip_cells(grid, playfield, lo, hi))
    processed, skipped = lip_plan(lip, runs)
    clear = int(bands["clear"])
    pieces = piece_family(bands)
    written = set()
    for cells in processed:
        for x, y, _top_tile, _top_sub, _face_tile, _face_sub in cells:
            written.add((x, y))
            written.add((x, y - 1))
    cleared = 0
    for cells in processed:
        for x, y, top_tile, top_sub, face_tile, face_sub in cells:
            grid.put(x, y, face_tile, face_sub, lo)
            grid.put(x, y - 1, top_tile, top_sub, hi)
    for cells in processed:
        for x, y, _top_tile, _top_sub, _face_tile, _face_sub in cells:
            for cell in ((x, y + 1), (x, y - 2)):
                if cell in written:
                    continue
                record = grid.get(cell[0], cell[1])
                if record is not None and record[2] in pieces:
                    grid.put(cell[0], cell[1], clear, 0, record[4])
                    cleared += 1
    return processed, skipped, cleared


def lip_problems(grid, bands, lip, processed, window, lo, hi):
    """Every --lip gate, evaluated on the grid as it stands.

    ``window`` is the ramp opening: the ramp owns both rows inside it, so those
    cells are exempt (its own gate checks them cell for cell).
    """
    problems = []
    exempt = set(window)
    pieces = piece_family(bands)
    for cells in processed:
        for x, y, top_tile, top_sub, face_tile, face_sub in cells:
            if (x, y) in exempt:
                continue
            face = grid.get(x, y)
            if face is None or (face[2], face[3], face[4]) != (face_tile,
                                                               face_sub, lo):
                _note(problems, "lip face cell (%d, %d) is %r, expected "
                      "(%d, %d, %d)"
                      % (x, y, None if face is None else face[2:5],
                         face_tile, face_sub, lo))
            top = grid.get(x, y - 1)
            if top is None or (top[2], top[3], top[4]) != (top_tile, top_sub,
                                                           hi):
                _note(problems, "lip top cell (%d, %d) is %r, expected "
                      "(%d, %d, %d)"
                      % (x, y - 1, None if top is None else top[2:5],
                         top_tile, top_sub, hi))
            # A top with no face directly south, or a face with no top directly
            # north, is the dangling half of a lip; both are the same defect.
            down = grid.get(x, y)
            if top is not None and top[4] == hi and (
                    down is None or down[4] != lo):
                _note(problems, "top cell (%d, %d) has no floor face directly "
                      "south" % (x, y - 1))
            # The 2x duplicate leaves a whole second pair: an old face directly
            # under the new one and an old top directly above it.  Either one
            # still holding a cliff piece means the lip is still two layers.
            for cell in ((x, y + 1), (x, y - 2)):
                if cell in exempt:
                    continue
                record = grid.get(cell[0], cell[1])
                if record is not None and record[2] in pieces:
                    _note(problems, "stale %s pair cell (%d, %d) still holds "
                          "cliff tile %d"
                          % ("face" if cell[1] == y + 1 else "top",
                             cell[0], cell[1], record[2]))
    # A run long enough for the caps must start and end on them; a shorter run
    # must be period pieces all the way (the caps are ends decoration, and a
    # two-cell stub has no ends to decorate).
    need = lip_min_length(lip)
    for cells in processed:
        if not cells:
            continue
        if len(cells) < need:
            for x, y, top_tile, top_sub, face_tile, face_sub in cells:
                want = is_period_cell(lip, x)
                if (top_tile, top_sub, face_tile, face_sub) != want:
                    _note(problems, "short run cell (%d, %d) is %r, the "
                          "period rule says %r"
                          % (x, y, (top_tile, top_sub, face_tile, face_sub),
                             want))
                    break
            continue
        for index in range(min(lip["left_cap_len"], len(cells))):
            x, y, top_tile, top_sub, face_tile, face_sub = cells[index]
            cap_top = lip["top_cells"][index]
            cap_face = lip["face_cells"][index]
            want = (cap_top[1], cap_top[2], cap_face[1], cap_face[2])
            if (top_tile, top_sub, face_tile, face_sub) != want:
                _note(problems, "run through (%d, %d) does not start with cap "
                      "%d: %r" % (x, y, index, want))
                break
        x, y, top_tile, top_sub, face_tile, face_sub = cells[-1]
        cap_top = lip["top_cells"][-1]
        cap_face = lip["face_cells"][-1]
        want = (cap_top[1], cap_top[2], cap_face[1], cap_face[2])
        if (top_tile, top_sub, face_tile, face_sub) != want:
            _note(problems, "run through (%d, %d) does not end with the right "
                  "cap: %r" % (x, y, want))
    return problems


def side_lip_cells(grid, playfield, lo, hi, north):
    """Lip cells facing east or west; reported, never rewritten."""
    east, west = [], []
    for cell in sorted(playfield):
        if cell in north:
            continue
        record = grid.get(cell[0], cell[1])
        if record is None or record[4] != lo:
            continue
        east_record = grid.get(cell[0] + 1, cell[1])
        west_record = grid.get(cell[0] - 1, cell[1])
        if east_record is not None and east_record[4] == hi:
            east.append(cell)
        if west_record is not None and west_record[4] == hi:
            west.append(cell)
    return east, west


def _span(cells):
    """Compact ``x=..|y=..`` description of a cell list, for the report."""
    if not cells:
        return "none"
    xs = [cell[0] for cell in cells]
    ys = [cell[1] for cell in cells]
    if min(xs) == max(xs) and min(ys) == max(ys):
        return "(%d,%d)" % (xs[0], ys[0])
    return "x=%d..%d y=%d..%d" % (min(xs), max(xs), min(ys), max(ys))


# --------------------------------------------------------------------- ramp
def ramp_candidates(grid, lip_set, starts, ramp, hi):
    """``[(left, face_y, thickness)]`` windows the lip can carry a ramp on.

    A window needs ``width`` north-facing lip cells on one row, ``rows+1`` rows
    of terrace above them (so the top of the slope leans on the plateau, not on
    air), and must not cover any start's 4x4 deploy yard.
    """
    width, rows = ramp["width"], ramp["rows"]
    by_row = collections.defaultdict(set)
    for x, y in lip_set:
        by_row[y].add(x)
    out = []
    for face_y in sorted(by_row):
        columns = by_row[face_y]
        if len(columns) < width:
            continue
        for left in range(min(columns), max(columns) - width + 2):
            if not all((x, face_y) in lip_set
                       for x in range(left, left + width)):
                continue
            if not all(grid.get(x, face_y - depth) is not None
                       and grid.get(x, face_y - depth)[4] == hi
                       for x in range(left, left + width)
                       for depth in range(1, rows + 2)):
                continue
            window = window_cells(face_y, (left, left + width - 1), ramp)
            if yard_covered(starts, window) is not None:
                continue
            thickness = 0
            while all(grid.get(x, face_y - 1 - thickness) is not None
                      and grid.get(x, face_y - 1 - thickness)[4] == hi
                      for x in range(left, left + width)):
                thickness += 1
            out.append((left, face_y, thickness))
    return out


def pick_ramp_window(candidates, lip_set, ramp):
    """The window nearest the lip's own centre, then the deepest terrace.

    "Most central" is measured against the north-facing lip cells, not the whole
    map: the lip is a band on one side of the playfield, so the map's centroid
    would always prefer the southernmost tread instead of the middle of the run.
    """
    if not candidates:
        return None
    if not lip_set:
        return None
    centre_x = sum(cell[0] for cell in lip_set) / float(len(lip_set))
    centre_y = sum(cell[1] for cell in lip_set) / float(len(lip_set))
    half_w = ramp["width"] // 2
    half_h = ramp["rows"] // 2

    def key(item):
        left, face_y, thickness = item
        dx = left + half_w - centre_x
        dy = face_y - half_h - centre_y
        return (dx * dx + dy * dy, -thickness, face_y, left)

    return min(candidates, key=key)


def select_ramp_window(grid, playfield, lip, starts, ramp, lo, hi):
    """``(face_y, (left, right), thickness)`` or fail() with a clear reason."""
    north = set(lip_cells(grid, playfield, lo, hi))
    candidates = ramp_candidates(grid, north, starts, ramp, hi)
    best = pick_ramp_window(candidates, north, ramp)
    if best is None:
        fail("no %d-wide north-facing lip run has %d rows of terrace above it "
             "that is clear of every start's deploy yard; --ramp auto has "
             "nothing to stand on" % (ramp["width"], ramp["rows"] + 1))
    left, face_y, thickness = best
    return face_y, (left, left + ramp["width"] - 1), thickness


def action_ramp(grid, bands, ramp, face_y, window, z_lo):
    """Stamp the 9x4 slope into the opening that was cut for it.

    The four rows go at ``face_y-rows .. face_y-1`` with the template's own
    absolute z (only the middle five columns descend one level per row; the
    shoulder columns are the cut faces).  Row ``face_y`` inside the window is
    the opening itself: the face that was there is gone, so it is plain floor
    at the floor height.
    """
    left, right = window
    clear = int(bands["clear"])
    for dx, dy, tile, sub, z in ramp["cells"]:
        grid.put(left + dx, face_y - ramp["rows"] + dy, tile, sub, z)
    for x in range(left, right + 1):
        grid.put(x, face_y, clear, 0, z_lo)
    return {"window": (left, right), "rows": (face_y - ramp["rows"], face_y),
            "cells": len(ramp["cells"]) + (right - left + 1)}


def ramp_problems(grid, bounds, bands, ramp, face_y, window, starts, lo, hi):
    """Every --ramp gate: template cells, channel, terrace, floor, no residue."""
    problems = []
    left, right = window
    width, rows = ramp["width"], ramp["rows"]
    if right - left + 1 != width:
        _note(problems, "ramp window x=%d..%d is %d wide, template is %d"
              % (left, right, right - left + 1, width))
    for x in range(left, right + 1):
        for y in range(face_y - rows - 1, face_y + 1):
            if not vm.in_playfield(bounds, x, y):
                _note(problems, "ramp cell (%d, %d) is outside the playfield"
                      % (x, y))
    clear = int(bands["clear"])
    expected = {}
    for dx, dy, tile, sub, z in ramp["cells"]:
        expected[(left + dx, face_y - rows + dy)] = (tile, sub, z)
    for (x, y), want in expected.items():
        record = grid.get(x, y)
        if record is None or (record[2], record[3], record[4]) != want:
            _note(problems, "ramp cell (%d, %d) is %r, expected %r"
                  % (x, y, None if record is None else record[2:5], want))
    for x in range(left, right + 1):
        record = grid.get(x, face_y)
        if record is None or (record[2], record[3], record[4]) != (clear, 0, lo):
            _note(problems, "opening floor cell (%d, %d) is %r, expected "
                  "(%d, 0, %d)" % (x, face_y,
                                   None if record is None else record[2:5],
                                   clear, lo))
    # Terrace: the row the ramp's top edge leans on must be the plateau.  It is
    # ``face_y-rows-1`` (face_y-5), one row above the ramp's northern shoulder.
    terrace = [x for x in range(left, right + 1)
               if (grid.get(x, face_y - rows - 1) is None
                   or grid.get(x, face_y - rows - 1)[4] != hi)]
    if terrace:
        _note(problems, "terrace row %d under the ramp is not z=%d at x=%s"
              % (face_y - rows - 1, hi, terrace[:6]))
    # Middle channel: one level per row, from one below the terrace down to the
    # floor.  The shoulders are cut faces and are deliberately NOT required to
    # step by one (the donor jumps from 5 to 1 between dy=1 and dy=2).
    channel = [ramp_z(ramp, dy) for dy in range(rows)]
    for dy in range(rows):
        heights = {expected[(left + dx, face_y - rows + dy)][2]
                   for dx in range(2, width - 2)}
        if heights != {channel[dy]}:
            _note(problems, "channel row dy=%d is %s, template says %d"
                  % (dy, sorted(heights), channel[dy]))
    for dy in range(rows - 1):
        if abs(channel[dy + 1] - channel[dy]) != 1:
            _note(problems, "channel drops %d from dy=%d to dy=%d"
                  % (channel[dy] - channel[dy + 1], dy, dy + 1))
    if abs(channel[0] - hi) != 1:
        _note(problems, "channel top z=%d is not one step below the terrace "
              "z=%d" % (channel[0], hi))
    if channel[-1] != lo:
        _note(problems, "channel bottom z=%d is not flush with the floor z=%d"
              % (channel[-1], lo))
    # No piece tile may survive in the window unless the template itself put it
    # there (tile 385 is a cliff_ramp piece on snow, so a blanket ban would
    # reject the donor's own shoulders).
    pieces = piece_family(bands)
    for x in range(left, right + 1):
        for y in range(face_y - rows, face_y + 1):
            record = grid.get(x, y)
            if record is None or record[2] not in pieces:
                continue
            want = expected.get((x, y))
            if want is None or want[0] != record[2]:
                _note(problems, "cliff tile %d left in the ramp window at "
                      "(%d, %d)" % (record[2], x, y))
    window_cells = {(x, y) for x in range(left, right + 1)
                    for y in range(face_y - rows, face_y + 1)}
    for cell in starts:
        # A yard deploys at cell-(1,1), so a start owns the 4x4 from there.
        yard = {(cell[0] - 1 + i, cell[1] - 1 + j)
                for i in range(4) for j in range(4)}
        covered = sorted(yard & window_cells)
        if covered:
            _note(problems, "the ramp window covers start %s at %s"
                  % (cell, covered[0]))
    return problems


def action_name(text, value):
    """Set ``[Basic] Name=``; the map is written latin-1, so ASCII only."""
    if "\n" in value or "\r" in value:
        fail("--name must be one line")
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        fail("--name %r cannot be written to a latin-1 map file" % value)
    if not value.isascii():
        fail("--name %r is not ASCII; the map's [Basic] Name is latin-1"
             % value)
    try:
        text = mc.set_section_key(text, "Basic", "Name", value)
    except KeyError as exc:
        fail("map cannot carry --name: %s" % exc)
    if mc.section_values(text, "Basic").get("name") != value:
        fail("[Basic] Name= did not take the value %r" % value)
    return text


# ------------------------------------------------------------------- parsing
def parse_segment(value):
    """``face_y:x0:x1`` -> (int, int, int)."""
    parts = value.split(":")
    if len(parts) != 3:
        fail("--cliff-run wants <face_y>:<x0>:<x1>, got %r" % value)
    try:
        face_y, x0, x1 = (int(part) for part in parts)
    except ValueError:
        fail("--cliff-run wants three integers, got %r" % value)
    if x0 > x1:
        fail("--cliff-run x0=%d is greater than x1=%d" % (x0, x1))
    return face_y, x0, x1


def ramp_window(center, ramp):
    """``(left, right)`` of a ``width``-cell window centred on ``x_center``."""
    if ramp["width"] % 2 == 0:
        fail("ramp width %d has no centre column" % ramp["width"])
    left = center - ramp["width"] // 2
    return left, left + ramp["width"] - 1


# -------------------------------------------------------------------- verify
def infer_segment(changed, lip):
    """Derive the cliff segment from a repair's diff; ``None`` when absent.

    A row count alone would pick a shore band (it rewrites hundreds of cells on
    one row too), so a cell only votes when its new tile is one of the lip's own
    pieces AND it sits at the face height.  ``changed`` items are ``(x, y, new)``
    with ``new = (tile, sub, z)``.  Used only when the caller does not pass
    --cliff-run, which makes the footprint exact instead of inferred.
    """
    tiles = {cell[1] for cell in lip["top_cells"]} \
        | {cell[1] for cell in lip["face_cells"]}
    by_row = collections.Counter()
    for _x, y, new in changed:
        if new[0] in tiles and new[2] == lip["face_z"]:
            by_row[y] += 1
    if not by_row:
        return None
    face_y = max(by_row, key=lambda y: (by_row[y], y))
    xs = [x for x, y, new in changed
          if y == face_y and new[0] in tiles and new[2] == lip["face_z"]]
    if len(xs) < 2:
        return None
    return face_y, min(xs), max(xs)


def infer_window(changed, face_y, ramp):
    """Derive the ramp window from the rows only the ramp writes.

    Row ``face_y-1`` belongs to both the lip and the ramp, so the window is read
    off the three rows above it (``face_y-4 .. face_y-2``).
    """
    cols = {cell[0] for cell in changed
            if face_y - ramp["rows"] <= cell[1] <= face_y - 2}
    if not cols:
        return None
    return min(cols), max(cols)


def infer_opening(bands, ramp, lo, after):
    """Find a stamped ramp's opening in the repaired map; ``(face_y, window)``.

    A ramp leaves a unique signature: ``width`` floor cells in one row whose
    north row is the template's own bottom row (tile and sub, column for
    column).  A shore band is clear too, so the north row is what tells them
    apart.  Returns ``(None, None)`` when there is no ramp -- the caller then
    simply skips the opening exemption.
    """
    clear = int(bands["clear"])
    width, rows = ramp["width"], ramp["rows"]
    bottom = {dx: (tile, sub) for dx, dy, tile, sub, _z in ramp["cells"]
              if dy == rows - 1}
    by_row = collections.defaultdict(list)
    for cell, record in after.index.items():
        if (record[2], record[3], record[4]) == (clear, 0, lo):
            by_row[cell[1]].append(cell[0])
    for face_y in sorted(by_row):
        xs = sorted(by_row[face_y])
        runs, run = [], [xs[0]]
        for x in xs[1:]:
            if x == run[-1] + 1:
                run.append(x)
            else:
                runs.append(run)
                run = [x]
        runs.append(run)
        for run in runs:
            for left in range(run[0], run[-1] - width + 2):
                if not all(
                        (after.get(left + dx, face_y - 1) is not None)
                        and (after.get(left + dx, face_y - 1)[2],
                             after.get(left + dx, face_y - 1)[3]) == bottom[dx]
                        for dx in range(width)):
                    continue
                if not all(
                        after.get(left + dx, face_y - rows + dy) is not None
                        and (after.get(left + dx, face_y - rows + dy)[2],
                             after.get(left + dx, face_y - rows + dy)[3],
                             after.get(left + dx, face_y - rows + dy)[4])
                        == (tile, sub, z)
                        for dx, dy, tile, sub, z in ramp["cells"]):
                    continue
                return face_y, (left, left + width - 1)
    return None, None


def verify_map(text, before_text, opt):
    """Re-check a repaired map against its source; returns problem strings."""
    problems = []
    lip, ramp = template()["lip"], template()["ramp"]
    before_records = tt.records_of(before_text)
    after_records = tt.records_of(text)
    before = grid_from(before_records, "before")
    after = grid_from(after_records, "after")
    bands = tt.bands(tt.theater_of(text))
    bounds = vm.playfield_bounds(text)
    playfield = set(mc.playfield_cells(bounds))
    before_playfield = set(mc.playfield_cells(
        vm.playfield_bounds(before_text)))
    lo, hi, _ranked = z_levels(before_records)

    # The lip plan depends on heights only, and --lip runs after --normalize-z,
    # so the source has to be folded the same way before the plan can be
    # recomputed.  Strays are dropped because the run only walks the playfield.
    probe = grid_from(before_records, "before")
    action_drop_stray(probe, before_playfield)
    action_normalize_z(probe)
    north = set(lip_cells(probe, before_playfield, lo, hi))
    processed, _skipped = lip_plan(lip, lip_components(north))

    diffs = tt.diff_records(before_records, after_records)
    changed_tiles = [(item[0], item[1], item[3]) for item in diffs
                     if item[2] is not None and item[3] is not None]
    changed = [(item[0], item[1]) for item in changed_tiles]
    removed = [(item[0], item[1]) for item in diffs if item[3] is None]
    added = [(item[0], item[1]) for item in diffs if item[2] is None]

    starts = start_cells(text)
    ramp_opt = getattr(opt, "ramp", None)
    segment = opt.cliff_run
    face_y, window = None, None
    if ramp_opt == "auto":
        best = pick_ramp_window(ramp_candidates(probe, north, starts, ramp, hi),
                                north, ramp)
        if best is None:
            _note(problems, "no %d-wide lip run with %d rows of terrace to "
                  "re-check --ramp auto against"
                  % (ramp["width"], ramp["rows"] + 1))
        else:
            face_y = best[1]
            window = (best[0], best[0] + ramp["width"] - 1)
    elif isinstance(ramp_opt, int):
        if segment is None:
            _note(problems, "--ramp %d needs --cliff-run to name its face row"
                  % ramp_opt)
        else:
            face_y = segment[0]
            window = ramp_window(ramp_opt, ramp)

    lip_mode = getattr(opt, "lip", None) == "auto"
    if not lip_mode and segment is None:
        # No flags: this is either a lip repair or one explicit cliff run.  Try
        # the lip plan first; when the only thing wrong with it is an uncarved
        # ramp opening, infer that opening from the diff and try once more.
        candidate = bool(processed) and not lip_problems(
            after, bands, lip, processed,
            window_cells(face_y, window, ramp), lo, hi)
        if not candidate:
            open_y, open_window = infer_opening(bands, ramp, lo, after)
            if open_window is not None:
                face_y, window = open_y, open_window
                candidate = not lip_problems(
                    after, bands, lip, processed,
                    window_cells(face_y, window, ramp), lo, hi)
        lip_mode = candidate
        if not lip_mode:
            segment = infer_segment(changed_tiles, lip)
            lip_mode = segment is None
    if not lip_mode and segment is not None:
        if face_y is None:
            face_y = segment[0]
        if window is None and ramp_opt is None:
            window = infer_window(changed, face_y, ramp)

    # Everything a repair run is allowed to touch: the lip pairs (and the row
    # below each face), the ramp window, and the shore band it quantised.  A
    # cell outside all of those must keep its tile and sub; a z-only change is
    # allowed only for a height --normalize-z had to fold.
    allowed = set()
    if lip_mode:
        for cells in processed:
            for x, y, _top_tile, _top_sub, _face_tile, _face_sub in cells:
                allowed.add((x, y))
                allowed.add((x, y - 1))
                allowed.add((x, y - 2))
                allowed.add((x, y + 1))
    elif segment is not None:
        seg_y, x0, x1 = segment
        for x in range(x0, x1 + 1):
            for y in (seg_y - 1, seg_y, seg_y + 1):
                allowed.add((x, y))
    if window is not None:
        allowed |= window_cells(face_y, window, ramp)
    shore_before = {(record[0], record[1]) for record in before_records
                    if _in_band(record[2], bands["shore"])}
    allowed |= shore_before

    if after.cells() != playfield:
        problems.extend(cell_set_problems(after, playfield))
    problems.extend(shore_problems(after, bands))
    problems.extend(z_set_problems(after, lo, hi,
                                   window_cells(face_y, window, ramp)))

    stray_before = {(record[0], record[1]) for record in before_records
                    if (record[0], record[1]) not in before_playfield}
    for cell in removed:
        if cell not in stray_before:
            _note(problems, "cell (%d, %d) was dropped but sits inside the "
                  "playfield" % cell)
    for cell in added:
        if cell not in allowed:
            _note(problems, "cell (%d, %d) was added outside the repaired "
                  "footprint" % cell)
    for cell in changed:
        if cell in allowed:
            continue
        old, new = before.index[cell], after.index.get(cell)
        if (new is not None and (new[2], new[3]) == (old[2], old[3])
                and old[4] not in (lo, hi) and new[4] in (lo, hi)):
            continue  # a --normalize-z fold, which is allowed anywhere
        _note(problems, "cell (%d, %d) changed outside the repaired footprint"
              % cell)

    exempt = window_cells(face_y, window, ramp)
    if lip_mode:
        problems.extend(lip_problems(after, bands, lip, processed, exempt,
                                     lo, hi))
    elif segment is not None:
        problems.extend(cliff_problems(after, bounds, lip, bands, segment,
                                       window, lo))
    if window is not None:
        problems.extend(ramp_problems(after, bounds, bands, ramp, face_y,
                                      window, starts, lo, hi))
    if shore_before:
        # Recompute the shore decision from the source map (with heights mapped
        # onto the two real levels, which is what the run's --normalize-z did)
        # and compare it with what was written.
        plan = shore_plan(before, before_playfield, bands,
                          lambda z: lo if abs(z - lo) < abs(z - hi) else hi)
        for cell, want in plan.items():
            record = after.index.get(cell)
            if record is None or (record[2], record[4]) != want:
                _note(problems, "shore cell (%d, %d) is %r, expected %r"
                      % (cell[0], cell[1],
                         None if record is None else record[2:5], want))
    if getattr(opt, "name", None) is not None:
        got = mc.section_values(text, "Basic").get("name")
        if got != opt.name:
            _note(problems, "[Basic] Name is %r, expected %r" % (got, opt.name))
    return problems


# ----------------------------------------------------------------- self-test
def selftest():
    """Synthetic bounds and records only: no real map is read or written."""
    checks = []

    def check(name, condition):
        if not condition:
            fail("selftest: %s" % name)
        checks.append(name)

    def expect_exit(name, function):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                function()
        except SystemExit as exc:
            if exc.code != 2:
                fail("selftest: %s exited %r, expected 2" % (name, exc.code))
            checks.append(name)
            return
        fail("selftest: %s was accepted, expected exit 2" % name)

    data = template()
    lip, ramp = data["lip"], data["ramp"]
    bands = tt.bands("snow")
    clear = int(bands["clear"])
    water_lo = int(bands["water"][0])

    # 1. The template itself: period 2 on the absolute x, and ``profile`` really
    #    describes the middle channel and nothing else.
    total = len(lip["top_cells"])
    middle_ok = True
    for index in range(lip["left_cap_len"], total - lip["right_cap_len"]):
        x = lip["top_cells"][index][0]
        got = (lip["top_cells"][index][1], lip["top_cells"][index][2],
               lip["face_cells"][index][1], lip["face_cells"][index][2])
        middle_ok = middle_ok and got == is_period_cell(lip, x)
    check("the donor lip middle is period 2 on the absolute x", middle_ok)
    check("the ramp profile is the middle channel's row heights",
          [ramp_z(ramp, dy) for dy in range(ramp["rows"])]
          == list(ramp["profile"]))
    check("the ramp channel is one level per row",
          all(abs(ramp["profile"][dy + 1] - ramp["profile"][dy]) == 1
              for dy in range(len(ramp["profile"]) - 1)))

    # 2. Synthetic map: a plateau (z=5) north of face_y, floor (z=1) south.
    bounds = mc.bounds_for((0, 0, 164, 172), (2, 5, 160, 160))
    playfield = set(mc.playfield_cells(bounds))
    face_y, x0, x1, center = 200, 50, 69, 60
    window = ramp_window(center, ramp)
    records = [[x, y, 0, 0, 5 if y <= face_y - 1 else 1, 0]
               for x, y in sorted(playfield)]
    by_cell = {(record[0], record[1]): record for record in records}
    for cell, z_value in (((60, 150), 2), ((61, 150), 2), ((70, 160), 4),
                          ((80, 170), 3)):
        by_cell[cell][4] = z_value
    by_cell[(55, face_y + 1)][2] = 49  # a stale 2x face piece, cliff band
    records += [[4, 4, 0, 0, 1, 0], [5, 4, 0, 0, 1, 0]]  # diamond strays
    original_records = [list(record) for record in records]

    lo, hi = 1, 5
    grid = grid_from(records, "selftest source")
    dropped = action_drop_stray(grid, playfield)
    check("--drop-stray removes exactly the out-of-diamond records",
          dropped == 2 and grid.cells() == playfield)
    check("--drop-stray leaves the cell set equal to the playfield",
          cell_set_problems(grid, playfield) == [])

    counts = collections.Counter(record[4] for record in grid.records)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    want_lo = min(ranked[0][0], ranked[1][0])
    want_hi = max(ranked[0][0], ranked[1][0])
    got_lo, got_hi, _ranked, moved, blocks = action_normalize_z(grid)
    check("--normalize-z derives z_lo/z_hi from the height histogram",
          (got_lo, got_hi) == (want_lo, want_hi) == (lo, hi))
    check("--normalize-z moves every odd-z block",
          moved == 4 and blocks == 3)
    check("--normalize-z leaves every z inside {z_lo, z_hi}",
          z_set_problems(grid, got_lo, got_hi) == [])
    check("--normalize-z sends a tie block up, never into the floor",
          grid.get(80, 170)[4] == hi and grid.get(60, 150)[4] == lo
          and grid.get(70, 160)[4] == hi)

    stats = action_cliff_run(grid, bands, lip, (face_y, x0, x1))
    check("--cliff-run writes the left cap cell verbatim",
          (grid.get(x0, face_y)[2], grid.get(x0, face_y)[3]) == (901, 5)
          and (grid.get(x0, face_y - 1)[2], grid.get(x0, face_y - 1)[3])
          == (901, 3))
    check("--cliff-run writes the right cap cell verbatim",
          (grid.get(x1, face_y)[2], grid.get(x1, face_y)[3]) == (900, 2)
          and (grid.get(x1, face_y - 1)[2], grid.get(x1, face_y - 1)[3])
          == (900, 0))
    check("--cliff-run extends the middle by absolute-x parity",
          (grid.get(60, face_y)[2], grid.get(60, face_y)[3]) == (904, 3)
          and grid.get(59, face_y)[3] == 2
          and grid.get(60, face_y - 1)[3] == 1
          and grid.get(59, face_y - 1)[3] == 0)
    check("--cliff-run sets the lip heights from the template",
          grid.get(60, face_y - 1)[4] == lip["top_z"]
          and grid.get(60, face_y)[4] == lip["face_z"])
    check("--cliff-run clears the stale 2x face on face_y+1",
          grid.get(55, face_y + 1)[2] == clear and stats["cleared"] == 1)
    check("--cliff-run passes its own gates",
          cliff_problems(grid, bounds, lip, bands, (face_y, x0, x1),
                         None, lo) == [])

    action_ramp(grid, bands, ramp, face_y, window, lo)
    check("--ramp stamps the window with the template, cell for cell",
          ramp_problems(grid, bounds, bands, ramp, face_y, window,
                        [], lo, hi) == [])
    check("--ramp keeps the opening row flat floor at z_lo",
          all((grid.get(x, face_y)[2], grid.get(x, face_y)[3],
               grid.get(x, face_y)[4]) == (clear, 0, lo)
              for x in range(window[0], window[1] + 1)))
    check("--ramp keeps the donor's shoulder cut faces, not the profile",
          {cell[4] for cell in ramp["cells"]
           if cell[1] == 1 and cell[0] == 0} == {hi}
          and {cell[4] for cell in ramp["cells"]
               if cell[1] == 2 and cell[0] == 0} == {lo})
    check("--ramp top channel sits one step below the terrace and the bottom "
          "flush with the floor",
          ramp_z(ramp, 0) == hi - 1
          and ramp_z(ramp, ramp["rows"] - 1) == lo)
    check("--ramp window carries no leftover cliff piece",
          ramp_problems(grid, bounds, bands, ramp, face_y, window,
                        [], lo, hi) == [])
    check("--cliff-run still passes with the opening carved out",
          cliff_problems(grid, bounds, lip, bands, (face_y, x0, x1),
                         window, lo) == [])

    # 3. Shore: a 3-wide transition between water and clear land.
    shore_lo = bands["shore"][0]
    shore_cells = []
    for y in range(5, 9):
        for x in range(3, 9):
            if x < 5:
                tile = water_lo
            elif x < 7:
                tile = shore_lo
            else:
                tile = clear
            shore_cells.append([x, y, tile, 0, 1, 0])
    shore_grid = grid_from(shore_cells, "selftest shore")
    plan = shore_plan(shore_grid, {(c[0], c[1]) for c in shore_cells}, bands,
                      lambda z: z)
    check("a shore ring decides water on the water side",
          plan[(5, 6)] == (water_lo, 1))
    check("a shore ring decides land on the land side",
          plan[(6, 6)] == (clear, 1))
    check("a shore decision only covers transition cells",
          {cell[0] for cell in plan} == {5, 6})

    # 3b. --lip auto and --ramp auto on a clean synthetic staircase: one long
    #     north-facing run, and the window the picker must land on.
    lip_records = [[x, y, 0, 0, hi if y <= face_y - 1 else lo, 0]
                   for x, y in sorted(playfield)]
    lip_grid = grid_from(lip_records, "selftest lip")
    north = set(lip_cells(lip_grid, playfield, lo, hi))
    runs = lip_components(north)
    check("--lip finds exactly the north-facing floor/terrace pairs",
          len(runs) == 1 and len(runs[0]) == len(north)
          and len(north) == 260)
    processed_lip, skipped_lip = lip_plan(lip, runs)
    check("--lip keeps a long run whole and starts/ends on the caps",
          len(processed_lip) == 1 and not skipped_lip
          and processed_lip[0][0][2:] == (901, 3, 901, 5)
          and processed_lip[0][-1][2:] == (900, 0, 900, 2))
    done_lip, skipped_lip, cleared_lip = action_lip(
        lip_grid, playfield, bands, lip, lo, hi)
    check("--lip writes one face and one top per lip cell",
          all((lip_grid.get(x, y)[2], lip_grid.get(x, y)[3],
               lip_grid.get(x, y)[4]) == (face_tile, face_sub, lo)
              and (lip_grid.get(x, y - 1)[2], lip_grid.get(x, y - 1)[3],
                   lip_grid.get(x, y - 1)[4]) == (top_tile, top_sub, hi)
              for x, y, top_tile, top_sub, face_tile, face_sub in done_lip[0]))
    check("--lip passes its own gates",
          lip_problems(lip_grid, bands, lip, done_lip, set(), lo, hi) == [])
    check("--lip leaves east/west lips alone",
          side_lip_cells(lip_grid, playfield, lo, hi, north) == ([], []))

    face_y_auto, window_auto, thick = select_ramp_window(
        lip_grid, playfield, lip, [], ramp, lo, hi)
    check("--ramp auto picks the lip's middle with a thick terrace",
          face_y_auto == face_y and thick >= ramp["rows"] + 1
          and window_auto[0] in (166, 167)
          and all((x, face_y_auto) in north
                  for x in range(window_auto[0], window_auto[1] + 1)))
    action_ramp(lip_grid, bands, ramp, face_y_auto, window_auto, lo)
    check("--ramp auto passes the ramp gates",
          ramp_problems(lip_grid, bounds, bands, ramp, face_y_auto,
                        window_auto, [], lo, hi) == [])
    check("--lip still passes with the auto opening carved out",
          lip_problems(lip_grid, bands, lip, done_lip,
                       window_cells(face_y_auto, window_auto, ramp),
                       lo, hi) == [])

    # A run too short for the caps is repaired with period pieces: caps are
    # ends decoration, so a stub never gets one and is never skipped.
    thin = Grid([[x, y, 0, 0, lo, 0] for x, y in sorted(playfield)])
    for cell in ((100, 199), (101, 199)):      # a two-cell run
        thin.put(cell[0], cell[1], 0, 0, hi)
    thin.put(140, 199, 0, 0, hi)               # and a lone-cell run
    short_done, short_skipped = lip_plan(
        lip, lip_components(lip_cells(thin, playfield, lo, hi)))
    short_cells = [cell for run in short_done for cell in run]
    check("a short lip run is repaired with period pieces, never padded",
          short_skipped == [] and len(short_cells) == 3
          and all((top_tile, top_sub, face_tile, face_sub)
                  == is_period_cell(lip, x)
                  for x, y, top_tile, top_sub, face_tile, face_sub
                  in short_cells))
    check("a lone lip cell is repaired, not skipped",
          any(len(run) == 1 for run in short_done))

    # A 2x duplicate leaves a second pair one row out on each side: the old top
    # at (x, y-2) and the old face at (x, y+1).  Both are the lip family, and
    # both must be cleared back to one layer with their own z kept.
    dup = grid_from(thin.records, "selftest double pair")
    for cell in ((100, 198), (101, 198)):
        dup.put(cell[0], cell[1], 901, 3, hi)   # old top row
    for cell in ((100, 201), (101, 201)):
        dup.put(cell[0], cell[1], 901, 5, lo)   # old face row
    done_dup, skipped_dup, cleared_dup = action_lip(dup, playfield, bands, lip,
                                                    lo, hi)
    check("a duplicated top/face pair is cleared back to one layer",
          cleared_dup == 4 and not skipped_dup
          and (dup.get(100, 198)[2], dup.get(100, 198)[4]) == (clear, hi)
          and (dup.get(100, 201)[2], dup.get(100, 201)[4]) == (clear, lo)
          and lip_problems(dup, bands, lip, done_dup, set(), lo, hi) == [])

    # 4. --name.
    stub = "[Basic]\nName=old\n\n[Map]\nSize=0,0,80,80\n"
    renamed = action_name(stub, "Repaired Map")
    check("--name rewrites [Basic] Name=",
          mc.section_values(renamed, "Basic").get("name") == "Repaired Map")
    expect_exit("--name rejects a non-latin-1 name",
                lambda: action_name(stub, "\u4e2d\u6587"))

    # 5. Negative gates: each one must exit 2 instead of writing a broken map.
    fresh = lambda: grid_from(original_records, "selftest copy")
    expect_exit("a cliff run shorter than caps plus period",
                lambda: _gate(lambda: cliff_problems(
                    fresh(), bounds, lip, bands, (face_y, 50, 56), None, lo)))
    expect_exit("a cliff run touching the playfield edge",
                lambda: _gate(lambda: cliff_problems(
                    fresh(), bounds, lip, bands, (449, 50, 69), None, lo)))
    expect_exit("a ramp with no terrace under it",
                lambda: _ramp_gate(fresh(), bounds, bands, ramp,
                                   face_y, window, lo, hi,
                                   terrace=(58, face_y - ramp["rows"] - 1)))
    expect_exit("a ramp covering a start's deploy yard",
                lambda: _ramp_gate(fresh(), bounds, bands, ramp,
                                   face_y, window, lo, hi,
                                   starts=[(60, face_y - ramp["rows"] + 1)]))
    expect_exit("--ramp auto refuses a terrace shallower than the ramp",
                lambda: select_ramp_window(
                    _thin_terrace(playfield, lo, hi), playfield, lip, [],
                    ramp, lo, hi))

    # 6. Encode/decode round trips through --verify, when lzokay is available.
    if getattr(vm, "lzokay", None) is not None:
        header = ("[Basic]\nName=probe\n\n"
                  "[Map]\nSize=0,0,164,172\nLocalSize=2,5,160,160\n"
                  "Theater=SNOW\n\n[Waypoints]\n0=%d\n\n"
                  % vm.pack_cell(80, 20))
        before_text = header + vm.encode_terrain(original_records, "\n")
        after_text = header + vm.encode_terrain(grid.records, "\n")
        opt = argparse.Namespace(cliff_run=(face_y, x0, x1), ramp=center,
                                 name=None, lip=None)
        problems = verify_map(after_text, before_text, opt)
        check("--verify PASSes a correct cliff-run repair: %s"
              % ("; ".join(problems[:2]) if problems else "no problems"),
              problems == [])
        tampered = [list(record) for record in grid.records]
        for record in tampered:
            if (record[0], record[1]) == (80, 150):
                record[2] = 49
        problems = verify_map(header + vm.encode_terrain(tampered, "\n"),
                              before_text, opt)
        check("--verify FAILs a cell rewritten outside the footprint",
              len(problems) == 1
              and "outside the repaired footprint" in problems[0])
        # The same round trip for the lip/ramp-auto path: the plan is
        # recomputed from the source, not from the repaired map.
        lip_before = header + vm.encode_terrain(lip_records, "\n")
        lip_after = header + vm.encode_terrain(lip_grid.records, "\n")
        opt_lip = argparse.Namespace(cliff_run=None, ramp="auto", name=None,
                                     lip="auto")
        problems = verify_map(lip_after, lip_before, opt_lip)
        check("--verify PASSes a lip/ramp-auto repair: %s"
              % ("; ".join(problems[:2]) if problems else "no problems"),
              problems == [])
        problems = verify_map(lip_after, lip_before,
                              argparse.Namespace(cliff_run=None, ramp=None,
                                                 name=None, lip=None))
        check("--verify detects the lip plan without any flags",
              problems == [])
    else:
        print("selftest: lzokay absent, encode/verify round trip skipped")

    print("selftest: %d checks PASS" % len(checks))


def _gate(function):
    """Run a gate list builder and raise like the writer does on failure."""
    problems = function()
    if problems:
        fail(problems[0])


def _thin_terrace(playfield, lo, hi):
    """A one-lip map whose terrace is only three rows thick.

    --ramp auto must refuse it: the template's top row leans on five rows of
    plateau (face_y-1 .. face_y-5), so a shallower shelf cannot carry a slope.
    """
    return Grid([[x, y, 0, 0, hi if 195 <= y <= 197 else lo, 0]
                 for x, y in sorted(playfield)])


def _ramp_gate(grid, bounds, bands, ramp, face_y, window, lo, hi,
               terrace=None, starts=None):
    """Seed one deliberate defect, write, then require the gate to reject it."""
    if terrace is not None:
        grid.index[terrace][4] = 1
    action_ramp(grid, bands, ramp, face_y, window, lo)
    _gate(lambda: ramp_problems(grid, bounds, bands, ramp, face_y, window,
                                starts or [], lo, hi))


def _run_span(run):
    """``y=104 x=402..409`` for a run, so the report names real cells."""
    xs = [cell[0] for cell in run]
    ys = [cell[1] for cell in run]
    if min(ys) == max(ys):
        return "y=%d x=%d..%d" % (ys[0], min(xs), max(xs))
    return "x=%d..%d y=%d..%d" % (min(xs), max(xs), min(ys), max(ys))


# ----------------------------------------------------------------------- CLI
def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", help="input map (.yrm/.map/.mpr)")
    parser.add_argument("--out", help="output map; omitted with --dry-run")
    parser.add_argument("--drop-stray", action="store_true",
                        help="drop records outside the playfield diamond")
    parser.add_argument("--normalize-z", action="store_true",
                        help="fold odd heights onto the map's two real levels")
    parser.add_argument("--shore", choices=("auto", "off"), default="off",
                        help="auto: quantise the shore band to land/water")
    parser.add_argument("--lip", choices=("auto",),
                        help="auto: rewrite every north-facing cliff lip run")
    parser.add_argument("--cliff-run", metavar="FACE_Y:X0:X1",
                        help="low-level: rewrite one explicit run instead")
    parser.add_argument("--ramp", metavar="AUTO|X_CENTER",
                        help="auto: pick the most central lip window; N: a "
                             "fixed centre, which needs --cliff-run")
    parser.add_argument("--name", help="new [Basic] Name= (ASCII)")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every gate and print PASS without writing")
    parser.add_argument("--verify", action="store_true",
                        help="re-check a repaired map against --before")
    parser.add_argument("--before", help="original map for --verify")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.before and not args.verify:
        parser.error("--before is only used with --verify")
    if args.lip and args.cliff_run:
        parser.error("--lip and --cliff-run rewrite the same rows; pick one")
    ramp_opt = None
    if args.ramp is not None:
        if args.ramp.strip().lower() == "auto":
            ramp_opt = "auto"
        else:
            try:
                ramp_opt = int(args.ramp)
            except ValueError:
                parser.error("--ramp wants 'auto' or an x centre, got %r"
                             % args.ramp)
        if ramp_opt == "auto" and not args.lip:
            parser.error("--ramp auto needs --lip auto to have a lip to "
                         "stand on")
        if isinstance(ramp_opt, int) and not args.cliff_run:
            parser.error("--ramp %d needs --cliff-run for its face row"
                         % ramp_opt)

    segment = parse_segment(args.cliff_run) if args.cliff_run else None

    if args.verify:
        if not args.before:
            parser.error("--verify needs --before <the original map>")
        if not args.src:
            parser.error("--verify needs --src <the repaired map>")
        opt = argparse.Namespace(cliff_run=segment, ramp=ramp_opt,
                                 name=args.name, lip=args.lip)
        problems = verify_map(mc.read_map(args.src), mc.read_map(args.before),
                              opt)
        if problems:
            print("FAIL (%d problem(s))" % len(problems))
            for message in problems[:5]:
                print("  - %s" % message)
            return 1
        print("PASS (cell set, z, shore, cliff rows, ramp window, footprint "
              "conservation)")
        return 0

    actions = [args.drop_stray, args.normalize_z, args.shore == "auto",
               args.lip is not None, segment is not None,
               ramp_opt is not None, args.name is not None]
    if not any(actions):
        parser.error("nothing to do; pass an action, --verify or --selftest")
    if not args.out and not args.dry_run:
        parser.error("--out is required unless --dry-run")

    data = template()
    lip, ramp = data["lip"], data["ramp"]
    text = mc.read_map(args.src)
    theater = tt.theater_of(text)
    bands = tt.bands(theater)
    bounds = vm.playfield_bounds(text)
    playfield = set(mc.playfield_cells(bounds))
    grid = grid_from(tt.records_of(text), args.src)
    starts = start_cells(text)
    print("theater     : %s (from [Map] Theater)" % theater)
    print("playfield   : %d cells" % len(playfield))

    if args.drop_stray:
        dropped = action_drop_stray(grid, playfield)
        print("drop-stray  : %d record(s) outside the diamond dropped; "
              "%d cell(s) left" % (dropped, len(grid.index)))

    if args.normalize_z:
        lo, hi, ranked, moved, blocks = action_normalize_z(grid)
        detail = " ".join("%d x%d" % (value, count)
                          for value, count in ranked[:4])
        print("normalize-z : z_lo=%d z_hi=%d (%s); %d cell(s) in %d block(s) "
              "moved" % (lo, hi, detail, moved, blocks))
    else:
        lo, hi, _ranked = z_levels(grid.records)
        print("defaults    : z_lo=%d z_hi=%d (from the height histogram)"
              % (lo, hi))

    if args.shore == "auto":
        plan, land, water = action_shore(grid, playfield, bands)
        print("shore       : %d cell(s) quantised (%d land, %d water)"
              % (len(plan), land, water))

    # The lip walk is z-only, so this enumeration is also what --ramp auto has
    # to choose from; it is taken before the lip rewrites (which keep every z).
    north = set(lip_cells(grid, playfield, lo, hi))
    face_y, window, thickness = None, None, None
    if ramp_opt == "auto":
        face_y, window, thickness = select_ramp_window(
            grid, playfield, lip, starts, ramp, lo, hi)
    elif isinstance(ramp_opt, int):
        face_y, window = segment[0], ramp_window(ramp_opt, ramp)

    processed, skipped, cleared = None, None, 0
    if args.lip is not None:
        processed, skipped, cleared = action_lip(grid, playfield, bands, lip,
                                                 lo, hi)
        cells_done = sum(len(run) for run in processed)
        cells_skipped = sum(len(run) for run in skipped)
        need = lip_min_length(lip)
        capped = [run for run in processed if len(run) >= need]
        short = [run for run in processed if len(run) < need]
        print("lip         : %d north-facing lip cell(s) in %d run(s); "
              "%d run(s)/%d cell(s) repaired (%d capped, %d period-only), "
              "%d run(s)/%d cell(s) skipped, %d stale face(s) cleared"
              % (len(north), len(processed) + len(skipped), len(processed),
                 cells_done, len(capped), len(short), len(skipped),
                 cells_skipped, cleared))
        if processed:
            print("lip runs    : %s" % "; ".join(
                "%d cells %s" % (len(run), _run_span(run))
                for run in processed))
        if skipped:
            print("lip skipped : %s" % "; ".join(
                "%d cells %s" % (len(run), _run_span(run))
                for run in skipped))
        east, west = side_lip_cells(grid, playfield, lo, hi, north)
        print("lip untouched: N=%d (in the skipped runs) / E=%d %s / W=%d %s"
              % (cells_skipped, len(east), _span(east), len(west),
                 _span(west)))
    elif segment is not None:
        stats = action_cliff_run(grid, bands, lip, segment)
        print("cliff-run   : top row y=%d (z=%d), face row y=%d (z=%d), "
              "x=%d..%d; %d cell(s) written, %d stale face(s) cleared"
              % (segment[0] - 1, stats["top_z"], segment[0], stats["face_z"],
                 stats["x"][0], stats["x"][1], stats["cells"],
                 stats["cleared"]))

    if window is not None:
        stats = action_ramp(grid, bands, ramp, face_y, window, lo)
        terrace = (" terrace %d row(s) thick" % thickness
                   if thickness is not None else "")
        print("ramp        : %s window x=%d..%d on face row y=%d%s; %dx%d "
              "stamped on rows y=%d..%d, opening row y=%d cleared; %d start(s) "
              "checked"
              % ("auto" if ramp_opt == "auto" else "fixed", window[0],
                 window[1], face_y, terrace, ramp["width"], ramp["rows"],
                 stats["rows"][0], stats["rows"][1] - 1, stats["rows"][1],
                 len(starts)))

    problems = []
    if args.drop_stray:
        problems.extend(cell_set_problems(grid, playfield))
    if args.normalize_z:
        problems.extend(z_set_problems(grid, lo, hi,
                                       window_cells(face_y, window, ramp)))
    if args.shore == "auto":
        problems.extend(shore_problems(grid, bands))
    if args.lip is not None:
        problems.extend(lip_problems(grid, bands, lip, processed,
                                     window_cells(face_y, window, ramp),
                                     lo, hi))
    elif segment is not None:
        problems.extend(cliff_problems(grid, bounds, lip, bands, segment,
                                       window, lo))
    if window is not None:
        problems.extend(ramp_problems(grid, bounds, bands, ramp, face_y,
                                      window, starts, lo, hi))
    if problems:
        for message in problems[:5]:
            print("repair_terrain: FAIL %s" % message, file=sys.stderr)
        fail("%d gate(s) rejected the repair; nothing was written"
             % len(problems))

    text = tt.set_records(text, grid.records, mc.newline_of(text))
    if args.name is not None:
        text = action_name(text, args.name)
        print("name        : [Basic] Name=%r" % args.name)
    print("ASSERT: PASS (cell_set, z_set, shore, lip_runs, ramp_window, "
          "starts)")
    if args.dry_run:
        print("dry-run: not written")
        return 0
    mc.write_map(args.out, text)
    print("wrote %s (%d bytes)" % (args.out, len(text.encode("latin-1"))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
