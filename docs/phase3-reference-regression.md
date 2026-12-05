# 阶段 3：参考图（地图）回归测试

> 结论日期：2026-12-02。**所有 PASS 都是静态门禁，没有实机验证。**
> 测试集全部在 `.research_ra2_ai/regression/stage3/`（gitignored）；本文件是唯一的 tracked 变更，未提交。

## 0. 一句话结论

用两张指定参考地图（遭遇战 `SuperAI-IceLake-1v7.yrm`、战役 `all01t.map`）在独立测试集上做了 5 次受测：

- **Case B（战役 all01t）2/2 PASS**：提取全达标、26→27 条触发器、GBK/LF 逐行保真、门禁零新增缺陷、稳定性 PASS、隔离 CLEAN。
- **Case A（遭遇战 IceLake）按「2/2 才 PASS」判 FAIL**：rep1/rep3 PASS，**rep2 把 `[Basic] GameMode` 的逗号列表截成 `standard`**（其余 18 项指标全过）；两次 repro 产物哈希相同，说明 T2 稳定、T1 不稳定。
- **Skill 零改动**：106 个 tracked 文件（skills/tools/maps/mod）哈希前后一致，`python tools/smoke_skills.py` **29/29 PASS**，`git status` 只多本文件。

## 1. 测试集与隔离

| 项 | 值 |
| --- | --- |
| 测试树 | `.research_ra2_ai/regression/stage3/`（`.gitignore` 已覆盖） |
| 参考副本 | `refs/icelake.yrm` sha256 `EB34A76E…D28D50D`；`refs/all01t.map` `0D0B10BE…757DC59`（均等于源文件） |
| 受测者权限 | 只读自己的 `in/` + `.dsh/skills/**` + `tools/**` + `schema/**`；只写自己的 `out/` |
| 受测者禁读 | `expected/`、`profiles/`、`golden/`、其他 `runs/`、仓库 `maps/` |
| 唯一 tracked 变更 | 本文件 |
| 泄题面 | 参考 IceLake 与 `maps/SuperAI-IceLake-1v7.yrm` 逐字节相同；用中性文件名 + 禁读 `maps/` + runlog 审计，且 T2 语义检查让「纯拷贝」必然 FAIL（残留 action 14） |

参考图事实：IceLake 8 航点、2 触发器、14 个中立建筑、43080 格地形；all01t 无 `[Header]`、73 段、16 航点、26 触发器、206 Structures、320 CellTags、8 组嵌入 TeamTypes/TaskForces/ScriptTypes、GBK 名称按 latin-1 承载、LF。

## 2. 指标表

| 案例 | 次数 | T1 提取 | T2 派生 | T3 稳定性 | 隔离审计 | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| icelake | 2（+1 诊断） | 2 PASS / 1 FAIL | 3/3 PASS | FAIL（`map`/`triggers`） | CLEAN | **FAIL** |
| all01t | 2 | 2/2 PASS | 2/2 PASS | PASS | CLEAN | **PASS** |

Case A 的失败点唯一：`basic_exact: map.basic.GameMode` 期望 `standard, teamgame, megawealth, duel, meatgrind, navalwar`，实际 `standard`。补跑的诊断 rep3（schema 澄清后）PASS；若按 3 次算 2/3。

## 3. 判据（受测前冻结）

- **19 个 metric**：`map_exact` / `basic_exact` / `houses_exact` / `waypoints_count` / `waypoints_jaccard` / `terrain_cells` / `tile_hist_l1` / `height_hist_l1` / `overlay_exact` / `object_rows_ratio` / `object_type_f1` / `object_cells_jaccard` / `celltags_rows_ratio` / `trigger_ids_exact` / `action_pairs_f1` / `tags_f1` / `teams_pointer_exact` / `teams_resolved_f1` / `sections_exact`。
- icelake 全量精确（`waypoints_jaccard=1.0`、terrain L1=0、object 三项=1.0）；all01t 部分（航点 0.90、terrain L1≤0.05、object rows 0.90/type F1 0.85/cells 0.85、CellTags 0.85、action pairs 0.90、teams 0.80）。
- T2：icelake 非触发器段逐行保留 + `RevealAll(13→16)` + `AIHunt(13→6, 4476..4482)` + 三道门禁；all01t 仅四段变化、原 26 行保留 + 恰 1 条 `(13,1)→16`、门禁 findings 零新增、latin-1/LF 保真。
- 阈值文件哈希：`profiles/icelake.toml` `bc62fa76…`、`profiles/all01t.toml` `7f3ed7b2…`；受测期间未改。
- 受测后披露的 **schema 澄清**（不改阈值/难度）：`Triggers.name` 明确取第 3 字段 label；`teams` 空段可省略或 `{}`、`resolved` 只比 5 个键。详见 `.research_ra2_ai/regression/stage3/_verify/schema-revision.md`；复算显示 rep2 **仍因 GameMode FAIL**。

