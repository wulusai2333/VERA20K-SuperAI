# -*- coding: utf-8 -*-
"""Aimd transforms for the Mass Skirmish prototype.

This module is deliberately independent of ``build_mod.py``: the new branch
starts from the retail ``aimd.ini`` and only applies the transforms below.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from collections import OrderedDict

HEADER_RE = re.compile(r"^\[([^\]]+)\]\s*(?:;.*)?$")
UNIT_LINE_RE = re.compile(r"^(\d+)\s*=\s*(\d+)\s*,\s*([^,\s;]+)")
TRIGGER_ID_RE = re.compile(r"^([^=\s]+)\s*=")

#: The only mixed TaskForce allowed to remain: a Blackhawk transport plus its
#: passengers.  Splitting it would remove the transport semantics.
TRANSPORT_TF = "0617909C-G"
TRANSPORT_TEAMS = {"0AD4D7BC-G", "06178A4C-G", "08DA125C-G", "0A6E513C-G"}

#: 46 = attack enemy building, high word 2 = nearest target.
#: The low word is the *dense* [BuildingTypes] position.  Mass Skirmish's list
#: gives GACNST=2, NACNST=25, YACNST=300 (0-based positions after dedupe, not
#: INI numbers).
DECAP_ACTIONS = (
    ("53", "0"),
    ("46", "131074"),  # 0x20000 | GACNST 2
    ("46", "131097"),  # 0x20000 | NACNST 25
    ("46", "131372"),  # 0x20000 | YACNST 300
    ("0", "6"),
    ("0", "2"),
    ("0", "1"),
    ("0", "5"),
    ("49", "0"),
)
DECAP_SCRIPT = "ZAIATK-CY"
DECAP_NAME = "Mass Skirmish Decap"
AIR_CY_SCRIPT = "ZAI-AIR-CY"
AIR_KEY_SCRIPT = "ZAI-AIR-KEY"
AIR_PWR_SCRIPT = "ZAI-AIR-PWR"

#: Retail national signature triggers: (id, owner, side, difficulty bits, weight).
NATION_TRIGGERS = (
    ("0CE44D0C-G", "British", "1", "100", 500.0),
    ("0CA5945C-G", "British", "1", "010", 500.0),
    ("0CAD2C3C-G", "British", "1", "001", 500.0),
    ("0D535EDC-G", "Germans", "1", "111", 500.0),
    # Korea's only airport aircraft is the Black Eagle, so this trigger turns
    # into a real 4-plane team (100.000000 across the board) instead of a
    # 1500-weight placeholder that never fields anything.
    ("0C8C645C-G", "Alliance", "1", "111", 100.0),
    ("0C96F5AC-G", "Confederation", "2", "011", 500.0),
    ("0C96F45C-G", "Confederation", "2", "011", 500.0),
    ("0CB2CEDC-G", "Arabs", "2", "111", 500.0),
    ("0C91D45C-G", "Africans", "2", "011", 500.0),
    ("0CB29EDC-G", "Russians", "2", "011", 500.0),
)

ALWAYS_MASK = "0000000003000000" + "0" * 48
ALWAYS_WEIGHTS = ("40.000000", "40.000000", "40.000000")
ALWAYS_SPEC = (
    ("ZAIALW01-G", "ZAI Always Attack - Allied", "0CA0486C-G", "1"),
    ("ZAIALW02-G", "ZAI Always Attack - Soviet", "09B58D0C-G", "2"),
    ("ZAIALW03-G", "ZAI Always Attack - Yuri", "08B9108C-G", "3"),
    ("ZAIALW04-G", "ZAI Always Attack II - Allied", "0CA0486C-G", "1"),
    ("ZAIALW05-G", "ZAI Always Attack II - Soviet", "09B58D0C-G", "2"),
    ("ZAIALW06-G", "ZAI Always Attack II - Yuri", "08B9108C-G", "3"),
)

COUNTER_SPEC = (
    ("ZAICNT01-G", "ZAI Counter Air - Allied", "0CA0486C-G", "1", "ORCA"),
    ("ZAICNT02-G", "ZAI Counter Armor - Allied", "0CA0486C-G", "1", "APOC"),
    ("ZAICNT03-G", "ZAI Counter Air - Soviet", "09B58D0C-G", "2", "ORCA"),
    ("ZAICNT04-G", "ZAI Counter Armor - Soviet", "09B58D0C-G", "2", "APOC"),
    ("ZAICNT05-G", "ZAI Counter Air - Yuri", "08B9108C-G", "3", "ORCA"),
    ("ZAICNT06-G", "ZAI Counter Armor - Yuri", "08B9108C-G", "3", "APOC"),
)
COUNTER_MASK = "0600000003000000" + "0" * 48
COUNTER_WEIGHTS = ("100.000000", "20.000000", "120.000000")

#: Scripts that must keep their retail structure.
MCV_SCRIPT = "043F23CC-G"
SPY_UNITS = {"SPY", "SENGINEER", "ENGINEER"}
AIRPORT_AIRCRAFT = {"ORCA", "BEAG"}

#: Dead weight removed by ``prune_dead_weight`` (2026-11-28 cleanup review):
#: three parked Harrier variants plus the Support team that only fed them, the
#: parked Disc H1 and the Yuri BioReactor team whose TaskForce the AI cannot
#: field.  None of them has a unique capability that an enabled team lacks.
#: The Rocketeer/Anti-GC and the second C-Legion rows were retired by the
#: ladder rework: their 10- and 4-unit shapes are replaced by the 30-Rocketeer
#: function team and the 10-CLEG function team.
DEAD_TEAMS = (
    "0CACFEFC-G",  # Allied Harrier - H2 (4xORCA, Max 0)
    "09B50C8C-G",  # Allied Harrier - M1 (4xORCA, Max 0)
    "0CA7122C-G",  # Allied Harrier - E1 (4xORCA, Max 0)
    "0CB246CC-G",  # Allied Harrier Support (no trigger of its own)
    "05FC075C-G",  # Yuri Disc - H1 (Max 0, duplicate of the live Disc teams)
    "043F828C-G",  # Yuri BioReactors (Max 0, TaskForce never reaches the AI)
    "09B4E8BC-G",  # Allied Rocketeer - H1 (10xJUMPJET, replaced by the 30 team)
    "0D020EFC-G",  # Allied Anti-Grand Cannon (10xJUMPJET, same TaskForce)
    "0CE33A8C-G",  # Allied C-Legion vs Soviet Con (4xCLEG, duplicate)
)

#: AITriggers whose Team1 is a deleted team.  A trigger without its team can
#: never fire, so the whole row goes (only these three rows have that shape).
DEAD_TRIGGERS = (
    "0D0848BC-G", "0CAD2AEC-G", "0D084B5C-G",
    "0C8B81BC-G",  # Allied Rocketeers - H1
    "08A3EEDC-G",  # Allied Anti-Grand Cannon
    "0D62145C-G",  # Allied C-Legion vs Soviet Con
)

#: TaskForces left with no referencing team; ``ZAI-AIR-0ACDD81C-G`` is the air
#: half the split created for the dead V3ROCKET team.  ``0D082BEC-G`` (the
#: 10-Rocketeer formation) is orphaned once both of its teams are retired.
DEAD_TASKFORCES = ("0D2C7A1C-G", "0D0817DC-G", "ZAI-AIR-0ACDD81C-G", "0D082BEC-G")

#: Korea's four Black Eagles: the only airport aircraft Alliance can field, so
#: the nation trigger now carries the weight and difficulty of a real team.
KOREA_TEAM = "0CB1CDEC-G"
KOREA_TRIGGER = "0C8C645C-G"
KOREA_WEIGHT = 100.0

#: Existing teams retail never gave an AITrigger, so they could never form.
#: (team, trigger key, display name, condition type, condition object, weight,
#:  side, comparator donor)
#:
#: The comparator token (field 6) is a 256-bit little-endian mask: word 0 is
#: the amount and word 1 the operator (1 <=, 2 ==, 3 >=, 4 >).  Copying a
#: retail row with the same condition keeps the opaque 64-hex literal out of
#: this file; the fields below are overwritten afterwards.
RECLAIMED_TEAMS = (
    ("09B517BC-G", "ZAISP01", "ZAI Spy vs Soviet Tech",
     "0", "NATECH", 50.0, "1", "0D0803CC-G"),   # enemy owns >=1 tech building
    ("09B5330C-G", "ZAIPS01", "ZAI Psi-Corp",
     "4", "<none>", 40.0, "1", "0CE26CAC-G"),   # enemy money >= 0 (always)
    ("0CAC330C-G", "ZAINV01", "ZAI Naval Bombard",
     "1", "GAYARD", 50.0, "1", "0CDF8D8C-G"),   # house owns >=1 shipyard
    ("06BC521C-G", "ZAIDG01", "ZAI Guard Dog Power",
     "0", "SPY", 70.0, "2", "0A31295C-G"),      # enemy owns >=1 spy
    ("0CA48EFC-G", "ZAISA01", "ZAI Allied Small Armor",
     "1", "GAWEAP", 40.0, "1", "0CDF8D8C-G"),   # house owns >=1 war factory
    ("06BC7B5C-G", "ZAISS01", "ZAI Soviet Small Armor",
     "1", "NAWEAP", 30.0, "2", "0CDF8D8C-G"),
    ("08B93EFC-G", "ZAIYI01", "ZAI Yuri Infantry",
     "4", "<none>", 50.0, "3", "0CE26CAC-G"),
)

#: Teams retail ships without a trigger, wired to the TaskForces the ground
#: scaling already built (the names carry their post-scale unit counts).
#: (team, TaskForce, script, weight, side, trigger owner, clone base, key)
RECLAIMED_NEW_TEAMS = (
    ("ZAI-GEN-A-8MTNK", "0CE4D2AC-G", "ZAIATK-CY", 50.0, "1", "<all>",
     "0CA0486C-G", "ZAIGN01"),
    ("ZAI-GEN-A-16E1", "0D0819FC-G", "ZAIATK-CY", 40.0, "1", "<all>",
     "0CA0486C-G", "ZAIGN02"),
    ("ZAI-GEN-S-8SHK16E2", "0D0816CC-G", "ZAIATK-CY", 50.0, "2", "<all>",
     "09B58D0C-G", "ZAIGN03"),
    ("ZAI-GEN-S-8FLAKT8SHK", "0D0814DC-G", "ZAIATK-CY", 50.0, "2", "<all>",
     "09B58D0C-G", "ZAIGN04"),
    # Soviet engineers keep retail's own engineer/capture script; the
    # mass-skirmish attack script would waste them on a decap run.
    ("ZAI-GEN-S-2ENG", "0D082F1C-G", "0A88524C-G", 40.0, "2", "<all>",
     "09B58D0C-G", "ZAIGN05"),
    ("ZAI-GEN-I-2DESO", "0D08269C-G", "ZAIATK-CY", 40.0, "2", "Arabs",
     "09B58D0C-G", "ZAIGN06"),
)

#: Every reclaimed trigger is a fresh, always-eligible row at tech level 1.
RECLAIMED_TECH_LEVEL = "1"
RECLAIMED_DIFFICULTY = ("1", "1", "1")

#: Comparator donor for the six new teams: retail's generic attack row
#: (condition 4, money >= 0).  Only its comparator is kept; the condition is
#: rewritten to -1 so the new teams are picked whenever the AI can build them.
GENERIC_TRIGGER_DONOR = "0CE26CAC-G"

#: Ground formations carry twice their retail unit count (the mixed TaskForce
#: split kept only the retail ground half, which reads as "a handful of units").
GROUND_SCALE = 2
GROUND_CAP = 20

#: Scripts the mass-skirmish attack pass must never rewrite.  The function and
#: siege teams pick their own target order; airport aircraft never reach this
#: pass (they are skipped by the air branch).
PROTECTED_SCRIPTS = frozenset({"ZAI-FN-UNIT", "ZAI-FN-GROUND", "ZAI-SIEGE-D"})

#: Pure-function script: walk the three target classes, then stop.
FN_SCRIPT = "ZAI-FN-UNIT"
FN_ACTIONS = (("0", "5"), ("0", "4"), ("0", "2"), ("49", "0"))

#: Ground-only variant: vehicles, then infantry, then stop.  No building
#: quarry, so the team never wanders off to hit structures.
FN_GROUND_SCRIPT = "ZAI-FN-GROUND"
FN_GROUND_ACTIONS = (("0", "5"), ("0", "4"), ("49", "0"))

#: Vehicle-assault scripts.  The engine starts a team script only once the
#: TaskForce is full.  54 (gather at the friendly rally) is deliberately absent:
#: it only completes when every live member reaches the 3x3 rally point 8 cells
#: from our base toward the enemy with no navigation target left; in a crowded
#: 120-AI base (or beside water) that spot can be unreachable, so 54 never
#: finishes and the load/move steps never run.  14 (Load) instead orders one
#: member per update and waits only until every *live* member has boarded (or
#: died), so it never stalls on a transport seat that stayed empty.  43 (wait
#: until fully loaded) is also absent -- it waits while any transport still has
#: a free seat, so one infantry death locks the team forever.  53 drives to the
#: enemy base; the Battle Fort keeps its passengers (OpenTopped fire) and skips
#: 8, while Ivan/Terrorist bombs are FireInTransport=no, so those unload.
BF_LOAD_SCRIPT = "ZAI-FN-BF-LOAD"
BF_LOAD_ACTIONS = (
    ("14", "0"), ("53", "0"),
    ("0", "5"), ("0", "4"), ("0", "1"), ("49", "0"),
)
UNLOAD_SCRIPT = "ZAI-FN-UNLOAD"
UNLOAD_ACTIONS = (
    ("14", "0"), ("53", "0"), ("8", "0"),
    ("0", "6"), ("0", "1"), ("49", "0"),
)

#: Retail Battle Fort TeamType.  It used to be a condition=-1 function team, but
#: the trigger threshold is the TaskForce's highest TechLevel (the player's game
#: setting), not the squad's own prerequisites: a `<all>` row can draw the team
#: before GATECH exists, so the AI builds the infantry and waits forever for a
#: Battle Fort it cannot build yet.  It is now a count-gated ladder team.
BF_TEAM = "07C257EC-G"

#: Airfield ladder: (team, planes, Easy/Normal/Hard bits, condition rows).
#: ``object`` is the airfield a house actually owns (``GAAIRC``, or ``AMRADR``
#: for the Americans), so every ORCA row exists twice.  Conditions are own
#: building counts (condition 1) and never include 0: an AirportBound aircraft
#: with no pad crashes, so the ladder must not fire before the first airfield.
ORCA_LADDER = (
    ("0CAC9EFC-G", 4, "111", ((1, "=="), (2, "=="), (3, "=="), (4, "=="))),
    ("ZAI-HVY-0CAC9EFC-G", 8, "001", ((3, ">="),)),
    ("ZAI-AIR-12ORCA", 12, "001", ((5, "=="), (6, "=="), (10, "=="))),
    ("ZAI-AIR-20ORCA", 20, "001", ((7, ">="),)),
)
#: New team, plane count.  Their TaskForces are created by ``add_air_ladder``.
ORCA_NEW_TEAMS = ((12, "ZAI-AIR-12ORCA"), (20, "ZAI-AIR-20ORCA"))
AIR_DOCKS = ("GAAIRC", "AMRADR")
AIR_LADDER_WEIGHT = 500.0
AIR_LADDER_SIDE = "1"

#: War factory / barracks ladder: (amount, operator, weight, main, support).
GROUND_FACTION = {"1": "Allied", "2": "Soviet", "3": "Yuri"}
GROUND_PREFIX = {"1": "A", "2": "S", "3": "Y"}
GROUND_BUILDINGS = {
    "1": ("GAWEAP", "GAPILE"),
    "2": ("NAWEAP", "NAHAND"),
    "3": ("YAWEAP", "YABRCK"),
}
GROUND_VEHICLES = {
    "1": ("MTNK", "FV"),
    "2": ("HTNK", "HTK"),
    "3": ("LTNK", "YTNK"),
}
GROUND_INFANTRY = {
    "1": ("E1", "GGI"),
    "2": ("E2", "SHK"),
    "3": ("INIT", "BRUTE"),
}
WAR_FACTORY_TIERS = (
    (1, "==", 60.0, 6, 2),
    (2, "==", 80.0, 8, 4),
    (3, "==", 100.0, 12, 4),
    (3, ">", 120.0, 14, 6),
)
BARRACKS_TIERS = (
    (1, "==", 50.0, 6, 4),
    (2, "==", 70.0, 12, 8),
    (3, ">=", 90.0, 18, 12),
)
#: Clone donor for every ground ladder team (Allied Grizzly attack).
GROUND_TEAM_BASE = "0CA0486C-G"
GROUND_LADDER_SCRIPT = DECAP_SCRIPT
GROUND_LADDER_DIFFICULTY = (1, 1, 1)

#: Kirov / Disk tiers reuse the retail teams.  The tuple is
#: ``(team, bracket, operator, units, weight)``: ``bracket`` is the tier's
#: position (the N in the condition) and must never be confused with ``units``,
#: the TaskForce width -- Disk's bracket 1 carries 2 aircraft.
KIROV_TIERS = (
    ("06BC359C-G", 1, "==", 1, 60.0),
    ("0CA0380C-G", 2, "==", 2, 90.0),
    ("06BC67BC-G", 3, ">=", 3, 120.0),
)
KIROV_OBJECT = "NAWEAP"
KIROV_SIDE = "2"
DISK_TIERS = (
    ("05FC019C-G", 1, "==", 2, 60.0),
    ("05FC7C8C-G", 2, "==", 4, 90.0),
    ("08B94EFC-G", 3, "==", 6, 120.0),
    ("0ABB14BC-G", 3, ">", 8, 140.0),
)
DISK_OBJECT = "YAWEAP"
DISK_SIDE = "3"
AIR_TIER_DIFFICULTY = (1, 1, 1)

#: War-factory unit ladders, same five-tuple shape as Kirov/Disk:
#: ``(team, bracket, operator, units, weight)``.  ``bracket`` is the N in the
#: condition, never the unit count (S4 is bracket 3 with 10 drones).
DRONE_TIERS = (
    ("ZAI-DRONE-S1", 1, "==", 4, 70.0),
    ("ZAI-DRONE-S2", 2, "==", 6, 80.0),
    ("ZAI-DRONE-S3", 3, "==", 8, 90.0),
    ("ZAI-DRONE-S4", 3, ">", 10, 100.0),
)
DRONE_UNIT = "DRON"
DRONE_OBJECT = "NAWEAP"
DRONE_SIDE = "2"
DRONE_TEAM_BASE = "ZAI-WF-S1"
MIND_TIERS = (
    ("ZAI-MIND-Y1", 1, "==", 4, 70.0),
    ("ZAI-MIND-Y2", 2, "==", 6, 80.0),
    ("ZAI-MIND-Y3", 3, "==", 8, 90.0),
    ("ZAI-MIND-Y4", 3, ">", 10, 100.0),
)
MIND_UNIT = "MIND"
MIND_OBJECT = "YAWEAP"
MIND_SIDE = "3"
MIND_TEAM_BASE = "ZAI-WF-Y1"

#: Soviet Siege Chopper ladder: (team, bracket, operator, units, weight).
#: SCHP is a JumpJet vehicle built by the war factory, so the bracket counts
#: NAWEAP and the 3+ tier is the requested 20-aircraft team.  1 and 2 factories
#: stay at six aircraft each; three factories field the full twenty.  All three
#: rows are pinned to the same weight in the generated trigger, so a lost fight
#: cannot decay the team out of the rotation.
HELI_SCRIPT = "ZAI-HELI-WF"
HELI_BASE_TEAM = "07C3092C-G"   # retail "Soviet vs All SChop", clone source
HELI_OBJECT = "NAWEAP"
HELI_SIDE = "2"
HELI_TIERS = (
    ("ZAI-HELI-S1", 1, "==", 6, 60.0),
    ("ZAI-HELI-S2", 2, "==", 12, 90.0),
    ("ZAI-HELI-S3", 3, ">=", 20, 120.0),
)

#: Allied spy team.  SPY is Alliance-only and needs GATECH, so the trigger
#: counts the house's own battle labs; one spy walks the target list in the
#: requested order (war factory -> barracks -> power plant).  Pinned weight.
SPY_TEAM = "ZAI-SPY-KEY"
SPY_SCRIPT = "ZAI-SPY-CY"
SPY_BASE_TEAM = "09B517BC-G"    # retail 1-SPY team, clone source
SPY_OBJECT = "GATECH"
SPY_SIDE = "1"
SPY_WEIGHT = 50.0

#: Pure-function teams: (team, script, side, weight, TaskForce units).
#: The assault / bunker teams use 1000 so they win the weighted draw more
#: often.  ``_weights()`` writes Starting=Min=Max, and the engine's failure
#: delta (-50) is clamped to Min, so a failed attempt never decays them.
FN_TEAMS = (
    ("0A6E452C-G", "ZAI-SIEGE-D", "1", 60.0, ((12, "SREF"),)),
    ("05CAB5CC-G", FN_SCRIPT, "1", 100.0, ((10, "FV"),)),
    ("05C566EC-G", FN_SCRIPT, "2", 100.0, ((10, "HTK"),)),
    ("05CACB7C-G", FN_SCRIPT, "3", 100.0, ((10, "YTNK"),)),
    ("0ACCD81C-G", FN_SCRIPT, "1", 80.0, ((10, "MGTK"),)),
    ("0CE334AC-G", "ZAI-SIEGE-D", "1", 60.0, ((10, "CLEG"),)),
    ("ZAI-AIR-0CA0486C-G", DECAP_SCRIPT, "1", 100.0, ((30, "JUMPJET"),)),
    ("0A42EBFC-G", UNLOAD_SCRIPT, "2", 1000.0, ((1, "HTK"), (5, "IVAN"))),
    ("06BC27CC-G", UNLOAD_SCRIPT, "2", 1000.0, ((1, "HTK"), (5, "TERROR"))),
)
FN_TECH_LEVEL = "1"
FN_DIFFICULTY = (1, 1, 1)

#: Trigger owner overrides.  TERROR carries RequiredHouses=Confederation, so
#: only a Cuban house can fill this squad; a <all> trigger would let other
#: houses reserve the slot forever without ever launching the team.
FN_OWNERS = {"06BC27CC-G": "Confederation"}

#: TeamType flags shared by the three assault squads.  Loadable/Aggressive let
#: the scripted load-and-attack mission start; TransportsReturnOnUnload=no
#: keeps the transport beside the dropped infantry instead of driving it home.
#: Suicide matches the retail bomb teams and is inert for the Battle Fort,
#: which never unloads.
VEHICLE_ASSAULT_FLAGS = (
    ("Loadable", "yes"),
    ("Aggressive", "yes"),
    ("Suicide", "yes"),
    ("TransportsReturnOnUnload", "no"),
)
FN_TEAM_FLAGS = {
    team: VEHICLE_ASSAULT_FLAGS
    for team in ("07C257EC-G", "0A42EBFC-G", "06BC27CC-G")
}

#: Soviet bunker garrison.  Action 63 is the building-entry order
#: (``sim/team_script_vm/actions/building_entry.rs``): the squad walks into the
#: bunker and fires from inside, so 49 (attack) follows once they are seated.
BUNKER_TEAM = "0610813C-G"
BUNKER_SCRIPT = "06109AFC-G"
BUNKER_ACTIONS = (("63", "0"), ("49", "0"))

#: Yuri tank bunker.  Action 61 is EnterTankBunker (actions.rs 60..=63): a
#: member leaves the team and climbs into the single tank the bunker holds, so
#: the team must be one YTNK.  Retail's 060F6DBC-G starts with 54 (rally) and can
#: stall in a crowded base, so the team gets its own 61 -> 49 script; the retail
#: section stays registered but no team references it any more.  The script id
#: must differ from the TeamType id: both registries point at INI sections and a
#: duplicate [ZAI-FN-TANKBUNKER] header would merge the two bodies.
TANKBUNKER_TEAM = "ZAI-FN-TANKBUNKER"
TANKBUNKER_TF = "ZAI-FN-TF-TANKBUNKER"
TANKBUNKER_SCRIPT = "ZAI-FN-TB-ENTER"
TANKBUNKER_ACTIONS = (("61", "0"), ("49", "0"))

#: Retail ``Recruiter=yes`` teams whose TaskForce lists YTNK.  A destroyed tank
#: bunker releases its occupant as a teamless YTNK, and these two would add it
#: on the next TeamScript frame and send it off with a Move.  ``Recruiter=no``
#: makes them build their units instead of taking the freed tank.
YTNK_RECRUITERS = ("05CACB7C-G", "078F3A3C-G")

#: TaskForces whose unit list changed width; their retail name no longer fits.
TF_RENAMES = {"ZAI-AIR-0CE4DA9C-G": "30 Rocketeers (Air)"}


def _eol(line: str) -> str:
    return line[len(line.rstrip("\r\n")):]


class Aimd:
    """Small section-aware editor for aimd.ini."""

    def __init__(self, text: str):
        self.lines = text.splitlines(keepends=True)
        self.starts: dict[str, int] = {}
        self.reindex()

    def reindex(self) -> None:
        self.starts = {}
        for i, line in enumerate(self.lines):
            m = HEADER_RE.match(line)
            if m:
                self.starts[m.group(1).strip()] = i

    def bounds(self, name: str) -> tuple[int, int]:
        if name not in self.starts:
            raise KeyError("section [%s] not found" % name)
        start = self.starts[name]
        end = len(self.lines)
        for index in self.starts.values():
            if start < index < end:
                end = index
        return start + 1, end

    def section(self, name: str) -> list[str]:
        s, e = self.bounds(name)
        return self.lines[s:e]

    def values(self, name: str) -> dict[str, str]:
        out = {}
        for line in self.section(name):
            if "=" in line and not line.lstrip().startswith(";"):
                key, value = line.split("=", 1)
                out[key.strip().lower()] = value.strip()
        return out

    def get(self, name: str, key: str, default=None):
        return self.values(name).get(key.lower(), default)

    def set_value(self, name: str, key: str, value: str) -> None:
        s, e = self.bounds(name)
        for i in range(s, e):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                self.lines[i] = "%s=%s\r\n" % (key, value)
                return
        self.lines.insert(s, "%s=%s\r\n" % (key, value))

    def insert_after_key(self, name: str, key: str, new_key: str, value: str) -> None:
        s, e = self.bounds(name)
        for i in range(s, e):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                self.lines.insert(i + 1, "%s=%s\r\n" % (new_key, value))
                self.reindex()
                return
        self.set_value(name, new_key, value)

    def list_ids(self, name: str) -> list[str]:
        out = []
        for line in self.section(name):
            m = re.match(r"^\d+\s*=\s*(\S+)", line)
            if m:
                out.append(m.group(1).strip())
        return out

    def set_list_ids(self, name: str, ids: list[str]) -> None:
        s, e = self.bounds(name)
        self.lines[s:e] = ["%d=%s\r\n" % (i, item) for i, item in enumerate(ids)]
        self.reindex()

    def add_list_id(self, name: str, item: str) -> None:
        ids = self.list_ids(name)
        if item in ids:
            return
        ids.append(item)
        self.set_list_ids(name, ids)

    def clone_section(self, source: str, new_name: str) -> None:
        s, e = self.bounds(source)
        body = ["[%s]\r\n" % new_name] + self.lines[s:e]
        self.insert_before_digest(body)

    def add_section(self, name: str, body: list[str]) -> None:
        if not body or not body[0].startswith("["):
            body = ["[%s]\r\n" % name] + body
        self.insert_before_digest(body)

    def insert_before_digest(self, body: list[str]) -> None:
        if "Digest" in self.starts:
            at = self.starts["Digest"]
        else:
            at = len(self.lines)
        self.lines[at:at] = body
        self.reindex()

    def taskforce_units(self, tf: str) -> list[tuple[int, str]]:
        out = []
        for line in self.section(tf):
            m = UNIT_LINE_RE.match(line)
            if m:
                out.append((int(m.group(2)), m.group(3).strip().upper()))
        return out

    def set_taskforce_units(self, tf: str, units: list[tuple[int, str]]) -> None:
        s, e = self.bounds(tf)
        numbered = [i for i in range(s, e) if re.match(r"^\d+\s*=", self.lines[i])]
        if not numbered:
            self.lines.insert(s, "0=0,<none>\r\n")
            self.reindex()
            return
        at = numbered[0]
        self.lines[at:numbered[-1] + 1] = [
            "%d=%d,%s\r\n" % (i, count, unit) for i, (count, unit) in enumerate(units)
        ]
        self.reindex()

    def script_actions(self, script: str) -> list[int]:
        actions = []
        for line in self.section(script):
            m = re.match(r"^\d+\s*=\s*(\d+)\s*,", line)
            if m:
                actions.append(int(m.group(1)))
        return actions

    def script_steps(self, script: str) -> list[tuple[int, int]]:
        """``[(action, argument)]`` for every numbered row of ``script``."""
        steps = []
        for line in self.section(script):
            m = re.match(r"^\d+\s*=\s*(\d+)\s*,\s*(-?\d+)", line)
            if m:
                steps.append((int(m.group(1)), int(m.group(2))))
        return steps

    def triggers(self) -> list[dict]:
        out = []
        s, e = self.bounds("AITriggerTypes")
        for i in range(s, e):
            line = self.lines[i]
            if "=" not in line or line.lstrip().startswith(";"):
                continue
            key, value = line.split("=", 1)
            eol = _eol(line)
            tokens = value.rstrip("\r\n").split(",")
            out.append({"idx": i, "key": key.strip(), "tokens": tokens, "eol": eol})
        return out

    def set_trigger_tokens(self, idx: int, tokens: list[str]) -> None:
        key = self.lines[idx].split("=", 1)[0]
        self.lines[idx] = key + "=" + ",".join(tokens) + "\r\n"

    def add_trigger_line(self, line: str) -> None:
        s, e = self.bounds("AITriggerTypes")
        self.lines.insert(e, line.rstrip("\r\n") + "\r\n")
        self.reindex()

    def remove_trigger(self, key: str) -> bool:
        """Delete one ``AITriggerTypes`` row by id."""
        s, e = self.bounds("AITriggerTypes")
        for i in range(s, e):
            if self.lines[i].split("=", 1)[0].strip() == key:
                del self.lines[i]
                self.reindex()
                return True
        return False

    def remove_list_id(self, name: str, item: str) -> bool:
        """Drop one registry entry and renumber the rest."""
        ids = self.list_ids(name)
        if item not in ids:
            return False
        self.set_list_ids(name, [entry for entry in ids if entry != item])
        return True

    def remove_section(self, name: str) -> bool:
        """Delete a section header and its body; ``[Digest]`` stays last."""
        if name not in self.starts:
            return False
        start, end = self.bounds(name)
        del self.lines[start - 1:end]
        self.reindex()
        return True

    def remove_taskforce(self, tf: str) -> bool:
        self.remove_list_id("TaskForces", tf)
        return self.remove_section(tf)

    def remove_team(self, team: str) -> tuple[list[str], int]:
        """Delete a team, dropping its Team1 triggers and clearing Team2.

        A trigger whose Team1 is gone can never fire, so the whole row goes.  A
        team that is only a trigger's *second* team is optional: clearing that
        slot keeps the trigger (and every other team it names) alive.  Returns
        the dropped trigger ids and how many second-team slots were cleared.
        """
        dropped: list[str] = []
        cleared = 0
        for trig in self.triggers():
            tokens = trig["tokens"]
            if len(tokens) < 18:
                continue
            if tokens[1].strip() == team:
                dropped.append(trig["key"])
            elif tokens[14].strip() == team:
                cleared += 1
        for key in dropped:
            if not self.remove_trigger(key):
                raise KeyError("trigger %s vanished" % key)
        if cleared:
            for trig in self.triggers():
                tokens = trig["tokens"]
                if len(tokens) >= 18 and tokens[14].strip() == team:
                    tokens[14] = "<none>"
                    self.set_trigger_tokens(trig["idx"], tokens)
        self.remove_list_id("TeamTypes", team)
        self.remove_section(team)
        return dropped, cleared

    def text(self) -> str:
        return "".join(self.lines)


def classify_units(rules_lines: list[str]) -> dict[str, bool]:
    """True for air units, using the same signals as the engine data."""
    sections: dict[str, tuple[int, int]] = {}
    for i, line in enumerate(rules_lines):
        m = HEADER_RE.match(line)
        if m:
            sections[m.group(1).strip()] = (i + 1, len(rules_lines))
    starts = sorted((s, name) for name, (s, _) in sections.items())
    for pos, (start, name) in enumerate(starts):
        end = starts[pos + 1][0] - 1 if pos + 1 < len(starts) else len(rules_lines)
        sections[name] = (start, end)

    def block(name: str) -> list[str]:
        b = sections.get(name)
        return rules_lines[b[0]:b[1]] if b else []

    def registry(name: str) -> list[str]:
        out = []
        for line in block(name):
            m = re.match(r"^\d+\s*=\s*([^\s;]+)", line)
            if m:
                out.append(m.group(1).strip().upper())
        return out

    aircraft = set(registry("AircraftTypes"))
    all_units = set(aircraft) | set(registry("VehicleTypes")) | set(registry("InfantryTypes"))
    air: dict[str, bool] = {}
    for unit in all_units:
        text = "\n".join(block(unit)).lower()
        air[unit] = (
            unit in aircraft
            or "category=airpower" in text
            or re.search(r"^jumpjet\s*=\s*yes", text, re.M) is not None
            or "92612c46-f71f-11d1-ac9f-006008055bb5" in text
        )
    return air


def _is_air(unit: str, air: dict[str, bool]) -> bool:
    return air.get(unit, False)


def _team_units(doc: Aimd, team: str) -> list[tuple[int, str]]:
    tf = doc.get(team, "TaskForce")
    if not tf:
        return []
    return doc.taskforce_units(tf)


def split_mixed_taskforces(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    split = 0
    for tf in list(doc.list_ids("TaskForces")):
        units = doc.taskforce_units(tf)
        if not units:
            continue
        flags = {_is_air(unit, air) for _, unit in units}
        if len(flags) < 2:
            continue
        if tf == TRANSPORT_TF:
            log.append("keep transport TF %s (mixed by design)" % tf)
            continue
        air_units = [(c, u) for c, u in units if _is_air(u, air)]
        ground_units = [(c, u) for c, u in units if not _is_air(u, air)]
        if not air_units or not ground_units:
            continue
        name = doc.get(tf, "Name", tf)
        doc.set_value(tf, "Name", name + " (Ground)")
        doc.set_taskforce_units(tf, ground_units)
        air_tf = "ZAI-AIR-" + tf
        doc.add_section(air_tf, [
            "[%s]\r\n" % air_tf,
            "Name=%s (Air)\r\n" % name,
            *["%d=%d,%s\r\n" % (i, c, u) for i, (c, u) in enumerate(air_units)],
            "Group=-1\r\n",
        ])
        doc.add_list_id("TaskForces", air_tf)
        for team in list(doc.list_ids("TeamTypes")):
            if doc.get(team, "TaskForce") != tf:
                continue
            air_team = "ZAI-AIR-" + team
            doc.clone_section(team, air_team)
            doc.set_value(air_team, "TaskForce", air_tf)
            doc.set_value(air_team, "Name", doc.get(team, "Name", team) + " (Air)")
            doc.add_list_id("TeamTypes", air_team)
            _duplicate_team_triggers(doc, team, air_team)
        split += 1
        log.append("split TF %s -> %s + %s" % (tf, tf, air_tf))
    return split


def _duplicate_team_triggers(doc: Aimd, team: str, new_team: str) -> None:
    n = 0
    base = re.sub(r"[^A-Za-z0-9]", "", team)
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or tokens[1].strip() != team:
            continue
        orig = list(tokens)
        new = list(tokens)
        new[1] = new_team
        # Do not inherit a secondary Team2: retail has seven known
        # IsBaseDefense mismatches there, and a cloned trigger would inherit
        # the same "condition never holds" bug.
        new[14] = "<none>"
        try:
            weights = [float(orig[i]) for i in (7, 8, 9)]
        except ValueError:
            weights = [0.0, 0.0, 0.0]
        if max(weights) >= 5000.0:
            pass
        else:
            half = [max(1.0, w / 2.0) for w in weights]
            orig[7:10] = ["%.6f" % w for w in half]
            new[7:10] = ["%.6f" % w for w in half]
        doc.set_trigger_tokens(trig["idx"], orig)
        n += 1
        new_id = "ZAI-AIR-%s-%02d" % (base, n)
        doc.add_trigger_line(new_id + "=" + ",".join(new))
    if n:
        # New IDs are scoped by the original team id, so multiple split teams
        # cannot collide.
        pass


def boost_ground_teams(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    """Double the unit count of every pure-ground TaskForce.

    The mass-skirmish prototype splits retail's mixed TaskForces into a pure
    ground and a pure air half but kept the ground half at its retail size, so a
    ground wave looks like a handful of units.  Doubling restores the mass the
    mixed formation used to carry; MCV, spy/engineer, superweapon and transport
    formations keep their retail shape.
    """
    protected = set()
    for team in doc.list_ids("TeamTypes"):
        tf = doc.get(team, "TaskForce", "")
        script = doc.get(team, "Script", "")
        names = {unit for _, unit in _team_units(doc, team)}
        if script == MCV_SCRIPT or names & SPY_UNITS or tf == TRANSPORT_TF:
            protected.add(tf)
        elif script and any(a in (55, 56, 57) for a in doc.script_actions(script)):
            protected.add(tf)
    scaled = 0
    for tf in doc.list_ids("TaskForces"):
        if tf in protected:
            continue
        units = doc.taskforce_units(tf)
        if not units or any(_is_air(unit, air) for _, unit in units):
            continue
        changed = [(min(count * GROUND_SCALE, GROUND_CAP), unit) for count, unit in units]
        if changed == units:
            continue
        doc.set_value(tf, "Name", doc.get(tf, "Name", tf) + " (x2)")
        doc.set_taskforce_units(tf, changed)
        scaled += 1
    log.append("doubled %d ground task forces (scale=%d, cap=%d)"
               % (scaled, GROUND_SCALE, GROUND_CAP))
    return scaled


#: Dense [BuildingTypes] positions, supplied by the rules builder.  The
#: engine's 46 action takes the 0-based position, not the INI list number.
_BUILDING_POS: dict[str, int] = {}


def set_building_positions(pos: dict[str, int]) -> None:
    global _BUILDING_POS
    _BUILDING_POS = dict(pos)


def _building_arg(building: str) -> str:
    if building not in _BUILDING_POS:
        raise SystemExit("building position not initialised: %s" % building)
    return str(_BUILDING_POS[building] + (2 << 16))


def _act46(building: str) -> str:
    return _building_arg(building)


def _act47(building: str) -> str:
    # 47 (move to enemy building) takes the same dense-type + nearest-mode
    # argument as 46; the engine's Find_Best_Target_Building decodes both.
    return _building_arg(building)


def _heli_actions() -> tuple[tuple[str, str], ...]:
    """Attack the yards, then the factories, then the barracks, as aircraft
    from the start.

    54, 53 and 47 are all banned here: each finishes only on an "arrived"
    test, and a hovering ``DeployToLand=`` Siege Chopper never passes it --
    State 2 keeps its moving byte set, so only a ``BalloonHover=`` member is
    let off (engine comment ``VERA20K-src/src/sim/team_script_vm/
    actions.rs:2458-2463``; Ares bug 895814 reports the stall in the game).
    Opening on 54 therefore parked the whole ladder at home forever.  53 is
    the same trap for aircraft: a team hovers at the gather cell for
    thousands of frames with no target and no shot
    (``docs/handoff-aircraft.md:110-111``).

    ``9`` (deploy/unload) is followed immediately by ``46``: VERA's 46 queues
    Attack over the Unload that 9 started, so the chopper keeps its air form,
    shoots, and moves on to the next class.  46 finishes at once when the
    house owns no building of that class (``actions.rs:3200-3218``: without a
    target the action advances), so the walk always reaches ``49``, which ends
    the script; the engine destroys the team once the script runs past its
    end (``actions.rs:199-201``).
    """
    order = (
        "GACNST", "NACNST", "YACNST",
        "GAWEAP", "NAWEAP", "YAWEAP",
        "GAPILE", "NAHAND", "YABRCK",
    )
    steps: list[tuple[str, str]] = [("9", "0")]
    for name in order:
        steps.append(("46", _act46(name)))
    steps.append(("49", "0"))
    return tuple(steps)


def _spy_actions() -> tuple[tuple[str, str], ...]:
    """Retail spy opener, then war factory -> barracks -> power plant.

    No 49: retail spy scripts run to EOF after the last infiltration attempt,
    so the team dissolves once its target list is exhausted.
    """
    order = (
        "GAWEAP", "NAWEAP", "YAWEAP",
        "GAPILE", "NAHAND", "YABRCK",
        "GAPOWR", "NAPOWR", "YAPOWR",
    )
    steps: list[tuple[str, str]] = [("0", "4")]
    for name in order:
        steps += [("47", _act47(name)), ("46", _act46(name))]
    return tuple(steps)


def _air_script_actions() -> dict[str, tuple[tuple[str, str], ...]]:
    cy = (
        ("46", _act46("GACNST")),
        ("46", _act46("NACNST")),
        ("46", _act46("YACNST")),
        ("49", "0"),
    )
    key = tuple(("46", _act46(name)) for name in (
        "GAWEAP", "NAWEAP", "YAWEAP",
        "GAPILE", "NAHAND", "YABRCK",
        "GAPOWR", "NAPOWR", "YAPOWR",
    )) + (("49", "0"),)
    pwr = tuple(("46", _act46(name)) for name in (
        "GAPOWR", "NAPOWR", "YAPOWR",
        "GAWEAP", "NAWEAP", "YAWEAP",
        "GAPILE", "NAHAND", "YABRCK",
    )) + (("49", "0"),)
    return {AIR_CY_SCRIPT: cy, AIR_KEY_SCRIPT: key, AIR_PWR_SCRIPT: pwr}


def _add_script(doc: Aimd, sid: str, actions: tuple[tuple[str, str], ...]) -> None:
    if sid in doc.list_ids("ScriptTypes"):
        return
    doc.add_list_id("ScriptTypes", sid)
    body = ["[%s]\r\n" % sid, "Name=Mass Skirmish %s\r\n" % sid]
    body += ["%d=%s,%s\r\n" % (i, a, b) for i, (a, b) in enumerate(actions)]
    doc.add_section(sid, body)


OP_BITS = {"<": 0, "<=": 1, "==": 2, ">=": 3, ">": 4, "!=": 5}


def _bitmask(amount: int, op: str) -> str:
    """The 64-hex comparator of an AITrigger row.

    The engine reads the first 8 bytes as two little-endian u32: word 0 is the
    amount, word 1 the operator (< 0, <= 1, == 2, >= 3, > 4, != 5).  The rest
    is zero padding.  Every row must carry exactly 64 hex characters.
    """
    if op not in OP_BITS:
        raise SystemExit("unknown comparator %r" % op)
    mask = struct.pack("<I", int(amount)) + struct.pack("<I", OP_BITS[op]) + b"\x00" * 24
    text = mask.hex()
    assert len(text) == 64, "condition mask must be 64 hex chars, got %d" % len(text)
    return text


def _cond_matches(amount: int, op: str, count: int) -> bool:
    """True when an ``own building count`` of ``count`` satisfies the row."""
    if op == "==":
        return count == amount
    if op == ">=":
        return count >= amount
    if op == ">":
        return count > amount
    if op == "<=":
        return count <= amount
    if op == "<":
        return count < amount
    if op == "!=":
        return count != amount
    raise SystemExit("unknown comparator %r" % op)


def _weights(weight: float) -> str:
    return ",".join(["%.6f" % float(weight)] * 3)


def _add_count_trigger(doc: Aimd, key: str, name: str, team: str, building: str,
                       amount: int, op: str, weight: float, side: str,
                       difficulty: tuple[int, int, int]) -> None:
    """One 18-field row gated on the house's own count of ``building``."""
    line = "%s=%s,%s,<all>,1,1,%s,%s,%s,1,0,%s,0,<none>,%d,%d,%d" % (
        key, name, team, building, _bitmask(amount, op), _weights(weight),
        side, *difficulty,
    )
    doc.add_trigger_line(line)


