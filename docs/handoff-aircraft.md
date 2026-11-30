# 交接：飞机编队与飞机投弹

> 面向下一个接手这个子任务的工程师/代理。目标不是“把飞机改强”，而是先把
> **编队行为**和**投弹行为**变成可观测、可重复、可验收的东西，再做最小数据层实验。
>
> 当前阶段：Mass Skirmish Stage 1，分支 `feat/mass-skirmish-ai`，**所有改动未 commit**。
> 不要覆盖或丢弃 `mod/MassSkirmish`、`tools/build_mass_skirmish.py`、
> `tools/mass_skirmish_aimd.py`、`docs/mass-skirmish-design.md`。

---

## 1. 当前环境与状态

| 项 | 值 |
| --- | --- |
| 仓库 | `F:\Games\VERA20K-SuperAI` |
| 分支 | `feat/mass-skirmish-ai` |
| HEAD | `1ee5c25`（MassSkirmish 改动尚未提交） |
| 游戏目录 | `F:\Games\VERA20K` |
| 活动 mod | `Mass Skirmish AI 0.1.0` |
| `config.toml` | `mod = "MassSkirmish"` |
| 规则源 | `F:\Games\red2`（纯官方 YR INI） |
| 引擎 | VERA20k 0.4.1；Ares 开启；NPatch/Phobos/VeraX **编译期关闭** |

当前 MassSkirmish 已生效的关键参数：

- `BuildLimit` 已从 yards/MCV/6 个超武移除；它只限制玩家，AI 工厂不执行。
- `GACNST/NACNST/YACNST` 保持 `AIBuildThis=yes`。**不要改回 `no`**：上一个实验把
  `BuildConst` 种子删掉，`build_const_order` 为空，AI 只造电厂/防御，连兵营都不造。
- `AIRestrictReplaceTime=15`（15 fps 下 1 秒），用于缓解超额建造/重建抖动，不是硬上限。
- AI 工厂不执行 `BuildLimit`；不要用 `BuildLimit=20/1` 当 AI 上限。
- 已有韩国专属克隆 `[ZAIKRAIRC]`（`AIBuildCounts=3,1,1`、`RequiredHouses=Alliance`、`Image=GAAIRC`、
  `NumberOfDocks=4`；追加在 `[BuildingTypes]` 注册表末尾行 408，`ZAIKEEP` 的 407 不动），
  `ORCA`/`BEAG` 的 `Dock` 已是 `GAAIRC,AMRADR,ZAIKRAIRC`。

构建/安装/校验：

```powershell
python tools/build_mass_skirmish.py --rules-dir F:\Games\red2 --out mod\MassSkirmish --profile stage1
python tools/install.py --game-dir F:\Games\VERA20K --mod MassSkirmish --no-maps
python tools/check.py --game-dir F:\Games\VERA20K --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm
```

`mod/MassSkirmish/build-report.txt` 记录当前计数；当前是 TF=134 / Team=165 / Script=89 /
Trigger=182，20 支纯空队被提升，混合 TF 仅运输队 `0617909C-G`。

---

## 2. 当前空军数据（先读这一节，不要凭印象改）

### 2.1 机场型飞机

| 项 | 当前值 |
| --- | --- |
| 活动 ORCA 队 | `0CAC9EFC-G`，`Max=1`，4 架 |
| 活动 BEAG 队 | `0CB1CDEC-G`，`Max=1`，4 架 |
| 其它 ORCA/BEAG 队 | 全部 `Max=0`（parked） |
| 每队飞机数 | 4 |
| 空指部 | `GAAIRC`、`AMRADR` Hard `AIBuildCounts=7,2,2`；韩国另有克隆 `ZAIKRAIRC` `3,1,1`（Normal/Easy 通用 2 座、韩国 2+1=3 座） |
| 停机位 | Hard 7 座 × 4 = **28 pads**（韩国 7 + 3 = 10 座 = **40 pads**；Normal/Easy 通用 2 座 = 8 pads、韩国 3 座 = 12 pads） |
| 当前机场型飞机 | Hard 按座数分档：7–9 座 = 8A + 20 = **28 架/28 pads**；10 座 = 8A + 12A + 20 = **40/40**；韩国只出 BEAG 4 架 |
| `Dock` | `GAAIRC,AMRADR,ZAIKRAIRC`（`ORCA`/`BEAG`） |

