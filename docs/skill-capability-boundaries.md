# Skill 能力边界：这套东西能做什么、不能做什么

> 用途：防止把「读图 / 校验 / 按规则重生成 / 以图为底图小改」误当成「任意地图生成器」。
> 现状基线：阶段 1（首轮门 + 冒烟）、阶段 2（四方向端到端）、阶段 3（参考图回归）、
> 阶段 4（去污染 + 门禁补齐）都已落盘；依据全部是本机静态运行，**没有实机验证**。
> 最近一次收口见 [`docs/phase4-closeout.md`](phase4-closeout.md)。
> 维护：新增地形/对象/Overlay/战役图能力后，必须回来改本文，并附命令与 file:line。

## 0. 一句话

这套 Skill 是 **「读图 + 校验 + 按规则重生成 + 以现有图为底图做小改」** 的工具链，
**不是** 从零生成任意真实地图的生成器，也**不**保证逐字节复刻、图像识别或实机效果。

## 1. 能力阶梯（按「离原图多远」分档）

| 档 | 能力 | 能做到什么程度 | 实测证据 |
| --- | --- | --- | --- |
| **L0** | 读取 / 拆结构 / 校验 | 解出尺寸、剧场、航点、地形统计、Houses、Structures、CellTags、触发器四段、嵌入 TeamTypes/TaskForces/ScriptTypes；19 个指标逐字段比对 | 阶段 3：独立抽真 55/55 字段、19 指标全绿；`fp.py` |
| **L1** | 以现有图为底图做小改 | 整块换触发器（`retrigger`）、四段各追加一行（`build_maps.py addtrigger`）、改语义等价字段、换 lighting/waypoints；地形/建筑/矿原样保留 | 阶段 3 Case A（40 项保留检查 + 3 门禁）、Case B（26 触发器等）；阶段 4 `append_trigger` selftest `38 checks PASS` |
| **L2** | 按规则**重新生成**结构图 | 指定尺寸/剧场/玩家数/出生点网格/隔断/经济/场景过滤/触发器；地形统一为纯平或单一 tile | `cases/desert-500x100-120-air/README.md`；`build_map.py:184-260` |
| **L2.5** | 「放大/改尺寸」原图 | **当前没有工具**；只能重生成（L2），或新写一个缩放/搬移工具 | 本仓库无 scale/resize 工具；外部 `<VERA20K-src>\tools\scale_map.py` 只是纯平大地图生成器 |
| **L2.6** | 地形结构（边缘格式化 / 崖坡补丁移植） | 固定坐标带内的水陆过渡改成「陆侧 ClearTile + 水侧 WaterSet 首格」并统一 z；已验证的崖/坡补丁逐格照抄 `(tile,sub)`、z 统一加偏移。**直绘崖面 / 方形中心岛已搁置**（数据层过、实机不合格） | `format_shore.py --axis y --anchor 108 --rows 3 --land-rows 2`：带内 603 格、`changed=438`、带外 0 格变化、记录数 43080 不变、`check_ini --profile map` 0 error；`add_cliff.py`：36/36 格 `(tile,sub,z)` 一致、补丁外 0 格变化 |
| **L3** | 真实地形 / 任意对象从零 | **不支持**：没有地形生成器，也没有 Structures/Units/CellTags/Overlay 写入器 | `build_map.py:231-260` 只组装 Basic/Map/Lighting/Header/Waypoints/IsoMapPack5/Terrain（+触发器/经济） |
| **L4** | 战役图 / 内嵌 AI 链从零 | **从零生成仍不支持**（缺 `[Header]`、GBK 名称往返、TeamTypes/TaskForces/ScriptTypes 链）；但**已有战役图的触发器可校验**：`check_triggers.py` 不再要求 `[Header]` | `check_triggers.py:50`（`MAP_SHAPE_SECTIONS = ("Basic","Map")`）；all01t `26 triggers / 16 waypoints`、exit 0；smoke N24 |

## 2. 四方向边界

### 2.1 组合新单位（`ra2-yr-vera20k-ini` + `ra2-ini-validator`）