def _add_plain_trigger(doc: Aimd, key: str, name: str, team: str, weight: float,
                       side: str, tech_level: str = "1",
                       difficulty: tuple[int, int, int] = (1, 1, 1),
                       owner: str = "<all>") -> None:
    """An always-eligible row (condition -1) used by the function teams.

    ``owner`` narrows the row to one house (the Terrorist squad needs
    ``Confederation`` because only Cuba can build TERROR); every other team
    stays ``<all>``.
    """
    line = "%s=%s,%s,%s,%s,-1,<none>,%s,%s,1,0,%s,0,<none>,%d,%d,%d" % (
        key, name, team, owner, tech_level, ALWAYS_MASK, _weights(weight),
        side, *difficulty,
    )
    doc.add_trigger_line(line)


def _drop_team_triggers(doc: Aimd, teams,
                        keep: frozenset[str] = frozenset()) -> int:
    """Delete every AITrigger whose Team1 is in ``teams`` (collect first).

    ``keep`` protects the retail national-signature rows: those are pinned by
    ``pin_nation_triggers`` and must survive a TeamType being repurposed, or a
    Cuban house loses its 500-weight terror alert.
    """
    wanted = set(teams)
    keys = [trig["key"] for trig in doc.triggers()
            if len(trig["tokens"]) >= 18 and trig["tokens"][1].strip() in wanted
            and trig["key"] not in keep]
    for key in keys:
        if not doc.remove_trigger(key):
            raise SystemExit("trigger %s vanished while pruning a team row" % key)
    return len(keys)


