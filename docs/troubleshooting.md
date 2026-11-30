# 常见问题

## 模组

### 模组列表里没有「超级AI」

- 装完后必须**完全退出游戏再启动**，模组目录只在启动时扫描。
- 确认 `<游戏目录>/Mods/SuperAI/mod.ini` 存在，且 `[Files]` 指向的三个文件都在。
- `mod.ini` 的路径是相对模组目录的，不要把文件再套一层文件夹。

### 选项里有模组，但规则没变

- 用无窗口探针确认加载来源：

```bash
vera20k.exe --probe --ra2-dir "<YR 数据>" --mod SuperAI
```

看 `rules_parts.files` 里 `rules` / `ai` 的 `source` 是否为 `SuperAI`。
- 检查 `config.toml` 是否还有 `mod = "SuperAI"`，或者模组菜单里是否选中。
- Ares 必须是 **Auto** 或 **On**，否则 `AIBuildCounts` 等键会被忽略。

### AI 行为像原版，模组好像没生效

先看 `F:\Games\VERA20K\logs\ra2.log` 里有没有这一行：

```text
WARN vera20k::app::mods] Mod MassSkirmish did not finish its last start; playing without it once
```

- 这是引擎的保护，不是模组坏了：上一局**崩溃/强杀**会在 settings 目录留下 `mod-start.txt`
  （游戏根目录 `F:\Games\VERA20K\mod-start.txt`），下一次正常启动就会**只跳过这一次**，
  并顺手清掉记录。日志里此时加载的是零售 INI（`rulesmd.ini … from expandmd01.mix`、
  `aimd.ini … from ra2md.mix`）。
- 处理：**再启动一次游戏**即可（记录已清）。想立刻确认就删掉那个 `mod-start.txt`。
- 验证模组真的生效（MassSkirmish 的字节数与零售不同）：

```text
Mod in use: Mass Skirmish AI 0.1.0 (…\Mods\MassSkirmish)
Loading rulesmd.ini (742090 bytes) from loose:…\Mods\MassSkirmish\rulesmd.ini
Loading aimd.ini (143074 bytes) from loose:…\Mods\MassSkirmish\aimd.ini
```

零售是 `aimd.ini 138538 bytes from ra2md.mix → localmd.mix`；看到零售那行就说明这次没加载模组。
`tools/aircraft_probe.py run` 在捕获前后会检查这个记录并打印 `WARN`，避免把“跳过模组”误判成 AI 回退。

### 启动时报 Ares 相关错误

模组声明了 `[Extensions] Ares=yes`，但引擎或数据不完整时可能拒绝加载。
把 Ares 设为 `Auto`，确认游戏数据里有完整的 `rulesmd.ini` 等文件。

### 三个核弹超武里有两个显示成 `MISSING:'NAME:…'`

说明模组的 `ares.csf` 没被读进来。`UIName=` 是 CSF 标签，标签查不到引擎会**照字面**画
`MISSING:'NAME:…'`，不会回退到别的文字。

- 确认 `<游戏目录>/Mods/SuperAI/ares.csf` 存在（`install.py` 会整目录复制；手动装漏了它就会这样）；
- 确认这是 **Ares 游戏**（`VERA.INI` 的 `Ares=Auto` 或 `On`）：只有 Ares 游戏才追加
  `ares.csf`/`ares_<语言>.csf`/`stringtableNN.csf`；
- 看启动日志里的这一行，`supplements` 为空数组就是没读到：

```text
Loaded CSF string table: ra2md.csf; supplements=["ares.csf"]
```

- 用 `python tools/check.py --game-dir "<游戏目录>"` 的 `sidebar names` 一项比对安装文件与仓库是否一致；
- 不要试图用 `UIName=NOSTR:文字`（那是 Ares 的前缀写法，VERA20k 没实现，只会显示
  `MISSING:'NOSTR:…'`）。

## 对局

### 玩到一半游戏闪退（0xC00000FD）

先分清“闪退”还是“卡死”：看 Windows 事件查看器 → Windows 日志 → 应用程序，
找 `Application Error`（来源 `vera20k.exe`）。

- 异常代码 **`0xC00000FD`** = 栈溢出（STATUS_STACK_OVERFLOW），不是内存/显卡问题；
  VERA20k 0.4.1 里已确认有一条**飞机 dock 握手**的同步递归环，120 人 + 多 AI 时可能触发。
  细节、符号化栈和补丁草案见 [vera20k-crash-2026-11-26.md](vera20k-crash-2026-11-26.md)。
