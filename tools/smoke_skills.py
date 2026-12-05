# -*- coding: utf-8 -*-
"""Four-direction smoke test for the tool chain (maps, INI, skills, AI).

Every case is one read-only command (or one in-memory drift assertion).  The
table below is the contract: expected exit code, required output fragments and
forbidden fragments.  A missing input is a SKIP, not a PASS: the point is to
prove the commands ran, not that they were skipped.

The harness also snapshots ``git status --porcelain`` before and after the run:
a smoke test that writes into the repository is a failure even when every
command exits 0.

    python tools/smoke_skills.py
    python tools/smoke_skills.py --only A1,C3 --verbose
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ".dsh/skills"
TIMEOUT = 120
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
#: Writable scratch root for fixtures and rebuilt maps.  The harness must stay
#: read-only inside the repository, so ``{tmp}`` expands here instead.
TMP = Path(tempfile.gettempdir()) / "stage4-smoke-skills"


@dataclass(frozen=True)
class Step:
    argv: tuple[str, ...]
    expect: Optional[int] = 0       # None = must be non-zero
    contains: tuple[str, ...] = ()
    forbid: tuple[str, ...] = ()


@dataclass(frozen=True)
class Case:
    id: str
    desc: str
    steps: tuple[Step, ...] = ()
    requires: tuple[str, ...] = ()  # repo-relative data; missing -> SKIP
    check: Optional[Callable[[], tuple[list[str], list[str]]]] = None
    prepare: Optional[Callable[[], None]] = None  # fixture writer, ``{tmp}`` only


def step(*argv, expect=0, contains=(), forbid=()):
    return Step(tuple(argv), expect, tuple(contains), tuple(forbid))


def case(case_id, desc, steps=(), requires=(), check=None, prepare=None):
    return Case(case_id, desc, tuple(steps), tuple(requires), check, prepare)


def skill(*parts):
    return "/".join((SKILLS,) + parts)


# ----------------------------------------------------------- drift assertion
def _assert_map_constants() -> tuple[tuple[str, ...], frozenset, str]:
    """assert_map's hardcoded selectors: import first, AST fallback."""
    path = ROOT / skill("ra2-map-architect", "scripts", "assert_map.py")
    try:
        spec = importlib.util.spec_from_file_location("_smoke_assert_map", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return (tuple(module.TRIGGER_CODE_PREFIXES),
                frozenset(module.TRIGGER_CODES), "import")
    except Exception:
        found = {}
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            target = node.targets[0] if isinstance(node, ast.Assign) else None
            if not isinstance(target, ast.Name) or target.id not in (
                    "TRIGGER_CODE_PREFIXES", "TRIGGER_CODES"):
                continue
            value = node.value
            if isinstance(value, ast.Call) and getattr(value.func, "id", "") \
                    == "frozenset":
                value = value.args[0]
            found[target.id] = ast.literal_eval(value)
        return (tuple(found["TRIGGER_CODE_PREFIXES"]),
                frozenset(found["TRIGGER_CODES"]), "ast")


def _known_trigger_codes() -> tuple[set, str]:
    """Every code the shared validator knows: import first, AST fallback."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        from ini_validator.spec import DEFAULT_SEVERITY
        return set(DEFAULT_SEVERITY), "import"
    except Exception:
        text = (ROOT / "tools" / "ini_validator" / "spec.py").read_text(
            encoding="utf-8")
        for node in ast.parse(text).body:
            target = node.targets[0] if isinstance(node, ast.Assign) else None
            if getattr(target, "id", "") == "DEFAULT_SEVERITY":
                return set(ast.literal_eval(node.value)), "ast"
        raise


def check_trigger_code_drift() -> tuple[list[str], list[str]]:
    """Every assert_map selector must resolve to codes the validator owns.

    The direction is assert_map -> ini_validator: a typo'd prefix, or a literal
    the validator renamed/dropped, is drift.  The two files stay coupled only
    through the shared code names, which this harness never edits.
    """
    prefixes, literals, how = _assert_map_constants()
    known, how_known = _known_trigger_codes()
    failures, notes = [], []
    if not prefixes and not literals:
        failures.append("assert_map 没有导出任何 trigger code 选择器")
    for code in sorted(literals):
        if code not in known:
            failures.append("字面量 %s 不是 ini_validator 已知 code" % code)
    for prefix in prefixes:
        matched = sorted(code for code in known if code.startswith(prefix))
        if not matched:
            failures.append("前缀 %s 匹配不到 ini_validator 任何已知 code"
                            % prefix)
        else:
            notes.append("%s -> %s" % (prefix, ", ".join(matched)))
    notes.append("提取方式：assert_map=%s，ini_validator=%s，已知 code %d 个"
                 % (how, how_known, len(known)))
    return failures, notes


#: Skills that share the first-round "grill-me" protocol.
GRILL_SKILLS = ("ra2-ai-choreographer", "ra2-ini-validator",
                "ra2-map-architect", "ra2-write-validator",
                "ra2-yr-vera20k-ini")
GRILL_SHARED = skill("_shared", "first-round-grill.md")


def check_first_round_gate() -> tuple[list[str], list[str]]:
    """Every ra2 skill points at the shared first-round gate; it has a self-check."""
    failures, notes = [], []
    for name in GRILL_SKILLS:
        path = ROOT / skill(name, "SKILL.md")
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            failures.append("%s/SKILL.md 读不到：%s" % (name, exc))
            continue
        if "首轮门" not in text:
            failures.append("%s/SKILL.md 缺「首轮门」" % name)
        if "first-round-grill.md" not in text:
            failures.append("%s/SKILL.md 未引用 first-round-grill.md" % name)
    try:
        text = (ROOT / GRILL_SHARED).read_text(encoding="utf-8",
                                               errors="replace")
    except OSError as exc:
        failures.append("%s 读不到：%s" % (GRILL_SHARED, exc))
    else:
        if "覆盖自查" not in text:
            failures.append("%s 缺「覆盖自查」" % GRILL_SHARED)
    notes.append("检查 %d 个 SKILL.md + %s" % (len(GRILL_SKILLS), GRILL_SHARED))
    return failures, notes


#: Files that must carry the WLS default prefix; minimum occurrences each.
WLS_FILES = (
    (skill("_shared", "first-round-grill.md"), 2),
    (skill("ra2-yr-vera20k-ini", "SKILL.md"), 1),
    (skill("ra2-map-architect", "SKILL.md"), 1),
    (skill("ra2-ai-choreographer", "SKILL.md"), 1),
    (skill("ra2-write-validator", "SKILL.md"), 1),
)


def check_wls_prefix() -> tuple[list[str], list[str]]:
    """Skill-created objects use WLS, and the convention stays out of data."""
    failures, notes = [], []
    for rel, minimum in WLS_FILES:
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            failures.append("%s 读不到：%s" % (rel, exc))
            continue
        count = text.count("WLS")
        if count < minimum:
            failures.append("%s 只有 %d 处 WLS，需 ≥%d"
                            % (rel, count, minimum))
        else:
            notes.append("%s WLS=%d" % (rel, count))
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--", "maps", "mod"], cwd=ROOT,
            capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        failures.append("git status 无法运行：%r" % (exc,))
    else:
        dirty = result.stdout.decode("utf-8", "replace").strip()
        if result.returncode != 0:
            failures.append("git status -- maps mod 失败（exit %d）：%s"
                            % (result.returncode,
                               result.stderr.decode("utf-8", "replace")
                               .strip()))
        elif dirty:
            failures.append("前缀约定不得碰数据/产物，但 maps/ mod/ 有改动：%s"
                            % dirty)
        else:
            notes.append("git status --porcelain -- maps mod 为空")
    return failures, notes


# ---------------------------------------------------------------- the matrix
def _check_rules(rel: str, fragments: tuple[str, ...]):
    """A skill must keep the rule text that earlier cold runs had to learn.

    These are frozen *rules*, not frozen titles or dates: the assertions name
    the commands / wording the docs must keep, so a rewrite is free to change
    headings and examples as long as the rule survives.
    """
    def check() -> tuple[list[str], list[str]]:
        path = ROOT / rel
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ["%s 读不到：%s" % (rel, exc)], []
        missing = [fragment for fragment in fragments if fragment not in text]
        failures = ["%s 缺规则断言 %r" % (rel, item) for item in missing]
        notes = ["%s 命中 %d/%d 条规则断言"
                 % (rel, len(fragments) - len(missing), len(fragments))]
        return failures, notes
    return check


#: Fixtures for the trigger checker.  Written to ``%TEMP%``, never to the repo:
#: a campaign map is any map whose trigger block must survive without a lobby
#: ``[Header]``, and a dangling tag is the smallest reference break there is.
CAMPAIGN_NO_HEADER = """\
[Basic]
Name=Campaign Smoke
NewINIFormat=4

[Map]
Size=0,0,4,4
LocalSize=0,0,4,4
Theater=TEMPERATE

[Waypoints]
0=1000003
1=1000004

[Triggers]
01000000=<none>,<none>,CampaignSmoke,0,1,1,1,0
[Events]
01000000=1,13,0,60
[Actions]
01000000=1,16,0,0,0,0,0,0,0
[Tags]
01000001=0,CampaignSmoke,01000000
"""

DANGLING_TAG = """\
[Basic]
Name=Dangling Tag Smoke
NewINIFormat=4

[Map]
Size=0,0,4,4
LocalSize=0,0,4,4
Theater=TEMPERATE

[Waypoints]
0=1000003

[Triggers]
01000000=<none>,<none>,DanglingSmoke,0,1,1,1,0
[Events]
01000000=1,13,0,60
[Actions]
01000000=1,16,0,0,0,0,0,0,0
[Tags]
01000001=0,DanglingSmoke,010000FF
"""


def _write_fixture(name: str, text: str) -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    (TMP / name).write_text(text, encoding="utf-8")


def _prepare_campaign_map() -> None:
    _write_fixture("campaign-no-header.map", CAMPAIGN_NO_HEADER)


def _prepare_dangling_tag() -> None:
    _write_fixture("dangling-tag.map", DANGLING_TAG)


#: N22's negative tree: canonical commands plus one banned marker and one
#: out-of-bounds citation, so the gate is proven to fail, not just to pass.
NEGATIVE_SKILL_DOC = """\
canonical: --profile rules --profile art build_mass_skirmish.py
addtrigger map_edit.py info --fail-on error
a forbidden marker: 阶段 2
a broken citation: tools/smoke_skills.py:99999
"""


def _prepare_negative_skills() -> None:
    root = TMP / "negative-skills"
    root.mkdir(parents=True, exist_ok=True)
    (root / "bad.md").write_text(NEGATIVE_SKILL_DOC, encoding="utf-8")


#: Flat120's only object row and the tag it points at.  N28 rewrites just the
#: tag field: `NOPE_TAG` is dangling, `None` is the engine's "no tag" sentinel.
OBJECT_TAG_ROW = b"0=Neutral,ZAIKEEP,600,27,498,0,ZAIKEEPANCHOR"
OBJECT_TAG_PREFIX = b"0=Neutral,ZAIKEEP,600,27,498,0,"


def _write_object_tag_map(name: str, tag: bytes) -> None:
    src = (ROOT / "maps/SuperAI-Flat120.yrm").read_bytes()
    if OBJECT_TAG_ROW not in src:
        raise OSError("SuperAI-Flat120.yrm 的 [Structures] 样例行变了：%r"
                      % OBJECT_TAG_ROW)
    (TMP / name).write_bytes(src.replace(OBJECT_TAG_ROW,
                                         OBJECT_TAG_PREFIX + tag, 1))


def _prepare_object_tags() -> None:
    _write_object_tag_map("object-tag-dangling.yrm", b"NOPE_TAG")
    _write_object_tag_map("object-tag-none.yrm", b"None")


CASES = (
    case("A1", "rules 静态门禁仍 0 error",
         [step("tools/check_ini.py", "--profile", "rules", "--fail-on",
               "error", "mod/MassSkirmish/rulesmd.ini",
               contains=["0 error"])],
         ["mod/MassSkirmish/rulesmd.ini"]),
    case("A2", "write-validator unit 用例 PASS",
         [step(skill("ra2-write-validator", "scripts", "validate.py"), "unit",
               "--rules-dir", "mod/MassSkirmish", contains=["PASS"])],
         ["mod/MassSkirmish"]),
    case("A3", "retail 键索引可查询（缺 data 即 SKIP）",
         [step(skill("ra2-yr-vera20k-ini", "scripts", "lookup.py"),
               "--key", "Armor", contains=["KEY Armor"])],
         [skill("ra2-yr-vera20k-ini", "data")]),
    case("B1", "build_maps info 读出 maxplayers",
         [step("tools/build_maps.py", "info", "--src",
               "maps/SuperAI-Flat120.yrm", contains=["maxplayers"])],
         ["maps/SuperAI-Flat120.yrm"]),
    case("B2", "map_edit info + assert_map 用例断言",
         [step(skill("ra2-map-architect", "scripts", "map_edit.py"), "info",
               "--src", "maps/SuperAI-Flat120.yrm"),
          step(skill("ra2-map-architect", "scripts", "assert_map.py"),
               "--src", "maps/SuperAI-Desert500-120-Air.yrm",
               "--expect", "desert-500x100-120-air", contains=["PASS"])],
         ["maps/SuperAI-Flat120.yrm", "maps/SuperAI-Desert500-120-Air.yrm",
          skill("ra2-map-architect", "cases", "desert-500x100-120-air",
                "expect.toml")]),
    case("B3", "map profile 静态门禁 PASS",
         [step("tools/check_ini.py", "--profile", "map", "--fail-on", "error",
               "maps/SuperAI-Flat120.yrm", contains=["PASS"])],
         ["maps/SuperAI-Flat120.yrm"]),
    case("C1", "触发器引用闭包 OK",
         [step(skill("ra2-map-architect", "scripts", "check_triggers.py"),
               "--src", "maps/SuperAI-Flat120.yrm", contains=["OK"])],
         ["maps/SuperAI-Flat120.yrm"]),
    case("C2", "观战锚点预览落在 in_playfield",
         [step("tools/add_spectator_anchor.py", "maps/SuperAI-Flat120.yrm",
               "--dry-run", contains=["in_playfield"])],
         ["maps/SuperAI-Flat120.yrm"]),
    case("C3", "非地图喂 check_triggers 必须拒绝（不是地图）",
         [step(skill("ra2-map-architect", "scripts", "check_triggers.py"),
               "--src", "mod/MassSkirmish/aimd.ini", expect=None,
               contains=["不是地图"],
               forbid=["no trigger sections", "Traceback"])],
         ["mod/MassSkirmish/aimd.ini"]),
    case("D1", "阶梯设计门禁 --strict PASS",
         [step("tools/check_team_ladders.py", "--strict", contains=["PASS"])],
         ["tools/team_ladders.toml"]),
    case("D2", "设计 vs aimd 产物门禁 PASS",
         [step("tools/check_team_ladders.py", "--aimd",
               "mod/MassSkirmish/aimd.ini", "--strict", contains=["PASS"])],
         ["mod/MassSkirmish/aimd.ini", "tools/team_ladders.toml"]),
    case("D3", "aimd profile 静态门禁 0 error",
         [step("tools/check_ini.py", "--profile", "aimd", "--fail-on",
               "error", "mod/MassSkirmish/aimd.ini", contains=["0 error"])],
         ["mod/MassSkirmish/aimd.ini"]),
    case("N1", "缺失地图：一行报错、无 traceback",
         [step("tools/build_maps.py", "info", "--src",
               "maps/__not_exist__.yrm", expect=None,
               contains=["不存在"], forbid=["Traceback"])]),
    case("N2", "map profile 拒绝 rulesmd（报 missing [Basic]）",
         [step("tools/check_ini.py", "--profile", "map", "--fail-on", "error",
               "mod/MassSkirmish/rulesmd.ini", expect=None,
               contains=["[Basic]"])],
         ["mod/MassSkirmish/rulesmd.ini"]),
    case("N3", "aimd 生成器 --help 说明本文件不提供独立命令",
         [step("tools/mass_skirmish_aimd.py", "--help",
               contains=["不提供独立构建命令"])]),
    case("N4", "锚点写模式缺 --out 必须拒绝",
         [step("tools/add_spectator_anchor.py", "maps/SuperAI-Flat120.yrm",
               expect=None, contains=["预览用 --dry-run"],
               forbid=["in_playfield"])],
         ["maps/SuperAI-Flat120.yrm"]),
    case("N5", "assert_map 触发器选择器与 ini_validator 不漂移",
         check=check_trigger_code_drift),
    case("N6", "map_edit build 缺 --out/--case-dir 必须拒绝",
         [step(skill("ra2-map-architect", "scripts", "map_edit.py"), "build",
               "--case", "desert-500x100-120-air", expect=None,
               contains=["--case-dir"], forbid=["written"])]),
    case("N7", "check_ini --profile help 写明 auto 语义",
         [step("tools/check_ini.py", "--help",
               contains=["--profile", "auto", "rulesmd"])]),
    case("N8", "首轮门文本存在（5 个 SKILL.md + 共享协议）",
         check=check_first_round_gate),
    case("N9", "build_map build 缺 --out 必须拒绝",
         [step(skill("ra2-map-architect", "scripts", "build_map.py"), "build",
               "--case", "desert-500x100-120-air", expect=None,
               contains=["--out"], forbid=["written"])],
         [skill("ra2-map-architect", "cases", "desert-500x100-120-air"),
          skill("ra2-map-architect", "cases", "desert-500x100-120-air",
                "expect.toml")]),
    case("N10", "skill 默认前缀 WLS 未回退",
         check=check_wls_prefix),
    case("N11", "规则文本：共享协议保留「组合语义」单行规定",
         check=_check_rules(
             skill("_shared", "first-round-grill.md"),
             ("通用前置第 2 项（组合语义）必须单独成行",))),
    case("N12", "规则文本：单位 skill 保留双武器/默认关闭开关/严格门禁红线",
         check=_check_rules(
             skill("ra2-yr-vera20k-ini", "SKILL.md"),
             ("Weapon1/2", "默认关闭的开关", "validate.py unit --strict"))),
    case("N13", "规则文本：地图 skill 保留隘口/动作 80/按户刷兵红线",
         check=_check_rules(
             skill("ra2-map-architect", "SKILL.md"),
             ("隘口", "动作 80", "<Player @ X>", "逐字节相同"))),
    case("N14", "规则文本：队伍 skill 保留加队≠改队/tech_level/必问项红线",
         check=_check_rules(
             skill("ra2-ai-choreographer", "SKILL.md"),
             ("加队 ≠ 改队", "tech_level", "仍是必问项"))),
    case("N15", "add_wall 四轴向自测通过",
         [step(skill("ra2-map-architect", "scripts", "add_wall.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N16", "add_drop 自测通过",
         [step(skill("ra2-map-architect", "scripts", "add_drop.py"),
               "--selftest", contains=["checks PASS"])]),
    # Terrain tools: the tileset arithmetic, the shore formatter and the cliff
    # patch stamper each keep a synthetic self-test, so the smoke run never needs
    # a map file (and never writes one).
    case("N17", "theater_terrain 剧场瓦片区间自测通过",
         [step(skill("ra2-map-architect", "scripts", "theater_terrain.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N18", "format_shore 边缘格式化自测通过",
         [step(skill("ra2-map-architect", "scripts", "format_shore.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N19", "add_cliff 崖坡补丁移植自测通过",
         [step(skill("ra2-map-architect", "scripts", "add_cliff.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N20", "cliff_oracle 崖件诊断自测通过",
         [step(skill("ra2-map-architect", "scripts", "cliff_oracle.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N21", "repair_terrain 放大图地形修复自测通过",
         [step(skill("ra2-map-architect", "scripts", "repair_terrain.py"),
               "--selftest", contains=["checks PASS"])]),
    case("N22", "skill 文档零禁词、path:line 引用全部可解析（含反例）",
         [step("tools/check_skill_refs.py", "--skills", ".dsh/skills",
               contains=["violations: 0"]),
          step("tools/check_skill_refs.py", "--skills",
               "{tmp}/negative-skills", expect=None,
               contains=["禁词", "行号越界", "violations: 2"])],
         prepare=_prepare_negative_skills),
    case("N23", "addtrigger --help / --selftest / dry-run 行为自测",
         [step("tools/build_maps.py", "addtrigger", "--help",
               contains=["--dry-run", "--event", "--action", "--selftest"]),
          step("tools/build_maps.py", "addtrigger", "--selftest",
               contains=["checks PASS"], forbid=["FAIL"]),
          step("tools/build_maps.py", "addtrigger", "--src",
               "maps/SuperAI-Flat120.yrm", "--name", "SMOKE_T6_ADDTRIGGER",
               "--event", "13:60", "--action", "1,16,0,0,0,0,0,0,A",
               "--dry-run",
               contains=["[Triggers]", "[Events]", "[Actions]", "[Tags]",
                         "dry-run: not written"])],
         ["maps/SuperAI-Flat120.yrm"]),
    # N24/N25: the trigger checker must treat a lobby [Header] as optional and
    # still fail a dangling tag.  Both fixtures live under %TEMP% so the repo
    # stays untouched (git-guard proves it).
    case("N24", "无 [Header] 的战役图 check_triggers 通过",
         [step(skill("ra2-map-architect", "scripts", "check_triggers.py"),
               "--src", "{tmp}/campaign-no-header.map",
               contains=["OK", "1 triggers", "1 tags"])],
         prepare=_prepare_campaign_map),
    case("N25", "悬空 tag fixture 报 error",
         [step(skill("ra2-map-architect", "scripts", "check_triggers.py"),
               "--src", "{tmp}/dangling-tag.map", expect=None,
               contains=["FAIL", "dangling reference", "map/orphan-tag"],
               forbid=["Traceback"])],
         prepare=_prepare_dangling_tag),
    case("N26", "A/B/C 三条能力路径命令实跑（输出只写 %TEMP%）",
         [step(skill("ra2-yr-vera20k-ini", "scripts", "lookup.py"),
               "--key", "Armor", contains=["KEY Armor"]),
          step("tools/check_ini.py", "--profile", "rules", "--fail-on",
               "error", "mod/MassSkirmish/rulesmd.ini", contains=["0 error"]),
          step("tools/check_ini.py", "--profile", "art", "--fail-on",
               "error", "mod/MassSkirmish/artmd.ini", contains=["0 error"]),
          step(skill("ra2-map-architect", "scripts", "map_edit.py"),
               "info", "--src", "maps/SuperAI-Flat120.yrm",
               contains=["maxplayers"]),
          step(skill("ra2-map-architect", "scripts", "build_map.py"),
               "build", "--case",
               skill("ra2-map-architect", "cases", "desert-500x100-120-air"),
               "--out", "{tmp}/ab-path-case.yrm", contains=["written"]),
          step("tools/check_ini.py", "--profile", "map", "--fail-on",
               "error", "{tmp}/ab-path-case.yrm", contains=["PASS"]),
          step(skill("ra2-map-architect", "scripts", "add_drop.py"),
               "--src", "maps/SuperAI-Flat120.yrm", "--team-prefix",
               "WLS-SMOKE", "--units", "3,APOC", "--at", "60:0",
               "--seats", "2", "--dry-run",
               contains=["ASSERT: PASS", "dry-run: not written"]),
          step("tools/build_maps.py", "addtrigger", "--src",
               "maps/SuperAI-Flat120.yrm", "--name", "SMOKE_T6_PATH",
               "--event", "13:60", "--action", "1,16,0,0,0,0,0,0,A",
               "--dry-run", contains=["dry-run: not written"])],
         ["mod/MassSkirmish/artmd.ini", "maps/SuperAI-Flat120.yrm",
          skill("ra2-yr-vera20k-ini", "data"),
          skill("ra2-map-architect", "cases", "desert-500x100-120-air")]),
    case("N27", "validate.py --fail-on 阈值可查且有行为",
         [step(skill("ra2-write-validator", "scripts", "validate.py"),
               "--help", contains=["--fail-on", "never"]),
          step(skill("ra2-write-validator", "scripts", "validate.py"),
               "unit", "--rules-dir", "mod/MassSkirmish", "--fail-on",
               "never", contains=["RESULT: PASS"])],
         ["mod/MassSkirmish"]),
    # N28: object -> [Tags] is a separate reference from tag -> trigger
    # (N25 covers that one).  Both fixtures are byte copies of Flat120 under
    # %TEMP% with only the [Structures] tag field rewritten.
    case("N28", "对象 tag 悬空报 map/object-tag-dangling，None 不算引用",
         [step("tools/check_ini.py", "--profile", "map", "--fail-on",
               "error", "{tmp}/object-tag-dangling.yrm", expect=None,
               contains=["map/object-tag-dangling", "FAIL"],
               forbid=["map/orphan-tag", "Traceback"]),
          step("tools/check_ini.py", "--profile", "map", "--fail-on",
               "error", "{tmp}/object-tag-none.yrm", contains=["PASS"],
               forbid=["map/object-tag-dangling", "Traceback"])],
         ["maps/SuperAI-Flat120.yrm"],
         prepare=_prepare_object_tags),
)


# ------------------------------------------------------------------- runner
def git_status() -> Optional[list[str]]:
    try:
        result = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", "replace").splitlines()


def run_step(item: Step) -> tuple[bool, str, str]:
    argv = tuple(part.replace("{tmp}", str(TMP)) for part in item.argv)
    try:
        result = subprocess.run([sys.executable, *argv], cwd=ROOT,
                                env=ENV, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "超时（%ds）" % TIMEOUT, ""
    output = ((result.stdout or b"") + (result.stderr or b"")).decode(
        "utf-8", "replace")
    problems = []
    if item.expect is None:
        if result.returncode == 0:
            problems.append("exit 0，期望非 0")
    elif result.returncode != item.expect:
        problems.append("exit %d，期望 %d" % (result.returncode, item.expect))
    for fragment in item.contains:
        if fragment not in output:
            problems.append("缺少输出 %r" % fragment)
    for fragment in item.forbid:
        if fragment in output:
            problems.append("出现禁止片段 %r" % fragment)
    return not problems, "; ".join(problems), output


def run_case(item: Case, verbose: bool) -> tuple[str, str, str]:
    missing = [path for path in item.requires if not (ROOT / path).exists()]
    if missing:
        return "SKIP", "缺前置数据：%s" % ", ".join(missing), ""
    if item.prepare is not None:
        try:
            item.prepare()
        except OSError as exc:
            return "FAIL", "写入 %TEMP% fixture 失败：%s" % exc, ""
    if item.check is not None:
        failures, notes = item.check()
        if failures:
            return "FAIL", "; ".join(failures), "\n".join(notes)
        return "PASS", "", "\n".join(notes) if verbose else ""
    output = []
    for index, one in enumerate(item.steps, start=1):
        ok, detail, text = run_step(one)
        output.append("$ %s\n%s" % (
            " ".join(part.replace("{tmp}", str(TMP)) for part in one.argv),
            text.rstrip()))
        if not ok:
            prefix = "步骤 %d/%d：" % (index, len(item.steps)) \
                if len(item.steps) > 1 else ""
            return "FAIL", prefix + detail, "\n".join(output)
    return "PASS", "", "\n".join(output) if verbose else ""


def _print_output(text: str, verbose: bool) -> None:
    lines = text.splitlines()
    if not verbose and len(lines) > 30:
        text = "\n".join(["... (%d lines elided)" % (len(lines) - 30)]
                         + lines[-30:])
    for line in text.splitlines():
        print("    " + line)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="四方向工具链只读冒烟（地图/INI/Skill/AI）。")
    parser.add_argument("--only", action="append", metavar="ID[,ID]",
                        help="只跑这些用例，如 A1,C3（可重复）")
    parser.add_argument("--verbose", action="store_true",
                        help="打印每条命令的完整输出")
    args = parser.parse_args(argv)

    by_id = {item.id.upper(): item for item in CASES}
    if args.only:
        cases, unknown = [], []
        for token in args.only:
            for item in token.split(","):
                item = item.strip().upper()
                if item in by_id:
                    cases.append(by_id[item])
                elif item:
                    unknown.append(item)
        if unknown:
            print("--only: 未知用例 %s（可用：%s）"
                  % (", ".join(unknown), " ".join(by_id)), file=sys.stderr)
            return 2
    else:
        cases = list(CASES)

    before = git_status()
    passed = failed = skipped = 0
    for item in cases:
        status, detail, output = run_case(item, args.verbose)
        if status == "PASS":
            passed += 1
        elif status == "SKIP":
            skipped += 1
        else:
            failed += 1
        print("[%s] %s %s%s" % (status, item.id, item.desc,
                                (": " + detail) if detail else ""))
        if output and (args.verbose or status == "FAIL"):
            _print_output(output, args.verbose)

    after = git_status()
    total = len(cases) + 1
    if before is None or after is None:
        print("[SKIP] git-guard 无法运行 git status --porcelain")
        skipped += 1
    elif before != after:
        old, new = set(before), set(after)
        print("[FAIL] git-guard 冒烟期间工作区发生变化：")
        for line in (["- " + x for x in before if x not in new]
                     + ["+ " + x for x in after if x not in old])[:10]:
            print("  " + line)
        failed += 1
    else:
        print("[PASS] git-guard 冒烟前后 git status --porcelain 一致")
        passed += 1
    print("\nPASS %d/%d (SKIP %d)" % (passed, total, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
