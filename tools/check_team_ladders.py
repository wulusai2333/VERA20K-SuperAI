#!/usr/bin/env python3
"""AI 队伍阶梯验算器（设计资产，不参与构建 / 不安装 / 不写 mod 数据）。

读取 tools/team_ladders.toml，做两层验算：

1. 静态设计验算（始终执行）：
   - 结构：ID / team_id 唯一、intervals 在 1..max_count、slots>=1、max>=1、
     difficulty 三位 0/1、script / weight 合法。
   - 条件：condition_rows（==N / >=N / >N / <=N / <N / !=N）展开集合必须等于
     intervals 展开集合；0 座不得激活任何队伍。
   - 阶梯：空指部并集口径按每档 sum(size) <= 座数 * pads_per_building、槽位 <= slot_cap，
     同尺寸（pads=true 的队）不得重复激活；地面 exclusive 口径按 side 每档恰好一档，
     单侧槽位 <= slot_cap；functional 是 condition=-1 常驻队，不分档。
2. --aimd 交叉校验（给出 aimd.ini 时执行）：
   - 每队 TeamType 必须在 [TeamTypes] 注册且存在同名 section；
   - TaskForce 的 (count,unit) 之和 == size/units，Max / Script 与 TOML 一致；
   - Team1 == team_id 的 AITriggerTypes 逐条核对 condition / object / mask
     （word0=amount、word1=operator）/ side / 难度三位 / weight；
   - 用「每个 building 类型独立、同座数多条并集」重算触发集合，与 intervals 比对，
     条件行多重集与 condition_rows 比对；多一条、少一条、amount/operator 错都算 error；
   - 用 aimd 实际集合复核空指部停机位 / 地面单侧槽位。

退出码：--strict 且存在 error 时为 1；否则 0。缺 --aimd 时行为与旧版静态验算一致。

用法：
    python tools/check_team_ladders.py                    # 终端逐档表 + 验算报告
    python tools/check_team_ladders.py --strict           # error 时 exit 1（CI 用）
    python tools/check_team_ladders.py --markdown         # 只输出可贴文档的 Markdown 表
    python tools/check_team_ladders.py --json             # 机器可读结果
    python tools/check_team_ladders.py --aimd .local/tmp-ladder/aimd.ini --strict
    python tools/check_team_ladders.py --toml 其他文件.toml

只依赖 Python 3.11+ 标准库（tomllib / argparse / json / pathlib / dataclasses / re）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TOML = Path(__file__).resolve().with_name("team_ladders.toml")
AIRFIELD_KEY = "airfield"
FUNCTIONAL_KEY = "functional"
META_KEYS = {"schema_version", "updated", "source"}
SCHEMA_VERSION = 2
DIFFICULTY_RE = re.compile(r"^[01]{3}$")
ROW_RE = re.compile(r"^(<=|>=|==|!=|<|>)\s*(\d+)$")
MASK_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
# operator: 0 <  1 <=  2 ==  3 >=  4 >  5 !=
OP_TEXT = {0: "<", 1: "<=", 2: "==", 3: ">=", 4: ">", 5: "!="}

SECTION_COUNT_KEYS = {
    "label", "mode", "gate", "max_count", "slot_cap", "pads_per_building",
    "building_types", "korea_building", "buildings", "building", "note",
}
SECTION_ALWAYS_KEYS = {"label", "gate", "note"}
TEAM_KEYS = {
    "id", "team_id", "label", "side", "size", "units", "slots", "script",
    "max", "difficulty", "weight", "intervals", "condition_rows", "pads",
    "building_types", "note", "owner",
}
_MISSING = object()


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------

def use_utf8_stdout() -> None:
    """Windows 下 stdout 被管道捕获时默认是 cp936，统一转 UTF-8 避免中文炸掉。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):  # pragma: no cover - 极端环境
                pass


@dataclass
class Problem:
    level: str  # error / warn / note
    message: str


@dataclass
class Team:
    id: str
    team_id: str
    section: str
    slots: int
    script: str
    max_teams: int
    difficulty: str
    weight: float
    size: int | None = None        # 空指部：每队飞机数
    units: int | None = None       # 地面 / 职能：每队单位数
    side: int | None = None        # 1 盟 / 2 苏 / 3 尤；空指部可 None
    active: set[int] = field(default_factory=set)      # TOML intervals 展开
    actual: set[int] = field(default_factory=set)      # --aimd 触发集合
    rows: list[str] = field(default_factory=list)
    row_sets: list[tuple[str, set[int]]] = field(default_factory=list)
    pads: bool = True
    building_types: list[str] = field(default_factory=list)
    note: str = ""
    owner: str = "<all>"            # 触发器 owner 门控（默认 <all>）


@dataclass
class Building:
    key: str
    label: str
    mode: str  # exclusive / additive / always
    gate: str  # count / always
    max_count: int
    slot_cap: int
    pads_per_building: int
    building_types: list[str]   # 空指部：算数的建筑类型
    bindings: list[str]         # 地面：按 side 绑定的建筑
    teams: list[Team] = field(default_factory=list)
    note: str = ""


def _get_int(raw: dict, key: str, where: str, problems: list[Problem],
             *, minimum: int | None = None, maximum: int | None = None,
             default: object = _MISSING) -> int | None:
    if key not in raw:
        if default is not _MISSING:
            return default  # type: ignore[return-value]
        problems.append(Problem("error", f"{where}: 缺少整数字段 {key!r}"))
        return None
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        problems.append(Problem("error", f"{where}: {key} 必须是整数，实为 {value!r}"))
        return None
    if minimum is not None and value < minimum:
        problems.append(Problem("error", f"{where}: {key}={value} 必须 >= {minimum}"))
        return None
    if maximum is not None and value > maximum:
        problems.append(Problem("error", f"{where}: {key}={value} 必须 <= {maximum}"))
        return None
    return value


def _get_str(raw: dict, key: str, where: str, problems: list[Problem],
             *, required: bool = True) -> str | None:
    if key not in raw:
        if required:
            problems.append(Problem("error", f"{where}: 缺少字段 {key!r}"))
        return None
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        problems.append(Problem("error", f"{where}: {key} 必须是非空字符串，实为 {value!r}"))
        return None
    return value.strip()


def _get_bool(raw: dict, key: str, where: str, problems: list[Problem],
              default: bool) -> bool:
    if key not in raw:
        return default
    value = raw.get(key)
    if not isinstance(value, bool):
        problems.append(Problem("error", f"{where}: {key} 必须是 true/false，实为 {value!r}"))
        return default
    return value


