# 交接：空中单位为什么会把「很远的目标」当成攻击对象

> 给新会话。写于 2026-11-27 16:30，上一轮刚修完**户级选敌**与**首次组队计时器**。
> 本文只做**事实交接与候选定位**，没有改任何规则/引擎。
>
> **2026-11-27 18:xx 复核修订**：原文的**候选 B（飞机在 Move 上按 `GuardRange=30` 重扫）已证伪并撤回**
> —— 飞机的被动索敌是**空集**（§3.1b）。原文把「`AirRangeBonus=4`」当成 `[General]` 键、
> 把 `ZEP` 被动半径算成 6.5 格，也是错的（§3.1「更正 1b」）。逐条更正标在正文里，
> 前缀「**更正 N**」；`§4`、`§7`、`§8` 已按新结论重写。

## 0. 一句话

上一轮修的两件事（`AINearestEnemy` 的户级选敌、`AIMassTeamPhase` 的组队计时器）**与单位级索敌无关**，
已在源码里确认零引用。现在的现象落在**单位级目标下发与自动索敌**，最可能是三条机制之一：

1. **队伍把同一个远处目标下发给全队**（脚本 `53` → `46` 打某类建筑 / `0,<quarry>` 无距离上限平扫）；
2. ~~**途中自动索敌**：`ORCA`/`BEAG` 的 `GuardRange=30`（武器射程只有 6），且 `Aggressive=yes` 的队伍
   在 `Move` 上会**绕过 `CanPassiveAquire=no`**~~ —— **已证伪（§3.1b）**：门确实被绕过，
   但被放行的那次扫描是空集，`GuardRange` 对飞机不产生任何候选；
3. **还手不设距离上限**：任何距离的命中都会让非人类业主 `Override_Mission(Attack)` 并锁定攻击者
   （仅限 `CanRetaliate=yes` 的 `ZEP`/`JUMPJET`；`ORCA`/`BEAG` 是 `no`）。

而这三条（实际只剩 1 与 3）都会被同一件事放大：**`Mission_Attack` 期间根本不跑索敌**，且 **Ares 下飞机的
「每 16 帧丢非法目标」与「丢高空目标」两段都被跳过**（§3.4）—— 一旦锁上远处目标，就一路飞过去，
不会回头打近的。

## 1. 现场与基线（2026-11-27 16:30 时点）

| 项 | 值 |
| --- | --- |
| 场景 | `SuperAI-FlatSnow-120-Center`，119 家电脑分 3 队（队伍=同盟），玩家在正中、周围 60 格空场 |
| 观测 | 飞机（`ORCA`/`BEAG`）、基洛夫（`ZEP`）等**经常把几十~上百格外的对象设为攻击对象**；只有肉眼观测，**没有捕获证据** |
| 已装 exe | `F:\Games\VERA20K\vera20k.exe` 110,343,680 B / 2026-11-27 15:15 / SHA256 `FC86A5E4F8B42A168F089736E77767B597E42CC7C6D267CCFEA846DCC4460E9F`（= `VERA20K-src` HEAD `46edc7275` + 本轮 `AIMassTeamPhase` 补丁，`cargo build --release`） |
| 已装模组 | `config.toml` `mod = "MassSkirmish"`；`Mods/MassSkirmish/rulesmd.ini` 与仓库逐字节一致（`CFE9F431…`），含 `AINearestEnemy=yes`(:292)、`AIMassTeamPhase=yes`(:293) |
| 已装地图 | `Maps/SuperAI-FlatSnow-120-Center.yrm` 269,061 B / SHA256 `71F050C8…` |
| git | `cb8773f` + 17 个已改未提交（本轮文档/工具/地图/模组）、7 个未跟踪（11-26/27 的 handoff 与工具） |

## 2. 已经排除的（别再花时间查）