| | 内容 |
| --- | --- |
| 能做 | 查零售/VERA 基线；克隆 donor；拼新 ID；写 `rulesmd/artmd` 节 + 注册表 + Art/Cameo；跑 `check_ini.py --profile rules/art --fail-on error` 与 `validate.py unit`（结构先走 `check_ini`，本层只叠期望） |
| 不能做 | **没有「按规格生成单位」CLI**：`unit-combo` 仍要手写或克隆 donor；`--expect` 只覆盖 players/layout/flat/ore/gamemodes/barriers/economy，任意对象/坐标要自带指纹比对；把**新单位类型**接进默认 `MassSkirmish` 生产管线（管线非目标）；缺 CSF 时 `UIName` 不显示（只算数据层完成）；实机可用性 |
| 前置 | 首轮确认阵营/定位/武器/造价/科技等级/扩展键；给 donor；用沙箱数据副本，不改生成器；命令在仓库根执行 |
| 证据 | `.dsh/skills/ra2-yr-vera20k-ini/SKILL.md:168-171`；阶段 2 R1 |

### 2.2 指定结构地图（`ra2-map-architect`）

| | 内容 |
| --- | --- |
| 能做 | 结构提取/比对；以 donor 派生（换触发器、追加单条触发器）；按 case 规则重建（纯平、隔断、经济、触发器）；500×100 规模；边缘格式化（`format_shore.py`，见 L2.6）；已取到补丁的崖坡移植（`add_cliff.py`）；**对象 tag→`[Tags]` 闭环**（`check_ini --profile map` 的 `map/object-tag-dangling`）；`check_ini --profile map` + `assert_map` + `check_triggers` |
| 不能做 | 真实地形从零；**按任意几何合成崖面**；**按几何直绘崖面/方形中心岛**（2026-12-03 试过，数据层过关但实机观感不合格，已搁置，见 `docs/handoff-terrain-2026-12-03.md`）；**没有补丁的朝向**（缺 N/NW 直段与部分转角，见 `references/cliff-patches.toml` 的 `patches.missing`）；**跨剧场复用补丁**（不同剧场 CliffSet 绝对号不同）；任意 `[Structures]/[Units]/[CellTags]/[Overlay]` 写入；Overlay 编解码；**战役图从零生成**（已有战役图可校验触发器，但不能生成 `[Header]`/内嵌 AI 链）；截图/草图直接生成；逐字节复刻；**只改 `Size/LocalSize` 当放大** |
| 前置 | 提供参考图或 case 参数；donor 必须覆盖目标可玩区（否则 `terrain does not match the playfield`）；官方编辑器约 200 上限，超了只能脚本；**命令在仓库根执行**（`map_edit` 自拼仓库根、`build_maps` 按当前目录，cwd 未代码统一） |
| 证据 | `build_map.py:184-260`、`map_codec.py:219-230`、`map_edit.py:117-134`、`.dsh/skills/ra2-map-architect/SKILL.md` 门禁节；阶段 3；阶段 4 的对象 tag 闭环见 `tools/ini_validator/checks_map.py:124`；地形细节见 `references/map-terrain.md` |

### 2.3 创建触发器（并入 `ra2-map-architect`）

| | 内容 |
| --- | --- |
| 能做 | 整块替换（`build_maps.py retrigger`，RevealAll/AIHunt）；向四个段各追加一条（`build_maps.py addtrigger`，原有行逐字节不变）；事件/动作码语义比对；`check_triggers.py` 静态闭环（含无 `[Header]` 的战役图） |
| 不能做 | 用 `veramap.add_triggers` 合并进已有 `[Triggers]`（它只服务空图，遇已有段直接拒绝，`tools/veramap.py:1074` 一带的 `append_trigger` 才是追加原语）；`addtrigger` 仅 ASCII、单条动作行 ≤511B、不支持把多动作合并成超长行；实机效果 |
| 前置 | 知道事件/动作码、ID 分配、tag↔trigger 一一对应；GBK/LF 保真；基线缺陷不修 |
| 证据 | 阶段 3 Case A/B；`check_triggers.py:50`；阶段 4 `addtrigger`（smoke N23） |