## 4. 每案例发生了什么

### Case A · icelake（遭遇战，全量）

| rep | T1 | T2 | 关键证据 |
| --- | --- | --- | --- |
| 1 | PASS 19/19 | PASS 40/40 | 三道门禁绿；repro `9A97322D…` |
| 2 | **FAIL**（仅 `basic_exact`） | PASS 40/40 | GameMode 截断为 `standard`；repro 同哈希 |
| 3（诊断） | PASS 19/19 | PASS 40/40 | schema 澄清后；repro 同哈希 |

- 做法：`build_maps.py retrigger --src in/ref.yrm --out out/repro.yrm --players 8 --triggers full`；结构提取用 `veramap` + 一次性脚本。
- 结构保留：除四个触发段外逐行相同；地形 43080 条记录同序；8 航点、尺寸/LocalSize/Theater、`[Structures]` 14 行、OverlayPack 31 行/OverlayDataPack 56 行未变。
- 触发段整体替换：`ObserverAnchor`(01000030)、`01000031`、`ZAIKEEPANCHOR` 被 `RevealAll + AIHunt000..006` 取代；`[Structures] 13=Neutral,ZAIKEEP,…,ZAIKEEPANCHOR` 原样保留 → **对象 tag 悬空**（三道门禁均不覆盖「对象 tag→[Tags]」闭环，记为缺口）。

### Case B · all01t（战役，部分）

| rep | T1 | T2 | 关键证据 |
| --- | --- | --- | --- |
| 1 | PASS 19/19 | PASS 14/14 | 新 ID `01000076/01000077`；`new=0` |
| 2 | PASS 19/19 | PASS 14/14 | 新 ID 同为 `01000076/01000077`；`new=0`（多 1 条 note） |

- 只改 `Triggers/Events/Actions/Tags` 四段，各 26→27；其余 69 段逐行相同；GBK 高位字节序列未动；LF 保持。
- 门禁：参考图与 repro 均为 `6 error, 1 warn`（参考图固有 waypoint 缺陷），归一化后 findings 差集为空。
- 两次 repro 哈希不同（动作 16 第 8 字段 `A` vs `0`、tag 名 `RevealAll` vs `RevealAll 1`），但结构文档与语义相同 → 稳定性 PASS。
- `check_triggers.py` / `assert_map.py` 对缺 `[Header]` 的战役图不可用，按任务说明未跑。

## 5. 独立验收

- **verifier-harness（8/8 PASS）**：`fp.py selftest` 19/19；**不用 fp.py** 独立解析抽真 55/55 字段；两图重复 extract 与 expected 逐字节同哈希；自造 4 个变异全部命中正确 metric；golden 两案例 PASS；破坏 golden 后 run_case FAIL 且 check 名可定位；审计器正/反例符合预期；106 条 baseline 零差异。
- **verifier-runs（独立复判）**：在副本上重跑，7 份既有 verdict 复现 7/7；原件 38 个文件复判前后 sha256 不变；两案例 stability、5 个 run 审计、冻结哈希逐项核对；结论与上表一致。
- 判分器无「不可信」证据；审计器曾对 rep3 的「**未查看** `expected/`…」误报（否定词表缺「未查看」），已修复并复跑为 CLEAN；残余风险是「整行含否定词即跳过」，本批未被利用。

## 6. 隔离与零改动证据

| 检查 | 结果 |
| --- | --- |
| `isolation-baseline.tsv`（106 个 tracked 文件） | 0 changed / 0 missing |
| `git status --porcelain` | 仅 `docs/phase3-reference-regression.md` |
| `python tools/smoke_skills.py` | **29/29 PASS**（SKIP 0），git-guard 通过 |
| refs / prompts / profiles 哈希 | 等于 `isolation.toml` / `_verify/freeze.json` |
| 5 个受测 run 的 `audit.py` | 5/5 CLEAN（拒绝清单生效：真泄漏、跨 rep 引用、`maps/` 命令均能抓） |

