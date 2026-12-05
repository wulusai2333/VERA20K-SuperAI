#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Format one water/land transition strip into clean land and clean water.

The engine rewrites Rough/Sand/Green/Pave and ramp tiles at load time
(``map/lat.rs``, ``build.rs`` in VERA20K), so a hand-painted "shore" tile is not
stable: it can come back as a beach or as a random transition cell.  This tool
removes the transition instead of painting it.  Inside a fixed-coordinate band
it writes the theater's ClearTile on the land side and the first tile of the
theater's water band on the other side, at one height, with ``sub=0``.
ClearTile is not part of any LAT window, so the load-time rewrite leaves those
cells alone; painting Sand/Green would be undone on load.

Axis = the coordinate held fixed; the band runs along the other one (same
convention as add_wall.py):

  h  fixed x-y  vertical on screen, extends along x+y
  u  fixed x+y  horizontal on screen, extends along x-y
  x  fixed x    runs down-screen, extends along +y
  y  fixed y    runs up-screen, extends along +x

``--rows R`` rows are rewritten, ``--land-rows K`` of them on the land side
(``--land-side +`` = the high fixed-coordinate side, the default) become
ClearTile; the other ``R-K`` rows become water.  ``--z`` defaults to the mode of
the band's current heights, so a strip on a slope does not invent a new height.

Every gate runs before the file is written (exit 2, nothing written): band
inside the playfield, sane row counts, exactly the two allowed final tiles and
neither inside a LAT window, the land rows are exactly K contiguous fixed
coordinates with no holes, no start's 4x4 yard footprint is covered and every
start still deploys, records outside the band are unchanged, and the written
payload keeps exactly the source cell set (no cell gained or lost).

    python format_shore.py --selftest
    python format_shore.py --src in.yrm --out out.yrm --axis y --anchor 108 \\
        --rows 3 --land-rows 2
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


def fail(msg):
    print("format_shore: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)


try:
    import theater_terrain as tt  # noqa: E402
except ImportError as exc:  # a sibling skill script; a missing file is fatal
    fail("cannot import theater_terrain.py next to this script (%s)" % exc)

vm = mc.vm
AXES = ("h", "u", "x", "y")
AXIS_HELP = ("h: fixed x-y (vertical on screen); u: fixed x+y (horizontal); "
             "x: fixed x (+y down-screen); y: fixed y (+x up-screen)")
LAND_SIDE_HELP = ("+ = land on the high fixed-coordinate side (default); "
                  "- = land on the low side")


def fixed_ext(axis, x, y):
    """``(fixed, extension)`` for one cell, matching add_wall.py's four axes."""
    if axis == "h":
        return x - y, x + y
    if axis == "u":
        return x + y, x - y
    return (x, y) if axis == "x" else (y, x)


def band_of(playfield, axis, anchor, rows):
    """Every playfield cell whose fixed coordinate is in ``anchor..anchor+rows-1``."""
    return {cell for cell in playfield
            if anchor <= fixed_ext(axis, *cell)[0] < anchor + rows}


def split_band(band, axis, anchor, rows, land_rows, land_side):
    """``(land, water, (land_lo, land_hi))``; land is the K rows on one side."""
    first = anchor + rows - land_rows if land_side == "+" else anchor
    last = first + land_rows - 1
    land = {cell for cell in band
            if first <= fixed_ext(axis, *cell)[0] <= last} if land_rows else set()
    return land, band - land, (first, last)


def verify_geometry(bounds, playfield, band, land, water, axis, anchor, rows,
                    land_rows, land_side):
    """Gate 1 (playfield, row counts) and gate 4 (straight, hole-free rows)."""
    if rows < 1:
        fail("--rows must be >= 1, got %d" % rows)
    if not 0 <= land_rows <= rows:
        fail("--land-rows must be in 0..%d, got %d" % (rows, land_rows))
    if land_side not in ("+", "-"):
        fail("--land-side must be '+' or '-', got %r" % (land_side,))
    outside = sorted(band - playfield)
    if outside:
        fail("%d band cell(s) outside the playfield, first %s"
             % (len(outside), outside[0]))
    for cell in sorted(band):
        if not vm.in_playfield(bounds, cell[0], cell[1]):
            fail("band cell %s is not accepted by in_playfield" % (cell,))
        if not anchor <= fixed_ext(axis, *cell)[0] < anchor + rows:
            fail("band cell %s is outside the fixed rows" % (cell,))
    values = sorted({fixed_ext(axis, *cell)[0] for cell in band})
    want = list(range(anchor, anchor + rows))
    if values != want:
        fail("band fixed rows %s, expected %s (missing row or empty anchor)"
             % (values, want))
    step = 2 if axis in "hu" else 1
    for fixed in values:
        ext = sorted(fixed_ext(axis, *cell)[1] for cell in band
                     if fixed_ext(axis, *cell)[0] == fixed)
        holes = [(a, b) for a, b in zip(ext, ext[1:]) if b - a != step]
        if holes:
            fail("row %s=%d is not one straight run along the extension "
                 "(hole at %s)" % (axis, fixed, holes[0]))
    if land | water != band or land & water:
        fail("land/water split is not a partition of the band")
    land_values = sorted({fixed_ext(axis, *cell)[0] for cell in land})
    first = anchor + rows - land_rows if land_side == "+" else anchor
    if land_values != list(range(first, first + land_rows)):
        fail("land rows %s are not the %d contiguous rows on the %r side"
             % (land_values, land_rows, land_side))
    water_values = sorted({fixed_ext(axis, *cell)[0] for cell in water})
    water_first = anchor if land_side == "+" else anchor + land_rows
    if water_values != list(range(water_first, water_first + rows - land_rows)):
        fail("water rows %s are not the %d contiguous rows opposite the land"
             % (water_values, rows - land_rows))


def start_cells(text):
    """Start cells from ``[Waypoints]``, same read as add_wall.py."""
    cells = []
    for row in mc.section_rows(text, "Waypoints"):
        key, _, packed = row.partition("=")
        if key.strip().isdigit() and packed.strip().isdigit():
            cells.append(vm.unpack_cell(int(packed)))
    return cells


def verify_starts(bounds, band, starts):
    """Gate 5: no yard footprint is covered and every start still deploys."""
    for cell in starts:
        # A yard deploys at cell-(1,1), so a start owns the 4x4 from there.
        yard = {(cell[0] - 1 + i, cell[1] - 1 + j)
                for i in range(4) for j in range(4)}
        covered = sorted(yard & band)
        if covered:
            fail("band covers the yard of start %s at %s" % (cell, covered[0]))
        if not vm.starts_deployable(bounds, cell):
            fail("start %s cannot deploy a yard" % (cell,))


def record_map(records, label):
    """``{(x, y): record}`` with a duplicate check: cell identity is the contract."""
    out = {}
    for record in records:
        cell = (record[0], record[1])
        if cell in out:
            fail("%s has more than one record for cell %s" % (label, cell))
        out[cell] = record
    return out


def z_mode(records, band):
    """Mode of the band's current z values; ties go to the lower height."""
    counts = collections.Counter(record[4] for record in records
                                 if (record[0], record[1]) in band)
    if not counts:
        fail("band has no terrain record, cannot infer z")
    height = min(counts, key=lambda value: (-counts[value], value))
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:4]
    return height, " ".join("%d x%d" % (value, count) for value, count in ranked)


