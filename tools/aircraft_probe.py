# -*- coding: utf-8 -*-
"""Headless aircraft observation for the Mass Skirmish map pack.

VERA20k's production loader can be driven from the command line by
``--tactical-capture map-observe-v1`` (the engine's own GPU-free capture).  The
map-observation profile names which Houses and unit types to sample every
committed simulation frame, so an AI's aircraft can be followed without a
window: docked/limbo, takeoff, mission, target, ammo and return.

This script only *uses* that channel.  It never edits the engine, the game or
the mod; it writes a profile, runs ``vera20k.exe`` with the mod loaded and turns
``capture.json`` into a small timeline/summary under ``logs/aircraft-probe``.

    python tools/aircraft_probe.py run --name base --map "maps/SuperAI-IceLake-1v7-NoOre.yrm"
    python tools/aircraft_probe.py summary logs/aircraft-probe/base

``run`` builds ``<run>/profile.json`` (outside the capture output, which the
engine creates itself), invokes the binary and prints the run directory.
``summary`` reads ``<run>/output/capture.json`` and prints per-aircraft sorties.

Why an external runner instead of the checkout's ``tools.map_observation``: that
wrapper validates a sealed run and passes neither ``--mod`` nor the mod's
``Mods/<folder>`` lookup, and this repository must not gain engine code just to
observe a mod.  The binary's own ``--mod`` flag does the same job.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: 本机路径不进仓库：默认从环境变量取，缺了就必须由 --game-dir / --contract 显式给。
DEFAULT_GAME_DIR = os.environ.get("VERA20K_DIR", "")
DEFAULT_CONTRACT = os.environ.get("VERA20K_CONTRACT", "")
DEFAULT_MAP = os.path.join(ROOT, "maps", "SuperAI-IceLake-1v7-NoOre.yrm")

#: Aircraft worth watching on the mass-skirmish maps.  ``ORCA``/``BEAG`` are the
#: airport-bound pair (Ammo=1, AirportBound=yes); ``ZEP``/``JUMPJET`` are the
#: non-airport air teams (8 and 10 members) and are what a mis-sized team looks
#: like when the airport pair never forms.
DEFAULT_TYPES = "ORCA,BEAG,ZEP,JUMPJET"

#: The deploy unit of each country group; the observer's deployed yard is what
#: the AI's decap script (``46`` attack ``GACNST``/``NACNST``/``YACNST``) can
#: find.  Without one the AI has no buildable target and every attack action
#: finishes without a shot, which is not the game the user sees.
MCV_BY_COUNTRY = {0: "AMCV", 1: "AMCV", 2: "AMCV", 3: "AMCV", 4: "AMCV",
                  5: "SMCV", 6: "SMCV", 7: "SMCV", 8: "SMCV",
                  9: "PCV", 10: "SMCV", 11: "SMCV", 12: "SMCV", 13: "SMCV"}

#: ``AiDifficulty`` serializes as these names (skirmish_launch.rs).
DIFFICULTIES = {"hard": "Hard", "normal": "Normal", "easy": "Easy"}

#: Country registry order in retail ``rulesmd.ini``: 0 Americans, 1 Alliance
#: (Korea), 8 Russians.  An Allied country can build ``GAAIRC``; Korea also owns
#: the ``BEAG`` team, so it exercises both airport teams.
DEFAULT_COUNTRY = 0


def _fail(message: str) -> "int":
    print("FAIL %s" % message)
    return 1


def build_profile(args) -> dict:
    """The launch block mirrors the engine's own example profiles."""
    map_path = os.path.abspath(args.map)
    difficulty = DIFFICULTIES[args.difficulty]
    ai_count = args.ai
    ai_slots = [
        {"slot_index": slot, "valid": 0 < slot <= ai_count}
        for slot in range(max(8, ai_count + 1))
    ]
    opponents = [
        {
            "country": args.country,
            "country_random": False,
            "color_index": 1 + index,
            "color_random": False,
            "start_position": {"Position": index + 1},
            "team": "None",
            "difficulty": difficulty,
            "raw_slot_index": index + 1,
        }
        for index in range(ai_count)
    ]
    launch = {
        "mode": {
            "class": "Battle",
            "id": 1,
            "ui_name_key": "GUI:Battle",
            "tooltip_key": "STT:ModeBattle",
            "override_file": "MPBattleMD.ini",
            "map_filter": "standard",
            "random_maps_allowed": True,
            "allies_allowed": True,
            "must_ally": False,
        },
        "selected_map_file": map_path,
        "humans": [
            {
                "raw_slot_index": 0,
                "name": "VERA-OBSERVER",
                "slot": {
                    "country": args.country,
                    "country_random": False,
                    "color_index": 0,
                    "color_random": False,
                    "start_position": {"Position": 0},
                    "team": "None",
                },
                "role": {"Player": {"group": 0}},
            }
        ],
        "local_player_index": 0,
        "ai_player_count": ai_count,
        "opponents": opponents,
        "pre_fill_house_roster": {
            "human_nodes": [{"priority": 0, "source_order": 0, "observer": False}],
            "ai_slots": ai_slots,
            "fixed_tail": ["Neutral", "Special"],
        },
        "options": {
            "starting_credits": args.credits,
            "unit_count": 0,
            "tech_level": 10,
            "game_speed": 1,
            "default_ai_difficulty": 0,
            "short_game": False,
            "bases": True,
            "bridges_destroyable": True,
            "super_weapons": True,
            "build_off_ally": True,
            "crates": False,
            "mcv_redeploy": True,
            "fog_of_war": False,
            "shroud": False,
            "tiberium_grows": False,
            "multi_engineer": False,
            "harvester_truce": False,
            "ally_change_allowed": True,
        },
    }
    commands = []
    if args.observer_mcv:
        commands.append(
            {
                "issue_after_step": 0,
                "owner": "VERA-OBSERVER",
                "payload": {
                    "DeployMcv": {
                        "entity_id": {
                            "type_id": MCV_BY_COUNTRY.get(args.country, "AMCV"),
                            "owner": "VERA-OBSERVER",
                        }
                    }
                },
            }
        )
    profile = {
        "schema_version": "vera20k.map-observation-profile.v3",
        "launch": launch,
        "seed": args.seed,
        "input_delay_ticks": args.input_delay,
        "ticks": args.ticks,
        "width": 800,
        "height": 600,
        "timeout_seconds": args.timeout,
        "observe_owners": [name.strip() for name in args.observe.split(",") if name.strip()],
        "observe_types": [t.strip().upper() for t in args.types.split(",") if t.strip()],
        "observe_bombs": bool([name for name in args.observe.split(",") if name.strip()]),
        "camera_cell": [60, 36],
        "cursor_position": [720, 556],
    }
    if commands:
        profile["commands"] = commands
    return profile