## 7. Skill 能力缺口（本轮量化，未改 Skill）

> 「这套 Skill 整体能做什么、不能做什么、怎么提需求」见 [能力边界总表](skill-capability-boundaries.md)；本节只记本轮实测缺口。

| # | 缺口 | 证据 |
| --- | --- | --- |
| 1 | 参考图不是图像输入 | 两张「参考图」都是地图文本；本轮不需要视觉；SKILL.md 无图像/草图入口 |
| 2 | `--expect` 表达不了任意对象/坐标 | `ra2-write-validator` schema 仅 players/layout/flat/ore/gamemodes/barriers/economy；本轮必须自带指纹比对器 |
| 3 | `build_map.py` 不携带 Structures/Overlay/CellTags/Houses | `build_map.py:231-260` 只组装 Basic/Map/Lighting/Header/Waypoints/IsoMapPack5/Terrain（+触发器/经济）→ 只能 copy-edit |
| 4 | 无「向既有 `[Triggers]` 追加」原语 | `veramap.add_triggers` 遇已有段直接拒绝（`veramap.py:561-567`）；Case B 必须自写合并 |
| 5 | 战役图工具链不完整 | `check_triggers.py`/`assert_map.py` 要求 `[Header]`，all01t 直接拒绝 |
| 6 | 无 Overlay 编解码 | 只能比 `OverlayPack/OverlayDataPack` 行数与原文，无法验矿种/分布 |
| 7 | 无「对象 tag→[Tags]」闭环检查 | retrigger 后 `ZAIKEEP` 悬空 tag 门禁不报 |
| 8 | 无渲染/像素比对 | 仓库无渲染器；地形只能按记录/直方图比，不能按视觉比 |
| 9 | 逗号列表值易被解析器截断 | rep2 把 `GameMode` 当列表取首项；schema 已写「值原样字符串」，建议 skill 增加显式提醒 |

## 8. 未验证 / 遗留

- 未跑 `--probe`、未安装、未进游戏：AIHunt/揭图/战役触发器的**实际效果未验证**。
- Case A 判 FAIL 依据 2 次协议；rep3 仅诊断，不改成 2/2。
- 2 次重复不是统计意义上的稳定性研究；`GameMode` 类错误的发生率未知。
- 「组合新单位」方向未被这两张参考图覆盖（all01t `[Units]` 仅 1 行），本阶段不做。
- 审计器残余风险：整行含否定词即跳过；`maps/:行号` 形式引用放行。
- 参考图 all01t 自带的 6 条 waypoint error 是战役图固有形态，未修、也未计入受测者。

## 9. 复跑命令

```powershell
$root = ".research_ra2_ai\regression\stage3"
$env:PYTHONIOENCODING = "utf-8"

python $root\tools\fp.py selftest --dir $root
python $root\tools\fp.py extract --src $root\refs\icelake.yrm --out $root\_verify\tmp-ice.json
python $root\tools\run_case.py --case icelake --run-dir $root\runs\20261202T184011\icelake\rep1
python $root\tools\run_case.py stability --case all01t --runs $root\runs\20261202T184011\all01t\rep1 $root\runs\20261202T184011\all01t\rep2
python $root\tools\audit.py --run-dir $root\runs\20261202T184011\all01t\rep1
python tools\smoke_skills.py
```

## 10. 产物

- 人类可读报告：本文件。
- 原始证据：`.research_ra2_ai/regression/stage3/`（refs、expected、profiles、schema、tools、golden、runs、`_verify/`、`report.md`）。该目录 **gitignored、不入库**，文中 `../.research_ra2_ai/...` 链接仅在本机可用。
- 独立验收：[`_verify/verifier-harness.md`](../.research_ra2_ai/regression/stage3/_verify/verifier-harness.md)、[`_verify/verifier-runs.md`](../.research_ra2_ai/regression/stage3/_verify/verifier-runs.md)（本地证据）。
- 规格修订披露：[`_verify/schema-revision.md`](../.research_ra2_ai/regression/stage3/_verify/schema-revision.md)（本地证据）。
