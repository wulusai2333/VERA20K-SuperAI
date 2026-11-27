# 飞机编队与投弹：根因定位与修复报告

> 承接 [handoff-aircraft.md](handoff-aircraft.md)。本报告用**无头捕获**（VERA20k 自己的
> `--tactical-capture map-observe-v1`，不窗口、不改引擎）复现并定位了两个现象，
> 在**数据层**修掉了主因，并给出了必须改引擎才能继续的部分。
>
> 结论一句话：**主因不是 `Full=no`，而是「斩首脚本」第 0 步 `53`（到敌方基地外集结）
> 对飞机永远不完成**——4 架入侵者在敌方基地外悬停 3154 帧（约 70 秒）、零目标、零发射，
> 直到房屋失去最后一个工厂触发紧急 All-to-Hunt 才转为攻击。机场机队改回零售脚本后，
> 4 架同目标突击、各自投弹、返场补给、二次出击全部恢复。

---

## 1. 结论摘要

| 现象 | 判定 | 证据 |
| --- | --- | --- |
| A 飞到目标上空不投弹 | **主因：`ZAIATK-CY` 的 `53`（集结）步对飞机不完成，脚本永远到不了攻击动作** | 修复前 4 架 ORCA 在 1377–4531 帧悬停于 (156,189)，mission 在 7(Enter)/2(Move) 间循环，`ammo=1` 一直未掉；直到 4531 紧急 All-to-Hunt 才在 4800+ 帧首次开火 |
| A 的第二个成因（场景相关） | 敌方没有可打的建筑时，`46`（打三阵营建造厂）与 `0,x`（打 quarry）都会立即“完成”，整支队伍空手返航 | 1 AI 且观察者未展开基地车的捕获里，5 架 ORCA 全程零发射 |
| B 只起飞 1–2 架 | **不是 `Full=no`**。两个真实机制：① 飞机生产完成后约 55 帧自行离坪进入 AreaGuard 悬停（队伍还差 3 架才成队），② 斩首脚本把整队拉到敌方基地外悬停，看起来像零星飞机飞出去 | 4 架 ORCA 的离坪时刻固定为“出厂 + 55 帧”（777/833/889/945），而成队后的第一条 `Move/Attack` 是 948；`Full=yes` 对照逐帧完全一致 |
| 地图事件（All to Hunt） | **不是主因**；1 秒间隔的 AIHunt 变体对 Computer1 的飞机逐事件零影响 | 见 §4.4 |
| 上游仓库 | 无对应 issue；相关机制已修（#2500 攻击锁存、#1111/#1232 队伍给飞机下目的地、#3054 四机端到端），#1439 确认“飞机队卡集结点”是原生行为 | 776 条 issue 全量检索 |

---

## 2. 复现手段（新增，只读观测）

`tools/aircraft_probe.py`：

```powershell
# 跑一次无头捕获（1 观察者 + 7 AI，用真实 AI 对手做目标）
python tools/aircraft_probe.py run --out logs/aircraft-probe/ai7-script `
  --map maps/SuperAI-IceLake-1v7-NoOre.yrm --ai 7 --ticks 5000 --no-observer-mcv

