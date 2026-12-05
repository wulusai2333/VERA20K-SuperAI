#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SHELVED 2026-12-03 -- part of the shelved direct-drawing route.

The extraction itself works (the class census and the samples are real), but the
island it feeds renders badly in game.  Do not treat the emitted table as a
capability.  See ``docs/handoff-terrain-2026-12-03.md``.

Extract the eight pieces of a *square* island (4 straight edges + 4 corners).

What this is for
----------------
``draw_island.py`` raises a rectangular plateau on a flat map.  It stamps the
piece of each boundary cell from a table read out of a real, already-working
map -- no tile is invented here.  This script finds those pieces and writes the
table.

Classification (the only rule used)
-----------------------------------
Look at a plateau cell (``z == hi``) and its four orthogonal neighbours:

* exactly one neighbour is ``lo``             -> straight edge, class N/E/S/W
* exactly two, orthogonally adjacent           -> 90 degree corner NE/SE/SW/NW
* two opposite, three, or none                 -> ridge/tip/interior, not used

``hi - lo == 4`` is what makes a pair of levels a cliff.  The pairs come from
the map's own levels; a map with ramp steps between two cliffs (sov08u has
5/6/7 between 4 and 8) still contributes both of them, because an eight-level
drop is not a cliff either.

What a piece is
---------------
One multi-cell block, not one cell.  The block's cells are found as the modal
neighbourhood of a class across its samples: a cell is part of the piece when it
carries a real tile (not the theatre's ClearTile, not the plain ground tile set)
and it appears at that offset in at least half the samples.  Plain plateau
interior is dropped -- raising the plateau is the caller's job.

``sub`` is never guessed: every ``(tile, z)`` gets a linear parity rule
``sub = (a*x + b*y + c) % m`` fitted to the donor, because the four ``sub``
slots of one cliff tile are laid out 2x2 and therefore repeat with period two.
The fit is exact when the donor's own block cells determine it, and falls back
to the whole tile population otherwise; ``fit`` records which and how well.

Ramps
-----
A ramp is a 9-wide channel whose ``z`` steps ``hi-1, hi-2, hi-3, lo`` outward.
Iso art does not rotate, so each direction needs its own donor sample; a
direction the donor does not contain is written ``missing = true`` rather than
synthesised.

Usage
-----
    python extract_island_parts.py --src <donor.map> --emit references/island-parts.toml
    python extract_island_parts.py --src <donor.map> --report
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import map_codec  # noqa: E402,F401  (importing it puts tools/ on sys.path)
import theater_terrain as tt    # noqa: E402
import veramap as vm            # noqa: E402

#: Orthogonal neighbour offsets; the letter is the side the neighbour sits on.
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}

#: Two low neighbours that are orthogonally adjacent form a convex corner.
CORNERS = {
    frozenset(("N", "E")): "NE",
    frozenset(("E", "S")): "SE",
    frozenset(("S", "W")): "SW",
    frozenset(("N", "W")): "NW",
}

EDGES = ("N", "E", "S", "W")
CORNERS_ORDER = ("NE", "SE", "SW", "NW")
CLASSES = EDGES + CORNERS_ORDER

#: A cell with this tile is void; any sample touching one is unusable.
VOID = 65535

#: A piece cell must appear at its offset in at least this share of samples.
BLOCK_SHARE = 0.85

#: Ramp channel width and depth (profile rows below the plateau row).
RAMP_WIDTH = 9
RAMP_CHANNEL = 5
RAMP_ROWS = 4


def fail(message):
    sys.stderr.write("error: %s\n" % message)
    raise SystemExit(2)


# --------------------------------------------------------------------- data
def load_grid(text):
    """``{(x, y): (tile, sub, z)}``; ``legacy`` is a loader hint, not geometry."""
    return tt.record_map(tt.records_of(text))