def config_input_delay(game_dir: str) -> int:
    """The capture refuses a profile whose input delay differs from the game's."""
    path = os.path.join(game_dir, "config.toml")
    try:
        import tomllib
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
        return int(data.get("gameplay", {}).get("input_delay_ticks", 15))
    except (OSError, ValueError, ImportError):
        return 15


def mod_start_record(game_dir: str):
    """``mod-start.txt`` while it exists (the engine's crashed-start marker).

    A start with a mod writes this record and removes it at a clean exit.  A
    crash leaves it behind, and the next ordinary start then plays *without that
    mod once* (``app/mods.rs``: "did not finish its last start; playing without
    it once").  A capture never holds the record, but a record already left by a
    crashed match still makes the player's next run look like the retail game.
    """
    path = os.path.join(game_dir, "mod-start.txt")
    return path if os.path.isfile(path) else None


def cmd_run(args) -> int:
    if not args.input_delay:
        args.input_delay = config_input_delay(args.game_dir)
    stale = mod_start_record(args.game_dir)
    if stale:
        print("WARN  %s exists: the previous start did not finish, so the next"
              " ordinary launch plays WITHOUT %s once (and clears the record)."
              " Delete it or launch once before judging the AI." % (stale, args.mod))
    run_dir = os.path.abspath(args.out)
    if os.path.exists(run_dir):
        return _fail("%s already exists; pick a new --name/--out" % run_dir)
    os.makedirs(os.path.dirname(run_dir), exist_ok=True)
    profile = build_profile(args)
    profile_path = run_dir + ".profile.json"
    with open(profile_path, "w", encoding="utf-8") as handle:
        json.dump(profile, handle, ensure_ascii=False, indent=2)
    executable = os.path.abspath(args.executable or os.path.join(args.game_dir, "vera20k.exe"))
    contract = os.path.abspath(args.contract)
    if not os.path.isfile(executable):
        return _fail("no executable at %s" % executable)
    if not os.path.isfile(contract):
        return _fail("no contract at %s" % contract)
    command = [executable]
    if args.mod:
        command += ["--mod", args.mod]
    command += [
        "--tactical-capture", "map-observe-v1",
        "--profile", profile_path,
        "--contract", contract,
        "--output", run_dir,
    ]
    print("map      %s" % args.map)
    print("profile  %s" % profile_path)
    print("output   %s" % run_dir)
    print("command  %s" % " ".join(command))
    env = dict(os.environ)
    env.pop("RA2_DIR", None)
    result = subprocess.run(command, cwd=os.path.abspath(args.game_dir), env=env)
    if result.returncode != 0:
        return _fail("vera20k.exe exit %d (see %s)" % (result.returncode, run_dir))
    capture = os.path.join(run_dir, "capture.json")
    if not os.path.isfile(capture):
        return _fail("capture.json missing under %s" % run_dir)
    if not stale and mod_start_record(args.game_dir):
        print("WARN  this capture left mod-start.txt; the next ordinary launch"
              " plays without %s once (the engine clears it then)." % args.mod)
    print("OK       %s" % capture)
    return 0


