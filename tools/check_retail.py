"""Guard the "additive-only" rule against the RETAIL rules, not against our last build.

The rule: unless a specific retail unit or behaviour is named as the target, the mod
only *adds* things -- new sections, new rows at the end of a registry, new keys on a
retail section.  What is protected is the retail data itself
(the official ``rulesmd.ini``), never our own previous version: our ``ZAI*``
sections and our registry rows are ours to rename or delete.

So the comparison is retail-vs-built, and every deviation has to be listed in the
three allowlists below (which are the machine-readable copy of the registry in
``docs/boundaries-and-lessons.md``).  Anything else fails the build.
"""

from __future__ import annotations

import argparse
import re
import sys

#: Retail sections whose *existing* keys we are allowed to change the value of.
RETAIL_VALUE_EDITS = {
    # AI tuning (the point of this mod).
    "General": {
        "aiextrarefineries", "aipickwalldefensepercent", "airestrictreplacetime",
        "aisafedistance", "aislaveminernumber", "buildspeed",
        "dissolveunfilledteamdelay", "maximumaidefensiveteams",
        "minimumaidefensiveteams", "multiplayeraicm",
        "targetdistancecoefficientdefault", "teamdelays", "totalaiteamcap",
        "usemindefenserule",
        # Sidebar queue depth: the requested 29 -> 99 for the player's build bar
        # (tools/build_mass_skirmish.py).
        "maximumqueuedobjects",
        # Base-plan defence node counts: the documented base-growth knob;
        # edit_rules() writes 10,10,10 (tools/build_mass_skirmish.py:311-313;
        # docs/ai-tuning-playbook.md §7.12).
        "alliedbasedefensecounts", "sovietbasedefensecounts",
        "thirdbasedefensecounts",
    },
    "AI": {"airstriplimit", "airstripratio", "computerbasedefenseresponse", "paranoid"},
    "GADEPT": {"aibuildthis"},
    "NADEPT": {"aibuildthis"},
    "YADEPT": {"aibuildthis"},
    # The tank bunker is the only building action 61 can enter; retail keeps it
    # out of the base plan with AIBuildThis=no.  edit_rules() flips it on
    # (tools/build_mass_skirmish.py:345-347) and asserts the value at :437.
    "NATBNK": {"aibuildthis"},
    # The Korean airfield clone is a new TYPE, but the two airport-bound aircraft
    # must list it in their (retail) `Dock=` or it is a pad they cannot land on.
    "ORCA": {"dock"},
    "BEAG": {"dock"},
}

#: The four auto-fire keys every superweapon building gets in this mod.  The
#: two targeting-constrained buildings (GACSPH, NAIRON) add keys on top.
_SW_AUTOFIRE = {"sw.aitargeting", "sw.allowai", "sw.autofire", "sw.useaitargeting"}

