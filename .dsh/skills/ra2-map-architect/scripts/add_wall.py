#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add or swap one rock wall across the playfield of a .yrm/.map/.mpr.

Axis = the coordinate held fixed; the wall runs along the other one, offset by
0..thickness-1 (``--axis y --anchor 166 --thickness 3`` = rows y=166..168):

  h  fixed x-y  vertical on screen (the v3 wall), extends along x+y
  u  fixed x+y  horizontal on screen, extends along x-y
  x  fixed x    runs down-screen, extends along +y
  y  fixed y    runs up-screen, extends along +x
h/u bands exist only on every other extension cell, so thickness rows k and
k+1 interlock and the band stays 4-connected; x/y bands are straight rows.
``--gaps W1,W2`` cuts one gap per width at i/(N+1) of the extension span (1/3,
2/3 for two) and all rows skip the same columns, so a gap is a door, not a
staircase.  Asserted before writing (exit 2, file untouched): cells inside the
playfield, one 4-connected chain with the gaps plugged, the thickness row
count, no start's 4x4 yard footprint covered, free floor 1 region open / 2
plugged.
    python add_wall.py --selftest
    python add_wall.py --src in.yrm --out out.yrm --axis y --anchor 166 \\
        --thickness 3 --gaps "3,3" --replace --register-terrain-type --immune