def _tf_refs(doc: Aimd, tf: str) -> list[str]:
    return [team for team in doc.list_ids("TeamTypes")
            if doc.get(team, "TaskForce") == tf]


def _dedicated_tf(doc: Aimd, team: str, new_id: str, name: str | None = None) -> str:
    """Return a TaskForce only ``team`` uses; clone a private copy when shared."""
    tf = doc.get(team, "TaskForce")
    if not tf:
        raise SystemExit("%s has no TaskForce" % team)
    if len(_tf_refs(doc, tf)) <= 1:
        return tf
    if new_id not in doc.list_ids("TaskForces"):
        units = doc.taskforce_units(tf)
        body = [
            "[%s]\r\n" % new_id,
            "Name=%s\r\n" % (name or (doc.get(tf, "Name", tf) + " (dedicated)")),
            *["%d=%d,%s\r\n" % (i, count, unit) for i, (count, unit) in enumerate(units)],
            "Group=-1\r\n",
        ]
        doc.add_section(new_id, body)
        doc.add_list_id("TaskForces", new_id)
    doc.set_value(team, "TaskForce", new_id)
    return new_id


def add_air_scripts(doc: Aimd) -> None:
    for sid, actions in _air_script_actions().items():
        _add_script(doc, sid, actions)


SIEGE_SCRIPTS = {
    # 53 = move to the enemy base edge; 0,7 = base defences; 0,9 = power;
    # 0,6 = factories.  Each 0,<quarry> picks the nearest target of its class
    # around the leader, so the three variants only differ in the first class.
    "ZAI-SIEGE-D": (("53", "0"), ("0", "7"), ("0", "9"), ("0", "6"), ("49", "0")),
    "ZAI-SIEGE-P": (("53", "0"), ("0", "9"), ("0", "6"), ("0", "7"), ("49", "0")),
    "ZAI-SIEGE-F": (("53", "0"), ("0", "6"), ("0", "7"), ("0", "9"), ("49", "0")),
}

SIEGE_TFS = {
    "ZAI-SIEGE-ALLIED": (("SREF", 6), ("MTNK", 4), ("FV", 2)),
    "ZAI-SIEGE-SOVIET": (("APOC", 8), ("HTNK", 4)),
    "ZAI-SIEGE-YURI": (("LTNK", 6), ("YTNK", 4)),
}

#: (team, taskforce, base team to clone fields from, script, TechLevel, side, name)
SIEGE_TEAMS = (
    ("ZAI-SIEGE-A-D", "ZAI-SIEGE-ALLIED", "0CA0486C-G", "ZAI-SIEGE-D", 8, "1", "ZAI Siege Allied - Defence first"),
    ("ZAI-SIEGE-A-P", "ZAI-SIEGE-ALLIED", "0CA0486C-G", "ZAI-SIEGE-P", 8, "1", "ZAI Siege Allied - Power first"),
    ("ZAI-SIEGE-A-F", "ZAI-SIEGE-ALLIED", "0CA0486C-G", "ZAI-SIEGE-F", 8, "1", "ZAI Siege Allied - Factory first"),
    ("ZAI-SIEGE-S-D", "ZAI-SIEGE-SOVIET", "09B58D0C-G", "ZAI-SIEGE-D", 7, "2", "ZAI Siege Soviet - Defence first"),
    ("ZAI-SIEGE-S-P", "ZAI-SIEGE-SOVIET", "09B58D0C-G", "ZAI-SIEGE-P", 7, "2", "ZAI Siege Soviet - Power first"),
    ("ZAI-SIEGE-S-F", "ZAI-SIEGE-SOVIET", "09B58D0C-G", "ZAI-SIEGE-F", 7, "2", "ZAI Siege Soviet - Factory first"),
    ("ZAI-SIEGE-Y-D", "ZAI-SIEGE-YURI", "08B9108C-G", "ZAI-SIEGE-D", 2, "3", "ZAI Siege Yuri - Defence first"),
    ("ZAI-SIEGE-Y-P", "ZAI-SIEGE-YURI", "08B9108C-G", "ZAI-SIEGE-P", 2, "3", "ZAI Siege Yuri - Power first"),
    ("ZAI-SIEGE-Y-F", "ZAI-SIEGE-YURI", "08B9108C-G", "ZAI-SIEGE-F", 2, "3", "ZAI Siege Yuri - Factory first"),
)


