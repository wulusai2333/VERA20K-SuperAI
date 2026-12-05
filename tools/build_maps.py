# -*- coding: utf-8 -*-
"""Build the SuperAI map pack.

Subcommands
-----------
``ice``     sample 1v7 map -> spectator edition, plus a no-ore variant
``flat``    a generated random map -> uniform flat stage with spectator triggers
``retrigger`` replace an existing map's trigger block, terrain untouched
``addtrigger`` append one trigger to an existing four-section block
``nohunt``  remove only the AIHunt triggers, all other rows untouched
``uniform`` rewrite every terrain cell to one tile / one height
``modes``   assert every map in a folder carries the six ``GameMode`` filters
``info``    print what a map contains (sizes, waypoints, terrain, triggers)

Examples
--------
    python tools/build_maps.py ice --src "ice lake (1v7).yrm" --out maps
    python tools/build_maps.py flat --src Flat200-raw.yrm --out maps/SuperAI-Flat200.yrm \
        --name "Super AI Flat 200" --players 8 --triggers hunt
    python tools/build_maps.py flat --src Flat120-raw.yrm --out maps/SuperAI-Flat120.yrm \
        --name "Super AI Flat 120" --players 120 --triggers full --move-player-corner

Flat maps are expected to come from VERA20k's ``--generate-map`` with
``Ruggedness=0`` / ``WaterAmount=0`` / ``Vegetation=0``.  See tools/sed/.
"""
from __future__ import annotations

import argparse
import collections
import math
import os
import random
import re
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import veramap as vm

#: ``[Basic] GameMode=`` filter names every map this pack builds must carry.
#: Map matching is case-sensitive, so these spellings must stay lowercase and
#: identical to ``mod/SuperAI/mpmodesmd.ini``'s MapFilter fields.  ``cooperative``
#: is deliberately absent: the Coop class caps the lobby at two players.
GAME_MODES = "standard, teamgame, megawealth, duel, meatgrind, navalwar"
GAME_MODE_NAMES = tuple(name.strip() for name in GAME_MODES.split(","))

#: All to Hunt every 60 seconds, one trigger per computer house, staggered by up
#: to 58 seconds so the whole map does not turn back on the same frame:
#: ``timer = 60 + (slot % 30) * 2``.  The per-house split is what keeps the wave
#: from re-forming the whole map's army at once; the interval itself is the
#: engine's own default (``veramap.trigger_block``), so 60 needs no argument.
HUNT_INTERVAL = 300
HUNT_STAGGER = 2
HUNT_PER_HOUSE = True


def assert_game_modes(text, where):
    """Refuse to build a map that a game mode's map filter would not match."""
    value = vm.get_value(text, "GameMode")
    if value is None:
        raise SystemExit("%s: [Basic] GameMode= is missing" % where)
    present = {name.strip() for name in value.split(",")}
    missing = [name for name in GAME_MODE_NAMES if name not in present]
    if missing:
        raise SystemExit("%s: GameMode= lacks %s" % (where, ", ".join(missing)))
    return value


def assert_hunt_triggers(text, players, where, expected=None):
    """Every computer slot must own exactly one staggered AIHunt trigger.

    ``expected`` overrides the count; pass 0 for a pack built with ``--no-hunt``.
    """
    body = vm.section_body(text, "Triggers") if vm.has_section(text, "Triggers") else ""
    hunt = [line for line in body.splitlines() if "AIHunt" in line]
    want = max(players - 1, 0) if expected is None else expected
    if len(hunt) != want:
        raise SystemExit("%s: %d AIHunt triggers, expected %d (one per computer)"
                         % (where, len(hunt), want))
    if "AIHuntAll" in body and players > 11:
        raise SystemExit("%s: AIHuntAll chunk still present; expected one per house"
                         % where)
    return len(hunt)


def cmd_ice(args):
    text = vm.read_text(args.src)
    text = vm.set_name(text, "Super AI Ice Lake 1v7", free_radar=True)
    text = vm.ensure_value(text, "FreeRadar", "yes")
    text = vm.ensure_value(text, "GameMode", GAME_MODES)

    players = vm.count_waypoints(text)
    text = vm.add_triggers(
        text,
        vm.trigger_block(players, reveal=True, hunt=not args.no_hunt,
                         newline="\r\n", hunt_prefix="02", hunt_name="AIHuntAll",
                         hunt_interval=HUNT_INTERVAL, hunt_stagger=HUNT_STAGGER,
                         hunt_per_house=HUNT_PER_HOUSE),
    )

    os.makedirs(args.out, exist_ok=True)
    main_path = os.path.join(args.out, "SuperAI-IceLake-1v7.yrm")
    assert_game_modes(text, main_path)
    assert_hunt_triggers(text, players, main_path,
                         expected=0 if args.no_hunt else None)
    vm.write_text(main_path, text)
    print("written %s (%d players, %d bytes)" % (main_path, players, len(text)))

    if not args.no_ore:
        no_ore = vm.drop_sections(text, ("OverlayPack", "OverlayDataPack"), separator="\r\n")
        no_ore = vm.ensure_value(no_ore, "TiberiumGrows", "no")
        no_ore = vm.ensure_value(no_ore, "TiberiumSpreads", "no")
        no_ore = vm.set_name(no_ore, "Super AI Ice Lake 1v7 No Ore")
        no_ore = vm.ensure_value(no_ore, "GameMode", GAME_MODES)
        path = os.path.join(args.out, "SuperAI-IceLake-1v7-NoOre.yrm")
        assert_game_modes(no_ore, path)
        assert_hunt_triggers(no_ore, players, path,
                             expected=0 if args.no_hunt else None)
        vm.write_text(path, no_ore)
        print("written %s (%d bytes)" % (path, len(no_ore)))


#: Ice Lake ground tile (snow theater): tile, sub, height.  Seven of the eight
#: retail computer start cells stand on exactly this, so it is proven walkable.
ICE_GROUND_TILE = 696
ICE_GROUND_HEIGHT = 1

#: ICE120_COLS/ROWS/SNAP_RADIUS belonged to the abandoned grid layout; the
#: sampler below needs neither.  ``CORNER_DROP`` samples a few extra points and
#: throws away the ones nearest the player, so the corner stays his alone.
ICE120_CORNER_DROP = 4
#: Cells no computer may start within, measured Chebyshev from the player.
#: The player stands under a 3x3 Iron Curtain; a base sharing that patch is
#: unplayable, and the farthest-point sampler would otherwise fill the gap
#: around the player last, right on top of him.
PLAYER_CLEARANCE = 12
ICE120_MIN_SPACING = 10


