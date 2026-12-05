# 阶段 4 收口报告：Skill 去污染、门禁补齐与能力边界（2026-12-04）

> 范围：阶段 4 的收口。只动文档、Skill 与静态门禁；**不覆盖 `maps/`、不安装、不实机**。
> 基线：HEAD `66fdddb`；阶段 4 的实现全部在工作树，**未提交**。
> 证据口径：本文数字均由本机复跑得到，复跑命令见 §6；`.research_ra2_ai/` 下的证据是 gitignored 的本机文件。

## 0. 一句话结论

阶段 4 清掉了 Skill 文档里的阶段战报污染，补上「文档禁词/`path:line` 引用」「单条触发器追加」「战役图触发器校验」「对象 tag→`[Tags]` 闭环」四条真门禁，并收紧了 `check_retail` / `validate` 的判定口径；**全部结论来自静态门禁，未实机验证**，IceLake-120 航点缺陷仍为 **DEFERRED**。

> 「未实机」指本轮阶段 4 的验证口径。历史地形试装的实机结论不受影响：`references/map-terrain.md` §9 的「实机判定：不合格，搁置」仍是事实，本文不据此改判。

## 1. 遗留台账

统计：**34 项（阶段 1 的 6+7、阶段 2 的 5+3、阶段 3 的 9+4）+ 1 项跨阶段补充 = 35 行**。
分类：**FIXED 10 / BOUNDARY 21 / DEFERRED 3 / REJECTED 1**。IceLake 在两处出现，两行都记 DEFERRED。

### 1.1 阶段 1 §4.3（发现但未修，6 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 无「按规格生成」CLI（四方向） | BOUNDARY | 只补了触发器方向：`tools/build_maps.py addtrigger`（`build_maps.py:781`，`veramap.append_trigger`，`tools/veramap.py:1074`）。单位组合 / 放指定建筑 / 加队伍仍无 `unit-combo`、`place-structures`、`add-team` CLI。 |
| 2 | IceLake-120 的 7 个既有 waypoint error | **DEFERRED** | 旧图复跑仍是 `7 error, 0 warn, 2 note`、exit 1（wp 4/117/118/119：越界 + 不可部署）。修复候选 0 error，但见 §4.6，不覆盖。 |
| 3 | `check_retail` 的 removals 无白名单 | FIXED | 新增 `RETAIL_KEY_REMOVALS`（`tools/check_retail.py:114`），只放行 6 个 `*Special` 的 `BuildLimit`；其余删除仍判红。 |
| 4 | `build_maps.py` 把「输出路径不可写」误归为「文件不存在」 | FIXED | 改 `OSError` 分型：目录、路径中间级非目录、文件不存在、权限分别报错（`tools/build_maps.py:1457-1470`）。 |
| 5 | `data/` 被 gitignore，clean clone 无法复现 A3 | FIXED | 新增可复现获取步骤（`.dsh/skills/ra2-yr-vera20k-ini/docs/data-sources.md:19`），`collect_data.ps1` + `verify_data.py`；`verify_data.py` 复跑 `OK 18 checks passed`。 |
| 6 | cwd 规则不统一（脚本自拼仓库根 vs 按当前目录） | BOUNDARY | 文档统一写仓库根相对路径并给 `cwd` 提示（`build_maps.py:1469`），**代码未统一**；跨目录调用仍需在仓库根执行。 |