def low_axes(cls):
    """``(sides, axes)``: which sides face down and on which axes."""
    sides = set(cls) if len(cls) == 2 else {cls}
    axes = set()
    if "E" in sides or "W" in sides:
        axes.add("x")
    if "N" in sides or "S" in sides:
        axes.add("y")
    return sides, axes


def axis_of(cls):
    """Run direction of an edge: ``"x"`` for N/S, ``"y"`` for E/W."""
    sides, axes = low_axes(cls)
    return "x" if axes == {"y"} else "y"


def classify(grid, cell, hi, lo):
    """Class of ``cell`` under the one rule this tool uses, or ``None``.

    A neighbour that is missing or void disqualifies the cell: those are map
    borders, and the first samples of E+N / N+W on a retail map are all exactly
    that.  Treating them as corners is what produced unusable pieces before.
    """
    here = grid.get(cell)
    if here is None or here[2] != hi:
        return None
    lows = []
    for name, (dx, dy) in DIRS.items():
        neighbour = grid.get((cell[0] + dx, cell[1] + dy))
        if neighbour is None or neighbour[0] == VOID:
            return None
        if neighbour[2] == lo:
            lows.append(name)
    if len(lows) == 1:
        return lows[0]
    if len(lows) == 2:
        return CORNERS.get(frozenset(lows))
    return None


def levels_of(grid):
    return sorted({value[2] for value in grid.values()})


def cliff_pairs(grid):
    """Level pairs exactly four apart: ``[(hi, lo), ...]``, highest first."""
    levels = levels_of(grid)
    return [(hi, lo) for hi in reversed(levels) for lo in levels if hi - lo == 4]


def classified_counts(grid, hi, lo):
    counts = {name: 0 for name in CLASSES}
    for cell in grid:
        name = classify(grid, cell, hi, lo)
        if name:
            counts[name] += 1
    return counts


def choose_pair(grid):
    """The cliff pair with the most classified cells; ties go to the lower one."""
    pairs = cliff_pairs(grid)
    if not pairs:
        fail("no two terrain levels are four apart, so there is no cliff")
    scored = []
    for hi, lo in pairs:
        counts = classified_counts(grid, hi, lo)
        scored.append((sum(counts.values()), -hi, hi, lo, counts))
    scored.sort(reverse=True)
    _total, _neg, hi, lo, _counts = scored[0]
    return hi, lo, pairs


def ground_tiles(grid, lo):
    """Tiles that are just ground: mostly at ``lo`` with all-``lo`` neighbours.

    Copied pieces must never carry these -- on a different base map they are a
    foreign texture (the snow base here is tile 696, the donor's ground is
    314..318), and they are never part of a cliff block.
    """
    by_tile = collections.defaultdict(list)
    for cell, value in grid.items():
        by_tile[value[0]].append((cell, value))
    ground = set()
    for tile, cells in by_tile.items():
        lows = [value for _cell, value in cells if value[2] == lo]
        if len(lows) < 0.8 * len(cells):
            continue
        inner = 0
        for cell, value in cells:
            if value[2] != lo:
                continue
            if all((grid.get((cell[0] + dx, cell[1] + dy)) or (0, 0, None))[2] == lo
                   for dx, dy in DIRS.values()):
                inner += 1
        if inner >= 0.8 * len(lows):
            ground.add(tile)
    return ground


def clean_samples(grid, cls, hi, lo):
    """Class cells whose centre and four orthogonal neighbours are present and void-free.

    The 3x3 used to be required whole, which is too strict for real maps: a map
    can be half void (Silent(1V7) is 57% void) and a perfectly good cliff corner
    still sits next to empty space.  What actually matters is that the piece's
    own footprint is real, so the diagonals are allowed to be void or missing.
    """
    out = []
    for cell in grid:
        if classify(grid, cell, hi, lo) != cls:
            continue
        probe = [(0, 0)] + list(DIRS.values())
        ok = True
        for dx, dy in probe:
            value = grid.get((cell[0] + dx, cell[1] + dy))
            if value is None or value[0] == VOID:
                ok = False
                break
        if ok:
            out.append(cell)
    return out