# 把 capture.json 压成逐机时间线与摘要
python tools/aircraft_probe.py summary logs/aircraft-probe/ai7-script
```

- 直接调用 `vera20k.exe --mod MassSkirmish --tactical-capture map-observe-v1`，
  `cwd=F:\Games\VERA20K`；**不走** `VERA20K-src/tools/map_observation.py`（它不传 `--mod`，
  且本仓库不允许为观测改引擎）。
- 观测字段全部来自生产代码：`in_limbo`、`cell`/`physical_leptons`、`mission.effective`、
  `target`、`foot.ammo_2fc`、`health`、`missing_actor_ids`。
- 硬限制：捕获只接受 **≤7 个 AI 对手**（`SKIRMISH_AI_SLOT_COUNT=7`，见
  `match_bootstrap.rs` 的 `classify_startup_session`），所以 120 图 12 AI 无法直接捕获；
  1v7 图 7 AI 已能复现全部机制。
- 采样预算 100k；观察类型越多/帧数越长越容易超预算（超了报
  `observation exceeds sample budget`）。当前默认只观察 `ORCA,BEAG,ZEP,JUMPJET`。

---

## 3. 根因分析（源码证据）

### 3.1 `ZAIATK-CY` 的第 0 步对飞机不完成

`mod/MassSkirmish/aimd.ini` 的 `[ZAIATK-CY]`（构建脚本
`tools/mass_skirmish_aimd.py:24-35`）：

```
0=53,0        ; 到敌方基地外集结
1..3=46,...   ; 打三阵营建造厂
4..7=0,x      ; 打 quarry
8=49,0        ; 进攻（成功标记）
```

- `53` = `team_action_gather_at_enemy_base`（`src/sim/team_script_vm/actions.rs:2917`）：
  只在 `first` 帧找集结点，然后**每帧** `team_coordinate_move`；完成条件是
  `found && finished && team.formed`（`actions.rs:2626-2632`），而 `finished` 要求
  每个成员的 NavCom 都落在目标格上（对飞机还要求 `aircraft_on_it`）。
- 飞机是悬停的：到达集结格后 NavCom 与当前格反复错开，`finished` 不成立，动作不前进；
  成员自己的 idle/Enter（返场）又不断把 mission 抢回去，于是 **Enter(7) ↔ Move(2) 循环**。
- 捕获实证（修复前，`logs/aircraft-probe/ai7-base`，ORCA 275）：
  `777` 离坪 → `948` Move 到 (156,189) → `1377` Enter 14 帧 → `1391` Move →
  每约 875 帧重复 → `4531` Hunt（紧急 All-to-Hunt）→ `4532` Attack 目标 93 →
  `4875` 才第一次 `ammo 0`。**3154 帧（≈70 秒）里零目标、零发射。**

### 3.2 为什么 `Full=yes` 是死键（交接文档 §3.1 的结论要撤回）

- `Full=` 全引擎只有一处读取：`src/sim/team_script_vm/registry_install.rs:193`，且只被
  `reinforcements.rs:743,756,818,868` 用于**增援生成**（空投/舱位满载判定）。
- 普通队伍的门槛是 `full_strength = total == desired`（`team_ai.rs:340-343,369`），
  `formed` 只在 `full_strength || forced_active` 时置位（`team_ai.rs:224`）；
  `forced_active` 只由增援生成路径写（`reinforcements.rs:783`），AITrigger 建的队拿不到。
- 实测：把两支活动机场队改成 `Full=yes` 后重跑同一 seed/地图/帧数，四架飞机的
  离坪、开火、阵亡帧**逐事件完全一致**（`ai7-full` vs `ai7-script`）。
  → 交接文档 §3.2 建议的第一个实验是无效实验，不要再做。

### 3.3 为什么会出现「1–2 架先起飞」

- 飞机出厂后约 **55 帧**自行离坪（`exit_aircraft` 把飞机 unlimbo 到停机位并 dock，
  `production_queue.rs:1167-1265`；随后 Unlimbo 的 idle 使命把它放飞成 AreaGuard）。
- 队伍要**正好满员**才 `formed`，所以第 1–3 架已经在基地上空悬停时，队伍还没开始执行脚本。
  实测离坪 777/833/889/945（间隔 56 帧），成队后的第一条命令在 948。
- 叠加上 §3.1 的悬停，就让“零星飞机飞出去、不投弹”这个观感成立。
- `Prebuild=` 在 VERA20k 里**没有读取者**，所以“让 4 架在坪上等齐再一起走”没有数据层开关。

### 3.4 场景相关：没有目标时整队空手返航

`46` 只在“首次进入 + 队里还没有 mission target”时找一次目标
（`actions.rs:2917-2955`）；找不到就 `advance_pending`，后续 `0,x` 同样立即完成，
最后 `49` 结束脚本。1 AI + 未展开基地车的捕获里（`base-1v7`）就是这样：5 架 ORCA 全程
零发射。这解释了“有时候完全看不到投弹”。

---

## 4. 对照实验（同 seed / 同地图 / 同帧数，一次只改一个变量）

| 实验 | 改动 | 结果 |
| --- | --- | --- |
| E1 基线 | 现行 `mod/MassSkirmish`（斩首脚本） | 4 架全程悬停；首次开火 4816–4915 帧；从未返场（`ai7-base`） |
| **E4 修复** | **机场机队保留零售脚本**（`08A2135C-G` / `0CB13B4C-G`） | **948 帧 4 架同时收到 Attack、同一目标 118；1356–1387 帧全部投弹；275/297/314 在 1421–1579 被击落；339 存活并二次/三次出击（3184、4532 帧各投一发）**（`ai7-script`） |
| E3 死键验证 | 两支活动机场队 `Full=yes` | 与 E4 逐事件一致 → `Full` 无效（`ai7-full`） |
| E2a 地图事件 | AIHunt 间隔 10 秒 | 与对照逐事件一致（`ai7-hunt10s`） |
| E2b 地图事件 | AIHunt 间隔 **1 秒** | 仍与对照逐事件一致（`ai7-hunt1s`）；但两次变体的 `deterministic_state_hash` 与对照不同 → 触发器确实执行了，只是没有落到被观察的 Computer1 |
| E5 弹药 | 未做 | 修复后每架每 sortie 已能稳定投出 1 发；`Ammo/Burst` 属官方数值，按交接文档约定未动 |

**120 图复核（`map120-ai7`，7 AI，6000 帧）**：Computer1 的 4 架 ORCA 在
1442/1498/1554/1610 帧离坪，全部拿到同一目标（Entity 154），**1727–1733 帧（6 帧内）
四架同时投弹**；随后转向第二个目标 1893，2866/2876 帧在 120 图的防空火力下全数被击落。
即：用户实际使用的 120 图上，“4 架成队、同目标、几乎同时投弹”已经成立。

---

## 5. 修复（数据层，已落地）

`tools/mass_skirmish_aimd.py` 的 `assign_attack_scripts()`：机场型飞机队伍
（TaskForce 含 `ORCA`/`BEAG`）**不再被套上 `ZAIATK-CY`，保留零售脚本**；
并在 `assert_aimd()` 增加守卫：任何含 `ORCA`/`BEAG` 的 TeamType 若 `Script=ZAIATK-CY`
则构建失败，防止回归。

产物与验证：

```
TF=134 Team=165 Script=89 Trigger=182
kept retail scripts on 6 airport-aircraft teams: 09B50C8C-G, 0CA7122C-G,
  0CAC9EFC-G, 0CACFEFC-G, 0CB1CDEC-G, 0CB246CC-G