### 1.2 阶段 1 §6（Phase 2 backlog，7 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 四个生成器 CLI（unit-combo / place-structures / add-trigger / add-team） | BOUNDARY | 只有 add-trigger 落地（`addtrigger`，见 1.1#1）；另外三个仍属能力缺口。 |
| 2 | `check_retail` 白名单修正 + `--retail-dir` 参数化后纳入冒烟 | BOUNDARY | 白名单与 `--retail-dir` 已有；**未纳入 smoke**（`tools/smoke_skills.py:312` 只有 A3 的 data 查询）。 |
| 3 | IceLake 7 个 waypoint error 裁定 | **DEFERRED** | 裁定为真缺陷（4 个航点不可部署 / 越界），候选修复留档，不覆盖 `maps/`（见 §4.6）。 |
| 4 | 常驻触发加固（根 `AGENTS.md` 加一行） | REJECTED | 本轮未改 `AGENTS.md`（`git status` 无该文件）；继续靠 pushy description + smoke N10 守。 |
| 5 | 数据快照可复现获取 | FIXED | 同 1.1#5；`data-sources.md` 已写采集/校验/不入库三步。 |
| 6 | 协议上限从 3–6 放宽（实测出现 7 项） | BOUNDARY | 未放宽：`.dsh/skills/_shared/first-round-grill.md:16,20,110` 仍写 3–6 项。 |
| 7 | 数据级 `ZAI`→`WLS` 改名 | **DEFERRED** | 会断生成器/aimd/maps/断言引用，留到「独立 Phase」再裁定；历史 `ZAI*` 保持原名。 |

### 1.3 阶段 2 §6（未验证 / 遗留，5 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 未实机（刷兵、`ProduceCash`、岩石封路、AI 出动率） | BOUNDARY | 本轮仍全部是静态门禁；§0 已声明。 |
| 2 | 动作 80 owner 与地图内嵌 AI 段属引擎结论 | BOUNDARY | 仍是静态推断；`references/triggers.md:55` 只写了可复制的数据形态，未把引擎行为写成已验证。 |
| 3 | R2 的 44 行 gaps 扩展只在沙箱、未回灌 | FIXED | `add_wall.py --gaps` 已进仓库（`scripts/add_wall.py:14,96`），N15 四轴向 selftest 通过。 |
| 4 | R3 新队插在注册表中段，aimd 约 200 行位移 | BOUNDARY | 规则已冻结为「优先追加末尾」（`.dsh/skills/ra2-ai-choreographer/SKILL.md:123`，N14）；本轮未重建产物，位移仍在。 |
| 5 | 未安装、未提交；worktree 留作证据 | BOUNDARY | 仍未安装、未提交；工作树有阶段 4 未提交改动（本轮只新增文档）。 |

### 1.4 阶段 2 §6.1（合图实测回灌，3 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 动作 80 少 P1（`COUNT,80,1,<Team>,...,<wp>`） | FIXED | `references/triggers.md:55` 给出完整行；N13 冻结「动作 80」；`addtrigger --action` 也要求 `count,kind,...` 形式。 |
| 2 | `SROCK01`/`TROCK01` 是 OverlayType，不是 TerrainType | BOUNDARY | 文档已更正（`references/map-objects.md:13,27`）；仓库仍无 Overlay 编解码，正解只能内嵌 `[TerrainTypes]` 或走 `[OverlayPack]`。 |
| 3 | Desert500 的 404 个 `SROCK01` 挡路不显示 | BOUNDARY | 图未改，门禁也抓不到「挡路但不渲染」；需 Overlay 编码能力。 |

### 1.5 阶段 3 §7（Skill 能力缺口，9 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 参考图不是图像输入 | BOUNDARY | 仍无图像/草图入口；参考图必须是地图文本。 |
| 2 | `--expect` 表达不了任意对象/坐标 | BOUNDARY | `validate.py` 只加了 `--fail-on`，expect schema 未扩（仍限 players/layout/flat/ore/gamemodes/barriers/economy）。 |
| 3 | `build_map.py` 不携带 Structures/Overlay/CellTags/Houses | BOUNDARY | 仍只组装 Basic/Map/Lighting/Header/Waypoints/IsoMapPack5/Terrain（+触发器/经济）；对象类改动走 copy-edit。 |
| 4 | 无「向既有 `[Triggers]` 追加」原语 | FIXED | `veramap.append_trigger`（`tools/veramap.py:1074`）+ `build_maps.py addtrigger`；`addtrigger --selftest` **`38 checks PASS`**（新增 Basic/Tags 拒绝、动作 80 缺 waypoint 用例）；N23 覆盖 `--help` / `--selftest` / dry-run。边界：仅 ASCII、单条动作行 ≤511B、不支持把多动作合并成超长行。 |
| 5 | 战役图工具链不完整（要求 `[Header]`） | FIXED | `check_triggers.py` 的 `MAP_SHAPE_SECTIONS = ("Basic","Map")`（`scripts/check_triggers.py:50`）；all01t 复跑 `OK ... 26 triggers, 26 tags, 16 waypoints`、exit 0；N24 守住。 |
| 6 | 无 Overlay 编解码 | BOUNDARY | 仍只能比 `OverlayPack/OverlayDataPack` 的行数与原文，不能验矿种/分布。 |
| 7 | 无「对象 tag→`[Tags]`」闭环 | FIXED | `checks_map._check_object_tags`（`tools/ini_validator/checks_map.py:124,152`）报 `map/object-tag-dangling`；9 张图复扫 0 悬空；smoke **N28** 用悬空 fixture 证明 CLI 会 FAIL。 |
| 8 | 无渲染/像素比对 | BOUNDARY | 仓库无渲染器；地形只能按记录/直方图比。 |
| 9 | 逗号列表值易被解析器截断（`GameMode`） | FIXED | 口径写死为「原样字符串」：`.dsh/skills/ra2-map-architect/SKILL.md:233`；整串读写、不取首项、不重排。 |