| 排除项 | 依据 |
| --- | --- |
| 首次组队计时器 `TeamDelays + 175 × 房序` | 已用 `[General] AIMassTeamPhase=yes` 收到 8 个座位相位；单元测试 + 实机装好。它只影响**户**何时开始组队 |
| 户级选敌 `AINearestEnemy` | `greatest_threat` / `target_scan` / `aircraft/*` 里**零引用**；它只决定每户的 `enemy_house`，而后者在单位级索敌里只作为 `EnemyHouseThreatBonus=400`(`rulesmd.ini:516`) 的加分和缓存键出现 |
| 地图起点几何（34 个展不开的起点、60 格空场） | 已修并装好；只影响「有没有厂」和「户级最近敌人」 |
| **`Sight=` 是索敌半径** | **错**。索敌路径不读 `Sight`：`sim/combat/greatest_threat.rs`、`sim/world/techno_ai/target_scan.rs`、`sim/world/aircraft_attack.rs`、`sim/world/aircraft/` 的非注释引用数都是 **0**。`Sight` 属于视野/探测系统（`sim::vision`、`sensor_lifecycle`），唯一被当「距离」用的是人类受害者的还手判定 `sim/combat/world_fire.rs:977`（`2·distance ≤ (2·sight+1)·256`）→ `CHANGELOG.md` 里「真正能打 200 的是 `Sight`」这句本次已更正为「`GuardRange` + 武器 `Range`」 |

> 顺带记住 11-27 那次误诊的教训（`docs/boundaries-and-lessons.md` §四·6）：
> **「A 不动」不等于「A 认了 B」**。归因先过三道闸：有没有厂/兵 → 队里有没有编制 →
> 「活跃区间」与「差异区间」对不对得上。这次的空中现象同样适用：先证明它**确实锁了**远处对象，
> 再谈它为什么锁。

## 3. 机制事实（逐条已对源码行号）

### 3.1 索敌半径由 `GuardRange=` 与武器射程决定，与 `Sight` 无关

- `sim/combat/threat_range.rs:332 scan_range`：mask1（`Guard`/`Move`/`Harvest`）→ `GuardRange=`；
  没有 `GuardRange` → 0 → 改用 `ScanRange::CanFireAt`（该候选所选武器的射程）；
  mask2（`AreaGuard`/`Patrol`）→ 两倍。
- `sim/combat/greatest_threat.rs:609 scan_radius_cells`：走动边界 =
  `lepton_to_cell(range) + lepton_to_cell(AirRangeBonus) + 1`（`:639-640`）；
  硬裁剪在 `:2266 candidate_beyond_cutoff`。
- 数据（`mod/MassSkirmish/rulesmd.ini`；**下表 8 列全是零售原值、本仓库从未调过**，但表外的 `Dock=` 已经改过 ——
见下方「更正 1b / 1c」）：

