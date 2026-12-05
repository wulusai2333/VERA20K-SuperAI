#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Per-seat reinforcement drops: four trigger sections + map-embedded AI.

Each seat gets one trigger per ``--at "seconds:repeat"``.  An action-80 drop
takes its owner from the TeamType's ``House=``, not the trigger, so each seat
needs a TeamType whose ``House=<Player @ X>`` letter matches its start waypoint
(A=0, B=1, ... AA=26).  The action row shape is fixed:
``<count>,80,1,<Team>,0,0,0,0,<WP>``; P1 is ``1`` because ``80,<Team>`` parses
the name with ``atoi`` -> 0 and silently returns false.

Everything written is owned by ``--team-prefix`` and sits under a ``; WLS-DROP``
marker, so a rerun strips exactly this run's output and rebuilds it byte for
byte; foreign triggers are untouched.

    python add_drop.py --selftest
    python add_drop.py --src in.yrm --out out.yrm --team-prefix WLS-APOC \\
        --units "3,APOC" --at "60:0" --at "120:2" --seats 4
"""
import argparse, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # direct import; map_codec injects tools/ itself
import map_codec as mc  # noqa: E402

vm = mc.vm
TRIGGER_SECTIONS = ("Triggers", "Events", "Actions", "Tags")
REGISTRY = ("TaskForces", "ScriptTypes", "TeamTypes")
MARK = "; WLS-DROP"

def fail(msg):
    print("add_drop: FAIL %s" % msg, file=sys.stderr)
    raise SystemExit(2)

def token(index):
    """Waypoint/House letter: A..Z then AA.. (26 * first + second + 26)."""
    return chr(65 + index) if index < 26 else chr(65 + (index - 26) // 26) + chr(
        65 + (index - 26) % 26)

def plan(prefix, seats, waves):
    """Every name this run owns: teams, shared TF/script, trigger ids, tags."""
    pairs = ["%d-%d" % (wave, seat) for wave in range(waves) for seat in range(seats)]
    return {"teams": ["%s-%03d" % (prefix, seat) for seat in range(seats)],
            "tf": prefix + "-TF", "script": prefix + "-S",
            "trigs": [prefix + "-DROP" + pair for pair in pairs],
            "tags": [prefix + "-DROPT" + pair for pair in pairs]}

def strip(text, prefix, names):
    """Remove a previous run: the marker block plus its rows, nothing else."""
    owned = set(names["teams"] + [names["tf"], names["script"]])
    keys = set(names["trigs"] + names["tags"])
    out, section, in_block, dropped = [], None, False, False
    for line in text.splitlines(keepends=True):
        head = re.match(r"^\s*\[([^\]]+)\]", line)
        name = head.group(1).strip() if head else None
        if line.startswith(MARK):
            in_block = True
        elif in_block and name is not None:
            in_block = name in REGISTRY or name.startswith(prefix)  # still ours?
        if in_block:
            continue
        if name is not None:
            dropped, section = name.startswith(prefix), name
        if dropped: continue
        key, _, value = line.partition("=")
        if section in TRIGGER_SECTIONS and key.strip() in keys:
            continue
        if section in REGISTRY and value.strip() in owned:
            continue
        out.append(line)
    return "".join(out)

def add_rows(text, section, added):
    """Rewrite ``[section]`` as its rows plus ``added``; create at EOF."""
    rows = (mc.section_rows(text, section) if vm.has_section(text, section) else []) + added
    eol = mc.newline_of(text)
    body = "[%s]%s%s%s" % (section, eol, eol.join(rows) + eol, eol)
    span = vm.section_span(text, section)
    if span is None:
        return (text if text.endswith("\n") else text + eol) + body
    return text[:span[0]] + body + text[span[1]:]

def next_key(text, section):  # registry key max(int)+1; text keys never move
    rows = mc.section_rows(text, section) if vm.has_section(text, section) else []
    keys = [int(row.split("=", 1)[0]) for row in rows if row.split("=", 1)[0].strip().isdigit()]
    return (max(keys) + 1) if keys else 0

def build(text, prefix, units, waves, seats):
    """Strip, rebuild, assert; returns ``(text, new trigger count)``."""
    names = plan(prefix, seats, len(waves))
    text = strip(text, prefix, names)
    trig, evt, act, tag = [], [], [], []
    for wave, (seconds, repeat) in enumerate(waves):
        for seat in range(seats):
            index, wp = wave * seats + seat, token(seat)
            tid, key, team = names["trigs"][index], names["tags"][index], names["teams"][seat]
            trig.append("%s=<none>,<none>,%s,0,1,1,1,0" % (tid, tid))
            evt.append("%s=1,13,0,%d" % (tid, seconds))
            act.append("%s=1,80,1,%s,0,0,0,0,%s" % (tid, team, wp))
            tag.append("%s=%d,%s,%s" % (key, repeat, tid, tid))
    for section, rows in zip(TRIGGER_SECTIONS, (trig, evt, act, tag)):
        if not vm.has_section(text, section): fail("missing [%s]" % section)
        text = add_rows(text, section, rows)
    # Registries: append only, so existing team/taskforce numbers never move.
    for section, name in (("TaskForces", names["tf"]), ("ScriptTypes", names["script"])):
        text = add_rows(text, section, ["%d=%s" % (next_key(text, section), name)])
    text = add_rows(text, "TeamTypes", ["%d=%s" % (next_key(text, "TeamTypes") + i, team)
                                        for i, team in enumerate(names["teams"])])
    block = [MARK + " (%s: generated, a rerun strips this block)" % prefix,
             "[%s]" % names["tf"], "Name=%s" % names["tf"], "0=%s" % units, "Group=-1", "",
             "[%s]" % names["script"], "0=5,0", ""]
    for seat, team in enumerate(names["teams"]):
        block += ["[%s]" % team, "Name=%s" % team, "House=<Player @ %s>" % token(seat),
                  "TaskForce=%s" % names["tf"], "Script=%s" % names["script"],
                  "VeteranLevel=1", "Reinforce=no", "Aggressive=no", "Suicide=no",
                  "Max=-1", "Group=-1", ""]
    at, eol = re.search(r"(?m)^\[Waypoints\]", text), mc.newline_of(text)
    if at is None: fail("missing [Waypoints]: a drop needs a real start to land on")
    text = text[:at.start()] + eol.join(block) + eol + text[at.start():]
    # Contract: one row per name in each section, action-80 shape, House letter.
    for section in TRIGGER_SECTIONS:
        have = [row.split("=", 1)[0] for row in mc.section_rows(text, section)]
        expect = names["tags"] if section == "Tags" else names["trigs"]
        if any(have.count(name) != 1 for name in expect):
            fail("[%s] must hold exactly one row per owned name" % section)
    actions = dict(row.split("=", 1) for row in mc.section_rows(text, "Actions"))
    tags = dict(row.split("=", 1) for row in mc.section_rows(text, "Tags"))
    for index, tid in enumerate(names["trigs"]):
        seat = index % seats
        want = "1,80,1,%s,0,0,0,0,%s" % (names["teams"][seat], token(seat))
        if actions.get(tid) != want:
            fail("action %s = %r, expected %r" % (tid, actions.get(tid), want))
        if tags.get(names["tags"][index], "").split(",")[-1] != tid:
            fail("[Tags] %s must point back at %s" % (names["tags"][index], tid))
    if "0=%s" % units not in mc.section_rows(text, names["tf"]):
        fail("[%s] must hold '0=%s'" % (names["tf"], units))
    if mc.section_rows(text, names["script"]) != ["0=5,0"] or not any(
            row.split("=", 1)[-1] == names["script"]
            for row in mc.section_rows(text, "ScriptTypes")):
        fail("[ScriptTypes]/[%s] must be a registered '0=5,0' script" % names["script"])
    for seat, team in enumerate(names["teams"]):
        if mc.section_values(text, team).get("house") != "<Player @ %s>" % token(seat):
            fail("TeamType %s House is not <Player @ %s>" % (team, token(seat)))
    if not re.match(r"^\d+,[A-Za-z]", units): fail("--units must look like '3,APOC'")
    return text, len(names["trigs"])

def selftest():
    """Synthetic INI text only: no map is read."""
    base = ("[Basic]\r\nName=Selftest\r\n\r\n[Triggers]\r\nKEEP=<none>,<none>,K,0,1,1,1,0\r\n\r\n"
            "[Events]\r\nKEEP=1,13,0,5\r\n\r\n[Actions]\r\nKEEP=1,16,0,0,0,0,0,0,A\r\n\r\n"
            "[Tags]\r\nKEEP=0,KEEP,KEEP\r\n\r\n[Waypoints]\r\n0=209123\r\n1=217131\r\n")
    one, count = build(base, "WLS-APOC", "3,APOC", [(60, 0), (120, 2)], 4)
    two, _ = build(one, "WLS-APOC", "3,APOC", [(60, 0), (120, 2)], 4)
    if one != two or "KEEP=" not in one or count != 8:
        fail("idempotent=%s keep=%s count=%d" % (one == two, "KEEP=" in one, count))
    houses = [mc.section_values(one, "WLS-APOC-%03d" % s).get("house") for s in range(4)]
    if houses != ["<Player @ %s>" % token(s) for s in range(4)]:
        fail("House letters drifted: %s" % houses)
    print("selftest: %d triggers (2 waves x 4 seats), House=<Player @ A..D>, action "
          "1,80,1,<Team>,0,0,0,0,<WP>, script 0=5,0, idempotent PASS" % count)
    print("selftest: 6 checks PASS")

def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", help="input map (.yrm/.map/.mpr)")
    parser.add_argument("--out", help="output map; omitted with --dry-run")
    parser.add_argument("--team-prefix", default="WLS-APOC")
    parser.add_argument("--units", default="3,APOC", help='TaskForce row, e.g. "3,APOC"')
    parser.add_argument("--at", action="append", default=[],
                        help='timer "seconds:repeat" (repeat 0 or 2); repeatable')
    parser.add_argument("--seats", type=int, default=4, help="one trigger per seat")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest: return selftest() or 0
    if not args.src or (not args.out and not args.dry_run):
        parser.error("--src and --out are required (unless --dry-run)")
    if not 1 <= args.seats <= 120: parser.error("--seats must be 1..120")
    waves = [part.partition(":")[0::2] for part in args.at]
    if any(not seconds.isdigit() or repeat not in ("0", "2") for seconds, repeat in waves):
        parser.error('--at wants "seconds:repeat" with repeat 0 or 2')
    waves = [(int(seconds), int(repeat)) for seconds, repeat in waves]

    text, added = build(mc.read_map(args.src), args.team_prefix, args.units, waves, args.seats)
    print("triggers    : %d new (%d wave(s) x %d seat(s)); "
          "action 1,80,1,<Team>,0,0,0,0,<WP>" % (added, len(waves), args.seats))
    print("teams / ai  : %d TeamTypes House=<Player @ A..%s>; TF %s = %s; Script %s = 0=5,0"
          % (args.seats, token(args.seats - 1), args.team_prefix + "-TF", args.units,
             args.team_prefix + "-S"))
    print("ASSERT: PASS (same id in 4 sections, Tags back-ref, House letter, script)")
    if args.dry_run:
        print("dry-run: not written")
        return 0
    mc.write_map(args.out, text)
    print("wrote %s (%d bytes)" % (args.out, len(text.encode("latin-1"))))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