### 1.6 阶段 3 §8（未验证 / 遗留，4 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 未跑 `--probe`、未安装、未进游戏 | BOUNDARY | 仍无实机；AIHunt/揭图/战役触发器实际效果未验证。 |
| 2 | Case A 判 FAIL 依据 2 次协议；rep3 仅诊断 | BOUNDARY | 未重跑、未改成 2/2；仍是参考图回归结论。 |
| 3 | 重复次数不构成统计；`GameMode` 错误率未知 | BOUNDARY | 只做了口径固定（1.5#9），未做稳定性研究。 |
| 4 | 单位方向未被参考图覆盖；审计器有残余风险 | BOUNDARY | 单位方向仍未覆盖；阶段 3 的 `audit.py` 未改（整行含否定词跳过、`maps/:行号` 放行）。 |

### 1.7 跨阶段补充（1 项）

| # | 事项 | 状态 | 证据 / 结论 |
| --- | --- | --- | --- |
| 1 | 整图 ×2 放大 | BOUNDARY | 仍**不提供**；`docs/skill-capability-boundaries.md` §3.4 的两版实测（v2/v3）在 VERA20K 实机出现 2 层坏地形/黑块，`repair_terrain.py` 只能修 2× 副本的记录，不是 re-tiler。 |

### 1.8 两条历史说法更正（只更正，不重写历史）

1. **`docs/phase1-grillme-smoke.md:101`** 写「`SW.*` 白名单挂在零售里不存在的段上（死条目）」，**不成立**。6 个 `*Special` 段在零售里存在；真实问题是 MassSkirmish 把 auto-fire 键写在「授予超武的建筑」上，而白名单只挂了 `*Special`，属于**段存在但白名单挂错段**。现已在建筑段补条目（`tools/check_retail.py:69-100`），`*Special` 条目保留并注释旧管线（`mod/SuperAI`）归属（`:89-103`）。
2. **`docs/build.md:98`** 的「因此必然可站」**不成立**。10209 是 playfield 格数，不等于可部署格数；IceLake-120 曾因此留下 4 个坏点（wp 4/117/118/119，7 条 error）。现行 filter 同时要求 `in_playfield` + `starts_deployable`（`tools/build_maps.py:207-208`），可部署地面 9938 格。`docs/build.md` 不在本轮写入范围，故只在此更正。

## 2. 防污染清理台账

目标：Skill 是冷启动说明书，不是战报；阶段号、冻结日期、临时路径、worktree 名、跑分计数都不得留在正文。规则文本全部保留，由 smoke N10–N14 冻结。

### 2.1 三个 `SKILL.md`

