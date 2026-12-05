# -*- coding: utf-8 -*-
r"""Build the MassSkirmish mod from stock Yuri's Revenge rules.

    python tools/build_mass_skirmish.py `
        --rules-dir "<YR 数据目录>" --out mod/MassSkirmish --profile stage1

The prototype starts from the retail rulesmd/aimd/artmd/mpmodesmd files and
applies a small, explicit AI package.  It never reads ``mod/SuperAI``.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil

import mass_skirmish_aimd as ai

HEADER_RE = re.compile(r"^\[([^\]]+)\]\s*(?:;.*)?$")

SW_MODE = {
    "NAMISL": ("nuke", None, None),
    "GAWEAT": ("lightningstorm", None, None),
    "YAPPET": ("psychicdominator", None, None),
    "YAGNTC": ("geneticmutator", None, None),
    "GACSPH": ("offensive", "offensive_cell_set", "offensive"),
    "NAIRON": ("ironcurtain", "defensive_cell_set", "defensive"),
}
SW_SECTIONS = tuple(SW_MODE)
REPAIR_DEPOTS = ("GADEPT", "NADEPT", "YADEPT")
REFINERIES = ("GAREFN", "NAREFN", "YAREFN")
YARDS = ("GACNST", "NACNST", "YACNST")
MCVS = ("AMCV", "SMCV", "PCV")
BUILD_COUNTS = {
    "GAPILE": 2, "NAHAND": 2, "YABRCK": 2,
    "GAWEAP": 3, "NAWEAP": 3, "YAWEAP": 3,
    "GAAIRC": 7, "AMRADR": 7,
}

#: VERA20K reads AIBuildCounts as Hard,Normal,Easy -- NOT Easy,Normal,Hard.
#: Hard 7 airfields = 28 pads;  Normal/Easy 2 airfields = 8 pads, and the
#: air-force ladder has no team at five airfields or more, so a Normal/Easy
#: house never needs the extra pads.
BUILD_COUNT_TRIPLES = {
    "GAAIRC": (7, 2, 2),
    "AMRADR": (7, 2, 2),
}

#: Korea's extra airfield type.  AIBuildCounts is per building TYPE and per
#: difficulty with no country dimension, so "7 for everyone, 10 for Korea" needs
#: a second type rather than more copies of [GAAIRC] -- which also carries
#: ForbiddenHouses=Americans.  [AMRADR] is retail's own precedent: the same art
#: registering the same four pads, distinguished only by RequiredHouses.
KOREAN_AIRFIELD = "ZAIKRAIRC"
KOREAN_AIRFIELD_COUNT = (3, 1, 1)

#: Dock list every airport-bound aircraft needs.  An AircraftType airfield whose
#: type is missing here is not a landing pad: the plane crashes on its first
#: sortie, and AIBuildCounts=3 for Korea would buy pads nobody can use.
AIRFIELD_DOCKS = "GAAIRC,AMRADR,ZAIKRAIRC"

#: Airfields a house plans per difficulty (Hard,Normal,Easy) -- the plan the
#: generated rulesmd actually ships; reported in the build report.
AIRFIELD_PLAN = {
    "GAAIRC": (7, 2, 2),
    "AMRADR": (7, 2, 2),
    KOREAN_AIRFIELD: KOREAN_AIRFIELD_COUNT,
}


def building_positions(rules_text: str) -> dict[str, int]:
    """Map [BuildingTypes] ids to their 0-based dense positions.

    The engine's 46 action takes the dense position, not the INI list number;
    this is what keeps GACNST=2 / NACNST=25 / YACNST=300 in the generated aimd.
    Duplicate ids (retail has a second NAPSYA) take only their first slot, which
    is why YACNST is 300 and not the raw list position 301.
    """
    positions: dict[str, int] = {}
    in_section = False
    pos = 0
    for line in rules_text.splitlines():
        if line.startswith("[BuildingTypes]"):
            in_section = True
            continue
        if in_section and line.startswith("["):
            break
        if not in_section:
            continue
        match = re.match(r"^\s*(\d+)\s*=\s*([A-Za-z0-9_]+)", line)
        if match:
            name = match.group(2)
            if name not in positions:
                positions[name] = pos
                pos += 1
    return positions


class Rules:
    def __init__(self, text: str):
        self.lines = text.splitlines(keepends=True)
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

    def get(self, name: str, key: str) -> str | None:
        s, e = self.bounds(name)
        for i in range(s, e):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                return self.lines[i].split("=", 1)[1].strip()
        return None

    def set(self, name: str, key: str, value: str) -> None:
        s, e = self.bounds(name)
        for i in range(s, e):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                self.lines[i] = "%s=%s\r\n" % (key, value)
                return
        self.lines.insert(s, "%s=%s\r\n" % (key, value))
        self.reindex()

    def delete(self, name: str, key: str) -> bool:
        """Remove every ``key=`` line in a section; return True if any moved."""
        s, e = self.bounds(name)
        removed = False
        for i in range(e - 1, s - 1, -1):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                del self.lines[i]
                removed = True
        if removed:
            self.reindex()
        return removed

    def insert_after_key(self, name: str, key: str, new_key: str, value: str) -> None:
        s, e = self.bounds(name)
        for i in range(s, e):
            if re.match(r"^\s*%s\s*=" % re.escape(key), self.lines[i], re.I):
                self.lines.insert(i + 1, "%s=%s\r\n" % (new_key, value))
                self.reindex()
                return
        self.set(name, new_key, value)

    def registry(self, name: str) -> list[str]:
        out = []
        for line in self.lines[self.bounds(name)[0]:self.bounds(name)[1]]:
            m = re.match(r"^\d+\s*=\s*([^\s;]+)", line)
            if m:
                out.append(m.group(1).strip())
        return out

    def append_registry(self, name: str, value: str) -> str:
        """Append one row after the last numeric row of a registry section.

        Only ``check_retail``'s append-only rule allows a new row; appending
        keeps every retail dense index (action 46's building indices) intact.
        """
        s, e = self.bounds(name)
        numbers = [
            int(m.group(1))
            for m in (re.match(r"^\s*(\d+)\s*=", line) for line in self.lines[s:e])
            if m
        ]
        if not numbers:
            raise SystemExit("[%s] has no numeric rows" % name)
        key = str(max(numbers) + 1)
        insert_at = e
        for i in range(s, e):
            if re.match(r"^\s*\d+\s*=", self.lines[i]):
                insert_at = i + 1
        self.lines.insert(insert_at, "%s=%s\r\n" % (key, value))
        self.reindex()
        return key

    def append_section(self, name: str, body: str) -> None:
        """Append a whole new section after the current end of the file."""
        if self.text().endswith("\n"):
            self.lines.append("\r\n")
        self.lines.append("[%s]\r\n" % name)
        for line in body.splitlines():
            if line.strip():
                self.lines.append(line.rstrip("\r\n") + "\r\n")
        self.reindex()

    def text(self) -> str:
        return "".join(self.lines)


def korean_airfield_body(r: Rules) -> str:
    """Derive Korea's [ZAIKRAIRC] section from the retail [AMRADR] section.

    Copying the proven second-airfield type key for key avoids re-listing the
    ~30 retail fields by hand, while three lines are deliberately different:

    * ``RequiredHouses=Alliance`` is the AI gate that keeps the clone off every
      other country (the same hook retail uses for BEAG / SNIPE / DESO);
    * ``Name=`` names it as Korea's command post instead of the American one;
    * ``SuperWeapon=AmericanParaDropSpecial`` is dropped -- inheriting it would
      hand Korea a free American paradrop.

    ``AIBuildCounts=`` is re-pinned last to the Korea triple, so a changed retail
    ``[AMRADR]`` count can never leak into the clone.
    """
    start, end = r.bounds("AMRADR")
    body = []
    for line in r.lines[start:end]:
        key = line.split("=", 1)[0].strip().lower()
        if key in ("superweapon", "aibuildcounts"):
            continue
        if key == "requiredhouses":
            body.append("RequiredHouses=Alliance\r\n")
            continue
        if key == "name":
            body.append("Name=Allied Korean Airforce Command Headquarters\r\n")
            continue
        body.append(line)
    body.append("AIBuildCounts=%d,%d,%d\r\n" % KOREAN_AIRFIELD_COUNT)
    return "".join(body)


#: The spectator's survival anchor.  A dedicated type (not `[GALITE]`) so a
#: retail map's light posts keep their stock behaviour.  `PlaceAnywhere` lets a
#: map seed it outside the playfield (action-46 cannot see it: it is not in any
#: AI 46 list, and the quarry scans refuse an out-of-playfield candidate).
KEEPALIVE_SECTION = """\
Name=Observer Satellite
Image=GASPST
BuildCat=Combat
Prerequisite=
Strength=10000
Radar=yes
SpySat=yes
Armor=steel
TechLevel=-1
Adjacent=2
Sight=2
Owner=British,French,Germans,Americans,Alliance,Russians,Confederation,Africans,Arabs,YuriCountry
AIBasePlanningSide=0
Cost=1
Points=0
Power=0
Powered=false
Capturable=no
Crewed=no
ThreatPosed=0
AIBuildThis=no
Foundation=1x1
LegalTarget=no
BaseNormal=yes
Insignificant=no
KeepAlive=yes
Unsellable=yes
Immune=yes"""


def edit_rules(
    retail_text: str, profile: str, max_bases: int, sw_copies: int, lightning_concurrency: int
) -> tuple[str, dict]:
    r = Rules(retail_text)
    general = "General"

    r.set(general, "BuildSpeed", ".025")
    r.set(general, "MultiplayerAICM", "100000,100000,100000")
    # The sidebar queue depth (retail 29).  Raised so the player can stack a
    # full 99-deep queue in one factory; the AI never queues that deep.
    r.set(general, "MaximumQueuedObjects", "99")
    # Retail pacing on purpose (2000/2500/3500 frames = 133/167/233 s at 15
    # frames/s).  Earlier builds used 180,270,360 (12/18/24 s) to flood a
    # 120-slot map; the retail cadence is the wanted behaviour now.
    r.set(general, "TeamDelays", "2000,2500,3500")
    r.set(general, "TotalAITeamCap", "16,16,16")
    r.set(general, "DissolveUnfilledTeamDelay", "2400")
    r.set(general, "UseMinDefenseRule", "no")
    r.set(general, "MinimumAIDefensiveTeams", "0,0,0")
    r.set(general, "MaximumAIDefensiveTeams", "0,0,0")
    r.set(general, "AIPickWallDefensePercent", "0,0,0")
    r.set(general, "AIRestrictReplaceTime", "15")
    r.set(general, "MaximumBuildingPlacementFailures", "3")
    r.set(general, "AISafeDistance", "12")
    r.insert_after_key(general, "AISafeDistance", "AIFriendlyDistance", "20")
    r.insert_after_key(general, "AISafeDistance", "AINearestEnemy", "yes")
    # VERA extension: the retail team phase is `TeamDelays + 175 * HouseIndex`
    # frames, so on a 120-slot map the last seats wait ~23 minutes for their
    # first team and read as "this team never attacks". Cap the phase to the
    # eight retail seat phases; games with eight or fewer houses are unchanged
    # (docs/ai-mass-team-phase.md).
    r.insert_after_key(general, "AINearestEnemy", "AIMassTeamPhase", "yes")
    # VERA extension: a VERA-only key.  With it, computer aircraft in Attack
    # pick the nearest threat inside their GuardRange instead of locking onto a
    # far target and flying past the fight.  Retail has no such key, so a rules
    # file that omits it behaves exactly like the official rules.
    r.insert_after_key(general, "AIMassTeamPhase", "AIAircraftLocalThreat", "yes")
    # VERA extension: the retail game keeps one Lightning Storm at a time
    # (LightningStorm::HasDeferment refuses a second launch while one rages or
    # counts down). The cap defaults to 1 in the engine, so a mass game shows a
    # serial storm; 20 lets each charged Weather Control Device strike at once.
    # A retail build ignores the key (docs/lightning-storm-concurrency.md).
    r.insert_after_key(
        general, "AIAircraftLocalThreat", "LightningStormMaxConcurrent", str(lightning_concurrency)
    )
    r.set(general, "TargetDistanceCoefficientDefault", "-0.4")
    r.set(general, "AlliedBaseDefenseCounts", "10,10,10")
    r.set(general, "SovietBaseDefenseCounts", "10,10,10")
    r.set(general, "ThirdBaseDefenseCounts", "10,10,10")
    r.set(general, "AIVirtualPurifiers", "4,2,0")
    r.set(general, "AIExtraRefineries", "0,0,0")
    r.set(general, "AISlaveMinerNumber", "2,2,2")

    # VERA extension: retail gives the Kirov no GuardRange at all, while the
    # aircraft in front of it use 30.  The new local-threat pass reads this key
    # on the aircraft itself, so a slow bomber would turn for anything within
    # 30 cells; 12 keeps it defending the base it is already over.
    r.insert_after_key("ZEP", "Sight", "GuardRange", "12")

    # AIBaseSpacing lives in [AI], not [General]; keep retail 1 and assert.
    ai_base_spacing = r.get("AI", "AIBaseSpacing")
    if ai_base_spacing is None:
        r.set("AI", "AIBaseSpacing", "1")
    elif ai_base_spacing != "1":
        r.set("AI", "AIBaseSpacing", "1")

    for yard in YARDS:
        # BuildLimit only constrained the human sidebar; VERA20k's AI factory
        # ignores it.  Remove it instead of pretending it is an AI cap.
        r.delete(yard, "BuildLimit")
        # Keep yards in the AI base-plan seed.  AIBuildThis=no removes the
        # BuildConst seed entirely and leaves build_const_order empty, which
        # makes the AI build only power/defences.  Direct-yard spam must be
        # fixed in the engine, not by this flag.
        r.set(yard, "AIBuildThis", "yes")
        r.set(yard, "SpySat", "yes")
    for mcv in MCVS:
        r.delete(mcv, "BuildLimit")
    for depot in REPAIR_DEPOTS:
        r.set(depot, "AIBuildThis", "yes")
    # 坦克碉堡是动作 61 唯一能进的建筑；零售 AIBuildThis=no 让尤里 AI 的基地
    # 计划永远不收它，盖特队就没有碉堡可进。只打开 AI 规划，不动任何数值。
    r.set("NATBNK", "AIBuildThis", "yes")
    for refn in REFINERIES:
        r.set(refn, "ProduceCashAmount", "100")
        r.set(refn, "ProduceCashDelay", "60")

    for name, count in BUILD_COUNTS.items():
        triple = BUILD_COUNT_TRIPLES.get(name, (count, count, count))
        r.set(name, "AIBuildCounts", "%d,%d,%d" % triple)

    for name in SW_SECTIONS:
        mode, constraints, preference = SW_MODE[name]
        # Retail has BuildLimit=1 on superweapons; delete it too so the human
        # player is not capped by a key the AI factory never reads.
        r.delete(name, "BuildLimit")
        r.set(name, "AIBuildThis", "yes")
        r.set(name, "SW.AllowAI", "yes")
        r.set(name, "SW.AutoFire", "yes")
        r.set(name, "SW.UseAITargeting", "yes")
        r.set(name, "SW.AITargeting", mode)
        r.set(name, "AIBuildCounts", "%d,%d,%d" % (sw_copies, sw_copies, sw_copies))
        if constraints:
            r.set(name, "SW.AITargeting.Constraints", constraints)
        if preference:
            r.set(name, "SW.AITargeting.Preference", preference)
        if name == "NAIRON":
            r.set(name, "SW.AIRequiresHouse", "owner")
            r.set(name, "SW.AIRequiresTarget", "units")
            r.set(name, "SW.AffectsHouse", "owner")
        if name == "GACSPH":
            r.set(name, "SW.AIRequiresTarget", "units")

    # The spectator's survival anchor: a dedicated type so retail maps' light
    # posts keep their stock behaviour.  Appending the row leaves every retail
    # dense index (and action 46's arguments) untouched.
    keepalive_key = r.append_registry("BuildingTypes", "ZAIKEEP")
    for needle in ("Power=0", "Powered=false", "Radar=yes", "SpySat=yes", "Sight=2"):
        assert needle in KEEPALIVE_SECTION, "ZAIKEEP lost %s" % needle
    r.append_section("ZAIKEEP", KEEPALIVE_SECTION)

    # Korea's third airfield, cloned from retail [AMRADR] (the proven second
    # airfield type).  Must be appended AFTER ZAIKEEP: ZAIKEEP keeps registry row
    # 407 (docs/build.md; the maps name ZAIKEEP in their [Structures] rows), the
    # clone takes 408, and no retail row or dense index moves.
    r.append_section(KOREAN_AIRFIELD, korean_airfield_body(r))
    korean_key = r.append_registry("BuildingTypes", KOREAN_AIRFIELD)
    # Both airport-bound aircraft must list Korea's airfield, otherwise its pads
    # are invisible to the landing check and the planes crash on the first sortie.
    for aircraft in ("ORCA", "BEAG"):
        r.set(aircraft, "Dock", AIRFIELD_DOCKS)
    if (keepalive_key, korean_key) != ("407", "408"):
        raise SystemExit(
            "[BuildingTypes] appended rows moved: ZAIKEEP=%s (want 407), %s=%s "
            "(want 408); retail's highest key changed"
            % (keepalive_key, KOREAN_AIRFIELD, korean_key))

    # Assert the rules package, then compute the dense BuildingTypes index used by
    # action 46.  Retail has a duplicate NAPSYA, so YACNST is 300, not the raw
    # list position 301; the two appended rows land after every retail row, so no
    # retail dense index moves and they take the next two.
    building_ids = r.registry("BuildingTypes")
    seen = set()
    dense = []
    for item in building_ids:
        key = item.upper()
        if key in seen:
            continue
        seen.add(key)
        dense.append(key)
    for name, expected in (("GACNST", 2), ("NACNST", 25), ("YACNST", 300),
                           ("ZAIKEEP", 402), (KOREAN_AIRFIELD, 403)):
        actual = dense.index(name) if name in dense else None
        if actual != expected:
            raise SystemExit("[BuildingTypes] dense index %s=%r, expected %d" % (name, actual, expected))

    for yard in YARDS + MCVS:
        if r.get(yard, "BuildLimit") is not None:
            raise SystemExit("%s still has BuildLimit (AI ignores it; remove for players too)" % yard)
    for yard in YARDS:
        if r.get(yard, "AIBuildThis") != "yes":
            raise SystemExit("%s AIBuildThis != yes (base plan needs the yard seed)" % yard)
    for name in SW_SECTIONS:
        if r.get(name, "BuildLimit") is not None:
            raise SystemExit("%s still has BuildLimit (AI ignores it; remove for players too)" % name)
        if r.get(name, "AIBuildThis") != "yes":
            raise SystemExit("%s AIBuildThis != yes" % name)
        if r.get(name, "AIBuildCounts") != "%d,%d,%d" % (sw_copies, sw_copies, sw_copies):
            raise SystemExit("%s AIBuildCounts mismatch" % name)
    for depot in REPAIR_DEPOTS:
        if r.get(depot, "AIBuildThis") != "yes":
            raise SystemExit("%s AIBuildThis != yes" % depot)
    if r.get("NATBNK", "AIBuildThis") != "yes":
        raise SystemExit("[NATBNK] AIBuildThis != yes")
    if r.get(general, "AIPickWallDefensePercent") != "0,0,0":
        raise SystemExit("AIPickWallDefensePercent")
    if r.get(general, "UseMinDefenseRule") != "no":
        raise SystemExit("UseMinDefenseRule")
    if r.get(general, "MinimumAIDefensiveTeams") != "0,0,0":
        raise SystemExit("MinimumAIDefensiveTeams")
    if r.get(general, "AIAircraftLocalThreat") != "yes":
        raise SystemExit("AIAircraftLocalThreat != yes (local-threat pass is off)")
    if r.get("ZEP", "GuardRange") != "12":
        raise SystemExit("ZEP GuardRange != 12")
    # The two airport-bound aircraft keep retail's 30-cell guard radius; only the
    # Kirov is tuned down.  JUMPJET (Rocketeer) still has no GuardRange at all.
    for aircraft in ("ORCA", "BEAG"):
        if r.get(aircraft, "GuardRange") != "30":
            raise SystemExit("%s GuardRange != 30 (retail aircraft value changed)" % aircraft)
    if r.get("JUMPJET", "GuardRange") is not None:
        raise SystemExit("JUMPJET must stay without GuardRange (retail has none)")
    # VERA20K indexes every per-house-difficulty value as Hard,Normal,Easy.
    # TotalAITeamCap is the concurrent-team ceiling per house.  The Siege
    # Chopper ladder and the spy team each take one more concurrent slot, so
    # the ceiling moves 14 -> 16 for every difficulty.
    if r.get(general, "TotalAITeamCap") != "16,16,16":
        raise SystemExit("TotalAITeamCap != 16,16,16 (engine order is Hard,Normal,Easy)")
    # One house builds one airfield type (GAAIRC or AMRADR, 4 pads each).  Hard
    # must plan seven (28 pads) because the aimd fields the 4/8/12/20-plane
    # airport teams there; Normal/Easy stay at two (8 pads) as their ladder has
    # no team at five airfields or more.
    for airfield in ("GAAIRC", "AMRADR"):
        if r.get(airfield, "AIBuildCounts") != "7,2,2":
            raise SystemExit(
                "%s AIBuildCounts != 7,2,2 (order is Hard,Normal,Easy; Hard 7 "
                "airfields = 28 pads)" % airfield)
    # Korea's clone: same building and four pads as retail [AMRADR], gated to the
    # Alliance, and it must NOT inherit the American paradrop superweapon.
    korean_fields = {
        "AIBuildCounts": "3,1,1",
        "RequiredHouses": "Alliance",
        "Image": "GAAIRC",
        "Helipad": "yes",
        "UnitReload": "yes",
        "NumberOfDocks": "4",
        "AIBuildThis": "yes",
        "Factory": "AircraftType",
    }
    for key, wanted in korean_fields.items():
        actual = r.get(KOREAN_AIRFIELD, key)
        if actual != wanted:
            raise SystemExit(
                "[%s] %s=%r, expected %s (Korea 7 GAAIRC + 3 ZAIKRAIRC = 40 pads)"
                % (KOREAN_AIRFIELD, key, actual, wanted))
    if r.get(KOREAN_AIRFIELD, "SuperWeapon") is not None:
        raise SystemExit("[%s] must not inherit a SuperWeapon from [AMRADR]" % KOREAN_AIRFIELD)
    # A pad only counts when the aircraft's Dock= names its type.
    for aircraft in ("ORCA", "BEAG"):
        if r.get(aircraft, "Dock") != AIRFIELD_DOCKS:
            raise SystemExit("%s Dock=%r, expected %s (Korea's airfield is a pad too)"
                             % (aircraft, r.get(aircraft, "Dock"), AIRFIELD_DOCKS))

    stats = {
        "profile": profile,
        "max_bases": max_bases,
        "sw_copies": sw_copies,
        "build_limit_removed": list(YARDS + MCVS + SW_SECTIONS),
        "yards_ai_build_this": "yes",
        "air_restrict_replace_time": 15,
        "buildingtypes_dense": {"GACNST": 2, "NACNST": 25, "YACNST": 300},
        "keepalive_building": {"row": keepalive_key, "type": "ZAIKEEP"},
        "airfield_plan": AIRFIELD_PLAN,
        "korean_airfield": {
            "type": KOREAN_AIRFIELD,
            "aibuildcounts": "3,1,1",
            "required_houses": "Alliance",
            "registry_index": 408,
        },
        "aibuildcounts": BUILD_COUNTS,
        "total_ai_team_cap": "16,16,16",
        "aibuildcount_triples": BUILD_COUNT_TRIPLES,
    }
    return r.text(), stats


MOD_INI_TEMPLATE = """[Mod]
Name=Mass Skirmish AI
Version=0.1.0
Author=VERA20K-SuperAI contributors
About=Stage 1 prototype: official YR rules, 120-AI mass skirmish AI. BuildLimit was removed from construction yards, MCVs and superweapons because VERA20k's AI factory ignores it; it only constrained the human sidebar. The current throttle is AIRestrictReplaceTime=15 (1 second of lost-node replan delay, measured in-game to reduce overbuilding). AIBuildCounts remains a planning target (3 per superweapon type in Stage 1), not a hard cap. Construction yards stay AIBuildThis=yes: setting it to no empties the AI base-plan seed and makes the AI build only power/defences. %(expansion)sThe base plan's own rebuild of a destroyed yard is not part of that cap. Attacks leave immediately and decapitate construction yards first.
Terms=Code and docs GPLv3 + additional terms (LICENSE, LEGAL.md); rules/maps are fan-derived, non-commercial use only.

[Files]
Rules=rulesmd.ini
Art=artmd.ini
AI=aimd.ini
Modes=mpmodesmd.ini

[Extensions]
Ares=yes
"""


def mod_ini(max_bases: int) -> str:
    """The mod manifest, naming the base allowance the aimd actually ships."""
    if max_bases <= 1:
        expansion = ("Single base: no MCV expansion triggers ship, so a house "
                     "keeps one construction yard and only the retail rescue "
                     "chain rebuilds it once it is destroyed. ")
    else:
        expansion = ("The MCV expansion triggers stop firing at %d construction "
                     "yards, so expansion is capped there. " % max_bases)
    return MOD_INI_TEMPLATE % {"expansion": expansion}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules-dir", default=os.environ.get("YR_DATA_DIR", ""))
    parser.add_argument("--out", default=os.path.join("mod", "MassSkirmish"))
    parser.add_argument("--profile", choices=("stage1", "max"), default="stage1")
    parser.add_argument("--max-bases", type=int, default=None,
                        help="construction yards a house may reach; the MCV "
                             "expansion triggers stop firing at this count and "
                             "1 ships none at all, leaving only the retail "
                             "rescue chain (stage1 default 1, max profile 20)")
    parser.add_argument("--base-target", type=int, default=None,
                        help="deprecated alias of --max-bases")
    parser.add_argument("--sw-copies", type=int, default=None)
    parser.add_argument("--lightning-concurrency", type=int, default=20,
                        help="VERA20k LightningStormMaxConcurrent=, 1..20; 1 is the "
                             "retail one-storm game, 20 lets every charged Weather "
                             "Control Device strike at once")
    args = parser.parse_args()
    if not args.rules_dir:
        raise SystemExit("--rules-dir is required (or set YR_DATA_DIR)")

    max_bases = args.max_bases or args.base_target or (1 if args.profile == "stage1" else 20)
    sw_copies = args.sw_copies or (3 if args.profile == "stage1" else 20)
    if max_bases < 1 or max_bases > 20:
        raise SystemExit("--max-bases must be 1..20")
    if sw_copies < 1 or sw_copies > 20:
        raise SystemExit("--sw-copies must be 1..20 (20 per type; 2 types = ceiling 40 per faction)")
    if args.lightning_concurrency < 1 or args.lightning_concurrency > 20:
        raise SystemExit("--lightning-concurrency must be 1..20 (1 is the retail one-storm game)")

    for name in ("rulesmd.ini", "aimd.ini", "artmd.ini", "mpmodesmd.ini"):
        if not os.path.isfile(os.path.join(args.rules_dir, name)):
            raise SystemExit("missing %s in %s" % (name, args.rules_dir))

    os.makedirs(args.out, exist_ok=True)
    retail_rules = open(os.path.join(args.rules_dir, "rulesmd.ini"), "rb").read().decode("latin-1")
    retail_aimd = open(os.path.join(args.rules_dir, "aimd.ini"), "rb").read().decode("latin-1")
    rules_text, rules_stats = edit_rules(
        retail_rules, args.profile, max_bases, sw_copies, args.lightning_concurrency
    )

    rules_lines = rules_text.splitlines(keepends=True)
    air = ai.classify_units(rules_lines)
    ai.set_rules_air(air)
    ai.set_building_positions(building_positions(rules_text))
    # Hard: 7 Allied airfields = 28 pads, and Korea's 7 + 3 = 10 airfields =
    # 40 pads; Normal/Easy keep two (8 pads).
    ai.set_air_pads(40)
    aimd_text, aimd_stats, log = ai.build_aimd(retail_aimd, max_bases)

    out = args.out
    with open(os.path.join(out, "rulesmd.ini"), "wb") as handle:
        handle.write(rules_text.encode("latin-1"))
    with open(os.path.join(out, "aimd.ini"), "wb") as handle:
        handle.write(aimd_text.encode("latin-1"))
    shutil.copyfile(os.path.join(args.rules_dir, "artmd.ini"), os.path.join(out, "artmd.ini"))
    shutil.copyfile(os.path.join(args.rules_dir, "mpmodesmd.ini"), os.path.join(out, "mpmodesmd.ini"))
    with open(os.path.join(out, "mod.ini"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(mod_ini(max_bases))

    report = []
    report.append("MassSkirmish build report")
    report.append("profile=%s max_bases=%d sw_copies=%d" % (args.profile, max_bases, sw_copies))
    report.append("lightning_concurrency=%d" % args.lightning_concurrency)
    report.append("rules_dir=%s" % os.path.basename(os.path.normpath(args.rules_dir)))
    report.append("")
    for key, value in rules_stats.items():
        report.append("%s=%r" % (key, value))
    report.append("")
    for key, value in aimd_stats.items():
        report.append("%s=%r" % (key, value))
    report.append("")
    report.append("log:")
    report.extend("  " + line for line in log)
    report.append("")
    for name in ("mod.ini", "rulesmd.ini", "aimd.ini", "artmd.ini", "mpmodesmd.ini"):
        path = os.path.join(out, name)
        report.append("%s bytes=%d sha256=%s" % (name, os.path.getsize(path), sha256(path)))
    with open(os.path.join(out, "build-report.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(report) + "\n")

    print("MassSkirmish: %s" % out)
    print("  profile=%s max_bases=%d sw_copies=%d" % (args.profile, max_bases, sw_copies))
    print("  lightning_concurrency=%d" % args.lightning_concurrency)
    print("  TF=%d Team=%d Script=%d Trigger=%d" % (
        aimd_stats["taskforces"], aimd_stats["teamtypes"],
        aimd_stats["scripttypes"], aimd_stats["aitriggers"]))
    print("  mixed=%r mcv=%d sw=%d" % (
        aimd_stats["mixed_taskforces"], aimd_stats["mcv_teams"],
        aimd_stats["superweapon_teams"]))
    print("  report=%s" % os.path.join(out, "build-report.txt"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
