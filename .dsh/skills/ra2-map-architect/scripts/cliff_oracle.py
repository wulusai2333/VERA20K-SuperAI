#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Score a map's cliff pieces against the RMG selector, and say how far off.

The cliff-piece table in :mod:`theater_terrain` is the *random map generator's*
face selector: it is fed by a neighbour mask where a set bit means "that
neighbour sits exactly one level higher" (``level + 4``,
``island_passes.rs:48, :59-70``).  A hand-drawn FA2 map has no reason to follow
that rule, so this tool exists to measure the disagreement, not to prove anyone
wrong:

* it re-derives the mask from the stored ``z`` of every cliff-band cell,
* looks the piece up in the same table the engine uses,
* compares that with the tile actually stored (``tile = cliff_set + piece - 1``,
  ``cliff_materialization.rs:190``),
* and reports the hit rate, the piece histogram and a handful of mismatches.

Both mask directions are always scored -- "neighbours at z+4" and "at z-4" --
so a report can tell "the direction is inverted" apart from "the map follows a
different convention" instead of guessing.  A low hit rate is a finding, never
an error: the exit code is 0 for any report and 2 only for a bad argument or an
unreadable map.

    python cliff_oracle.py --selftest
    python cliff_oracle.py --map maps/SuperAI-IceLake-1v7.yrm
    python cliff_oracle.py --map maps/SuperAI-IceLake-1v7.yrm --window 80
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402
import theater_terrain as tt  # noqa: E402

vm = mc.vm

#: Bit -> cell step, so a mask can be computed for any neighbour by bit.
BIT_STEP = {bit: (dx, dy) for _name, bit, dx, dy in tt.DIRECTIONS}

#: Scored directions.  The first two are the contract (``level+4`` vs
#: ``level-4``); the +-1 rows are a probe for maps whose stored ``z`` has not
#: been normalised to the engine's 4-unit step, which is worth seeing before
#: concluding the table does not apply at all.
DELTAS = (
    (4, "neighbours at z+4 (required: island_passes.rs:48 level+4)"),
    (-4, "neighbours at z-4 (required: inverted convention)"),
    (1, "probe: neighbours at z+1 (stored z not normalised)"),
    (-1, "probe: neighbours at z-1"),
)