def _get_str_list(raw: dict, key: str, where: str, problems: list[Problem],
                  *, required: bool = True) -> list[str]:
    if key not in raw:
        if required:
            problems.append(Problem("error", f"{where}: 缺少字符串数组 {key!r}"))
        return []
    value = raw.get(key)
    if (not isinstance(value, list) or not value
            or any(not isinstance(item, str) or not item.strip() for item in value)):
        problems.append(Problem("error", f"{where}: {key} 必须是非空字符串数组，实为 {value!r}"))
        return []
    return [item.strip() for item in value]


def _get_weight(raw: dict, where: str, problems: list[Problem]) -> float | None:
    value = raw.get("weight")
    if value is None:
        problems.append(Problem("error", f"{where}: 缺少 weight"))
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        problems.append(Problem("error", f"{where}: weight 必须是数字，实为 {value!r}"))
        return None
    if value < 0:
        problems.append(Problem("error", f"{where}: weight={value} 不能为负"))
        return None
    return float(value)


def compact(values: set[int]) -> str:
    if not values:
        return "空集"
    ordered = sorted(values)
    spans: list[tuple[int, int]] = []
    start = prev = ordered[0]
    for value in ordered[1:]:
        if value == prev + 1:
            prev = value
            continue
        spans.append((start, prev))
        start = prev = value
    spans.append((start, prev))
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in spans)


def runs_of(values: set[int]) -> list[tuple[int, int]]:
    if not values:
        return []
    ordered = sorted(values)
    spans: list[tuple[int, int]] = []
    start = prev = ordered[0]
    for value in ordered[1:]:
        if value == prev + 1:
            prev = value
            continue
        spans.append((start, prev))
        start = prev = value
    spans.append((start, prev))
    return spans


def _fmt_counter(counter: Counter) -> str:
    parts = [text if count == 1 else f"{text}×{count}"
             for text, count in sorted(counter.items())]
    return "、".join(parts) if parts else "无"


def expand_condition(op: str, value: int, max_count: int) -> set[int]:
    if op == "==":
        return {value}
    if op == ">=":
        return set(range(value, max_count + 1))
    if op == ">":
        return set(range(value + 1, max_count + 1))
    if op == "<=":
        return set(range(0, value + 1))
    if op == "!=":
        return set(range(0, max_count + 1)) - {value}
    return set(range(0, value))  # "<"


def expand_mask(op: int, amount: int, max_count: int) -> set[int]:
    if op == 0:
        return set(range(0, amount))
    if op == 1:
        return set(range(0, amount + 1))
    if op == 2:
        return {amount}
    if op == 3:
        return set(range(amount, max_count + 1))
    if op == 4:
        return set(range(amount + 1, max_count + 1))
    return set(range(0, max_count + 1)) - {amount}


# --------------------------------------------------------------------------
# TOML 解析
# --------------------------------------------------------------------------

def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="验算 tools/team_ladders.toml 的 AI 队伍阶梯（设计资产，不碰 mod）。",
    )
    parser.add_argument("--toml", type=Path, default=DEFAULT_TOML, help="TOML 数据源路径")
    parser.add_argument("--strict", action="store_true", help="error 时 exit 1")
    parser.add_argument("--markdown", action="store_true", help="输出可贴文档的 Markdown 表（报告走 stderr）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 结果")
    parser.add_argument("--aimd", type=Path, default=None,
                        help="aimd.ini 路径：与 TOML 逐队交叉校验（TeamType / TaskForce / AITriggerTypes）")
    return parser.parse_args(argv)


def load_toml(path: Path, problems: list[Problem]) -> dict:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        raise SystemExit(f"找不到 TOML 数据源：{path}")
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"TOML 解析失败（{path}）：{exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"TOML 顶层必须是表：{path}")
    version = data.get("schema_version")
    if version is None:
        problems.append(Problem("warn", f"缺少 schema_version；当前脚本按 {SCHEMA_VERSION} 处理"))
    elif version != SCHEMA_VERSION:
        problems.append(Problem(
            "warn", f"schema_version={version!r}，脚本只认 {SCHEMA_VERSION}"))
    return data


def expand_conditions(rows: object, max_count: int, where: str,
                      problems: list[Problem]) -> list[tuple[str, set[int]]]:
    if not isinstance(rows, list) or not rows:
        problems.append(Problem("error", f"{where}: condition_rows 必须是非空字符串数组"))
        return []
    parsed: list[tuple[str, set[int]]] = []
    seen: set[str] = set()
    for raw in rows:
        if not isinstance(raw, str):
            problems.append(Problem("error", f"{where}: 条件行 {raw!r} 不是字符串"))
            continue
        text = raw.strip()
        if text in seen:
            problems.append(Problem("warn", f"{where}: 条件行 {text!r} 重复"))
        seen.add(text)
        match = ROW_RE.match(text)
        if not match:
            problems.append(Problem(
                "error",
                f"{where}: 条件行 {text!r} 不是 ==N / >=N / >N / <=N / <N / !=N 形式",
            ))
            continue
        op = match.group(1)
        value = int(match.group(2))
        if value < 0 or value > max_count:
            problems.append(Problem(
                "error", f"{where}: 条件行 {text!r} 的 N={value} 超出 0..{max_count}"))
            continue
        values = expand_condition(op, value, max_count)
        if not values:
            problems.append(Problem(
                "error", f"{where}: 条件行 {text!r} 在 0..{max_count} 内不覆盖任何座数"))
            continue
        parsed.append((text, values))
    return parsed


def parse_intervals(raw: dict, max_count: int, where: str,
                    problems: list[Problem]) -> set[int] | None:
    value = raw.get("intervals")
    if not isinstance(value, list) or not value:
        problems.append(Problem("error", f"{where}: intervals 必须是非空列表 [[a, b], ...]"))
        return None
    active: set[int] = set()
    ok = True
    for index, pair in enumerate(value):
        if (not isinstance(pair, list) or len(pair) != 2
                or any(isinstance(item, bool) or not isinstance(item, int) for item in pair)):
            problems.append(Problem("error", f"{where}: intervals[{index}]={pair!r} 必须是 [a, b]"))
            ok = False
            continue
        low, high = pair
        if not (1 <= low <= high <= max_count):
            problems.append(Problem(
                "error",
                f"{where}: intervals[{index}]=[{low}, {high}] 必须满足 "
                f"1 <= a <= b <= {max_count}（0 座不得激活任何队伍）",
            ))
            ok = False
            continue
        active.update(range(low, high + 1))
    return active if ok else None


def allowed_buildings(building: Building, team: Team) -> list[str]:
    if team.building_types:
        return team.building_types
    if building.key == AIRFIELD_KEY:
        return building.building_types
    if len(building.bindings) == 1:
        return list(building.bindings)
    if team.side is not None and 1 <= team.side <= len(building.bindings):
        return [building.bindings[team.side - 1]]
    return []