def interior_margin(grid, cell):
    xs = [key[0] for key in grid]
    ys = [key[1] for key in grid]
    return min(cell[0] - min(xs), max(xs) - cell[0],
               cell[1] - min(ys), max(ys) - cell[1])


# ------------------------------------------------------------------- block
def profile_offsets(cls):
    """Offsets across the piece: one column for an edge, the window for a corner."""
    if len(cls) != 1:
        return [(dx, dy) for dy in range(-2, 3) for dx in range(-2, 3)]
    return ([(0, offset) for offset in range(-2, 3)] if axis_of(cls) == "x"
            else [(offset, 0) for offset in range(-2, 3)])


def usable_cell(value, hi, lo, ground):
    """A cell that may be copied: real art, at one of the pair's levels."""
    return (value is not None and value[0] != 0 and value[0] != VOID
            and value[0] not in ground and value[2] in (hi, lo))


def modal_block(grid, family, cls, hi, lo, ground):
    """Modal profile of an edge, over samples of one anchor tile.

    Collapsed across the run: for N/S only ``dy`` varies, for E/W only ``dx``.
    An offset is kept when a usable cell sits there in at least ``BLOCK_SHARE``
    of the family, so a one-off jag in the donor's border does not become part
    of the piece.
    """
    tally = collections.defaultdict(collections.Counter)
    subs = collections.defaultdict(collections.Counter)
    for cell in family:
        for dx, dy in profile_offsets(cls):
            value = grid.get((cell[0] + dx, cell[1] + dy))
            if not usable_cell(value, hi, lo, ground):
                continue
            tally[(dx, dy)][(value[0], value[2])] += 1
            subs[(dx, dy, value[0], value[2])][value[1]] += 1
    cells = []
    for (dx, dy), counter in tally.items():
        (tile, z), count = counter.most_common(1)[0]
        if count < BLOCK_SHARE * len(family):
            continue
        # ``sub`` is a modal too, but over the cells of the winning tile only:
        # a run's phase is constant, so the count is not diluted by it.
        sub = subs[(dx, dy, tile, z)].most_common(1)[0][0]
        cells.append([dx, dy, tile, sub, z])
    cells.sort(key=lambda row: (row[1], row[0]))
    return cells


def corner_block(grid, cell, tile, hi, lo, ground):
    """The corner piece: 4-connected cells of the anchor's own tile.

    Not "every non-ground cell in the window": that would swallow the first
    cell of each neighbouring edge and stamp it with the wrong ``sub``.  The
    piece is one tile's block (75 is three cells, 148 is four), and the edges
    own everything past it.
    """
    seen = {(0, 0)}
    queue = [(0, 0)]
    cells = []
    while queue:
        dx, dy = queue.pop()
        value = grid.get((cell[0] + dx, cell[1] + dy))
        if not usable_cell(value, hi, lo, ground) or value[0] != tile:
            continue
        cells.append([dx, dy, tile, value[1], value[2]])
        for step in DIRS.values():
            point = (dx + step[0], dy + step[1])
            if point in seen or abs(point[0]) > 2 or abs(point[1]) > 2:
                continue
            seen.add(point)
            queue.append(point)
    cells.sort(key=lambda row: (row[1], row[0]))
    return cells