| 文件 | 修前（HEAD） | 修后（工作树） |
| --- | --- | --- |
| `.dsh/skills/ra2-ai-choreographer/SKILL.md` | `:118` `## 阶段 2 实战回灌（2026-12-02）`；`:120` 来源行含 worktree `stage2-eval-team`、`.local/tmp-skill-stage2/r3-team/` | `:118` 改为 `## 加队 / 改队红线`；来源行整行删除 |
| `.dsh/skills/ra2-map-architect/SKILL.md` | `:272` 同名阶段标题；`:274` 来源行含沙箱 `.local/tmp-skill-stage2/r2-map/`；`:85`「2026-12-02 实机通过」 | `:275` 改为 `## 实战回灌要点（结构图）`；来源行删除；`:85` 改为「实机结论按页内标注」 |
| `.dsh/skills/ra2-yr-vera20k-ini/SKILL.md` | `:159` 同名阶段标题；`:161` 来源行含 `.local/tmp-skill-stage2/r1-unit/` | `:166` 改为 `## 组合新单位（隔离试验与门禁口径）`；来源行删除 |

### 2.2 references / cases / 长期文档

references 实际清了 **6 个 `.md` + 3 个 `.toml` = 9 个**（原口径写 4 个，以实际 diff 为准）：

| 文件 | 修前（HEAD 行） | 清理内容 |
| --- | --- | --- |
| `references/map-economy.md` | `:4-5`、`:18,31,33,53` | 删 `PLAN = .research_ra2_ai/...` 与 `PLAN:行号` 指针；保留 GPL/许可事实 |
| `references/map-objects.md` | `:58,62,65,92,95` | 删 `2026-12-02 实测`、`.research_ra2_ai/...:85`；`v3/v4 实机` 改为「**静态门禁通过，未实机复验**」；`SROCK*` 的 OverlayType 结论保留 |
| `references/map-terrain.md` | `:120,134,154` | 标题去 `2026-12-03`；删 `.research_ra2_ai/regression/stage4/out/...` 证据路径与具体跑分数字；§9「实机判定：不合格」作为历史事实保留 |
| `references/overlay-codec.md` | `:4,11,12,39` | 删 `PLAN` 定义与 3 处 `PLAN:行号` |
| `references/provenance.md` | `:31,34` | 删 `PLAN:11`、`PLAN:9` 指针 |
| `references/triggers.md` | `:55,68` | 标题去 `2026-12-02 实机通过`；删 `v3 合图` 字样 |
| `references/cliff-patches.toml` | `generated=2026-12-03`、`recipe=.research_ra2_ai/...` | 删冻结日期与 recipe 路径；`proof.source_patch/runs` 改为 `[meta].proof` |
| `references/cliff-run-template.toml` | `measured=2026-12-03` | 删冻结日期 |
| `references/island-parts.toml` | `SHELVED 2026-12-03`、`generated=2026-12-03` | 删日期；指向从 `docs/handoff-terrain-2026-12-03.md` 改为 `docs/skill-capability-boundaries.md` |

其它：

- `cases/desert-500x100-120-air/README.md:9-11`、`expect.toml:7-11`：`.research_ra2_ai/tmp/case.yrm` → `<临时目录>/case.yrm`，并写明「输出写到仓库外」。
- `docs/map-format.md:279-281`：原文「`HUNT_INTERVAL` 300 秒，与 `trigger_block` 默认值一致」改为「两者**不一致**；hunt 默认 60，通用触发器 60/300 必须问用户」。
- `.dsh/skills/ra2-yr-vera20k-ini/docs/data-sources.md:19-46`：新增「可复现获取步骤」（采集/校验/不入库）。

### 2.3 smoke N12–N14

| 用例 | 修前 | 修后（`tools/smoke_skills.py`） |
| --- | --- | --- |
| N12 | 「阶段2 回灌：…」 | `:399`「规则文本：单位 skill 保留双武器/默认关闭开关/严格门禁红线」 |
| N13 | 「阶段2 回灌：…」 | `:403`「规则文本：地图 skill 保留隘口/动作 80/按户刷兵红线」 |
| N14 | 「阶段2 回灌：…」 | `:407`「规则文本：队伍 skill 保留加队≠改队/tech_level/必问项红线」 |