def parse_team(raw: dict, index: int, building: Building,
               problems: list[Problem]) -> Team | None:
    raw_id = raw.get("id")
    where = f"{building.label}队伍 {raw_id if isinstance(raw_id, str) else f'#{index}'}"
    team_id = _get_str(raw, "id", where, problems)
    aimd_id = _get_str(raw, "team_id", where, problems)
    if team_id is not None:
        where = f"{building.label}队伍 {team_id}"

    size = units = None
    if building.key == AIRFIELD_KEY:
        size = _get_int(raw, "size", where, problems, minimum=1)
    else:
        units = _get_int(raw, "units", where, problems, minimum=1)
    slots = _get_int(raw, "slots", where, problems, minimum=1, default=1)
    script = _get_str(raw, "script", where, problems)
    max_teams = _get_int(raw, "max", where, problems, minimum=1)
    difficulty = _get_str(raw, "difficulty", where, problems)
    if difficulty is not None and not DIFFICULTY_RE.match(difficulty):
        problems.append(Problem(
            "error",
            f"{where}: difficulty={difficulty!r} 必须是三位 0/1（Easy, Normal, Hard）",
        ))
        difficulty = None
    weight = _get_weight(raw, where, problems)
    owner = _get_str(raw, "owner", where, problems, required=False) or "<all>"

    side: int | None = None
    if "side" in raw or building.key != AIRFIELD_KEY:
        side = _get_int(raw, "side", where, problems, minimum=1, maximum=3)

    pads = _get_bool(raw, "pads", where, problems, default=True)
    team_types = _get_str_list(raw, "building_types", where, problems, required=False)
    if team_types and building.key == AIRFIELD_KEY:
        unknown = [item for item in team_types if item not in building.building_types]
        if unknown:
            problems.append(Problem(
                "error",
                f"{where}: building_types={team_types} 不属于 [airfield] 的 "
                f"{building.building_types}",
            ))
    if (team_types and building.key != AIRFIELD_KEY
            and len(building.bindings) > 1
            and side is not None
            and 1 <= side <= len(building.bindings)
            and team_types != [building.bindings[side - 1]]):
        problems.append(Problem(
            "error",
            f"{where}: 地面段 side={side} 必须绑定 {building.bindings[side - 1]!r}，"
            f"实为 {team_types}",
        ))

    active: set[int] = set()
    rows: list[tuple[str, set[int]]] = []
    if building.gate == "always":
        if "intervals" in raw or "condition_rows" in raw:
            problems.append(Problem(
                "warn", f"{where}: functional 队不应有 intervals / condition_rows（condition=-1）"))
    else:
        parsed_intervals = parse_intervals(raw, building.max_count, where, problems)
        if parsed_intervals is None:
            return None
        active = parsed_intervals
        rows = expand_conditions(raw.get("condition_rows"), building.max_count, where, problems)
        if not rows:
            return None

    for key in raw:
        if key not in TEAM_KEYS:
            problems.append(Problem("warn", f"{where}: 未知字段 {key!r}（拼写错误？）"))

    if None in (team_id, aimd_id, slots, script, max_teams, difficulty, weight):
        return None
    if building.gate == "always" and units is None:
        return None
    if building.key == AIRFIELD_KEY and size is None:
        return None

    return Team(
        id=team_id,
        team_id=aimd_id,
        section=building.key,
        slots=slots,
        script=script,
        max_teams=max_teams,
        difficulty=difficulty,
        weight=weight,
        size=size,
        units=units,
        side=side,
        active=active,
        rows=[text for text, _ in rows],
        row_sets=rows,
        pads=pads,
        building_types=team_types,
        note=str(raw.get("note", "")),
        owner=owner,
    )


def parse_count_section(key: str, raw: dict, problems: list[Problem]) -> Building | None:
    label = str(raw.get("label", key))
    mode = raw.get("mode", "exclusive")
    if mode not in ("exclusive", "additive"):
        problems.append(Problem(
            "error", f"[{key}].mode 必须是 'additive' 或 'exclusive'，实为 {mode!r}"))
        mode = "exclusive"
    gate = raw.get("gate", "count")
    if gate != "count":
        problems.append(Problem("error", f"[{key}].gate 必须是 'count'，实为 {gate!r}"))
        gate = "count"
    max_count = _get_int(raw, "max_count", f"[{key}]", problems, minimum=1)
    slot_cap = _get_int(raw, "slot_cap", f"[{key}]", problems, minimum=1)
    if max_count is None or slot_cap is None:
        return None

    building_types: list[str] = []
    bindings: list[str] = []
    pads = 0
    if key == AIRFIELD_KEY:
        if mode != "exclusive":
            problems.append(Problem("error", f"[{key}].mode 必须是 'exclusive'，实为 {mode!r}"))
        building_types = _get_str_list(raw, "building_types", f"[{key}]", problems)
        korea = _get_str(raw, "korea_building", f"[{key}]", problems)
        if korea and building_types and korea not in building_types:
            problems.append(Problem(
                "error", f"[{key}].korea_building={korea!r} 不在 building_types={building_types}"))
        pads = _get_int(raw, "pads_per_building", f"[{key}]", problems, minimum=1) or 0
        if not building_types or pads < 1:
            return None
    else:
        bindings = _get_str_list(raw, "buildings", f"[{key}]", problems, required=False)
        if not bindings and "building" in raw:
            single = _get_str(raw, "building", f"[{key}]", problems)
            if single:
                bindings = [single]
        if not bindings:
            problems.append(Problem("error", f"[{key}]: 缺少 buildings 数组（或 building 单值）"))
            return None

    for field_name in raw:
        if field_name not in SECTION_COUNT_KEYS and field_name != "team":
            problems.append(Problem("warn", f"[{key}]: 未知段字段 {field_name!r}"))

    building = Building(
        key=key,
        label=label,
        mode=mode,
        gate=gate,
        max_count=max_count,
        slot_cap=slot_cap,
        pads_per_building=pads,
        building_types=building_types,
        bindings=bindings,
        note=str(raw.get("note", "")),
    )
    raw_teams = raw.get("team")
    if not isinstance(raw_teams, list) or not raw_teams:
        problems.append(Problem("error", f"[{key}] 缺少 [[{key}.team]] 队伍"))
        return building
    for index, raw_team in enumerate(raw_teams, 1):
        if not isinstance(raw_team, dict):
            problems.append(Problem("error", f"[[{key}.team]] #{index} 不是表"))
            continue
        team = parse_team(raw_team, index, building, problems)
        if team is not None:
            building.teams.append(team)
    return building