| 单位 | `Sight` | `GuardRange` | 武器 / `Range` | `CanPassiveAquire` | `CanRetaliate` | `Ammo` | `AirportBound` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ORCA` | 8 (:10592) | **30** (:10617) | `Maverick` 6 (:23201) | **no** (:10586) | no (:10587) | 1 (:10613) | yes (:10616) |
| `BEAG` | 8 (:10756) | **30** (:10775) | `Maverick2` 6 (:23211) | **no** (:10750) | no (:10751) | 1 (:10771) | yes (:10774) |
| `ZEP`（基洛夫） | 8 (:11218) | **无**（回落武器射程） | `BlimpBomb` **1.5** (:22460) | 默认 | 默认 | 无 | 无 |
| `JUMPJET` | 8 (:3934) | **无** | `20mm` 5 (:23023) | 默认 | 默认 | 无 | 无 |

> **更正 1b（2026-11-27，本节最大的错，先说这条）**：`AirRangeBonus=` **不在 `[General]`**，
> 它写在 **`[FV]`（步兵战车）段**里：段头 `rulesmd.ini:6655`、键在 `:6680`。引擎按**单位自己的段**读它
> （`VERA20K-src/src/rules/object_type/reader.rs:586` `air_range_bonus: present_range("AirRangeBonus")`），
> 四型飞机（`[ORCA]`/`[BEAG]`/`[ZEP]`/`[JUMPJET]`）的段里**都没有这个键** ⇒ 对飞机它恒为 0。
> 所以「ZEP 被动半径 1.5+4+1 ≈ 6.5 格」这句是错的：正确值是 **1.5+0+1 ≈ 2.5 格**。
> 更要紧的是**这个半径根本用不上** —— 飞机没有被动索敌（见 §3.1b），半径是空集上的半径。
>
> 更正 1c：本表漏了 `Dock=`，而它是本仓库**改过**的零售值：`[ORCA]` `rulesmd.ini:10597`、
> `[BEAG]` `rulesmd.ini:10760`，都从零售值改成 `Dock=GAAIRC,AMRADR`（新增韩国空指部），
> 登记在 `tools/check_retail.py:37-38`（`"ORCA": {"dock"}` / `"BEAG": {"dock"}`）。

### 3.1b 飞机的被动索敌是**空集** —— 这才是真根因

上一版把「飞机在 Move 上按 `GuardRange=30` 重扫」当成候选 B，**这条是死路**：飞机根本扫不到东西。

- `VERA20K-src/src/sim/combat/greatest_threat.rs:1832`：`EntityCategory::Aircraft => literal`
  —— 飞机**没有** `+0x3C4` 掩码覆写，掩码原样透传；而 `Unit`/`Infantry` 会在同一处
  （`:1831` 之前的分支）把**自己武器的类别位** `|=` 进掩码。
- `VERA20K-src/src/sim/combat/threat_mask.rs:169-187 flags_for`：被动索敌的掩码是 **1**，
  而 `1 & (0x100|4|0x1BA60|8|0x50) == 0` ⇒ **flags 字 = 0**。
- 同一文件 `:203-209 admits_class`：`flags & class_bit(category) != 0 || (flags & 2 != 0 && …)`
  —— flags 为 0 时**每个类别都被拒**。
- 引擎自己的注释就是这么写的：`VERA20K-src/src/sim/world/techno_ai.rs:1334-1339`
  「A scan takes nothing for an aircraft: with no `+0x3C4` override its mask 1 gives a zero
  flags word, which the class gate (`0x006F821A`) refuses for every candidate」。
- 回归测试钉住了它：`VERA20K-src/src/sim/aircraft/dock_cycle_tests.rs:531-577`
  （`a_guarding_aircraft_scans_passively_unless_its_type_may_not_and_takes_nothing`，
  `:564-567` 断言 `attack_target.target().is_none()`「the scan takes nothing」）。

**推论**：对 AI 飞机，`GuardRange=` / `Aggressive=` / `Suicide=` / `Sight=` 全部**不改变索敌结果**。
`Aggressive=yes` 只决定「掩码为 1 的那次扫描**要不要跑**」（`target_scan.rs:457-467`），
跑起来仍然是空集。飞机的目标只剩两个来源：**队伍脚本 focus**（§3.3）与**还手**（§3.5）。

### 3.2 威胁评分里的距离项：环形扫描里几乎不起作用

- `sim/combat/greatest_threat.rs:411 threat_score`，距离项 = `max(0, dist − weaponRangeCells) · E`，
  `E = TargetDistanceCoefficient`（本 mod `TargetDistanceCoefficientDefault=-0.4`，`rulesmd.ini:507`）。
- **两种尺度**：环形扫描（Guard/AreaGuard）`dist` 已折成「格」（`:533`）→ **1 格只值 0.4 分**，
  10 万基础分要 25 万格才归零；平扫（Hunt/quarry）`dist` 仍是 lepton（`:536`）→ **1 格 102.4 分**，
  约 977 格归零（`docs/ai-design.md:202-207`）。
- 结论：**环形扫描里「远但更值钱」能压过近处目标**；`EnemyHouseThreatBonus=400` 在环形扫描里
  等于 1000 格当量、平扫里等于 3.9 格。

### 3.3 队伍把**同一个**目标下发给全队

- 步骤 `53`（`sim/team_script_vm/actions.rs:2084 team_action_gather_at_enemy_base`）：取的是**格**，
  来源是队长的 `enemy_house()` 的基地坐标 → `gather_seed_cell(:3343)` → `safe_distance_cell(:3378)`
  （本 mod `AISafeDistance=12` :291 / `AIFriendlyDistance=20` :294）。
- 步骤 `46`（`:2992 team_action_attack_enemy_building`）：`team_find_target_building(:3081)` 扫**全图**
  同类型建筑，`mode2 = i32::MAX − distance`（`:3420`）= 最近的**那一个**。
- 步骤 `0,<quarry>`（`:2716 team_quarry_threat`）：`quarry_mask`（`sim/combat/threat_mask.rs`）平扫、
  **无距离上限**、从队长坐标起算。
- `team_coordinate_attack(:3170)` 把这个 focus 发给**每个成员**。
- **更正 3a（本句只对 ZEP/JUMPJET 队成立）**：上一版说「本 mod 的 decap 脚本是
  `53,46,46,46,0,0,0,0,49`（`mod/MassSkirmish/build-report.txt`），所以空中队集结→打建筑这段天然
  全队跨图奔一个对象」—— **ORCA/BEAG 队不用这个脚本**。实测（`mod/MassSkirmish/aimd.ini`）：

  | 队（TeamType） | 编制 | `Max` | 脚本 | 脚本实体 |
  | --- | --- | --- | --- | --- |
  | `0CAC9EFC-G` Allied Harrier - H1 | 4×ORCA | 1 | `08A2135C-G` (:2380) | `0,5 / 49 / 0,7 / 0,1` (:1042) |
  | `ZAI-HVY-0CAC9EFC-G` Allied Harrier - H1 (Heavy) | 8×ORCA | 1 | `08A2135C-G` (:7538) | 同上（AITrigger `ZAIHVY00-G`，:7403） |
  | `06BC359C-G` Soviet Kirov Medium | 3×ZEP | 2 | `ZAIATK-CY` (:4360) | `53/46×3/0,6/0,2/0,1/0,5/49` (:7419) |
  | `0CA0380C-G` Soviet Kirov Hard | 3×ZEP | 2 | `ZAIATK-CY` (:4393) | 同上 |
  | `06BC67BC-G` Soviet Anti-Grand Cannon | 3×ZEP | 2 | `ZAIATK-CY` (:4855) | 同上 |
  | `0CA0486C-G` Allied Grizzly Attack - H3 | 10×JUMPJET | 1 | `ZAIATK-CY` (:2248) | 同上 |
  | `ZAI-AIR-0CA0486C-G` / `ZAI-AIR-0CA1683C-G` | 10×JUMPJET / 6×V3 | 3 | `ZAIATK-CY` (:7464/:7501) | 同上 |

  > 编队注：基洛夫三类队在本轮由 8→**3** 架、`Max` 3→**2**（观感：8 架一队太密）；火箭兵/机场机未动。
  > 该表是**当前数据事实**，随生成器同步（`tools/mass_skirmish_aimd.py::boost_air_teams`）。
  >
  > **更正 3c（2026-11-28，图内保命建筑方案）**：上表是 11-27 的旧快照，且 ORCA 队早已不挂
  > `08A2135C-G`。当前生成器的实际值是：4 机基础 ORCA 队 / Korea 回收队用 `ZAI-AIR-KEY`；
  > 8 机重队 / 12ORCA / 20ORCA 用 `ZAI-AIR-CY`；基洛夫用 `ZAI-AIR-PWR`；30 架火箭兵队用
  > `ZAIATK-CY`。**11-28 曾把三支空中脚本改成 `0,2 / 49`，同日已回退**：`aimd.ini` 与改动前
  > 快照 `B8EFC80A…` 逐字节一致，三支脚本恢复 `46` 列表。
  > 铁幕锁死改由地图层的**图内** `ZAIKEEP` 保命建筑处理（`LegalTarget=no` + `KeepAlive=yes`，
  > 外观是零售 SpySat 克隆）：观战者卖光图心基地后，46 没有可打目标，空中队转打其他家；
  > `ZAIKEEP` 让观战者留在局内。
  > 注意：**图外**建筑不进 `HouseTracking`/`game_alive` 判定，实机仍会判负；预置建筑 owner
  > 不能写 `Americans`（会被 `Skipping map Techno ... before constructor resolution` 丢弃），
  > 所以写成 `Neutral` 预置 + 0 秒 action `14`（换 owner，目标 `4475`=`player-at-slot-0`）
  > 转给观战者。8 张观战图已删除 `IronCurtain`/`IronCurtainStart`；
  > `build_maps.py --triggers full` 默认不再加永久铁幕（旧行为需显式 `--iron-curtain`）。
  > 因此观战者基地不再是 46 打不动的目标，飞机不会再锁在铁幕基地上盘旋；基地被打掉后靠
  > `ZAIKEEP` 继续观战。**不要把 anchor 放图外**，也不要再把预置 owner 写成 `Americans`。
  > 详见 `CHANGELOG.md`。

  所以：**ZEP/JUMPJET 队**走 `53` 集结 + `46` 打建筑；**ORCA 队纯 `0,<quarry>`**，没有 `53`、没有 `46`。
  BEAG 队（`0CB1CDEC-G` Nation Korea - 1）`Max=0`（:3393）—— `at_max_teams` 判
  `max_teams >= 0 && count >= max_teams`（`sim/team_script_vm.rs:1060`），**永远建不出来**，
  AITrigger 也过不了这道闸（`sim/ai_team_creation.rs:517`）。本 mod `Max=0` 的 5 支队里 5 支全是
  空军变体（H2 :2403 / M1 :2436 / E1 :2469 / Support :4779 / Nation Korea-1 :3393）。
- **更正 3b（`46` 的参数是编码过的）**：`argument` 的低 16 位是 BuildingType 序号、高 16 位是 mode
  （`actions.rs:3087-3088`）。decap 的三发是 `46,131074`=0x20002、`46,131097`=0x20019、`46,131372`=0x2012C，
  即 **index 2 / 25 / 300 + mode 2**；rulesmd `[BuildingTypes]` index 2 = `GAREFN`（炼油厂，
  `rulesmd.ini:1182`）。mode 2 是 `i32::MAX − distance`（`:3420`）= 全图**最近**的那一栋，
  而且只在敌方/非同盟/同盟被动户里挑（`actions.rs:3481-3483`）。

#### 3.3b `0,<quarry>` 对**飞机领队**到底扫什么（`0,1` 是空步）

`quarry_mask` 的每个值（`sim/combat/threat_mask.rs:40-53`）低位都是 0，所以全走**全图平扫**
（`greatest_threat.rs:1433 let flat = mask & 3 == 0;`）、距离闸门是 `ScanRange::NoCutoff`
（`threat_range.rs:342-352`、`greatest_threat.rs:2706`）。但**类别门**由
`flags_for(mask)`（`threat_mask.rs:169-187`）决定，而飞机不做类别位覆写（`:1832`），于是：

| 动作参数 | mask | `flags_for` | 飞机领队实际能扫到的类别 |
| --- | --- | --- | --- |
| `0,1` / `0,0` / `0,8` | 0 | **0** | **无 —— 空步**（`admits_class` 全拒，`threat_mask.rs:203-209`） |
| `0,2` / `0,6` / `0,7` / `0,9` / `0,10` / `0,11` | 0x20 / 0x1000 / 0x2000 / 0x800 / 0x8000 / 0x10000 | 0x40 | **建筑**（`mask & 0x1BA60 != 0`，`:177-179`） |
| `0,3` | 0x40 | 0x42 | 建筑 + 载具（`0x40 & 0x50 != 0` ⇒ `\|= 2`，`:183-185`） |
| `0,4` | 0x8 | 0x8000 | 步兵（`mask & 8` 那条，`:180-182`） |
| `0,5` | 0x10 | 0x2，平扫再 `walk.flags \|= 4`（`greatest_threat.rs:1974-1976`） | **载具 + 飞机**（`admits_class` 的 Unit / Aircraft 位） |

> 表由 `flags_for`（`threat_mask.rs:169-187`）与平扫的 `walk.flags |= 4`（`greatest_threat.rs:1974`）
> 推得，不是捕获结果。**关键结论**：ORCA 队脚本 `08A2135C-G` = `0,5`（全图锁**载具/飞机**）
> + `0,7`（全图锁**建筑**）+ `0,1`（空步）；ZEP 队 `ZAIATK-CY` = `46×3`（index 2/25/300 的
> **全图最近建筑**）+ `0,6`/`0,2`（建筑）+ `0,5`（载具/飞机）+ `0,1`（空步）。
> 所以「远处的孤立地面单位」**也**能由队伍脚本直接产生（不只是建筑、不只是还手）。

### 3.4 锁上之后不重评（这条同时解释「远」和「不打近的」）

- `sim/world/techno_ai/target_scan.rs:350-361`：被动索敌**只在 `Move`/`Guard`/`Harvest`** 三个任务跑；
  `Mission_Attack` 期间 `TargetingSlot::Skip`，完全不重评。
- `sim/world/techno_ai/common_body.rs:848 illegal_target_drop_step` 每 16 帧丢 `Illegal/Cant` 目标，
  但 **Ares 对 `Aircraft` 整段跳过**（**更正 4a**：`:873-881`，`rules.ares() && category == Aircraft` ⇒
  `return`；上一版写的 `:872-878` 偏了两行）。
- **更正 4b**：飞机被 Ares 跳过的**不止**这一处。Ares 的 `AACombat` 钩子让「丢掉高空飞行目标」
  这一步也整段跳过：`sim/world/techno_ai.rs:1344-1345`
  `let dropped = !rules.ares() && drop_airborne_target_step(...)` —— `Ares=yes` 时 `dropped` 恒 false。
  两句合起来 = 飞机锁上的目标**没有任何自动失效路径**。
- 飞机自己每 tick 只重测「目标是不是高空飞行物」（`common_body.rs:359-406`、`drop_airborne_target_step:366`）。

### 3.5 还手不设距离上限

- `sim/combat/world_fire.rs:929 retaliation_reaches`（**改后函数在 `:932`**）：零售 `:964-967` 是
  `if in_range || !human { return true; }` —— **非人类业主的还手判定恒真**，与距离无关。
  **本次修复后**同一判定移到 `:968-977`（`in_range` 先返回；电脑 + Aircraft + 键开 → false），
  人类分支的 `Sight` 判定仍在 `:978-987`。
- 命中后 `sim/combat/world_receiver.rs:2067-2068`：`retaliates && retaliation_reaches(...)` 成立就
  `override_mission_on_damage_response(...)`（= `Override_Mission(Attack)` 并锁定攻击者）。
- 再叠加 §3.4 的「飞机不丢目标」→ 被远处防空擦一下，就会锁着那个远处攻击者兜圈。
  `ORCA`/`BEAG` 明确 `CanRetaliate=no`（:10587/:10751），`ZEP`/`JUMPJET` 默认 yes。

### 3.6 空中特有的「去哪里」逻辑（不改索敌半径，但会掩盖症状）

- `sim/world/aircraft/idle_entry.rs`：没有 `Ammo` / `Ammo` 打空 → 找停机位、丢 `Target` 去 `Enter`；
  `AirportBound` 且没有可用 dock → 坠毁。
- `sim/world/aircraft/guard_mission.rs:129-151`：`ammo < type_ammo` 且无 radio contact → `Find_Docking_Bay`、丢 `Target`。
- `[General] CloseEnough`（`rulesmd.ini:58`）只用于**移动到达**（`movement/track_fresh.rs`、队伍脚本），不参与索敌。

## 4. 候选根因（2026-11-27 复核后重排）

**A. 队伍 focus —— 唯一能解释「上百格」的路径（保留，且升级为唯一活路）**
全队同一个目标、目标多为**建筑**、飞机长期停在 `Attack`。
`0,<quarry>` 与 `46` 都是**全图、无距离上限**（§3.3 / §3.3b），`finish_score` 还把负分钳成 1
（`greatest_threat.rs:583-587`）⇒ **距离从不排除，只降序**。对没有被动索敌的飞机，这是唯一的远目标来源。

**B. ~~`GuardRange=30` + `Aggressive` 队伍在 `Move` 上放行~~ —— 死路，撤回**
`passive_acquire_gate`（`target_scan.rs:444`，`is_foot` **含 `Aircraft`**，`:453-456`）的第 1 条
确实会让 `Move` 上的 `Aggressive=yes`、`Suicide=no` 队伍**绕过 `CanPassiveAquire=no`**（`:457-467`），
**但被放行的那次扫描本身是空集**（§3.1b：`greatest_threat.rs:1832` + `threat_mask.rs:169-187/203-209`
⇒ flags=0 ⇒ 类别门全拒；引擎注释自证于 `techno_ai.rs:1334-1339`，测试 `dock_cycle_tests.rs:531-577`）。
所以「飞机在航线上按 30 格重扫」**不会发生**。这条解释了「为什么改 `GuardRange` 没用」，
不能解释任何已观测现象 —— 若捕获里真的出现「目标在 30 格内、每架飞机不同」，那也不是这条造成的。

**C. 还手无距离上限 + 飞机不丢目标（保留，但只对 `CanRetaliate=yes` 的机型）**
`world_fire.rs:964-967`（**改后 `:968-977`**）的非人类恒真 → `world_receiver.rs:2067-2068` 的 `Override_Mission(Attack)`。
`ORCA`/`BEAG` 明确 `CanRetaliate=no`（`rulesmd.ini:10587`/`:10751`）⇒ **对机场机这条不成立**；
只有 `ZEP`/`JUMPJET`（默认 yes）走得到。
判据：目标恰是**最后命中它的单位/防空**。

## 5. 30 分钟判定树

| 观察 | 指向 | 下一步 |
| --- | --- | --- |
| 同一波的飞机锁**同一个**对象，且是建筑 | A | 看该队 TeamType 的脚本与 `46` 的参数；把 decap 脚本换掉/缩小 |
| ~~目标在 30 格内、每架飞机不同目标、目标在航线附近~~ | ~~B~~ | **B 已撤回（§3.1b）**：飞机扫不到东西，别按这个方向改 `GuardRange`/`Aggressive` |
| 目标就是刚打过它的防空/单位，且机型 `CanRetaliate` | C | 数据层压不了（这是引擎的「还手恒真」）；要么改引擎，要么接受 |
| 目标距离 >30 且既不是建筑也不是攻击者 | A 的变体 | 先补捕获，再回来看 §3.4 的「不重评」是否让目标停在历史某点 |

## 6. 复现与观测（命令都已 `--help` 验证过）

```powershell
# 无头捕获：机场机 + 基洛夫 + jumpjet 一起看（默认地图是 IceLake 1v7，要显式给本图）
python tools\aircraft_probe.py run --out "$env:TEMP\vera-air-1" `
  --map maps\SuperAI-FlatSnow-120-Center.yrm --ai 7 --ticks 6000 `
  --observe Computer1,Computer4,Computer6 --types ORCA,BEAG,ZEP,JUMPJET
