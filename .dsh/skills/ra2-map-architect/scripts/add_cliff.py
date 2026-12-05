#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Transplant a *verified* cliff/ramp patch into a .yrm/.map/.mpr.

Why patches instead of generated tiles: a cliff cell's ``sub`` is the row-major
slot index inside the piece's multi-cell TMP template (``sub = row*W + col``), not
a function of the cell's coordinates.  Fitting ``sub`` from ``(x, y)`` tops out
around 21% (``.research_ra2_ai/regression/stage3/_verify/cliff-recipe.json``), so
synthesizing a cliff is not possible from map data alone.  Cropping a complete
fragment from a real map and copying ``(tile, sub)`` verbatim per cell is exact:
the proof run reproduced 36/36 cells and changed 0 cells outside the patch, with
both anchor parities (so parity is *not* a constraint; only the iso diamond is).

z rule: a patch stores ``dz`` relative to its crop's ``base_z``, so a stamped
cell is written ``z = base_z + dz + shift``.  ``shift`` is resolved in this
order, and printed on every run:

  1. ``--dz N``          explicit uniform shift (still seam-checked, see below).
  2. ``--dz auto``       ``shift = ground_z - base_z``.  Also the default when
                         ``--raise`` is given (or when no shift is supplied).
  3. ``--to-z Z``        ``shift = Z - base_z``: the crop's base lands at Z.
  4. neither             ``shift = modal z of the map - base_z``: the crop's
                         base lands on the map's dominant ground level (not on
                         the patch rect's own relief, so a re-stamp is stable).

``ground_z`` (printed as ``ground``) is the level the crop must sit on.  With
``--raise`` it is the modal z of the ring just outside the patch rect that lies
on the *unraised* side of the seam; the whole-map mode is NOT used there,
because a map can mix a z=1 floor with z=5 plateaus (IceLake).  Only when the
ring has no unraised cell does it fall back to the whole unraised side.

``--raise AXIS,ANCHOR,SIDE,DZ`` edits heights *before* the stamp: every playfield
cell whose fixed AXIS coordinate is strictly on SIDE (``+`` = greater, ``-`` =
smaller) of ANCHOR gets ``z += DZ``; ``tile``/``sub`` are not touched.  AXIS is
the coordinate held fixed, same as ``add_wall.py:40-45``:

  h  fixed x-y  vertical on screen      u  fixed x+y  horizontal on screen
  x  fixed x    runs down-screen        y  fixed y    runs up-screen

The raise exists because a 6x6 crop is only a local step; a plateau needs the
ground around it lifted too.  ``--raise DZ`` (metres of raising) and the
stamp ``shift`` (where the crop sits) are two different numbers -- DZ is not a
shift.  What must hold is the *seam*: the crop's low side has to land on the
unraised floor and its high side on the raised lip, i.e. with
``zmin = base_z + min(cell dz)`` and ``zmax = base_z + max(cell dz)``::

    zmin + shift == ground_z
    zmax + shift == ground_z + raise_dz

Both are asserted for ``--stamp`` and re-checked by ``--verify``; an explicit
``--dz`` / ``--to-z`` that breaks them is refused (exit 2) instead of writing a
patch whose floor floats above or below the plateau.

Asserted before anything is written (exit 2, output file not created):
  1. every target cell is inside the target map's iso diamond (the x+y bound is
     the hard one), reported as the first offending cell;
  2. the patch exists and the resolved z stays in 0..255; the patch's
     ``theater`` equals the target map's ``[Map] Theater=`` (tile ids are
     theater-relative, so a cross-theater stamp is wrong tiles, not a variant;
     ``--allow-theater-mismatch`` overrides with a printed warning);
  3. the patch does not cover an existing cliff cell outside the raise (that
     side is being re-levelled on purpose; ``--overwrite`` opts in anywhere)
     and neither the patch nor the raise touches a start's 4x4 yard footprint
     (same rule as ``add_wall.py:104-110``: a raised/deployed-into start would
     put the splash and the yard on different levels);
  4. the raise is non-empty, 4-connected, meets the unraised ground on exactly
     one grid line (no zigzag seam), and the seam equations above hold;
  5. ``theater_terrain.diff_records`` shows no change outside the patch rect or
     the raised cells, and the record count / cell set is unchanged.

``--verify`` requires ``--before``: "outside the patch unchanged" is a
comparison against the unmodified map, not a property the output file carries,
so without a baseline the check would silently not run.

This only proves the file.  It does NOT prove walkability, in-game rendering,
pathing or that the cliff blocks anything; say "unverified" for those.

    python add_cliff.py --list
    python add_cliff.py --selftest
    python add_cliff.py --extract --src donor.yrm --window 124,129,129,134 \\
        --kind straight --orient S --emit references/cliff-patches.toml
    python add_cliff.py --stamp --src in.yrm --out out.yrm --patch straight_S \\
        --at 100,100 --to-z 1
    python add_cliff.py --stamp --src in.yrm --out out.yrm --patch corner_SE \\
        --at 120,120 --raise y,140,+,4
    python add_cliff.py --verify --src out.yrm --patch corner_SE --at 120,120 \\
        --raise y,140,+,4 --before in.yrm