> **硬约束**：`ORCA`/`BEAG` 是 `AirportBound=yes` + `Ammo=1`。没有停机位就会坠毁；
> 空指部被打掉时 pads 骤减，超出剩余停机位的那部分飞机会进入坠毁/盘旋路径。
> 不要在没有增加 pads 的情况下把更多机场队从 `Max=0` 放出来。

### 2.2 非机场型空中单位

| 单位 | 当前队伍 | 说明 |
| --- | --- | --- |
| `ZEP`（基洛夫） | 每队 8，`Max=3` | `BalloonHover=yes`，不需要机场；`Ammo=1`，`BlimpBomb` |
| `JUMPJET`（火箭兵） | 每队 10，`Max=3` | `JumpJet=yes`，步兵；不是 `AircraftTypes` |
| `V3ROCKET` | 至少 6 | `Spawned=yes`，不是普通可生产飞机 |
| `DISK` / `SCHP` | 至少 6 | 空中单位；`SCHP` 是 JumpJet 车辆 |

> **`SCHP` 脚本约束**：`SCHP` 是 `DeployToLand=yes` 的 JumpJet 车辆，套用 54/53/47 开头的移动脚本会
> 永久卡住（这些动作只在「到达」判定成立时收尾，而悬停的 `DeployToLand` 单位永不满足，只有
> `BalloonHover=yes` 豁免：`VERA20K-src/src/sim/team_script_vm/actions.rs:2458-2463`，Ares bug 895814）；
> 只能用纯 46 攻击脚本（`ZAI-HELI-WF` = `9` + 六个 `46` + `49`）。

### 2.3 数据/构建入口

- `tools/mass_skirmish_aimd.py:358-393`：`boost_air_teams()`，设置机场队 `Max`、
  每队飞机数、`ZEP/JUMPJET/V3ROCKET/DISK/SCHP` 数量。
- `tools/mass_skirmish_aimd.py:514-591`：`assert_aimd()`，检查混合 TF、队/触发器引用、
  MCV/超武队；**目前没有检查 `Full`、`Ammo`、`Burst`、机场 pads 数量的一致性**。
- `mod/MassSkirmish/aimd.ini`：生成后的 TeamTypes/TaskForces。
- `docs/mass-skirmish-design.md` §3.4：当前设计说明。
- 零售数据：`F:\Games\red2\rulesmd.ini`
  - `[ORCA]` 10577、`[BEAG]` 10742、`[ZEP]` 11206、`[SCHP]` 10867、
    `[JUMPJET]` 3916
  - `[Maverick]` 23146、`[Maverick2]` 23156、`[BlimpBomb]` 22404

---

## 3. 编队问题：~~已知最高置信线索是 `Full=no`~~（**该结论已撤回**）

> **2026-11-26 实测结论（见 [handoff-aircraft-report.md](handoff-aircraft-report.md)）**：
> `Full=` 在 VERA20k 里只被 `reinforcements.rs` 用于增援生成（空投/舱位满载），
> 普通队伍的门槛是 `full_strength = total == desired`（`team_ai.rs:369`），
> 所以 **`Full=yes` 是死键**：把两支活动机场队改成 `Full=yes` 后重跑同一
> seed/地图/帧数，四架飞机的离坪、开火、阵亡帧逐事件完全一致
> （`logs/aircraft-probe/ai7-full` vs `ai7-script`）。**不要再做下面的 Full 实验。**
>
> 真正的编队现象有两个来源：
> 1. 飞机出厂约 55 帧即自行离坪进入 AreaGuard 悬停，而队伍要满员才成队
>    （离坪 777/833/889/945，成队后第一条命令在 948）——数据层没有“留坪等齐”的开关
>    （`Prebuild` 无读取者）；
> 2. 斩首脚本 `ZAIATK-CY` 的第 0 步 `53`（到敌方基地外集结）对飞机永远不完成，
>    整队会在敌方基地外悬停（实测 3154 帧、零目标、零发射）。