python tools\aircraft_probe.py summary "$env:TEMP\vera-air-1"   # → summary.txt + timeline.csv（逐机 sorties / mission 变化 / KIA）

# 户级选敌（与本问题无关，但每局都该跑一次，排除「又被户级敌人误导」）
python tools\build_maps.py audit --src maps\SuperAI-FlatSnow-120-Center.yrm --setups "F:\Games\VERA20K\SkirmishSetups.ini"

# 规则/模组/地图能否加载
python tools\check.py --game-dir F:\Games\VERA20K --mod MassSkirmish
```

硬限制（踩过）：

- **捕获通道 `--ai` 最多 7**（`SKIRMISH_AI_SLOT_COUNT = 8−1`；`opponents.len() > 7` 会被判 `UnverifiedLegacy`，
  map-observe 要求 `AcceptedExplicitFixedBattle`）。119 户的实机现象只能靠游戏内观测。
- **更正 6a**：既有 `logs/aircraft-probe/` 里 **`JUMPJET` 与 `ORCA` 有捕获**，**`ZEP` 与 `BEAG` 是 0 条**。
  核过：`summary.txt`/`timeline.csv`（真正记录观测到的单位）里 `JUMPJET` 命中 6 个文件、`ORCA` 20 个文件，
  `ZEP`/`BEAG` 各 **0** 个文件（`BEAG`/`ZEP` 只出现在 `capture.json` 的规则/地图文本里，不是观测到的实体）。
  上一版把 `JUMPJET` 也列进「从未产出」是错的。查基洛夫必须重跑，并放宽 `--ticks`、确认 `--types` 含 `ZEP`。
- `tools/analyze_log.py` **不认飞机**（只认 4 个关键字 + 时间戳），事件日志里 `ORCA/ZEP/Sight/GuardRange`
  出现 0 次 —— 别指望从 `ra2.log` 里读索敌。
- 捕获有 128 MiB 硬顶；8 户 × 多兵种 × 3000 tick 会超顶失败（超顶时 capture.json 整份不落盘）。

## 7. 修法候选（分层 + 代价；2026-11-27 复核后重排）

| 层 | 动作 | 代价/风险 |
| --- | --- | --- |
| ~~数据层~~ | ~~`[ORCA]/[BEAG] GuardRange` 30 → 6–8；空中队 TeamType `Aggressive=no`；调 `TargetDistanceCoefficientDefault` / `EnemyHouseThreatBonus`~~ | **已证伪，不可行**（§3.1b）：飞机被动索敌是空集（`greatest_threat.rs:1832` + `threat_mask.rs:169-187/203-209`），`GuardRange` 只在环形扫描里被读（`threat_range.rs:342-352`），而飞机连扫描都拿不到候选；`Aggressive` 只决定那次空扫描跑不跑（`target_scan.rs:457-467`）。改这两个键**不改变任何目标** |
| ~~数据层~~ | ~~调 `TargetDistanceCoefficientDefault` 让远目标掉分~~ | **已证伪，不可行**：`0,<quarry>` 走 `ScanRange::NoCutoff`（`greatest_threat.rs:2706`），**距离项只影响排序、不参与准入**；而 `finish_score` 把负分钳成 1（`:583-587`）⇒ 系数再大也排除不了任何候选 |
| ~~队伍层~~ | ~~把空中队 decap 脚本换成近距索敌/巡逻脚本~~ | **部分不可行**：脚本层**没有半径参数** —— 动作参数只编码 `quarry`/`BuildingType 序号 + mode`（`actions.rs:3087-3088`、`threat_mask.rs:40-53`）。能做的只有「换掉/删掉 `0,7`、`46` 这些步」，代价是飞机**没有目标可用**（见 §8 第 1 条）。11-26 的 `handoff-aircraft*.md` 里「机场机保留零售脚本」是有意决定，别轻易推翻 |
| 地图层 | `AIHunt` 节奏、基地布局 | 只能改「去哪里」，改不了单位级索敌，**别指望它** |
| 引擎层（**本次采用**） | 新增 `[General] AIAircraftLocalThreat=`（默认 `no` = 零售）：开启后电脑 Aircraft 在 `Attack` 中每 16 帧把「远于自身 `Threat_Range(mode0)` 的实体目标」换成半径内最近的单位/步兵/建筑；同一键下电脑 Aircraft 还手只认 `in_range`。数据侧配 `[ZEP] GuardRange=12` | 要重建 exe；键开启后旧录像不同步、联机需同 exe；这仓库的引擎默认要与零售对齐，所以做成 VERA 键（照 `AINearestEnemy` / `AIMassTeamPhase` 的先例），默认关 |

## 8. 验收标准（2026-11-27 改写第 1 条）

1. **（更正 8a）** 捕获里每架 AI 飞机的 `Attack` 航段：**只要半径内存在威胁，目标必在半径内**；
   **半径内无威胁时保留队伍目标**（这是零售的空袭语义 —— 否则飞机会因为「附近没人」而永远无目标）。
   原文「目标距离 ≤ 该机型 `GuardRange`，不再跨半张图」**不可达**：飞机没有被动索敌（§3.1b），
   半径内没有候选时它只能二选一 —— 保留远目标，或者空手；而 `GuardRange` 对飞机根本不参与任何判定。
2. 同一空中队**不同时**奔同一个远处建筑（除非脚本明确要求集结）；
3. 被远处防空命中后，飞机**不会**长期锁着那个攻击者兜圈（或明确记录这是有意的零售行为）；
4. `python tools\check.py --game-dir F:\Games\VERA20K --mod MassSkirmish` 8 张图全过（实测 8 张，不是 7 张）；
5. 若动了规则：`mod/*/build-report.txt` 的 SHA 与产物一致，`tools/check_retail.py` 无新增违规。

## 9. 不要做的事 / 开放问题

- **不要**再回头查组队计时器、户级选敌、地图起点几何（§2）。
- **不要**把 `Sight` 当索敌半径（§2 最后一行）；`AirRange=` 键不存在，只有 `AirRangeBonus=`
  —— 而它是**单位段的键**（`reader.rs:586`），四型飞机都没有（§3.1 更正 1b）。
- **不要**再用 `GuardRange=` / `Aggressive=` / `Suicide=` 解释或修复「飞机锁远目标」（§3.1b）。
  这三者对飞机**不产生任何候选**；改它们只会让人以为修好了。
- 开放问题：
  1. 观测到的远处目标是**建筑**还是**单位**？两者都能由队伍脚本产生：`0,7`/`0,6`/`0,2`
     与 `46×3` 只认建筑，而 `0,5` 锁载具/飞机、`0,3` 锁建筑+载具、`0,4` 锁步兵（§3.3b 表）。
     因此「远处的地面单位目标」**不需要**用还手（C）解释；要区分 A 与 C，看该机 `CanRetaliate`
     与目标是否恰为最后命中它的单位。
  2. 那几架飞机是否刚被远处防空打过（C）？
  3. 119 户下「全队同一个 focus」是不是被 120 人图的地图尺度放大成了「上百格」（8 人图里同样机制只有几十格）？

## 10. 相关文档

- `VERA20K-src/docs/ai-aircraft-local-threat.md`（**本次新增**）：`[General] AIAircraftLocalThreat=`
  键的语义、默认=零售、代价、验证与回滚。
- `docs/handoff-aircraft.md`（11-26）：编队不全/不投弹；结论 `Full=no` 已撤回；机场机保留零售脚本。
- `docs/handoff-aircraft-report.md`（11-26）：用 `--tactical-capture` 复现，定位 `53` 集结步；两项未决需改引擎。
- `docs/ai-design.md` §2「空军索敌」：为什么 `GuardRange`/`Aggressive` 对飞机无效、新键如何生效。
- `docs/boundaries-and-lessons.md` §四.7：「飞机的被动索敌是空集」这条教训。
- `docs/ai-design.md:202-207`：`TargetDistanceCoefficient` 从 `-10` 改 `-0.4` 的原因（39 格钳 1 分 → 977 格）。
- `docs/boundaries-and-lessons.md:275`：「`GuardRange` 大于 `Range` 会让它追着打不到的目标转」。
- `docs/ai-tuning-playbook.md:1690-1716`：`GuardRange` / `Range` / `Sight` 三段各管什么。
- `CHANGELOG.md`：`AINearestEnemy`、`AIMassTeamPhase` 的两次修正、本次 `AIAircraftLocalThreat`，
  以及本次对 `Sight` / `AirRangeBonus` / 候选 B 的更正。