def rewrite(records, band, land, water, land_tile, water_tile, z):
    """Copy every record, rewriting only band cells to their final tile."""
    before = record_map(records, "source")
    missing = sorted(band - set(before))
    if missing:
        fail("%d band cell(s) have no terrain record, first %s"
             % (len(missing), missing[0]))
    after = []
    for record in records:
        cell = (record[0], record[1])
        if cell in band:
            tile = land_tile if cell in land else water_tile
            after.append([record[0], record[1], tile, 0, z, 0])
        else:
            after.append(list(record))
    return after


def diff_cells(diffs):
    """Changed cells from ``theater_terrain.diff_records``, shape-tolerant.

    The helper may report cells, records or (cell, before, after) triples; all
    of them carry the cell in their first two integers.  Anything else is a
    contract break, not something to guess around.
    """
    cells = set()
    for item in diffs or ():
        if isinstance(item, (tuple, list)) and len(item) >= 2 \
                and all(isinstance(value, int) for value in item[:2]):
            cells.add((item[0], item[1]))
        elif isinstance(item, (tuple, list)) and item \
                and isinstance(item[0], (tuple, list)) and len(item[0]) >= 2:
            cells.add((item[0][0], item[0][1]))
        else:
            fail("diff_records returned an unreadable item: %r" % (item,))
    return cells


def verify_scope(before_records, after_records, band):
    """Gate 6 (outside records unchanged) and gate 7 (same cell set)."""
    before = record_map(before_records, "source")
    after = record_map(after_records, "written")
    dropped = sorted(set(before) - set(after))
    added = sorted(set(after) - set(before))
    if dropped:
        fail("written payload drops %d cell(s), first %s"
             % (len(dropped), dropped[0]))
    if added:
        fail("written payload adds %d cell(s), first %s"
             % (len(added), added[0]))
    for cell in before:
        if cell in band:
            continue
        if before[cell] != after[cell]:
            fail("record at %s changed outside the band (%r -> %r)"
                 % (cell, before[cell], after[cell]))
    leaked = sorted(diff_cells(tt.diff_records(before_records, after_records))
                    - band)
    if leaked:
        fail("diff_records reports %d changed cell(s) outside the band, first %s"
             % (len(leaked), leaked[0]))
    return before, after