def fit_sub(cells, grid, tile, z):
    """Fit ``sub = base + (a*x + b*y + c) % m`` for one ``(tile, z)``.

    ``base`` is needed: a tile's ``sub`` slots are not always numbered from
    zero (tile 153 uses 2/3 on its face row and 0/1 on its top row), and the
    pattern inside a row can be an xor of the two parities, which only a
    modulus of two expresses.  The piece's own cells decide; the donor's whole
    population of the tile is only a fallback, because one tile can serve
    several pieces whose phases differ (tile 71 is 50/50 on its own, yet
    perfectly regular inside a run).  Returns
    ``(m, a, b, c, base, rate, scope)``.
    """
    def best(points):
        # A hit means the rule reproduces the *value*, not just its residue:
        # ``0`` and ``4`` are both ``1`` modulo 2 with base 3, and accepting
        # that would silently turn a 168 top cell into the wrong slot.
        top = max(sub for _x, _y, sub in points)
        winner = None
        for m in (2, 4, 8):
            for base in range(0, 4):
                if base + m <= top:
                    continue
                for a in range(m):
                    for b in range(m):
                        for c in range(m):
                            hits = sum(1 for x, y, sub in points
                                       if base + (a * x + b * y + c) % m == sub)
                            if not hits:
                                continue
                            key = (hits / len(points), -m, -base, -a, -b, -c)
                            if winner is None or key > winner[0]:
                                winner = (key, m, a, b, c, base)
        return winner

    if not cells:
        return None
    winner = best(cells)
    if winner is not None and len(cells) >= 4:
        (rate, _m, _b, _a, _bb, _c), m, a, b, c, base = winner
        return (m, a, b, c, base, rate, "piece")
    population = [(cell[0], cell[1], value[1])
                  for cell, value in grid.items()
                  if value[0] == tile and value[2] == z]
    if len(population) >= 4:
        global_winner = best(population)
        if global_winner is not None:
            (rate, _m, _b, _a, _bb, _c), m, a, b, c, base = global_winner
            if rate >= 0.95:
                return (m, a, b, c, base, rate, "donor")
    if winner is None:
        return None
    (rate, _m, _b, _a, _bb, _c), m, a, b, c, base = winner
    return (m, a, b, c, base, rate, "piece")


def sub_of(formula, x, y):
    m, a, b, c, base = formula[0], formula[1], formula[2], formula[3], formula[4]
    return base + (a * x + b * y + c) % m


# ------------------------------------------------------------------ extract
def _missing(cls, reason):
    return {"class": cls, "kind": "edge" if len(cls) == 1 else "corner",
            "missing": True, "reason": reason}


def _formulas(grid, block, family):
    """One sub rule per ``(tile, z)`` used by the block."""
    formulas = {}
    for dx, dy, tile, _sub, z in block:
        key = (tile, z)
        if key in formulas:
            continue
        points = []
        for cell in family:
            value = grid.get((cell[0] + dx, cell[1] + dy))
            if value is not None and value[0] == tile and value[2] == z:
                points.append((cell[0] + dx, cell[1] + dy, value[1]))
        formulas[key] = fit_sub(points, grid, tile, z)
    return formulas


def _agreement(grid, samples, block, formulas, kind):
    """Replay the piece on every family sample, cell by cell.

    An edge is placed at any run position, so its ``sub`` must come from the
    parity rule.  A corner is stamped once at the corner cell, so its ``sub``
    is the literal one recorded for that offset -- that is also what keeps the
    corner's own block consistent when the donor's phase differs elsewhere.
    """
    matched = total = 0
    for cell in samples:
        for dx, dy, tile, sub, z in block:
            value = grid.get((cell[0] + dx, cell[1] + dy))
            total += 1
            if value is None or value[0] != tile or value[2] != z:
                continue
            if kind == "corner":
                expected = sub
            else:
                formula = formulas.get((tile, z))
                expected = sub_of(formula, cell[0] + dx, cell[1] + dy) if formula else None
            if expected == value[1]:
                matched += 1
    return matched / total if total else 0.0