#: Retail sections where we may *add* keys without touching any existing value.
RETAIL_KEY_ADDITIONS = {
    "General": {"aiaircraftlocalthreat", "aifriendlydistance", "ainearestenemy",
                "aimassteamphase",
                # VERA extension: retail keeps one Lightning Storm at a time;
                # edit_rules() adds the concurrency cap
                # (tools/build_mass_skirmish.py:302-309).
                "lightningstormmaxconcurrent"},
    # The Kirov is the only retail aircraft without a guard radius; the VERA
    # local-threat pass needs one on the aircraft it applies to.
    "ZEP": {"guardrange"},
    "GACNST": {"spysat"}, "NACNST": {"spysat"}, "YACNST": {"spysat"},
    "GAPILE": {"aibuildcounts"}, "GAWEAP": {"aibuildcounts"},
    "NAHAND": {"aibuildcounts"}, "NAWEAP": {"aibuildcounts"},
    "YABRCK": {"aibuildcounts"}, "YAWEAP": {"aibuildcounts"},
    # Airfield / national-building plan counts: no retail key is changed, the
    # engine simply has no way to plan more than one node per type without it.
    # AMRADR is the American airfield -- GAAIRC is ForbiddenHouses=Americans, so
    # without this the USA keeps exactly four pads.
    "GAAIRC": {"aibuildcounts"}, "AMRADR": {"aibuildcounts"},
    "GTGCAN": {"aibuildcounts"},
    # VERA20K reads the AI auto-fire keys on the *building* that grants the
    # superweapon, so build_mass_skirmish writes them on these six retail
    # buildings (tools/build_mass_skirmish.py:356-376).  The retail *Special*
    # sections stay untouched for this mod.
    "NAMISL": {"aibuildcounts"} | _SW_AUTOFIRE,
    "GAWEAT": {"aibuildcounts"} | _SW_AUTOFIRE,
    "YAPPET": {"aibuildcounts"} | _SW_AUTOFIRE,
    "YAGNTC": {"aibuildcounts"} | _SW_AUTOFIRE,
    "GACSPH": {"aibuildcounts", "sw.airequirestarget",
               "sw.aitargeting.constraints", "sw.aitargeting.preference"}
              | _SW_AUTOFIRE,
    "NAIRON": {"aibuildcounts", "sw.affectshouse", "sw.airequirestarget",
               "sw.airequireshouse", "sw.aitargeting.constraints",
               "sw.aitargeting.preference"} | _SW_AUTOFIRE,
    "GAREFN": {"producecashamount", "producecashdelay"},
    "NAREFN": {"producecashamount", "producecashdelay"},
    "YAREFN": {"producecashamount", "producecashdelay"},
    # Legacy build_mod.py pipeline (mod/SuperAI) writes the same AI auto-fire
    # keys on the retail *Special* sections; MassSkirmish writes them on the
    # granting building above.  Both builds share this file, so both stay.
    "NukeSpecial": {"sw.aitargeting", "sw.allowai", "sw.allowplayer", "sw.autofire",
                    "sw.requirestarget", "sw.useaitargeting"},
    "IronCurtainSpecial": {"sw.affectshouse", "sw.affectstarget", "sw.airequirestarget",
                           "sw.aitargeting", "sw.aitargeting.constraints",
                           "sw.aitargeting.preference", "sw.allowai", "sw.allowplayer",
                           "sw.autofire", "sw.requirestarget", "sw.useaitargeting"},
    "LightningStormSpecial": {"sw.aitargeting", "sw.allowai", "sw.allowplayer",
                              "sw.autofire", "sw.requirestarget", "sw.useaitargeting"},
    "ChronoSphereSpecial": {"sw.affectshouse", "sw.affectstarget", "sw.airequirestarget",
                            "sw.aitargeting", "sw.aitargeting.constraints",
                            "sw.aitargeting.preference", "sw.allowai", "sw.allowplayer",
                            "sw.autofire", "sw.requirestarget", "sw.useaitargeting"},
    "PsychicDominatorSpecial": {"sw.aitargeting", "sw.allowai", "sw.allowplayer",
                                "sw.autofire", "sw.requirestarget", "sw.useaitargeting"},
    "GeneticConverterSpecial": {"sw.aitargeting", "sw.allowai", "sw.allowplayer",
                                "sw.autofire", "sw.requirestarget", "sw.useaitargeting"},
}

#: Retail keys the builder deliberately deletes and asserts stay gone.  Only the
#: six superweapon ``BuildLimit`` rows: VERA20K's AI factory ignores the key, so
#: it only capped the human sidebar (tools/build_mass_skirmish.py:356-360, with
#: the must-be-gone assertions at :427-431).  Every other removal is drift.
RETAIL_KEY_REMOVALS = {
    "GACSPH": {"buildlimit"},
    "GAWEAT": {"buildlimit"},
    "NAIRON": {"buildlimit"},
    "NAMISL": {"buildlimit"},
    "YAGNTC": {"buildlimit"},
    "YAPPET": {"buildlimit"},
}

#: Registries where new rows may only be appended (numeric keys above retail's max).
REGISTRY_SECTIONS = ("VehicleTypes", "InfantryTypes", "AircraftTypes", "BuildingTypes",
                     "SuperWeaponTypes", "WeaponTypes", "WarheadTypes")


def parse_ini(path: str) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current = None
    with open(path, "rb") as handle:
        for raw in handle.read().decode("latin-1").splitlines():
            line = raw.strip()
            header = re.match(r"^\[([^\]]+)\]", line)
            if header:
                current = header.group(1).strip()
                sections.setdefault(current, {})
                continue
            if current and line and not line.startswith(";") and "=" in line:
                key, value = line.split("=", 1)
                sections[current][key.strip().lower()] = value.split(";")[0].strip()
    return sections


def diff_retail(retail: dict[str, dict[str, str]],
                built: dict[str, dict[str, str]]) -> dict[str, list]:
    """Classify every difference into allowed / violation buckets."""
    new_sections = sorted(name for name in built if name not in retail)
    value_changes, key_additions, key_removals = [], [], []
    for name, keys in retail.items():
        if name not in built:
            key_removals.append((name, "<whole section>"))
            continue
        for key, value in keys.items():
            if key not in built[name]:
                key_removals.append((name, key))
            elif built[name][key] != value:
                value_changes.append((name, key))
        for key in built[name]:
            if key not in keys:
                key_additions.append((name, key))
    return {
        "new_sections": new_sections,
        "value_changes": value_changes,
        "key_additions": key_additions,
        "key_removals": key_removals,
    }