def rebuild_header(text, waypoints):
    """Rewrite ``[Header]`` so its start list matches ``[Waypoints]``.

    The header keeps its own coordinate space -- half a tile of the diamond
    axes, ``((x-y+512)/2, (x+y+1)/2)``.  That formula reproduces all eight
    starts of both Ice Lake maps exactly (and 119 of Flat120's 120, one
    rounding edge), so it is the engine's own conversion, not a guess.
    ``NumberStartingPoints`` and the ``Width``/``Height``/``StartX``/``StartY``
    of the source are kept.
    """
    body = vm.section_body(text, "Header")
    kept = [line for line in body.splitlines()
            if line.strip() and not re.match(r"(?i)^(Waypoint\d+|NumberStartingPoints)=",
                                             line.strip())]
    lines = ["[Header]"] + kept
    for index, (x, y) in enumerate(waypoints, start=1):
        lines.append("Waypoint%d=%d,%d"
                     % (index, ((x - y) + 512) // 2, ((x + y) + 1) // 2))
    lines.append("NumberStartingPoints=%d" % len(waypoints))
    span = vm.section_span(text, "Header")
    return text[:span[0]] + "\r\n".join(lines) + "\r\n\r\n" + text[span[1]:]


def read_waypoints(text):
    body = vm.section_body(text, "Waypoints")
    out = {}
    for line in body.splitlines():
        line = line.strip()
        if "=" not in line or line.startswith(";"):
            continue
        key, value = line.split("=", 1)
        if key.isdigit() and value.strip().isdigit():
            out[int(key)] = vm.unpack_cell(int(value.strip()))
    return [out[i] for i in sorted(out)]
def cmd_ice120(args):
    """Write a 120-slot copy of the Ice Lake map, terrain untouched.

    Only the start list changes: waypoint 0 (the player) stays exactly where it
    is in the source -- the upper-right corner of this map -- and the 119
    computers are laid out on the proven ground in the lower-left.

    Everything else is copied byte for byte: ``[IsoMapPack5]``, ``Size``,
    ``LocalSize``, ``Theater``, lighting, terrain objects.  ``assert_ice120``
    checks that afterwards, so "I only moved the starts" is verifiable rather
    than a promise.
    """
    src = vm.read_text(args.src)
    waypoints = read_waypoints(src)
    if len(waypoints) < 2:
        raise SystemExit("source map has only %d waypoints" % len(waypoints))
    player = waypoints[0]
    player_h, player_v = vm.cell_to_hv(*player)

    # Cells the retail computer starts stand on: this is the only ground we can
    # promise is standable, because the stock data puts seven starts on it.
    ground = [(x, y) for x, y, tile, _sub, z, _legacy in vm.decode_terrain(src)
              if tile == ICE_GROUND_TILE and z == ICE_GROUND_HEIGHT]
    bounds = vm.playfield_bounds(src)

    # Lower-left of the player: smaller h (further left), larger v (further down).
    # A start also has to pass the same diamond/deploy rules the engine and the
    # gate use: proven ground alone let four starts in the current 120 map sit
    # outside the playfield or without room for a 4x4 construction yard, which
    # leaves those houses without production.
    region = [(x, y) for x, y in ground
              if vm.cell_to_hv(x, y)[0] < player_h and vm.cell_to_hv(x, y)[1] > player_v
              and vm.in_playfield(bounds, x, y)
              and vm.starts_deployable(bounds, (x, y))]
    if not region:
        raise SystemExit("no walkable, deployable ground in the lower-left of the player")
    hs = [vm.cell_to_hv(x, y)[0] for x, y in region]
    vs = [vm.cell_to_hv(x, y)[1] for x, y in region]
    if args.verbose:
        print("ground cells: %d total, %d in the lower-left" % (len(ground), len(region)))
        print("lower-left h %d..%d  v %d..%d" % (min(hs), max(hs), min(vs), max(vs)))

    # Even spacing on an irregular region: farthest-point sampling.  Seed with
    # the ground cell furthest from the player, then repeatedly take the cell
    # whose nearest chosen neighbour is furthest away.  That adapts to the lake's
    # patchy ground (a fixed grid left 51 of 132 cells over water) and always
    # yields exactly the requested count, all of them on proven ground.
    hv = {cell: vm.cell_to_hv(*cell) for cell in region}
    wanted = args.ai
    picks = []
    if region:
        seed = max(region, key=lambda c: max(abs(hv[c][0] - player_h),
                                            abs(hv[c][1] - player_v)))
        picks.append(seed)
        chosen = {seed}
        nearest = {c: max(abs(hv[c][0] - hv[seed][0]), abs(hv[c][1] - hv[seed][1]))
                   for c in region}
        target = wanted + ICE120_CORNER_DROP
        floor = args.spacing or 0
        while len(picks) < target:
            candidate, best = None, -1
            for c in region:                       # list order: deterministic
                if c in chosen:
                    continue
                if nearest[c] > best:
                    candidate, best = c, nearest[c]
            if candidate is None or best < floor:
                break
            picks.append(candidate)
            chosen.add(candidate)
            ch, cv = hv[candidate]
            for c in region:
                distance = max(abs(hv[c][0] - ch), abs(hv[c][1] - cv))
                if distance < nearest[c]:
                    nearest[c] = distance
    if len(picks) < wanted:
        raise SystemExit(
            "only %d ground cells for %d computers" % (len(picks), wanted))

    # The player keeps his corner: drop the starts closest to him, then number
    # the rest in a stable order so rebuilds stay byte-identical.
    picks.sort(key=lambda c: max(abs(hv[c][0] - player_h), abs(hv[c][1] - player_v)))
    picks = picks[len(picks) - wanted:]
    picks.sort(key=lambda c: (hv[c][1], hv[c][0]))
    if args.verbose:
        # Nearest-neighbour, not all pairs: the all-pairs maximum is just the
        # region's diagonal and says nothing about how packed the starts are.
        gaps = sorted(
            min(max(abs(hv[a][0] - hv[b][0]), abs(hv[a][1] - hv[b][1]))
                for j, b in enumerate(picks) if j != i)
            for i, a in enumerate(picks))
        print("nearest-neighbour spacing: min %d, median %d, max %d"
              % (gaps[0], gaps[len(gaps) // 2], gaps[-1]))

    all_points = [player] + picks
    if len(all_points) != args.players:
        raise SystemExit("%d waypoints for %d slots" % (len(all_points), args.players))

    text = vm.replace_waypoints(src, all_points, newline="\r\n")
    text = rebuild_header(text, all_points)
    text = vm.set_value(text, "Name", args.name)
    for key, value in (("MaxPlayer", str(args.players)),
                       ("MaxPlayers", str(args.players)),
                       ("MinPlayer", "2"), ("MinPlayers", "2")):
        text = vm.set_value(text, key, value) if vm.get_value(text, key) is not None \
            else vm.ensure_value(text, key, value)
    text = vm.ensure_value(text, "GameMode", GAME_MODES)

    # The stock AIHuntAll only covers slots 1..7.  Keep the same three triggers
    # but widen All to Hunt to every computer slot, or slots 8+ never leave home.
    text = vm.drop_sections(text, vm.TRIGGER_SECTIONS, separator="\r\n")
    text = vm.add_triggers(
        text,
        vm.trigger_block(len(all_points), reveal=True,
                         hunt=not args.no_hunt, newline="\r\n",
                         hunt_interval=HUNT_INTERVAL, hunt_stagger=HUNT_STAGGER,
                         hunt_per_house=HUNT_PER_HOUSE),
    )

    assert_ice120(src, text, all_points, ground, region)
    assert_game_modes(text, args.out)
    assert_hunt_triggers(text, len(all_points), args.out,
                         expected=0 if args.no_hunt else None)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    vm.write_text(args.out, text)
    print("written %s (%d starts: player %s upper-right, %d computers lower-left "
          "on %d ground cells, %d bytes)"
          % (args.out, len(all_points), player, len(picks), len(region), len(text)))


def assert_ice120(src, text, waypoints, ground, region):
    """Refuse to write anything but "the same map with a new start list"."""
    for section in ("IsoMapPack5", "Terrain", "Structures", "OverlayPack",
                    "OverlayDataPack"):
        if vm.has_section(src, section) != vm.has_section(text, section):
            raise SystemExit("[%s] appeared or disappeared" % section)
        if vm.has_section(src, section) and \
                vm.section_body(src, section) != vm.section_body(text, section):
            raise SystemExit("[%s] changed; only the start list may move" % section)

    for key in ("Size", "LocalSize", "Theater"):
        if vm.get_value(src, key) != vm.get_value(text, key):
            raise SystemExit("%s changed: %r -> %r"
                             % (key, vm.get_value(src, key), vm.get_value(text, key)))

    if len(waypoints) != 120:
        raise SystemExit("%d waypoints, expected 120" % len(waypoints))
    if vm.count_waypoints(text) != len(waypoints):
        raise SystemExit("waypoint count mismatch")
    player = waypoints[0]
    if player != read_waypoints(src)[0]:
        raise SystemExit("player start moved")

    # Every start, the player's included, must survive the engine's own two
    # rules: inside the playfield diamond and with room for a deployed 4x4 yard.
    # The static map gate checks the same two cells, so a failure here is what
    # `check_ini.py --profile map` would have reported after writing.
    bounds = vm.playfield_bounds(text)
    for index, cell in enumerate(waypoints):
        if not vm.in_playfield(bounds, *cell):
            raise SystemExit("waypoint %d at %r is outside the playfield"
                             % (index, cell))
        if not vm.starts_deployable(bounds, cell):
            raise SystemExit("waypoint %d at %r cannot deploy a construction yard"
                             % (index, cell))

    ground_set, region_set = set(ground), set(region)
    for index, cell in enumerate(waypoints[1:], start=1):
        if cell not in ground_set:
            raise SystemExit("computer start %d is not on proven ground" % index)
        if cell not in region_set:
            raise SystemExit("computer start %d is not in the lower-left region" % index)
    for i in range(1, len(waypoints)):
        for j in range(i + 1, len(waypoints)):
            hi, vi = vm.cell_to_hv(*waypoints[i])
            hj, vj = vm.cell_to_hv(*waypoints[j])
            if max(abs(hi - hj), abs(vi - vj)) < ICE120_MIN_SPACING:
                raise SystemExit("starts %d and %d are closer than %d cells"
                                 % (i, j, ICE120_MIN_SPACING))

    header = vm.section_body(text, "Header")
    listed = len(re.findall(r"(?m)^Waypoint\d+=", header))
    ph, pv = vm.cell_to_hv(*waypoints[0])
    closest = min(max(abs(vm.cell_to_hv(*c)[0] - ph), abs(vm.cell_to_hv(*c)[1] - pv))
                  for c in waypoints[1:])
    if closest < PLAYER_CLEARANCE:
        raise SystemExit("a computer starts %d cells from the player (floor %d)"
                         % (closest, PLAYER_CLEARANCE))
    declared = vm.get_value(header, "NumberStartingPoints")
    if listed != len(waypoints) or declared != str(len(waypoints)):
        raise SystemExit("header lists %s starts, declares %s, expected %d"
                         % (listed, declared, len(waypoints)))


def nearest_neighbour_gaps(points):
    """Chebyshev nearest-neighbour distance for each point, sorted."""
    hv = [vm.cell_to_hv(*c) for c in points]
    gaps = []
    for i, (h, v) in enumerate(hv):
        best = None
        for j, (h2, v2) in enumerate(hv):
            if i == j:
                continue
            distance = max(abs(h - h2), abs(v - v2))
            if best is None or distance < best:
                best = distance
        gaps.append(best if best is not None else 0)
    return sorted(gaps)


def angular_key(cells, player):
    """Sort key: angle around the player, clockwise from the +x cell axis.

    The lobby's Quick Team Setup deals a team **consecutive seats**, so the
    only thing a map can do for "a team spawns together" is make consecutive
    waypoint numbers cover a consecutive *patch of ground*.  Sorting the picks
    by angle does exactly that: waypoints 1..k are one wedge of the ring.

    Exact integers, no ``atan2``: each quadrant turns into a rational slope
    (``Fraction``) that grows monotonically with the angle, so the order is the
    same on every machine and a rebuild stays byte-identical.
    """
    px, py = player

    def key(cell):
        dx, dy = cell[0] - px, cell[1] - py
        if dx > 0 and dy >= 0:
            quadrant, slope = 0, Fraction(dy, dx)
        elif dx <= 0 and dy > 0:
            quadrant, slope = 1, Fraction(-dx, dy)
        elif dx < 0 and dy <= 0:
            quadrant, slope = 2, Fraction(-dy, -dx)
        else:
            quadrant, slope = 3, Fraction(dx, -dy)
        return (quadrant, slope, dx * dx + dy * dy, cell)

    return key


def spread_points(cells, player, wanted, clearance=PLAYER_CLEARANCE,
                  order="raster"):
    """Farthest-point sampling: even coverage, with a hole around the player.

    The player counts as an already-placed point in the distance field, not just
    as a cell to skip.  Skipping the cell alone is not enough: the sampler fills
    the largest remaining gap, and without the player in the field the gap around
    the player is the largest one at the end, so the last pick lands right next
    to him (measured once: 3 cells away, i.e. a computer base sharing the
    player's start).

    ``order`` decides what the start numbers mean.  ``raster`` (the old
    behaviour) sorts the picks by ``(v, h)``, so consecutive seats are a band of
    the screen; a team made of consecutive seats is then a band too, and a
    player standing in the middle of that band is the nearest enemy of the band's
    deep seats.  ``sample`` keeps the sampler's own order -- the seed is the cell
    farthest from the player, every later pick is the cell farthest from
    everything chosen so far -- so consecutive seats start far apart and a team
    of consecutive seats is spread over the whole map instead.  ``sectors``
    sorts by the angle around the player ([`angular_key`]), so consecutive
    seats cover one angular wedge: that is the order a map wants when the
    lobby's Quick Team Setup deals teams onto consecutive seats.

    Deterministic either way: the seed is the cell furthest from the player
    (ties broken by cell order) and every later pick scans ``cells`` in its given
    order, so a rebuild of the same source produces the same list.
    """
    if wanted <= 0:
        return []
    hv = {c: vm.cell_to_hv(*c) for c in cells}
    ph, pv = vm.cell_to_hv(*player)

    def gap(cell):
        return max(abs(hv[cell][0] - ph), abs(hv[cell][1] - pv))

    available = [c for c in cells if gap(c) >= clearance]
    if len(available) < wanted:
        raise SystemExit("only %d cells at least %d away from the player, "
                         "need %d" % (len(available), clearance, wanted))
    # The player is the first fixed point of the field.
    nearest = {c: gap(c) for c in available}
    seed = max(available, key=lambda c: (nearest[c], c))
    picks = [seed]
    chosen = {seed}
    sh, sv = hv[seed]
    for c in available:
        nearest[c] = min(nearest[c], max(abs(hv[c][0] - sh), abs(hv[c][1] - sv)))
    while len(picks) < wanted:
        candidate, best = None, -1
        for c in available:
            if c in chosen:
                continue
            if nearest[c] > best:
                candidate, best = c, nearest[c]
        if candidate is None:
            break
        picks.append(candidate)
        chosen.add(candidate)
        ch, cv = hv[candidate]
        for c in available:
            distance = max(abs(hv[c][0] - ch), abs(hv[c][1] - cv))
            if distance < nearest[c]:
                nearest[c] = distance
    if order == "raster":
        picks.sort(key=lambda c: (hv[c][1], hv[c][0]))
    elif order == "sectors":
        picks.sort(key=angular_key(picks, player))
    return picks


def assert_flat120(src, text, points, tile, sub, height, min_gap=8,
                   clearance=PLAYER_CLEARANCE):
    """Refuse to write anything but "one flat tile, nothing on it, even starts".

    The interesting failure modes are silent: a leftover overlay keeps its ore on
    a "flat" map, one terrain record left at another height pokes a cliff through
    it, and a start list the header disagrees with shows up as fewer players in
    the lobby.  Check all three instead of trusting the pipeline.
    """
    problems = []

    source_cells = len(vm.decode_terrain(src))
    records = vm.decode_terrain(text)
    if len(records) != source_cells:
        problems.append("%d terrain cells, source had %d" % (len(records), source_cells))
    wrong = [(r[0], r[1], r[2], r[3], r[4]) for r in records
             if (r[2], r[3], r[4]) != (tile, sub, height)]
    if wrong:
        problems.append("%d cells are not tile %d/%d at height %d (first: %s)"
                        % (len(wrong), tile, sub, height, wrong[0]))

    leftovers = [name for name in vm.OBJECT_SECTIONS if vm.has_section(text, name)]
    if leftovers:
        problems.append("object sections survived: " + ", ".join(leftovers))

    if vm.count_waypoints(text) != len(points):
        problems.append("%d waypoints for %d starts"
                        % (vm.count_waypoints(text), len(points)))
    declared = vm.get_value(vm.section_body(text, "Header"), "NumberStartingPoints")
    if str(declared) != str(len(points)):
        problems.append("header declares %s starting points, waypoints say %d"
                        % (declared, len(points)))

    cells = {(x, y) for x, y, _t, _s, _z, _l in records}
    outside = [c for c in points if c not in cells]
    if outside:
        problems.append("%d starts sit on cells the map does not have" % len(outside))

    bounds = vm.playfield_bounds(text)
    undeployable = [c for c in points if not vm.starts_deployable(bounds, c)]
    if undeployable:
        problems.append("%d starts cannot deploy a 4x4 yard in the playfield "
                        "(first: %s)" % (len(undeployable), undeployable[0]))

    # The engine caps a match at clamp([Basic] MaxPlayers, 8, 120), and a
    # generated source always advertises the SED's `NumPlayers` (8).  A start
    # list longer than that would be silently truncated.
    declared_players = vm.get_value(text, "MaxPlayers", "0")
    if not declared_players.strip().isdigit() \
            or int(declared_players) < len(points):
        problems.append("[Basic] MaxPlayers=%r cannot hold %d starts"
                        % (declared_players, len(points)))

    gaps = nearest_neighbour_gaps(points[1:])
    if gaps and gaps[0] < min_gap:
        problems.append("computer starts only %d cells apart (floor %d)"
                        % (gaps[0], min_gap))

    ph, pv = vm.cell_to_hv(*points[0])
    closest = min((max(abs(vm.cell_to_hv(*c)[0] - ph), abs(vm.cell_to_hv(*c)[1] - pv))
                   for c in points[1:]), default=None)
    if closest is not None and closest < clearance:
        problems.append("a computer starts %d cells from the player (floor %d)"
                        % (closest, clearance))

    triggers = vm.section_body(text, "Triggers") if vm.has_section(text, "Triggers") else ""
    for needed in ("IronCurtainStart", "IronCurtain"):
        if needed not in triggers:
            problems.append("no %s trigger (the player would stand unprotected)" % needed)
    if "RevealAll" not in triggers:
        problems.append("no RevealAll trigger")
    if triggers.count("AIHunt") < 1:
        problems.append("no AIHunt triggers")

    if problems:
        raise SystemExit("flat map check failed: " + "; ".join(problems[:4]))
    return gaps


def _rotation_score(cells, team_counts=(2, 3, 4)):
    """Worst per-team spacing spread over the team splits, for one seat rotation.

    Rotating the angular order changes only *where* the team seams fall, never
    the set of starts, so it cannot fix a sparse region -- but it can stop one
    team from owning all of it.  The score is the largest
    ``max_team_median_gap - min_team_median_gap`` seen across the splits.
    """
    worst = 0
    for team_count in team_counts:
        teams = _seat_teams(len(cells), team_count)
        medians = []
        for team in range(team_count):
            group = [cells[seat - 1] for seat in range(1, len(cells) + 1)
                     if teams[seat] == team]
            gaps = nearest_neighbour_gaps(group)
            medians.append(gaps[len(gaps) // 2])
        worst = max(worst, max(medians) - min(medians))
    return worst


def best_seat_rotation(points, team_counts=(2, 3, 4)):
    """The cyclic shift of the angular order with the tightest team spacing."""
    best, best_score = 0, None
    for shift in range(len(points)):
        rotated = points[shift:] + points[:shift]
        score = _rotation_score(rotated, team_counts)
        if best_score is None or score < best_score:
            best, best_score = shift, score
    return best, best_score


def cmd_flat(args):
    text = vm.read_text(args.src)
    text = vm.drop_sections(text, vm.OBJECT_SECTIONS)
    newline = "\r\n" if args.terrain_newline == "crlf" else "\n"
    text, records = vm.uniform_terrain(text, args.tile, args.sub, args.height, newline,
                                       args.map_encoding)
    text = vm.set_name(text, args.name, free_radar=True)
    text = vm.ensure_value(text, "FreeRadar", "yes")
    text = vm.ensure_value(text, "GameMode", args.game_modes)

    players = args.players or vm.count_waypoints(text)

    if args.player_center or args.spread:
        # Every cell of the source map is now the same flat tile, so the whole
        # terrain is buildable and the starts can use all of it.  The player goes
        # to the centre of the terrain (the Iron Curtain trigger casts at
        # waypoint 0, so "covered" means "standing there"), and the computers are
        # spread with farthest-point sampling.
        cells = [(x, y) for x, y, _t, _s, _z, _l in vm.decode_terrain(text)]
        if not cells:
            raise SystemExit("map has no terrain cells")
        xs = [x for x, _y in cells]
        ys = [y for _x, y in cells]
        if args.player_center:
            x, y = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
            if (x, y) not in set(cells):
                # The diamond has no cell exactly at the rectangle's centre on
                # odd sizes; take the nearest cell that exists.
                x, y = min(cells, key=lambda c: (abs(c[0] - x) + abs(c[1] - y), c))
            text = vm.set_waypoint(text, 0, vm.pack_cell(x, y))
            text = vm.ensure_value(text, "HomeCell", str(vm.pack_cell(x, y)))
            print("player start -> terrain centre (%d, %d)" % (x, y))

        if args.spread:
            # Every start becomes a construction yard, and a yard whose 4x4
            # footprint leaves the playfield diamond cannot deploy -- that house
            # then never turns its production on.  Keep the sampler on cells that
            # can deploy; the snow map shipped 34 starts that could not.
            bounds = vm.playfield_bounds(text)
            starts = [c for c in cells if vm.starts_deployable(bounds, c)]
            if len(starts) < args.spread:
                raise SystemExit("%d cells can deploy a 4x4 yard, need %d starts"
                                 % (len(starts), args.spread))
            player = read_waypoints(text)[0]
            points = spread_points(starts, player, args.spread,
                                   clearance=args.player_clearance,
                                   order=args.seat_order)
            if args.seat_order == "sectors":
                if args.seat_rotate == "auto":
                    shift, score = best_seat_rotation(points)
                    if shift:
                        points = points[shift:] + points[:shift]
                    print("sector rotation -> %d (worst spacing spread %d cells)"
                          % (shift, score))
                elif args.seat_rotate:
                    shift = int(args.seat_rotate) % len(points)
                    points = points[shift:] + points[:shift]
                    print("sector rotation -> %d" % shift)
            all_points = [player] + points
            if len(all_points) != players:
                raise SystemExit("%d waypoints for %d slots" % (len(all_points), players))
            text = vm.replace_waypoints(text, all_points, newline="\r\n")
            text = rebuild_header(text, all_points)
            # The engine caps a match at `clamp([Basic] MaxPlayers, 8, 120)`
            # (map/waypoints.rs player_capacity), so a 120-slot map that still
            # advertises the source SED's 8 seats would have its last 112
            # starts dropped.  The generated source always says 8.
            text = vm.ensure_value(text, "MaxPlayer", str(players))
            text = vm.ensure_value(text, "MaxPlayers", str(players))
            gaps = nearest_neighbour_gaps(all_points[1:])
            print("computers: %d spread over %d deployable cells (hole %d), "
                  "nearest-neighbour min %d median %d max %d"
                  % (len(points), len(starts), args.player_clearance,
                     gaps[0], gaps[len(gaps) // 2], gaps[-1]))

    if args.move_player_corner or args.player_inside:
        left, top, width, height = vm.local_size(text)
        if args.player_inside:
            # The playfield is a diamond, not the LocalSize rectangle: the
            # bottom-left corner of the rectangle cannot hold a 4x4 yard, and a
            # unit seeded there is ring-placed elsewhere (out of the curtain).
            x, y = vm.deploy_cell(text, margin=args.player_inside)
        else:
            x, y = left, top + height + args.corner_gap
        packed = vm.pack_cell(x, y)
        text = vm.set_waypoint(text, 0, packed)
        print("player start -> cell (%d, %d) = %d, LocalSize=%s"
              % (x, y, packed, (left, top, width, height)))

    full = args.triggers == "full"
    # The source may already carry a trigger block (the Ice Lake maps do); drop it
    # so the generated one is the only one, exactly as `ice120` does.
    if vm.has_section(text, "Triggers"):
        text = vm.drop_sections(text, vm.TRIGGER_SECTIONS, separator="\r\n")
    text = vm.add_triggers(
        text,
        vm.trigger_block(
            players,
            reveal=full,
            iron_curtain=args.iron_curtain,
            iron_curtain_initial=args.iron_curtain,
            hunt=not args.no_hunt,
            hunt_interval=HUNT_INTERVAL,
            hunt_stagger=HUNT_STAGGER,
            hunt_per_house=HUNT_PER_HOUSE,
        ),
    )

    if args.player_center or args.spread:
        stems = read_waypoints(text)
        if args.spread:
            # The start list has two homes: [Waypoints] is what the game reads,
            # [Header] is what the lobby lists.  A rebuild writes both, so they
            # must agree cell for cell or the lobby offers starts the map does
            # not have.
            header = vm.section_body(text, "Header")
            for index, (x, y) in enumerate(stems, start=1):
                want = "%d,%d" % (((x - y) + 512) // 2, ((x + y) + 1) // 2)
                got = vm.get_value(header, "Waypoint%d" % index, "").strip()
                if got != want:
                    raise SystemExit("header Waypoint%d is %r, [Waypoints] says %r"
                                     % (index, got, want))
        gaps = assert_flat120(vm.read_text(args.src), text, stems,
                              args.tile, args.sub, args.height,
                              clearance=args.player_clearance)
        ph, pv = vm.cell_to_hv(*stems[0])
        closest = min(max(abs(vm.cell_to_hv(*c)[0] - ph),
                          abs(vm.cell_to_hv(*c)[1] - pv)) for c in stems[1:])
        print("checked: every cell is %d/%d at height %d, no objects left, "
              "starts %d cells apart at worst, closest computer %d cells from "
              "the player"
              % (args.tile, args.sub, args.height, gaps[0] if gaps else 0, closest))

    assert_game_modes(text, args.out)
    assert_hunt_triggers(text, players, args.out,
                         expected=0 if args.no_hunt else None)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    vm.write_text(args.out, text)
    print("written %s (%d cells, %d players, triggers=%s, %d bytes)"
          % (args.out, records, players, args.triggers, len(text)))


def cmd_retrigger(args):
    """Rewrite only the four trigger sections, leaving terrain and starts."""
    text = vm.read_text(args.src)
    newline = "\r\n" if "\r\n" in text else "\n"
    text = vm.drop_sections(text, vm.TRIGGER_SECTIONS, separator=newline)
    players = args.players or vm.count_waypoints(text)
    full = args.triggers == "full"
    text = vm.add_triggers(
        text,
        vm.trigger_block(
            players,
            reveal=full,
            iron_curtain=args.iron_curtain,
            iron_curtain_initial=args.iron_curtain,
            hunt=not args.no_hunt,
            newline=newline,
            hunt_interval=HUNT_INTERVAL,
            hunt_stagger=HUNT_STAGGER,
            hunt_per_house=HUNT_PER_HOUSE,
        ),
    )
    assert_hunt_triggers(text, players, args.out,
                         expected=0 if args.no_hunt else None)
    vm.write_text(args.out, text)
    print("written %s (%d players, triggers=%s, %d bytes)"
          % (args.out, players, args.triggers, len(text)))


def _trigger_row_count(text, section):
    return len([line for line in vm.section_body(text, section).splitlines()
                if "=" in line and not line.strip().startswith(";")])


def _parse_event_option(value):
    """``KIND`` or ``KIND:SECONDS`` -> the spec dict ``plan_trigger`` accepts."""
    parts = [part.strip() for part in value.split(":")]
    if len(parts) == 1:
        parts.append("1")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        raise ValueError("--event wants KIND or KIND:SECONDS (e.g. 13:60), got %r"
                         % value)
    return {"kind": int(parts[0]), "value": int(parts[1])}


def cmd_addtrigger(args):
    """Append one trigger to a map that already has the four trigger sections.

    Unlike ``retrigger`` this never rebuilds the block: one row is inserted into
    each section and every existing byte stays.  ``--out`` must differ from
    ``--src``; ``--dry-run`` prints the four rows and the allocated id/tag
    without writing.  Usage errors exit 2 with no traceback.
    """
    if args.selftest:
        vm.append_trigger_selftest()
        return
    try:
        if not args.src:
            raise ValueError("--src is required (unless --selftest)")
        if not args.name:
            raise ValueError("--name is required (unless --selftest)")
        if not args.out and not args.dry_run:
            raise ValueError("非 --dry-run 必须给 --out（不会原地改写 --src）")
        if args.out:
            source = os.path.normcase(os.path.realpath(os.path.abspath(args.src)))
            target = os.path.normcase(os.path.realpath(os.path.abspath(args.out)))
            if source == target:
                raise ValueError(
                    "--out 与 --src 是同一个文件：%s；addtrigger 只追加，不原地改写"
                    % os.path.abspath(args.src))
        spec = {
            "name": args.name,
            "event": _parse_event_option(args.event),
            "actions": args.action,
            "repeat": args.repeat,
            "house": args.house,
        }
        if args.id:
            spec["id"] = args.id
        if args.tag:
            spec["tag"] = args.tag
        text = vm.read_text(args.src)
        plan = vm.plan_trigger(text, spec)
        rows = plan["rows"]
        if args.verbose:
            print("source    : %s" % os.path.abspath(args.src))
            print("event     : kind %d, value %d second(s), param type %d"
                  % (plan["event"]["kind"], plan["event"]["value"],
                     plan["event"]["param_type"]))
            print("action    : %d block(s)" % len(plan["actions"]))
            print("repeat    : %d (0 = once, 2 = repeatable)" % plan["repeat"])
            for section in vm.TRIGGER_SECTIONS:
                print("EOL [%s]: %r" % (section, plan["eol"][section]))
        if args.dry_run:
            print("dry-run %s" % os.path.abspath(args.src))
            print("id        : %s" % plan["id"])
            print("tag       : %s" % plan["tag"])
            for section in vm.TRIGGER_SECTIONS:
                print("[%s] %s" % (section, rows[section]))
            print("dry-run: not written")
            return
        updated = vm.append_trigger(text, spec)
        for section in vm.TRIGGER_SECTIONS:
            before = _trigger_row_count(text, section)
            after = _trigger_row_count(updated, section)
            if after != before + 1:
                raise ValueError("[%s] rows %d -> %d (expected exactly +1)"
                                 % (section, before, after))
        directory = os.path.dirname(os.path.abspath(args.out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        vm.write_text(args.out, updated)
        print("written %s (id=%s tag=%s; [Triggers]/[Events]/[Actions]/[Tags] "
              "+1 each, %d -> %d bytes)"
              % (args.out, plan["id"], plan["tag"], len(text), len(updated)))
    except ValueError as exc:
        print("错误：%s" % exc, file=sys.stderr)
        raise SystemExit(2)


def _section_header(line: str):
    match = re.match(r"^\s*\[([^\]]+)\]\s*$", line.rstrip("\r\n"))
    return match.group(1) if match else None


def strip_hunt_triggers(text: str) -> tuple[str, int]:
    """Drop every AIHunt trigger and the rows keyed by it, keeping all other rows.

    Unlike ``retrigger`` this does not rebuild the four trigger sections, so a
    later pass such as ``add_spectator_anchor.py`` (ObserverAnchor / ZAIKEEP)
    survives.  Only lines whose [Triggers] name contains ``AIHunt`` are
    removed, plus their [Events]/[Actions] rows and the [Tags] rows that name
    those trigger ids.
    """
    lines = text.splitlines(keepends=True)
    hunt_keys: set[str] = set()
    section = None
    for line in lines:
        header = _section_header(line)
        if header is not None:
            section = header
            continue
        if section == "Triggers" and "AIHunt" in line and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key:
                hunt_keys.add(key)
    if not hunt_keys:
        return text, 0
    out: list[str] = []
    section = None
    for line in lines:
        header = _section_header(line)
        if header is not None:
            section = header
            out.append(line)
            continue
        drop = False
        if section in ("Triggers", "Events", "Actions") and "=" in line:
            drop = line.split("=", 1)[0].strip() in hunt_keys
        elif section == "Tags" and "=" in line:
            fields = line.split("=", 1)[1].rstrip("\r\n").split(",")
            drop = len(fields) >= 3 and fields[2].strip() in hunt_keys
        if not drop:
            out.append(line)
    return "".join(out), len(hunt_keys)


def cmd_nohunt(args):
    """Remove only the AIHunt triggers; every other row stays byte-identical."""
    text = vm.read_text(args.src)
    out = args.out or args.src
    had_anchor = "ObserverAnchor" in text
    stripped, count = strip_hunt_triggers(text)
    if count == 0:
        raise SystemExit("%s: no AIHunt triggers to remove" % out)
    if had_anchor and "ObserverAnchor" not in stripped:
        raise SystemExit("%s: ObserverAnchor lost; refusing" % out)
    players = args.players or vm.count_waypoints(stripped)
    assert_hunt_triggers(stripped, players, out, expected=0)
    vm.write_text(out, stripped)
    print("stripped %d AIHunt triggers from %s (%d -> %d bytes)"
          % (count, out, len(text), len(stripped)))


def cmd_uniform(args):
    text = vm.read_text(args.src)
    newline = "\r\n" if args.terrain_newline == "crlf" else "\n"
    text, records = vm.uniform_terrain(text, args.tile, args.sub, args.height, newline,
                                       args.map_encoding)
    vm.write_text(args.out, text)
    print("written %s (%d cells -> tile %d, height %d)"
          % (args.out, records, args.tile, args.height))


def cmd_modes(args):
    """Assert every map in a folder carries all six ``GameMode`` filter names."""
    names = sorted(name for name in os.listdir(args.dir)
                   if name.lower().endswith(".yrm"))
    if not names:
        raise SystemExit("no .yrm under %s" % args.dir)
    for name in names:
        path = os.path.join(args.dir, name)
        text = vm.read_text(path)
        assert_game_modes(text, path)
        print("%-34s %s" % (name, vm.get_value(text, "GameMode")))
    print("%d map(s): every filter present in %s" % (len(names), GAME_MODES))


def cmd_info(args):
    text = vm.read_text(args.src)
    print("file      :", args.src)
    print("name      :", vm.get_value(text, "Name", "?"))
    print("local size:", vm.local_size(text))
    print("size      :", vm.get_value(text, "Size", "?"))
    print("maxplayers:", vm.get_value(text, "MaxPlayers", "?"))
    print("gamemode  :", vm.get_value(text, "GameMode", "?"))
    print("waypoints :", vm.count_waypoints(text))

    triggers = 0
    if vm.has_section(text, "Triggers"):
        triggers = len([l for l in vm.section_body(text, "Triggers").splitlines()
                        if "=" in l and not l.strip().startswith(";")])
    print("triggers  :", triggers)

    if vm.has_section(text, "IsoMapPack5"):
        records = vm.decode_terrain(text)
        tiles = collections.Counter(r[2] for r in records)
        heights = collections.Counter(r[4] for r in records)
        print("terrain   : %d cells, top tiles %s, heights %s"
              % (len(records), tiles.most_common(3), heights.most_common(3)))


def _seat_teams(count, teams):
    """The house team of every seat, player first.

    Index 0 is the player and stays teamless: a house with no team is nobody's
    ally, which is the case the map has to survive.  The computers are dealt
    onto ``teams`` contiguous seat blocks, exactly as the skirmish screen's
    Quick Team Setup does.
    """
    rows = [None]
    block, extra = divmod(count, teams)
    for team in range(teams):
        rows.extend([team] * (block + (1 if team < extra else 0)))
    return rows


def read_setups(path):
    """The start and team of every computer seat from ``SkirmishSetups.ini``.

    The file holds ``SlotNN=type,side,colour,start,team`` per computer row, with
    ``-2`` for a random side/colour and for "no team", and
    ``Player=side,colour,start,team`` for the player (unused here).  Returns two
    dicts keyed by seat number: start waypoint and team.
    """
    starts, teams = {}, {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if "=" not in line or line.startswith(";"):
                continue
            key, value = line.split("=", 1)
            match = re.fullmatch(r"(?i)Slot(\d+)", key.strip())
            if not match:
                continue
            fields = [field.strip() for field in value.split(",")]
            if len(fields) < 5:
                continue
            try:
                start, team = int(fields[3]), int(fields[4])
            except ValueError:
                continue
            if start < 0:
                continue
            starts[int(match.group(1))] = start
            teams[int(match.group(1))] = None if team == -2 else team
    return starts, teams


def _nearest_enemy_margin(points, teams, seat):
    """How much farther the player is than the seat's nearest other enemy.

    Positive means the seat picks someone else, negative means it picks the
    player; the smallest positive value over a layout is the seat closest to
    flipping.  The metric is ``AINearestEnemy``'s squared cell distance.
    """
    def squared(a, b):
        return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2

    enemy = None
    for j in range(len(points)):
        if j == seat:
            continue
        if teams[j] is not None and teams[j] == teams[seat]:
            continue
        key = (squared(points[seat], points[j]), j)
        if enemy is None or key < enemy[0]:
            enemy = (key, j)
    if enemy is None:
        return None
    return squared(points[seat], points[0]) ** 0.5 - enemy[0][0] ** 0.5


def _component_count(cells, threshold):
    """How many connected clumps these cells form at ``threshold`` cells.

    Union-find over the pairwise straight-line distance.  One clump per team is
    what "same team spawns together" means on a map; a team split in two shows
    up here as 2, and on screen it is exactly the "team cut across the map"
    report this tool exists for.
    """
    parent = list(range(len(cells)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    limit = threshold * threshold
    for i, a in enumerate(cells):
        for j in range(i + 1, len(cells)):
            b = cells[j]
            if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 <= limit:
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[rb] = ra
    return len({find(i) for i in range(len(cells))})


def _angle_span(cells, player):
    """The wedge (in degrees, centre and width) these cells occupy around the player."""
    if not cells:
        return 0.0, 0.0
    px, py = player
    angles = sorted(math.degrees(math.atan2(c[1] - py, c[0] - px)) % 360.0
                    for c in cells)
    largest_gap = 360.0 - (angles[-1] - angles[0])
    for i in range(1, len(angles)):
        largest_gap = max(largest_gap, angles[i] - angles[i - 1])
    return (angles[0] + largest_gap / 2.0) % 360.0, 360.0 - largest_gap


def _placement_report(points, teams, label):
    """Per-team clustering for one seat -> start mapping.  True when it passes.

    The test is geometric, not score-based: a team must be **one clump** (the
    report this tool exists for is "a team cut in half"), and the teams must
    hold the same number of starts (the lobby deals them evenly).  The
    ally/enemy margin is printed as a diagnostic only: on a densely packed ring
    a seat on the seam is by construction as close to its enemies as to its
    allies, so a negative margin there says nothing about the layout quality.
    """
    groups = collections.defaultdict(list)
    for seat in range(1, len(points)):
        groups[teams[seat]].append(seat)
    ok = True
    parts = []
    sizes = []
    medians = []
    for team in sorted(groups):
        seats = groups[team]
        cells = [points[seat] for seat in seats]
        gaps = nearest_neighbour_gaps(cells)
        median = gaps[len(gaps) // 2]
        components = _component_count(cells, 1.5 * median if median else 1.0)
        enemies = [seat for seat in range(1, len(points)) if teams[seat] != team]
        worst, negatives = None, 0
        for seat in seats:
            ally = min((math.dist(points[seat], points[other])
                        for other in seats if other != seat), default=None)
            nearest_enemy = min((math.dist(points[seat], points[other])
                                 for other in enemies), default=None)
            # The player is teamless, so it is an enemy too.
            to_player = math.dist(points[seat], points[0])
            enemy = to_player if nearest_enemy is None else min(to_player, nearest_enemy)
            if ally is None:
                continue
            margin = enemy - ally
            worst = margin if worst is None else min(worst, margin)
            if margin < 0:
                negatives += 1
        _centre, span = _angle_span(cells, points[0])
        sizes.append(len(cells))
        medians.append(median)
        parts.append("T%d n=%d clumps=%d span=%.0fdeg nn=%d margin=%+.1f(%d neg)"
                     % (team + 1, len(cells), components, span, median,
                        -1e9 if worst is None else worst, negatives))
        if components != 1:
            ok = False
    if sizes and max(sizes) - min(sizes) > 1:
        ok = False
    spread = (max(medians) - min(medians)) if medians else 0
    parts.append("density spread %d cells" % spread)
    print("  %-16s %s" % (label, " | ".join(parts)))
    return ok


def _auto_seat_order(cells, seed=20261127):
    """Replay ``choose_battle_automatic_start``: random first, then farthest sum.

    This mirrors the engine's default when every lobby Start is ``Auto``
    (`scenario_bootstrap/start_positions.rs:713-749`): the first house takes a
    *random* free start, every later one takes the free start whose total
    distance to the already-taken ones is largest.  The point of replaying it
    here is to show, with numbers, why the default scatters a team that the
    lobby deals onto consecutive seats.
    """
    rng = random.Random(seed)
    free = list(range(len(cells)))
    first = rng.randrange(len(free))
    picked = [free.pop(first)]
    while free:
        def total(index):
            return sum(math.dist(cells[index], cells[taken]) for taken in picked)
        best = max(free, key=lambda index: (total(index), -index))
        free.remove(best)
        picked.append(best)
    return picked


def cmd_audit(args):
    """Replay who each computer picks as its enemy, for every team split.

    The engine's rule, with ``[General] AINearestEnemy=yes`` (both mods set it),
    is: a house with no enemy takes the nearest house that is not an ally, and
    an anger tie goes to the nearer base centre.  Base centre = the start the
    house was given, so this reads the start list and replays that choice.

    What the result means, and what it does not: it is the ``enemy_house`` a
    house would end up with **once it starts creating teams**.  It says nothing
    about *when* that happens -- the engine phases every house's first team
    check by ``TeamDelays + 175 * house index`` frames, so on a mass-game map
    the late seats stay silent for many minutes no matter who their enemy is.
    A run of zero here therefore does not promise that no computer ever
    attacks the player before that delay: it promises that no computer *would
    pick* the player as its target.  (Confusing the two cost this project a
    whole wrong diagnosis on 2026-11-27 -- see CHANGELOG.)
    """
    text = vm.read_text(args.src)
    points = read_waypoints(text)
    if len(points) < 2:
        raise SystemExit("map has no computer starts")
    count = args.ai or (len(points) - 1)
    if count + 1 > len(points):
        raise SystemExit("map has %d starts, asked for %d computers"
                         % (len(points) - 1, count))
    points = points[:count + 1]

    bounds = vm.playfield_bounds(text)
    undeployable = [c for c in points if not vm.starts_deployable(bounds, c)]
    ph, pv = vm.cell_to_hv(*points[0])
    closest = min(max(abs(vm.cell_to_hv(*c)[0] - ph),
                      abs(vm.cell_to_hv(*c)[1] - pv)) for c in points[1:])
    gaps = nearest_neighbour_gaps(points[1:])
    print("map       :", args.src)
    print("starts    : %d (%d computers), player %s" % (len(points), count, points[0]))
    print("spacing   : closest computer %d cells, computers %d-%d apart (Chebyshev)"
          % (closest, gaps[0], gaps[-1]))
    print("deployable: %d of %d starts keep a 4x4 yard in the playfield"
          % (len(points) - len(undeployable), len(points)))

    orders = {"map": list(range(len(points)))}
    if args.setups:
        starts, teams_from_file = read_setups(args.setups)
        if starts:
            order = [0]
            for seat in range(1, count + 1):
                order.append(starts.get(seat, seat))
            if any(index >= len(points) for index in order):
                raise SystemExit("%s names a start the map does not have"
                                 % args.setups)
            orders["setups"] = order

    wanted = [int(part) for part in args.teams.split(",") if part.strip()]
    if args.placement:
        failed = False
        for name, order in orders.items():
            shuffled = [points[index] for index in order]
            for team_count in wanted:
                failed |= not _placement_report(
                    shuffled, _seat_teams(count, team_count),
                    "%s / %d teams" % (name, team_count))
        if args.simulate_auto:
            # The default when nobody touched the Start column: the engine's
            # own random-first + farthest-sum assignment.  Replayed here to
            # show, with numbers, that it cannot cluster a team.
            auto = [0] + [1 + index for index in _auto_seat_order(points[1:])]
            shuffled = [points[index] for index in auto]
            scattered = False
            for team_count in wanted:
                scattered |= not _placement_report(
                    shuffled, _seat_teams(count, team_count),
                    "engine Auto / %d teams" % team_count)
            print("  %s" % ("engine Auto splits the teams, as expected: an "
                            "explicit start (or Team Starts) is required"
                            if scattered else
                            "engine Auto happened to cluster them; do not rely on it"))
        if failed:
            raise SystemExit("placement audit failed: a team is split or the "
                             "teams are not evenly sized")
        print("ok: every team holds one clump and the teams are evenly sized "
              "(the ally/enemy margin is printed as a diagnostic; seam seats on "
              "a dense ring are equidistant by construction)")
        return
    failed = False
    for name, order in orders.items():
        shuffled = [points[index] for index in order]
        splits = {0: [None] + [None] * count}   # free for all: nobody is allied
        labels = {0: "FFA"}
        if name == "setups":
            # The file names the teams itself, so replaying it once is enough.
            splits[1] = [None if index == 0 else teams_from_file.get(index)
                         for index in range(count + 1)]
            labels[1] = "from file"
        else:
            for team in wanted:
                splits[team] = _seat_teams(count, team)
                labels[team] = "%d teams" % team
        parts, tightest = [], None
        for team in sorted(splits):
            seats = vm.nearest_enemy_seats(shuffled, splits[team])
            for index in range(1, count + 1):
                margin = _nearest_enemy_margin(shuffled, splits[team], index)
                if margin is not None and (tightest is None or margin < tightest):
                    tightest = margin
            parts.append("%s %d" % (labels[team], len(seats)))
            if seats:
                failed = True
                print("  %-7s %-9s picks the player: %d seats %s"
                      % (name, labels[team], len(seats), seats[:12]))
        print("  order=%-7s %s  (tightest margin %.1f cells)"
              % (name, " | ".join(parts), tightest if tightest is not None else 0.0))
    if failed:
        raise SystemExit("audit failed: a computer picks the player as its "
                         "nearest enemy")
    print("ok: no computer's nearest enemy is the player")
    print("note: this is enemy selection, not when a house starts creating "
          "teams (TeamDelays + 175 * house index gates that; see "
          "AIMassTeamPhase in the mod rules)")


def main():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ice = sub.add_parser("ice", help="build the Ice Lake spectator maps")
    ice.add_argument("--src", required=True, help="original 1v7 map")
    ice.add_argument("--out", required=True, help="output folder")
    ice.add_argument("--no-ore", action="store_true", help="skip the no-ore variant")
    ice.add_argument("--no-hunt", action="store_true",
                     help="omit the periodic All-to-Hunt (AIHunt) triggers")
    ice.set_defaults(func=cmd_ice)

    ice120 = sub.add_parser(
        "ice120", help="120-slot Ice Lake: player keeps the upper-right, "
                       "the computers fill the lower-left; terrain untouched")
    ice120.add_argument("--src", required=True,
                        help="the 1v7 no-ore map (left untouched)")
    ice120.add_argument("--out", required=True, help="output .yrm")
    ice120.add_argument("--players", type=int, default=120)
    ice120.add_argument("--ai", type=int, default=119, help="computer slots")
    ice120.add_argument("--spacing", type=int, default=0,
                        help="minimum cells between computer starts (0 = pack "
                             "as evenly as the ground allows)")
    ice120.add_argument("--name", default="Super AI Ice Lake 120 No Ore",
                        help="map display name")
    ice120.add_argument("--no-hunt", action="store_true",
                        help="omit the periodic All-to-Hunt (AIHunt) triggers")
    ice120.add_argument("--verbose", action="store_true")
    ice120.set_defaults(func=cmd_ice120)

    flat = sub.add_parser("flat", help="build a flat spectator map")
    flat.add_argument("--src", required=True, help="raw generated map")
    flat.add_argument("--out", required=True, help="output .yrm")
    flat.add_argument("--name", required=True, help="map display name")
    flat.add_argument("--players", type=int, default=0,
                      help="start slots (default: read from [Waypoints])")
    flat.add_argument("--game-modes", default=GAME_MODES,
                      help="[Basic] GameMode= filter names (default: %s)" % GAME_MODES)
    flat.add_argument("--tile", type=int, default=418, help="terrain tile id (418 = flat land)")
    flat.add_argument("--sub", type=int, default=0, help="sub-tile index")
    flat.add_argument("--height", type=int, default=4, help="terrain level")
    flat.add_argument("--terrain-newline", choices=("lf", "crlf"), default="lf",
                      help="line ending inside [IsoMapPack5] (cosmetic only)")
    flat.add_argument("--map-encoding", choices=vm.TERRAIN_STYLES, default="fa2",
                      help="[IsoMapPack5] writer: fa2 = FinalAlert 2 layout "
                           "(default, FA2 can open it); legacy = old 120-char layout")
    flat.add_argument("--triggers", choices=("full", "hunt"), default="full",
                      help="full = reveal + hunt (no Iron Curtain); hunt = All to Hunt only")
    flat.add_argument("--no-hunt", action="store_true",
                      help="omit the periodic All-to-Hunt (AIHunt) triggers")
    flat.add_argument("--iron-curtain", action="store_true",
                      help="legacy: also add the permanent Iron Curtain at waypoint 0")
    flat.add_argument("--move-player-corner", action="store_true",
                      help="move waypoint 0 below the playfield (spectator slot)")
    flat.add_argument("--player-inside", type=int, metavar="N", default=0,
                      help="put waypoint 0 on the bottom-left cell where a 4x4 yard "
                           "fits, N cells clear of the playfield edge")
    flat.add_argument("--corner-gap", type=int, default=3,
                      help="cells between playfield bottom and the player start")
    flat.add_argument("--player-center", action="store_true",
                      help="put waypoint 0 on the centre cell of the terrain")
    flat.add_argument("--spread", type=int, default=0, metavar="N",
                      help="spread N computer starts evenly over the whole terrain "
                           "with farthest-point sampling (implies a rebuilt [Header])")
    flat.add_argument("--player-clearance", type=int, default=PLAYER_CLEARANCE,
                      metavar="N",
                      help="cells no computer start may sit within, measured "
                           "Chebyshev from the player (default %d)" % PLAYER_CLEARANCE)
    flat.add_argument("--seat-order", choices=("raster", "sample", "sectors"),
                      default="raster",
                      help="raster = start numbers sorted by (v, h), so a team of "
                           "consecutive seats is a screen band; sample = the "
                           "sampler's own order, so consecutive seats start far "
                           "apart; sectors = sort by the angle around the player, "
                           "so consecutive seats cover one wedge of the ring (what "
                           "the lobby's consecutive-seat teams need). Default raster")
    flat.add_argument("--seat-rotate", default="auto",
                      help="with --seat-order sectors: cyclic shift of the angular "
                           "order, so the sparse stretch is not owned by one team. "
                           "'auto' searches for the tightest per-team spacing, a "
                           "number pins it, 0 disables")
    flat.set_defaults(func=cmd_flat)

    retrigger = sub.add_parser("retrigger", help="replace a map's trigger block")
    retrigger.add_argument("--src", required=True)
    retrigger.add_argument("--out", required=True)
    retrigger.add_argument("--players", type=int, default=0,
                           help="start slots (default: read from [Waypoints])")
    retrigger.add_argument("--triggers", choices=("full", "hunt"), default="full",
                           help="full = reveal + hunt (no Iron Curtain); hunt = All to Hunt only")
    retrigger.add_argument("--no-hunt", action="store_true",
                           help="omit the periodic All-to-Hunt (AIHunt) triggers")
    retrigger.add_argument("--iron-curtain", action="store_true",
                           help="legacy: also add the permanent Iron Curtain at waypoint 0")
    retrigger.set_defaults(func=cmd_retrigger)

    addtrigger = sub.add_parser(
        "addtrigger",
        help="append one trigger to an existing block: one row per section, "
             "every existing byte kept")
    addtrigger.add_argument("--src", default="",
                            help="map to read (required unless --selftest)")
    addtrigger.add_argument("--out", default="",
                            help="output .yrm (must differ from --src; optional "
                                 "with --dry-run)")
    addtrigger.add_argument("--name", default="",
                            help="trigger/tag name; must be unique in the map "
                                 "(required unless --selftest)")
    addtrigger.add_argument("--event", default="13:1",
                            help="EVENT as KIND or KIND:SECONDS (default 13:1, "
                                 "timer in seconds; the engine multiplies by 15)")
    addtrigger.add_argument("--action", action="append", default=[],
                            metavar="ROW",
                            help='action row "<count>,<KIND,P1..P6,WAYPOINT>...", '
                                 'e.g. "1,16,0,0,0,0,0,0,A"; repeat for more '
                                 'actions (merged into one row)')
    addtrigger.add_argument("--repeat", type=int, default=0,
                            help="tag repeat: 0 = once (default), 2 = repeatable")
    addtrigger.add_argument("--house", default="<none>",
                            help="trigger owner (default <none> = logic tag)")
    addtrigger.add_argument("--id", default="",
                            help="override the allocated hex trigger id")
    addtrigger.add_argument("--tag", default="",
                            help="override the tag key (default: id + 1)")
    addtrigger.add_argument("--dry-run", action="store_true",
                            help="print the four rows and the allocated id/tag")
    addtrigger.add_argument("--selftest", action="store_true",
                            help="run the synthetic append_trigger selftest and exit")
    addtrigger.add_argument("--verbose", action="store_true")
    addtrigger.set_defaults(func=cmd_addtrigger)

    nohunt = sub.add_parser(
        "nohunt", help="remove only the AIHunt triggers, keeping every other row "
                       "(the spectator anchor from add_spectator_anchor.py survives)")
    nohunt.add_argument("--src", required=True)
    nohunt.add_argument("--out", default="", help="output .yrm (default: rewrite --src)")
    nohunt.add_argument("--players", type=int, default=0,
                        help="start slots (default: read from [Waypoints])")
    nohunt.set_defaults(func=cmd_nohunt)

    uniform = sub.add_parser("uniform", help="rewrite terrain only")
    uniform.add_argument("--src", required=True)
    uniform.add_argument("--out", required=True)
    uniform.add_argument("--tile", type=int, default=418)
    uniform.add_argument("--sub", type=int, default=0)
    uniform.add_argument("--height", type=int, default=4)
    uniform.add_argument("--terrain-newline", choices=("lf", "crlf"), default="lf")
    uniform.add_argument("--map-encoding", choices=vm.TERRAIN_STYLES, default="fa2",
                         help="[IsoMapPack5] writer: fa2 (default) or legacy")
    uniform.set_defaults(func=cmd_uniform)

    audit = sub.add_parser(
        "audit",
        help="refuse a start layout in which a computer's nearest enemy is the player")
    audit.add_argument("--src", required=True, help="map to read")
    audit.add_argument("--setups", default="",
                       help="SkirmishSetups.ini to replay the real seat->start and "
                            "seat->team mapping (default: the map's own order only)")
    audit.add_argument("--ai", type=int, default=0,
                       help="computer seats in play (default: every start but the player's)")
    audit.add_argument("--teams", default="2,3,4",
                       help="team counts to replay, comma separated (FFA is always checked)")
    audit.add_argument("--placement", action="store_true",
                       help="report per-team clustering instead of enemies: one "
                            "clump per team and every seat closer to an ally than "
                            "to an enemy")
    audit.add_argument("--simulate-auto", action="store_true",
                       help="with --placement, also replay the engine's default "
                            "random-first + farthest-sum Start assignment")
    audit.set_defaults(func=cmd_audit)

    modes = sub.add_parser(
        "modes", help="assert every map in a folder carries the six GameMode filters")
    modes.add_argument("--dir", default="maps", help="folder holding the .yrm maps")
    modes.set_defaults(func=cmd_modes)

    info = sub.add_parser("info", help="describe a map")
    info.add_argument("--src", required=True)
    info.set_defaults(func=cmd_info)

    args = parser.parse_args()
    try:
        args.func(args)
    except OSError as exc:
        # A path is user input, not a crash: classify the common OSErrors, print
        # the resolved absolute path and how relative paths were resolved, and
        # exit 2 without a traceback.  Windows reports opening a directory as
        # PermissionError, so isdir() is checked first to say "it is a folder".
        filename = getattr(exc, "filename", None)
        shown = os.path.abspath(filename) if filename else str(exc)
        if (filename and os.path.isdir(filename)) or isinstance(exc, IsADirectoryError):
            reason = "该路径是目录，不是文件"
        elif isinstance(exc, NotADirectoryError):
            reason = "路径中的某一级不是目录"
        elif isinstance(exc, FileNotFoundError):
            reason = "文件不存在（或输出目录不存在）"
        elif isinstance(exc, PermissionError):
            reason = "没有读/写权限"
        else:
            reason = "I/O 错误：%s" % exc
        print("错误：%s：%s" % (reason, shown), file=sys.stderr)
        print("提示：相对路径按当前目录解析（cwd: %s）" % os.getcwd(),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