- 崩溃后系统会留 dump：`%LOCALAPPDATA%\CrashDumps\vera20k.exe.<pid>.dmp`。
  用本仓库的工具直接符号化（不需要 WinDbg）：

```powershell
python tools/crash_symbolize.py --dump "$env:LOCALAPPDATA\CrashDumps\vera20k.exe.<pid>.dmp" --top 12 --exact --stack-order 25
```

它只读 dump 与 `vera20k.pdb`；**exe 与 pdb 必须来自同一次构建**（本机安装版与
`F:\Games\VERA20K-src\target\release\vera20k.exe` 的 SHA256 相同才可用）。
同时保留 `F:\Games\VERA20K\logs\ra2.log`（崩溃前的最后一段是最关键的现场）。

- 临时规避：把同屏 AI 数降到 7–8；崩溃报告请附 dump 路径与 `ra2.log`。

### 一进地图就游戏结束

99% 是玩家出生点没有空间放基地车：

```text
Failed to seed session MCV 'AMCV' for Computer1 at waypoint 0 (2,4)
```

- 本地遭遇战：确认自己坐 **Start 1**，并且 **快速游戏 = 关**。
- 自建地图：0 号位至少留 3×3 的空地，不要放在填充区角落。
  推荐放在可玩区下方 3 格（本项目的做法）。

### 没有全图视野

- 地图自带 `RevealAll`，开局 1 秒后生效；如果没亮，按 Enter 输入 `/spysat`。
- `/spysat` 需要 `VERA.INI` 的 `SkirmishCheats=yes`。
- 普通对战地图没有 `RevealAll`，只能靠建造厂的 `SpySat=yes`（展开基地后生效）。

### 基地车没有铁幕

- 铁幕只覆盖 0 号位周围 3×3；把 MCV 开走就没了，开回来会重新套上。
- 只有带 `IronCurtain` 触发器的地图才有这个效果（Ice Lake、Flat 30/120）。

### AI 中后期还是堵在基地

- 本图包 2026-11-29 起**不再带 `AIHuntAll` 定时器**（原因见下一节「坦克碉堡」）。
  堵基地的代价是刻意接受的：进攻改由队伍阶梯（`ZAI-WF-*` / `ZAIATK-CY` 等）持续驱动，
  不再有每 5 分钟一次的全军出击。
- 确认 AI 之间是 FFA（队伍关闭），否则它们会结盟、没有敌人可打。

### 坦克碉堡里的盖特不开火 / 碉堡被打爆后走开

**现象**：盖特（`YTNK`）进了坦克碉堡后不还击；碉堡被打爆，它一出来就朝一个方向走。

**原因**：地图的 `AIHunt*` 触发器每 5 分钟按户执行 `All_To_Hunt`（动作 6）：把本户**所有在图上、
不在 limbo** 的单位移出队伍并 `Queue_Mission(Hunt)`。碉堡 occupant 不是 limbo，也被一起送去
`Hunt`；`Hunt` 的索敌 mask 0 **没有距离上限**，会锁定全图目标，而碉堡里不能移动——于是它
「锁着射程外的目标干等」，不移动也不开火；碉堡没了以后，它按 `Hunt` 的目标走向那边。
**本图包 2026-11-29 起已移除这些触发器**（`build_maps.py nohunt`，见 [map-format §5.4](map-format.md)）。

**证据**（诊断构建实测，`<游戏目录>/logs/ra2.log` 的 `[TB]` 行）：一局 42 次入座全部 `Guard`、
`target=None`；随后 39 辆分两波转成 `Hunt`，状态全是 `target=Some(远处实体) + acquired=false +
fire_error=Range`，3 辆保持 `Guard`。两波在 frame≈4800 与 9540，正好是 5 分钟定时器的两轮。

**残留的引擎路径**：AI 被打到没有工厂（last legs）时，引擎仍会调用一次 `All_To_Hunt`；那属于
原版行为，本模组不改引擎。若再见到同样现象，先确认图是不是旧版、仍带 `AIHunt*` 的那种。

**如果还想临时关掉引擎 last-legs**：规则 `[General] AIAllToHunt=no` 只关这一条路径，且会打开
Phobos 模式；地图触发的动作 6 不受它影响。

### AI 不铺建筑 / 只造电厂

先分清是「计划里没有」还是「计划里有但没落地」。用日志判，不要靠眼看：