def extract_part(grid, cls, hi, lo, ground, candidates):
    """One class: anchor family, block, per-tile sub rules, confidence, period."""
    samples = clean_samples(grid, cls, hi, lo)
    if not samples:
        return _missing(cls, "no clean %s sample: every candidate touches a map "
                             "border or a void cell" % cls)
    counts = collections.Counter(grid[cell][0] for cell in samples)
    anchor_tile = counts.most_common(1)[0][0]

    if len(cls) == 1:
        family = [cell for cell in samples if grid[cell][0] == anchor_tile]
        block = modal_block(grid, family, cls, hi, lo, ground)
    else:
        # A corner piece has more than one classified cell, and each of them
        # sits at a different place in the piece -- so the window of *one*
        # canonical cell is the piece, not the average of all of them.
        pool = [cell for cell in samples if grid[cell][0] == anchor_tile]
        sub_mode = collections.Counter(grid[cell][1] for cell in pool).most_common(1)[0][0]
        pool = [cell for cell in pool if grid[cell][1] == sub_mode]
        pool.sort(key=lambda cell: (-interior_margin(grid, cell), cell[1], cell[0]))
        canonical = pool[0]
        block = corner_block(grid, canonical, anchor_tile, hi, lo, ground)
        family = [cell for cell in samples
                  if grid[cell][0] == anchor_tile and grid[cell][1] == sub_mode]
    if not block:
        return _missing(cls, "no modal block for %s (all its cells are "
                             "ClearTile or plain ground)" % cls)

    formulas = _formulas(grid, block, family)
    kind = "edge" if len(cls) == 1 else "corner"
    agreement = _agreement(grid, family, block, formulas, kind)
    return {
        "class": cls,
        "kind": kind,
        "missing": False,
        "axis": axis_of(cls) if len(cls) == 1 else None,
        "anchor_z": hi,
        "anchor_tile": anchor_tile,
        "samples": len(samples),
        "family": len(family),
        "candidates": min(candidates, len(family)),
        "agreement": agreement,
        "block": block,
        "tiles": [tile for tile, _count in counts.most_common(4)],
        "alternates": [tile for tile, _count in counts.most_common()[1:4]],
        "formulas": formulas,
        "period": 2 if len(cls) == 1 else None,
    }


#: The two edges that meet at each corner.
CORNER_EDGES = {"NE": ("N", "E"), "SE": ("E", "S"),
                "SW": ("S", "W"), "NW": ("N", "W")}


def mark_composed(parts):
    """Flag corners the donor does not build from a piece of their own.

    When a corner's anchor tile is the tile of one of its two edges, the donor
    is letting the edge pieces meet at the corner (sov08u does exactly that for
    E+S: tile 163 runs straight through).  There is then no corner block to
    copy, and ``draw_island.py`` composes the corner from the two edges instead
    of pretending an edge profile is a corner.
    """
    for corner, edges in CORNER_EDGES.items():
        part = parts[corner]
        if part.get("missing"):
            continue
        tile = part.get("anchor_tile")
        shared = [edge for edge in edges
                  if not parts[edge].get("missing")
                  and parts[edge].get("anchor_tile") == tile]
        if shared:
            part["composed"] = True
            part["edges"] = list(edges)
            part["usable"] = False
            part["reason"] = (
                "the donor forms this corner from the %s and %s pieces (tile %d "
                "is already an edge tile), so it has no piece of its own"
                % (edges[0], edges[1], tile))
        else:
            part["composed"] = False
            part["usable"] = True
    return parts


# ------------------------------------------------------------------- ramps
def ramp_profile(hi, lo):
    return [hi - step for step in range(1, RAMP_ROWS)] + [lo]