def parse_always_section(key: str, raw: dict, problems: list[Problem]) -> Building | None:
    label = str(raw.get("label", key))
    gate = raw.get("gate", "always")
    if gate != "always":
        problems.append(Problem("error", f"[{key}].gate 必须是 'always'，实为 {gate!r}"))
    if "mode" in raw:
        problems.append(Problem("warn", f"[{key}]: functional 段不需要 mode"))
    for field_name in raw:
        if field_name not in SECTION_ALWAYS_KEYS and field_name != "team":
            problems.append(Problem("warn", f"[{key}]: 未知段字段 {field_name!r}"))
    building = Building(
        key=key,
        label=label,
        mode="always",
        gate="always",
        max_count=0,
        slot_cap=0,
        pads_per_building=0,
        building_types=[],
        bindings=[],
        note=str(raw.get("note", "")),
    )
    raw_teams = raw.get("team")
    if not isinstance(raw_teams, list) or not raw_teams:
        problems.append(Problem("error", f"[{key}] 缺少 [[{key}.team]] 队伍"))
        return building
    for index, raw_team in enumerate(raw_teams, 1):
        if not isinstance(raw_team, dict):
            problems.append(Problem("error", f"[[{key}.team]] #{index} 不是表"))
            continue
        team = parse_team(raw_team, index, building, problems)
        if team is not None:
            building.teams.append(team)
    return building


def build_model(data: dict, problems: list[Problem]) -> tuple[Building, list[Building]]:
    raw_air = data.get(AIRFIELD_KEY)
    if not isinstance(raw_air, dict):
        raise SystemExit("TOML 缺少 [airfield] 表")
    air = parse_count_section(AIRFIELD_KEY, raw_air, problems)
    if air is None:
        raise SystemExit("[airfield] 的 max_count / slot_cap / pads_per_building 必须都是正整数")

    others: list[Building] = []
    for key, raw in data.items():
        if key in META_KEYS or key == AIRFIELD_KEY:
            continue
        if not isinstance(raw, dict) or "team" not in raw:
            continue
        gate = raw.get("gate", "count")
        if gate == "always":
            building = parse_always_section(key, raw, problems)
        else:
            building = parse_count_section(key, raw, problems)
        if building is not None:
            others.append(building)
    if FUNCTIONAL_KEY not in {building.key for building in others}:
        problems.append(Problem("error", f"TOML 缺少 [{FUNCTIONAL_KEY}] 段"))
    return air, others


# --------------------------------------------------------------------------
# 静态验算
# --------------------------------------------------------------------------

def active_teams(building: Building, count: int) -> list[Team]:
    return [team for team in building.teams if count in team.active]


def matched_rows(team: Team, count: int) -> list[str]:
    return [text for text, values in team.row_sets if count in values]


def concurrent_slots(building: Building, count: int) -> int:
    teams = active_teams(building, count)
    if building.gate == "always" or building.key == AIRFIELD_KEY or building.mode == "additive":
        return sum(team.slots for team in teams)
    by_side: dict[int | None, int] = defaultdict(int)
    for team in teams:
        by_side[team.side] += team.slots
    return max(by_side.values(), default=0)


def validate_ids(sections: list[Building], problems: list[Problem]) -> None:
    seen_id: dict[str, str] = {}
    seen_aimd: dict[str, str] = {}
    for building in sections:
        for team in building.teams:
            previous = seen_id.get(team.id)
            if previous is not None:
                problems.append(Problem(
                    "error", f"队伍 ID 重复：{team.id!r}（{previous} 与 {building.label}）"))
            else:
                seen_id[team.id] = building.label
            previous = seen_aimd.get(team.team_id)
            if previous is not None:
                problems.append(Problem(
                    "error",
                    f"team_id 重复：{team.team_id!r}（{previous} 与 {building.label} {team.id}）",
                ))
            else:
                seen_aimd[team.team_id] = f"{building.label} {team.id}"


def validate_containment(sections: list[Building], problems: list[Problem]) -> None:
    for building in sections:
        if building.gate == "always":
            continue
        for team in building.teams:
            trigger = set().union(*(values for _, values in team.row_sets)) if team.row_sets else set()
            missing = team.active - trigger
            extra = trigger - team.active
            if missing or extra:
                problems.append(Problem(
                    "error",
                    f"{building.label} {team.id}: 触发集合 {compact(trigger)} != 区间集合 "
                    f"{compact(team.active)}（缺 {compact(missing)}，多 {compact(extra)}）",
                ))
            if 0 in trigger:
                bad_rows = [text for text, values in team.row_sets if 0 in values]
                problems.append(Problem(
                    "error",
                    f"{building.label} {team.id}: 条件行 {'/'.join(bad_rows)} 会覆盖 0 座；"
                    "0 座不得激活任何队伍（空指部没有停机位，机场型飞机会报废/坠毁）",
                ))


def validate_ladder(building: Building, problems: list[Problem]) -> None:
    if building.gate == "always":
        return
    zero = active_teams(building, 0)
    if zero:
        ids = ",".join(team.id for team in zero)
        problems.append(Problem("error", f"{building.label} 0 座仍有队伍激活：{ids}"))

    if building.key == AIRFIELD_KEY:
        for count in range(1, building.max_count + 1):
            teams = active_teams(building, count)
            if not teams:
                problems.append(Problem("error", f"空指部 {count} 座：没有激活队伍（阶梯空档）"))
                continue
            pads = count * building.pads_per_building
            planes = sum(team.size or 0 for team in teams if team.pads)
            if planes > pads:
                problems.append(Problem(
                    "error",
                    f"空指部 {count} 座：{planes} 架 > {pads} 个停机位"
                    f"（{'+'.join(team.id for team in teams if team.pads)}）",
                ))
            slots = sum(team.slots for team in teams)
            if slots > building.slot_cap:
                problems.append(Problem(
                    "error", f"空指部 {count} 座：队伍槽位 {slots} > {building.slot_cap}"))
            seen_sizes: dict[int | None, str] = {}
            for team in teams:
                if not team.pads:
                    continue
                if team.size in seen_sizes:
                    problems.append(Problem(
                        "error",
                        f"空指部 {count} 座：同尺寸 {team.size} 架队伍重复激活"
                        f"（{seen_sizes[team.size]} / {team.id}），这是意外重叠",
                    ))
                else:
                    seen_sizes[team.size] = team.id
        return

    sides = sorted({team.side for team in building.teams if team.side is not None})
    for count in range(0, building.max_count + 1):
        teams = active_teams(building, count)
        if count == 0:
            continue
        if not teams:
            problems.append(Problem(
                "error", f"{building.label} {count} 座：没有激活队伍（阶梯空档）"))
            continue
        if building.mode == "exclusive":
            for side in sides:
                picks = [team for team in teams if team.side == side]
                if not picks:
                    problems.append(Problem(
                        "error",
                        f"{building.label} {count} 座：side {side} 没有激活队伍（阶梯空档）",
                    ))
                elif len(picks) > 1:
                    problems.append(Problem(
                        "error",
                        f"{building.label} {count} 座：side {side} 命中 {len(picks)} 档"
                        f"（{', '.join(team.id for team in picks)}）；"
                        "exclusive 语义下同一座数只能命中一档",
                    ))
                slots = sum(team.slots for team in picks)
                if slots > building.slot_cap:
                    problems.append(Problem(
                        "error",
                        f"{building.label} {count} 座：side {side} 槽位 {slots} > "
                        f"{building.slot_cap}",
                    ))
        else:
            slots = sum(team.slots for team in teams)
            if slots > building.slot_cap:
                problems.append(Problem(
                    "warn",
                    f"{building.label} {count} 座（additive）：队伍槽位 {slots} > "
                    f"{building.slot_cap}",
                ))