def add_siege_teams(doc: Aimd) -> int:
    """Ground siege: three category-order variants per faction, side-filtered."""
    for sid, actions in SIEGE_SCRIPTS.items():
        _add_script(doc, sid, actions)

    tf_ids = set(doc.list_ids("TaskForces"))
    for tf, units in SIEGE_TFS.items():
        if tf in tf_ids:
            continue
        body = ["[%s]\r\n" % tf, "Name=%s\r\n" % tf]
        body += ["%d=%d,%s\r\n" % (i, count, unit)
                 for i, (unit, count) in enumerate(units)]
        body += ["Group=-1\r\n"]
        doc.add_section(tf, body)
        doc.add_list_id("TaskForces", tf)

    team_ids = set(doc.list_ids("TeamTypes"))
    existing = {t["key"] for t in doc.triggers()}
    added = 0
    for index, (team, tf, base, script, tech, side, name) in enumerate(SIEGE_TEAMS, 1):
        if team in team_ids:
            continue
        if base not in team_ids:
            raise SystemExit("siege base team not found: %s" % base)
        doc.clone_section(base, team)
        doc.set_value(team, "Name", name)
        doc.set_value(team, "TaskForce", tf)
        doc.set_value(team, "Script", script)
        doc.set_value(team, "Max", "1")
        doc.set_value(team, "Aggressive", "yes")
        doc.set_value(team, "Suicide", "no")
        doc.set_value(team, "IsBaseDefense", "no")
        doc.add_list_id("TeamTypes", team)
        team_ids.add(team)
        tid = "ZAISG%02d-G" % index
        if tid in existing:
            continue
        weights = "70.000000,70.000000,70.000000"
        line = "%s=%s,%s,<all>,%d,-1,<none>,%s,%s,1,0,%s,0,<none>,1,1,1" % (
            tid, name, team, tech, ALWAYS_MASK, weights, side)
        doc.add_trigger_line(line)
        added += 1
    return added


V3_SCRIPT = "ZAI-V3"
V3_TEAM = "ZAI-AIR-0CA1683C-G"


def _v3_actions() -> tuple[tuple[str, str], ...]:
    order = (
        "GAPOWR", "NAPOWR", "YAPOWR",
        "GAWEAP", "NAWEAP", "YAWEAP",
        "GACNST", "NACNST", "YACNST",
    )
    return tuple(("46", _act46(name)) for name in order) + (("0", "9"), ("49", "0"))


def add_v3_team(doc: Aimd) -> int:
    """Repurpose the broken V3ROCKET team as a stand-off V3 launcher team."""
    _add_script(doc, V3_SCRIPT, _v3_actions())
    tf = "ZAI-V3-TF"
    if tf not in doc.list_ids("TaskForces"):
        body = [
            "[%s]\r\n" % tf,
            "Name=ZAI-V3\r\n",
            "0=4,V3\r\n",
            "1=2,NAFLAK\r\n",
            "Group=-1\r\n",
        ]
        doc.add_section(tf, body)
        doc.add_list_id("TaskForces", tf)
    if V3_TEAM not in doc.list_ids("TeamTypes"):
        raise SystemExit("V3 team not found: %s" % V3_TEAM)
    doc.set_value(V3_TEAM, "Name", "ZAI V3 - Standoff")
    doc.set_value(V3_TEAM, "TaskForce", tf)
    doc.set_value(V3_TEAM, "Script", V3_SCRIPT)
    doc.set_value(V3_TEAM, "Max", "2")
    doc.set_value(V3_TEAM, "Aggressive", "yes")
    doc.set_value(V3_TEAM, "Suicide", "no")
    doc.set_value(V3_TEAM, "IsBaseDefense", "no")
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or tokens[1].strip() != V3_TEAM:
            continue
        tokens = list(tokens)
        tokens[0] = "ZAI V3 - Standoff"
        tokens[3] = "3"
        tokens[4] = "-1"
        tokens[5] = "<none>"
        tokens[6] = ALWAYS_MASK
        tokens[7:10] = ["100.000000"] * 3
        tokens[15:18] = ["0", "1", "1"]
        doc.set_trigger_tokens(trig["idx"], tokens)
    return 1


def prune_dead_weight(doc: Aimd, log: list[str]) -> dict:
    """Remove the teams / triggers / TaskForces approved by the cleanup review.

    Order matters: teams first (their Team1 triggers and Team2 slots are
    resolved while the rows still exist), then the dead TaskForces, whose only
    referencing teams are now gone.
    """
    dropped: list[str] = []
    cleared = 0
    for team in DEAD_TEAMS:
        gone, cleared_now = doc.remove_team(team)
        dropped.extend(gone)
        cleared += cleared_now
    # A Team1 hit outside the three audited rows would delete a *working*
    # trigger, so fail loudly instead of silently shrinking the AI.
    if sorted(dropped) != sorted(DEAD_TRIGGERS):
        raise SystemExit("prune dropped triggers %r, expected %r"
                         % (sorted(dropped), sorted(DEAD_TRIGGERS)))
    trigger_keys = {trig["key"] for trig in doc.triggers()}
    for key in DEAD_TRIGGERS:
        if key in trigger_keys:
            raise SystemExit("dead trigger %s survived the prune" % key)
    team_ids = list(doc.list_ids("TeamTypes"))
    taskforce_ids = set(doc.list_ids("TaskForces"))
    removed_tfs = 0
    for tf in DEAD_TASKFORCES:
        owners = [team for team in team_ids if doc.get(team, "TaskForce") == tf]
        if owners:
            raise SystemExit("dead TaskForce %s still referenced by %r" % (tf, owners))
        if tf in taskforce_ids:
            doc.remove_taskforce(tf)
            removed_tfs += 1
    for team in DEAD_TEAMS:
        if team in doc.list_ids("TeamTypes") or team in doc.starts:
            raise SystemExit("dead team %s survived the prune" % team)
    log.append("pruned %d teams, %d triggers, %d TaskForces, cleared %d Team2 slots"
               % (len(DEAD_TEAMS), len(dropped), removed_tfs, cleared))
    return {"teams": len(DEAD_TEAMS), "triggers": len(dropped),
            "taskforces": removed_tfs, "team2_cleared": cleared}


def _donor_tokens(doc: Aimd, key: str) -> list[str]:
    for trig in doc.triggers():
        if trig["key"] == key:
            if len(trig["tokens"]) != 18:
                raise SystemExit("trigger donor %s has %d tokens"
                                 % (key, len(trig["tokens"])))
            return list(trig["tokens"])
    raise SystemExit("trigger donor %s missing from the retail aimd" % key)


def _reclaimed_trigger_tokens(doc: Aimd, donor: str, name: str, team: str,
                              condition: str, obj: str, weight: float, side: str,
                              owner: str = "<all>") -> list[str]:
    """Copy a same-condition retail row and overwrite only the routed fields.

    Field 6 (the comparator) keeps the donor's value, so no 64-hex mask is
    written by hand.  Fields 10/11/13 are constant in every retail row.
    """
    tokens = _donor_tokens(doc, donor)
    tokens[0] = name
    tokens[1] = team
    tokens[2] = owner
    tokens[3] = RECLAIMED_TECH_LEVEL
    tokens[4] = condition
    tokens[5] = obj
    tokens[7:10] = ["%.6f" % float(weight)] * 3
    tokens[12] = side
    tokens[14] = "<none>"
    tokens[15:18] = list(RECLAIMED_DIFFICULTY)
    return tokens


def add_reclaimed_teams(doc: Aimd, log: list[str]) -> dict:
    """Turn the dead or trigger-less retail rows into working AI teams."""
    team_ids = set(doc.list_ids("TeamTypes"))

    if KOREA_TEAM not in team_ids:
        raise SystemExit("Korea team %s missing" % KOREA_TEAM)
    doc.set_value(KOREA_TEAM, "Max", "1")
    doc.set_value(KOREA_TEAM, "Script", AIR_KEY_SCRIPT)
    korea_units = doc.taskforce_units(doc.get(KOREA_TEAM, "TaskForce", ""))
    if korea_units != [(4, "BEAG")]:
        raise SystemExit("Korea team must field exactly 4 BEAG, got %r" % korea_units)
    korea_rows = [trig for trig in doc.triggers() if trig["key"] == KOREA_TRIGGER]
    if not korea_rows:
        raise SystemExit("Korea national trigger %s missing" % KOREA_TRIGGER)
    korea = list(korea_rows[0]["tokens"])
    korea[7:10] = ["%.6f" % KOREA_WEIGHT] * 3
    korea[15:18] = list(RECLAIMED_DIFFICULTY)
    doc.set_trigger_tokens(korea_rows[0]["idx"], korea)

    existing = {trig["key"] for trig in doc.triggers()}
    old_added = 0
    for team, key, name, cond, obj, weight, side, donor in RECLAIMED_TEAMS:
        if team not in team_ids:
            raise SystemExit("reclaimed team %s missing" % team)
        if key in existing:
            continue
        tokens = _reclaimed_trigger_tokens(doc, donor, name, team, cond, obj,
                                          weight, side)
        doc.add_trigger_line(key + "=" + ",".join(tokens))
        existing.add(key)
        old_added += 1

    new_added = 0
    for team, tf, script, weight, side, owner, base, key in RECLAIMED_NEW_TEAMS:
        taskforce_ids = set(doc.list_ids("TaskForces"))
        if tf not in taskforce_ids:
            raise SystemExit("%s: TaskForce %s missing" % (team, tf))
        if script not in set(doc.list_ids("ScriptTypes")):
            raise SystemExit("%s: Script %s missing" % (team, script))
        if base not in team_ids:
            raise SystemExit("%s: clone base %s missing" % (team, base))
        if team not in team_ids:
            doc.clone_section(base, team)
            doc.add_list_id("TeamTypes", team)
            team_ids.add(team)
        doc.set_value(team, "Name", team)
        doc.set_value(team, "TaskForce", tf)
        doc.set_value(team, "Script", script)
        doc.set_value(team, "Max", "1")
        doc.set_value(team, "Aggressive", "yes")
        doc.set_value(team, "Suicide", "no")
        doc.set_value(team, "IsBaseDefense", "no")
        doc.set_value(team, "Group", "-1")
        if key in existing:
            continue
        tokens = _reclaimed_trigger_tokens(doc, GENERIC_TRIGGER_DONOR, team, team,
                                          "-1", "<none>", weight, side, owner)
        doc.add_trigger_line(key + "=" + ",".join(tokens))
        existing.add(key)
        new_added += 1

    log.append("reclaimed Korea %s (4 BEAG, Max 1) + %d existing teams + %d new teams"
               % (KOREA_TEAM, old_added, new_added))
    return {"reclaimed_existing": old_added, "reclaimed_new": new_added}