def verify_tiles(records, band, land, land_tile, water_tile, z, windows):
    """Gates 2 and 3: only the two allowed tiles, and no LAT window hit."""
    written = record_map(records, "written")
    missing = sorted(band - set(written))
    if missing:
        fail("%d band cell(s) missing from the written payload, first %s"
             % (len(missing), missing[0]))
    seen = set()
    for cell in band:
        record = written[cell]
        wanted = land_tile if cell in land else water_tile
        tile = record[2]
        seen.add(tile)
        if tile != wanted:
            fail("cell %s has tile %d, expected %d (%s side)"
                 % (cell, tile, wanted, "land" if cell in land else "water"))
        if record[3] != 0:
            fail("cell %s has sub=%d, expected 0" % (cell, record[3]))
        if record[4] != z:
            fail("cell %s has z=%d, expected %d" % (cell, record[4], z))
        for low, high in windows:
            if low <= tile <= high:
                fail("cell %s final tile %d falls inside LAT window %d..%d; "
                     "the engine would rewrite it on load"
                     % (cell, tile, low, high))
    allowed = {land_tile, water_tile}
    if seen - allowed:
        fail("band ended up with tiles %s, allowed %s"
             % (sorted(seen - allowed), sorted(allowed)))


def selftest():
    """Synthetic bounds only: no map is read, the geometry is re-derived."""
    bounds = mc.bounds_for((0, 0, 164, 172), (2, 5, 160, 160))
    playfield = set(mc.playfield_cells(bounds))
    theater = "TEMPERATE"
    stub = "[Map]\nTheater=%s\n\n[IsoMapPack5]\n" % theater
    if tt.theater_of(stub).strip().lower() != theater.lower():
        fail("theater_of() did not read the stub [Map] Theater")
    bands = tt.bands(theater)
    land_tile = int(bands["clear"])
    water_tile = int(bands["water"][0])
    windows = [tuple(int(value) for value in pair)
               for pair in tt.lat_windows(theater)]
    # Filler tile is deliberately neither: every band cell must change.
    records = [[x, y, 200, 0, 4, 0] for x, y in playfield]
    for index in range(0, len(records), 97):
        records[index][4] = 5  # one in 97: the mode stays 4

    def pick_start(axis, reverse=False):
        for cell in sorted(playfield, key=lambda item: (
                fixed_ext(axis, *item)[0], fixed_ext(axis, *item)[1]),
                reverse=reverse):
            if vm.starts_deployable(bounds, cell):
                return cell
        fail("selftest found no deployable start for axis %s" % axis)

    checks = 0
    last = None
    for axis in AXES:
        values = sorted({fixed_ext(axis, x, y)[0] for x, y in playfield})
        anchor = values[len(values) // 2]
        rows, land_rows = 3, 2
        band = band_of(playfield, axis, anchor, rows)
        land, water, span = split_band(band, axis, anchor, rows, land_rows, "+")
        verify_geometry(bounds, playfield, band, land, water, axis, anchor,
                        rows, land_rows, "+")
        starts = [pick_start(axis), pick_start(axis, reverse=True)]
        verify_starts(bounds, band, starts)
        z, detail = z_mode(records, band)
        if z != 4:
            fail("selftest z mode %d, expected 4 (%s)" % (z, detail))
        after = rewrite(records, band, land, water, land_tile, water_tile, z)
        text = tt.set_records(stub, after, "\n")
        written = vm.decode_terrain(text)
        before_map, after_map = verify_scope(records, written, band)
        verify_tiles(written, band, land, land_tile, water_tile, z, windows)
        changed = sum(1 for cell in band if before_map[cell] != after_map[cell])
        print("selftest %s: anchor=%d rows=%d land=%d..%d water=%d changed=%d PASS"
              % (axis, anchor, rows, span[0], span[1],
                 rows - land_rows, changed))
        checks += 1
        last = (axis, anchor, band, land, water)
    # Negative gates must reject instead of silently writing.
    axis, anchor, band, land, water = last
    for label, call in (
            ("zero rows", lambda: verify_geometry(
                bounds, playfield, band, land, water, axis, anchor, 0, 0, "+")),
            ("land rows > rows", lambda: verify_geometry(
                bounds, playfield, band, land, water, axis, anchor, 3, 4, "+")),
            ("empty band", lambda: verify_geometry(
                bounds, playfield, set(), set(), set(), axis, anchor, 3, 2, "+"))):
        try:
            with contextlib.redirect_stderr(io.StringIO()):  # expected failures
                call()
        except SystemExit as exc:
            if exc.code != 2:
                fail("selftest %s exited %r, expected 2" % (label, exc.code))
        else:
            fail("selftest %s was accepted" % label)
        checks += 1
    print("selftest negatives: zero rows, K>rows, empty band rejected")
    print("checks PASS")


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", help="input map (.yrm/.map/.mpr)")
    parser.add_argument("--out", help="output map; omitted with --dry-run")
    parser.add_argument("--axis", choices=AXES, help=AXIS_HELP)
    parser.add_argument("--anchor", type=int, help="first fixed coordinate of the band")
    parser.add_argument("--rows", type=int, help="band width in fixed-coordinate rows")
    parser.add_argument("--land-rows", type=int,
                        help="rows written as ClearTile on the land side")
    parser.add_argument("--land-side", choices=("+", "-"), default="+",
                        help=LAND_SIDE_HELP)
    parser.add_argument("--z", type=int,
                        help="height for every band cell; default: band mode")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every gate and print PASS without writing")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    missing = [name for name in ("src", "axis", "anchor", "rows", "land_rows")
               if getattr(args, name) is None]
    if missing:
        parser.error("missing required: %s"
                     % ", ".join("--" + name.replace("_", "-") for name in missing))
    if not args.out and not args.dry_run:
        parser.error("--out is required unless --dry-run")

    text = mc.read_map(args.src)
    newline = mc.newline_of(text)
    theater = tt.theater_of(text)
    bands = tt.bands(theater)
    land_tile = int(bands["clear"])
    water_low, water_high = bands["water"]
    water_tile = int(water_low)
    windows = [tuple(int(value) for value in pair)
               for pair in tt.lat_windows(theater)]
    print("theater     : %s (from [Map] Theater)" % theater)
    print("bands       : clear=%d water=%d..%d"
          % (land_tile, int(water_low), int(water_high)))
    print("axis        : %s = %s"
          % (args.axis, {"h": "fixed x-y, runs along x+y",
                         "u": "fixed x+y, runs along x-y",
                         "x": "fixed x, runs along +y",
                         "y": "fixed y, runs along +x"}[args.axis]))

    bounds = vm.playfield_bounds(text)
    playfield = set(mc.playfield_cells(bounds))
    band = band_of(playfield, args.axis, args.anchor, args.rows)
    land, water, span = split_band(band, args.axis, args.anchor, args.rows,
                                   args.land_rows, args.land_side)
    print("defaults    : land-side=%s (%s), rows=%d, land-rows=%d"
          % (args.land_side,
             "land on the high fixed-coordinate side" if args.land_side == "+"
             else "land on the low fixed-coordinate side",
             args.rows, args.land_rows))
    verify_geometry(bounds, playfield, band, land, water, args.axis, args.anchor,
                    args.rows, args.land_rows, args.land_side)
    starts = start_cells(text)
    verify_starts(bounds, band, starts)

    records = vm.decode_terrain(text)
    if args.z is None:
        z, detail = z_mode(records, band)
        z_note = "band mode (%s)" % detail
    else:
        z = args.z
        z_note = "explicit --z"
    if not 0 <= z <= 255:  # the record packs z as one unsigned byte
        fail("height z must be in 0..255, got %d" % z)
    after = rewrite(records, band, land, water, land_tile, water_tile, z)
    new_text = tt.set_records(text, after, newline)
    written = vm.decode_terrain(new_text)
    before_map, after_map = verify_scope(records, written, band)
    verify_tiles(written, band, land, land_tile, water_tile, z, windows)
    changed = sum(1 for cell in band if before_map[cell] != after_map[cell])

    print("height      : z=%d (%s)" % (z, z_note))
    print("shore: axis=%s anchor=%d rows=%d land=%d water=%d z=%d"
          % (args.axis, args.anchor, args.rows, args.land_rows,
             args.rows - args.land_rows, z))
    water_count = args.rows - args.land_rows
    if args.land_rows:
        land_note = "%s=%d..%d (%d rows)" % (args.axis, span[0], span[1],
                                             args.land_rows)
    else:
        land_note = "none"
    if water_count:
        first = args.anchor if args.land_side == "+" \
            else args.anchor + args.land_rows
        water_note = "%s=%d..%d (%d rows)" % (args.axis, first,
                                              first + water_count - 1,
                                              water_count)
    else:
        water_note = "none"
    print("rows        : land %s; water %s" % (land_note, water_note))
    print("starts      : %d checked, no 4x4 yard footprint touched" % len(starts))
    print("changed=%d" % changed)
    print("ASSERT: PASS (playfield, rows, land_rows, tiles, lat_windows, "
          "land_straight, starts, diff_scope, cell_set)")
    if args.dry_run:
        print("dry-run: not written")
        return 0
    mc.write_map(args.out, new_text)
    print("wrote %s (%d bytes)" % (args.out, len(new_text.encode("latin-1"))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