def validate_expressibility(air: Building, problems: list[Problem]) -> None:
    """标出空指部「有界区间单条 <=/>= 不可表达」与「<=N 会含 0 座」。"""
    for team in air.teams:
        bounded = [
            (low, high) for low, high in runs_of(team.active)
            if low >= 1 and high < air.max_count
        ]
        if not bounded:
            continue
        spans = "、".join(f"[{low}, {high}]" for low, high in bounded)
        text = (
            f"空指部 {team.id}: 有界区间 {spans} 无法用单条 <=/>= 表达"
            f"（<= 会含 0..下界-1，>= 会含上界+1..{air.max_count}），必须逐值 =="
        )
        if any(low == 1 for low, _ in bounded):
            first = next(high for low, high in bounded if low == 1)
            text += f"；例如 '<= {first}' 会含 0 座（0 座空指部 = 没有停机位）"
        problems.append(Problem("note", text))


def report_pads_exempt(sections: list[Building], problems: list[Problem]) -> None:
    for building in sections:
        for team in building.teams:
            if team.pads:
                continue
            detail = f"：{team.note}" if team.note else ""
            problems.append(Problem(
                "note",
                f"{building.label} {team.id}: pads=false，不计入停机位求和，"
                f"也不参与同尺寸重叠判定{detail}",
            ))


# --------------------------------------------------------------------------
# aimd 解析
# --------------------------------------------------------------------------

@dataclass
class Aimd:
    path: Path
    team_ids: dict[str, str] = field(default_factory=dict)   # casefold id -> 原 id
    tf_ids: dict[str, str] = field(default_factory=dict)
    sections: dict[str, dict[str, str]] = field(default_factory=dict)  # casefold name -> body
    triggers: list[tuple[str, list[str]]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)


def load_aimd(path: Path, problems: list[Problem]) -> Aimd:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise SystemExit(f"找不到 aimd 文件：{path}")
    except OSError as exc:
        raise SystemExit(f"读取 aimd 失败（{path}）：{exc}")
    if text.startswith("\ufeff"):
        text = text[1:]

    team_reg: dict[int, str] = {}
    tf_reg: dict[int, str] = {}
    bodies: dict[str, dict[str, str]] = {}
    triggers: list[tuple[str, list[str]]] = []
    seen: set[str] = set()
    current: str | None = None
    kind: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        match = SECTION_RE.match(line)
        if match:
            current = match.group(1).strip()
            folded = current.casefold()
            seen.add(folded)
            if folded in ("teamtypes", "taskforces"):
                kind = folded
            elif folded == "aitriggertypes":
                kind = "triggers"
            else:
                kind = "body"
                bodies.setdefault(current, {})
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if kind in ("teamtypes", "taskforces"):
            if not key.isdigit():
                continue
            if kind == "teamtypes":
                team_reg[int(key)] = value
            else:
                tf_reg[int(key)] = value
        elif kind == "triggers":
            triggers.append((key, [token.strip() for token in value.split(",")]))
        elif kind == "body":
            bodies[current][key.lower()] = value

    for required, label in (("teamtypes", "[TeamTypes]"), ("taskforces", "[TaskForces]"),
                            ("aitriggertypes", "[AITriggerTypes]")):
        if required not in seen:
            problems.append(Problem("error", f"aimd 缺少 {label} 段"))

    aimd = Aimd(path=path)
    aimd.team_ids = {value.casefold(): value for value in team_reg.values()}
    aimd.tf_ids = {value.casefold(): value for value in tf_reg.values()}
    aimd.sections = {name.casefold(): body for name, body in bodies.items()}
    aimd.triggers = triggers
    aimd.counts = {
        "team_types": len(team_reg),
        "task_forces": len(tf_reg),
        "triggers": len(triggers),
        "sections": len(bodies),
    }
    return aimd


@dataclass
class Trigger:
    key: str
    tokens: list[str]
    team1: str = ""
    condition: int | None = None
    obj: str = ""
    amount: int | None = None
    op: int | None = None
    text: str = ""
    side: int | None = None
    easy: bool = False
    normal: bool = False
    hard: bool = False
    weight: float | None = None
    firing: set[int] = field(default_factory=set)
    ok: bool = True


def parse_trigger(key: str, tokens: list[str], max_count: int, where: str,
                  problems: list[Problem]) -> Trigger | None:
    if len(tokens) != 18:
        problems.append(Problem(
            "error", f"{where}: aimd 触发器 {key} 字段数 {len(tokens)} != 18"))
        return None
    trigger = Trigger(key=key, tokens=tokens)
    trigger.team1 = tokens[1].strip()
    trigger.obj = tokens[5].strip()
    try:
        trigger.condition = int(tokens[4].strip())
    except ValueError:
        problems.append(Problem(
            "error", f"{where}: aimd 触发器 {key} condition={tokens[4]!r} 不是整数"))
        trigger.ok = False
    try:
        trigger.side = int(tokens[12].strip())
    except ValueError:
        problems.append(Problem(
            "error", f"{where}: aimd 触发器 {key} side={tokens[12]!r} 不是整数"))
        trigger.ok = False
    try:
        trigger.weight = float(tokens[7].strip())
    except ValueError:
        problems.append(Problem(
            "error", f"{where}: aimd 触发器 {key} weight={tokens[7]!r} 不是数字"))
        trigger.ok = False
    trigger.easy = tokens[15].strip() not in ("0", "")
    trigger.normal = tokens[16].strip() not in ("0", "")
    trigger.hard = tokens[17].strip() not in ("0", "")

    mask = tokens[6].strip()
    if not MASK_RE.match(mask):
        problems.append(Problem(
            "error",
            f"{where}: aimd 触发器 {key} 的 mask 不是 64 hex（{mask!r}）",
        ))
        trigger.ok = False
        return trigger
    # mask 的前 8 字节是两个小端 u32：word0 = amount、word1 = operator。
    amount = int.from_bytes(bytes.fromhex(mask[0:8]), "little")
    operator = int.from_bytes(bytes.fromhex(mask[8:16]), "little")
    if operator not in OP_TEXT:
        problems.append(Problem(
            "error", f"{where}: aimd 触发器 {key} 的 operator={operator} 超出 0..5"))
        trigger.ok = False
        return trigger
    trigger.amount = amount
    trigger.op = operator
    trigger.text = f"{OP_TEXT[operator]}{amount}"
    trigger.firing = expand_mask(operator, amount, max_count)
    return trigger


