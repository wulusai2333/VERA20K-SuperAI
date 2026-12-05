#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SHELVED 2026-12-03 -- direct cliff/island drawing is NOT usable yet.

Kept as evidence, not as a capability.  Map-data level passes (check_ini, verify,
face ring continuous), but in-game the result still shows wrong corners and bad
cliff art, so this must not be wired into SKILL.md, a build or a delivery.
See ``docs/handoff-terrain-2026-12-03.md`` and ``references/map-terrain.md`` §10
for what was tried, what is broken, and what a donor would have to contain before
this can be resumed.

Raise one rectangular plateau -- a square island -- on a flat map.

The island is a cell-space rectangle lifted to ``hi``, walled by four straight
edges and four 90 degree corners.  No art is invented: every tile is the one
``extract_island_parts.py`` read out of a real map.  What the table no longer
decides is *where* a piece goes or *at which height*:

* a cell on the rectangle's rim (``x == x0`` / ``x == x1`` / ``y == y0`` /
  ``y == y1``) carries its side's rim piece at ``z = hi``;
* the cell one step outside that rim carries the side's cliff face at
  ``z = lo``.  The face is the part cell that sits one offset outward in the
  silhouette -- read off the offsets, never off the stored ``z``;
* a corner keeps its own donor cells, stamped first, because a donor corner is
  a chamfer (its top surface steps one cell outward at the corner), not a
  right angle.  An edge therefore never overwrites the corner.

That is the whole point of the rewrite.  The old code copied the window's
``(dx, dy, dz)`` verbatim, so a polluted ``dz`` (the donor's ``+0`` face
becoming ``+4``) painted a rim piece into the face row, and first-writer-wins
then kept it there: the cliff came out shifted by one cell near a corner.  The
height is now derived from the cell's position, so no table damage can move it
again.

Order and precedence
--------------------
1. the rectangle is lifted to ``hi`` (the base tile is kept, only ``z`` moves);
2. ramps are planned first so an opening is never painted by an edge;
3. corners, then the vertical edges (E/W), then the horizontal ones (N/S);
4. ramps, forced over whatever is inside their footprint.

First writer wins, so a corner keeps its own art even where an edge profile
would overlap it; every cell a later piece failed to take is recorded so
``--report-plan`` can show the shadowing.  A corner the donor builds by letting
two edges meet (the parts table marks it ``composed``) has no piece of its own
and is filled by those edges.

Ramps
-----
``--ramp N,S`` opens a 9-wide slot in the given sides at ``--ramp-at`` (0..1
along the side, 0.5 = centre).  The unit is a donor sample too; a direction the
parts table does not have is refused rather than rotated, because iso art does
not rotate.

Positional rules
----------------
Four rules are checked before anything is written, and again on the finished
map under ``--verify`` (``geometry_problems``):

A1  no cell one step outside the rim may stand at ``hi``.  A cell a corner
    declares is the one exception, and A4 then demands that it carry a face one
    step further out -- that is the donor's corner chamfer, not a shifted edge;
A2  no rim cell may sit at ``lo``, except inside a ramp opening;
A3  on a side that has a face piece, every rim cell must be covered by a face
    at ``lo``, by a ramp, or by a corner: plain ground in the face row is the
    "face never got written" failure;
A4  in a corner block the cells on the rim are at ``hi``, and a corner cell one
    step outside at ``hi`` must have a face at ``lo`` one step beyond it.

``--report-plan`` prints every rim cell with its provenance (``corner:<name>``
/ ``edge:<side>`` / ``base`` / ``ramp:<side>``), the cells that break a rule,
and the shadowing conflicts, which is what separates a table problem from a
precedence problem.

Other guarantees
----------------
Before anything is written: the rectangle is inside the playfield, clear of the
start 4x4 blocks, its sides are at least 8 cells, every boundary cell has a
part, every face cell is inside the playfield, and every requested ramp
direction exists and fits.  After writing (``--verify``): every cell equals the
plan, the plateau is closed to a one-level walk except through the ramps, the
only height steps are 0/4 (and 1 on a ramp), nothing outside the footprint
moved and no cell appeared or vanished.

Usage
-----
    python draw_island.py --src in.yrm --out out.yrm --rect x0,y0,x1,y1 \
        --hi 5 --lo 1 --ramp S --verify --before in.yrm
    python draw_island.py --src in.yrm --rect 160,160,181,181 --hi 5 --lo 1 \
        --report-plan --dry-run
    python draw_island.py --selftest
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import tomllib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import map_codec as mc          # noqa: E402  (also puts tools/ on sys.path)
import theater_terrain as tt    # noqa: E402
import veramap as vm            # noqa: E402

SKILL_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_PARTS = os.path.join(SKILL_DIR, "references", "island-parts.toml")

#: Orthogonal neighbour offsets; the letter is the side the neighbour sits on.
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}

#: The same offsets, named for what a cell one step out of the rim lands on.
SIDE_OFFSET = DIRS

#: The two edges that meet at each corner.
CORNER_EDGES = {"NE": ("N", "E"), "SE": ("E", "S"),
                "SW": ("S", "W"), "NW": ("N", "W")}

#: Corner of the rectangle each class sits on: (x picker, y picker).
CORNERS = {"NE": ("x1", "y0"), "SE": ("x1", "y1"),
           "SW": ("x0", "y1"), "NW": ("x0", "y0")}

EDGES = ("N", "E", "S", "W")
CLASSES = EDGES + tuple(CORNERS)

#: A side shorter than this is not an island, it is a bump.
MIN_SIDE = 8


class PlanError(Exception):
    """A refusal: the plan cannot be built from these inputs."""


def need(condition, message):
    if not condition:
        raise PlanError(message)


# -------------------------------------------------------------------- parts
def load_parts(path):
    """Read the parts table and check the shape every caller relies on."""
    if not os.path.isfile(path):
        raise PlanError("no parts table: %s (run extract_island_parts.py --emit)"
                        % path)
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    need(data.get("schema") == 1, "parts table schema is not 1")
    parts = data.get("parts") or {}
    ramps = data.get("ramps") or {}
    for name in CLASSES:
        part = parts.get(name)
        if part is None:
            raise PlanError("parts table has no [parts.%s]" % name)
        if part.get("missing"):
            continue
        if part.get("composed"):
            need(len(part.get("edges") or ()) == 2,
                 "[parts.%s] is composed but does not name two edges" % name)
            continue
        need(part.get("cells"), "[parts.%s] has no cells" % name)
        need(part.get("anchor_z") is not None,
             "[parts.%s] has no anchor_z" % name)
        for cell in part["cells"]:
            need(len(cell) == 5, "[parts.%s] cell %r is not [dx,dy,tile,sub,z]"
                 % (name, cell))
    for name in EDGES:
        ramp = ramps.get(name)
        if ramp is None:
            raise PlanError("parts table has no [ramps.%s]" % name)
    return {"meta": data.get("meta") or {}, "parts": parts, "ramps": ramps}