```bash
python tools/analyze_log.py --log "<游戏目录>/logs/ra2.log" --session last
```

- **战车工厂/高科/维修厂首次出现的序号很靠后**（闸门是 ≤25%）：太多建筑被塞了
  `AIBuildCounts`，副本被随机撒到整张计划里，把后期建筑挤到队尾。本模组只给 6 个
  生产建筑（兵营/战车工厂），其余类型不写这个键。
  见 [ai-tuning-playbook.md §1.2](ai-tuning-playbook.md#12-按难度给数量冷酷-3-兵营-5-战车工厂26-起)。
- **某种建筑一次都没出现**：先查它的 `AIBuildThis`。原版把不少类型设成 `no`，
  那它们永远进不了计划，和钱、科技等级无关。
- **防御数量远少于计划数**：正常。防御节点找不到前置已满足的类型时会被**直接删除**，
  不是延后。看日志里的实际落地数（本模组已关闭围墙，所以不会再有围墙抢占）。
- **AI 在造围墙 / 基地被墙堵住**：本模组已把 `AIPickWallDefensePercent` 设为 `0,0,0`，
  AI 不可能造墙。如果你改成非 0 想恢复，注意 `tools/build_mod.py` 的 `assert_no_walls`
  会阻止构建 —— 那是有意为之。见
  [ai-tuning-playbook.md §11](ai-tuning-playbook.md#11-围墙全部关掉26-起)。
- **只改 `[AI]` 里的 `WarRatio` / `DefenseLimit` / `RefineryLimit` 没反应**：那些是死键，
  引擎根本没有读取者。完整清单见
  [ai-tuning-playbook.md §1.5](ai-tuning-playbook.md#15-死键清单)。
- **基地在约 70 栋时停下**：检查 `AIBaseSpacing` 是否被改成 2。
- **同一格反复放同一个建筑**：只有 Yuri 的矿场会这样，原因见
  [ai-tuning-playbook.md §4](ai-tuning-playbook.md#4-yuri-的矿场为什么自己复制自己)。

### AI 不造基地车 / 不扩张

**先说结论：引擎有这样的路径，2.2 起这条路径已经打通。**
数据里备好了 3 条「本户拥有 0 座建造厂」的 AI 触发器和 3 支 `Max=1` 的 MCV 队伍
（脚本 `043F23CC-G` = 找空地 + 展开）；真正把它堵死的是原版给三个维修厂标了
`AIBuildThis=no`，而基地车的前置正好是维修厂：

```ini
AMCV Prerequisite=GAWEAP,GADEPT
SMCV Prerequisite=NAWEAP,NADEPT
PCV  Prerequisite=YAWEAP,YAGRND
```

模组把 `GADEPT`/`NADEPT`/`YADEPT` 改成 `AIBuildThis=yes`，AI 才可能造出维修厂、进而造出基地车。

如果仍然看不到扩张，按顺序排查：

1. **维修厂有没有落地**：`analyze_log.py` 会在末尾列出「没有维修厂的房主」。
   一个都没有的话，先解决维修厂（前置是战车工厂 + 建造厂）。
2. **AI 有没有战车工厂**：产 MCV 需要在线战车工厂；被拆光就无解。
3. **MCV 是不是展开了但被拒**：日志里搜 `MCV deploy blocked at origin`
   （`world_spawn.rs` 的 `deploy_mcv` 在 `can_place_building_at` 失败时打印）。
   一局出现几十次很正常——基地太挤，4×4 空地不够。这跟「不造 MCV」是两个问题。
4. **建造厂被拆后 AI 是不是完全不动**：没有建造厂就不能造任何建筑，
   这时唯一的活路就是战车工厂产 MCV。第 1、2 步任一不满足，这一局就结束了。

> 不要为了让 MCV 触发器「更优先」把权重调到 5000：在这个引擎里那是「接管抽签」的标记，
> 会把其它所有触发器清掉，结果是这支 AI 完全不进攻。见
> [ai-tuning-playbook.md §5](ai-tuning-playbook.md#5-触发器权重-5000-是接管标记不是加强)。

### AI 有超武却不发射

ForceShield 这类**不用选目标**的超武由 AI 自动使用；核弹/闪电这类**打敌人**的，
2.7 起已能正常开火。若某个超武仍不放，先看它是「打敌人」还是「帮自己」：

| 超武要的效果 | 正确 `SW.AITargeting` | 选错的后果 |
| --- | --- | --- |
| 炸敌方空地（核弹/闪电/心灵/基因） | `offensive_cell_clear` | — |
| **罩住自家有部队的格子**（铁幕） | **`defensive_cell_set`** | 用 `*_cell_clear` 会在自家找**空地**去罩 → 一发不放 |
| **传送自家部队到敌方有东西的格子**（超时空） | **`offensive_cell_set`** | 用 `*_cell_clear` 挑敌方空地当落点 → 空转 |

`cell_clear` = 空格子，`cell_set` = 格子里有东西；`offensive` = 敌方地盘，`defensive` = 自家地盘。
作用于自家单位的还要 `SW.AffectsHouse=yes`。

排查顺序（**每次只改一个值**）：

1. `RechargeTime` 是**分钟**（`10` = 十分钟），确认它真的充满了；
2. 铁幕：`defensive_cell_set` → `defensive_cell_set,attacked` → `attacked`；
3. 超时空：`offensive_cell_set` → `defensive_cell_set` → 放弃（两段式超武，可能本就无解）；
4. `SW.RequiresTarget=yes` 试着去掉；
5. 确认超武建筑在不在、有没有断电：`[NAMISL]`/`[YAPPET]` 这类 `Powered=true`，断电不涨充能。

词表与回退阶梯见
[ai-tuning-playbook.md §13](ai-tuning-playbook.md#13-超级武器ai-为什么充满不放)。

> 别去调 `AISuperDefenseProbability` / `AISuperDefenseFrames` / `AISuperDefenseDistance`：
> 零售注释写明它们**只管 ForceShield**，改了不会让核弹开火。

> **不要试图用工具"验证"某个 `SW.*` 键是否生效**：2.9 实测过三条路都不行 ——
> `--probe` 的 `rules_digest` 是文件哈希（改注释就变）、引擎对非法值/未知键
> **一律静默接受**（`SW.TotallyBogusKey=1` 也不报错）、录像只存玩家指令。
> 详见 [ai-tuning-playbook.md §13.1.2](ai-tuning-playbook.md#1312-三个无头判定器全部失效29-实测记录)。

### 集束炮艇不开花 / 只炸出一个小坑 / 看不到子弹

- **子弹只在母弹落点原地爆 / 看不到子弹飞出去**：①`ROT>0` 的子弹出膛速度被归一化成
  1 雷普顿/帧，必须在子弹丸写 `Acceleration=`（默认只有 3）并把子武器 `Speed=` 调大
  （本模组 `800` / `250`）；②分裂中心默认是**母弹落点**，要让子弹飞离落点必须
  `AroundTarget=yes`，再让母弹的 `BallisticScatter` 把落点甩远；
- **第一道门：子武器没被任何 TechnoType 武器槽登记**。仅靠 `AirburstWeapon=` 命名的武器会在
  **Weapon 扫描之后**才被分配，段永远读不到（`damage=0`、`projectile=None`）→ 一颗子弹都不出。
  必须再挂一次：`Secondary=<子武器>`（本模组就是这么做的，子武器 `Range=0` 所以不会真开火），
  或 `DeathWeapon=`。**自检**：启动日志 `RuleSet loaded: ... N projectiles` 里的 N，
  挂上之后应该 +1（子弹丸第一次被读入）；不 +1 就是没生效；
- **第二道门：子子弹丸没有 `ROT`（不是追踪弹）**。空气爆给出的出膛速度几乎是**竖直向下**，
  引擎只对 `ROT > 0` 的弹体重新瞄准，弹道轨迹（`Arcing`）永不重瞄 → 子子弹全部在母弹落点原地
  炸掉，正好埋在母弹的爆炸里。子子弹丸要照零售 `[ClusterBits]`：`Arm=2` + `ROT=60` +
  `Proximity=yes` + `Ranged=yes`，**不要 `Arcing`**；
- **先看弹丸段**：`Airburst=yes` 必须配 `AirburstWeapon=`，**缺了引擎整段静默不分裂**（不报错）；
  且被指向的子武器**必须带 `Projectile=`**，否则连一颗子弹都不发；
- **颗数不是 `Cluster=` 管的**：不带 `Splits=` 时引擎根本不读它，颗数 = `AirburstSpread=` 半径内
  的地图格数（1.0→5、1.5→9、2.0→13、3.0→29、4.0→49）。想让环更大就调这个半径；
- **子弹一落地就闪白 + 地图整体变暗/变亮**：弹头用了零售 `[NUKE]` 这个名字，换成克隆段
  （`ZAINukeMissileWH` / `ZAINukeWH`）；
- **开火时掉帧**：半径开了太大。每 +1 格 ≈ 颗数 ×2；本模组断言把 `AirburstSpread` 钉在 1.0–3.0；
- 想让一颗子弹再分裂一次？**不要**：子级带 `Airburst`/`Splits`/`ShrapnelCount` 会指数级增长，
  构建期断言会直接拒绝。

### AI 建筑被打掉了却不重建

「打掉就重建」是引擎原生的节点重规划，不需要触发器，但**按类型分档**：

- 电厂、所有有武器的建筑（碉堡/光棱塔/爱国者…）、贴着自家建筑的围墙
  —— **本来就立即重建**，不需要配置；
- 兵营、战车工厂、高科、维修厂 —— 受 `AIRestrictReplaceTime` 限制。
  模组设为 **`0`**（不限制），所以它们也应立即重建；
- 如果发现不重建，按下面顺序查：

1. `AIRestrictReplaceTime` 是不是被改回了非 0 的值。
2. 那种建筑**有没有进过基地计划**：从没规划过的类型永远不会补
   （`AIBuildThis=no` 的类型进不了计划）。
3. 是不是**没有建造厂**：没有建造厂时引擎什么都不造，只能等基地车。
4. 连续 4 次选址失败后节点会被**删除**（`MaximumBuildingPlacementFailures=3`），
   此后那种建筑不会再补 —— 基地被围死时会看到这个现象。
5. 想量化验证，用重建事件报告：

```bash
python tools/analyze_log.py --log "<游戏目录>/logs/ra2.log" --session last --rebuilds
```

> 注意：建筑**丢失**本身不写日志，所以这个报告是「同一类型隔一段时间又在别的格子出现」
> 的代理指标，有噪声，要连同闸门报告一起看。

### AI 建满基地却不造兵、不进攻

**先查这一条**，它比任何触发器权重问题都常见：

```ini
UseMinDefenseRule=no
MinimumAIDefensiveTeams=0,0,0
```

模组把所有非 MCV 队伍都改成了 `IsBaseDefense=no`（没有守家队类型）。
如果这时把 `UseMinDefenseRule` 设为 `yes`、`MinimumAIDefensiveTeams` 设为非零，
引擎会要求「先有 1 支守家队才允许组队」，而守家队永远不存在 ——
于是 163 条触发器全部被拒：AI 不组队、不造兵、不进攻，但基地照常建造，
日志里**没有任何报错**。2.2 就这样静默失效过一整轮。

排查顺序：

1. `aimd.ini` 里有没有 `IsBaseDefense=yes` 的队伍类型？没有就该是上面的设置。
2. 再查 `TotalAITeamCap` 是否为 0，或 `RatioAITriggerTeam` 是否被地图改小。
3. 仍不正常就查触发器权重：**任何队伍若权重 ≥ 5000，会接管整次抽签**，
   而一支凑不齐的队伍会把该户其它队伍全部饿死。

> 注意：单位生产和队伍创建**完全不写日志**，`analyze_log.py` 也只统计建筑。
> 所以「造不造兵」无法从日志判断，只能进游戏看。

### AI 有平地却不继续扩建

2.4 起这是**预期行为**：计划节点就是建造预算，节点建完基地就静止，
之后的扩张靠「打掉就重建」。所以没人打它、它就不长。

- 想让基地本身更大：只调 `*BaseDefenseCounts`（如 `60,60,60`）。
  防御节点沿周长**向外**找位置，是唯一不破坏建造顺序的扩容旋钮。
- 不建议再去调 `AIBuildCounts`：副本是随机撒点，容易重新打乱建造顺序。
- 机制说明见 [ai-tuning-playbook.md §7.12](ai-tuning-playbook.md#712-ai-不扩张其实是计划节点用完了)
  与 [§9](ai-tuning-playbook.md#9-打掉就重建原生节点重规划不需要触发器)。

### 建造速度太快，玩家也受影响

`BuildSpeed` 是全局键。想只让 AI 快，需要改引擎或给 AI 单独的建造队列，
纯 INI 做不到。把 `.025` 调回 `.07`（10 倍）或 `.2`（3.5 倍）即可缓和。

### 4 个以上 AI 时卡顿

- 30/120 人图非常吃 CPU；先减少 AI 数量。
- 降低资金（10000），减少同时建造量。
- 关闭「战斗中高刷新率」，或把游戏速度降一档。

## 地图

### 地图列表里没有新地图

- 确认 `.yrm` 在 `<游戏目录>/Maps/` 下，而不是子文件夹。
- 重启游戏。
- 文件名不要含特殊字符；显示名来自 `[Basic] Name=`。

### 地图全是水 / 悬崖 / 树

`build_maps.py flat` 会删掉 overlay、树、中立建筑并统一地形。
如果只用了 `uniform`，overlay 仍然存在，需要先 `flat` 或手动删段。

### 200×200 地图生成失败

生成器只支持 160/250/350/500。200 需要改生成器副本，见
[map-format.md](map-format.md#62-200200非标准尺寸)。建议直接用 250。

## 录像与联机

### 旧录像播不了

规则和地图变了，录像内的校验对不上。看旧录像前关闭模组，或加 `--no-mod`；
用本模组录的新录像则必须开着模组播放。

### 联机不同步

- 所有人的 `Mods/SuperAI` 与地图文件必须完全一致（建议直接传压缩包）。
- 任何一方改了 `rulesmd.ini` / `aimd.ini` 都会 desync。
- 观战席位只在 LAN/在线房间生效；本地遭遇战用地图触发器方案。

## 工具

### `UnicodeDecodeError: 'gbk' codec can't decode byte ...`

Windows 控制台默认 cp936，而引擎和 `ra2.log` 都是 UTF-8。`tools/check.py` 与
`tools/analyze_log.py` 已显式指定 UTF-8；自己写脚本时也要显式指定
（`subprocess.run(..., encoding="utf-8", errors="replace")`、
`open(..., encoding="utf-8", errors="replace")`），不要依赖 `text=True`。

### 日志里同一个 `Computer1` 一会儿造 Yuri 建筑、一会儿造苏军建筑

`vera20k.exe` 追加写同一个 `ra2.log`，重开一局不会重启进程。一次启动里可能有多场对局，
第二场以 `sim::runtime] Initialized authored native` 开始。切分必须两级：
先按 `VERA20k <版本> starting` 切启动，再按上面那行切对局。
`analyze_log.py` 已经这样做，并会打印 `session N, match M`。

### 日志里没有 `Completed refinery YAREFN`，是不是 Yuri 矿场建不起来

不是。那行日志属于「矿场完成时送一台矿车」的路径，只有带 `Refinery=yes`/`FreeUnit=`
的类型才有（GAREFN、NAREFN）。YAREFN 是建筑变形体，没有这段。
判断 Yuri 矿场有没有落地，看 `placed YAREFN at (x, y)`。

### `ModuleNotFoundError: lzokay`

```bash
python -m pip install -r tools/requirements.txt
```

### `rules keys not replaced`

`build_mod.py` 找不到原版值，说明 `--rules-dir` 里的规则文件不是预期版本
（可能被其他模组改过，或是不同语言/版本的规则）。换一份干净的原版文件。

### 地图构建后触发器没生效

- 用 `build_maps.py info` 看 `triggers` 数量。
- 检查 `[Actions]` 第一个数字是不是动作条数、最后一位是不是航点字母。
- 检查事件 13 的时间单位是秒，`[Tags]` 的 repeat 是 2。

## 重任务并行纪律（避免整机卡死）

2026-11-26 19:40 出现过一次整机卡死并导致 DSH 崩溃：同时跑了 2 个完整游戏捕获
（每个数 GB 提交内存 + GPU），其间又连跑 5 次 `cargo test`（每次加载 9712 个用例的巨型 test 二进制）
和 2 次 release 构建，提交上限（commit 51.5/62.9 GB）被打满，Windows 进入分页抖动。

规则：

1. **同时最多 1 个游戏捕获 + 1 个构建/测试**，不要叠 3 个以上重进程；
2. 每个捕获结束显式清理子进程（`job_kill` 只杀 pwsh 包装）：
   `Get-Process vera20k -ErrorAction SilentlyContinue | Stop-Process -Force`
3. 监控内存用轻量计数器，别用全量枚举（会挂）：
   `(Get-Counter '\Memory\Committed Bytes').CounterSamples.CookedValue/1GB`
4. 只跑过滤子集测试（`--features tests-sim-p-s <filter>`），不在捕获运行期间做 release 构建；
5. 覆盖 `vera20k.exe` 前确认没有残留进程（否则报“文件被占用”）。