assigned ZAIATK-CY to 125 teams
```

- `0CAC9EFC-G`（4×ORCA）→ `Script=08A2135C-G`（Allied Harrier Vehicle Attack）
- `0CB1CDEC-G`（4×BEAG）→ `Script=0CB13B4C-G`（Allied Harrier Attack）
- 重建幂等（两次构建 `aimd.ini` sha256 相同：`0CB20B1D…`）；
  `tools/install.py --mod MassSkirmish --no-maps` 后与仓库逐字节一致；
  `tools/check.py --only-map SuperAI-IceLake-120-NoOre.yrm` → `all maps OK`（starts=120）。

地面队伍、MCV 队、超武队、运输队的脚本分发不变。

---

## 6. 停手项：必须改 VERA20K 源码才能继续的部分（未执行）

以下两项都需要**改引擎并自建 `vera20k.exe`**，按用户约束**已停手、未改一行源码**：

1. **4 架在停机坪等齐再一起起飞（严格编队起飞）**
   - 现状：飞机出厂 55 帧即离坪，队伍随后才成队。
   - 数据层无解：`Prebuild` 无读取者；`Full` 只服务增援；`TeamClass::AI` 没有
     “AirportBound 成员留坪等成队”的分支。
   - 若要改：在队伍未 `formed` 时把机场型成员留在 dock（或给 `Prebuild=yes` 补读取者），
     属引擎语义变更，需要先确认与 gamemd 的一致性，再动 `team_ai.rs` / `production_queue.rs`。

2. **All to Hunt 只打空闲单位（`IdleOnlyAllToHunt`）**
   - 引擎源码 `F:\Games\VERA20K-src` HEAD `b5562154b` 已有两提交实现该开关
     （`[General] IdleOnlyAllToHunt=`，默认关；`house_strategy.rs:419-560`）。
   - **但安装版 `vera20k.exe`（2026-11-24 构建，0.4.1）里没有这个字符串**，开关不在游戏里；
     `docs/ai-tuning-playbook.md:123-125` 也记录该分支实机未改善、已回退。
   - 且本报告 §4.4 显示：地图 AIHunt 对机场机队本来就没有可观测影响，
     **优先级应低于上面第 1 项**。

---

## 7. 复现与验收命令

```powershell
# 1) 构建 / 安装 / 加载校验
python tools/build_mass_skirmish.py --rules-dir F:\Games\red2 --out mod\MassSkirmish --profile stage1
python tools/install.py --game-dir F:\Games\VERA20K --mod MassSkirmish --no-maps
python tools/check.py --game-dir F:\Games\VERA20K --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm

# 2) 无头观测（修复后应看到：4 架同一目标、各自投弹、返场/击落）
python tools/aircraft_probe.py run --out logs/aircraft-probe/recheck `
  --map maps/SuperAI-IceLake-1v7-NoOre.yrm --ai 7 --ticks 5000 --no-observer-mcv
python tools/aircraft_probe.py summary logs/aircraft-probe/recheck
```

验收判据（`ai7-script` 已满足）：

- 成队后 4 架在**同一帧**拿到同一个 `target`（948 帧 → Entity 118）；
- 每架每 sortie `ammo 1→0` 且时间窗集中在 30 帧内（1356–1387）；
- 有返场/补给或战损，不出现“70 秒悬停零发射”；
- `check.py` 退出 0。

---

## 8. 未覆盖 / 风险

- **BEAG（韩国黑鹰，`0CB1CDEC-G`）**：保持零售脚本 `0CB13B4C-G`，但本机捕获用的是
  美国 AI，未实机观察；它额外带 `Reinforce=yes`/`LooseRecruit=yes`。
- **8 架队（ZEP 基洛夫 / JUMPJET 火箭兵）**：捕获窗内没有生产出来，未验证；
  它们仍用 `ZAIATK-CY`（`53` 对地面/悬浮单位是正常语义）。
- **12 AI / 120 图的实机行为**：捕获通道最多 7 AI；已用 120 图 + 7 AI 复核
  （`map120-ai7`：4 架同目标、6 帧内齐射、30 秒后被防空打光）。目标密度更高时
  “目标先死→返航”的比例会更高（§3.4）。
- **All to Hunt**：地图触发确实执行（状态 hash 变化），但没有落到被观察房屋；
  长局里对空军的影响仍未量化，建议后续用 120 图 + 更长的捕获窗口复核。
- 捕获依赖 GPU（隐藏窗口回读）与 `contract.v2.json`；换 exe/合约版本会让捕获拒绝启动。

---

## 9. 文件清单

- 新增 `tools/aircraft_probe.py` —— 无头捕获 profile 生成、运行、逐机时间线/摘要、
  地图变体（去 AIHunt / 改 AIHunt 间隔）。
- 修改 `tools/mass_skirmish_aimd.py` —— 机场机队保留零售脚本 + `assert_aimd` 守卫。
- 重建 `mod/MassSkirmish/aimd.ini`、`build-report.txt`（已安装到 `F:\Games\VERA20K`）。
- 证据目录 `logs/aircraft-probe/`：`ai7-base`（基线）、`ai7-script`（修复）、
  `ai7-full`（Full 死键）、`ai7-hunt10s`/`ai7-hunt1s`（地图事件）、`base-1v7`（无目标场景）。
- 上游调研与引擎语义的完整出处见本报告 §3 与 §1 表格中的 `文件:行`。