### 2.4 创建队伍（`ra2-ai-choreographer`）

| | 内容 |
| --- | --- |
| 能做 | 同一轮改 `tools/team_ladders.toml` + `tools/mass_skirmish_aimd.py`；重建 aimd 四级链；`check_team_ladders.py --strict` 与 `--aimd mod/MassSkirmish/aimd.ini --strict` |
| 不能做 | 只改一边（必被 `--aimd` 门禁拦）；手改 `aimd.ini` 产物；改单位 `stats`/`warhead`；未确认的 Normal/Easy |
| 前置 | 先算停机位与队伍槽位预算；按座数映射档位；同档不可重复命中 |
| 证据 | `AGENTS.md` §6；`.dsh/skills/ra2-ai-choreographer/SKILL.md:120-124`；阶段 2 R3 |

## 3. 尺寸与「放大」（重点）

### 3.1 结论

把 **100×50** 的原图变成 **500×100**：

| 路径 | 能否 | 轮次 | 代价 / 失败点 |
| --- | --- | --- | --- |
| **A 规则重建** | ✅ 现在就能 | **1–2 轮**（约 30–60 分钟） | 只保留 case 能表达的东西（尺寸、剧场、玩家数、出生点网格、隔断、经济、触发器）；地形是纯平/单一 tile，**原图地形细节不保留** |
| **B 近似放大** | ❌ 暂不提供 | — | 2026-12-02 实测：静态门禁全绿，但 VERA20K 实机出现 2 层坏地形/黑块/悬崖更严重；见 §3.4 |
| **C 原样放大** | ❌ 不接 | 0 | 缺地形缩放器 + Overlay 编解码 + 对象写入器；战役图更不可能 |

### 3.2 三个必须先讲清的点

1. **100×50 → 500×100 是 5×2 非等比**；若你要「等比」，目标应是 **500×250**（或 200×100）。
2. **500×100 超过官方编辑器约 200 的上限**：能生成、能跑门禁，但之后**只能用脚本改，不能再进编辑器**。引擎侧没问题：`docs/map-format.md:74` 说 `x<1000`，VERA 扩展数组到 1024。
3. **只改 `[Map] Size/LocalSize` 不等于放大**：`map_edit set` 能改这两个键（`map_edit.py:117-134`），但不会重排 `[IsoMapPack5]`，产物是坏图。必须走 `build_map` 重建或专用缩放工具。

### 3.3 判据

- 规则重建：`check_ini --profile map --fail-on error` 0 error；`assert_map` 全 PASS；出生点可部署；地形覆盖整个可玩区。
- 近似放大：额外要求「非目标段逐行不变」+ 航点/建筑坐标变换记录 + 矿处理策略写进交付说明。
- 任何「放大」都不承诺：原图装饰物位置、矿分布、触发器语义与原图逐项一致。

### 3.4 已实测不可用：整图 ×2 放大（2026-12-02，暂搁置）

- 试过两版：逐格 2×2 块复制（v2，覆盖 172,320 格）与「上下文重铺 + 局部压平」（v3，`|Δz|>1=0`、非法 tile=0）。
- 两版 `check_ini` / `assert_map` 都是绿的，但 VERA20K 实机：海岸/悬崖出现 **2 层坏地形、黑块**，可走/可建区域被破坏；v3 的压平让黑块与不规则悬崖**更明显**。
- 结论：**静态门禁绿 ≠ 实机可用**；整图缩放需要真正的 terrain re-tiler（按 LAT/崖/坡/道路的接口规则重铺），逐格复制/邻域查表解决不了。**暂不提供放大功能**，失败工具不进 Skill。
- 证据（本地、不入库）：`.research_ra2_ai/regression/stage4/`（v1/v2/v3 地图、渲染、报告、被搁置的脚本）。

## 4. 不要这样许愿（反例 → 替代说法）