"""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402

vm = mc.vm
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
AXIS = ("h: fixed x-y (vertical on screen); u: fixed x+y (horizontal); x: "
        "fixed x (+y down-screen); y: fixed y (+x up-screen)")
GAPS = 'gap widths along the extension, e.g. "3,3" = two 3-cell gaps at 1/3, 2/3'

def fail(msg):
    print("add_wall: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)

def fixed_ext(axis, x, y):
    if axis == "h":
        return x - y, x + y
    if axis == "u":
        return x + y, x - y
    return (x, y) if axis == "x" else (y, x)

def wall(playfield, axis, anchor, thickness, widths):
    """``(plugged, carved, rows, spans, ext_span)``; exits 2 if unbuildable."""
    fixed, ext = {}, {}
    for cell in playfield:
        f, e = fixed_ext(axis, cell[0], cell[1])
        if anchor <= f < anchor + thickness:
            fixed.setdefault(f, set()).add(e)
    rows = sorted(fixed)
    if len(rows) != thickness:
        fail("anchor %d gives %d thickness rows, not %d"
             % (anchor, len(rows), thickness))
    lo, hi, spans, skip = (min(min(v) for v in fixed.values()),
                           max(max(v) for v in fixed.values()), [], set())
    for index, width in enumerate(widths, start=1):
        start = lo + (hi - lo) * index // (len(widths) + 1) - width // 2
        spans.append((start, start + width - 1))
        if start <= lo or start + width - 1 >= hi:
            fail("gap %d..%d touches the wall end (%d..%d)"
                 % (start, start + width - 1, lo, hi))
        skip.update(range(start, start + width))
    plugged, carved = set(), set()
    for cell in playfield:  # second pass: same cells, gaps removed from carved
        f, e = fixed_ext(axis, cell[0], cell[1])
        if anchor <= f < anchor + thickness:
            plugged.add(cell)
            if e not in skip:
                carved.add(cell)
    return plugged, carved, rows, spans, (lo, hi)

def components(cells):
    """4-connected component count of a cell set."""
    seen, total = set(), 0
    for start in cells:
        if start in seen: continue
        total += 1
        stack = [start]
        while stack:
            cell = stack.pop()
            if cell in seen: continue
            seen.add(cell)
            stack += [(cell[0] + dx, cell[1] + dy) for dx, dy in STEPS
                      if (cell[0] + dx, cell[1] + dy) in cells]
    return total

def verify(bounds, playfield, plugged, carved, rows, thickness, widths, starts):
    """Every write gate; exits 2 instead of writing a map that fails one."""
    outside = plugged - playfield
    if outside: fail("%d wall cell(s) outside the playfield" % len(outside))
    if len(rows) != thickness: fail("thickness rows %d != %d" % (len(rows), thickness))
    checks = [("gaps-plugged wall", plugged, 1),
              ("carved wall", carved, len(widths) + 1),
              ("free floor", playfield - carved, 1 if widths else 2),
              ("gaps-plugged floor", playfield - plugged, 2)]
    for label, cells, want in checks:
        got = components(cells)
        if got != want:
            fail("%s is %d region(s), expected %d" % (label, got, want))
    for cell in starts:
        # A yard deploys at cell-(1,1), so a start owns the 4x4 from there.
        yard = {(cell[0] - 1 + i, cell[1] - 1 + j) for i in range(4) for j in range(4)}
        if yard & plugged:
            fail("the wall covers start %s at %s" % (cell, min(yard & plugged)))
        if not vm.starts_deployable(bounds, cell):
            fail("start %s cannot deploy a yard" % (cell,))

def set_section(text, name, rows):
    """Rewrite ``[name]`` to exactly ``rows``; create it at EOF when absent.

    Both paths end the body with one blank line, so a rerun is byte-identical.
    """
    eol = mc.newline_of(text)
    body = "[%s]%s%s%s" % (name, eol, eol.join(rows) + eol, eol)
    span = vm.section_span(text, name)
    if span is None:
        return (text if text.endswith("\n") else text + eol) + body
    return text[:span[0]] + body + text[span[1]:]

def rewrite_terrain(text, rock, cells, replace, axis):
    """Keep non-``rock`` rows, then append this wall in wall-walk order."""
    kept = mc.section_rows(text, "Terrain")
    rocks = [row for row in kept if row.split("=", 1)[-1].strip().lower() == rock.lower()]
    if rocks and not replace:
        fail("[Terrain] holds %d %s row(s); pass --replace to swap them"
             % (len(rocks), rock))
    if replace:
        kept = [row for row in kept if row not in rocks]
    # Walk order (extension, then fixed): readable, and byte-identical on v3.
    added = ["%d=%s" % (y * 1000 + x, rock) for x, y in sorted(
        cells, key=lambda c: (fixed_ext(axis, *c)[1], fixed_ext(axis, *c)[0]))]
    return set_section(text, "Terrain", kept + added), len(rocks), len(kept + added)

def harden(text, rock, register, immune):
    """Optional ``[TerrainTypes]`` row and ``[<rock>] Immune=yes``."""
    notes = []
    if register:
        rows = mc.section_rows(text, "TerrainTypes") if vm.has_section(text, "TerrainTypes") else []
        hits = [row for row in rows if row.split("=", 1)[-1].strip().lower() == rock.lower()]
        if len(hits) > 1:
            fail("'%s' appears %d times in [TerrainTypes]" % (rock, len(hits)))
        elif hits:
            notes.append("terrainTypes: already registered (%s)" % hits[0].strip())
        else:
            keys = [int(r.split("=", 1)[0]) for r in rows if r.split("=", 1)[0].strip().isdigit()]
            key = (max(keys) + 1) if keys else 0
            text = set_section(text, "TerrainTypes", rows + ["%d=%s" % (key, rock)])
            notes.append("terrainTypes: registered %d=%s" % (key, rock))
    if immune:
        rows = mc.section_rows(text, rock) if vm.has_section(text, rock) else []
        hits = [row for row in rows if row.lower().startswith("immune=")]
        if hits and hits[0].split("=", 1)[1].strip().lower() == "yes":
            notes.append("immune      : already Immune=yes")
        else:
            rows = [("Immune=yes" if row.lower().startswith("immune=") else row)
                    for row in rows] + ([] if hits else ["Immune=yes"])
            text = set_section(text, rock, rows)
            notes.append("immune      : Immune=yes set")
    return text, notes

def selftest():
    """Synthetic bounds only: no map is read, the geometry is re-derived."""
    bounds = mc.bounds_for((0, 0, 164, 172), (2, 5, 160, 160))
    playfield = set(mc.playfield_cells(bounds))
    for axis in "huxy":
        values = [fixed_ext(axis, x, y)[0] for x, y in playfield]
        lo, hi, quarter = min(values), max(values), (max(values) - min(values)) // 4
        plugged, carved, rows, spans, ext = wall(
            playfield, axis, (lo + hi) // 2, 3, (3, 3))
        starts = []
        for target in (lo + quarter, hi - quarter):
            side = [c for c in playfield if fixed_ext(axis, *c)[0] == target
                    and vm.starts_deployable(bounds, c)]
            starts.append(side[0] if side else fail("no deployable %s=%d" % (axis, target)))
        verify(bounds, playfield, plugged, carved, rows, 3, (3, 3), starts)
        print("selftest %s: anchor=%d rows=%s gaps=%s ext=%d..%d cells=%d chains 1/%d free 1/2 PASS"
              % (axis, (lo + hi) // 2, rows, " ".join("%d..%d" % s for s in spans),
                 ext[0], ext[1], len(carved), len(spans) + 1))
    # Installed v3 wall: h in {0,1,2}, gaps u=285..287 / 392..394, 474 cells.
    plugged, carved, rows, spans, _ext = wall(playfield, "h", 0, 3, (3, 3))
    if spans != [(285, 287), (392, 394)] or len(carved) != 474:
        fail("v3 repro drifted: gaps=%s cells=%d" % (spans, len(carved)))
    print("selftest v3 repro: h anchor=0 rows=%s gaps=%s cells=474 PASS"
          % (rows, spans))
    print("selftest: 26 checks PASS")

def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", help="input map (.yrm/.map/.mpr)")
    parser.add_argument("--out", help="output map; omitted with --dry-run")
    parser.add_argument("--rock", default="SROCK01", help="TerrainType name")
    parser.add_argument("--axis", choices="huxy", help=AXIS)
    parser.add_argument("--thickness", type=int, default=3, help="fixed-coordinate rows")
    parser.add_argument("--gaps", default="", help=GAPS)
    parser.add_argument("--anchor", type=int, help="fixed value; default: span midpoint")
    parser.add_argument("--register-terrain-type", action="store_true", help="wire [TerrainTypes]")
    parser.add_argument("--immune", action="store_true", help="ensure [<rock>] Immune=yes")
    parser.add_argument("--replace", action="store_true",
                        help="drop every existing <rock> row from [Terrain] first")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    if not (args.src and args.axis):
        parser.error("--src and --axis are required")
    if not args.out and not args.dry_run:
        parser.error("--out is required")
    if args.thickness < 1:
        parser.error("--thickness must be >= 1")
    widths = [int(part) for part in args.gaps.replace(" ", "").split(",") if part]
    if any(width < 1 for width in widths):
        parser.error("gap widths must be >= 1")

    text = mc.read_map(args.src)
    bounds = vm.playfield_bounds(text)
    playfield = set(mc.playfield_cells(bounds))
    values = [fixed_ext(args.axis, x, y)[0] for x, y in playfield]
    anchor = (min(values) + max(values)) // 2 if args.anchor is None else args.anchor
    plugged, carved, rows, spans, ext = wall(
        playfield, args.axis, anchor, args.thickness, widths)
    starts = []
    for row in mc.section_rows(text, "Waypoints"):
        key, _, packed = row.partition("=")
        if key.strip().isdigit() and packed.strip().isdigit():
            starts.append(vm.unpack_cell(int(packed)))
    verify(bounds, playfield, plugged, carved, rows, args.thickness, widths, starts)

    text, removed, total = rewrite_terrain(text, args.rock, carved, args.replace, args.axis)
    text, notes = harden(text, args.rock, args.register_terrain_type, args.immune)
    print("axis        : %s, fixed %s=%d..%d, thickness %d, anchor %d, rows %s"
          % (args.axis, args.axis, anchor, anchor + args.thickness - 1,
             args.thickness, anchor, rows))
    print("wall        : %d cells; 1 chain plugged, %d carved; ext span %d..%d"
          % (len(plugged), len(spans) + 1, ext[0], ext[1]))
    print("gaps        : %s"
          % (" ".join("#%d width %d ext=%d..%d" % (i, e - s + 1, s, e)
                      for i, (s, e) in enumerate(spans, start=1)) or "none"))
    print("starts      : %d checked, no 4x4 yard footprint touched" % len(starts))
    print("terrain     : %s rock rows removed, %d rows now (%s); %s"
          % (removed if args.replace else "0 (kept)", total, args.rock,
             "; ".join(notes) or "no hardening flags"))
    print("ASSERT: PASS (in_playfield, thickness, 4-connect, footprint, free 1/2)")
    if args.dry_run:
        print("dry-run: not written")
        return 0
    mc.write_map(args.out, text)
    print("wrote %s (%d bytes)" % (args.out, len(text.encode("latin-1"))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