def ramp_channel_ok(grid, cell, step, hi, lo):
    """The 5-wide channel matches ``hi-1, hi-2, hi-3, lo`` one row at a time."""
    dx, dy = step
    lateral = (dy, -dx)
    profile = ramp_profile(hi, lo)
    for row in range(RAMP_ROWS):
        want = profile[row]
        for offset in range(-(RAMP_CHANNEL // 2), RAMP_CHANNEL // 2 + 1):
            probe = (cell[0] + dx * (row + 1) + lateral[0] * offset,
                     cell[1] + dy * (row + 1) + lateral[1] * offset)
            value = grid.get(probe)
            if value is None or value[0] == VOID or value[2] != want:
                return False
    return True


def ramp_window(grid, cell, step):
    """``[(dx, dy, value), ...]`` for the 9-wide, plateau-row-plus-4 window."""
    dx, dy = step
    lateral = (dy, -dx)
    out = []
    for row in range(RAMP_ROWS + 1):
        for offset in range(-4, 5):
            point = (cell[0] + dx * row + lateral[0] * offset,
                     cell[1] + dy * row + lateral[1] * offset)
            out.append((dx * row + lateral[0] * offset,
                        dy * row + lateral[1] * offset,
                        grid.get(point)))
    return out


def extract_ramp(grid, name, hi, lo, ground):
    step = DIRS[name]
    found = []
    for cell in grid:
        if grid[cell][2] != hi:
            continue
        if not ramp_channel_ok(grid, cell, step, hi, lo):
            continue
        window = ramp_window(grid, cell, step)
        if not all(value is not None and value[0] != VOID for _dx, _dy, value in window):
            continue
        found.append((interior_margin(grid, cell), cell, window))
    if not found:
        return {"class": name, "missing": True,
                "reason": "no clean 9-wide channel stepping %d/%d/%d/%d toward %s"
                          % (hi - 1, hi - 2, hi - 3, lo, name)}
    found.sort(key=lambda item: (-item[0], item[1][1], item[1][0]))
    margin, cell, window = found[0]
    kept = []
    for dx, dy, value in window:
        tile, sub, z = value
        # ClearTile means "nothing here"; plain ground would drag the donor's
        # ground texture onto a map that uses another one.
        if tile == 0 or tile in ground:
            continue
        kept.append([dx, dy, tile, sub, z])
    return {
        "class": name,
        "missing": False,
        "anchor": cell,
        "anchor_z": hi,
        "pair": (hi, lo),
        "width": RAMP_WIDTH,
        "rows": RAMP_ROWS,
        "profile": ramp_profile(hi, lo),
        "samples": len(found),
        "margin": margin,
        "cells": kept,
    }


def extract_ramps(grid, pairs, ground):
    """Best pair for ramps, then one sample per direction."""
    best = None
    for hi, lo in pairs:
        ramps = {name: extract_ramp(grid, name, hi, lo, ground) for name in EDGES}
        score = sum(1 for ramp in ramps.values() if not ramp.get("missing"))
        if best is None or score > best[0]:
            best = (score, hi, lo, ramps)
        if score == len(EDGES):
            break
    _score, hi, lo, ramps = best
    return hi, lo, ramps


# -------------------------------------------------------------------- emit
def _fmt_cells(cells):
    lines = []
    for dx, dy, tile, sub, z in sorted(cells, key=lambda row: (row[1], row[0])):
        lines.append("  [%d, %d, %d, %d, %d]," % (dx, dy, tile, sub, z))
    return "\n".join(lines)


def _quote(value):
    return '"%s"' % str(value).replace("\\", "\\\\").replace('"', '\\"')


def emit_toml(path, meta, parts, ramps):
    lines = []
    add = lines.append
    add("# Square-island cliff parts for draw_island.py -- GENERATED FILE.")
    add("#")
    add("# Every cell below was read out of the donor map named in [meta]; tile,")
    add("# z and the sub rule are reproduced from it.  Nothing is synthesised.")
    add("# Regenerate with:")
    add("#   python extract_island_parts.py --src <donor> --emit %s"
        % os.path.basename(path))
    add("")
    add("schema = 1")
    add("")
    add("[meta]")
    for key in ("source_map", "source_sha256", "theater", "generated", "generator"):
        add("%s = %s" % (key, _quote(meta[key])))
    add("pair = [%d, %d]" % meta["pair"])
    add("cliff_pairs = [%s]" % ", ".join("[%d, %d]" % pair for pair in meta["cliff_pairs"]))
    add("clear_tile = %d" % meta["clear_tile"])
    add("ground_tiles = [%s]" % ", ".join(str(tile) for tile in meta["ground_tiles"]))
    add("classes = [%s]" % ", ".join(_quote(name) for name in CLASSES))
    add("notes = %s" % _quote(meta["notes"]))
    add("")
    for name in CLASSES:
        part = parts[name]
        add("[parts.%s]" % name)
        if part.get("missing"):
            add("missing = true")
            add("reason = %s" % _quote(part["reason"]))
            add("")
            continue
        add("kind = %s" % _quote(part["kind"]))
        add("anchor_z = %d" % part["anchor_z"])
        if part.get("composed"):
            add("composed = true")
            add("edges = [%s]" % ", ".join(_quote(edge) for edge in part["edges"]))
            add("samples = %d" % part["samples"])
            add("reason = %s" % _quote(part["reason"]))
            add("")
            continue
        if part["axis"]:
            add("axis = %s" % _quote(part["axis"]))
        add("samples = %d" % part["samples"])
        add("family = %d" % part["family"])
        add("candidates = %d" % part["candidates"])
        add("agreement = %.3f" % part["agreement"])
        add("tiles = [%s]" % ", ".join(str(tile) for tile in part["tiles"]))
        add("alternates = [%s]" % ", ".join(str(tile) for tile in part["alternates"]))
        if part["period"] is None:
            add('period = "null"')
            add("period_note = %s" % _quote(
                "corner: stamped once, never repeated along an edge"))
        else:
            add("period = 2")
        add("sub_rule = %s" % _quote("parity"))
        add("cells = [")
        add(_fmt_cells(part["block"]))
        add("]")
        add("")
        add("[parts.%s.sub]" % name)
        for (tile, z), formula in sorted(part["formulas"].items()):
            if formula is None:
                add("# tile %d at z %d: no fit" % (tile, z))
                continue
            m, a, b, c, base, rate, scope = formula
            add("%s = [%d, %d, %d, %d, %d]   # sub = %d + (%d*x + %d*y + %d) %% %d, "
                "fit %.2f (%s)" % ('"%d@%d"' % (tile, z), m, a, b, c, base,
                                   base, a, b, c, m, rate, scope))
        add("")
    for name in EDGES:
        ramp = ramps[name]
        add("[ramps.%s]" % name)
        if ramp.get("missing"):
            add("missing = true")
            add("reason = %s" % _quote(ramp["reason"]))
            add("")
            continue
        add("anchor_z = %d" % ramp["anchor_z"])
        add("pair = [%d, %d]" % ramp["pair"])
        add("width = %d" % ramp["width"])
        add("rows = %d" % ramp["rows"])
        add("profile = [%s]" % ", ".join(str(z) for z in ramp["profile"]))
        add("samples = %d" % ramp["samples"])
        add("cells = [")
        add(_fmt_cells(ramp["cells"]))
        add("]")
        add("")
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines).rstrip("\n") + "\n")