def fail(msg):
    print("cliff_oracle: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)


# ---------------------------------------------------------------------- masks
def mask_at(grid, x, y, delta):
    """Neighbour mask of ``(x, y)``: bit set when that neighbour's z is +delta.

    ``grid`` maps ``(x, y)`` to ``(tile, sub, z)``.  Cells off the grid simply
    do not set a bit, which matches the engine skipping neighbours outside the
    diamond (``island_passes.rs:61-63``).
    """
    cell = grid.get((x, y))
    if cell is None:
        return 0
    level = cell[2]
    mask = 0
    for _name, bit, dx, dy in tt.DIRECTIONS:
        neighbour = grid.get((x + dx, y + dy))
        if neighbour is not None and neighbour[2] == level + delta:
            mask |= bit
    return mask


def piece_of(tile, band):
    """Piece number of one cliff tile; ``tile = band_lo + piece - 1``."""
    return tile - band[0] + 1


def expected_for(grid, x, y, delta, mask=None):
    """Candidates the RMG selector would pick for the cell ``(x, y)``."""
    if mask is None:
        mask = mask_at(grid, x, y, delta)
    return tt.piece_candidates(
        mask, lambda bit: mask_at(grid, x + BIT_STEP[bit][0],
                                  y + BIT_STEP[bit][1], delta))


# -------------------------------------------------------------------- scoring
def analyze(grid, band, delta, cells=None):
    """Score every cell of ``cells`` whose tile falls in ``band``.

    ``cells`` limits which cells are *scored*; neighbours are still read from
    the whole ``grid``, because a windowed run must not invent a border.
    """
    lo, hi = band
    stats = {
        "band": band, "delta": delta, "cells": 0, "zero_mask": 0,
        "exact": 0, "family": 0, "unreachable": {},
        "mask_hist": {}, "piece_hist": {}, "z_hist": {},
        "samples": [],
    }
    if hi < lo:  # the theater may declare this group with zero tiles
        return stats
    for cell in (grid if cells is None else cells):
        value = grid.get(cell)
        if value is None:
            continue
        tile, _sub, z = value
        if not lo <= tile <= hi:
            continue
        piece = piece_of(tile, band)
        mask = mask_at(grid, cell[0], cell[1], delta)
        candidates = expected_for(grid, cell[0], cell[1], delta, mask)
        stats["cells"] += 1
        stats["piece_hist"][piece] = stats["piece_hist"].get(piece, 0) + 1
        stats["z_hist"][z] = stats["z_hist"].get(z, 0) + 1
        stats["mask_hist"][mask] = stats["mask_hist"].get(mask, 0) + 1
        if mask == 0:
            stats["zero_mask"] += 1
        if candidates and candidates[0] == piece:
            stats["exact"] += 1
        elif candidates and piece in candidates:
            stats["family"] += 1
        else:
            stats["samples"].append(
                (cell[0], cell[1], tile, piece, mask, z, candidates))
            if piece in tt.UNREACHABLE:
                stats["unreachable"][piece] = (
                    stats["unreachable"].get(piece, 0) + 1)
    return stats


def band_cells(grid, band):
    """Every cell whose tile is in ``band`` (no window, no height test)."""
    lo, hi = band
    if hi < lo:
        return []
    return [cell for cell, value in grid.items() if lo <= value[0] <= hi]


def stepped_cells(grid, delta):
    """Cells with at least one neighbour exactly ``delta`` away in z."""
    return [cell for cell in grid
            if mask_at(grid, cell[0], cell[1], delta) != 0]


# --------------------------------------------------------------------- report
def _percent(part, total):
    return "%d/%d (%.1f%%)" % (part, total, 100.0 * part / total if total else 0.0)


def _sample_line(sample):
    x, y, tile, piece, mask, z, candidates = sample
    want = ("(%s)" % ",".join(str(piece_) for piece_ in candidates)
            if candidates else "no piece (engine leaves ground)")
    return ("    (%4d,%4d) tile=%3d piece=%2d mask=0x%02X z=%d -> expected %s"
            % (x, y, tile, piece, mask, z, want))


def report(args):
    try:
        text = mc.read_map(args.map)
    except OSError as exc:
        fail("cannot read map %s: %s" % (args.map, exc))
    theater = tt.theater_of(text)
    try:
        records = tt.records_of(text)
    except SystemExit:
        raise
    except Exception as exc:  # base64 / struct / lzo: all "this map is unreadable"
        fail("cannot decode [IsoMapPack5] of %s: %s" % (args.map, exc))
    grid = {(r[0], r[1]): (r[2], r[3], r[4]) for r in records}

    bands = tt.bands(theater, args.theater_ini)
    band = bands["cliff"]
    scored = None
    if args.window:
        xs = [r[0] for r in records]
        ys = [r[1] for r in records]
        cx, cy = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
        half = args.window // 2
        # Only scoring is windowed: neighbours still come from the whole grid,
        # or a windowed run would invent a cliff at its own border.
        scored = [cell for cell in grid
                  if abs(cell[0] - cx) <= half and abs(cell[1] - cy) <= half]

    cliff_cells = band_cells(grid, band)
    print("map         : %s" % args.map)
    print("theater     : %s" % theater)
    print("cliff band  : %s" % _band_text(band))
    print("cells       : %d in map, %s scored"
          % (len(grid), len(scored) if scored is not None else "all"))
    if scored is not None:
        print("window      : %dx%d box centred on (%d, %d)"
              % (args.window, args.window, cx, cy))
    print("cliff cells : %d in the cliff band" % len(cliff_cells))
    for name, delta in (("z+4", 4), ("z-4", -4)):
        inside = sum(1 for cell in cliff_cells
                     if mask_at(grid, cell[0], cell[1], delta))
        print("  %-3s step : %d of %d cliff cell(s) see one (%d map-wide)"
              % (name, inside, len(cliff_cells),
                 len(stepped_cells(grid, delta))))
    water = bands.get("water_cliff", (0, -1))
    if water[1] >= water[0]:
        print("water cliffs: %d cell(s) in %d..%d (not scored: different set)"
              % (len(band_cells(grid, water)), water[0], water[1]))
    if not cliff_cells:
        print("RESULT: no cliff-band cells, nothing to score")
        return 0

    runs = []
    for delta, label in DELTAS:
        stats = analyze(grid, band, delta, scored)
        runs.append((delta, label, stats))
        print("")
        print("delta %+d: %s" % (delta, label))
        if stats["cells"] == 0:
            print("  no cliff cell inside the window")
            continue
        print("  masks      : %d of %d cliff cells see no such neighbour (mask 0)"
              % (stats["zero_mask"], stats["cells"]))
        print("  exact      : %s" % _percent(stats["exact"], stats["cells"]))
        print("  family     : %s (variant pieces of the same pattern count)"
              % _percent(stats["family"], stats["cells"]))
        if stats["unreachable"]:
            print("  out-of-model: %d cell(s) use a piece the selector never "
                  "emits: %s" % (sum(stats["unreachable"].values()),
                                 " ".join("piece %d x%d" % item
                                          for item in sorted(
                                              stats["unreachable"].items()))))

    total = sum(stats["cells"] for _delta, _label, stats in runs)
    print("")
    print("pieces      : %s" % " ".join(
        "piece %d:%d" % (piece, count) for piece, count in
        sorted(runs[0][2]["piece_hist"].items())))
    print("mask bits   : %s (delta +4)" % " ".join(
        "0x%02X:%d" % (mask, count) for mask, count in
        sorted(runs[0][2]["mask_hist"].items())))
    print("z levels    : %s" % " ".join(
        "z=%d:%d" % (z, count) for z, count in
        sorted(runs[0][2]["z_hist"].items())))

    # Show the mismatches of the direction that matched best: if z+4 and z-4
    # score the same, the first (the contract's default) wins.
    best = max(runs, key=lambda run: (run[2]["exact"], run[2]["family"]))
    print("")
    print("mismatch samples (delta %+d, up to %d):"
          % (best[0], args.samples))
    samples = best[2]["samples"][:args.samples]
    if samples:
        for sample in samples:
            print(_sample_line(sample))
        if len(best[2]["samples"]) > len(samples):
            print("    ... %d more" % (len(best[2]["samples"]) - len(samples)))
    else:
        print("    none")

    print("")
    print("notes:")
    print("  - this is the RMG selector (cliff_materialization.rs:110-209), a")
    print("    diagnostic model; a hand-drawn map is not required to agree.")
    if best[2]["cells"] < 30:
        print("  - sample is %d cliff cell(s): a rate over <30 cells is weak"
              % best[2]["cells"])
        print("    evidence either way, not a verdict on the table.")
    if runs[0][2]["zero_mask"] * 2 > runs[0][2]["cells"]:
        print("  - most cells have an all-zero mask, so the stored z does not"
              " carry")
        print("    the engine's 4-unit step; see the probe rows above.")
    if runs[0][2].get("unreachable"):
        print("  - pieces %s are never emitted by that selector, so those"
              % ",".join(str(p) for p in sorted(runs[0][2]["unreachable"])))
        print("    cells follow another convention, not a broken table.")
    print("RESULT: report only; a low hit rate is a finding, not an error")
    return 0


def _band_text(band):
    lo, hi = band
    return "%d..%d (empty)" % (lo, hi) if hi < lo else "%d..%d (%d pieces)" % (
        lo, hi, hi - lo + 1)


# ------------------------------------------------------------------- selftest
def selftest():
    """A 6x6 synthetic height map: no file is read, no INI is resolved."""
    checks = []

    def check(name, condition):
        if not condition:
            fail("selftest: %s" % name)
        checks.append(name)

    # 1) One higher neighbour sets exactly its own bit.
    for name, bit, dx, dy in tt.DIRECTIONS:
        grid = {(0, 0): (0, 0, 1), (dx, dy): (0, 0, 5)}
        check("DIR %s sets bit 0x%02X" % (name, bit),
              mask_at(grid, 0, 0, 4) == bit)
        check("DIR %s ignores the opposite direction" % name,
              mask_at(grid, dx, dy, 4) != bit)

    # 2) A 6x6 map with one raised pillar at (2,2): each of the four cardinal
    #    neighbours sees exactly that pillar one level up, so each mask is a
    #    single bit and the table must name one piece per bit.  A straight wall
    #    is a bad fixture here: its diagonal neighbours are elevated too, so the
    #    mask is never a single bit.
    def pillar_grid(pieces, high=5, low=1):
        grid = {(x, y): (0, 0, low) for x in range(6) for y in range(6)}
        grid[(2, 2)] = (0, 0, high)
        for cell, piece in pieces.items():
            grid[cell] = (49 + piece - 1, 0, low)
        return grid

    pillar = {(2, 1): 26, (1, 2): 38, (3, 2): 18, (2, 3): 8}
    check("each pillar neighbour sees exactly one bit",
          [mask_at(pillar_grid(pillar), cell[0], cell[1], 4)
           for cell in pillar] == [0x08, 0x02, 0x20, 0x80])
    good = analyze(pillar_grid(pillar), (49, 88), 4)
    check("6x6 pillar scores 4/4 exact", good["cells"] == 4
          and good["exact"] == 4)
    check("6x6 pillar has no mismatch samples", good["samples"] == [])
    check("6x6 pillar piece histogram holds the four bits",
          good["piece_hist"] == {8: 1, 18: 1, 26: 1, 38: 1})

    wrong = dict(pillar)
    wrong[(3, 2)] = 7
    bad = analyze(pillar_grid(wrong), (49, 88), 4)
    check("one wrong piece scores 3/4", bad["cells"] == 4 and bad["exact"] == 3)
    check("the wrong piece is reported, not swallowed", len(bad["samples"]) == 1)
    check("sample carries coord/tile/piece/mask/z",
          bad["samples"][0][:6] == (3, 2, 55, 7, 0x20, 1))
    check("sample carries the expected candidates",
          bad["samples"][0][6] == (18,))

    # 3) The same four pieces, but the neighbour is one level DOWN: a pit is
    #    the inverted mask.  Only the -4 direction can score it, which is the
    #    whole point of reporting both directions.
    pit = {(2, 1): 26, (1, 2): 38, (3, 2): 18, (2, 3): 8}
    check("inverted direction keeps the same four pieces",
          analyze(pillar_grid(pit, high=1, low=5), (49, 88), -4)["exact"] == 4)
    check("the two directions are scored separately",
          analyze(pillar_grid(pit, high=1, low=5), (49, 88), 4)["exact"] == 0
          and analyze(pillar_grid(pit, high=1, low=5), (49, 88), -4)["exact"] == 4)
    check("delta is part of the stats",
          {analyze(pillar_grid(pillar), (49, 88), delta)["delta"]
           for delta in (4, -4)} == {4, -4})

    # 4) Band edge cases and the table itself.
    check("an empty band scores nothing",
          analyze(pillar_grid(pillar), (148, 147), 4)["cells"] == 0)
    check("a cell outside the band is not scored",
          analyze({(0, 0): (0, 0, 1)}, (49, 88), 4)["cells"] == 0)
    table = tt.cliff_pieces()
    for name, value in table.items():
        mask = 0
        for part in name.split("|"):
            mask |= tt.BIT_OF[part]
        candidates = tt.piece_candidates(mask)
        widened = tt.piece_candidates(mask, lambda _bit: 0xFF)
        check("TABLE %s -> %d is what the selector returns" % (name, value),
              value in candidates or value in widened)
    check("no-direction mask has no piece", tt.piece_candidates(0) == ())
    check("piece 18 is the sole W answer", tt.piece_candidates(0x20) == (18,))
    check("piece 39 is the sole N|E answer",
          tt.piece_candidates(0x82) == (39,))
    check("a corner keeps both RNG variants",
          set(tt.piece_candidates(0x40)) >= {12, 13, 14})

    print("selftest: %d checks PASS" % len(checks))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--map", help="map to score (.yrm/.map/.mpr)")
    parser.add_argument("--theater-ini", help="theater INI instead of discovery")
    parser.add_argument("--window", type=int,
                        help="score only an N x N box around the map centre")
    parser.add_argument("--samples", type=int, default=6,
                        help="mismatch samples to print (default 6)")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.map:
        parser.error("--map is required (or pass --selftest)")
    if args.window is not None and args.window < 1:
        parser.error("--window must be >= 1")
    if args.samples < 0:
        parser.error("--samples must be >= 0")
    return report(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