断言内容不变（仍查 `Weapon1/2`、默认关闭开关、`validate.py unit --strict`、隘口、动作 80、`<Player @ X>`、逐字节相同、加队≠改队、`tech_level`、仍是必问项），只把「阶段 2 回灌」这个会过期的说法换成「规则文本」。新增 N22–N28：`:471`（文档零禁词/引用，含反例）、`:478`（addtrigger `--help` / `--selftest` / dry-run；selftest 38 checks，含 511B/ASCII/重名/重 id/缺航点/TeamType）、`:493`（无 `[Header]` 战役图）、`:498`（check_triggers 的悬空 tag，报 `map/orphan-tag`）、`:504`（A/B/C 路径实跑）、`:532`（`--fail-on`）、`:542`（**对象 tag 悬空报 `map/object-tag-dangling`，`None` 不算引用**）。

## 3. 四方向最短命令链

参数以各脚本 `--help` 为准；**全部在仓库根执行**，输出只写 `%TEMP%` 或 `<临时目录>`。

**A 组合新单位**

```powershell
python .dsh/skills/ra2-yr-vera20k-ini/scripts/lookup.py --key Verses
# 在沙箱副本里改 rulesmd/artmd（不要改生成器或已提交产物）
python tools/check_ini.py --profile rules --fail-on error <沙箱>/rulesmd.ini
python tools/check_ini.py --profile art --fail-on error <沙箱>/artmd.ini
python .dsh/skills/ra2-write-validator/scripts/validate.py unit --rules-dir <沙箱目录> --fail-on error
```

**B 指定结构地图（以现有图为底图）**

```powershell
python .dsh/skills/ra2-map-architect/scripts/map_edit.py info --src <in.yrm>
python .dsh/skills/ra2-map-architect/scripts/build_map.py build --case <case目录> --out <out.yrm>
python tools/check_ini.py --profile map --fail-on error <out.yrm>
python .dsh/skills/ra2-map-architect/scripts/assert_map.py --src <out.yrm> --expect <case目录>
```

**C 加一条触发器（保留原字节）**

```powershell
python tools/build_maps.py addtrigger --src <in.yrm> --out <out.yrm> --name <NAME> --event 13:60 --action "1,16,0,0,0,0,0,0,A" --dry-run
python tools/build_maps.py addtrigger --src <in.yrm> --out <out.yrm> --name <NAME> --event 13:60 --action "1,16,0,0,0,0,0,0,A"
python .dsh/skills/ra2-map-architect/scripts/check_triggers.py --src <out.yrm>
python tools/check_ini.py --profile map --fail-on error <out.yrm>
```

**D 加 / 改队伍**

```powershell
python tools/check_team_ladders.py --strict
python tools/build_mass_skirmish.py --rules-dir "<YR 数据目录>" --out mod/MassSkirmish --profile stage1
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict
python tools/check_ini.py --profile aimd --fail-on error mod/MassSkirmish/aimd.ini
```

## 4. 门禁与证据

### 4.1 Skill 文档门禁

```text
python tools/check_skill_refs.py --skills .dsh/skills
note: 扫描 30 个文档、1454 个 path:line 引用
violations: 0
python tools/check_skill_refs.py --selftest
selftest PASS
```

规则：9 条禁词（`阶段 N`/`phase N`/`2026-12-0`/`.local/`/`.research_ra2_ai`/`tmp-skill`/`stage2-eval`/`v3|v4 实机`/`R1-R4 标签`，`tools/check_skill_refs.py:43-53`）+ 1454 条 `path:line` 界内校验 + canonical 命令断言。扫描面已从「`*.md` + `cases/**/*.toml`」扩到 skills 根下除 `data/`、`scripts/` 外的全部 `*.md` 与 `*.toml`（`is_doc`，`:73-77`），所以 30 个文档 = 26 个 `.md` + 4 个 `.toml`（案例 1 + references 3）。

### 4.2 smoke

```text
python tools/smoke_skills.py
PASS 41/41 (SKIP 0)
git-guard 冒烟前后 git status --porcelain 一致
```

### 4.3 `check_ini`

