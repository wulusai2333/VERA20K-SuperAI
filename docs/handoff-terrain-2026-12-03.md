# 交接：地图地形能力（边缘格式化 / 放大图修复 / 崖坡移植）—— 2026-12-03

> 截至 2026-12-03（Asia/Shanghai）。本文是下一会话的入口，只记状态、决策、坑和下一步。
> **一句话**：水陆边缘格式化与放大图机械修复已经可用并通过门禁（有一张实机图）；
> 崖坡只做到「整块补丁移植」；**按几何直绘崖面 / 画方形中心岛已搁置**（数据层过关，实机观感不合格）。

---

## 1. 30 秒入口

按顺序读：

1. 本文。
2. [`docs/skill-capability-boundaries.md`](skill-capability-boundaries.md) —— 能力阶梯 L2.6 与"不能做"清单（含 §4 反例 12/13/14）。
3. [`.dsh/skills/ra2-map-architect/references/map-terrain.md`](../.dsh/skills/ra2-map-architect/references/map-terrain.md) —— 地形字段、剧场区间、LAT 窗口、§8 修复流程、§10 搁置说明。
4. [`.dsh/skills/ra2-map-architect/references/theater-tilesets.toml`](../.dsh/skills/ra2-map-architect/references/theater-tilesets.toml) —— 四剧场绝对瓦片区间（机读，`--verify-cache` 对账）。
5. 探针与证据：[`.research_ra2_ai/regression/stage4/_verify/`](../.research_ra2_ai/regression/stage4/_verify/) 下的 `gate1*_island.py`、`probe_*`、`check_island_ring.py`。

---

## 2. 已交付且已验证

| 能力 | 脚本 / 数据 | 关键证据（可复跑） |
| --- | --- | --- |
| 剧场瓦片区间 | `theater_terrain.py` + `references/theater-tilesets.toml` | `--selftest` 75 checks；`--verify-cache` 四剧场 0 drift；`--dump-bands --theater snow` 与冻结基线逐行相同 |
| 水陆边缘格式化 | `format_shore.py` | IceLake 副本 `--axis y --anchor 108 --rows 3 --land-rows 2`：带内 603 格 → 199 水面(314)+201/203 ClearTile(0)，`changed=438`，**足迹外 0 格**，记录数 43080 不变，`[IsoMapPack5]` 行尾保持 LF，`check_ini` 0 error |
| 放大图地形修复 | `repair_terrain.py` + `references/cliff-run-template.toml` | 见 §5：x2-v2 图上删 12,739 越界记录、z 归一 76、shore 2,632、北向唇 153 格/23 段、清 292 格 2× 重复；`check_ini` 0 error、`assert_map` 13 项 PASS、`--verify` PASS |
| 崖坡补丁移植 | `add_cliff.py` + `references/cliff-patches.toml` | 24 条补丁；移植在数据层 36/36 格 `(tile,sub,z)` 全等、补丁外 0 格，且 **(2,4) 与 (1,2) 两种偏移都成立**（即奇偶不是约束）；跨剧场硬拦（exit 2） |
| 崖件诊断 | `cliff_oracle.py` | RMG 件号表对手绘图 ±4 双向 **0/16** —— 该表不描述 FinalAlert2 地图，只能当分诊仪器 |
| 冒烟 | `tools/smoke_skills.py` | N17–N21：四个脚本 `--selftest` 全绿；整体 **34/34 PASS** |

**这五条是"数据层"结论**：`check_ini` / `assert_map` / `--verify` 绿 ≠ 实机可走可建可看。唯一有过实机反馈的是
`SuperAI-IceLake-x2-fix.yrm` 的边缘部分（用户："边缘的修复基本符合需求"）。

---

## 3. 已搁置：直绘崖面 / 方形中心岛

**试了什么**：从 `sov08u.map`（snow）按「台地格拐几个 90°」把边界分成 8 类（4 直边 + 4 角），
提取每类的 **2×2 多格块**部件，按 `sub = (y%2)*2 + (x%2)` 铺开，在纯平雪图上画 22×22 方形台地。
脚本 `extract_island_parts.py` / `draw_island.py`，数据 `references/island-parts.toml`，**三处都加了 SHELVED 头注**。

**数据层是过的**：`check_ini` 0 error、`assert_map` 14 项 PASS、`--verify` PASS、面行 22/22 连续、
`|dz|` 全图只有 0 与 4、footprint 外 0 格。期间还修掉一个真 bug：
**角件先写会占掉 `boundary+1` 的面件位**，导致下侧两条边整体偏内一格（`--report-plan` 能打印压占明细）。

**实机判定不合格**，三条结构性缺陷：

1. **母本角件是"切角"画法**，不是真 90°；硬压成直角会变成相邻双面砖。
2. **四向坡只有 S 向**能从本地母本取到（N/E/W 没有可用通道）。
3. **样本太薄**：雪图陆地朝向 N/W 只有 10 个样本、四角 1–9 个；
   `Silent(1V7).yrm` 在 Δ4 下只有 N=13/S=11/W=54、**没有朝东的崖**，且它是 temperate（跨剧场不可复用）。
   用户提到的"电塔(2-4)"本地不存在：`MapLibrary.json` 收 198 条，其中 3 条 (2-4) 图
   （Coldest Peak / Snow Valley / Water Fort Oil）在磁盘上都没有文件。