"""
import argparse
import contextlib
import io
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402
import theater_terrain as tt  # noqa: E402

vm = mc.vm

CATALOGUE = os.path.normpath(
    os.path.join(HERE, os.pardir, "references", "cliff-patches.toml"))
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
AXIS = ("h: fixed x-y (vertical on screen); u: fixed x+y (horizontal); "
        "x: fixed x (+y down-screen); y: fixed y (+x up-screen)")
KINDS = ("straight", "corner", "corner_composite", "ramp")


class Reject(Exception):
    """A write-gate failure; main() turns it into stderr + exit 2.

    Kept separate from SystemExit so --selftest can exercise a rejected case
    (out-of-diamond, raised yard, mismatched dz) without aborting the run.
    """


def fail(msg):
    print("add_cliff: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)


def need(cond, msg):
    if not cond:
        raise Reject(msg)


# --------------------------------------------------------------- small parsing
def _ints(value, count, label):
    parts = [part.strip() for part in str(value).split(",")]
    need(len(parts) == count,
         "%s needs %d comma-separated integers, got %r" % (label, count, value))
    try:
        return tuple(int(part) for part in parts)
    except ValueError:
        raise Reject("%s needs integers, got %r" % (label, value))


def parse_at(value):
    return _ints(value, 2, "--at")


def parse_window(value):
    """``--window x0,y0,x1,y1`` (inclusive); the catalogue stores x0,x1,y0,y1."""
    x0, y0, x1, y1 = _ints(value, 4, "--window")
    need(x1 >= x0 and y1 >= y0,
         "--window x0,y0,x1,y1 must satisfy x1>=x0 and y1>=y0")
    return x0, y0, x1, y1


def parse_raise_spec(value):
    parts = [part.strip() for part in str(value).split(",")]
    need(len(parts) == 4,
         "--raise needs axis,anchor,side,dz (e.g. y,40,+,-4), got %r" % value)
    axis, anchor, side, dz = parts
    need(axis in ("h", "u", "x", "y"), "--raise axis must be one of h,u,x,y")
    need(side in ("+", "-"), "--raise side must be + or -")
    try:
        return axis, int(anchor), side, int(dz)
    except ValueError:
        raise Reject("--raise anchor/dz must be integers, got %r" % value)


def fixed_ext(axis, x, y):
    """``(fixed, extension)``: the coordinate held fixed, then the one that runs.

    Same convention as ``add_wall.py``: ``h`` fixes x-y, ``u`` fixes x+y, and
    ``x``/``y`` fix that axis.  ``--raise`` selects on the fixed coordinate.
    """
    if axis == "h":
        return x - y, x + y
    if axis == "u":
        return x + y, x - y
    return (x, y) if axis == "x" else (y, x)


# ------------------------------------------------------------------- catalogue
def validate_patch(raw, origin):
    """Check one TOML entry; a malformed catalogue must fail before any write."""
    name = raw.get("name")
    need(isinstance(name, str) and name, "%s: patch without a name" % origin)
    w, h, base_z = raw.get("w"), raw.get("h"), raw.get("base_z")
    for key, value in (("w", w), ("h", h), ("base_z", base_z)):
        need(isinstance(value, int) and not isinstance(value, bool),
             "%s: %r: %s must be an integer" % (origin, name, key))
    need(w > 0 and h > 0, "%s: %r: w/h must be positive" % (origin, name))
    need(0 <= base_z <= 255,
         "%s: %r: base_z %d outside 0..255" % (origin, name, base_z))
    raw_cells = raw.get("cells")
    need(isinstance(raw_cells, list) and raw_cells,
         "%s: %r: cells must be a non-empty list" % (origin, name))
    cells, seen = [], set()
    for item in raw_cells:
        need(isinstance(item, (list, tuple)) and len(item) == 5,
             "%s: %r: each cell must be [dx,dy,tile,sub,dz], got %r"
             % (origin, name, item))
        dx, dy, tile, sub, dz = (int(v) for v in item)
        need(0 <= dx < w and 0 <= dy < h,
             "%s: %r: cell (%d,%d) outside the %dx%d rect"
             % (origin, name, dx, dy, w, h))
        need((dx, dy) not in seen,
             "%s: %r: duplicate cell (%d,%d)" % (origin, name, dx, dy))
        need(0 <= tile <= 0xFFFF,
             "%s: %r: tile %d outside 0..65535" % (origin, name, tile))
        need(0 <= sub <= 255,
             "%s: %r: sub %d outside 0..255" % (origin, name, sub))
        seen.add((dx, dy))
        cells.append((dx, dy, tile, sub, dz))
    need(len(cells) == w * h,
         "%s: %r: %d cells for a %dx%d rect, expected %d"
         % (origin, name, len(cells), w, h, w * h))
    theater = raw.get("theater")
    need(isinstance(theater, str) and theater.strip(),
         "%s: %r has no theater field; tile ids are resolved per theater, so "
         "add theater = \"snow\" (or copy the donor's [Map] Theater=)"
         % (origin, name))
    window = raw.get("source_window")
    if isinstance(window, dict) and all(k in window for k in ("x0", "x1", "y0", "y1")):
        window = tuple(int(window[k]) for k in ("x0", "x1", "y0", "y1"))
    return {
        "name": name,
        "kind": raw.get("kind", ""),
        "orientation": raw.get("orientation", ""),
        "source_map": raw.get("source_map", ""),
        "theater": theater.strip().lower(),
        "source_window": window,
        "origin_parity": tuple(raw.get("origin_parity", ())),
        "w": w,
        "h": h,
        "base_z": base_z,
        "note": raw.get("note", ""),
        "cells": cells,
    }


def load_catalogue(path):
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except OSError as exc:
        raise Reject("cannot read catalogue %s: %s" % (path, exc.strerror))
    except tomllib.TOMLDecodeError as exc:
        raise Reject("catalogue %s is not valid TOML: %s" % (path, exc))
    raw_patches = data.get("patches")
    need(isinstance(raw_patches, list) and raw_patches,
         "catalogue %s has no [[patches]] entries" % path)
    patches = {}
    for raw in raw_patches:
        patch = validate_patch(raw, path)
        need(patch["name"] not in patches,
             "catalogue %s lists patch %r twice" % (path, patch["name"]))
        patches[patch["name"]] = patch
    return data, patches


def pick_patch(patches, name, path):
    need(name in patches,
         "unknown patch %r; --list shows the %d verified ones in %s"
         % (name, len(patches), path))
    return patches[name]


def require_baseline(before):
    """``--verify`` always needs the unmodified map: that is the only evidence
    for "outside the patch unchanged".  Without it a corrupted cell elsewhere
    would still pass, which is the worst failure mode of a verifier.
    """
    need(before,
         "--verify needs --before <the unmodified map>: 'outside the patch "
         "unchanged' can only be proven by diffing against it (pass the same "
         "map you gave --stamp as --src)")


def check_theater(patch, target_theater, allow_mismatch):
    """Gate: tile ids are theater INI data, so a cross-theater stamp is wrong.

    This is a hard gate, not a style note: the same integer addresses a
    different tile group in another theater (ClearTile and the tileset bands
    differ), so the transplanted cells would silently become unrelated terrain.
    ``--allow-theater-mismatch`` exists only for deliberately comparing artwork;
    it prints the warning on stderr so the override stays visible.
    """
    source = patch["theater"]
    if source == target_theater:
        return
    if allow_mismatch:
        print("WARNING: cross-theater transplant: patch %r is %s but the target "
              "map is %s; the tile ids are theater-relative and may render as "
              "unrelated tiles" % (patch["name"], source, target_theater),
              file=sys.stderr)
        return
    raise Reject(
        "cross-theater transplant refused: patch %r was cropped in %s but the "
        "target map is %s; tile ids are resolved per theater, so the cells "
        "would be wrong tiles (pass --allow-theater-mismatch only to inspect "
        "the artwork)" % (patch["name"], source, target_theater))


# -------------------------------------------------------------------- geometry
def read_text(path):
    try:
        return mc.read_map(path)
    except OSError as exc:
        raise Reject("cannot read %s: %s" % (path, exc.strerror))


def target_cells(patch, at):
    """``[(target_cell, tile, sub, base_absolute_z), ...]`` for one anchor."""
    ax, ay = at
    base_z = patch["base_z"]
    return [((ax + dx, ay + dy), tile, sub, base_z + dz)
            for dx, dy, tile, sub, dz in patch["cells"]]


def check_inside(playfield, targets):
    """Gate 1: a target cell that is not in the diamond cannot be written."""
    outside = [cell for cell, _tile, _sub, _z in targets if cell not in playfield]
    if outside:
        x, y = outside[0]
        raise Reject(
            "patch leaves the iso diamond at (%d,%d): %d of %d target cell(s) "
            "are outside the playfield (the x+y bound is the hard one)"
            % (x, y, len(outside), len(targets)))


def yard_cells(start):
    """A start deploys its yard at ``cell-(1,1)``, so it owns that 4x4."""
    x, y = start
    return {(x - 1 + i, y - 1 + j) for i in range(4) for j in range(4)}


def check_yards(cells, starts, label):
    for start in starts:
        hit = yard_cells(start) & cells
        if hit:
            raise Reject("%s covers start %s's 4x4 yard footprint at %s"
                         % (label, start, min(hit)))


def starts_of(text):
    starts = []
    for row in mc.section_rows(text, "Waypoints"):
        key, _, packed = row.partition("=")
        if key.strip().isdigit() and packed.strip().isdigit():
            starts.append(vm.unpack_cell(int(packed)))
    return starts


def components(cells):
    """4-connected component count of a cell set."""
    seen, total = set(), 0
    for start in cells:
        if start in seen:
            continue
        total += 1
        stack = [start]
        while stack:
            cell = stack.pop()
            if cell in seen:
                continue
            seen.add(cell)
            stack += [(cell[0] + dx, cell[1] + dy) for dx, dy in STEPS
                      if (cell[0] + dx, cell[1] + dy) in cells]
    return total


def modal_z(records):
    """Most common z; ties go to the lower level so a rerun is deterministic."""
    counts = {}
    for record in records:
        counts[record[4]] = counts.get(record[4], 0) + 1
    need(counts, "no terrain records to take a ground level from")
    return max(counts.items(), key=lambda item: (item[1], -item[0]))[0]


def rect_ring(cells):
    """The 1-cell border around a cell set's bounding rectangle."""
    xs = [cell[0] for cell in cells]
    ys = [cell[1] for cell in cells]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    rect = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
    return {(x, y) for x in range(x0 - 1, x1 + 2)
            for y in range(y0 - 1, y1 + 2) if (x, y) not in rect}