def boost_air_teams(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    """Keep the 4-plane airport team plus its 8-plane clone, park the rest.

    The airfield ladder (``add_air_ladder``) rewrites every airport trigger
    later, so this pass only guarantees the team shapes.  Kirov/Disk keep the
    air target script and are resized by ``add_heavy_air_ladder``; their unit
    counts and weights are no longer forced here.
    """
    boosted = 0
    orca_team = None
    for team in doc.list_ids("TeamTypes"):
        units = _team_units(doc, team)
        if not units or any(not _is_air(unit, air) for _, unit in units):
            continue
        names = [unit for _, unit in units]
        airport = set(names) & AIRPORT_AIRCRAFT
        if airport:
            if "BEAG" in airport:
                # Korea's four Black Eagles are parked while this step runs;
                # ``add_reclaimed_teams`` sets Max back to 1 and points them at
                # ZAI-AIR-KEY (ORCA and BEAG never share a house).
                doc.set_value(team, "Max", "0")
                doc.set_taskforce_units(doc.get(team, "TaskForce"),
                                        [(4 if unit in AIRPORT_AIRCRAFT else count, unit)
                                         for count, unit in units])
            elif orca_team is None and all(unit == "ORCA" for unit in names):
                orca_team = team
                doc.set_value(team, "Max", "1")
                doc.set_value(team, "Script", AIR_KEY_SCRIPT)
                doc.set_taskforce_units(doc.get(team, "TaskForce"),
                                        [(4, unit) for count, unit in units])
            else:
                doc.set_value(team, "Max", "0")
                doc.set_taskforce_units(doc.get(team, "TaskForce"),
                                        [(4 if unit in AIRPORT_AIRCRAFT else count, unit)
                                         for count, unit in units])
        else:
            if "V3ROCKET" in names:
                # Spawned missile, TechLevel -1: the team can never form.  The
                # V3 step replaces it with a real launcher team.
                doc.set_value(team, "Max", "0")
                boosted += 1
                continue
            # Kirov/Disk are the one pure-air shape that is not pad bound.
            if "ZEP" in names or "DISK" in names:
                doc.set_value(team, "Script", AIR_PWR_SCRIPT)
        boosted += 1

    heavy = None
    if orca_team is not None:
        heavy = _add_heavy_air_team(doc, orca_team, log)
        # Normal/Easy keep the 4-plane team; Hard fields 8+4 on 12 pads.
        _set_team_difficulty(doc, orca_team, (1, 1, 1))
        if heavy:
            doc.set_value(heavy, "Script", AIR_CY_SCRIPT)
            _set_team_difficulty(doc, heavy, (0, 0, 1))
    log.append("boosted %d pure-air teams (orca=%r heavy=%r)" % (boosted, orca_team, heavy))
    return boosted


#: Aircraft capacity of one airfield (`NumberOfDocks=4`).
AIRFIELD_PADS = 4


def _add_heavy_air_team(doc: Aimd, base_team: str, log: list[str]) -> str | None:
    """Clone ``base_team`` as an eight-aircraft team with its own TaskForce."""
    base_tf = doc.get(base_team, "TaskForce")
    if not base_tf:
        return None
    name = doc.get(base_team, "Name", base_team)
    heavy_tf = "ZAI-HVY-" + base_tf
    if heavy_tf in doc.list_ids("TaskForces"):
        return None
    doc.add_section(heavy_tf, [
        "[%s]\r\n" % heavy_tf,
        "Name=%s (Heavy)\r\n" % name,
        "0=8,ORCA\r\n",
        "Group=-1\r\n",
    ])
    doc.add_list_id("TaskForces", heavy_tf)
    heavy_team = "ZAI-HVY-" + base_team
    doc.clone_section(base_team, heavy_team)
    doc.set_value(heavy_team, "Name", name + " (Heavy)")
    doc.set_value(heavy_team, "TaskForce", heavy_tf)
    doc.set_value(heavy_team, "Max", "1")
    doc.add_list_id("TeamTypes", heavy_team)
    count = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or tokens[1].strip() != base_team:
            continue
        new = list(tokens)
        new[1] = heavy_team
        new[14] = "<none>"
        doc.add_trigger_line("ZAIHVY%02d-G" % count + "=" + ",".join(new))
        count += 1
    log.append("added heavy air team %s (8xORCA, %d triggers)" % (heavy_team, count))
    return heavy_team


def _set_team_difficulty(doc: Aimd, team: str, difficulty: tuple[int, int, int]) -> int:
    """Set the Easy/Normal/Hard bits of every AITrigger that names ``team``."""
    changed = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or tokens[1].strip() != team:
            continue
        tokens = list(tokens)
        tokens[15], tokens[16], tokens[17] = (str(bit) for bit in difficulty)
        doc.set_trigger_tokens(trig["idx"], tokens)
        changed += 1
    return changed


def _pin_team_weights(doc: Aimd, team: str, weight: float | None = None,
                      floor: float | None = None) -> int:
    """Pin every trigger of ``team``; floor keeps a higher retail weight."""
    changed = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or tokens[1].strip() != team:
            continue
        tokens = list(tokens)
        if weight is not None:
            target = float(weight)
        else:
            current = [float(tokens[i]) for i in (7, 8, 9)]
            target = max(current + [float(floor or 0.0)])
        tokens[7:10] = ["%.6f" % target] * 3
        doc.set_trigger_tokens(trig["idx"], tokens)
        changed += 1
    return changed


def _pin_trigger_name(doc: Aimd, needle: str, weight: float) -> int:
    """Pin every trigger whose display name contains ``needle``."""
    changed = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18 or needle not in tokens[0]:
            continue
        tokens = list(tokens)
        tokens[7:10] = ["%.6f" % float(weight)] * 3
        doc.set_trigger_tokens(trig["idx"], tokens)
        changed += 1
    return changed



def assign_attack_scripts(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    assigned = 0
    kept_air = []
    for team in doc.list_ids("TeamTypes"):
        tf = doc.get(team, "TaskForce", "")
        script = doc.get(team, "Script", "")
        units = _team_units(doc, team)
        names = {u for _, u in units}
        if script in PROTECTED_SCRIPTS:
            continue
        if script == MCV_SCRIPT:
            continue
        if any(a in (55, 56, 57) for a in doc.script_actions(script)) if script else False:
            continue
        if tf == TRANSPORT_TF or team in TRANSPORT_TEAMS:
            continue
        if names & SPY_UNITS:
            continue
        # Airport-bound aircraft keep their retail script.  The decap script
        # opens with action 53 ("gather outside the enemy base"), whose move
        # never completes for aircraft: they hover on the gather cell, the team
        # stays on the action, and every member keeps falling back to Enter
        # (return to dock) and is dragged out again.  Observed in a headless
        # 1v7 capture: four ORCA hovered from step 1377 to 4531 with no target
        # and no shot until an emergency All-to-Hunt released them.  Retail's
        # aircraft scripts attack the house's quarry directly, so keep them.
        # Every air team keeps its own script: airport aircraft cannot run 53,
        # and Kirov/Disk get their 46 target script from boost_air_teams.
        if any(_is_air(unit, air) for _, unit in units):
            kept_air.append(team)
            continue
        doc.set_value(team, "Script", DECAP_SCRIPT)
        doc.set_value(team, "Aggressive", "yes")
        doc.set_value(team, "Suicide", "no")
        doc.set_value(team, "IsBaseDefense", "no")
        assigned += 1
    if kept_air:
        log.append("kept retail scripts on %d airport-aircraft teams: %s"
                   % (len(kept_air), ", ".join(sorted(kept_air))))
    log.append("assigned %s to %d teams" % (DECAP_SCRIPT, assigned))
    return assigned


def add_decap_script(doc: Aimd) -> None:
    if DECAP_SCRIPT in doc.list_ids("ScriptTypes"):
        return
    doc.add_list_id("ScriptTypes", DECAP_SCRIPT)
    body = ["[%s]\r\n" % DECAP_SCRIPT, "Name=%s\r\n" % DECAP_NAME]
    body += ["%d=%s,%s\r\n" % (i, a, b) for i, (a, b) in enumerate(DECAP_ACTIONS)]
    doc.add_section(DECAP_SCRIPT, body)


def add_mcv_expand_triggers(doc: Aimd, max_bases: int) -> int:
    """Three `< max_bases` MCV triggers, mirroring the retail rescue rows.

    The mask IS the whole expansion cap.  `condition=1` counts the house's own
    construction-yard type, so once a house owns max_bases yards the condition
    cannot hold and no expansion team is ever drawn again.

    `max_bases = 1` means "one yard is the whole allowance": an expansion row
    would be a duplicate of the retail `== 0` rescue rows, so none is written
    and only the rescue chain can ever rebuild a yard.  That single yard is
    also what stops the factory-side cloning seen at 2+ yards: a base plan
    yard node that opens up is served by every yard's building factory at once,
    so the count multiplies with the number of yards already standing.
    """
    if max_bases <= 1:
        return 0
    mask = "%02x00000000000000" % max_bases + "0" * 48
    wanted = (
        ("ZAIEXP01-G", "Allied MCV - Expand", "043F29AC-G", "GACNST", "1"),
        ("ZAIEXP02-G", "Soviet MCV - Expand", "043F83EC-G", "NACNST", "2"),
        ("ZAIEXP03-G", "Yuri MCV - Expand", "043F89AC-G", "YACNST", "3"),
    )
    added = 0
    existing = {t["key"] for t in doc.triggers()}
    for tid, name, team, yard, side in wanted:
        if tid in existing:
            continue
        line = "%s=%s,%s,<all>,10,1,%s,%s,5000.000000,5000.000000,5000.000000,1,0,%s,0,<none>,1,1,1" % (
            tid, name, team, yard, mask, side,
        )
        doc.add_trigger_line(line)
        added += 1
    return added


def pin_nation_triggers(doc: Aimd) -> int:
    wanted = {row[0]: row for row in NATION_TRIGGERS}
    pinned = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18:
            continue
        row = wanted.get(trig["key"])
        if row is None:
            continue
        _id, owner, side, bits, floor = row
        assert tokens[2].strip() == owner, "%s owner changed" % _id
        assert tokens[12].strip() == side, "%s side changed" % _id
        assert "".join(tokens[15:18]) == bits, "%s difficulty changed" % _id
        current = [float(tokens[i]) for i in (7, 8, 9)]
        target = max(current + [floor])
        tokens[7:10] = ["%.6f" % target] * 3
        doc.set_trigger_tokens(trig["idx"], tokens)
        pinned += 1
    if pinned != len(NATION_TRIGGERS):
        raise SystemExit("national triggers: expected %d, matched %d" % (len(NATION_TRIGGERS), pinned))
    return pinned


def pin_condition4_floors(doc: Aimd) -> int:
    n = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) >= 18 and tokens[4].strip() == "4":
            tokens[8] = tokens[7]
            doc.set_trigger_tokens(trig["idx"], tokens)
            n += 1
    return n


def add_always_triggers(doc: Aimd) -> int:
    existing = {t["key"] for t in doc.triggers()}
    added = 0
    for tid, name, team, side in ALWAYS_SPEC:
        if tid in existing:
            continue
        line = "%s=%s,%s,<all>,1,-1,<none>,%s,%s,1,0,%s,0,<none>,1,1,1" % (
            tid, name, team, ALWAYS_MASK, ",".join(ALWAYS_WEIGHTS), side,
        )
        doc.add_trigger_line(line)
        added += 1
    return added


def add_counter_triggers(doc: Aimd) -> int:
    existing = {t["key"] for t in doc.triggers()}
    added = 0
    for tid, name, team, side, obj in COUNTER_SPEC:
        if tid in existing:
            continue
        line = "%s=%s,%s,<all>,1,0,%s,%s,%s,1,0,%s,0,<none>,1,1,1" % (
            tid, name, team, obj, COUNTER_MASK, ",".join(COUNTER_WEIGHTS), side,
        )
        doc.add_trigger_line(line)
        added += 1
    return added


def add_air_ladder(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    """Airfield-count ladder: 4/8/12/20 ORCA teams plus Korea's four Eagles.

    The table is the single source of truth: every ORCA row exists once per
    airfield type (``GAAIRC``/``AMRADR``), and Korea's retail national row
    (``0C8C645C-G``) is rewritten in place instead of duplicated.
    """
    chain = [team for team, _planes, _diff, _rows in ORCA_LADDER]
    missing = [team for team in chain[:2] if team not in doc.list_ids("TeamTypes")]
    if missing:
        raise SystemExit("air ladder base teams missing: %r" % missing)

    for planes, team in ORCA_NEW_TEAMS:
        tf = "ZAI-AIR-TF-%dORCA" % planes
        if tf not in doc.list_ids("TaskForces"):
            doc.add_section(tf, [
                "[%s]\r\n" % tf,
                "Name=ZAI Air ORCA %d\r\n" % planes,
                "0=%d,ORCA\r\n" % planes,
                "Group=-1\r\n",
            ])
            doc.add_list_id("TaskForces", tf)
        if team not in doc.list_ids("TeamTypes"):
            doc.clone_section(chain[0], team)
            doc.add_list_id("TeamTypes", team)
        doc.set_value(team, "Name", "ZAI Air ORCA %d" % planes)
        doc.set_value(team, "TaskForce", tf)
        doc.set_value(team, "Script", AIR_CY_SCRIPT)
        doc.set_value(team, "Max", "1")

    dropped = _drop_team_triggers(doc, chain)
    for team, planes, _diff, _rows in ORCA_LADDER:
        doc.set_value(team, "Max", "1")
        doc.set_value(team, "Script",
                      AIR_KEY_SCRIPT if planes == 4 else AIR_CY_SCRIPT)
        tf = doc.get(team, "TaskForce", "")
        got = sum(count for count, unit in doc.taskforce_units(tf) if unit == "ORCA")
        if got != planes:
            raise SystemExit("%s fields %d ORCA (want %d)" % (team, got, planes))

    added = 0
    index = 0
    for building in AIR_DOCKS:
        for team, planes, diff, rows in ORCA_LADDER:
            bits = tuple(int(bit) for bit in diff)
            for amount, op in rows:
                index += 1
                key = "ZAIAIR%02d-G" % index
                name = "ZAI %d ORCA - %s %s%d" % (planes, building, op, amount)
                _add_count_trigger(doc, key, name, team, building, amount, op,
                                   AIR_LADDER_WEIGHT, AIR_LADDER_SIDE, bits)
                added += 1

    # Korea: one row, GAAIRC only, at least one airfield.  Rewriting the retail
    # national trigger keeps ``pin_nation_triggers`` and the reclaimed pass
    # untouched.
    korea = next((trig for trig in doc.triggers() if trig["key"] == KOREA_TRIGGER),
                 None)
    if korea is None:
        raise SystemExit("Korea trigger %s missing" % KOREA_TRIGGER)
    tokens = list(korea["tokens"])
    tokens[3] = "1"
    tokens[4] = "1"
    tokens[5] = "GAAIRC"
    tokens[6] = _bitmask(1, ">=")
    tokens[7:10] = ["%.6f" % KOREA_WEIGHT] * 3
    tokens[12] = "1"
    tokens[14] = "<none>"
    tokens[15:18] = ["1", "1", "1"]
    doc.set_trigger_tokens(korea["idx"], tokens)

    log.append("air ladder: %d ORCA triggers (%d old dropped), Korea row rewritten"
               % (added, dropped))
    return added


def add_heavy_air_ladder(doc: Aimd, air: dict[str, bool], log: list[str]) -> int:
    """Kirov/Disk tiers: reuse the retail teams, resize their TaskForces.

    Disk shares two TaskForces between neighbouring tiers, so the larger tier
    of each pair gets a private copy before the counts diverge.
    """
    teams = [row[0] for row in KIROV_TIERS] + [row[0] for row in DISK_TIERS]
    dropped = _drop_team_triggers(doc, teams)

    for team, bracket, op, count, weight in reversed(DISK_TIERS):
        tf = _dedicated_tf(doc, team, "ZAI-DISK-TF-%d" % count,
                           "ZAI Disk %d" % count)
        doc.set_taskforce_units(tf, [(count, "DISK")])
        doc.set_value(team, "Max", "2")
        doc.set_value(team, "Script", AIR_PWR_SCRIPT)
    for team, bracket, op, count, weight in KIROV_TIERS:
        tf = _dedicated_tf(doc, team, "ZAI-KIROV-TF-%d" % count,
                           "ZAI Kirov %d" % count)
        doc.set_taskforce_units(tf, [(count, "ZEP")])
        doc.set_value(team, "Max", "2")
        doc.set_value(team, "Script", AIR_PWR_SCRIPT)

    added = 0
    for index, (team, bracket, op, count, weight) in enumerate(KIROV_TIERS, 1):
        _add_count_trigger(doc, "ZAIKIR%02d-G" % index, "ZAI Kirov %d" % count,
                           team, KIROV_OBJECT, bracket, op, weight, KIROV_SIDE,
                           AIR_TIER_DIFFICULTY)
        added += 1
    for index, (team, bracket, op, count, weight) in enumerate(DISK_TIERS, 1):
        _add_count_trigger(doc, "ZAIDISK%02d-G" % index, "ZAI Disk %d" % count,
                           team, DISK_OBJECT, bracket, op, weight, DISK_SIDE,
                           AIR_TIER_DIFFICULTY)
        added += 1
    log.append("heavy air tiers: %d triggers, %d old dropped" % (added, dropped))
    return added


def _add_ground_team(doc: Aimd, team: str, name: str,
                     units: list[tuple[int, str]],
                     base: str = GROUND_TEAM_BASE,
                     script: str = GROUND_LADDER_SCRIPT) -> str:
    """Create one ladder team with its own two-line TaskForce."""
    tf = "ZAI-TF-" + team
    if tf not in doc.list_ids("TaskForces"):
        body = ["[%s]\r\n" % tf, "Name=%s\r\n" % name]
        body += ["%d=%d,%s\r\n" % (i, count, unit)
                 for i, (count, unit) in enumerate(units)]
        body += ["Group=-1\r\n"]
        doc.add_section(tf, body)
        doc.add_list_id("TaskForces", tf)
    else:
        doc.set_taskforce_units(tf, units)
    if team not in doc.list_ids("TeamTypes"):
        doc.clone_section(base, team)
        doc.add_list_id("TeamTypes", team)
    doc.set_value(team, "Name", name)
    doc.set_value(team, "TaskForce", tf)
    doc.set_value(team, "Script", script)
    doc.set_value(team, "Max", "1")
    doc.set_value(team, "Aggressive", "yes")
    doc.set_value(team, "Suicide", "no")
    doc.set_value(team, "IsBaseDefense", "no")
    doc.set_value(team, "Group", "-1")
    return tf


def add_ground_ladder(doc: Aimd) -> int:
    """War factory / barracks count ladder: one team per tier and faction."""
    added = 0
    wf_index = 0
    br_index = 0
    for side in ("1", "2", "3"):
        wf_building, br_building = GROUND_BUILDINGS[side]
        tank, support = GROUND_VEHICLES[side]
        infantry, infantry_support = GROUND_INFANTRY[side]
        prefix = GROUND_PREFIX[side]
        faction = GROUND_FACTION[side]
        for tier, (amount, op, weight, main, extra) in enumerate(WAR_FACTORY_TIERS, 1):
            team = "ZAI-WF-%s%d" % (prefix, tier)
            name = "ZAI %s War Factory T%d" % (faction, tier)
            _add_ground_team(doc, team, name,
                             [(main, tank), (extra, support)])
            wf_index += 1
            _add_count_trigger(doc, "ZAIWF%02d-G" % wf_index, name, team,
                               wf_building, amount, op, weight, side,
                               GROUND_LADDER_DIFFICULTY)
            added += 1
        for tier, (amount, op, weight, main, extra) in enumerate(BARRACKS_TIERS, 1):
            team = "ZAI-BR-%s%d" % (prefix, tier)
            name = "ZAI %s Barracks T%d" % (faction, tier)
            _add_ground_team(doc, team, name,
                             [(main, infantry), (extra, infantry_support)])
            br_index += 1
            _add_count_trigger(doc, "ZAIBR%02d-G" % br_index, name, team,
                               br_building, amount, op, weight, side,
                               GROUND_LADDER_DIFFICULTY)
            added += 1
    return added


def add_ground_unit_ladders(doc: Aimd) -> int:
    """Terror-drone (Soviet) and Master-mind (Yuri) war-factory ladders.

    Eight teams, one bracket each; the condition amount is the bracket number,
    never the drone/mind count.
    """
    _add_script(doc, FN_GROUND_SCRIPT, FN_GROUND_ACTIONS)
    added = 0
    for index, (team, bracket, op, units, weight) in enumerate(DRONE_TIERS, 1):
        name = "ZAI Soviet Terror Drone T%d" % index
        _add_ground_team(doc, team, name, [(units, DRONE_UNIT)],
                         base=DRONE_TEAM_BASE, script=FN_GROUND_SCRIPT)
        _add_count_trigger(doc, "ZAIDRN%02d-G" % index, name, team,
                           DRONE_OBJECT, bracket, op, weight, DRONE_SIDE,
                           GROUND_LADDER_DIFFICULTY)
        added += 1
    for index, (team, bracket, op, units, weight) in enumerate(MIND_TIERS, 1):
        name = "ZAI Yuri Master Mind T%d" % index
        _add_ground_team(doc, team, name, [(units, MIND_UNIT)],
                         base=MIND_TEAM_BASE, script=FN_GROUND_SCRIPT)
        _add_count_trigger(doc, "ZAIMND%02d-G" % index, name, team,
                           MIND_OBJECT, bracket, op, weight, MIND_SIDE,
                           GROUND_LADDER_DIFFICULTY)
        added += 1
    return added


def add_siege_chopper_ladder(doc: Aimd, log: list[str]) -> int:
    """Soviet SCHP tiers: 1/2/3+ war factories -> 6/12/20 aircraft.

    The bracket (1/2/3) is the condition amount, never the aircraft count.
    The 3+ row uses ``>=3`` because the section's max_count is 12, so the
    single comparator cannot spill into the 1- and 2-factory tiers.

    The two retail SChop teams this ladder clones (``07C3092C-G``,
    ``07C460CC-G``) keep their TeamType and TaskForce because the clone needs
    them, but their own trigger rows are retired: retail pulls them up with
    ``07C4853C-G``/``07C30A5C-G`` and they run ``07C48DBC-G``/``07C3188C-G``,
    which open on the same 54/53/47 arrival actions and park the choppers at
    home.  Deleting only the triggers leaves the TeamTypes registered, so
    nothing else that looks a team up by id breaks.
    """
    _add_script(doc, HELI_SCRIPT, _heli_actions())
    dropped = _drop_team_triggers(doc, ["07C3092C-G", "07C460CC-G"])
    added = 0
    for index, (team, bracket, op, units, weight) in enumerate(HELI_TIERS, 1):
        name = "ZAI Soviet Siege Chopper T%d" % index
        _add_ground_team(doc, team, name, [(units, "SCHP")],
                         base=HELI_BASE_TEAM, script=HELI_SCRIPT)
        _add_count_trigger(doc, "ZAIHELI%02d-G" % index, name, team,
                           HELI_OBJECT, bracket, op, weight, HELI_SIDE,
                           GROUND_LADDER_DIFFICULTY)
        added += 1
    log.append("siege chopper ladder: %d tiers (6/12/20 SCHP), %d retail "
               "trigger(s) retired" % (added, dropped))
    return added


def add_spy_team(doc: Aimd, log: list[str]) -> int:
    """One Alliance spy, gated on the house owning at least one battle lab.

    GATECH is also SPY's own prerequisite, so the team cannot reserve a slot
    before the tech building exists.  The TaskForce is a dedicated 1-SPY copy:
    every retail spy team shares the same TaskForce, and reusing it would make
    the ladder contract ambiguous.
    """
    if SPY_BASE_TEAM not in doc.list_ids("TeamTypes"):
        raise SystemExit("spy clone base %s missing" % SPY_BASE_TEAM)
    _add_script(doc, SPY_SCRIPT, _spy_actions())
    if SPY_TEAM not in doc.list_ids("TeamTypes"):
        doc.clone_section(SPY_BASE_TEAM, SPY_TEAM)
        doc.add_list_id("TeamTypes", SPY_TEAM)
    tf = _dedicated_tf(doc, SPY_TEAM, "ZAI-SPY-TF", "ZAI Spy Team")
    doc.set_taskforce_units(tf, [(1, "SPY")])
    doc.set_value(SPY_TEAM, "Name", "ZAI Spy - Factory Barracks Power")
    doc.set_value(SPY_TEAM, "TaskForce", tf)
    doc.set_value(SPY_TEAM, "Script", SPY_SCRIPT)
    doc.set_value(SPY_TEAM, "Max", "1")
    doc.set_value(SPY_TEAM, "Aggressive", "no")
    doc.set_value(SPY_TEAM, "Suicide", "no")
    doc.set_value(SPY_TEAM, "AvoidThreats", "yes")
    doc.set_value(SPY_TEAM, "IsBaseDefense", "no")
    doc.set_value(SPY_TEAM, "Group", "-1")
    _drop_team_triggers(doc, [SPY_TEAM])
    _add_count_trigger(doc, "ZAISPY01-G", "ZAI Spy - Factory Barracks Power",
                       SPY_TEAM, SPY_OBJECT, 1, ">=", SPY_WEIGHT, SPY_SIDE,
                       GROUND_LADDER_DIFFICULTY)
    log.append("spy team: 1 SPY, GATECH >=1, script %s" % SPY_SCRIPT)
    return 1


def add_battle_fort_team(doc: Aimd, log: list[str]) -> int:
    """GATECH-gated Battle Fort squad (1 BFRT + 5 GGI).

    The GATECH row is what stops the draw before the Battle Fort is buildable;
    the TeamType flags stay here because the squad left FN_TEAMS and would
    otherwise lose Loadable/Aggressive on the next rebuild.
    """
    if BF_TEAM not in doc.list_ids("TeamTypes"):
        raise SystemExit("battle fort team %s missing" % BF_TEAM)
    tf = _dedicated_tf(doc, BF_TEAM, "ZAI-FN-TF-" + BF_TEAM)
    doc.set_taskforce_units(
        tf, [(1, "BFRT"), (5, "GGI")])
    doc.set_value(BF_TEAM, "Script", BF_LOAD_SCRIPT)
    doc.set_value(BF_TEAM, "Max", "1")
    doc.set_value(BF_TEAM, "IsBaseDefense", "no")
    for flag, value in FN_TEAM_FLAGS.get(BF_TEAM, ()):
        doc.set_value(BF_TEAM, flag, value)
    _drop_team_triggers(doc, [BF_TEAM])
    _add_count_trigger(doc, "ZAIBF01-G", "ZAI Battle Fort", BF_TEAM,
                       "GATECH", 1, ">=", 1000.0, "1", (1, 1, 1))
    log.append("battle fort team: BFRT x1, GATECH >=1, script %s"
               % BF_LOAD_SCRIPT)
    return 1


def add_function_teams(doc: Aimd, log: list[str]) -> int:
    """Ten single-purpose teams: target-priority squads + vehicle assault."""
    _add_script(doc, FN_SCRIPT, FN_ACTIONS)
    for sid, actions in ((BF_LOAD_SCRIPT, BF_LOAD_ACTIONS),
                         (UNLOAD_SCRIPT, UNLOAD_ACTIONS)):
        _add_script(doc, sid, actions)
    teams = [row[0] for row in FN_TEAMS]
    missing = [team for team in teams if team not in doc.list_ids("TeamTypes")]
    if missing:
        raise SystemExit("function teams missing: %r" % missing)
    # 06BC27CC-G also carries the retail "Nation Cuban vs Soviet" row; it stays
    # so Cuba keeps the 500-weight alert the nationality pinning expects.
    nation = frozenset(row[0] for row in NATION_TRIGGERS)
    dropped = _drop_team_triggers(doc, teams, keep=nation)
    added = 0
    for index, (team, script, side, weight, units) in enumerate(FN_TEAMS, 1):
        tf = _dedicated_tf(doc, team, "ZAI-FN-TF-" + team,
                           "ZAI Function %s" % team)
        doc.set_taskforce_units(tf, list(units))
        doc.set_value(team, "TaskForce", tf)
        doc.set_value(team, "Script", script)
        doc.set_value(team, "Max", "1")
        for flag, value in FN_TEAM_FLAGS.get(team, ()):
            doc.set_value(team, flag, value)
        if tf in TF_RENAMES:
            doc.set_value(tf, "Name", TF_RENAMES[tf])
        _add_plain_trigger(doc, "ZAIFN%02d-G" % index, "ZAI Function %d" % index,
                           team, weight, side, tech_level=FN_TECH_LEVEL,
                           difficulty=FN_DIFFICULTY,
                           owner=FN_OWNERS.get(team, "<all>"))
        added += 1
    log.append("function teams: %d rebuilt, %d old triggers dropped"
               % (added, dropped))
    return added


def add_bunker_team(doc: Aimd, log: list[str]) -> int:
    """Rebuild the retail Soviet Siege Bunker squad as a 10-conscript garrison.

    The TeamType, TaskForce and Script are retail assets: only the trigger is
    replaced.  Action 63 sends a full squad into the bunker; the engine starts
    scripts only once the TaskForce is full, so all 10 E2 must exist first.
    One ``>=1`` row covers 1-12 bunkers -- retail's ``==1``/``==2`` left every
    house with 3+ bunkers without a trigger.
    """
    if BUNKER_TEAM not in doc.list_ids("TeamTypes"):
        raise SystemExit("bunker team %s missing" % BUNKER_TEAM)
    _drop_team_triggers(doc, [BUNKER_TEAM])
    tf = _dedicated_tf(doc, BUNKER_TEAM, "ZAI-FN-TF-" + BUNKER_TEAM)
    doc.set_taskforce_units(tf, [(10, "E2")])
    doc.set_value(BUNKER_TEAM, "Script", BUNKER_SCRIPT)
    doc.set_value(BUNKER_TEAM, "Max", "1")
    doc.set_value(BUNKER_TEAM, "IsBaseDefense", "no")
    _add_count_trigger(doc, "ZAIBUNK01-G", "ZAI Bunker Garrison", BUNKER_TEAM,
                       "NABNKR", 1, ">=", 1000.0, "2", (1, 1, 1))
    log.append("bunker team rebuilt: 10 E2, script %s, trigger ZAIBUNK01-G"
               % BUNKER_SCRIPT)
    return 1


def disable_ytnk_recruiters(doc: Aimd, log: list[str]) -> int:
    """Stop the two YTNK-hungry recruiters from taking a freed bunker tank.

    The bunker team's ``AreTeamMembersRecruitable=no`` only covers members:
    action 61 detaches the tank before it installs, and a destroyed bunker
    clears the link and contacts, so from the next frame the tank is a
    teamless candidate again.  Relying on the team-level flags alone is not
    enough; these are the only ``Recruiter=yes`` teams whose TaskForce names
    YTNK, so switching their own recruiter off keeps released tanks on guard
    without touching the engine.
    """
    changed = 0
    for team in YTNK_RECRUITERS:
        if team not in doc.list_ids("TeamTypes"):
            raise SystemExit("YTNK recruiter team %s missing" % team)
        if (doc.get(team, "Recruiter") or "").strip().lower() != "no":
            doc.set_value(team, "Recruiter", "no")
            changed += 1
    log.append("ytnk recruiters disabled: %s" % ", ".join(YTNK_RECRUITERS))
    return changed


def add_tank_bunker_team(doc: Aimd, log: list[str]) -> int:
    """One Yuri Gattling Tank that drives into a tank bunker (action 61).

    No retail team exists, so the TeamType is cloned from the Soviet bunker
    squad (same TeamType shape) and a dedicated one-unit TaskForce is written.
    ``clone_section`` only copies the section body -- both registries must be
    updated by hand.
    """
    if TANKBUNKER_TEAM not in doc.list_ids("TeamTypes"):
        doc.clone_section("0610813C-G", TANKBUNKER_TEAM)
        doc.add_list_id("TeamTypes", TANKBUNKER_TEAM)
    _add_script(doc, TANKBUNKER_SCRIPT, TANKBUNKER_ACTIONS)
    doc.set_value(TANKBUNKER_TEAM, "Name", "Yuri Gattling Tank Bunker")
    doc.set_value(TANKBUNKER_TEAM, "Script", TANKBUNKER_SCRIPT)
    # Four squads at once: the trigger's weight (1000) relaunches the type as
    # soon as a squad is gone -- action 61 detaches the tank, the emptied
    # once-full team is destroyed on the next update, and its slot frees.
    # Four of the house's sixteen TotalAITeamCap slots keep several bunkers
    # filling at a time; Max=10 starved every other ladder.
    doc.set_value(TANKBUNKER_TEAM, "Max", "4")
    doc.set_value(TANKBUNKER_TEAM, "IsBaseDefense", "no")
    # Keep the one tank: the cloned retail team carries
    # AreTeamMembersRecruitable=yes, so another Yuri team could recruit the
    # YTNK the moment it joins; this squad would then stay at 0/1 and never
    # run its enter-bunker script.
    doc.set_value(TANKBUNKER_TEAM, "AreTeamMembersRecruitable", "no")
    if TANKBUNKER_TF not in doc.list_ids("TaskForces"):
        doc.add_section(TANKBUNKER_TF, [
            "[%s]\r\n" % TANKBUNKER_TF,
            "Name=1 Yuri Gattling Tank\r\n",
            "0=1,YTNK\r\n",
            "Group=-1\r\n",
        ])
        doc.add_list_id("TaskForces", TANKBUNKER_TF)
    doc.set_value(TANKBUNKER_TEAM, "TaskForce", TANKBUNKER_TF)
    _drop_team_triggers(doc, [TANKBUNKER_TEAM])
    _add_count_trigger(doc, "ZAITBNK01-G", "ZAI Yuri Tank Bunker",
                       TANKBUNKER_TEAM, "NATBNK", 1, ">=", 1000.0, "3",
                       (1, 1, 1))
    log.append("tank bunker team added: 1 YTNK, script %s, trigger ZAITBNK01-G"
               % TANKBUNKER_SCRIPT)
    return 1


def _air_ladder(doc: Aimd) -> dict[str, dict]:
    """ORCA teams per owned-airfield count (1-12): ``teams/planes/pads``."""
    team_ids = set(doc.list_ids("TeamTypes"))
    out: dict[str, dict] = {}
    for count in range(1, 13):
        teams = [team for team, _planes, _diff, rows in ORCA_LADDER
                 if team in team_ids and doc.get(team, "Max") == "1"
                 and any(_cond_matches(amount, op, count) for amount, op in rows)]
        if not teams:
            continue
        planes = sum(size for team, size, _diff, _rows in ORCA_LADDER
                     if team in teams)
        out[str(count)] = {"teams": teams, "planes": planes, "pads": 4 * count}
    return out


def _check_units(problems: list[str], doc: Aimd, team: str, want) -> None:
    tf = doc.get(team, "TaskForce", "")
    got = doc.taskforce_units(tf)
    expected = [(int(count), unit) for count, unit in want]
    if got != expected:
        problems.append("%s TaskForce units %r (want %r)"
                        % (team, got, expected))


def _check_script_steps(problems: list[str], doc: Aimd, sid: str, want) -> None:
    got = doc.script_steps(sid)
    expected = [(int(action), int(argument)) for action, argument in want]
    if got != expected:
        problems.append("%s steps %r (want %r)" % (sid, got, expected))


def _check_trigger(problems: list[str], key: str, tokens, team: str, side: str,
                   condition: str, obj: str, mask: str, weight: float,
                   difficulty: str, tech_level: str = "1",
                   owner: str = "<all>") -> None:
    """Validate one generated ladder row field by field."""
    if tokens is None:
        problems.append("missing trigger %s" % key)
        return
    if len(tokens) < 18:
        problems.append("%s has %d tokens" % (key, len(tokens)))
        return
    checks = (
        ("Team1", tokens[1].strip(), team),
        ("owner", tokens[2].strip(), owner),
        ("TechLevel", tokens[3].strip(), tech_level),
        ("condition", tokens[4].strip(), condition),
        ("object", tokens[5].strip(), obj),
        ("mask", tokens[6].strip(), mask),
        ("side", tokens[12].strip(), side),
        ("Team2", tokens[14].strip(), "<none>"),
        ("difficulty", "".join(tokens[15:18]), difficulty),
    )
    for label, got, want in checks:
        if got != want:
            problems.append("%s %s %r (want %r)" % (key, label, got, want))
    try:
        if [float(tokens[i]) for i in (7, 8, 9)] != [float(weight)] * 3:
            problems.append("%s weights %r (want %r)"
                            % (key, tokens[7:10], [weight] * 3))
    except ValueError:
        problems.append("%s weights are not numeric: %r" % (key, tokens[7:10]))


def assert_aimd(doc: Aimd, air: dict[str, bool], max_bases: int) -> dict:
    problems = []
    tf_ids = set(doc.list_ids("TaskForces"))
    team_ids = set(doc.list_ids("TeamTypes"))
    script_ids = set(doc.list_ids("ScriptTypes"))

    for team in team_ids:
        tf = doc.get(team, "TaskForce")
        script = doc.get(team, "Script")
        if tf not in tf_ids:
            problems.append("%s references missing TaskForce %r" % (team, tf))
        if script not in script_ids:
            problems.append("%s references missing Script %r" % (team, script))
        if tf in tf_ids and not doc.taskforce_units(tf):
            problems.append("%s has an empty TaskForce %s" % (team, tf))

    mixed = []
    for tf in tf_ids:
        units = doc.taskforce_units(tf)
        flags = {_is_air(u, air) for _, u in units}
        if len(flags) > 1:
            mixed.append(tf)
    if mixed != [TRANSPORT_TF]:
        problems.append("mixed TaskForces: %r (only %s is allowed)" % (sorted(mixed), TRANSPORT_TF))

    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) < 18:
            problems.append("%s has %d tokens" % (trig["key"], len(tokens)))
            continue
        if tokens[1].strip() not in team_ids:
            problems.append("%s references missing Team1 %r" % (trig["key"], tokens[1]))
        if tokens[14].strip() not in ("<none>", "") and tokens[14].strip() not in team_ids:
            problems.append("%s references missing Team2 %r" % (trig["key"], tokens[14]))
        if trig["key"].startswith("ZAI-AIR-") and tokens[14].strip() != "<none>":
            problems.append("%s clone must not inherit Team2" % trig["key"])

    if DECAP_SCRIPT not in script_ids:
        problems.append("missing %s" % DECAP_SCRIPT)
    else:
        actions = doc.script_actions(DECAP_SCRIPT)
        if actions != [int(a) for a, _ in DECAP_ACTIONS]:
            problems.append("%s actions %r" % (DECAP_SCRIPT, actions))

    for sid, actions in _air_script_actions().items():
        if sid not in script_ids:
            problems.append("missing %s" % sid)
        elif doc.script_actions(sid) != [int(a) for a, _ in actions]:
            problems.append("%s actions %r" % (sid, doc.script_actions(sid)))

    orca_scripts = {
        doc.get(team, "Script") for team in team_ids
        if doc.get(team, "Max") == "1"
        and "ORCA" in {unit for _, unit in _team_units(doc, team)}
    }
    for sid in (AIR_KEY_SCRIPT, AIR_CY_SCRIPT):
        if sid not in orca_scripts:
            problems.append("missing ORCA team with script %s" % sid)

    for sid, actions in SIEGE_SCRIPTS.items():
        if sid not in script_ids:
            problems.append("missing %s" % sid)
        elif doc.script_actions(sid) != [int(a) for a, _ in actions]:
            problems.append("%s actions %r" % (sid, doc.script_actions(sid)))
    siege_teams = [team for team in team_ids if team.startswith("ZAI-SIEGE-")]
    if len(siege_teams) != len(SIEGE_TEAMS):
        problems.append("expected %d siege teams, found %d"
                        % (len(SIEGE_TEAMS), len(siege_teams)))
    for team in siege_teams:
        if doc.get(team, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") not in SIEGE_SCRIPTS:
            problems.append("%s script %r" % (team, doc.get(team, "Script")))

    if V3_SCRIPT not in script_ids:
        problems.append("missing %s" % V3_SCRIPT)
    elif doc.script_actions(V3_SCRIPT) != [int(a) for a, _ in _v3_actions()]:
        problems.append("%s actions %r" % (V3_SCRIPT, doc.script_actions(V3_SCRIPT)))
    if V3_TEAM not in team_ids:
        problems.append("missing V3 team %s" % V3_TEAM)
    else:
        if doc.get(V3_TEAM, "Max") != "2":
            problems.append("%s Max %r (want 2)" % (V3_TEAM, doc.get(V3_TEAM, "Max")))
        if doc.get(V3_TEAM, "Script") != V3_SCRIPT:
            problems.append("%s script %r" % (V3_TEAM, doc.get(V3_TEAM, "Script")))

    mcv = [t for t in team_ids if doc.get(t, "Script") == MCV_SCRIPT]
    if len(mcv) != 3:
        problems.append("expected 3 MCV teams, found %d" % len(mcv))
    for team in mcv:
        if doc.get(team, "Max") != "1":
            problems.append("%s MCV Max != 1" % team)
    # The expansion cap lives in these three rows and nowhere else: the mask's
    # low word is the amount and the next word is the operator (`0` = `<`).
    # A regression to a wider mask silently raises the cap, and a wrong length
    # makes the whole trigger vanish at load (parse_ai_trigger_comparison
    # returns None), which reads in game as "the AI simply stops expanding".
    expansions = [t for t in doc.triggers() if t["key"].upper().startswith("ZAIEXP")]
    if max_bases <= 1:
        # One yard is the whole allowance: the retail `== 0` rescue rows own the
        # rebuild, and an expansion row would only duplicate them.
        if expansions:
            problems.append(
                "max_bases <= 1 must ship no expansion triggers, found %r"
                % [t["key"] for t in expansions])
    else:
        expected_expand_mask = "%02x00000000000000" % max_bases + "0" * 48
        for trigger in expansions:
            tokens = trigger["tokens"]
            if len(tokens) < 7 or tokens[6].strip().lower() != expected_expand_mask:
                problems.append(
                    "%s mask %r, expected %s (base count < %d)"
                    % (trigger["key"], tokens[6] if len(tokens) > 6 else None,
                       expected_expand_mask, max_bases))
        if len(expansions) != 3:
            problems.append("expected 3 ZAIEXP expansion triggers, found %d" % len(expansions))

    sw = [t for t in team_ids if any(a in (55, 56, 57) for a in doc.script_actions(doc.get(t, "Script", "")))]
    if len(sw) < 9:
        problems.append("expected >=9 superweapon teams, found %d" % len(sw))

    # Airport aircraft must not run the decap script: its opening action 53
    # ("gather outside the enemy base") never completes for aircraft, so the
    # team hovers at the gather cell and never reaches the attack actions.
    # Headless 1v7 capture: four ORCA hovered from step 1377 to 4531 with no
    # target and no shot.  Retail aircraft scripts attack the house's quarry.
    air_decap = []
    for team in team_ids:
        names = {unit for _, unit in _team_units(doc, team)}
        if names & AIRPORT_AIRCRAFT and doc.get(team, "Script") == DECAP_SCRIPT:
            air_decap.append(team)
    if air_decap:
        problems.append("airport aircraft must keep retail scripts: %s"
                        % ", ".join(sorted(air_decap)[:5]))

    # Pads are a hard limit: an AirportBound aircraft with no pad crashes, so
    # every tier of the ORCA ladder must stay inside ``4 * airfields``.
    if _AIR_PADS <= 0:
        problems.append("air pads not initialised")

    triggers_by_key = {trig["key"]: trig["tokens"] for trig in doc.triggers()}

    for team, planes, diff, _rows in ORCA_LADDER:
        if team not in team_ids:
            problems.append("air ladder team %s missing" % team)
            continue
        if doc.get(team, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
        want_script = AIR_KEY_SCRIPT if planes == 4 else AIR_CY_SCRIPT
        if doc.get(team, "Script") != want_script:
            problems.append("%s script %r (want %s)"
                            % (team, doc.get(team, "Script"), want_script))
        _check_units(problems, doc, team, [(planes, "ORCA")])

    index = 0
    for building in AIR_DOCKS:
        for team, planes, diff, rows in ORCA_LADDER:
            for amount, op in rows:
                index += 1
                key = "ZAIAIR%02d-G" % index
                _check_trigger(problems, key, triggers_by_key.get(key), team,
                               AIR_LADDER_SIDE, "1", building,
                               _bitmask(amount, op), AIR_LADDER_WEIGHT, diff)

    for count in range(1, 13):
        active = [team for team, _p, _d, rows in ORCA_LADDER
                  if any(_cond_matches(amount, op, count) for amount, op in rows)]
        total = sum(planes for team, planes, _d, _r in ORCA_LADDER
                    if team in active)
        if total > 4 * count:
            problems.append("air ladder at %d airfields: %d planes over %d pads"
                            % (count, total, 4 * count))
        if count == 10 and total != 40:
            problems.append("air ladder at 10 airfields: %d planes (want 40)" % total)
        if 7 <= count <= 9 and "ZAI-AIR-12ORCA" in active:
            problems.append("12-ORCA team active at %d airfields" % count)
        if 5 <= count <= 6 and "ZAI-AIR-20ORCA" in active:
            problems.append("20-ORCA team active at %d airfields" % count)
        easy = [team for team, _p, diff, rows in ORCA_LADDER
                if (diff[0] == "1" or diff[1] == "1")
                and any(_cond_matches(amount, op, count) for amount, op in rows)]
        easy_planes = sum(planes for team, planes, _d, _r in ORCA_LADDER
                          if team in easy)
        want_easy = 4 if count <= 4 else 0
        if easy_planes != want_easy:
            problems.append("Easy/Normal ORCA at %d airfields: %d planes (want %d)"
                            % (count, easy_planes, want_easy))

    # Kirov / Disk tiers: the retail teams survive, only their TaskForces and
    # triggers change.  JUMPJET is the 30-Rocketeer function team.
    kirov_teams = [team for team in team_ids
                   if "ZEP" in {unit for _, unit in _team_units(doc, team)}]
    if len(kirov_teams) != len(KIROV_TIERS):
        problems.append("expected %d Kirov teams, found %d"
                        % (len(KIROV_TIERS), len(kirov_teams)))
    for index, (team, bracket, op, count, weight) in enumerate(KIROV_TIERS, 1):
        if team not in team_ids:
            problems.append("Kirov team %s missing" % team)
            continue
        _check_units(problems, doc, team, [(count, "ZEP")])
        if doc.get(team, "Max") != "2":
            problems.append("%s Kirov Max %r (want 2)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") != AIR_PWR_SCRIPT:
            problems.append("%s Kirov script %r (want %s)"
                            % (team, doc.get(team, "Script"), AIR_PWR_SCRIPT))
        key = "ZAIKIR%02d-G" % index
        _check_trigger(problems, key, triggers_by_key.get(key), team, KIROV_SIDE,
                       "1", KIROV_OBJECT, _bitmask(bracket, op), weight, "111")

    disk_teams = [team for team in team_ids
                  if "DISK" in {unit for _, unit in _team_units(doc, team)}]
    if len(disk_teams) != len(DISK_TIERS):
        problems.append("expected %d Disk teams, found %d"
                        % (len(DISK_TIERS), len(disk_teams)))
    for index, (team, bracket, op, count, weight) in enumerate(DISK_TIERS, 1):
        if team not in team_ids:
            problems.append("Disk team %s missing" % team)
            continue
        _check_units(problems, doc, team, [(count, "DISK")])
        if doc.get(team, "Max") != "2":
            problems.append("%s Disk Max %r (want 2)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") != AIR_PWR_SCRIPT:
            problems.append("%s Disk script %r (want %s)"
                            % (team, doc.get(team, "Script"), AIR_PWR_SCRIPT))
        key = "ZAIDISK%02d-G" % index
        _check_trigger(problems, key, triggers_by_key.get(key), team, DISK_SIDE,
                       "1", DISK_OBJECT, _bitmask(bracket, op), weight, "111")

    jumpjet = [team for team in team_ids
               if "JUMPJET" in {unit for _, unit in _team_units(doc, team)}]
    if len(jumpjet) != 1:
        problems.append("expected 1 Rocketeer team, found %d" % len(jumpjet))
    else:
        team = jumpjet[0]
        _check_units(problems, doc, team, [(30, "JUMPJET")])
        if doc.get(team, "Max") != "1":
            problems.append("%s Rocketeer Max %r (want 1)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") != DECAP_SCRIPT:
            problems.append("%s Rocketeer script %r (want %s)"
                            % (team, doc.get(team, "Script"), DECAP_SCRIPT))

    for team in team_ids:
        if "V3ROCKET" in {unit for _, unit in _team_units(doc, team)}:
            if doc.get(team, "Max") != "0":
                problems.append("%s V3ROCKET team Max %r (want 0; spawned missile)"
                                % (team, doc.get(team, "Max")))


    # --- cleanup: the deleted rows must really be gone --------------------
    trigger_rows = doc.triggers()
    trigger_keys = [trig["key"] for trig in trigger_rows]
    duplicates = sorted({key for key in trigger_keys if trigger_keys.count(key) > 1})
    if duplicates:
        problems.append("duplicate AITrigger keys: %r" % duplicates)
    by_key = {trig["key"]: trig["tokens"] for trig in trigger_rows}
    for team in DEAD_TEAMS:
        if team in team_ids:
            problems.append("dead team %s still registered" % team)
        if team in doc.starts:
            problems.append("dead team %s section still present" % team)
    for key in DEAD_TRIGGERS:
        if key in by_key:
            problems.append("dead trigger %s still present" % key)
    for tf in DEAD_TASKFORCES:
        if tf in tf_ids:
            problems.append("dead TaskForce %s still registered" % tf)
        if tf in doc.starts:
            problems.append("dead TaskForce %s section still present" % tf)

    # --- Korea's Black Eagles ---------------------------------------------
    if KOREA_TEAM not in team_ids:
        problems.append("missing Korea team %s" % KOREA_TEAM)
    else:
        if doc.get(KOREA_TEAM, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (KOREA_TEAM, doc.get(KOREA_TEAM, "Max")))
        if doc.get(KOREA_TEAM, "Script") != AIR_KEY_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (KOREA_TEAM, doc.get(KOREA_TEAM, "Script"), AIR_KEY_SCRIPT))
        korea_units = doc.taskforce_units(doc.get(KOREA_TEAM, "TaskForce", ""))
        if korea_units != [(4, "BEAG")]:
            problems.append("%s TaskForce units %r (want [(4, BEAG)])"
                            % (KOREA_TEAM, korea_units))
    korea = by_key.get(KOREA_TRIGGER)
    if korea is None:
        problems.append("missing Korea trigger %s" % KOREA_TRIGGER)
    elif len(korea) < 18:
        problems.append("%s has %d tokens" % (KOREA_TRIGGER, len(korea)))
    else:
        if korea[1].strip() != KOREA_TEAM:
            problems.append("%s Team1 %r (want %s)"
                            % (KOREA_TRIGGER, korea[1], KOREA_TEAM))
        if korea[2].strip() != "Alliance":
            problems.append("%s owner %r (want Alliance)" % (KOREA_TRIGGER, korea[2]))
        if korea[3].strip() != "1":
            problems.append("%s TechLevel %r (want 1)" % (KOREA_TRIGGER, korea[3]))
        if korea[4].strip() != "1" or korea[5].strip() != "GAAIRC":
            problems.append("%s condition %r/%r (want 1/GAAIRC)"
                            % (KOREA_TRIGGER, korea[4], korea[5]))
        if korea[6].strip() != _bitmask(1, ">="):
            problems.append("%s mask %r (want >=1)" % (KOREA_TRIGGER, korea[6]))
        if korea[12].strip() != "1":
            problems.append("%s side %r (want 1)" % (KOREA_TRIGGER, korea[12]))
        if korea[14].strip() != "<none>":
            problems.append("%s Team2 %r (want none)" % (KOREA_TRIGGER, korea[14]))
        if "".join(korea[15:18]) != "111":
            problems.append("%s difficulty %r (want 111)"
                            % (KOREA_TRIGGER, korea[15:18]))
        try:
            if [float(korea[i]) for i in (7, 8, 9)] != [KOREA_WEIGHT] * 3:
                problems.append("%s weights %r (want %r)"
                                % (KOREA_TRIGGER, korea[7:10], [KOREA_WEIGHT] * 3))
        except ValueError:
            problems.append("%s weights are not numeric: %r" % (KOREA_TRIGGER, korea[7:10]))

    # --- the seven existing teams retail never triggered ------------------
    for team, key, _name, cond, obj, weight, side, _donor in RECLAIMED_TEAMS:
        if team not in team_ids:
            problems.append("reclaimed team %s missing" % team)
            continue
        try:
            fieldable = int(doc.get(team, "Max", "0") or 0) > 0
        except ValueError:
            fieldable = False
        if not fieldable:
            problems.append("%s Max %r (reclaimed team must be fieldable)"
                            % (team, doc.get(team, "Max")))
        tokens = by_key.get(key)
        if tokens is None:
            problems.append("missing reclaimed trigger %s for %s" % (key, team))
            continue
        if len(tokens) < 18:
            problems.append("%s has %d tokens" % (key, len(tokens)))
            continue
        if tokens[1].strip() != team:
            problems.append("%s Team1 %r (want %s)" % (key, tokens[1], team))
        if tokens[3].strip() != RECLAIMED_TECH_LEVEL:
            problems.append("%s TechLevel %r (want %s)"
                            % (key, tokens[3], RECLAIMED_TECH_LEVEL))
        if tokens[4].strip() != cond or tokens[5].strip() != obj:
            problems.append("%s condition %r/%r (want %s/%s)"
                            % (key, tokens[4], tokens[5], cond, obj))
        if tokens[12].strip() != side:
            problems.append("%s side %r (want %s)" % (key, tokens[12], side))
        if tokens[14].strip() != "<none>":
            problems.append("%s Team2 %r (want none)" % (key, tokens[14]))
        if "".join(tokens[15:18]) != "111":
            problems.append("%s difficulty %r (want 111)" % (key, tokens[15:18]))
        try:
            if [float(tokens[i]) for i in (7, 8, 9)] != [weight] * 3:
                problems.append("%s weights %r (want %r)"
                                % (key, tokens[7:10], [weight] * 3))
        except ValueError:
            problems.append("%s weights are not numeric: %r" % (key, tokens[7:10]))

    # --- the six new teams built on the existing TaskForces --------------
    for team, tf, script, weight, side, owner, _base, key in RECLAIMED_NEW_TEAMS:
        if team not in team_ids:
            problems.append("new team %s missing" % team)
            continue
        expected_fields = (
            ("TaskForce", tf), ("Script", script), ("Max", "1"),
            ("Aggressive", "yes"), ("Suicide", "no"),
            ("IsBaseDefense", "no"), ("Group", "-1"),
        )
        for field, want in expected_fields:
            got = doc.get(team, field)
            if got != want:
                problems.append("%s %s %r (want %r)" % (team, field, got, want))
        if tf in tf_ids and not doc.taskforce_units(tf):
            problems.append("%s TaskForce %s is empty" % (team, tf))
        tokens = by_key.get(key)
        if tokens is None:
            problems.append("missing new-team trigger %s for %s" % (key, team))
            continue
        if len(tokens) < 18:
            problems.append("%s has %d tokens" % (key, len(tokens)))
            continue
        if tokens[1].strip() != team:
            problems.append("%s Team1 %r (want %s)" % (key, tokens[1], team))
        if tokens[2].strip() != owner:
            problems.append("%s owner %r (want %s)" % (key, tokens[2], owner))
        if tokens[3].strip() != RECLAIMED_TECH_LEVEL:
            problems.append("%s TechLevel %r (want %s)"
                            % (key, tokens[3], RECLAIMED_TECH_LEVEL))
        if tokens[4].strip() != "-1" or tokens[5].strip() != "<none>":
            problems.append("%s condition %r/%r (want -1/<none>)"
                            % (key, tokens[4], tokens[5]))
        if tokens[12].strip() != side:
            problems.append("%s side %r (want %s)" % (key, tokens[12], side))
        if tokens[14].strip() != "<none>":
            problems.append("%s Team2 %r (want none)" % (key, tokens[14]))
        if "".join(tokens[15:18]) != "111":
            problems.append("%s difficulty %r (want 111)" % (key, tokens[15:18]))
        try:
            if [float(tokens[i]) for i in (7, 8, 9)] != [weight] * 3:
                problems.append("%s weights %r (want %r)"
                                % (key, tokens[7:10], [weight] * 3))
        except ValueError:
            problems.append("%s weights are not numeric: %r" % (key, tokens[7:10]))

    # --- ground ladder: 21 teams and their count triggers -----------------
    wf_index = 0
    br_index = 0
    for side in ("1", "2", "3"):
        wf_building, br_building = GROUND_BUILDINGS[side]
        tank, support = GROUND_VEHICLES[side]
        infantry, infantry_support = GROUND_INFANTRY[side]
        prefix = GROUND_PREFIX[side]
        for tier, (amount, op, weight, main, extra) in enumerate(WAR_FACTORY_TIERS, 1):
            team = "ZAI-WF-%s%d" % (prefix, tier)
            wf_index += 1
            key = "ZAIWF%02d-G" % wf_index
            if team not in team_ids:
                problems.append("ground ladder team %s missing" % team)
            else:
                if doc.get(team, "Max") != "1":
                    problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
                if doc.get(team, "Script") != GROUND_LADDER_SCRIPT:
                    problems.append("%s script %r (want %s)"
                                    % (team, doc.get(team, "Script"), GROUND_LADDER_SCRIPT))
                _check_units(problems, doc, team, [(main, tank), (extra, support)])
            _check_trigger(problems, key, triggers_by_key.get(key), team, side,
                           "1", wf_building, _bitmask(amount, op), weight, "111")
        for tier, (amount, op, weight, main, extra) in enumerate(BARRACKS_TIERS, 1):
            team = "ZAI-BR-%s%d" % (prefix, tier)
            br_index += 1
            key = "ZAIBR%02d-G" % br_index
            if team not in team_ids:
                problems.append("ground ladder team %s missing" % team)
            else:
                if doc.get(team, "Max") != "1":
                    problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
                if doc.get(team, "Script") != GROUND_LADDER_SCRIPT:
                    problems.append("%s script %r (want %s)"
                                    % (team, doc.get(team, "Script"), GROUND_LADDER_SCRIPT))
                _check_units(problems, doc, team,
                             [(main, infantry), (extra, infantry_support)])
            _check_trigger(problems, key, triggers_by_key.get(key), team, side,
                           "1", br_building, _bitmask(amount, op), weight, "111")

    # --- war-factory unit ladders (terror drone / master mind) ------------
    if FN_GROUND_SCRIPT not in script_ids:
        problems.append("missing %s" % FN_GROUND_SCRIPT)
    elif doc.script_actions(FN_GROUND_SCRIPT) != [int(a) for a, _ in FN_GROUND_ACTIONS]:
        problems.append("%s actions %r"
                        % (FN_GROUND_SCRIPT, doc.script_actions(FN_GROUND_SCRIPT)))
    for prefix, tiers, unit, obj, side in (
        ("ZAIDRN", DRONE_TIERS, DRONE_UNIT, DRONE_OBJECT, DRONE_SIDE),
        ("ZAIMND", MIND_TIERS, MIND_UNIT, MIND_OBJECT, MIND_SIDE),
    ):
        for index, (team, bracket, op, units, weight) in enumerate(tiers, 1):
            if team not in team_ids:
                problems.append("unit ladder team %s missing" % team)
                continue
            if doc.get(team, "Max") != "1":
                problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
            if doc.get(team, "Script") != FN_GROUND_SCRIPT:
                problems.append("%s script %r (want %s)"
                                % (team, doc.get(team, "Script"), FN_GROUND_SCRIPT))
            _check_units(problems, doc, team, [(units, unit)])
            key = "%s%02d-G" % (prefix, index)
            _check_trigger(problems, key, triggers_by_key.get(key), team, side,
                           "1", obj, _bitmask(bracket, op), weight, "111")

    # --- Siege Chopper ladder (1/2/3+ war factories) ----------------------
    # A DeployToLand JumpJet never passes an arrival test (actions.rs:2458-2463),
    # so 54/53/47 in this script park the ladder at home forever.
    arrival = {"54", "53", "47"} & {action for action, _ in _heli_actions()}
    if arrival:
        problems.append("%s uses arrival-gated action(s) %s; a DeployToLand "
                        "JumpJet never completes them and the team stays home"
                        % (HELI_SCRIPT, ", ".join(sorted(arrival))))
    _check_script_steps(problems, doc, HELI_SCRIPT, _heli_actions())
    for index, (team, bracket, op, units, weight) in enumerate(HELI_TIERS, 1):
        if team not in team_ids:
            problems.append("Siege Chopper team %s missing" % team)
            continue
        if doc.get(team, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") != HELI_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (team, doc.get(team, "Script"), HELI_SCRIPT))
        _check_units(problems, doc, team, [(units, "SCHP")])
        key = "ZAIHELI%02d-G" % index
        _check_trigger(problems, key, triggers_by_key.get(key), team, HELI_SIDE,
                       "1", HELI_OBJECT, _bitmask(bracket, op), weight, "111")

    # --- spy team (GATECH >=1) --------------------------------------------
    _check_script_steps(problems, doc, SPY_SCRIPT, _spy_actions())
    if SPY_TEAM not in team_ids:
        problems.append("spy team %s missing" % SPY_TEAM)
    else:
        if doc.get(SPY_TEAM, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (SPY_TEAM, doc.get(SPY_TEAM, "Max")))
        if doc.get(SPY_TEAM, "Script") != SPY_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (SPY_TEAM, doc.get(SPY_TEAM, "Script"), SPY_SCRIPT))
        _check_units(problems, doc, SPY_TEAM, [(1, "SPY")])
    _check_trigger(problems, "ZAISPY01-G", triggers_by_key.get("ZAISPY01-G"),
                   SPY_TEAM, SPY_SIDE, "1", SPY_OBJECT, _bitmask(1, ">="),
                   SPY_WEIGHT, "111")

    # --- pure-function teams ----------------------------------------------
    if FN_SCRIPT not in script_ids:
        problems.append("missing %s" % FN_SCRIPT)
    elif doc.script_actions(FN_SCRIPT) != [int(a) for a, _ in FN_ACTIONS]:
        problems.append("%s actions %r" % (FN_SCRIPT, doc.script_actions(FN_SCRIPT)))
    for sid, actions in ((BF_LOAD_SCRIPT, BF_LOAD_ACTIONS),
                         (UNLOAD_SCRIPT, UNLOAD_ACTIONS)):
        if sid not in script_ids:
            problems.append("missing %s" % sid)
        elif doc.script_actions(sid) != [int(a) for a, _ in actions]:
            problems.append("%s actions %r" % (sid, doc.script_actions(sid)))
    for index, (team, script, side, weight, units) in enumerate(FN_TEAMS, 1):
        if team not in team_ids:
            problems.append("function team %s missing" % team)
            continue
        if doc.get(team, "Max") != "1":
            problems.append("%s Max %r (want 1)" % (team, doc.get(team, "Max")))
        if doc.get(team, "Script") != script:
            problems.append("%s script %r (want %s)"
                            % (team, doc.get(team, "Script"), script))
        _check_units(problems, doc, team, list(units))
        key = "ZAIFN%02d-G" % index
        _check_trigger(problems, key, triggers_by_key.get(key), team, side,
                       "-1", "<none>", ALWAYS_MASK, weight, "111",
                       owner=FN_OWNERS.get(team, "<all>"))

    # --- Battle Fort (GATECH-gated) ---------------------------------------
    if BF_TEAM not in team_ids:
        problems.append("battle fort team %s missing" % BF_TEAM)
    else:
        if doc.get(BF_TEAM, "Script") != BF_LOAD_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (BF_TEAM, doc.get(BF_TEAM, "Script"),
                               BF_LOAD_SCRIPT))
        if doc.get(BF_TEAM, "Max") != "1":
            problems.append("%s Max %r (want 1)"
                            % (BF_TEAM, doc.get(BF_TEAM, "Max")))
        _check_units(problems, doc, BF_TEAM,
                     [(1, "BFRT"), (5, "GGI")])
    _check_trigger(problems, "ZAIBF01-G", triggers_by_key.get("ZAIBF01-G"),
                   BF_TEAM, "1", "1", "GATECH", _bitmask(1, ">="), 1000.0,
                   "111")

    # --- bunker garrison ---------------------------------------------------
    if BUNKER_SCRIPT not in script_ids:
        problems.append("missing %s" % BUNKER_SCRIPT)
    elif doc.script_actions(BUNKER_SCRIPT) != [int(a) for a, _ in BUNKER_ACTIONS]:
        problems.append("%s actions %r"
                        % (BUNKER_SCRIPT, doc.script_actions(BUNKER_SCRIPT)))
    if BUNKER_TEAM not in team_ids:
        problems.append("bunker team %s missing" % BUNKER_TEAM)
    else:
        if doc.get(BUNKER_TEAM, "Script") != BUNKER_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (BUNKER_TEAM, doc.get(BUNKER_TEAM, "Script"), BUNKER_SCRIPT))
        if doc.get(BUNKER_TEAM, "Max") != "1":
            problems.append("%s Max %r (want 1)"
                            % (BUNKER_TEAM, doc.get(BUNKER_TEAM, "Max")))
        _check_units(problems, doc, BUNKER_TEAM, [(10, "E2")])
    _check_trigger(problems, "ZAIBUNK01-G", triggers_by_key.get("ZAIBUNK01-G"),
                   BUNKER_TEAM, "2", "1", "NABNKR", _bitmask(1, ">="), 1000.0, "111")

    # --- Yuri tank bunker --------------------------------------------------
    if TANKBUNKER_SCRIPT not in script_ids:
        problems.append("missing %s" % TANKBUNKER_SCRIPT)
    elif doc.script_actions(TANKBUNKER_SCRIPT) != [int(a) for a, _ in TANKBUNKER_ACTIONS]:
        problems.append("%s actions %r"
                        % (TANKBUNKER_SCRIPT, doc.script_actions(TANKBUNKER_SCRIPT)))
    if TANKBUNKER_TEAM not in team_ids:
        problems.append("tank bunker team %s missing" % TANKBUNKER_TEAM)
    else:
        if doc.get(TANKBUNKER_TEAM, "Script") != TANKBUNKER_SCRIPT:
            problems.append("%s script %r (want %s)"
                            % (TANKBUNKER_TEAM,
                               doc.get(TANKBUNKER_TEAM, "Script"),
                               TANKBUNKER_SCRIPT))
        if doc.get(TANKBUNKER_TEAM, "Max") != "4":
            problems.append("%s Max %r (want 4)"
                            % (TANKBUNKER_TEAM, doc.get(TANKBUNKER_TEAM, "Max")))
        if doc.get(TANKBUNKER_TEAM, "AreTeamMembersRecruitable") != "no":
            problems.append("%s AreTeamMembersRecruitable %r (want no)"
                            % (TANKBUNKER_TEAM,
                               doc.get(TANKBUNKER_TEAM, "AreTeamMembersRecruitable")))
        _check_units(problems, doc, TANKBUNKER_TEAM, [(1, "YTNK")])
    _check_trigger(problems, "ZAITBNK01-G", triggers_by_key.get("ZAITBNK01-G"),
                   TANKBUNKER_TEAM, "3", "1", "NATBNK", _bitmask(1, ">="),
                   1000.0, "111")
    for team in YTNK_RECRUITERS:
        if team in team_ids and (doc.get(team, "Recruiter") or "").strip().lower() != "no":
            problems.append("%s Recruiter %r (want no)"
                            % (team, doc.get(team, "Recruiter")))

    normal = 0
    for trig in doc.triggers():
        tokens = trig["tokens"]
        if len(tokens) >= 18 and tokens[4].strip() == "4" and tokens[8] != tokens[7]:
            problems.append("%s condition-4 floor not pinned" % trig["key"])
        if len(tokens) >= 18 and tokens[7] == "5000.000000":
            normal += 1

    if problems:
        raise SystemExit("aimd assertions failed:\n  " + "\n  ".join(problems[:20]))
    return {
        "taskforces": len(tf_ids),
        "teamtypes": len(team_ids),
        "scripttypes": len(script_ids),
        "aitriggers": len(doc.triggers()),
        "mixed_taskforces": mixed,
        "mcv_teams": len(mcv),
        "superweapon_teams": len(sw),
        "decap_actions": [int(a) for a, _ in DECAP_ACTIONS],
        "max_bases": max_bases,
        "5000_triggers": normal,
    }