| # | 不要这样说 | 为什么不行 | 换成这样说 |
| --- | --- | --- | --- |
| 1 | 「把这张截图/草图变成地图」 | 无图像输入通道，参考图必须是地图文本 | 先人工给出尺寸 + 出生点/布局参数 |
| 2 | 「从零复刻这张真实地图」 | 无地形生成器、无对象写入器 | 「以这张图为 donor 做派生」或「按规则重建同规模纯平图」 |
| 3 | 「逐字节一模一样」 | 工具会重排/重编码；门禁只保证结构语义 | 用 19 指标定义「关键结构一致」 |
| 4 | 「把 100×50 放大成 500×100，地形/矿/建筑都别动」 | Overlay 不能搬、地形不能缩；整图缩放 2026-12-02 实测失败 | 只接「规则重建」；近似/原样放大暂不提供（见 §3.4） |
| 5 | 「只改 Size/LocalSize 就是放大」 | 地形不重排 → 坏图 | 用 `build_map` 重建 |
| 6 | 「生成一张战役图」 | 从零生成仍缺 `[Header]`/GBK 往返/内嵌 AI 链；已有战役图只能校验触发器 | 只能改造现有战役图，或用 `check_triggers` 检查它 |
| 7 | 「随便写 Structures/CellTags/Overlay」 | `build_map` 不携带这些段；Overlay 没有编解码 | copy-edit，或先补写入器 |
| 8 | 「把矿挪到新位置」 | Overlay 无编解码 | 保留原位/重排为 ProduceCash 经济 |
| 9 | 「生成 500×100 后我再用官方编辑器改」 | 编辑器约 200 上限 | 后续改动也走脚本 |
| 10 | 「用这个 skill 改单位数值/零售配对」 | 红线：不动 stats/warhead/零售配对 | 只做数据层新增，且走沙箱副本 |
| 11 | 「门禁绿了就是实机可用」 | 全部是静态检查 | 单独安排实机验证 |
| 12 | 「把 z 抬高就自动长出悬崖」 | 引擎载入只跑 LAT 地面/坡面修正，不按 z 造型；崖件挑选只存在于 RMG 生成阶段（`lat.rs:110-176`、`rmg/phases/cliff_materialization.rs:110-209`） | 用 `add_cliff.py` 移植已验证的崖坡补丁，z 只加偏移 |
| 13 | 「随便换个地面瓦片当岸线」 | Rough/Sand/Green/Pave 与 ramp 的窗口会在载入时被改写（`lat.rs:18,76-80`），手绘岸线会被抹掉 | 用 `format_shore.py`：陆侧写 ClearTile（不在任何 LAT 窗口），水侧写 WaterSet 首格 |
| 14 | 「给我画个方形中心岛」 | 2026-12-03 试过：数据层全过，实机观感不合格（转角是母本的切角、4 向坡只有 1 向），已搁置 | 只能给数据层试验图；要真正可用需要一张四面临陆地、且有 4 向坡的母本 |
| 15 | 「`check_retail` 红了就是本轮改坏了」 | 用仓库快照当基线时有 56 条零售漂移（45 改值 + 11 删除，未白名单），是基线差异 | 先分「基线漂移」与「本轮改动」；只有新增位移才回查生成器 |
| 16 | 「用 addtrigger 塞一整段触发器/超长多动作」 | 它只追加一条，ASCII、单条动作行 ≤511B，不支持超长多动作合并 | 整块替换用 `retrigger`，多条动作先拆行或另写合并 |

## 5. 正确提需求的 6 个槽位

| 槽位 | 写什么 | 缺了会怎样 |
| --- | --- | --- |
| 输入 | 参考图绝对路径；或 case 参数 | 它会去翻 `maps/` 或自己编 |
| 目标 | 保留什么、改什么、尺寸/玩家数 | 改触发器时把地形改没 |
| 产物 | 文件路径 + 格式（`.yrm`/`.map` + `structure.json` + runlog） | 没法机器判分 |
| 不变量 | 尺寸/航点/建筑/编码/换行 | 悄悄丢内容 |
| 门禁 | 跑哪几条命令、期望什么 | 自说自话 |
| 隔离 | 只读什么、只写哪里 | 偷看答案、写进 `maps/` |

最短句式：