# --------------------------------------------------------------------------
# capture parsing


def _cell(entity: dict):
    coord = entity.get("physical_leptons") or [0, 0, 0]
    return coord[0] // 256, coord[1] // 256, coord[2]


def _mission(entity: dict) -> int:
    return (entity.get("mission") or {}).get("effective", -1)


def _ammo(entity: dict):
    foot = entity.get("foot") or {}
    return foot.get("ammo_2fc")


def collect(frames):
    """Reduce frame rows to per-actor change events.

    Frames are whole-simulation rows; only observed actors appear in them, so a
    type filter keeps the transcript small.  A change is recorded when the
    interesting tuple (limbo/airborne cell, mission, ammo, target) differs from
    the previous frame.
    """
    actors: dict[int, dict] = {}
    for frame in frames:
        step = frame.get("completed_steps", frame.get("step"))
        for missing in frame.get("missing_actor_ids") or []:
            entry = actors.get(missing)
            if entry is not None and "missing_at" not in entry:
                entry["missing_at"] = step
        for entity in frame.get("actors") or []:
            stable = entity.get("stable_id")
            if stable is None:
                continue
            cell = _cell(entity)
            state = {
                "step": step,
                "limbo": entity.get("in_limbo"),
                "airborne": cell[2] > 0,
                "cell": [cell[0], cell[1]],
                "z": cell[2],
                "mission": _mission(entity),
                "ammo": _ammo(entity),
                "target": entity.get("target"),
                "health": entity.get("health"),
                "active": entity.get("active"),
            }
            entry = actors.setdefault(
                stable,
                {
                    "id": stable,
                    "type": entity.get("type_id"),
                    "category": entity.get("category"),
                    "owner": entity.get("owner"),
                    "events": [],
                    "first": step,
                    "last": step,
                },
            )
            key = ("mission", "ammo", "target", "limbo", "airborne")
            previous = entry.get("_key")
            entry["last"] = step
            if previous != tuple(state[k] for k in key):
                state["changed"] = [k for k in key
                                    if previous is None or previous[key.index(k)] != state[k]]
                entry["_key"] = tuple(state[k] for k in key)
                entry["events"].append(state)
    for entry in actors.values():
        entry.pop("_key", None)
    return actors