def _difficulty_text(flags: list[bool]) -> str:
    return "".join("1" if flag else "0" for flag in flags)


def _validate_team_type(building: Building, team: Team, aimd: Aimd,
                        where: str, problems: list[Problem]) -> None:
    if team.team_id.casefold() not in aimd.team_ids:
        problems.append(Problem(
            "error", f"{where}: aimd [TeamTypes] 未注册该 TeamType"))
    body = aimd.sections.get(team.team_id.casefold())
    if body is None:
        problems.append(Problem(
            "error", f"{where}: aimd 缺少 [{team.team_id}] section"))
        return

    taskforce = body.get("taskforce")
    if not taskforce:
        problems.append(Problem("error", f"{where}: aimd TeamType 缺少 TaskForce 字段"))
    else:
        if taskforce.casefold() not in aimd.tf_ids:
            problems.append(Problem(
                "error", f"{where}: TaskForce {taskforce!r} 未在 [TaskForces] 注册"))
        tf_body = aimd.sections.get(taskforce.casefold())
        if tf_body is None:
            problems.append(Problem(
                "error", f"{where}: aimd 缺少 [{taskforce}] TaskForce section"))
        else:
            units = 0
            bad_lines: list[str] = []
            for key, value in tf_body.items():
                if not key.isdigit():
                    continue
                head = value.split(",", 1)[0].strip()
                try:
                    units += int(head)
                except ValueError:
                    bad_lines.append(f"{key}={value}")
            if bad_lines:
                problems.append(Problem(
                    "error",
                    f"{where}: TaskForce {taskforce} 有无法解析的单位行：{', '.join(bad_lines)}",
                ))
            expected = team.size if building.key == AIRFIELD_KEY else team.units
            if expected is not None and units != expected:
                problems.append(Problem(
                    "error",
                    f"{where}: TaskForce {taskforce} 单位数 {units} != 设计 {expected}",
                ))

    max_raw = body.get("max")
    if max_raw is None:
        problems.append(Problem("error", f"{where}: aimd TeamType 缺少 Max 字段"))
    else:
        try:
            actual_max = int(max_raw)
        except ValueError:
            problems.append(Problem(
                "error", f"{where}: aimd TeamType Max={max_raw!r} 不是整数"))
        else:
            if actual_max != team.max_teams:
                problems.append(Problem(
                    "error",
                    f"{where}: aimd TeamType Max={actual_max} != 设计 {team.max_teams}",
                ))

    script = body.get("script")
    if script is None:
        problems.append(Problem("error", f"{where}: aimd TeamType 缺少 Script 字段"))
    elif script.casefold() != team.script.casefold():
        problems.append(Problem(
            "error", f"{where}: aimd TeamType Script={script!r} != 设计 {team.script!r}"))


def _validate_count_triggers(building: Building, team: Team,
                             triggers: list[tuple[str, list[str]]], aimd: Aimd,
                             where: str, problems: list[Problem]) -> None:
    allowed = allowed_buildings(building, team)
    if not allowed:
        problems.append(Problem(
            "error", f"{where}: 无法确定允许的建筑类型（检查 side / buildings）"))
        return
    allowed_fold = {item.casefold(): item for item in allowed}

    if not triggers:
        problems.append(Problem(
            "error",
            f"{where}: aimd 中没有 Team1={team.team_id} 的触发器（设计有、aimd 没有）",
        ))
        team.actual = set()
        return

    parsed: list[Trigger] = []
    expected_diff = [char == "1" for char in team.difficulty]
    for key, tokens in triggers:
        trigger = parse_trigger(key, tokens, building.max_count, where, problems)
        if trigger is None:
            continue
        if trigger.condition != 1:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} condition={trigger.condition}（计数段要求 1，"
                f"object={trigger.obj}）",
            ))
        if trigger.obj.casefold() not in allowed_fold:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} object={trigger.obj!r} 不属于允许集合 {allowed}",
            ))
        if team.side is not None and trigger.side != team.side:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} side={trigger.side} != 设计 {team.side}",
            ))
        actual_diff = [trigger.easy, trigger.normal, trigger.hard]
        if actual_diff != expected_diff:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} 难度位 {_difficulty_text(actual_diff)} != "
                f"设计 {team.difficulty}",
            ))
        if trigger.weight is None or abs(trigger.weight - team.weight) > 1e-6:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} weight={trigger.weight} != 设计 {team.weight:g}",
            ))
        if (trigger.ok and trigger.condition == 1
                and trigger.obj.casefold() in allowed_fold):
            parsed.append(trigger)

    expected_rows = Counter(team.rows)
    for allowed_type in allowed:
        typed = [trigger for trigger in parsed
                 if trigger.obj.casefold() == allowed_type.casefold()]
        if not typed:
            if parsed:
                problems.append(Problem(
                    "warn",
                    f"{where}: 允许建筑 {allowed_type} 没有触发器（其余建筑类型有）",
                ))
            continue
        actual_rows = Counter(trigger.text for trigger in typed)
        if actual_rows != expected_rows:
            missing = expected_rows - actual_rows
            extra = actual_rows - expected_rows
            problems.append(Problem(
                "error",
                f"{where}: {allowed_type} 条件行多重集与 condition_rows 不一致"
                f"（多 {_fmt_counter(extra)}，少 {_fmt_counter(missing)}）",
            ))

    actual_union = set().union(*(trigger.firing for trigger in parsed)) if parsed else set()
    if actual_union != team.active:
        missing = team.active - actual_union
        extra = actual_union - team.active
        problems.append(Problem(
            "error",
            f"{where}: aimd 触发集合 {compact(actual_union)} != 设计区间 "
            f"{compact(team.active)}（缺 {compact(missing)}，多 {compact(extra)}）",
        ))
    team.actual = actual_union

    duplicates = [
        f"{obj} {text}×{count}"
        for (obj, text), count in Counter(
            (trigger.obj.casefold(), trigger.text) for trigger in parsed
        ).items() if count > 1
    ]
    if duplicates:
        problems.append(Problem(
            "warn", f"{where}: 重复触发器 {', '.join(duplicates)}"))