| 目标 | 结果 |
| --- | --- |
| `--profile rules mod/MassSkirmish/rulesmd.ini` | `0 error, 40 warn, 8 note`；PASS |
| `--profile art mod/MassSkirmish/artmd.ini` | `0 error, 3 warn, 0 note`；PASS |
| `--profile aimd mod/MassSkirmish/aimd.ini` | `0 error, 0 warn, 2 note`；PASS |
| 9 张 `maps/*.yrm --profile map` | **8/9 PASS**；`SuperAI-IceLake-120-NoOre.yrm` **7 error**（wp 4/117/118/119）、exit 1，即 §1.1#2 的 DEFERRED |

### 4.4 队伍阶梯

```text
python tools/check_team_ladders.py --strict              -> 合计 error 0 / warn 0 / note 3；PASS
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict
                                                        -> 合计 error 0 / warn 0 / note 3；PASS
aimd 注册表：TeamTypes 208 / TaskForces 176 / AITriggers 244（section 489）
```

### 4.5 `check_retail`

```text
python tools/check_retail.py --retail-dir .dsh/skills/ra2-yr-vera20k-ini/data/retail --mod-dir mod/MassSkirmish
56 violation(s)
red2 drift: 45 values, 11 removals, not allowlisted
exit 1
```

- 56 条全部是**基线漂移**，不是本轮改坏：`45 改值 + 11 删除`，未加白名单。
- 结构缺陷已修：白名单补齐后，之前 39 条「新增键」误报清零（当前对照 `<red2 数据目录>非零售` 是 `23 allowed value edits, 63 allowed key additions, 2 new sections, 0 removals`、exit 0；说明 56 条来自两份零售基线的差异）。
- `--selftest` 已恢复「注册表丢行」删除路径覆盖：`lost_row`（`VehicleTypes` 少 `1=MTNK`）必须报 removal，同时仍放行 6 个 `*Special BuildLimit` 删除（`selftest OK`）。
- 6 个 `*Special` 条目保留并注释旧管线归属（`tools/check_retail.py:89-103`）。

### 4.6 IceLake-120（DEFERRED）

| 项 | 结果 |
| --- | --- |
| 仓库现图 | `7 error, 0 warn, 2 note`、exit 1（wp 4/117/118/119） |
| 修复候选 | `check_ini` 0 error；`check_triggers` `OK (2 triggers, 2 tags, 120 waypoints)`；`assert_map` `14/14 PASS` |
| 候选 SHA256 | `61F0D25ED4D0861E2ACB1D40FD3AF6FF05339B9281ABBEFE8F070D88E078FBF8`（334442 B；旧图 334480 B，`4C3FA097…F24BE5`） |
| 不覆盖原因 | 旧图由未提交工具链生成，无法逐字节复现；完整重生成会移动 116 个 AI 起点、把 ZAIKEEP 锚点移入 playfield，需实机确认 |
| 证据 | `.research_ra2_ai/regression/stage4-closeout/icelake120/`（gitignored：`candidate.yrm` + `evidence.md`） |

### 4.7 其它

- `python -c "import sys; sys.path.insert(0,'tools'); import veramap; veramap.append_trigger_selftest()"` → `38 checks PASS`；`python tools/build_maps.py addtrigger --selftest` → `38 checks PASS`（两者同一组断言）。
- `check_triggers.py --src .research_ra2_ai/regression/stage3/refs/all01t.map` → `OK ... 26 triggers, 26 tags, 16 waypoints`。
- 9 张图复扫 `map/object-tag-dangling` → 0 悬空；CLI 覆盖由 smoke **N28** 守住（N25 测的是 `check_triggers` 的 `map/orphan-tag`，两者不是同一门禁）。
- `python .dsh/skills/ra2-yr-vera20k-ini/scripts/verify_data.py` → `OK 18 checks passed`。
- `validate.py --help` 列出 `--fail-on {error,warn,never}`；`validate.py unit --rules-dir .dsh/skills/ra2-yr-vera20k-ini/data/retail --fail-on error` → `error 0, warning 72, info 7`、PASS、exit 0（默认行为不变）。

## 5. 残留风险