**恢复前提**（不满足就别重开）：一张**四面都临陆地的方形/环形台地**，且**四个方向都有可用坡道**。
拿到先跑 `extract_island_parts.py --src <它> --report`，8 类里任一类样本 <8 就停。

---

## 4. 关键坑（这一轮踩过的）

1. **`sub` 是块内槽号，不是坐标函数**。引擎按 `j*W+i` 取块内位置（VERA `place_block`），
   所以崖面是 **2×2 / 多格块**整体铺开；跨块复制必须整块照抄。曾试图拟合 `(y%h)*w+(x%w)`，最高 20.8%。
2. **瓦片号按剧场解析**。同一 `tile` 在 snow/temperate/desert/urban 指向不同图；`add_cliff.py` 已硬拦跨剧场。
3. **载入期会重写 LAT 窗口**（rough/sand/green/pave + ramp_base/ramp_smooth）。
   手写岸线会被抹掉 → 陆侧必须用该剧场 `ClearTile`（四剧场都是 0，不在任何窗口）。
4. **崖件家族不止 `CliffSet 49..88`**。雪图还有 `900..908`（IceLake 的唇、x2 图的崖面都在这里），
   只按三个区间判"是不是崖件"会漏掉整批。
5. **引擎台阶常量是 Δz=4**（`island_passes.rs:48`）。`|Δz|` 出现 1/3 说明几何错位；出现 4 是正常的崖。
6. **2× 复制的三种病对应三种修法**：菱形外多余记录（删）、过渡带变 2 格厚（按邻居量化）、
   崖面成对重复（`(x,y+1)` 与 `(x,y-2)` 的成对残留要一起清）。
7. **`--verify` 必须给 `--before`**：没有基线就无法断言"足迹外未变"，早期版本会假报 PASS（已修）。

---

## 5. 部署物与回滚

| 文件 | 状态 |
| --- | --- |
| `<游戏目录>\Maps\SuperAI-IceLake-x2-fix.yrm` | **保留**。图内名 `Super AI Ice Lake 1v7 x2 FIXED`，8 人图。边缘修复已被用户认可；崖线部分仍有已知残留 |
| `SuperAI-Island-demo*.yrm`（3 张） | **已删除**（搁置能力的试验图，本轮收尾清理） |

回滚：删掉上述文件即可；没有改 `mod/`、没有改 `install.py` 的安装物。

**x2-fix 的已知残留**（下次别当成新 bug）：
`(286,95)/(287,94)/(287,95)` 三格在菱形边界上（北邻格不存在，凑不出顶+面对）；
E/W 向唇格 19+23 格本轮未处理。

---

## 6. 下一步（三选一）

1. **补齐母本再试**（推荐）：给一张"四面临陆地的方形/环形台地 + 4 向坡"的图，
   用现有 `extract_island_parts.py --report` 先验样本量，够了再重开 `draw_island.py`。
   已有代码不必重写，角件优先级与几何 z 规则已经修好。
2. **维持搁置**：只保留「边缘格式化 + 放大图机械修复 + 崖坡补丁移植」，把崖线需求交给人工在编辑器里做。
3. **换路线**：从引擎 RMG 的 `cliff_materialization.rs` 反向构造"件号 → 几何"，代价大且需要 TMP 头，
   本轮已证明单靠件号表推不出来。

---

## 7. 复跑命令（可直接复制）

```powershell
# 自测（应全绿）
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --selftest        # 75 checks
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --selftest
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --selftest            # 55 checks
python .dsh/skills/ra2-map-architect/scripts/cliff_oracle.py --selftest         # 45 checks
python .dsh/skills/ra2-map-architect/scripts/repair_terrain.py --selftest       # 46 checks
python tools/smoke_skills.py                                                    # 34/34

# 剧场区间对账
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --verify-cache

# 边缘格式化（先 dry-run）
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --src in.yrm --dry-run --axis y --anchor 108 --rows 3 --land-rows 2
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --src in.yrm --out out.yrm --axis y --anchor 108 --rows 3 --land-rows 2

# 放大图修复
python .dsh/skills/ra2-map-architect/scripts/repair_terrain.py --src in.yrm --out out.yrm `
  --drop-stray --normalize-z --shore auto --lip auto --ramp auto --name "Super AI Ice Lake 1v7 x2 FIXED"

# 门禁
python tools/check_ini.py --fail-on error out.yrm --profile map
python .dsh/skills/ra2-map-architect/scripts/assert_map.py --src out.yrm
```

---

## 8. 本轮的仓库改动（未提交）

- 改：`.dsh/skills/ra2-map-architect/SKILL.md`（工具表纯追加）、`docs/skill-capability-boundaries.md`、
  `CHANGELOG.md`、`tools/smoke_skills.py`（N17–N21）。
- 新：`scripts/` 下 `theater_terrain.py`/`format_shore.py`/`add_cliff.py`/`cliff_oracle.py`/`repair_terrain.py`
  + **已搁置的** `extract_island_parts.py`/`draw_island.py`；
  `references/` 下 `theater-tilesets.toml`/`cliff-patches.toml`/`cliff-run-template.toml`/`map-terrain.md`
  + **已搁置的** `island-parts.toml`。
- `maps/` 下 9 张交付图**未改动**。