def _validate_always_triggers(team: Team, triggers: list[tuple[str, list[str]]],
                              where: str, problems: list[Problem]) -> None:
    # 只校验 condition=-1 的常驻行。同一个 TeamType 仍可能挂着零售国家触发器
    # （如古巴队的 0C96F45C-G），那些行由生成器的民族触发器钉权重逻辑负责。
    triggers = [row for row in triggers
                if len(row[1]) > 4 and row[1][4].strip() == "-1"]
    if not triggers:
        problems.append(Problem(
            "error",
            f"{where}: aimd 中没有 Team1={team.team_id} 的常驻触发器（condition=-1）",
        ))
        return
    if len(triggers) > 1:
        problems.append(Problem(
            "warn", f"{where}: functional 期望 1 条常驻触发器，实有 {len(triggers)} 条"))
    expected_diff = [char == "1" for char in team.difficulty]
    for key, tokens in triggers:
        trigger = parse_trigger(key, tokens, 0, where, problems)
        if trigger is None:
            continue
        if trigger.condition != -1:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} condition={trigger.condition}（functional 要求 -1）",
            ))
        if team.side is not None and trigger.side != team.side:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} side={trigger.side} != 设计 {team.side}",
            ))
        # owner 门控：非 <all> 的队只允许对一个国家触发（如恐怖分子仅古巴），
        # 否则非目标国家会占着队伍槽却永远凑不满。
        if tokens[2].strip() != team.owner:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} owner={tokens[2].strip()!r} != 设计 {team.owner!r}",
            ))
        actual_diff = [trigger.easy, trigger.normal, trigger.hard]
        if actual_diff != expected_diff:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} 难度位 {_difficulty_text(actual_diff)} != "
                f"设计 {team.difficulty}",
            ))
        if trigger.weight is None or abs(trigger.weight - team.weight) > 1e-6:
            problems.append(Problem(
                "error",
                f"{where}: 触发器 {key} weight={trigger.weight} != 设计 {team.weight:g}",
            ))


def _validate_aimd_capacity(sections: list[Building], problems: list[Problem]) -> None:
    for building in sections:
        if building.gate != "count":
            continue
        for count in range(0, building.max_count + 1):
            teams = [team for team in building.teams if count in team.actual]
            if building.key == AIRFIELD_KEY:
                planes = sum(team.size or 0 for team in teams if team.pads)
                pads = count * building.pads_per_building
                if planes > pads:
                    problems.append(Problem(
                        "error",
                        f"aimd 容量：空指部 {count} 座 {planes} 架 > {pads} pads",
                    ))
                slots = sum(team.slots for team in teams)
                if slots > building.slot_cap:
                    problems.append(Problem(
                        "error",
                        f"aimd 容量：空指部 {count} 座槽位 {slots} > {building.slot_cap}",
                    ))
                continue
            sides = sorted({team.side for team in teams if team.side is not None})
            for side in sides:
                slots = sum(team.slots for team in teams if team.side == side)
                if slots > building.slot_cap:
                    problems.append(Problem(
                        "error",
                        f"aimd 容量：{building.label} {count} 座 side {side} 槽位 "
                        f"{slots} > {building.slot_cap}",
                    ))


def validate_aimd(sections: list[Building], aimd: Aimd,
                  problems: list[Problem]) -> None:
    for building in sections:
        for team in building.teams:
            where = f"{building.label} {team.id} [{team.team_id}]"
            triggers = [
                (key, tokens) for key, tokens in aimd.triggers
                if len(tokens) > 1 and tokens[1].strip().casefold() == team.team_id.casefold()
            ]
            _validate_team_type(building, team, aimd, where, problems)
            if building.gate == "always":
                _validate_always_triggers(team, triggers, where, problems)
            else:
                _validate_count_triggers(building, team, triggers, aimd, where, problems)
    _validate_aimd_capacity(sections, problems)


# --------------------------------------------------------------------------
# 输出
# --------------------------------------------------------------------------

def _heading(building: Building) -> str:
    if building.key == AIRFIELD_KEY:
        return (f"{building.label}（exclusive·并集）· {building.pads_per_building} 停机位/座 · "
                f"0–{building.max_count} 座 · slot_cap={building.slot_cap}")
    if building.gate == "always":
        return f"{building.label}（gate=always·常驻）"
    buildings = "/".join(building.bindings) if building.bindings else "—"
    kind = "exclusive" if building.mode == "exclusive" else "additive"
    return (f"{building.label}（{kind}）· {buildings} · 0–{building.max_count} 座 · "
            f"slot_cap={building.slot_cap}")


def _side_units(teams: list[Team]) -> str:
    parts: list[str] = []
    for side in (1, 2, 3):
        picks = [team for team in teams if team.side == side]
        parts.append(str(sum(team.units or 0 for team in picks)) if picks else "—")
    return "/".join(parts)


def _side_max(teams: list[Team]) -> str:
    parts: list[str] = []
    for side in (1, 2, 3):
        picks = [team for team in teams if team.side == side]
        parts.append(str(max(team.max_teams for team in picks)) if picks else "—")
    return "/".join(parts)


def _row_cells(building: Building, count: int) -> list[str]:
    teams = active_teams(building, count)
    ordered = sorted(teams, key=lambda team: (team.side if team.side is not None else 9, team.id))
    if building.key == AIRFIELD_KEY:
        team_text = ", ".join(team.id for team in ordered) or "—"
        pads = count * building.pads_per_building
        planes = sum(team.size or 0 for team in ordered if team.pads)
        amount = f"{planes}/{pads}"
        slots = sum(team.slots for team in ordered)
        max_text = None
    else:
        team_text = ", ".join(
            f"{team.id}(S{team.side})" if team.side is not None else team.id
            for team in ordered
        ) or "—"
        amount = _side_units(ordered)
        max_text = _side_max(ordered)
        slots = concurrent_slots(building, count)
    trigger = "; ".join(
        f"{team.id} {row}" for team in ordered for row in matched_rows(team, count)
    ) or "—"
    if max_text is None:
        return [str(count), team_text, amount, str(slots), trigger]
    return [str(count), team_text, amount, max_text, str(slots), trigger]


def _format_table(lines: list[str], header: list[str], rows: list[list[str]]) -> None:
    widths = [len(cell) for cell in header]
    for row in rows:
        widths = [max(width, len(cell)) for width, cell in zip(widths, row)]
    lines.append(" | ".join(cell.ljust(width) for cell, width in zip(header, widths)))
    lines.append("-+-".join("-" * width for width in widths))
    for row in rows:
        lines.append(" | ".join(cell.ljust(width) for cell, width in zip(row, widths)))