def cmd_summary(args) -> int:
    run_dir = os.path.abspath(args.run)
    capture_path = os.path.join(run_dir, "capture.json")
    if not os.path.isfile(capture_path):
        capture_path = os.path.join(run_dir, "output", "capture.json")
    if not os.path.isfile(capture_path):
        return _fail("no capture.json under %s" % run_dir)
    with open(capture_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    status = manifest.get("status")
    print("status   %s" % status)
    if status != "COMPLETE":
        failure = manifest.get("failure") or {}
        print("failure  %s: %s" % (failure.get("stage"), failure.get("message")))
        return 1
    evidence = manifest.get("observations")
    if not evidence:
        evidence = (manifest.get("evidence") or {}).get("observations") or {}
    observations = evidence or {}
    frames = observations.get("frames") or []
    print("frames   %d (types: %s, owners: %s)"
          % (len(frames), ",".join(observations.get("type_filter") or []),
             ",".join(observations.get("owners") or [])))
    actors = collect(frames)
    print("actors   %d" % len(actors))

    timeline_path = os.path.join(run_dir, "timeline.csv")
    with open(timeline_path, "w", encoding="utf-8", newline="") as handle:
        handle.write("stable_id,type,owner,step,limbo,airborne,cell_x,cell_y,z,"
                     "mission,ammo,target,health,changed\n")
        for stable in sorted(actors):
            entry = actors[stable]
            for event in entry["events"]:
                handle.write("%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" % (
                    stable, entry["type"], entry["owner"], event["step"],
                    event["limbo"], event["airborne"], event["cell"][0],
                    event["cell"][1], event["z"], event["mission"], event["ammo"],
                    event["target"], event["health"], "|".join(event["changed"])))

    lines = ["actors=%d frames=%d" % (len(actors), len(frames))]
    for stable in sorted(actors, key=lambda n: (actors[n]["type"] or "", n)):
        entry = actors[stable]
        if entry.get("category") != "Aircraft":
            changes = sum(1 for event in entry["events"]
                          if "mission" in event.get("changed", ()))
            lines.append("%-8s %-10s id=%-6s (%s) rows=%d mission_changes=%d"
                         % (entry["type"], entry["owner"], stable,
                            entry.get("category"), len(entry["events"]), changes))
            continue
        sorties = []
        takeoff = None
        fired = False
        max_mission = None
        lost = entry.get("missing_at")
        for event in entry["events"]:
            if takeoff is None and not event["limbo"]:
                takeoff = event["step"]
                fired = False
                max_mission = event["mission"]
            elif takeoff is not None:
                max_mission = max(max_mission or 0, event["mission"] or 0)
                if event["ammo"] == 0:
                    fired = True
                if event["limbo"]:
                    sorties.append((takeoff, event["step"], fired, max_mission, "dock"))
                    takeoff = None
        if takeoff is not None:
            if lost is not None and lost > takeoff:
                sorties.append((takeoff, lost, fired, max_mission, "KIA"))
            else:
                sorties.append((takeoff, entry["last"], fired, max_mission, "air"))
        mission_events = [e["step"] for e in entry["events"] if "mission" in e["changed"]]
        lines.append(
            "%-4s %-8s id=%-6s sorties=%d %s mission_changes=%d%s"
            % (entry["type"], entry["owner"], stable, len(sorties),
               " ".join("%d->%d%s%s %s" % (start, end, " FIRED" if fired else "",
                                           " m=%s" % mission, end_kind)
                        for start, end, fired, mission, end_kind in sorties),
               len(mission_events),
               " destroyed@%s" % lost if lost is not None else ""))
    summary = "\n".join(lines)
    with open(os.path.join(run_dir, "summary.txt"), "w", encoding="utf-8") as handle:
        handle.write(summary + "\n")
    print(summary)
    return 0


# --------------------------------------------------------------------------
# map variants


def strip_hunt(text: str) -> tuple[str, int]:
    """Drop the AIHunt trigger block (All to Hunt) from a map INI.

    Only the ``[Triggers]/[Events]/[Actions]/[Tags]`` rows whose trigger id is
    an AIHunt one are removed; the spectator RevealAll/IronCurtain rows stay.
    """
    sections = {}
    order = []
    current = None
    for line in text.splitlines(keepends=True):
        match = re.match(r"^\[([^\]]+)\]\s*$", line.strip())
        if match:
            current = match.group(1)
            order.append(current)
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    hunt_ids = {
        line.split("=", 1)[0].strip()
        for line in sections.get("Triggers", [])
        if "=" in line and "AIHunt" in line.split("=", 1)[1]
    }
    removed = 0
    for name in ("Triggers", "Events", "Actions", "Tags"):
        kept = []
        for line in sections.get(name, []):
            key = line.split("=", 1)[0].strip() if "=" in line else ""
            if key in hunt_ids or any(hunt in line for hunt in hunt_ids):
                removed += 1
                continue
            kept.append(line)
        sections[name] = kept
    out = []
    for name in order:
        out.append("[%s]\n" % name)
        out.extend(sections[name])
    return "".join(out), removed


def cmd_make_variant(args) -> int:
    source = os.path.abspath(args.map)
    target = os.path.abspath(args.out)
    with open(source, "rb") as handle:
        text = handle.read().decode("latin-1")
    if args.hunt_timer is None:
        stripped, removed = strip_hunt(text)
        if not removed:
            return _fail("no AIHunt rows found in %s" % source)
        with open(target, "wb") as handle:
            handle.write(stripped.encode("latin-1"))
        print("wrote %s (%d AIHunt rows removed)" % (target, removed))
        return 0
    # Keep the All-to-Hunt rows but retime them, so one capture can reach the
    # sweep instead of waiting the pack's 300 s interval.
    text = retime_hunt(text, args.hunt_timer)
    with open(target, "wb") as handle:
        handle.write(text.encode("latin-1"))
    print("wrote %s (AIHunt timers set to %ds)" % (target, args.hunt_timer))
    return 0


def retime_hunt(text: str, timer_seconds: int) -> str:
    """Rewrite every AIHunt [Events] timer to ``timer_seconds``."""
    lines = text.splitlines(keepends=True)
    hunt_ids = set()
    section = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        if section != "Triggers" or "=" not in stripped:
            continue
        key, body = stripped.split("=", 1)
        if "AIHunt" in body:
            hunt_ids.add(key.strip())
    for index, line in enumerate(lines):
        stripped = line.strip()
        if "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if key not in hunt_ids:
            continue
        fields = stripped.split("=", 1)[1].split(",")
        if len(fields) >= 4:
            fields[3] = str(max(1, timer_seconds))
            lines[index] = "%s=%s\r\n" % (key, ",".join(fields))
    return "".join(lines)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="capture one headless observation")
    run.add_argument("--out", required=True, help="run directory (must not exist)")
    run.add_argument("--map", default=DEFAULT_MAP)
    run.add_argument("--game-dir", default=DEFAULT_GAME_DIR)
    run.add_argument("--executable", default=None,
                     help="vera20k binary (default: <game-dir>/vera20k.exe)")
    run.add_argument("--contract", default=DEFAULT_CONTRACT)
    run.add_argument("--mod", default="MassSkirmish")
    run.add_argument("--ai", type=int, default=1)
    run.add_argument("--observe", default="Computer1",
                     help="comma-separated House names to sample (default Computer1)")
    run.add_argument("--country", type=int, default=DEFAULT_COUNTRY)
    run.add_argument("--difficulty", choices=sorted(DIFFICULTIES), default="hard")
    run.add_argument("--credits", type=int, default=10000)
    run.add_argument("--seed", type=int, default=305419896)
    run.add_argument("--input-delay", type=int, default=0,
                     help="profile input delay; 0 reads the game config's [gameplay] input_delay_ticks")
    run.add_argument("--ticks", type=int, default=6000)
    run.add_argument("--timeout", type=int, default=900,
                     help="child timeout in seconds (engine accepts 1..900)")
    run.add_argument("--types", default=DEFAULT_TYPES)
    run.add_argument("--observer-mcv", dest="observer_mcv", action="store_true",
                     default=True,
                     help="deploy the observer's MCV so the AI has a real yard target")
    run.add_argument("--no-observer-mcv", dest="observer_mcv", action="store_false")
    run.set_defaults(func=cmd_run)

    summary = sub.add_parser("summary", help="reduce capture.json to a timeline")
    summary.add_argument("run")
    summary.set_defaults(func=cmd_summary)

    variant = sub.add_parser("map-variant",
                             help="write a copy without AIHunt rows, or with retimed ones")
    variant.add_argument("--map", default=DEFAULT_MAP)
    variant.add_argument("--out", required=True)
    variant.add_argument("--hunt-timer", type=int, default=None,
                         help="keep AIHunt and set its timer to this many seconds")
    variant.set_defaults(func=cmd_make_variant)

    args = parser.parse_args()
    if args.command == "run":
        if not args.game_dir:
            parser.error("run needs --game-dir (or set VERA20K_DIR)")
        if not args.contract:
            parser.error("run needs --contract (or set VERA20K_CONTRACT)")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