# ------------------------------------------------------------------ report
def report(pair, pairs, parts, ramps):
    print("donor cliff pairs (levels four apart): %s"
          % ", ".join("%d->%d" % (hi, lo) for hi, lo in pairs))
    print("chosen pair: hi=%d lo=%d" % pair)
    print()
    print("%-5s %-7s %8s %10s %10s %7s  %s"
          % ("class", "kind", "samples", "candidates", "agreement", "period", "usable"))
    print("-" * 74)
    for name in CLASSES:
        part = parts[name]
        if part.get("missing"):
            print("%-5s %-7s %8s %10s %10s %7s  NO (%s)"
                  % (name, "-", 0, 0, "-", "-", part["reason"]))
            continue
        usable = "yes"
        if part.get("composed"):
            usable = "composed (%s+%s)" % tuple(part["edges"])
        elif part["agreement"] < 0.30:
            usable = "low confidence"
        print("%-5s %-7s %8d %10d %10.3f %7s  %s"
              % (name, part["kind"], part["samples"], part["candidates"],
                 part["agreement"],
                 part["period"] if part["period"] else "null", usable))
    print()
    print("%-5s %-7s %8s %7s  %s" % ("ramp", "kind", "samples", "width", "usable"))
    print("-" * 74)
    for name in EDGES:
        ramp = ramps[name]
        if ramp.get("missing"):
            print("%-5s %-7s %8s %7d  NO (%s)"
                  % (name, "ramp", 0, RAMP_WIDTH, ramp["reason"]))
        else:
            print("%-5s %-7s %8d %7d  yes"
                  % (name, "ramp", ramp["samples"], ramp["width"]))