def _functional_rows(building: Building) -> tuple[list[str], list[list[str]]]:
    header = ["职能", "TeamID", "单位数", "脚本", "阵营", "难度", "Max", "权重"]
    rows = [
        [team.id, team.team_id, str(team.units), team.script,
         str(team.side), team.difficulty, str(team.max_teams), f"{team.weight:g}"]
        for team in building.teams
    ]
    return header, rows


def render_terminal(sections: list[Building]) -> str:
    lines: list[str] = []
    for building in sections:
        lines.append(f"=== {_heading(building)} ===")
        if building.gate == "always":
            header, rows = _functional_rows(building)
            _format_table(lines, header, rows)
        else:
            header = ["count", "teams", "planes/pads" if building.key == AIRFIELD_KEY
                      else "units(1/2/3)"]
            if building.key != AIRFIELD_KEY:
                header.append("max(1/2/3)")
            header += ["slots", "trigger rows"]
            rows = [_row_cells(building, count)
                    for count in range(0, building.max_count + 1)]
            _format_table(lines, header, rows)
        lines.append("")
    return "\n".join(lines)


def render_markdown(sections: list[Building]) -> str:
    lines = [
        "<!-- 由 tools/check_team_ladders.py --markdown 生成；"
        "改数据请改 tools/team_ladders.toml 后重跑，不要手改本表 -->",
        "",
    ]
    for building in sections:
        lines.append(f"### {_heading(building)}")
        lines.append("")
        if building.gate == "always":
            header, rows = _functional_rows(building)
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |")
            for row in rows:
                lines.append("| " + " | ".join(row) + " |")
        else:
            if building.key == AIRFIELD_KEY:
                lines.append("| 座数 | 激活队伍 | 飞机/停机位 | 槽位 | 触发条件行 |")
                lines.append("| ---: | --- | ---: | ---: | --- |")
            else:
                lines.append(
                    "| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |")
                lines.append("| ---: | --- | ---: | ---: | ---: | --- |")
            for count in range(0, building.max_count + 1):
                lines.append("| " + " | ".join(_row_cells(building, count)) + " |")
        lines.append("")
    lines.append(
        "> 空指部是并集（4A + 8A 是设计内组合）；战车工厂 / 兵营 / 基洛夫 / 幽浮 / "
        "恐怖机器人 / 脑车 / 武装直升机 / 间谍是 exclusive（同一座数只有一档命中）；"
        "职能队 condition=-1 常驻。"
        "Korea 只认 GAAIRC，pads=false 不计入停机位求和。"
    )
    return "\n".join(lines)


def render_report(problems: list[Problem], strict: bool, aimd: Aimd | None) -> str:
    errors = [problem for problem in problems if problem.level == "error"]
    warns = [problem for problem in problems if problem.level == "warn"]
    notes = [problem for problem in problems if problem.level == "note"]
    lines: list[str] = []
    if aimd is not None:
        lines.append("--- aimd 交叉校验 ---")
        lines.append(f"aimd: {aimd.path}")
        lines.append(
            f"注册表：TeamTypes {aimd.counts['team_types']} / "
            f"TaskForces {aimd.counts['task_forces']} / "
            f"AITriggers {aimd.counts['triggers']}（section {aimd.counts['sections']}）"
        )
    lines.append("--- 验算报告 ---")
    for label, items in (("error", errors), ("warn", warns), ("note", notes)):
        if not items:
            continue
        lines.append(f"[{label}]")
        lines.extend(f"  - {problem.message}" for problem in items)
    lines.append(f"合计：error {len(errors)} / warn {len(warns)} / note {len(notes)}")
    if errors and strict:
        lines.append("结论：FAIL（--strict 下 error 必须为 0）")
    elif errors:
        lines.append("结论：有 error，但未启用 --strict，退出码 0（验收请加 --strict）")
    else:
        lines.append("结论：PASS" + ("（--strict 通过）" if strict else "（加 --strict 可当门禁用）"))
    return "\n".join(lines)


def render_json(sections: list[Building], problems: list[Problem],
                strict: bool, aimd: Aimd | None) -> str:
    errors = [problem for problem in problems if problem.level == "error"]

    def ladder(building: Building) -> list[dict]:
        result = []
        for count in range(0, building.max_count + 1):
            teams = active_teams(building, count)
            row = {
                "count": count,
                "teams": [team.id for team in teams],
                "slots": concurrent_slots(building, count),
                "trigger_rows": {
                    team.id: matched_rows(team, count) for team in teams
                },
            }
            if building.key == AIRFIELD_KEY:
                row["planes"] = sum(team.size or 0 for team in teams if team.pads)
                row["pads"] = count * building.pads_per_building
            else:
                row["units"] = {str(side): sum(
                    team.units or 0 for team in teams if team.side == side)
                    for side in (1, 2, 3)}
            result.append(row)
        return result

    payload: dict = {
        "ok": not (strict and errors),
        "strict": strict,
        "errors": len(errors),
        "warnings": sum(problem.level == "warn" for problem in problems),
        "buildings": {
            building.key: {
                "label": building.label,
                "mode": building.mode,
                "gate": building.gate,
                "max_count": building.max_count,
                "slot_cap": building.slot_cap,
                "ladder": ladder(building) if building.gate == "count" else [],
                "teams": [
                    {
                        "id": team.id,
                        "team_id": team.team_id,
                        "units": team.units,
                        "script": team.script,
                        "side": team.side,
                        "difficulty": team.difficulty,
                        "max": team.max_teams,
                        "weight": team.weight,
                    }
                    for team in building.teams
                ],
            }
            for building in sections
        },
        "problems": [
            {"level": problem.level, "message": problem.message} for problem in problems
        ],
    }
    if aimd is not None:
        payload["aimd"] = {"path": str(aimd.path), **aimd.counts}
    return json.dumps(payload, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    args = parse_args(argv)
    problems: list[Problem] = []
    data = load_toml(args.toml, problems)
    air, others = build_model(data, problems)
    sections = [air] + others
    validate_ids(sections, problems)
    validate_containment(sections, problems)
    for building in sections:
        validate_ladder(building, problems)
    validate_expressibility(air, problems)
    report_pads_exempt(sections, problems)

    aimd: Aimd | None = None
    if args.aimd is not None:
        aimd = load_aimd(args.aimd, problems)
        validate_aimd(sections, aimd, problems)

    errors = [problem for problem in problems if problem.level == "error"]
    if args.json:
        print(render_json(sections, problems, args.strict, aimd))
    elif args.markdown:
        print(render_markdown(sections))
        print(render_report(problems, args.strict, aimd), file=sys.stderr)
    else:
        print(render_terminal(sections))
        print(render_report(problems, args.strict, aimd))
    return 1 if (args.strict and errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())