def ground_z_beside(records, playfield, raised, patch_cells):
    """``(z, source)``: the ground the crop's low side has to land on.

    Read from the ring just outside the patch rect, restricted to the side the
    raise did NOT lift.  The whole-map mode is wrong here: IceLake mixes a z=1
    floor with z=5 plateau cells, so "most common z" can answer 5 for a crop
    that is standing on 1.  Falls back to the whole unraised side only when the
    ring has no unraised cell (a patch sunk deep inside the plateau).
    """
    index = {(record[0], record[1]): record for record in records}
    ring = [index[cell] for cell in rect_ring(patch_cells)
            if cell in playfield and cell in index and cell not in raised]
    source = "ring outside the patch on the unraised side"
    if not ring:
        ring = [record for record in records
                if (record[0], record[1]) in playfield
                and (record[0], record[1]) not in raised]
        source = "whole unraised side (the patch ring had no unraised cell)"
    need(ring,
         "no unraised cell to take the ground level from; move the patch or "
         "the raise anchor so the crop touches the unraised side")
    return modal_z(ring), source


def raised_set(playfield, axis, anchor, side):
    """``(raised, seam)`` plus the "one clean grid line" gates.

    ``raised`` is every playfield cell strictly on ``side`` of ``anchor``, so the
    seam is one straight line *by construction*.  The assertions below defend
    that construction: a set that also includes cells on the anchor line, or a
    raise that is disconnected because the diamond clips it, is rejected instead
    of written as a jagged step.
    """
    def fixed(cell):
        return fixed_ext(axis, cell[0], cell[1])[0]

    if side == "+":
        raised = {cell for cell in playfield if fixed(cell) > anchor}
    else:
        raised = {cell for cell in playfield if fixed(cell) < anchor}
    need(raised, "--raise axis=%s anchor=%d side=%s selects no playfield cell"
         % (axis, anchor, side))
    need(len(raised) < len(playfield),
         "--raise selects the whole playfield; there is no unraised ground left")
    count = components(raised)
    need(count == 1, "raised region is %d 4-connected component(s), expected 1"
         % count)
    unraised = playfield - raised
    seam = {cell for cell in unraised
            if any((cell[0] + dx, cell[1] + dy) in raised for dx, dy in STEPS)}
    values = {fixed(cell) for cell in seam}
    need(len(values) == 1,
         "the raise seam is not one grid line: fixed %s values %s"
         % (axis, sorted(values)[:6]))
    line = values.pop()
    need(line == anchor,
         "the raise seam sits at %s=%d, not at the anchor %d"
         % (axis, line, anchor))
    step = 1 if side == "+" else -1
    edge = min(fixed_ext(axis, cell[0], cell[1])[0] for cell in raised) \
        if side == "+" else max(fixed_ext(axis, cell[0], cell[1])[0]
                                for cell in raised)
    need(edge == anchor + step,
         "raised region starts at %s=%d, not at %s=%d: a coordinate row is "
         "missing, so the step would sit off the anchor line"
         % (axis, edge, axis, anchor + step))
    return raised, seam


def check_raise_z(records, raised, dz):
    for record in records:
        if (record[0], record[1]) not in raised:
            continue
        z = record[4] + dz
        need(0 <= z <= 255,
             "--raise dz=%d pushes (%d,%d) to z=%d, outside 0..255"
             % (dz, record[0], record[1], z))


def parse_dz(value):
    """``--dz`` is an integer or the literal ``auto``."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text == "auto":
        return "auto"
    try:
        return int(text)
    except ValueError:
        raise Reject("--dz must be an integer or 'auto', got %r" % value)


def resolve_shift(explicit_dz, to_z, patch, records, ground_z=None):
    """Pick the uniform z shift; the seam (if any) is checked separately.

    ``ground_z`` is the level the crop's low side must land on.  It is supplied
    whenever ``--raise`` is present (the caller computes it from the unraised
    ring); without it, ``auto`` falls back to the whole-map modal ground level.
    """
    need(not (isinstance(explicit_dz, int) and to_z is not None),
         "--dz and --to-z are mutually exclusive")
    auto = explicit_dz == "auto" or (explicit_dz is None and ground_z is not None)
    if isinstance(explicit_dz, int):
        return explicit_dz, "--dz %d" % explicit_dz
    if to_z is not None:
        return to_z - patch["base_z"], "--to-z %d" % to_z
    if auto:
        level = ground_z if ground_z is not None else modal_z(records)
        return (level - patch["base_z"],
                "auto: ground z %d - base_z %d" % (level, patch["base_z"]))
    return (modal_z(records) - patch["base_z"],
            "modal ground z of the map - base_z %d" % patch["base_z"])


def patch_z_range(patch):
    """``(zmin, zmax)`` of the crop in its donor's absolute levels."""
    levels = [patch["base_z"] + dz for _dx, _dy, _tile, _sub, dz
              in patch["cells"]]
    return min(levels), max(levels)