### 3.1 事实（保留作历史记录，结论见上）

- 当前**所有纯空 TeamType 都是 `Full=no`**，包括：
  - 活动 ORCA `0CAC9EFC-G`
  - 活动 BEAG `0CB1CDEC-G`（`LooseRecruit=yes`）
  - `ZAI-AIR-*` 克隆队
  - 所有 `ZEP`、`JUMPJET`、`DISK`、`SCHP` 队
- 引擎：
  - `src/sim/team_script_vm/registry_install.rs:193` 读 `Full`，缺省为 `false`。
  - `src/sim/team_script_vm/team_ai.rs:224`：只有
    `team.full_strength || team.forced_active` 时才走“等成队”的分支。
  - `src/sim/team_script_vm/team_ai.rs:369`：`full_strength = total == desired`。
- 结论（**高置信假设，尚未实机验证**）：`Full=no` 让队伍不等满员就可能出征，
  表现为飞机一架/两架先走，后面的还在生产或停机坪，编队不完整。

### 3.2 最小实验（一次只改一个变量）

1. **只改 2 支活动机场队**：`0CAC9EFC-G`、`0CB1CDEC-G` 设 `Full=yes`。
2. 重建、安装、跑一局。
3. 观察：
   - 是否 4 架一起离场/一起到达；
   - 是否因为等第 4 架而长期不出，或触发 `DissolveUnfilledTeamDelay=2400`；
   - 是否出现“飞机在机场排队但不出发”。
4. 如果有效，再按单位逐类扩展，不要一次性把所有纯空队都设 `Full=yes`：
   - `ZEP` 每队 8、`JUMPJET` 每队 10，等满员可能太久；
   - `V3ROCKET` 是 `Spawned=yes`，不要按普通队处理。

### 3.3 其它要一起看的字段

- `LooseRecruit=yes`：当前 BEAG 队和一支 parked ORCA 队有；它会改变补员/成队行为，
  改 `Full` 时要一起检查。
- `TeamDelays=180,270,360`：只控制“多久尝试组队”，不是队内成队等待。
- `DissolveUnfilledTeamDelay=2400`（160 秒）：`Full=yes` 等太久会被解散；
  如果实验出现“永远不出”，先看这个值，而不是继续加飞机。
- `Group=-1`：当前纯空队没有分组；不要假设它们会自动编组。

---

## 4. 投弹问题：先区分“不投”与“投得少”

> **2026-11-26 实测结论**：主因是队伍脚本。机场机队被套上 `ZAIATK-CY` 后，
> 第 0 步 `53`（集结）对飞机不完成，整队悬停、永不进入 `46`/`0`/`49`，表现为“不投弹”。
> 已修：机场机队（TaskForce 含 `ORCA`/`BEAG`）**保留零售脚本**，4 架 ORCA 在同一帧
> 拿到同一目标、各自投弹、返场/战损，见
> [handoff-aircraft-report.md](handoff-aircraft-report.md) §4-§5。
> 下面第 2/3 步（`Ammo`/`Burst`）当前**不需要**做。

### 4.1 事实

- `ORCA`/`BEAG`：
  - `Ammo=1`
  - `Primary=Maverick` / `Maverick2`
  - `Maverick`/`Maverick2` 都是 `Burst=1`（零售把 `Burst=2` 注释掉了）
  - `AirportBound=yes`
  - `Dock=GAAIRC,AMRADR,ZAIKRAIRC`
  - `CanPassiveAquire=no`、`CanRetaliate=no`、`GuardRange=30`
- `ZEP`：`Ammo=1`，`Primary=BlimpBomb`，`Burst=1`，`BalloonHover=yes`，无 `AirportBound`。
- 当前机场型飞机按座数分档：Hard 7–9 座满编 28 架、10 座 40 架（韩国只出 BEAG 4 架）；每架一次出击只有 1 发 `Maverick`（`Burst=1`），
  打完必须回一个空闲 pad 补给。**“看不到投弹”可能只是架次/载弹量低，不一定是武器不触发。**