def check(retail: dict[str, dict[str, str]], built: dict[str, dict[str, str]]) -> list[str]:
    """Return the list of violations (empty means the build is compliant)."""
    result = diff_retail(retail, built)
    problems = []

    for name, key in result["value_changes"]:
        if key not in RETAIL_VALUE_EDITS.get(name, set()):
            problems.append("%s: retail key %r was changed and is not in the "
                            "allowlist" % (name, key))
    for name, key in result["key_additions"]:
        if key in RETAIL_KEY_ADDITIONS.get(name, set()):
            continue
        if name in REGISTRY_SECTIONS and key.isdigit():
            highest = max((int(k) for k in retail.get(name, {}) if k.isdigit()), default=0)
            if int(key) > highest:
                continue
        problems.append("%s: key %r was added to a retail section and is not in the "
                        "allowlist" % (name, key))
    for name, key in result["key_removals"]:
        if key in RETAIL_KEY_REMOVALS.get(name, set()):
            continue
        problems.append("%s: retail key %r was removed" % (name, key))
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retail-dir", help="folder with the official rulesmd.ini")
    parser.add_argument("--mod-dir", help="folder with the built rulesmd.ini")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    if args.selftest:
        retail = {"General": {"buildspeed": "1", "teamdelays": "3"},
                  "VehicleTypes": {"1": "MTNK"},
                  "ZEP": {"strength": "2000"}}
        ok = {"General": {"buildspeed": "0.5", "teamdelays": "3", "ainearestenemy": "yes"},
              "VehicleTypes": {"1": "MTNK", "85": "ZAINukeGunship"},
              "ZEP": {"strength": "2000"},
              "ZAINukeGunship": {"strength": "100000"}}
        assert not check(retail, ok), check(retail, ok)
        bad = dict(ok)
        bad["ZEP"] = {"strength": "9999"}
        assert check(retail, bad), "a changed retail value must be rejected"
        bad2 = dict(ok)
        bad2["General"] = dict(ok["General"], maxspeed="12")
        assert check(retail, bad2), "an unregistered added key must be rejected"
        # Removals: the six superweapon BuildLimit deletions are intentional;
        # every other removal must be rejected.
        retail_sw = dict(retail)
        retail_sw["NAMISL"] = {"buildlimit": "1"}
        built_sw = dict(ok)
        built_sw["NAMISL"] = {}
        assert not check(retail_sw, built_sw), check(retail_sw, built_sw)

        # The whitelist is per key+section: losing any other key in the same
        # section is still a removal.
        retail_sw_all = dict(retail)
        retail_sw_all["GACSPH"] = {"buildlimit": "1", "cost": "2000"}
        built_sw_all = dict(ok)
        built_sw_all["GACSPH"] = {}
        problems = check(retail_sw_all, built_sw_all)
        assert any("'cost'" in problem for problem in problems), problems
        assert not any("'buildlimit'" in problem for problem in problems), problems

        # ... and a BuildLimit outside the six superweapon buildings is not.
        retail_other = dict(retail)
        retail_other["GAPILE"] = {"buildlimit": "1"}
        built_other = dict(ok)
        built_other["GAPILE"] = {}
        problems = check(retail_other, built_other)
        assert any("'buildlimit'" in problem for problem in problems), problems

        bad4 = dict(ok)
        bad4["General"] = {k: v for k, v in ok["General"].items()
                           if k != "teamdelays"}
        assert check(retail, bad4), "an unlisted removal must be rejected"

        # A retail registry row lost from the build must be a removal (the case
        # the old bad3 fixture meant to cover); appending above retail's max is
        # still allowed.
        lost_row = dict(ok)
        lost_row["VehicleTypes"] = {"85": "ZAINukeGunship"}
        problems = check(retail, lost_row)
        assert any("VehicleTypes" in problem and "'1'" in problem
                   for problem in problems), problems
        print("selftest OK")
        return 0

    if not (args.retail_dir and args.mod_dir):
        parser.error("--retail-dir and --mod-dir are required (or use --selftest)")

    import os
    retail = parse_ini(os.path.join(args.retail_dir, "rulesmd.ini"))
    built = parse_ini(os.path.join(args.mod_dir, "rulesmd.ini"))
    problems = check(retail, built)
    result = diff_retail(retail, built)
    drift_values = sum(1 for name, key in result["value_changes"]
                       if key not in RETAIL_VALUE_EDITS.get(name, set()))
    drift_removals = sum(1 for name, key in result["key_removals"]
                         if key not in RETAIL_KEY_REMOVALS.get(name, set()))
    if problems:
        for line in problems[:12]:
            print("RETAIL VIOLATION: %s" % line)
        print("%d violation(s); add them to tools/check_retail.py only after the "
              "change was explicitly requested and registered" % len(problems))
        print("red2 drift: %d values, %d removals, not allowlisted"
              % (drift_values, drift_removals))
        return 1
    if not args.quiet:
        print("retail diff OK: %d allowed value edits, %d allowed key additions, "
              "%d new sections, 0 removals"
              % (len(result["value_changes"]), len(result["key_additions"]),
                 len(result["new_sections"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