def check_seam(patch, shift, ground_z, raise_dz):
    """The only meaningful raise check: the crop's two levels meet the two sides.

    A raise is ``ground -> ground + raise_dz``; the crop is
    ``zmin .. zmax`` after the shift.  Its low side must land on the unraised
    floor and its high side on the raised lip.  This is *not* ``shift ==
    raise_dz``: the two numbers describe different things (a 4-level raise can
    need a -5 shift when the donor crop came from a higher base).
    """
    zmin, zmax = patch_z_range(patch)
    low, high = zmin + shift, zmax + shift
    want_high = ground_z + raise_dz
    if low == ground_z and high == want_high:
        return
    raise Reject(
        "seam mismatch: patch z=%d..%d with shift=%+d lands at %d..%d, but the "
        "unraised ground is z=%d and the raised lip is z=%d "
        "(zmin/zmax/shift/ground/raise_dz = %d/%d/%+d/%d/%+d); the crop's low "
        "side must sit on the ground and its high side on the lip, i.e. "
        "--dz %d%s"
        % (zmin, zmax, shift, low, high, ground_z, want_high,
           zmin, zmax, shift, ground_z, raise_dz, ground_z - zmin,
           "" if zmax - zmin == raise_dz else
           " (impossible: patch spans %d levels but raise_dz=%d)"
           % (zmax - zmin, raise_dz)))


def check_shift_z(targets, shift):
    for cell, _tile, _sub, absolute in targets:
        z = absolute + shift
        need(0 <= z <= 255,
             "stamp shift %+d writes (%d,%d) at z=%d, outside 0..255"
             % (shift, cell[0], cell[1], z))


def check_raise_delta(before_index, after_index, raised, patch_cells, dz):
    """Raised cells outside the patch: z += dz only, tile/sub untouched.

    Patch cells inside the raised side are exempt: the patch owns their
    tile/sub and has its own z rule, so demanding "tile/sub unchanged" there
    would reject a correct stamp.  ``--stamp`` and ``--verify`` both call this,
    so the two can never disagree about what a raise may touch.
    """
    problems = []
    for cell in sorted(raised - patch_cells, key=lambda item: (item[1], item[0])):
        old = before_index.get(cell)
        new = after_index.get(cell)
        if old is None or new is None:
            problems.append("(%d,%d) missing from one side" % cell)
            continue
        if (new[2], new[3]) != (old[2], old[3]):
            problems.append("(%d,%d) changed tile/sub inside the raise" % cell)
        elif new[4] != old[4] + dz:
            problems.append("(%d,%d) z=%d want %d"
                            % (cell[0], cell[1], new[4], old[4] + dz))
    return problems


# ---------------------------------------------------------------------- writes
def stamp_into(index, targets, shift):
    """Mutate copies of the records; returns the cells that actually moved."""
    changed = []
    for cell, tile, sub, absolute in targets:
        record = index[cell]
        want = (tile, sub, absolute + shift)
        if (record[2], record[3], record[4]) != want:
            record[2], record[3], record[4] = want
            changed.append(cell)
    return changed


def expected_map(targets, shift):
    return {cell: (tile, sub, absolute + shift)
            for cell, tile, sub, absolute in targets}


def check_patch(index, patch, at, shift):
    """Every target cell equals the patch; one list of human-readable problems."""
    problems = []
    for cell, tile, sub, absolute in target_cells(patch, at):
        record = index.get(cell)
        if record is None:
            problems.append("(%d,%d) missing from [IsoMapPack5]" % cell)
            continue
        want = (tile, sub, absolute + shift)
        got = (record[2], record[3], record[4])
        if got != want:
            problems.append("(%d,%d) tile,sub,z=%s want %s"
                            % (cell[0], cell[1], got, want))
    return problems


def stray_changes(before, after, allowed):
    """diff_records entries outside the patch rect / raised cells."""
    return [((d[0], d[1]), d[2], d[3]) for d in tt.diff_records(before, after)
            if (d[0], d[1]) not in allowed]


def section_newline(text, name):
    """Newline style *inside* one section, not the file's dominant style.

    ``mc.newline_of`` answers for the whole file; a map can mix styles (IceLake
    has pure-LF ``[IsoMapPack5]`` while ``[Structures]``/``[Triggers]`` are
    CRLF), and rewriting the payload with the file style turns a 0-CRLF section
    into 100% CRLF.  Prefer ``theater_terrain.newline_for_section`` when it
    exists, and keep the same rule here as a fallback.
    """
    helper = getattr(tt, "newline_for_section", None)
    if helper is not None:
        return helper(text, name)
    span = vm.section_span(text, name)
    if span is None:
        return mc.newline_of(text)
    body = text[span[0]:span[1]]
    crlf = body.count("\r\n")
    bare_lf = body.count("\n") - crlf
    if crlf == 0 and bare_lf == 0:
        return mc.newline_of(text)
    return "\r\n" if crlf > bare_lf else "\n"


def write_result(path, text, records):
    out_text = tt.set_records(text, records,
                              section_newline(text, "IsoMapPack5"))
    try:
        mc.write_map(path, out_text)
    except OSError as exc:
        raise Reject("cannot write %s: %s" % (path, exc.strerror))
    return out_text