- `AirstripLimit` 在当前源码中没有读取者；不要用它来增加停机位。
- `Type=SpyPlane` 的 mission 不使用飞机武器；不要用它做“沿途投弹”的方案。
- `Spawned=yes` 的 `V3ROCKET` 不是普通机场飞机，不要混进 ORCA/BEAG 的 A/B 测试。

### 4.2 推荐实验顺序（一次只改一个）

1. **先确认是否真的不投弹**
   - 用一架/一队飞机对一个固定建筑目标强制攻击；
   - 看 `Maverick` 是否出膛、目标是否掉血、飞机是否回场。
   - 如果完全不投，先查 `Dock`/`AirportBound`/目标选择，不要先改 `Ammo`。
2. **投得少 → `Ammo=2`**
   - 只改 `ORCA`/`BEAG` 的 `Ammo=1` → `2`；
   - 观察每架是否一次出击投两发、回场补给是否正常、pads 是否被长期占用。
3. **单次攻击连发 → `Burst=2`**
   - 只改 `Maverick`/`Maverick2` 的 `Burst=1` → `2`；
   - 注意 `Burst` 和 `Ammo` 的交互：`Burst=2` 不一定等于“两次独立投弹”，
     要看 `attack_mission.rs` / `fire_at.rs` 的实际语义；
   - 不要同时改 `Ammo` 和 `Burst`，否则无法归因。
4. **pads/空指部扩容**
   - 只有在 1–3 证明“飞机有弹但没机会投”后才考虑；
   - 增加 `GAAIRC`/`AMRADR` 的 `AIBuildCounts` 或增加同时活动机场队；
   - 必须同时满足“每户机场型飞机数 ≤ 空指部数 × 4”；否则会坠机。
5. **目标选择**
   - `CanPassiveAquire=no`、`CanRetaliate=no` 意味着飞机只打任务目标；
   - 如果目标在进入射程前死亡，飞机可能直接返航；
   - 改这两个值前先确认不会导致飞机追着防空/地面单位乱飞。

### 4.3 相关引擎模块

| 模块 | 用途 |
| --- | --- |
| `src/sim/aircraft/airfield.rs` | 停机位、`AirportBound`、dock 缓存 |
| `src/sim/aircraft/attack_mission.rs` | 攻击任务状态机、Ammo/release |
| `src/sim/aircraft/fire_at.rs` | 对目标开火 |
| `src/sim/aircraft/drop_payload.rs` | 投送/投弹 payload |
| `src/sim/aircraft/idle_entry.rs` | 无机场/无任务时的盘旋/坠毁路径 |
| `src/sim/aircraft/landing_base.rs` | 返场/降落 |
| `src/sim/docking/airfield_reload.rs` | 停机位补给/重新装弹 |
| `src/sim/team_script_vm/team_ai.rs` | `Full`/成队 |
| `src/sim/ai_team_creation.rs` | AI 队伍创建/准入 |
| `src/sim/production/factory_ai.rs` | 飞机生产；不执行 `BuildLimit` |

---

## 5. 怎么复现和测量

### 5.1 构建/安装

```powershell
python tools/build_mass_skirmish.py --rules-dir F:\Games\red2 --out mod\MassSkirmish --profile stage1
python tools/install.py --game-dir F:\Games\VERA20K --mod MassSkirmish --no-maps
```

必须**完全退出游戏再启动**；INI 只在启动时读取。

### 5.2 单图检查

```powershell
python tools/check.py --game-dir F:\Games\VERA20K --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm
```

期望 `exit 0`、`starts=120`。这只是加载/地图检查，**不验证飞机行为**。

### 5.3 实机观察

- 日志：`F:\Games\VERA20K\logs\ra2.log`
- 当前 `tools/analyze_log.py` **只统计建筑放置**，不统计飞机起飞/投弹/返场；
  不要拿它判断编队或投弹。
- 下一步应优先补一个**只读**的飞机观测手段（日志解析或调试输出），再调参数；
  否则只能靠肉眼，无法量化“4 架是否一起走”“每架是否投弹”。

### 5.4 验收定义（建议）