1. **red2 基线漂移 56 条**（45 改值 + 11 删除）未白名单；用仓库快照当基线时 `check_retail` 必然红。它是基线差异，不是本轮回归，但门禁本身仍然红。
2. **Overlay 编码缺失**：`maps/SuperAI-Desert500-120-Air.yrm` 的 404 个 `SROCK01` 挡路但不渲染；矿石/岩石分布也无法程序化验证。
3. **`build_map` 段能力有限**：不携带 `Structures`/`Overlay`/`CellTags`/`Houses`，对象类需求只能 copy-edit。
4. **`--expect` 表达力有限**：仍只覆盖 players/layout/flat/ore/gamemodes/barriers/economy；任意对象/坐标要自带指纹比对。
5. **无单位规格生成 CLI**：`unit-combo` 仍需手写/克隆 donor，没有「按规格生成」入口。
6. **cwd 未代码统一**：`map_edit` 自拼仓库根、`build_maps` 按当前目录；跨目录调用可能读错输入。
7. **无图像/像素比对**：没有渲染器，地形只能按记录/直方图比，观感与遮挡不能静态判。
8. **`addtrigger` 边界**：只接受 ASCII，单条动作行 ≤511B，不支持把多动作合并成超长行；`--house` 只写 `<none>` 或玩家名，不校验归属。
9. **IceLake-120 坐标变化未实机**：116 个 AI 起点与 ZAIKEEP 锚点迁移后的站位、选敌、观战保护均未验证。
10. **整图 ×2 放大仍不提供**：`repair_terrain.py` 只修已生成副本，不是 terrain re-tiler；静态绿 ≠ 实机可用。
11. **未安装、未提交、未实机**：所有门禁绿都不等于实机可玩；工作树改动回滚用 `git restore` + 删除新增文件。

## 6. 复跑命令块

```powershell
# 0) Skill 文档门禁
python tools/check_skill_refs.py --skills .dsh/skills
python tools/check_skill_refs.py --skills .dsh/skills --selftest

# 1) smoke（41/41）
python tools/smoke_skills.py

# 2) 三 profile + 9 图
python tools/check_ini.py --profile rules --fail-on error mod/MassSkirmish/rulesmd.ini
python tools/check_ini.py --profile art   --fail-on error mod/MassSkirmish/artmd.ini
python tools/check_ini.py --profile aimd  --fail-on error mod/MassSkirmish/aimd.ini
foreach ($m in Get-ChildItem maps/*.yrm) { python tools/check_ini.py --profile map --fail-on error $m.FullName }

# 3) 队伍阶梯
python tools/check_team_ladders.py --strict
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict

# 4) 零售漂移（56 = 45 改值 + 11 删除，全部基线漂移）
python tools/check_retail.py --retail-dir .dsh/skills/ra2-yr-vera20k-ini/data/retail --mod-dir mod/MassSkirmish
python tools/check_retail.py --selftest

# 5) 验收层
python .dsh/skills/ra2-write-validator/scripts/validate.py unit --rules-dir .dsh/skills/ra2-yr-vera20k-ini/data/retail --fail-on error

# 6) 单条触发器 / 战役图 / tag 闭环
python -c "import sys; sys.path.insert(0,'tools'); import veramap; veramap.append_trigger_selftest()"
python tools/build_maps.py addtrigger --selftest
python .dsh/skills/ra2-map-architect/scripts/check_triggers.py --src .research_ra2_ai/regression/stage3/refs/all01t.map
python tools/build_maps.py addtrigger --src maps/SuperAI-Flat120.yrm --name SMOKE_T6_ADDTRIGGER --event 13:60 --action "1,16,0,0,0,0,0,0,A" --dry-run

# 7) 数据快照
python .dsh/skills/ra2-yr-vera20k-ini/scripts/verify_data.py

# 8) IceLake 候选（只读证据；不覆盖 maps/）
#    python tools/build_maps.py ice120 --src maps/SuperAI-IceLake-1v7-NoOre.yrm --out "$env:TEMP\new-ice120.yrm"
#    python tools/add_spectator_anchor.py "$env:TEMP\new-ice120.yrm" --out "$env:TEMP\new-anchored.yrm"
#    python tools/build_maps.py nohunt --src "$env:TEMP\new-anchored.yrm" --out "$env:TEMP\new-final.yrm"
#    门禁：check_ini / check_triggers / assert_map 均以候选图为 --src
```