def part_usable(parts, name):
    part = parts["parts"][name]
    if part.get("missing"):
        return False
    if part.get("composed"):
        return all(part_usable(parts, edge) for edge in part["edges"])
    return True


def part_cells(part):
    """``[(dx, dy, tile, sub, z)]`` with the sub the table stores."""
    return [tuple(cell) for cell in part["cells"]]


def sub_rule(part, tile, z):
    """The parity rule for one ``(tile, z)``, or ``None``."""
    table = part.get("sub") or {}
    return table.get("%d@%d" % (tile, z))


def sub_at(rule, x, y):
    m, a, b, c, base = rule
    return base + (a * x + b * y + c) % m


def rule_for(part, name, tile, donor_z, stored_z):
    """The parity rule for a cell, keyed by the level it will *land* on.

    The landing level is geometry, so it is also the honest key: a table whose
    stored ``dz`` is wrong still names the face rule under the face level.  The
    stored level is only a fallback for tables that key the rule differently.
    """
    for candidate in (donor_z, stored_z):
        rule = sub_rule(part, tile, candidate)
        if rule is not None:
            return rule
    raise PlanError("[parts.%s] has no sub rule for tile %d at z %d"
                    % (name, tile, donor_z))


def edge_window(part, side):
    """Split an edge part into its rim piece and its cliff face.

    Returns ``(top, face, face_step)`` where ``top``/``face`` are
    ``(tile, donor_z)`` and ``face_step`` is the offset from the rim cell to
    the face cell.  ``face`` is ``None`` for a side whose face the donor hides
    (N and W: in the iso projection they are behind the plateau).

    Which cell is which is read off the offsets, never off the stored ``z``.
    That is the whole fix: a polluted ``dz`` can no longer turn a face into a
    rim piece, because nothing here looks at ``z`` to find the face.
    """
    cells = part_cells(part)
    step = SIDE_OFFSET[side]
    anchor = [cell for cell in cells if (cell[0], cell[1]) == (0, 0)]
    face = [cell for cell in cells if (cell[0], cell[1]) == step]
    need(len(anchor) == 1,
         "[parts.%s] must anchor exactly one cell at (0, 0)" % side)
    need(len(face) <= 1,
         "[parts.%s] declares %d cells at the face offset %r; at most one is "
         "supported" % (side, len(face), step))
    need(len(cells) == len(anchor) + len(face),
         "[parts.%s] has %d cells; an edge part may only hold the rim cell at "
         "(0, 0) and the face step at %r" % (side, len(cells), step))
    top = (anchor[0][2], anchor[0][4])
    if not face:
        return top, None, step
    return top, (face[0][2], face[0][4]), step


# --------------------------------------------------------------------- rect
def parse_rect(value):
    try:
        fields = [int(field) for field in value.replace(" ", "").split(",")]
    except ValueError:
        raise PlanError("--rect wants x0,y0,x1,y1")
    need(len(fields) == 4, "--rect wants x0,y0,x1,y1")
    x0, y0, x1, y1 = fields
    need(x1 > x0 and y1 > y0, "--rect must have x1 > x0 and y1 > y0")
    return x0, y0, x1, y1


def boundary_class(x, y, rect):
    """Class of a rectangle cell, or ``None`` when it is not on the border."""
    x0, y0, x1, y1 = rect
    sides = []
    if y == y0:
        sides.append("N")
    if x == x1:
        sides.append("E")
    if y == y1:
        sides.append("S")
    if x == x0:
        sides.append("W")
    if not sides:
        return None
    if len(sides) == 1:
        return sides[0]
    for name, pair in CORNER_EDGES.items():
        if set(pair) == set(sides):
            return name
    raise PlanError("cell (%d, %d) has %d low sides" % (x, y, len(sides)))


def on_rim(cell, rect):
    """True for a cell of the rectangle's own border."""
    x0, y0, x1, y1 = rect
    x, y = cell
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    return x in (x0, x1) or y in (y0, y1)


def outward_step(cell, rect):
    """Unit offset pointing from the rim cell to the outside, or ``(0, 0)``."""
    x0, y0, x1, y1 = rect
    x, y = cell
    if x > x1:
        return (1, 0)
    if x < x0:
        return (-1, 0)
    if y > y1:
        return (0, 1)
    if y < y0:
        return (0, -1)
    return (0, 0)


def outward_distance(cell, rect):
    """How many cells outside the rectangle a cell sits (0 on or inside)."""
    x0, y0, x1, y1 = rect
    x, y = cell
    return max(x0 - x, x - x1, y0 - y, y - y1, 0)


def corner_cell(rect, name):
    x0, y0, x1, y1 = rect
    pick = CORNERS[name]
    return (x1 if pick[0] == "x1" else x0, y1 if pick[1] == "y1" else y0)


def side_cells(rect, side):
    """Boundary cells of one side, corners included, in run order."""
    x0, y0, x1, y1 = rect
    if side == "N":
        return [(x, y0) for x in range(x0, x1 + 1)]
    if side == "S":
        return [(x, y1) for x in range(x0, x1 + 1)]
    if side == "W":
        return [(x0, y) for y in range(y0, y1 + 1)]
    return [(x1, y) for y in range(y0, y1 + 1)]


def cell_text(value):
    return "-" if value is None else "%d/%d/%d" % value