**编队**
- 同一机场队的 4 架在合理时间窗内一起离场/到达（窗口由你定义，例如 ≤2 秒）；
- 不出现单架裸奔、长期停在机场、或等满员等到解散；
- 不因编队等待导致 AI 完全不出空军。

**投弹**
- 每架每 sortie 至少释放 1 次主武器；
- 弹药耗尽后能回场补给，并再次出击；
- 不出现无弹药盘旋、无 pads 坠毁、目标死亡后无限追击。

**性能**
- 120 AI 下帧率不比当前基线进一步恶化；
- 机场队/飞机数量增加时，pads 始终满足“飞机数 ≤ 空指部数 × 4”。

---

## 6. 约束与不要重复的坑

- Stage 1 仍以**纯官方 INI**为基线；不要迁入 `mod/SuperAI` 的 `ZAI` 自定义单位/武器，
  除非用户明确同意。
- 不要重新引入 `BuildLimit` 当 AI 上限：VERA20k 的 `Factory_AI` 不执行它。
- 不要把任何东西“限制到 1”来规避超限；设计目标仍是保留 20 作为最大值/目标。
- 不要把 `GACNST/NACNST/YACNST` 的 `AIBuildThis` 改回 `no`：会打断基地计划。
- 不要用 `AirstripLimit`（源码无读取者）。
- 不要用 `Type=SpyPlane` 做投弹（mission 不使用武器）。
- 不要同时改 `Full`、`Ammo`、`Burst`、pads；一次只改一个变量。

---

## 7. 建议的下一步（按顺序）

1. **先做观测**：给飞机起飞/投弹/返场加只读日志或解析器；没有数据不要盲调。
2. **编队实验**：只对 `0CAC9EFC-G`、`0CB1CDEC-G` 设 `Full=yes`，跑一局；
   确认 4 架是否一起走、是否被 `DissolveUnfilledTeamDelay` 解散。
3. **投弹实验 A**：只改 `ORCA`/`BEAG` 的 `Ammo=1` → `2`，观察架次/投弹数/补给。
4. **投弹实验 B**：只改 `Maverick`/`Maverick2` 的 `Burst=1` → `2`，与 A 分开测。
5. **pads 实验**：只有在前三步证明“有弹但没机会投”后，才增加空指部/停机位。
6. **回归**：每次改动后重建、probe、跑同一张图；记录实际编队/投弹/帧率。

---

## 8. 需要用户决策的开放问题

1. 这一阶段是否允许改**官方武器数值**（`Ammo`、`Burst`、`Damage`），还是只改 AI 队伍/触发器？
2. 机场型空军的目标密度是“2 队 × 4 架 = 8 架”，还是希望更多？更多就必须先加空指部/pads。
3. `ZEP`/`JUMPJET` 是否也要 `Full=yes`？它们每队 8/10，等满员的代价和机场型不同。
4. 是否能接受“空指部被打掉后部分飞机坠毁”的硬约束？如果不能，需要减少同时活动机场队或增加冗余 pads。
5. 编队的验收窗口是多少秒？4 架必须严格同时，还是允许 1–2 秒内陆续到达？
6. 是否允许为飞机观测增加临时日志/调试输出（不改玩法），以便量化？
7. 120 AI 下帧率的最低可接受值是多少？空军增强是否会让现有 1 秒建造节流失效？

---

## 9. 关键文件清单

- `tools/build_mass_skirmish.py` — 构建入口、rules 参数、`AIRestrictReplaceTime=15`。
- `tools/mass_skirmish_aimd.py` — 空军队伍提升、混合 TF 拆分、断言。
- `mod/MassSkirmish/aimd.ini` — 当前生成结果（未提交）。
- `mod/MassSkirmish/rulesmd.ini` — 当前规则（未提交）。
- `docs/mass-skirmish-design.md` — Mass Skirmish 设计说明，§3.4 是空军。
- `docs/ai-tuning-playbook.md` — §15 空军/防空，§16 停机位硬约束。
- `docs/ai-design.md` — 空军队伍/空指部设计背景。
- `F:\Games\VERA20K\logs\ra2.log` — 实机日志。
- `F:\Games\VERA20K-src\src\sim\aircraft\` — 飞机任务/停机/投弹引擎代码。