- **派生（A 型）**：「以 `<图>` 为底图做 8 人观战版：地形/建筑/矿/航点全保留，触发器换成开局揭示 + 每 AI 定时进攻；产物放 `<目录>`；跑 `check_ini`/`assert_map`/`check_triggers` 并把输出贴我。」
- **单点改（B 型）**：「复制 `<战役图>` 到 `<目录>`，只加一条开局揭示触发器，ID 别撞现有；其他段一字节不动（GBK/LF 保真）；跑 `check_ini` 对比基线确认零新增。」
- **从零（C 型）**：「新建 `<W>×<H>` 的 `<剧场>` 图，`<N>` 个出生点、`<布局>`、`<隔断>`、`<经济>`、6 个 GameMode、观战触发器；用 `map_edit build` 生成并跑门禁。」

## 6. 判断流程（先问三句）

1. **你要的是「新图」还是「改旧图」？**
   - 新图、纯平/规则 → L2 可做；新图、真实地形 → L3 不接。
2. **改旧图的话，改多少？**
   - 触发器/经济/航点小改 → L1 可做；改尺寸/放大 → **暂不提供**（2026-12-02 实测失败，见 §3.4）。
3. **是不是战役图？**
   - 是 → 只能 L1 小改（`check_triggers` 可校验、`addtrigger` 可追加；但不能从零生成）；不是 → 按上面走。

## 7. 证据与复跑

- 阶段 1：[`docs/phase1-grillme-smoke.md`](phase1-grillme-smoke.md)；阶段 2：[`docs/phase2-end-to-end-eval.md`](phase2-end-to-end-eval.md)；阶段 3：[`docs/phase3-reference-regression.md`](phase3-reference-regression.md)；阶段 4：[`docs/phase4-closeout.md`](phase4-closeout.md)。
- 地图格式与尺寸上限：[`docs/map-format.md`](map-format.md)。
- 关键实现：`build_map.py:184-260`（重建边界）、`map_codec.py:219-230`（地形只取 donor 坐标并统一 tile）、`map_edit.py:117-134`（改键不重排地形）、`veramap.py:1074`（`append_trigger`，只追加单条）、`checks_map.py:124`（对象 tag→`[Tags]` 闭环）、`check_triggers.py:50`（`[Header]` 可选）。
- 复跑：`python tools/smoke_skills.py`（当前 41/41）、`python tools/check_skill_refs.py --skills .dsh/skills`（30 文档 / 1454 引用 / 0 violation）、阶段 4 的 §6 命令块。

## 8. 维护约定

- 新增「地形生成/对象写入/Overlay 编解码/战役图」能力后，更新 §1 阶梯、§3 放大表、§4 反例，并附一条实测命令。
- 新增门禁（如 `check_skill_refs.py`、`map/object-tag-dangling`）后，至少同步 §1 的「实测证据」与 §7 的复跑命令；skill 文档里的阶段标题/临时路径不得回流（`python tools/check_skill_refs.py --skills .dsh/skills`）。
- 任何「能做」的断言必须有命令或 file:line；没有证据的写「未验证」，不写「应该可以」。
- 本文不修改任何 `SKILL.md` / `references`；它只描述现状，不改变 Skill 语义。

### 8.1 本次新增能力（L2.6 地形结构）的复跑命令

2026-12-03 起新增「边缘格式化 / 崖坡补丁移植」，按上面的约定同步了 §1、§2.2、§4。复跑：

```powershell
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --verify-cache            # 4 剧场对账，0 drift
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --selftest                # 75 checks
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --selftest
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --selftest
python .dsh/skills/ra2-map-architect/scripts/cliff_oracle.py --map maps/SuperAI-IceLake-1v7.yrm   # 诊断，非判据
```

- 边缘格式化的端到端数字（603 格带、`changed=438`、带外 0 格、记录数 43080 不变、`check_ini` 0 error）见 `references/map-terrain.md` §6。
- 「能做」的证据粒度是**数据层**：补丁 36/36 格一致、`check_ini` 0 error 都不等于实机可走/可建/观感正确，§7 与 `references/map-terrain.md` §7 已写明。