# ------------------------------------------------------------------- layout
def plan_island(before_text, rect, hi, lo, table, ramp_sides=(), ramp_at=0.5):
    """Work out every cell the island will own.

    Returns a dict with ``target`` ({(x, y): (tile, sub, z)}), ``sources``
    ({(x, y): label}), ``footprint``, ``ramps`` ([(side, {cell: (tile, sub,
    z)})]), ``faces`` ({side: face tile}), ``corner_cells``,
    ``corner_exempt``, ``ramp_cells`` and ``conflicts``.  Nothing here touches
    a file.
    """
    need(hi > lo, "--hi must be above --lo")
    need(hi - lo == 4, "the donor cliff is a four-level drop, so hi - lo must be "
                       "4 (got %d - %d = %d)" % (hi, lo, hi - lo))
    x0, y0, x1, y1 = rect
    width, height = x1 - x0 + 1, y1 - y0 + 1
    need(width >= MIN_SIDE and height >= MIN_SIDE,
         "each side must be at least %d cells (got %dx%d)"
         % (MIN_SIDE, width, height))

    bounds = vm.playfield_bounds(before_text)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            need(vm.in_playfield(bounds, x, y),
                 "(%d, %d) is outside the playfield" % (x, y))
    check_starts(before_text, rect, hi, lo)

    parts = table["parts"]
    shift = hi - next(parts[name]["anchor_z"] for name in EDGES
                      if not parts[name].get("missing"))
    for name in CLASSES:
        part = parts[name]
        if part.get("missing"):
            raise PlanError("[parts.%s] is missing: %s"
                            % (name, part.get("reason", "no donor sample")))
        if part.get("composed"):
            continue
        need(part["anchor_z"] + shift == hi,
             "[parts.%s] anchor_z %d does not fit hi=%d (shift %d)"
             % (name, part["anchor_z"], hi, shift))
    # The table's z values are donor-space; these two are the levels a rim and
    # a face cell land on, and therefore the levels their parity rules hang on.
    hi_donor, lo_donor = hi - shift, lo - shift

    # 1. lift the rectangle; the base tile and sub stay, only z moves.
    base = {}
    for x, y, _tile, _sub, _z, _legacy in tt.records_of(before_text):
        if x0 <= x <= x1 and y0 <= y <= y1:
            base[(x, y)] = (x, y, _tile, _sub, hi)
    need(len(base) == width * height,
         "the rectangle is not fully covered by [IsoMapPack5]")

    stamps = {}
    stamp_sources = {}
    conflicts = []

    def put(cell, tile, sub, z, source):
        """First writer wins; a lost write is recorded, not silently dropped."""
        old = stamps.get(cell)
        if old is None:
            stamps[cell] = (tile, sub, z)
            stamp_sources[cell] = source
            return True
        if old != (tile, sub, z):
            conflicts.append((cell, stamp_sources[cell], old, source,
                              (tile, sub, z)))
        return False

    # 2. ramps first: their footprint is part of the geometry, and an edge must
    #    not paint a face tile under a ramp's foot (a seam the donor never had).
    ramp_footprints = []
    ramp_cells = set()
    for side in ramp_sides:
        ramp = table["ramps"].get(side)
        need(ramp is not None and not ramp.get("missing"),
             "no %s ramp in the parts table (%s)"
             % (side, (ramp or {}).get("reason", "not present")))
        ramp_shift = hi - ramp["anchor_z"]
        width_needed = ramp.get("width", 9)
        lateral = side_cells(rect, side)
        span = len(lateral)
        need(width_needed <= span,
             "a %d-wide %s ramp does not fit a %d-cell side"
             % (width_needed, side, span))
        index = int(round((span - 1) * ramp_at))
        index = max(width_needed // 2,
                    min(span - 1 - width_needed // 2, index))
        origin = lateral[index]
        cells = {}
        for dx, dy, tile, sub, z in ramp["cells"]:
            cell = (origin[0] + dx, origin[1] + dy)
            target_z = z + ramp_shift
            need(lo <= target_z <= hi,
                 "ramp cell (%d, %d) would land at z %d, outside %d..%d"
                 % (dx, dy, target_z, lo, hi))
            cells[cell] = (tile, sub, target_z)
        need(cells, "[ramps.%s] has no cells" % side)
        ramp_footprints.append((side, cells))
        ramp_cells |= set(cells)

    # 3. corners: the donor's own silhouette, first, so an edge cannot take it.
    corner_cells = {}
    for name in ("NE", "SE", "SW", "NW"):
        part = parts[name]
        if part.get("composed"):
            corner_cells[name] = set()
            continue
        origin = corner_cell(rect, name)
        cells = set()
        for dx, dy, tile, sub, z in part_cells(part):
            cell = (origin[0] + dx, origin[1] + dy)
            target_z = z + shift
            need(target_z in (hi, lo),
                 "[parts.%s] cell (%d, %d) would land at z %d, not %d/%d"
                 % (name, dx, dy, target_z, hi, lo))
            put(cell, tile, sub, target_z, "corner:" + name)
            cells.add(cell)
        corner_cells[name] = cells
    corner_exempt = {cell for cells in corner_cells.values() for cell in cells
                     if not on_rim(cell, rect)}

    # 4. edges, positioned by geometry: rim at hi, the cell one step out at lo.
    faces = {}
    for side in ("W", "E", "N", "S"):
        part = parts[side]
        need(not part.get("missing") and not part.get("composed"),
             "[parts.%s] is not usable as an edge" % side)
        (top_tile, top_z), face, step = edge_window(part, side)
        top_rule = rule_for(part, side, top_tile, hi_donor, top_z)
        face_rule = None
        if face is not None:
            face_tile, face_z = face
            face_rule = rule_for(part, side, face_tile, lo_donor, face_z)
            faces[side] = face_tile
        tdx, tdy = step
        for cell in side_cells(rect, side):
            if cell in ramp_cells:
                continue
            put(cell, top_tile, sub_at(top_rule, cell[0], cell[1]), hi,
                "edge:" + side)
            if face is None:
                continue
            out = (cell[0] + tdx, cell[1] + tdy)
            if out in ramp_cells:
                continue
            need(vm.in_playfield(bounds, out[0], out[1]),
                 "the %s face of rim cell (%d, %d) falls outside the playfield "
                 "at (%d, %d)" % (side, cell[0], cell[1], out[0], out[1]))
            put(out, face_tile, sub_at(face_rule, out[0], out[1]), lo,
                "edge:" + side)

    target = {}
    sources = {}
    for cell, (_x, _y, tile, sub, z) in base.items():
        target[cell] = (tile, sub, z)
        sources[cell] = "base"
    target.update(stamps)
    sources.update(stamp_sources)
    footprint = set(target)

    # 5. ramps, forced.
    for side, cells in ramp_footprints:
        target.update(cells)
        footprint |= set(cells)
        for cell in cells:
            sources[cell] = "ramp:" + side

    plan = {
        "rect": rect,
        "hi": hi,
        "lo": lo,
        "shift": shift,
        "target": target,
        "sources": sources,
        "footprint": footprint,
        "ramps": ramp_footprints,
        "ramp_cells": ramp_cells,
        "faces": faces,
        "corner_cells": corner_cells,
        "corner_exempt": corner_exempt,
        "conflicts": conflicts,
        "base": {cell: (tile, sub, z) for cell, (tile, sub, z) in target.items()
                 if cell in base},
    }
    check_ground_ring(before_text, plan)
    problems = geometry_problems(target, plan)
    if problems:
        rule, cell, detail = problems[0]
        raise PlanError(
            "%s: %s%s" % (rule, detail,
                          "" if len(problems) == 1 else
                          " (and %d more cells break a positional rule)"
                          % (len(problems) - 1)))
    return plan


def check_starts(text, rect, hi, lo):
    """Refuse a plateau that would bury a start cell or its 4x4 yard.

    A deployed yard lands at ``cell - (1, 1)``, so the block to keep clear is
    the 4x4 square from there; a plateau on top of it would make the start
    unusable and the house would never deploy.
    """
    x0, y0, x1, y1 = rect
    for row in mc.section_rows(text, "Waypoints"):
        if "=" not in row:
            continue
        key, value = row.split("=", 1)
        try:
            packed = int(value.strip())
        except ValueError:
            continue
        cell = vm.unpack_cell(packed)
        for dx in range(-1, 3):
            for dy in range(-1, 3):
                point = (cell[0] + dx, cell[1] + dy)
                need(not (x0 <= point[0] <= x1 and y0 <= point[1] <= y1),
                     "the island would cover start %s at (%d, %d); the 4x4 yard "
                     "must stay clear" % (key, point[0], point[1]))


def check_ground_ring(before_text, plan):
    """The ground the cliff stands on must already be at ``lo``.

    The pieces carry face art at ``lo``; stamping them onto a base at another
    height would leave a one-level step at the foot of the cliff, which the
    height-step check would (rightly) reject later.  Refusing here says why.
    """
    grid = tt.record_map(tt.records_of(before_text))
    lo = plan["lo"]
    ring = set()
    for x, y in plan["footprint"]:
        for dx, dy in DIRS.values():
            point = (x + dx, y + dy)
            if point not in plan["footprint"] and point in grid:
                ring.add(point)
    wrong = [(cell, grid[cell][2]) for cell in sorted(ring) if grid[cell][2] != lo]
    if wrong:
        cell, z = wrong[0]
        raise PlanError(
            "the ground around the island is at z %d, not lo=%d (first offender "
            "(%d, %d)); the donor cliff drops four levels, so on this base pass "
            "--hi %d --lo %d" % (z, lo, cell[0], cell[1], z + 4, z))


# ---------------------------------------------------------------- geometry
def geometry_problems(grid, plan, strict=False):
    """The four positional rules, checked against a grid of cells.

    ``grid`` maps ``(x, y)`` to ``(tile, sub, z)``.  Returns
    ``[(rule, cell, detail)]``.  With ``strict`` the corner exemption is
    ignored, which is what shows whether a corner is only quoting the donor or
    actually covering a misaligned face.
    """
    rect = plan["rect"]
    hi, lo = plan["hi"], plan["lo"]
    exempt = set() if strict else (plan.get("corner_exempt") or set())
    ramp_cells = plan.get("ramp_cells") or set()
    problems = []

    def value(cell):
        return grid.get(cell)

    def at_hi(cell):
        cell_value = value(cell)
        return cell_value is not None and cell_value[2] == hi

    def at_lo(cell):
        cell_value = value(cell)
        return cell_value is not None and cell_value[2] == lo

    # A1 -- nothing one step outside the rim may stand on the plateau.
    for side in EDGES:
        tdx, tdy = SIDE_OFFSET[side]
        for cell in side_cells(rect, side):
            out = (cell[0] + tdx, cell[1] + tdy)
            if out in ramp_cells or out in exempt:
                continue
            if at_hi(out):
                problems.append(
                    ("A1", out, "%s stands at hi=%d one step outside the %s rim"
                     % (cell_text(value(out)), hi, side)))

    # A2 -- nothing on the rim may drop to the ground.
    for side in EDGES:
        for cell in side_cells(rect, side):
            if cell in ramp_cells:
                continue
            if at_lo(cell):
                problems.append(
                    ("A2", cell, "%s sits at lo=%d on the %s rim"
                     % (cell_text(value(cell)), lo, side)))

    # A3 -- the face row of a side that has one must not have a hole.
    for side, tile in (plan.get("faces") or {}).items():
        tdx, tdy = SIDE_OFFSET[side]
        for cell in side_cells(rect, side):
            if cell in ramp_cells:
                continue
            out = (cell[0] + tdx, cell[1] + tdy)
            if out in ramp_cells or out in exempt:
                continue
            cell_value = value(out)
            if cell_value is None:
                problems.append(("A3", out, "no cell for the %s face of (%d, %d)"
                                 % (side, cell[0], cell[1])))
            elif cell_value[0] != tile or cell_value[2] != lo:
                problems.append(
                    ("A3", out, "%s is not the %s face %d at lo=%d (rim cell %s)"
                     % (cell_text(cell_value), side, tile, lo,
                        cell_text(value(cell)))))

    # A4 -- a corner's block: rim cells at hi, an outboard top needs its face.
    for name, cells in (plan.get("corner_cells") or {}).items():
        for cell in cells:
            cell_value = value(cell)
            if cell_value is None:
                problems.append(("A4", cell,
                                 "corner:%s declares a cell the map does not "
                                 "have" % name))
                continue
            if on_rim(cell, rect):
                if cell_value[2] != hi:
                    problems.append(
                        ("A4", cell, "corner:%s puts %s on the rim at z=%d, not "
                         "hi=%d" % (name, cell_text(cell_value),
                                    cell_value[2], hi)))
                continue
            if outward_distance(cell, rect) == 1 and cell_value[2] == hi:
                step = outward_step(cell, rect)
                beyond = (cell[0] + step[0], cell[1] + step[1])
                far = value(beyond)
                if far is None or far[2] != lo:
                    problems.append(
                        ("A4", cell, "corner:%s stands a rim piece at hi=%d one "
                         "step outside but (%d, %d) has no face at lo=%d"
                         % (name, hi, beyond[0], beyond[1], lo)))
    return problems


# ------------------------------------------------------------------- render
def render(before_text, plan, name=None):
    """Rewrite ``[IsoMapPack5]`` (and optionally ``Name=``), nothing else."""
    records = tt.records_of(before_text)
    index = {(record[0], record[1]): record for record in records}
    changed = 0
    for cell, (tile, sub, z) in plan["target"].items():
        record = index.get(cell)
        if record is None:
            raise PlanError("the map has no cell (%d, %d) to write" % cell)
        if (record[2], record[3], record[4]) != (tile, sub, z):
            changed += 1
        record[2], record[3], record[4], record[5] = tile, sub, z, 0
    text = tt.set_records(before_text, records)
    if name:
        text = vm.set_name(text, name)
    return text, changed


# ------------------------------------------------------------------- verify
def expected_map(plan):
    return plan["target"]


def verify(before_text, after_text, plan):
    """Every post-write assertion; returns a report, raises ``PlanError``."""
    hi, lo = plan["hi"], plan["lo"]
    before = tt.record_map(tt.records_of(before_text))
    after = tt.record_map(tt.records_of(after_text))
    footprint = plan["footprint"]
    ramp_cells = set()
    for _side, cells in plan["ramps"]:
        ramp_cells |= set(cells)

    need(set(before) == set(after),
         "the cell set changed: %d before, %d after"
         % (len(before), len(after)))

    # Positional rules first: their message names the rule and the cell, which
    # is more useful than "this cell is not what the plan said".
    problems = geometry_problems(after, plan)
    if problems:
        rule, cell, detail = problems[0]
        raise PlanError("%s: %s (%d positional rule breaks in the written map)"
                        % (rule, detail, len(problems)))

    expected = expected_map(plan)
    wrong = []
    for cell, value in expected.items():
        if after.get(cell) != value:
            wrong.append((cell, value, after.get(cell)))
    if wrong:
        raise PlanError(
            "%d cells do not match the plan (first %s: want %s, got %s)"
            % (len(wrong), wrong[0][0], wrong[0][1], wrong[0][2]))

    moved = [item for item in tt.diff_records(
        [[x, y, t, s, z, 0] for (x, y), (t, s, z) in before.items()],
        [[x, y, t, s, z, 0] for (x, y), (t, s, z) in after.items()])
        if (item[0], item[1]) not in footprint]
    if moved:
        raise PlanError("%d cells outside the footprint changed (first %s)"
                        % (len(moved), moved[0][:2]))

    # Outside a ramp the only legal steps are "same level" and "cliff face"
    # (four).  A ramp is copied verbatim, and the donor's own ramp shoulders
    # carry three-level steps between their blocks (the run template warns
    # about exactly that), so any step touching a ramp cell is the donor's
    # business, not ours -- it is counted separately instead of being called a
    # failure.
    steps = {"0": 0, "1": 0, "4": 0, "ramp": 0}
    bad_steps = []
    for (x, y), (tile, sub, z) in after.items():
        if (x, y) not in footprint:
            continue
        for dx, dy in DIRS.values():
            other = after.get((x + dx, y + dy))
            if other is None:
                continue
            delta = abs(z - other[2])
            if (x, y) in ramp_cells or (x + dx, y + dy) in ramp_cells:
                steps["ramp"] += 1
            elif delta == 0:
                steps["0"] += 1
            elif delta == 4:
                steps["4"] += 1
            else:
                bad_steps.append(((x, y), (x + dx, y + dy), delta))
    if bad_steps:
        raise PlanError(
            "%d height steps are neither 0 nor 4 (first %s: |dz|=%d)"
            % (len(bad_steps), bad_steps[0][:2], bad_steps[0][2]))

    need(closed(after, plan, ramp_cells),
         "the plateau is reachable from outside without a ramp: the cliff is "
         "not closed")
    for side, cells in plan["ramps"]:
        need(opening_works(after, plan, side, cells),
             "the %s ramp does not connect the ground to the plateau" % side)

    return {
        "cells": len(after),
        "footprint": len(footprint),
        "changed": sum(1 for cell in footprint
                       if before.get(cell) != after.get(cell)),
        "steps": steps,
        "ramps": [side for side, _cells in plan["ramps"]],
    }


def walkable_step(a, b):
    return abs(a[2] - b[2]) <= 1


def outside_start(grid, plan):
    """A cell outside the footprint to start a walk from."""
    for cell in sorted(grid):
        if cell in plan["footprint"]:
            continue
        return cell
    raise PlanError("no cell outside the island to start the closure walk")


def flood(grid, plan, blocked, start):
    """Every cell reachable from ``start`` walking one level at a time."""
    seen = {start}
    stack = [start]
    while stack:
        cell = stack.pop()
        for dx, dy in DIRS.values():
            point = (cell[0] + dx, cell[1] + dy)
            if point in seen or point in blocked or point not in grid:
                continue
            if not walkable_step(grid[cell], grid[point]):
                continue
            seen.add(point)
            stack.append(point)
    return seen


def closed(grid, plan, ramp_cells):
    """True when the plateau is walled all the way round.

    Two separate things, because either alone can be fooled: every cell of the
    rectangle's perimeter must still be at ``hi`` (a punched-out cell leaves a
    gap in the art even though a four-level drop is not walkable), and no
    one-level walk may reach the plateau while the ramps are blocked (that is
    what catches a wall that has the right heights but a hole in it).
    """
    x0, y0, x1, y1 = plan["rect"]
    perimeter = ([(x, y0) for x in range(x0, x1 + 1)]
                 + [(x, y1) for x in range(x0, x1 + 1)]
                 + [(x0, y) for y in range(y0, y1 + 1)]
                 + [(x1, y) for y in range(y0, y1 + 1)])
    for cell in perimeter:
        if grid.get(cell, (None, None, None))[2] != plan["hi"]:
            return False
    start = outside_start(grid, plan)
    reached = flood(grid, plan, ramp_cells, start)
    return not any(grid[cell][2] == plan["hi"] for cell in reached)


def opening_works(grid, plan, side, cells):
    """True when the ramp connects a ground cell to the plateau."""
    lo, hi = plan["lo"], plan["hi"]
    feet = [cell for cell in cells if grid[cell][2] == lo]
    if not feet:
        return False
    start = None
    for cell in feet:
        for dx, dy in DIRS.values():
            point = (cell[0] + dx, cell[1] + dy)
            if point in grid and point not in cells and grid[point][2] == lo:
                start = point
                break
        if start:
            break
    if start is None:
        start = feet[0]
    reached = flood(grid, plan, set(), start)
    return any(grid[cell][2] == hi for cell in reached)


# ------------------------------------------------------------------- report
def report_plan(before_text, plan, stream=None):
    """Print every rim cell's provenance and the cells that break a rule.

    The label on each cell is the piece that actually wrote it after
    first-writer-wins, so a face that never made it into the map shows up as
    ``base``/plain ground while the corner that took its place shows as
    ``corner:<name>``.  With the strict listing a table problem (a face stored
    at the rim level) and a precedence problem (a corner standing on the face
    row) are told apart at a glance.
    """
    out = stream or sys.stdout
    write = out.write
    rect = plan["rect"]
    x0, y0, x1, y1 = rect
    hi, lo = plan["hi"], plan["lo"]
    target = plan["target"]
    sources = plan["sources"]
    faces = plan.get("faces") or {}

    write("plan report: rect %d,%d,%d,%d  hi=%d lo=%d (shift %+d)\n"
          % (x0, y0, x1, y1, hi, lo, plan["shift"]))
    write("face pieces: %s\n"
          % (", ".join("%s=%s" % (side, faces[side])
                       for side in EDGES if side in faces) or "none"))
    write("sides the donor hides (no face piece): %s\n"
          % (", ".join(side for side in EDGES if side not in faces) or "none"))
    write("inner = rim - 1, face = rim + 1; labels: corner:<name> / edge:<side>"
          " / base / ramp:<side>\n")

    for side in EDGES:
        tdx, tdy = SIDE_OFFSET[side]
        cells = side_cells(rect, side)
        write("\n== side %s  rim %s=%d  face %s=%d%s\n"
              % (side, "y" if side in ("N", "S") else "x",
                 cells[0][1] if side in ("N", "S") else cells[0][0],
                 "y" if side in ("N", "S") else "x",
                 (cells[0][1] + tdy) if side in ("N", "S")
                 else (cells[0][0] + tdx),
                 "" if side in faces else "  (no face piece)"))
        write("  pos   inner(-1)   src        rim          src        "
              "face(+1)     src\n")
        for cell in cells:
            inner = ((cell[0], cell[1] - tdy) if side in ("N", "S")
                     else (cell[0] - tdx, cell[1]))
            out_cell = (cell[0] + tdx, cell[1] + tdy)
            pos = cell[1] if side in ("W", "E") else cell[0]
            write("  %4d  %-11s %-9s  %-11s %-9s  %-11s %-9s\n"
                  % (pos,
                     cell_text(target.get(inner)), sources.get(inner, "-"),
                     cell_text(target.get(cell)), sources.get(cell, "-"),
                     cell_text(target.get(out_cell)),
                     sources.get(out_cell, "-")))

    strict = geometry_problems(target, plan, strict=True)
    exempt = plan.get("corner_exempt") or set()
    write("\ncells that break a positional rule (corner exemption ignored): %d\n"
          % len(strict))
    for rule, cell, detail in strict[:24]:
        write("  %s (%d, %d) %s%s\n"
              % (rule, cell[0], cell[1], detail,
                 "  [exempt: corner cell]" if cell in exempt else ""))
    if len(strict) > 24:
        write("  ... %d more\n" % (len(strict) - 24))

    conflicts = plan.get("conflicts") or []
    height = [item for item in conflicts if item[2][2] != item[4][2]]
    write("\nprecedence: %d cells were already taken when a later piece got "
          "there; %d of those would have changed the height\n"
          % (len(conflicts), len(height)))
    for cell, first_src, first, later_src, later in height[:12]:
        write("  (%d, %d) %s %s held over %s %s\n"
              % (cell[0], cell[1], first_src, cell_text(first),
                 later_src, cell_text(later)))
    if len(height) > 12:
        write("  ... %d more\n" % (len(height) - 12))

    grid = tt.record_map(tt.records_of(before_text))
    changed = [(cell, grid.get(cell), target.get(cell)) for cell in target
               if grid.get(cell) != target.get(cell)]
    write("\nthe plan rewrites %d cells that the source map has otherwise\n"
          % len(changed))
    for cell, now, want in changed[:12]:
        write("  (%d, %d) in map %-11s -> plan %-11s %s\n"
              % (cell[0], cell[1], cell_text(now), cell_text(want),
                 sources.get(cell, "-")))
    if len(changed) > 12:
        write("  ... %d more\n" % (len(changed) - 12))


# ------------------------------------------------------------------ selftest
def synthetic_map(size=60, ground_z=1, tile=696):
    """A flat map wide enough for a 20x20 island plus margin."""
    stub = "[Map]\nSize=%d,%d,%d,%d\nLocalSize=2,2,%d,%d\n" % (
        size, size, size, size, size - 4, size - 4)
    bounds = vm.playfield_bounds(stub)
    records = [[x, y, tile, 0, ground_z, 0] for x, y in mc.playfield_cells(bounds)]
    text = "[Map]\nSize=%d,%d,%d,%d\nLocalSize=2,2,%d,%d\nTheater=SNOW\n\n" % (
        size, size, size, size, size - 4, size - 4)
    text += vm.encode_terrain(records)
    text += "\n[Waypoints]\n0=2\n"
    return text, bounds


def synthetic_parts(hi=5, lo=1):
    """A stub table with the same shape as the generated one."""
    def part(kind, tile, cells):
        return {"kind": kind, "anchor_z": hi, "cells": cells,
                "sub": {"%d@%d" % (tile, z): [2, 1, 0, 0, 0]
                        for _dx, _dy, _tile, _sub, z in cells}}

    parts = {
        "N": part("edge", 900, [[0, 0, 900, 0, hi]]),
        "S": part("edge", 901, [[0, 0, 901, 0, hi], [0, 1, 901, 1, lo]]),
        "E": part("edge", 902, [[0, 0, 902, 0, hi], [1, 0, 902, 1, lo]]),
        "W": part("edge", 903, [[0, 0, 903, 0, hi]]),
        "NE": part("corner", 904, [[0, 0, 904, 0, hi], [1, 0, 904, 1, lo]]),
        "SE": {"kind": "corner", "anchor_z": hi, "composed": True,
               "edges": ["E", "S"], "cells": []},
        "SW": part("corner", 906, [[0, 0, 906, 0, hi], [0, 1, 906, 2, lo]]),
        "NW": part("corner", 907, [[0, 0, 907, 0, hi]]),
    }
    # The stub keeps the donor's shoulder shape: the outer column stands at the
    # plateau level for the upper rows and at ground level for the lower ones,
    # so the ramp meets the surrounding cliff with a four-level step instead of
    # a three-level one.  Its real z values come from the generated table.
    ramp_cells = []
    for row in range(4):
        for offset in range(-4, 5):
            if abs(offset) == 4:
                z = hi if row < 2 else lo
            else:
                z = hi - 1 - row
            ramp_cells.append([offset, row + 1, 910, row, z])
    ramps = {"N": {"missing": True, "reason": "stub"},
             "E": {"missing": True, "reason": "stub"},
             "W": {"missing": True, "reason": "stub"},
             "S": {"anchor_z": hi, "pair": [hi, lo], "width": 9, "rows": 4,
                   "profile": [hi - 1, hi - 2, hi - 3, lo],
                   "samples": 1, "cells": ramp_cells}}
    return {"meta": {}, "parts": parts, "ramps": ramps}


def _build(text, rect, table, ramps=(), at=0.5, hi=5, lo=1):
    plan = plan_island(text, rect, hi, lo, table, ramps, at)
    after, _changed = render(text, plan)
    return plan, after


def _poke(text, cell, tile, sub, z):
    """Rewrite one cell, to feed a broken map to the checks."""
    records = tt.records_of(text)
    for record in records:
        if (record[0], record[1]) == cell:
            record[2], record[3], record[4] = tile, sub, z
    return tt.set_records(text, records)


def selftest():
    checks = []

    def check(name, condition, detail=""):
        checks.append((name, bool(condition), detail))

    text, bounds = synthetic_map()
    table = synthetic_parts()

    # 1. a 20x20 island: corners, edges and a ramp land where they should.
    rect = (40, 40, 59, 59)
    plan, after = _build(text, rect, table, ["S"])
    grid = tt.record_map(tt.records_of(after))
    check("corner NE carries its piece",
          grid[(59, 40)][0] == 904, str(grid[(59, 40)]))
    check("corner SW carries its piece",
          grid[(40, 59)][0] == 906, str(grid[(40, 59)]))
    check("north edge carries its piece",
          grid[(50, 40)][0] == 900, str(grid[(50, 40)]))
    check("east edge face sits at lo",
          grid[(60, 50)][2] == 1, str(grid[(60, 50)]))
    check("east edge rim sits at hi",
          grid[(59, 50)][2] == 5, str(grid[(59, 50)]))
    check("south edge face sits at lo",
          grid[(45, 60)][2] == 1, str(grid[(45, 60)]))
    check("south ramp replaced the edge",
          any(grid[cell][0] == 910 for cell in grid),
          "no ramp tile found")
    report = verify(text, after, plan)
    check("verify passes on a clean island", report["steps"]["4"] > 0,
          str(report["steps"]))

    # 2. outside the playfield is refused before anything is written.
    try:
        plan_island(text, (-40, -40, -20, -20), 5, 1, table)
        check("out-of-playfield rect is refused", False)
    except PlanError:
        check("out-of-playfield rect is refused", True)

    # 3. an odd side still builds (the run ends on the opposite parity).
    odd = (40, 40, 60, 59)
    plan, after = _build(text, odd, table)
    verify(text, after, plan)
    grid = tt.record_map(tt.records_of(after))
    check("odd-length side builds and verifies",
          grid[(50, 40)][0] == 900 and grid[(50, 60)][0] == 901,
          "%s / %s" % (grid[(50, 40)], grid[(50, 60)]))

    # 4. a hole in the cliff is caught by the closure walk.
    plan, after = _build(text, rect, table)
    records = tt.records_of(after)
    holed = []
    for record in records:
        if (record[0], record[1]) == (50, 59):
            record[4] = 1          # punch the south wall down to the ground
        holed.append(record)
    broken = tt.set_records(after, holed)
    broken_grid = tt.record_map(tt.records_of(broken))
    check("the closure walk sees the hole",
          not closed(broken_grid, plan, set()), "the plateau is still closed")
    try:
        verify(text, broken, plan)
        check("a hole in the cliff is caught", False)
    except PlanError:
        check("a hole in the cliff is caught", True)

    # 5. the parts table refuses a direction it does not have.
    try:
        plan_island(text, rect, 5, 1, table, ["N"])
        check("a missing ramp direction is refused", False)
    except PlanError:
        check("a missing ramp direction is refused", True)

    # 6. a start under the island is refused.
    started = text.replace("0=2\n", "0=%d\n" % vm.pack_cell(50, 50))
    try:
        plan_island(started, rect, 5, 1, table)
        check("a start under the island is refused", False)
    except PlanError as error:
        check("a start under the island is refused", "start" in str(error))

    # 7. the ground-height refusal explains itself.
    low = text
    try:
        plan_island(low, rect, 4, 0, synthetic_parts(hi=4, lo=0), ())
        check("a four-level drop on a z=1 base is refused", False)
    except PlanError as error:
        check("a four-level drop on a z=1 base is refused", True, str(error))

    # 8. geometry, not the table's dz, decides the height.  A window whose face
    #    cell is stored at the rim level must still be written as a face: this
    #    is the "+0 instead of -4" table damage the old code copied blindly.
    plan, after = _build(text, rect, table)
    polluted = synthetic_parts()
    polluted["parts"]["S"] = {
        "kind": "edge", "anchor_z": 5,
        "cells": [[0, 0, 901, 0, 5], [0, 1, 901, 1, 5]],
        "sub": {"901@5": [2, 1, 0, 0, 0], "901@1": [2, 1, 0, 0, 0]}}
    plan_p, after_p = _build(text, rect, polluted)
    grid_p = tt.record_map(tt.records_of(after_p))
    check("a polluted face dz cannot move the face",
          grid_p[(45, 59)][2] == 5 and grid_p[(45, 60)][2] == 1,
          "%s / %s" % (grid_p[(45, 59)], grid_p[(45, 60)]))
    check("a polluted face dz still verifies",
          verify(text, after_p, plan_p)["steps"]["1"] == 0)

    # 9. A1 -- a plateau piece one step outside the rim is refused.
    broken = _poke(after, (60, 50), 902, 0, 5)
    problems = geometry_problems(tt.record_map(tt.records_of(broken)), plan)
    check("A1 refuses a plateau piece outside the rim",
          "A1" in [rule for rule, _cell, _detail in problems],
          str(problems[:2]))
    try:
        verify(text, broken, plan)
        check("A1 is enforced by verify", False)
    except PlanError as error:
        check("A1 is enforced by verify", "A1" in str(error), str(error))

    # 10. A2 -- a rim cell at the ground level is refused.
    broken = _poke(after, (59, 50), 902, 0, 1)
    problems = geometry_problems(tt.record_map(tt.records_of(broken)), plan)
    check("A2 refuses a ground level on the rim",
          [rule for rule, _cell, _detail in problems] == ["A2"],
          str(problems[:2]))

    # 11. A3 -- plain ground in a face row is refused.
    broken = _poke(after, (60, 50), 696, 0, 1)
    problems = geometry_problems(tt.record_map(tt.records_of(broken)), plan)
    check("A3 refuses a hole in a face row",
          [rule for rule, _cell, _detail in problems] == ["A3"],
          str(problems[:2]))

    # 12. A4 -- a corner piece standing outside the rim with no face beyond it
    #     (the reported "top piece landed on the face row") is refused before
    #     anything is written.
    bad = synthetic_parts()
    bad["parts"]["NE"] = {
        "kind": "corner", "anchor_z": 5,
        "cells": [[0, 0, 904, 0, 5], [1, 0, 904, 1, 1], [1, 1, 904, 4, 5]],
        "sub": {"904@5": [2, 1, 0, 0, 0], "904@1": [2, 1, 0, 0, 0]}}
    try:
        plan_island(text, rect, 5, 1, bad)
        check("A4 refuses an outboard rim piece with no face", False)
    except PlanError as error:
        check("A4 refuses an outboard rim piece with no face",
              "A4" in str(error), str(error))

    # 13. A4 -- a corner declaring a ground-level cell on the rim is refused by
    #     the rim rule it would break (A2), before anything is written.
    bad = synthetic_parts()
    bad["parts"]["NW"] = {
        "kind": "corner", "anchor_z": 5,
        "cells": [[0, 0, 907, 0, 1]],
        "sub": {"907@1": [2, 1, 0, 0, 0]}}
    try:
        plan_island(text, rect, 5, 1, bad)
        check("a corner on the rim at lo is refused", False)
    except PlanError as error:
        check("a corner on the rim at lo is refused", "A2" in str(error),
              str(error))

    # 14. a donor corner keeps its chamfer (its shoulder needs the face the
    #     donor puts one step further out), and the report says so.
    table_c = synthetic_parts()
    table_c["parts"]["NE"] = {
        "kind": "corner", "anchor_z": 5,
        "cells": [[0, 0, 904, 0, 5], [1, 0, 904, 1, 1],
                  [1, 1, 904, 4, 5], [2, 1, 904, 5, 1]],
        "sub": {"904@5": [2, 1, 0, 0, 0], "904@1": [2, 1, 0, 0, 0]}}
    plan_c, after_c = _build(text, rect, table_c)
    grid_c = tt.record_map(tt.records_of(after_c))
    check("a donor corner chamfer still verifies",
          grid_c[(60, 41)][2] == 5 and grid_c[(61, 41)][2] == 1,
          "%s / %s" % (grid_c[(60, 41)], grid_c[(61, 41)]))
    buffer = io.StringIO()
    report_plan(after_c, plan_c, buffer)
    printed = buffer.getvalue()
    check("report-plan names the provenance labels",
          "corner:NE" in printed and "edge:E" in printed
          and "edge:S" in printed, "labels missing")

    # 15. report-plan names a corner that took a face row cell (precedence).
    buffer = io.StringIO()
    report_plan(after_c, plan_c, buffer)
    check("report-plan lists the corner shoulder as exempt",
          "exempt: corner cell" in buffer.getvalue(), "no exemption listed")

    failed = [name for name, ok, _detail in checks if not ok]
    for name, ok, detail in checks:
        print("%-52s %s%s" % (name, "ok" if ok else "FAIL",
                              "" if ok else "  <- " + detail))
    if failed:
        print("%d checks failed" % len(failed))
        return 1
    print("checks PASS")
    return 0


# -------------------------------------------------------------------- main
def build_parser():
    parser = argparse.ArgumentParser(
        description="Raise a rectangular plateau (square island) on a flat map.")
    parser.add_argument("--src", help="source .yrm")
    parser.add_argument("--out", help="destination .yrm")
    parser.add_argument("--rect", help="x0,y0,x1,y1 in cell space")
    parser.add_argument("--hi", type=int, help="plateau z")
    parser.add_argument("--lo", type=int, help="ground z (hi - lo must be 4)")
    parser.add_argument("--parts", default=DEFAULT_PARTS,
                        help="parts table (default: references/island-parts.toml)")
    parser.add_argument("--ramp", action="append", default=None,
                        help="open this side: N/E/S/W, repeatable or comma list")
    parser.add_argument("--ramp-at", type=float, default=0.5,
                        help="where along the side (0..1, default 0.5)")
    parser.add_argument("--name", default=None, help="ASCII map display name")
    parser.add_argument("--dry-run", action="store_true",
                        help="plan and check, write nothing")
    parser.add_argument("--report-plan", action="store_true",
                        help="print every rim cell's provenance (and the cells "
                             "that break a positional rule); works with --dry-run")
    parser.add_argument("--verify", action="store_true",
                        help="run the post-write assertions (needs --before)")
    parser.add_argument("--before", default=None,
                        help="map to diff against for --verify")
    parser.add_argument("--selftest", action="store_true",
                        help="run the synthetic checks and exit")
    return parser


def ramp_sides_of(values):
    sides = []
    for value in values or ():
        for field in value.replace(" ", "").split(","):
            if not field:
                continue
            name = field.strip().upper()
            if name not in DIRS:
                raise PlanError("--ramp wants N/E/S/W, not %r" % field)
            if name not in sides:
                sides.append(name)
    return sides


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.selftest:
        return selftest()
    for name in ("src", "rect"):
        if not getattr(args, name):
            sys.stderr.write("error: --%s is required\n" % name)
            return 2
    if not args.out and not args.dry_run:
        sys.stderr.write("error: --out is required (or pass --dry-run)\n")
        return 2
    if args.hi is None or args.lo is None:
        sys.stderr.write("error: --hi and --lo are required\n")
        return 2
    if args.verify and not args.before:
        sys.stderr.write("error: --verify needs --before\n")
        return 2
    if args.verify and not args.out:
        sys.stderr.write("error: --verify needs --out\n")
        return 2

    try:
        table = load_parts(args.parts)
        before_text = mc.read_map(args.src)
        theater = tt.theater_of(before_text)
        need(theater == table["meta"].get("theater"),
             "the parts table was measured on %s, the map is %s"
             % (table["meta"].get("theater"), theater))
        rect = parse_rect(args.rect)
        sides = ramp_sides_of(args.ramp)
        need(0.0 <= args.ramp_at <= 1.0, "--ramp-at must be between 0 and 1")
        plan = plan_island(before_text, rect, args.hi, args.lo, table,
                           sides, args.ramp_at)
        check_ground_ring(before_text, plan)
        after_text, changed = render(before_text, plan, args.name)
    except PlanError as error:
        sys.stderr.write("error: %s\n" % error)
        return 2

    print("island %s at z=%d over ground z=%d: %d cells, %d rewritten"
          % (args.rect, args.hi, args.lo, len(plan["target"]), changed))
    print("footprint %d cells, ramps: %s"
          % (len(plan["footprint"]),
             ", ".join(side for side, _cells in plan["ramps"]) or "none"))

    if args.report_plan:
        report_plan(before_text, plan)

    if args.dry_run:
        print("dry run: nothing written")
        return 0

    mc.write_map(args.out, after_text)
    print("wrote %s" % args.out)

    if args.verify:
        try:
            written = mc.read_map(args.out)
            report = verify(mc.read_map(args.before), written, plan)
        except PlanError as error:
            sys.stderr.write("verify FAIL: %s\n" % error)
            return 1
        print("verify PASS: %d cells, %d in footprint, %d changed"
              % (report["cells"], report["footprint"], report["changed"]))
        print("height steps: |dz|=0 %d, |dz|=4 %d, ramp-internal %d"
              % (report["steps"]["0"], report["steps"]["4"], report["steps"]["ramp"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