def build_aimd(retail_text: str, max_bases: int) -> tuple[str, dict, list[str]]:
    doc = Aimd(retail_text)
    log: list[str] = []
    # rulesmd is needed for the air/ground split; caller passes it via a
    # module-level hook to keep this function's signature small.
    air = _RULES_AIR
    if not air:
        raise SystemExit("rules air classification not initialised")
    add_decap_script(doc)
    add_air_scripts(doc)
    split = split_mixed_taskforces(doc, air, log)
    ground = boost_ground_teams(doc, air, log)
    boost_air_teams(doc, air, log)
    assigned = assign_attack_scripts(doc, air, log)
    siege = add_siege_teams(doc)
    v3 = add_v3_team(doc)
    pruned = prune_dead_weight(doc, log)
    reclaimed = add_reclaimed_teams(doc, log)
    # Ladders run after the prune: retired teams must be gone before a shared
    # TaskForce can be treated as exclusive.
    air_ladder = add_air_ladder(doc, air, log)
    heavy_ladder = add_heavy_air_ladder(doc, air, log)
    ground_ladder = add_ground_ladder(doc)
    ground_units = add_ground_unit_ladders(doc)
    functions = add_function_teams(doc, log)
    add_battle_fort_team(doc, log)
    # 必须在 assign_attack_scripts 之后：否则零售脚本 06109AFC-G 会被改回 ZAIATK-CY。
    add_bunker_team(doc, log)
    add_tank_bunker_team(doc, log)
    disable_ytnk_recruiters(doc, log)
    heli = add_siege_chopper_ladder(doc, log)
    spy = add_spy_team(doc, log)
    mcv_added = add_mcv_expand_triggers(doc, max_bases)
    pinned = pin_nation_triggers(doc)
    floors = pin_condition4_floors(doc)
    always = add_always_triggers(doc)
    counters = add_counter_triggers(doc)
    log.append("split=%d ground=%d assigned=%d siege=%d v3=%d mcv=%d nation=%d cond4=%d always=%d counter=%d" % (
        split, ground, assigned, siege, v3, mcv_added, pinned, floors, always, counters))
    log.append("ladders: air=%d heavy=%d ground=%d ground_units=%d functions=%d "
               "heli=%d spy=%d"
               % (air_ladder, heavy_ladder, ground_ladder, ground_units, functions,
                  heli, spy))
    stats = assert_aimd(doc, air, max_bases)
    stats["ground_scaled"] = ground
    stats["siege_teams"] = siege
    stats["v3_teams"] = v3
    stats["pruned"] = pruned
    stats["reclaimed"] = reclaimed
    stats["air_ladder"] = _air_ladder(doc)
    return doc.text(), stats, log


# Set by the rules builder before build_aimd() is called.  Keeping it a module
# global avoids threading a large rules parser through every helper.
_RULES_AIR: dict[str, bool] = {}

#: Airport aircraft a house can hold (airfields x 4 pads); set by the rules
#: builder, which knows `AIBuildCounts`.
_AIR_PADS = 0


def set_air_pads(pads: int) -> None:
    global _AIR_PADS
    _AIR_PADS = pads


def set_rules_air(air: dict[str, bool]) -> None:
    global _RULES_AIR
    _RULES_AIR = air


def main(argv=None) -> int:
    """Explain that this module is a library, not a standalone build command.

    ``build_mass_skirmish.py`` imports this file and calls ``build_aimd``; there
    is nothing to build from here, and a silent exit 0 on ``--help``/no args
    would look like a successful run.
    """
    parser = argparse.ArgumentParser(
        prog="mass_skirmish_aimd.py",
        description="本文件被 build_mass_skirmish.py 作为库导入，"
                    "不提供独立构建命令。构建默认模组请用："
                    "python tools/build_mass_skirmish.py --help")
    parser.parse_args(argv)
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