# ----------------------------------------------------------------------- verbs
def cmd_stamp(args):
    patch = pick_patch(*_patch_pair(args))
    text = read_text(args.src)
    check_theater(patch, tt.theater_of(text), args.allow_theater_mismatch)
    bounds = vm.playfield_bounds(text)
    playfield = set(mc.playfield_cells(bounds))
    starts = starts_of(text)
    at = parse_at(args.at)
    raise_spec = parse_raise_spec(args.raise_spec) if args.raise_spec else None
    records = tt.records_of(text)
    index = {(record[0], record[1]): record for record in records}
    need(len(index) == len(records),
         "[IsoMapPack5] lists the same cell twice; refusing to guess which wins")

    targets = target_cells(patch, at)
    patch_cells = {cell for cell, _t, _s, _z in targets}
    raised, seam = set(), set()
    ground = None
    ground_source = ""
    if raise_spec:
        axis, anchor, side, raise_dz = raise_spec
        raised, seam = raised_set(playfield, axis, anchor, side)
        check_yards(raised, starts, "--raise")
        check_raise_z(records, raised, raise_dz)
        ground, ground_source = ground_z_beside(records, playfield, raised,
                                                patch_cells)
    else:
        raise_dz = None

    check_inside(playfield, targets)
    for cell, _tile, _sub, _z in targets:
        need(cell in index,
             "target cell (%d,%d) is inside the diamond but has no "
             "[IsoMapPack5] record" % cell)
    check_yards(patch_cells, starts,
                "patch %s at %d,%d" % (patch["name"], at[0], at[1]))

    dz_value = parse_dz(args.dz)
    shift, source = resolve_shift(dz_value, args.to_z, patch, records, ground)
    if raise_spec:
        check_seam(patch, shift, ground, raise_dz)
    check_shift_z(targets, shift)

    if not args.overwrite:
        ground_map = modal_z(records)
        conflicts = []
        for cell, tile, sub, _absolute in targets:
            if cell in raised:
                # A cell this run deliberately lifts/lowers is expected to move;
                # asking --overwrite for the raise's own side would be noise.
                continue
            record = index[cell]
            if record[4] != ground_map and (record[2], record[3]) != (tile, sub):
                conflicts.append((cell, record[2], record[3], record[4]))
        if conflicts:
            cell, tile, sub, z = conflicts[0]
            raise Reject(
                "patch overwrites existing cliff cell (%d,%d): tile=%d sub=%d "
                "z=%d differs from ground z=%d; pass --overwrite to replace it"
                % (cell[0], cell[1], tile, sub, z, ground_map))

    before = records
    after = [list(record) for record in records]
    after_index = {(record[0], record[1]): record for record in after}
    if raise_spec:
        for record in after:
            if (record[0], record[1]) in raised:
                record[4] += raise_dz
    changed = stamp_into(after_index, targets, shift)

    if raise_spec:
        raise_problems = check_raise_delta(index, after_index, raised,
                                           patch_cells, raise_dz)
        if raise_problems:
            raise Reject("internal gate: %s" % raise_problems[0])
    allowed = raised | patch_cells
    stray = stray_changes(before, after, allowed)
    if stray:
        cell, old, new = stray[0]
        raise Reject(
            "internal gate: %d cell(s) outside the patch/raise zone changed, "
            "first (%d,%d) %s -> %s"
            % (len(stray), cell[0], cell[1], old, new))
    need(len(before) == len(after),
         "record count changed: %d -> %d" % (len(before), len(after)))
    need({(r[0], r[1]) for r in before} == {(r[0], r[1]) for r in after},
         "cell set changed; a stamp must not add or drop cells")

    diff = tt.diff_records(before, after)
    levels = [absolute + shift for _c, _t, _s, absolute in targets]
    print("patch      : %s (%s %s, %dx%d, %d cells) from %s"
          % (patch["name"], patch["kind"], patch["orientation"], patch["w"],
             patch["h"], len(targets), patch["source_map"] or "unknown donor"))
    print("at         : %d,%d -> x=%d..%d y=%d..%d"
          % (at[0], at[1], at[0], at[0] + patch["w"] - 1, at[1],
             at[1] + patch["h"] - 1))
    if raise_spec:
        print("raise      : axis=%s anchor=%d side=%s dz=%d cells=%d boundary=%d"
              % (raise_spec[0], raise_spec[1], raise_spec[2], raise_spec[3],
                 len(raised), len(seam)))
        zmin, zmax = patch_z_range(patch)
        print("ground     : z=%d from %s (raise dz=%+d -> lip z=%d)"
              % (ground, ground_source, raise_dz, ground + raise_dz))
        print("seam       : patch z=%d..%d shift=%+d -> %d..%d == ground(%d)/"
              "lip(%d)"
              % (zmin, zmax, shift, zmin + shift, zmax + shift, ground,
                 ground + raise_dz))
    print("z          : base_z=%d shift=%+d from %s -> z=%d..%d"
          % (patch["base_z"], shift, source, min(levels), max(levels)))
    print("stamp      : cells=%d changed=%d"
          % (len(targets), len(diff)))
    print("starts     : %d checked, no 4x4 yard footprint covered" % len(starts))
    target_theater = tt.theater_of(text)
    print("theater    : patch=%s target=%s%s"
          % (patch["theater"], target_theater,
             "" if patch["theater"] == target_theater
             else " (MISMATCH ALLOWED by flag)"))

    if args.dry_run:
        print("dry-run: not written")
        return 0

    out_text = write_result(args.out, text, after)
    written_text = read_text(args.out)
    written = tt.records_of(written_text)
    need(section_newline(written_text, "IsoMapPack5")
         == section_newline(text, "IsoMapPack5"),
         "internal gate: the [IsoMapPack5] section's newline style changed on "
         "write (it must keep the section's own style, not the file's)")
    wmap = {(r[0], r[1]): (r[2], r[3], r[4]) for r in written}
    for cell, want in expected_map(targets, shift).items():
        need(wmap.get(cell) == want,
             "written map disagrees at (%d,%d): %s want %s"
             % (cell[0], cell[1], wmap.get(cell), want))
    written_stray = stray_changes(before, written, allowed)
    need(not written_stray,
         "written map changed %d cell(s) outside the patch/raise zone"
         % len(written_stray))
    print("wrote      : %s (%d bytes)" % (args.out, len(out_text.encode("latin-1"))))
    print("ASSERT: PASS (diamond, patch, raise seam, yard footprints, z 0..255, "
          "record conservation, outside-unchanged)")
    return 0


def cmd_verify(args):
    patch = pick_patch(*_patch_pair(args))
    text = read_text(args.src)
    check_theater(patch, tt.theater_of(text), args.allow_theater_mismatch)
    require_baseline(args.before)
    records = tt.records_of(text)
    index = {(record[0], record[1]): record for record in records}
    at = parse_at(args.at)
    targets = target_cells(patch, at)
    patch_cells = {cell for cell, _t, _s, _z in targets}

    before_text = read_text(args.before)
    before_records = tt.records_of(before_text)
    before_index = {(r[0], r[1]): r for r in before_records}
    before_playfield = set(mc.playfield_cells(vm.playfield_bounds(before_text)))

    raise_spec = parse_raise_spec(args.raise_spec) if args.raise_spec else None
    raised, seam = set(), set()
    ground = None
    ground_source = ""
    if raise_spec:
        axis, anchor, side, raise_dz = raise_spec
        raised, seam = raised_set(before_playfield, axis, anchor, side)
        check_yards(raised, starts_of(before_text), "--raise")
        ground, ground_source = ground_z_beside(before_records, before_playfield,
                                                raised, patch_cells)

    dz_value = parse_dz(args.dz)
    if dz_value is not None or args.to_z is not None:
        shift, source = resolve_shift(dz_value, args.to_z, patch, records, ground)
    elif raise_spec:
        shift, source = resolve_shift("auto", None, patch, records, ground)
    else:
        record = index.get(at)
        need(record is not None,
             "anchor cell (%d,%d) has no [IsoMapPack5] record" % at)
        base = next(absolute for _c, _t, _s, absolute in targets
                    if _c == at)
        shift, source = record[4] - base, "anchor cell (%d,%d)" % at

    problems = []
    print("verify     : patch=%s at=%d,%d shift=%+d from %s"
          % (patch["name"], at[0], at[1], shift, source))
    if raise_spec:
        try:
            check_seam(patch, shift, ground, raise_dz)
        except Reject as exc:
            problems.append(str(exc))
        zmin, zmax = patch_z_range(patch)
        print("verify     : ground z=%d (%s), raise dz=%+d -> lip z=%d; "
              "seam %d..%d -> %d..%d"
              % (ground, ground_source, raise_dz, ground + raise_dz, zmin, zmax,
                 zmin + shift, zmax + shift))

    allowed = raised | patch_cells
    stray = stray_changes(before_records, records, allowed)
    if stray:
        problems.append("%d cell(s) outside the patch/raise zone changed, "
                        "first (%d,%d) %s -> %s"
                        % (len(stray), stray[0][0][0], stray[0][0][1],
                           stray[0][1], stray[0][2]))
    if raise_spec:
        # Patch cells inside the raised side are the patch's business; only the
        # rest of the raised region must move by dz alone.
        problems += check_raise_delta(before_index, index, raised, patch_cells,
                                      raise_dz)
        print("verify     : raise axis=%s anchor=%s side=%s dz=%d cells=%d "
              "boundary=%d checked against %s"
              % (axis, anchor, side, raise_dz, len(raised), len(seam),
                 args.before))
    print("verify     : outside checked against %s (%d records)"
          % (args.before, len(before_records)))
    # Seam/outside problems are collected first so they are not pushed out of
    # the first-five list by a patch-cell mismatch avalanche.
    problems += check_patch(index, patch, at, shift)

    if problems:
        for line in problems[:5]:
            print("verify     : mismatch %s" % line)
        print("verify     : FAIL (%d problem(s), %d patch cells)"
              % (len(problems), len(targets)))
        return 1
    print("verify     : PASS (%d/%d cells; outside unchanged vs %s)"
          % (len(targets), len(targets), args.before))
    return 0