# -------------------------------------------------------------------- main
def build_parser():
    parser = argparse.ArgumentParser(
        description="Extract square-island cliff parts from a real map.")
    parser.add_argument("--src", required=True,
                        help="donor .map/.yrm (must be a real, working map)")
    parser.add_argument("--theater", default=None,
                        help="expected theatre; a mismatch is refused")
    parser.add_argument("--emit", default=None, metavar="TOML",
                        help="write the parts table here")
    parser.add_argument("--report", action="store_true",
                        help="print the per-class sample/agreement/period table")
    parser.add_argument("--candidates", type=int, default=3,
                        help="candidate samples compared per class (default 3)")
    parser.add_argument("--pair", default=None, metavar="HI,LO",
                        help="force a cliff pair instead of choosing the busiest")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not os.path.isfile(args.src):
        fail("no such donor map: %s" % args.src)
    raw = open(args.src, "rb").read()
    text = raw.decode("latin-1")
    theater = tt.theater_of(text)
    if args.theater and args.theater.strip().lower() != theater:
        fail("donor theatre is %s, not %s" % (theater, args.theater))
    grid = load_grid(text)

    if args.pair:
        try:
            hi, lo = [int(field) for field in args.pair.split(",")]
        except ValueError:
            fail("--pair wants HI,LO")
        if hi - lo != 4:
            fail("--pair needs hi - lo == 4")
        pairs = cliff_pairs(grid)
    else:
        hi, lo, pairs = choose_pair(grid)

    ground = ground_tiles(grid, lo)
    parts = {name: extract_part(grid, name, hi, lo, ground, args.candidates)
             for name in CLASSES}
    parts = mark_composed(parts)
    ramp_hi, ramp_lo, ramps = extract_ramps(grid, pairs, ground)

    if args.report:
        report((hi, lo), pairs, parts, ramps)

    if args.emit:
        missing = [name for name in CLASSES if parts[name].get("missing")]
        if missing:
            fail("no clean sample for %s; refusing to emit a table with holes"
                 % ", ".join(missing))
        meta = {
            "source_map": os.path.abspath(args.src),
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "theater": theater,
            "generated": datetime.date.today().isoformat(),
            "generator": "extract_island_parts.py",
            "pair": (hi, lo),
            "cliff_pairs": pairs,
            "clear_tile": 0,
            "ground_tiles": sorted(ground),
            "notes": "0 is the theatre's ClearTile and the plain ground tiles "
                     "are never copied, so a piece can be stamped onto a base "
                     "map with a different ground texture. sub is a parity "
                     "rule: sub = base + (a*x + b*y + c) %% m, derived from the donor, "
                     "never guessed.",
        }
        emit_toml(args.emit, meta, parts, ramps)
        print("wrote %s (%d parts, %d ramps, ramp pair %d->%d)"
              % (args.emit, len(CLASSES),
                 sum(1 for ramp in ramps.values() if not ramp.get("missing")),
                 ramp_hi, ramp_lo))

    if not args.report and not args.emit:
        fail("nothing to do: pass --emit and/or --report")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