def _sanitize(text):
    out = []
    for char in text.strip():
        out.append(char if char.isalnum() else "_")
    return "".join(out).strip("_")


def cmd_extract(args):
    text = read_text(args.src)
    playfield = set(mc.playfield_cells(vm.playfield_bounds(text)))
    x0, y0, x1, y1 = parse_window(args.window)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    window = [(x0 + dx, y0 + dy) for dy in range(h) for dx in range(w)]
    outside = [cell for cell in window if cell not in playfield]
    if outside:
        raise Reject("--window leaves the iso diamond at (%d,%d)" % outside[0])
    index = {(record[0], record[1]): record for record in tt.records_of(text)}
    missing = [cell for cell in window if cell not in index]
    if missing:
        raise Reject("--window cell (%d,%d) has no [IsoMapPack5] record"
                     % missing[0])
    base_z = min(index[cell][4] for cell in window)
    cells = [[dx, dy, index[(x0 + dx, y0 + dy)][2],
              index[(x0 + dx, y0 + dy)][3],
              index[(x0 + dx, y0 + dy)][4] - base_z]
             for dy in range(h) for dx in range(w)]
    name = "%s_%s" % (args.kind, _sanitize(args.orient))
    data, patches = load_catalogue(args.emit) if os.path.exists(args.emit) else ({}, {})
    need(name not in patches,
         "%s already holds patch %r; pick another --orient or --emit file"
         % (args.emit, name))

    entry = [
        "[[patches]]",
        'name = "%s"' % name,
        'kind = "%s"' % args.kind,
        'orientation = "%s"' % args.orient,
        'source_map = "%s"' % source_label(args.src),
        'theater = "%s"' % tt.theater_of(text),
        "source_window = { x0 = %d, x1 = %d, y0 = %d, y1 = %d }" % (x0, x1, y0, y1),
        "origin_parity = [%d, %d]" % (x0 % 2, y0 % 2),
        "w = %d" % w,
        "h = %d" % h,
        "base_z = %d" % base_z,
        'note = "extracted by add_cliff.py --extract from %s"' % args.window,
        "cells = [",
    ]
    entry += ["  [%d, %d, %d, %d, %d]," % tuple(cell) for cell in cells]
    entry += ["]"]
    prefix = ""
    if not os.path.exists(args.emit):
        prefix = (
            "# Patches extracted by add_cliff.py --extract; same schema as\n"
            "# cliff-patches.toml.  A crop is only evidence that these were the\n"
            "# donor's cells; it has NOT been re-stamped as a proof run, and it\n"
            "# proves no walkability or rendering.\n"
            "\n"
            "[meta]\n"
            "schema = 1\n"
            'proven = ["crop equality with the donor map"]\n'
            'not_proven = ["walkability", "in-game rendering", "pathing", '
            '"blocking behaviour"]\n')
    try:
        with open(args.emit, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(prefix + "\n" + "\n".join(entry) + "\n")
    except OSError as exc:
        raise Reject("cannot append to %s: %s" % (args.emit, exc.strerror))
    print("extract    : %s (%s %s) window x=%d..%d y=%d..%d -> %dx%d, %d cells"
          % (name, args.kind, args.orient, x0, x1, y0, y1, w, h, len(cells)))
    print("source     : %s; base_z=%d; origin_parity=(%d,%d)"
          % (source_label(args.src), base_z, x0 % 2, y0 % 2))
    print("wrote      : appended %d lines to %s (existing patches: %d)"
          % (len(entry) + 1, args.emit, len(patches)))
    print("note       : extracted data is unproven until a --stamp diff keeps "
          "every other cell byte-identical")
    return 0


def source_label(path):
    absolute = os.path.abspath(path)
    try:
        relative = os.path.relpath(absolute, mc.REPO_ROOT)
    except ValueError:
        relative = None
    if relative and not relative.startswith(os.pardir):
        return relative.replace("\\", "/")
    return absolute.replace("\\", "/")


def cmd_list(args):
    data, patches = load_catalogue(args.catalogue)
    meta = data.get("meta", {})
    kinds = {kind: [p for p in patches.values() if p["kind"] == kind]
             for kind in KINDS}
    need(sum(len(entries) for entries in kinds.values()) == len(patches),
         "internal: kind buckets sum to %d but the catalogue has %d patches "
         "(a patch with an unknown kind would be invisible here)"
         % (sum(len(entries) for entries in kinds.values()), len(patches)))
    print("catalogue  : %s (schema %s, %d patches)"
          % (args.catalogue, meta.get("schema", "?"), len(patches)))
    for kind in KINDS:
        entries = sorted(kinds[kind], key=lambda p: p["name"])
        print("%-17s : %d %s"
              % (kind, len(entries),
                 ", ".join(p["orientation"] for p in entries) or "-"))
    for patch in sorted(patches.values(), key=lambda p: p["name"]):
        window = patch["source_window"]
        shown = ("x=%d..%d y=%d..%d" % window) if isinstance(window, tuple) \
            else "window unknown"
        print("  %-18s %-24s %dx%d cells=%-2d base_z=%-2d theater=%-9s %s %s"
              % (patch["name"], patch["kind"] + " " + patch["orientation"],
                 patch["w"], patch["h"], len(patch["cells"]), patch["base_z"],
                 patch["theater"], patch["source_map"] or "?", shown))
    missing = meta.get("missing", [])
    print("missing    : %s" % (", ".join(missing) if missing else "none"))
    if meta.get("missing_note"):
        print("             %s" % meta["missing_note"])
    print("not proven : %s"
          % ", ".join(meta.get("not_proven",
                               ["walkability", "in-game rendering"])))
    return 0


def _patch_pair(args):
    path = args.catalogue
    data, patches = load_catalogue(path)
    return patches, args.patch, path


# -------------------------------------------------------------------- selftest
def selftest():
    """Synthetic terrain only: no map is read, so this runs on any checkout."""
    checks = 0

    def ok(cond, label):
        nonlocal checks
        checks += 1
        if not cond:
            fail("selftest: %s" % label)

    def rejected(action, label):
        nonlocal checks
        checks += 1
        try:
            action()
        except Reject:
            return
        except SystemExit as exc:  # only a clean gate rejection counts
            if exc.code == 2:
                return
            raise
        fail("selftest: %s was not rejected" % label)

    bounds = mc.bounds_for((0, 0, 164, 172), (2, 5, 160, 160))
    playfield = set(mc.playfield_cells(bounds))
    ground = 4
    records = [[x, y, 0, 0, ground, 0]
               for x, y in sorted(playfield, key=lambda c: (c[1], c[0]))]
    index = {(record[0], record[1]): record for record in records}

    patch = {"name": "selftest_ramp", "kind": "ramp", "orientation": "block",
             "source_map": "synthetic", "theater": "snow",
             "source_window": None,
             "origin_parity": (0, 0), "w": 2, "h": 2, "base_z": ground,
             "note": "",
             "cells": [(0, 0, 393, 0, 4), (1, 0, 393, 1, 4),
                       (0, 1, 393, 2, 0), (1, 1, 706, 0, 0)]}

    at = None
    for cell in sorted(playfield, key=lambda c: (c[1], c[0])):
        candidate = target_cells(patch, cell)
        if all(target in playfield for target, _t, _s, _z in candidate):
            at = cell
            break
    ok(at is not None, "an interior 2x2 anchor exists")
    targets = target_cells(patch, at)
    check_inside(playfield, targets)
    ok(True, "interior patch passes the diamond gate")

    shift, source = resolve_shift(None, None, patch, records)
    ok(shift == 0, "default shift rides the ground level (%r)" % (shift,))

    after = [list(record) for record in records]
    after_index = {(record[0], record[1]): record for record in after}
    stamp_into(after_index, targets, shift)
    expected = expected_map(targets, shift)
    ok(all(after_index[cell][2:5] == list(want)
           for cell, want in expected.items()),
       "stamped cells equal the patch")
    diff = tt.diff_records(records, after)
    ok(len(diff) == len(targets), "exactly the patch cells changed")
    ok(all((d[0], d[1]) in {c for c, _t, _s, _z in targets} for d in diff),
       "no cell outside the patch rect changed")
    ok(len(records) == len(after)
       and {(r[0], r[1]) for r in records} == {(r[0], r[1]) for r in after},
       "record count and cell set are conserved")

    shifted = [list(record) for record in records]
    shifted_index = {(record[0], record[1]): record for record in shifted}
    stamp_into(shifted_index, targets, -2)
    zs = [shifted_index[cell][4] for cell, _t, _s, _z in targets]
    ok(zs == [ground + 4 - 2, ground + 4 - 2, ground - 2, ground - 2],
       "explicit --dz shifts z by exactly the offset (%s)" % (zs,))

    edge = max(playfield, key=lambda c: (c[0] + c[1], c[0]))
    rejected(lambda: check_inside(playfield, target_cells(patch, edge)),
             "a patch hanging off the diamond")
    ok(True, "diamond gate reports the first outside cell at %s" % (edge,))

    y_values = sorted({cell[1] for cell in playfield})
    anchor = y_values[len(y_values) // 2]
    raised, seam = raised_set(playfield, "y", anchor, "+")
    fixed_lines = {cell[1] for cell in seam}
    ok(raised and len(raised) < len(playfield), "raise is a proper non-empty side")
    ok(components(raised) == 1, "raised side is one 4-connected region")
    ok(fixed_lines == {anchor},
       "seam is exactly one grid line y=%d (%s)" % (anchor, fixed_lines))
    ok(min(cell[1] for cell in raised) == anchor + 1,
       "raised side touches the anchor row")

    raised_after = [list(record) for record in records]
    for record in raised_after:
        if (record[0], record[1]) in raised:
            record[4] += -2
    ok(all(record[4] == ground - 2
           for record in raised_after if (record[0], record[1]) in raised),
       "raise shifts z by dz inside the region")
    ok(all(record[4] == ground
           for record in raised_after if (record[0], record[1]) not in raised),
       "raise leaves z outside the region alone")
    rd = tt.diff_records(records, raised_after)
    ok(all((d[0], d[1]) in raised for d in rd), "raise change set is the region")

    start_in = min(raised, key=lambda c: (c[1], c[0]))
    rejected(lambda: check_yards(raised, [start_in], "--raise"),
             "a raise over a start's yard")
    ok(True, "raised start footprint rejected at %s" % (start_in,))
    start_out = min(playfield - raised, key=lambda c: (c[1], c[0]))
    check_yards(raised, [start_out], "--raise")
    ok(True, "start outside the raised side passes")
    beside, _why = ground_z_beside(records, playfield, raised,
                                   {c for c, _t, _s, _z in targets})
    ok(beside == ground, "ground beside the patch reads the unraised level")

    # Seam rule: the crop's low side lands on the unraised ground and its high
    # side on the raised lip.  ``raise dz`` is NOT the stamp shift.
    seam_patch = dict(patch, base_z=ground,
                      cells=[(dx, dy, tile, sub, dz) for dx, dy, tile, sub, dz
                             in patch["cells"]])
    check_seam(seam_patch, 0, ground, 4)
    ok(True, "seam assertion accepts ground/lip alignment (raise dz=4, "
          "shift=0, patch z=%d..%d)" % patch_z_range(seam_patch))
    rejected(lambda: check_seam(seam_patch, -1, ground, 4),
             "a seam that lands one level too low")
    ok(True, "seam assertion rejects a one-level-off shift")
    flat_patch = dict(patch, cells=[(dx, dy, tile, sub, 0) for dx, dy, tile,
                                    sub, _dz in patch["cells"]])
    rejected(lambda: check_seam(flat_patch, 0, ground, 4),
             "a crop whose z span does not match raise dz")
    ok(True, "seam assertion rejects a patch span that cannot meet both sides")

    auto_shift, _src = resolve_shift("auto", None, seam_patch, records, ground)
    ok(auto_shift == 0, "auto shift = ground - base_z (%r)" % (auto_shift,))
    auto_shift, _src = resolve_shift(None, None, seam_patch, records, ground)
    ok(auto_shift == 0, "a supplied ground makes auto the default (%r)"
       % (auto_shift,))
    ok(parse_dz("auto") == "auto" and parse_dz("-3") == -3,
       "--dz parses an integer or 'auto'")

    rejected(lambda: check_raise_z(records, {at}, 252),
             "a raise that breaks the 0..255 range")
    ok(True, "z range gate rejects an out-of-range raise")

    # Defect regression: a patch that sits inside the raised side rewrites
    # tile/sub there on purpose; the raise check must exempt those cells while
    # still policing the rest of the raised region.
    patch_cells = {cell for cell, _t, _s, _z in targets}
    raised_patch, _seam2 = raised_set(playfield, "y", at[1], "+")
    ok(raised_patch & patch_cells,
       "the test patch straddles the raise seam (%d cells)"
       % len(raised_patch & patch_cells))
    after_raise = [list(record) for record in records]
    for record in after_raise:
        if (record[0], record[1]) in raised_patch:
            record[4] += 3
    after_raise_index = {(r[0], r[1]): r for r in after_raise}
    stamp_into(after_raise_index, targets, 0)
    problems = check_raise_delta(index, after_raise_index, raised_patch,
                                 patch_cells, 3)
    ok(problems == [],
       "raise check exempts patch cells inside the raised side")
    only_raise = sorted(raised_patch - patch_cells, key=lambda c: (c[1], c[0]))
    ok(only_raise, "raise-only cells exist outside the patch")
    after_raise_index[only_raise[0]][2] ^= 1
    problems = check_raise_delta(index, after_raise_index, raised_patch,
                                 patch_cells, 3)
    ok(any("changed tile/sub" in line for line in problems),
       "raise check still catches a tile change outside the patch")

    check_theater(patch, "snow", False)
    ok(True, "same-theater stamp passes")
    rejected(lambda: check_theater(patch, "temperate", False),
             "a cross-theater stamp")
    ok(True, "cross-theater stamp is refused (exit 2)")
    with contextlib.redirect_stderr(io.StringIO()) as warning:
        check_theater(patch, "temperate", True)
    ok("WARNING: cross-theater" in warning.getvalue(),
       "--allow-theater-mismatch warns instead of refusing")
    try:
        validate_patch({"name": "legacy", "w": 1, "h": 1, "base_z": 0,
                        "cells": [[0, 0, 0, 0, 0]]}, "selftest")
    except Reject as exc:
        ok("theater" in str(exc), "an entry without theater names the field")
    else:
        fail("selftest: an entry without theater was accepted")

    # Defect A: a verifier that cannot compare against a baseline must refuse,
    # and a tampered cell outside the patch must be caught when it can.
    rejected(lambda: require_baseline(None), "a --verify without --before")
    ok(True, "--verify without --before is refused")
    allowed = raised | patch_cells
    tampered = [list(record) for record in after]
    tampered_index = {(r[0], r[1]): r for r in tampered}
    outsider = min(set(tampered_index) - allowed, key=lambda c: (c[1], c[0]))
    tampered_index[outsider][2] = 1234
    ok(bool(stray_changes(records, tampered, allowed)),
       "a tampered cell outside the patch is caught at %s" % (outsider,))
    ok(not stray_changes(records, after, allowed),
       "the untampered result has no outside change")

    # Defect C: the payload section keeps its own line ending even when the
    # rest of the file is CRLF (IceLake is LF inside [IsoMapPack5]).
    sample = ("[Basic]\r\nName=X\r\n[IsoMapPack5]\n1=AAAA\n2=BBBB\n"
              "[Terrain]\r\n")
    ok(mc.newline_of(sample) == "\r\n"
       and section_newline(sample, "IsoMapPack5") == "\n",
       "[IsoMapPack5] keeps its own LF style, not the file's CRLF")

    data, patches = load_catalogue(CATALOGUE)
    meta = data.get("meta", {})
    ok(len(patches) == 24, "catalogue holds 24 verified patches (%d)"
       % len(patches))
    ok(sum(1 for p in patches.values() if p["kind"] == "straight") == 6,
       "catalogue holds 6 straight patches")
    ok(sum(1 for p in patches.values() if p["kind"] == "corner") == 7,
       "catalogue holds 7 corner patches")
    ok(sum(1 for p in patches.values() if p["kind"] == "ramp") == 10,
       "catalogue holds 10 ramp patches")
    ok(all(len(p["cells"]) == p["w"] * p["h"] for p in patches.values()),
       "every catalogue rect is fully populated")
    ok(("straight_N" in meta.get("missing", [])
        and "straight_NW" in meta.get("missing", [])),
       "missing N/NW straights are declared, not fabricated")
    ok(all(min(dz for _c, _d, _t, _s, dz in p["cells"]) == 0
           for p in patches.values()),
       "every patch records dz relative to its base_z (min dz == 0)")
    ok(all(p["theater"] == "snow" for p in patches.values()),
       "every catalogue patch declares the theater it was cropped in")
    kinds = {kind: [p for p in patches.values() if p["kind"] == kind]
             for kind in KINDS}
    ok(sum(len(entries) for entries in kinds.values()) == len(patches),
       "kind buckets sum to the catalogue total (%d)" % len(patches))
    ok("corner_composite" in KINDS and len(kinds["corner_composite"]) == 1,
       "corner_composite is a reachable kind")

    print("selftest rect   : %dx%d playfield, %d cells" % (bounds[0], bounds[1],
                                                          len(playfield)))
    print("selftest stamp  : at=%s shift=%+d, %d cells, 0 outside, cell set kept"
          % (at, shift, len(targets)))
    print("selftest raise  : axis=y anchor=%d cells=%d boundary=%d (one line)"
          % (anchor, len(raised), len(seam)))
    print("selftest reject : diamond edge, raised yard, seam off-by-one, "
          "z range, cross-theater, verify-without-before")
    print("selftest catalogue: %d patches (6 straight, 7 corner, 1 composite, "
          "10 ramp)" % len(patches))
    print("selftest: %d checks PASS" % checks)
    return 0


# ------------------------------------------------------------------------ main
def build_parser():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", help="input map (.yrm/.map/.mpr)")
    parser.add_argument("--out", help="output map; omitted with --dry-run")
    parser.add_argument("--catalogue", default=CATALOGUE,
                        help="patch catalogue TOML (default: references/cliff-patches.toml)")
    parser.add_argument("--patch", help="patch name, e.g. straight_S")
    parser.add_argument("--at", help="target cell of the patch's dx=0,dy=0 corner")
    parser.add_argument("--dz",
                        help="uniform z shift; 'auto' = ground_z - base_z")
    parser.add_argument("--to-z", type=int, help="put the patch's base level at this z")
    parser.add_argument("--raise", dest="raise_spec",
                        help="AXIS,ANCHOR,SIDE,DZ: shift one side of the playfield")
    parser.add_argument("--overwrite", action="store_true",
                        help="allow the patch to replace existing cliff cells")
    parser.add_argument("--allow-theater-mismatch", action="store_true",
                        help="allow a patch cropped in another theater (warns)")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every gate, print the plan, write nothing")
    parser.add_argument("--stamp", action="store_true", help="transplant a patch")
    parser.add_argument("--verify", action="store_true",
                        help="read-only check of an already stamped map")
    parser.add_argument("--before",
                        help="unmodified map; required by --verify to prove "
                             "'outside the patch unchanged'")
    parser.add_argument("--extract", action="store_true",
                        help="crop a rectangle from a donor map into a TOML entry")
    parser.add_argument("--window", help="donor crop x0,y0,x1,y1 (inclusive)")
    parser.add_argument("--kind", choices=KINDS, help="patch kind for --extract")
    parser.add_argument("--orient", help="orientation name for --extract")
    parser.add_argument("--emit", help="catalogue TOML to append the crop to")
    parser.add_argument("--list", action="store_true", help="list the catalogue")
    parser.add_argument("--selftest", action="store_true")
    return parser


def main(argv):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        modes = [args.stamp, args.verify, args.extract, args.list, args.selftest]
        need(sum(1 for mode in modes if mode) == 1,
             "choose exactly one of --stamp, --verify, --extract, --list, "
             "--selftest")
        if args.selftest:
            return selftest()
        if args.list:
            return cmd_list(args)
        if args.extract:
            need(args.src and args.window and args.kind and args.orient
                 and args.emit,
                 "--extract needs --src, --window, --kind, --orient and --emit")
            return cmd_extract(args)
        if args.verify:
            need(args.src and args.patch and args.at,
                 "--verify needs --src, --patch and --at")
            return cmd_verify(args)
        need(args.src and args.patch and args.at,
             "--stamp needs --src, --patch and --at")
        need(args.out or args.dry_run, "--out is required unless --dry-run")
        return cmd_stamp(args)
    except Reject as exc:
        fail(str(exc))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
