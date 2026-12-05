# 构建与校验

所有构建脚本只依赖 Python 3.11+ 与 [`lzokay`](https://pypi.org/project/lzokay/)：

```bash
python -m pip install -r tools/requirements.txt
```

脚本不会修改游戏本体；只有生成地图时会调用 `vera20k.exe`。

> 引擎侧：本模组依赖 VERA 键 `AIMassTeamPhase=`（`[General]`，由 `tools/build_mass_skirmish.py` 写入）；
> 另写入 `LightningStormMaxConcurrent=`（默认 20，`--lightning-concurrency` 可调；引擎侧说明见
> VERA20K 仓库 `docs/lightning-storm-concurrency.md`）：
> 零售/未含该特性的引擎按单风暴运行，不会报错。
> `AIAircraftLocalThreat=` 已因覆盖 INI 编队目标回滚（修正设计见
> [`docs/upstream-ai-aircraft-target-drop.md`](upstream-ai-aircraft-target-drop.md)）。upstream 的 `v0.4.3` tag
> **不含**这些键；本地 `main` 目前只接 `AIMassTeamPhase`，否则 120 人图会退回
> `TeamDelays + 175×房序`，表现为「只有最早几户出兵」。

## 1. 重建模组

需要一个包含原版 `rulesmd.ini`、`artmd.ini`、`aimd.ini` 的目录
（YR 安装目录，或从 MIX 中提取出来的规则文件）：

```bash
python tools/build_mod.py --rules-dir "<原版规则目录>" --out mod/SuperAI
```

输出：

```
rules: AIBuildCounts on 10 building types (empty table = retail rhythm)
aimd : 151 team types charging, 9 kept their superweapon script, 6 MCV triggers re-armed
air  : 12 air teams (Max<=6, 12 raised), +8 aircraft, 11 air triggers weighted x3
aa   : 41 AA teams, 43 AA triggers weighted x2
field: 6 airport-bound teams at Max<=3 x 4 aircraft; pads 2x4 Allied (GAAIRC) / 2x4 USA (AMRADR) / 3x4 Korea (+ZAIKRAIRC at [BuildingTypes] 407)
nation: 10 triggers pinned (British/German/Cuban/Iraqi/Libyan/Russian at 500, Korea at 1500)
atk  : 7 dead triggers re-enabled on their named difficulty, 46 condition-4 floors at the start weight (44 moved), 6 always-eligible triggers at 40.000000
nuke : [ZAINukeMissileWH] is retail [NUKE]'s 9 keys under another name, so the engine's NUKE block (screen flash + global relight) never runs
csf  : 3 label(s) in ares.csf (空中炮艇, 集束炮艇, 核弹炮艇)
cluster: 4 launches a trigger (all BurstDelays 0), each mother is a nuke and lands 0-200 cells off the aim point, then splits into 1 child that flies back to the aim point; 8 warheads, 5 landing points; Sight=200
```

> 10 类 `AIBuildCounts` = 6 个生产建筑（`GAPILE/NAHAND/YABRCK/GAWEAP/NAWEAP/YAWEAP`）
> + `GAAIRC`（2,2,2，盟军通用空指部）+ `AMRADR`（2,2,2，美国专用：`[GAAIRC]` 是
> `ForbiddenHouses=Americans`，美国不建 GAAIRC）+ 韩国空指部克隆 `ZAIKRAIRC`（1,1,1）
> + 法国 `GTGCAN`（2,2,2）。

`--no-art` 可以跳过 `artmd.ini`（本模组没有改它，引擎会回退到原版）。
发布版仍保留该文件，保证「整包替换」的行为一致。

构建还会写 `ares.csf` —— 模组自己的界面文字表，由 [tools/csf.py](../tools/csf.py) 生成，
内容来自 `build_mod.py` 的 `UI_LABELS`（`UIName=` 是 **CSF 标签**，不是文字；
标签查不到游戏会画 `MISSING:'…'`）。Ares 游戏在 `ra2md.csf` 之后追加这张表，
**与界面语言无关**，所以中文界面、英文界面都会显示这两个名字。
改名字只改 `UI_LABELS` 一处，然后重新构建。

## 2. 重建地图

所有地图在写出前都会把 `[Basic] GameMode=` 统一成：

```text
GameMode=standard, teamgame, megawealth, duel, meatgrind, navalwar
```

`ice` / `ice120` / `flat` 都用 `ensure_value` 写入（已有该键就替换，缺失就插在 `Name=` 后），
写出前再断言 6 个过滤名一个不缺，缺一个就 `SystemExit`、不写文件。原因：引擎的随机图导出把
`GameMode` 硬编码成 `standard`，不补这一步，重建一次就会把模式支持冲掉。`flat` 可以用
`--game-modes "..."` 覆盖写入值，但覆盖值仍必须包含这 6 个过滤名（可以追加别的），否则断言失败。
过滤名大小写敏感、必须全小写；`cooperative` 故意不加（Coop 类最多 2 人）。

### 2.1 Ice Lake（需要原始 1v7 地图）

原始地图 `ice lake (1v7).yrm` 属于第三方作品，不在仓库内。把它放到任意路径：

```bash
python tools/build_maps.py ice --src "ice lake (1v7).yrm" --out maps
```

会生成：

- `maps/SuperAI-IceLake-1v7.yrm`
- `maps/SuperAI-IceLake-1v7-NoOre.yrm`（删掉矿石/道路 overlay）

### 2.1.1 Ice Lake 120（**地形不动**，只改出生点）

```bash
python tools/build_maps.py ice120 \
    --src maps/SuperAI-IceLake-1v7-NoOre.yrm \
    --out maps/SuperAI-IceLake-120-NoOre.yrm
```

只做一件事：把 8 个出生点变成 120 个。**`[IsoMapPack5]`、`Size`、`LocalSize`、`Theater`
一字不动**（构建期会逐字节比对，改了就拒绝写出）。

- 玩家位沿用原 `wp0`（`(180,27)`）——这张图的 0 号位本来就在**右上角**，独占；
- 119 个电脑出生点只落在**原图 7 个电脑出生点所站的同一块冰面**上
  （`tile 696` / 高度 `1`，共 10528 格，其中玩家左下方向 10209 格），因此必然可站；
- 排布用**最远点采样**：先取离玩家最远的一格，再反复取"离已选点最远"的格子，
  铺满后把最靠近玩家的 4 个丢掉。实测相邻间距 **min 11 / 中位 13 / max 19 格**，
  基本等距；按需求不预留扩张空间。
- `--spacing N` 可以要求最小间距（会用不满 119 个名额，然后直接报错，不会静默少给）；
- `[Header]` 的 `WaypointN` / `NumberStartingPoints` 一并重写成 120
  （引擎的换算：`((x-y+512)/2, (x+y+1)/2)`，能精确复现原图 8/8 个出生点）；
- `[Basic]`：`MaxPlayer`/`MaxPlayers` 改 120。

构建期断言：地形/尺寸/剧场零改动、120 个出生点、玩家位不变、每个电脑点都在那块冰面上且
在玩家的左下方向、两两间距达标、`[Header]` 与 `[Waypoints]` 一致。
`--probe` 报告 `max_start_waypoints: 120` 才算通过。

### 2.2 Flat 系列（先生成底图）

用 VERA20k 的随机地图生成器：

```bash
vera20k.exe --generate-map --sed tools/sed/flat30.sed  --output Flat30-raw.yrm  --no-mod
vera20k.exe --generate-map --sed tools/sed/flat120.sed --output Flat120-raw.yrm --no-mod
vera20k.exe --generate-map --sed tools/sed/flat200.sed --output Flat200-raw.yrm --no-mod
# 160 是引擎标准档（EXTENDED_SIZES=[160,250,350,500]，Width=4），不需要改 exe
vera20k.exe --generate-map --sed tools/sed/flat160.sed --output Flat160-raw.yrm --no-mod
```

> `flat200.sed` 需要 200 尺寸支持，见 [map-format.md](map-format.md#62-200200非标准尺寸)；
> 没有改过生成器时，用 250×250 代替即可。`flat160.sed` 则是**标准档**，任何引擎版本都能直接生成。
> 三个 SED 的 `NumPlayers=8` 只是给生成器一个安全的席位数（**不要写 120**：生成器会用
> `EXTENDED_SIZES[level].max(dim_max)` 把尺寸顶大）；真正的 120 席由下一步的 `--spread` 重写。

再改造成纯平观战图：

```bash
# 200：与 30/120 同一套触发器（揭图 + 猎杀，不再加永久铁幕），玩家出生点沿用原始航点
python tools/build_maps.py flat \
  --src Flat200-raw.yrm --out maps/SuperAI-Flat200.yrm \
  --name "Super AI Flat 200" --players 8 --triggers full \
  --terrain-newline crlf

# 30：揭图 + 猎杀，玩家在左下角内侧 4 格
python tools/build_maps.py flat \
  --src Flat30-raw.yrm --out maps/SuperAI-Flat30.yrm \
  --name "Super AI Flat 30" --players 30 --triggers full --player-inside 2

# 120：同上，500×500
python tools/build_maps.py flat \
  --src Flat120-raw.yrm --out maps/SuperAI-Flat120.yrm \
  --name "Super AI Flat 120" --players 120 --triggers full --player-inside 2

# 温带 160 中心图：玩家正中、119 个电脑按角度扇区编号（同队聚集），再归一触发器
python tools/build_maps.py flat \
  --src Flat160-raw.yrm --out maps/SuperAI-FlatTemperate-120-Center.yrm \
  --name "Super AI Flat Temperate 120 Center" --players 120 \
  --tile 418 --sub 0 --height 4 \
  --player-center --spread 119 --player-clearance 45 --seat-order sectors
python tools/build_maps.py retrigger \
  --src maps/SuperAI-FlatTemperate-120-Center.yrm \
  --out maps/SuperAI-FlatTemperate-120-Center.yrm --players 120 --triggers full
```

### 2.3 观战者图内保命建筑（`ZAIKEEP`）

每张观战图都要在 **playfield 内** 放一个 `ZAIKEEP`：它不属于任何 AI `46` 列表，扫描类选靶
又会被 `LegalTarget=no` 在评分前拒绝（`greatest_threat.rs:2794-2798`），所以 AI 既不会锁它
也不会打它；`KeepAlive=yes` 保证观战者卖光图心基地后不判负。
`ZAIKEEP` 是 SpySat 克隆：`Radar=yes` + `SpySat=yes` 同时提供雷达/小地图和全图，
`Power=0` + `Powered=false`（0 电量，不耗电、低电量不会离线），`Sight=2` 用于人类 house
的 provider discovery 门。**不要放图外**：图外实体不进
`HouseTracking`/`game_alive` 的有效判定，实机会“卖基地立刻结束”。地图重建后必须重跑：

```bash
python tools/add_spectator_anchor.py --all --out maps
```

工具按 `Size`/`LocalSize`/`[IsoMapPack5]` 计算 playfield，选**图内**、离 0 号航点 3–8 格、
离 AI 出生点尽量远的 1×1 空地（Ice Lake 的观战者起点本身在图外，则退化为任意图内空地），
然后写：

- `[Structures] <key>=Neutral,ZAIKEEP,600,x,y,0,ZAIKEEPANCHOR`（`Neutral` 加载时存在，建筑确实生成）；
- `[Tags] ZAIKEEPANCHOR=0,ObserverAnchor,01000030`；
- `[Triggers] 01000030=<none>,<none>,ObserverAnchor,0,1,1,1,0`（0 秒）；
- `[Actions] 01000030=1,14,0,4475,0,0,0,0,A`（`14` = Change House；`4475`=`0x117B` =
  player-at-slot-0，把带 tag 的建筑转给观战者，不依赖所选国家）。

**不要**把预置建筑 owner 写成 `Americans`：地图加载时运行时 house 还不存在，引擎会
`Skipping map Techno ... before constructor resolution` 把它丢掉；`Neutral` 是加载时就有的
house。重复运行会替换旧 anchor 行/触发器，不会叠加。
`ZAIKEEP` 由 `tools/build_mass_skirmish.py` / `tools/build_mod.py` 追加到
`[BuildingTypes]` 末尾（MassSkirmish `407`、SuperAI `408`），零售 dense 序号（46 的参数）
不变。**不要把 anchor 放进 0 号航点 4×4 建造厂本体**：工具已按 3–8 环避开。

参数：

| 参数 | 说明 |
| --- | --- |
| `--players` | 出生点数量；省略时从 `[Waypoints]` 读取 |
| `--triggers full\|hunt` | `full` = 揭图 + 猎杀（默认不再加永久铁幕）；`hunt` = 只加猎杀 |
| `--no-hunt` | 不写 `AIHunt*` 定时器（`nohunt` 子命令则用于只删已有图的这类触发器） |
| `--iron-curtain` | 旧行为，额外加永久铁幕；默认关，观战图不需要 |
| `--player-inside N` | 在可玩区菱形内扫出左下角、且 4×4 建造厂地基 + N 格余量放得下的格子（30/120 用 2） |
| `--move-player-corner` | 把 0 号位移到可玩区下方 `--corner-gap` 格（老方案，需先把 MCV 开进来） |
| `--tile` / `--sub` / `--height` | 统一地形参数，默认 418 / 0 / 4 |
| `--terrain-newline lf\|crlf` | 仅影响 `[IsoMapPack5]` 的换行，纯外观 |
| `--game-modes "..."` | 写入 `[Basic] GameMode=` 的过滤名，默认即上面的 6 个；覆盖值必须仍含这 6 个 |
| `--spread N` | 用最远点采样铺 N 个电脑起点，并重建 `[Header]` 的起点表 |
| `--player-clearance N` | 电脑起点离玩家的最小切比雪夫距离（默认 12）；`--spread` 与 `assert_flat120` 共用这个值 |
| `--seat-order raster\|sample\|sectors` | `raster`（默认）= 起点号按 `(v,h)` 屏幕顺序排；`sample` = 保留最远点采样的自然顺序，相邻座位天然相距很远；`sectors` = 按绕玩家的**角度**排序，相邻座位落在一片连续扇形里（大厅「快速队伍设置」按连续座位切队时，同队才会连成一片） |
| `--seat-rotate auto\|N` | 仅 `sectors` 用：角度序的循环移位。`auto` 搜索「各队最近邻中位数差最小」的移位（本图选中 15，差值 4 格），`0` 关闭 |

### 2.3 只改地形

```bash
# 纯平雪地 120 人图：玩家在地形正中、119 家均布全图、物件全部清空
python tools/build_maps.py flat \
    --src maps/SuperAI-IceLake-120-NoOre.yrm \
    --out maps/SuperAI-FlatSnow-120-Center.yrm \
    --name "Super AI Flat Snow 120 Center" \
    --players 120 --tile 696 --sub 0 --height 1 --terrain-newline crlf \
    --player-center --spread 119 --player-clearance 60 --seat-order sample

# 不能省：flat 写的触发器用 LF，retrigger 才按文件自身的 CRLF 重写一遍
python tools/build_maps.py retrigger \
    --src maps/SuperAI-FlatSnow-120-Center.yrm \
    --out maps/SuperAI-FlatSnow-120-Center.yrm \
    --players 120 --triggers full

python tools/build_maps.py uniform --src raw.yrm --out flat.yrm --tile 418 --height 4
```

两个非默认参数的由来（2026-11-27）：

- **`--player-clearance 60`**：60 格空场 = 玩家到最近电脑 60 格（切比雪夫，欧氏约 43 格），
  比原来的 12 格（实测最近 23 格）宽得多。引擎的 AI 选敌在 `[General] AINearestEnemy=yes`
  下就是「最近的非同盟基地中心」，空场越宽，玩家越不可能被挑中。
- **`--seat-order sample`**：队伍是按**连续座位**切块的。按 `(v,h)` 排序时 2 队的分块正好是
  屏幕上的两条带，玩家落在带中间，这时无论空场多大，带深处的电脑最近的非同盟都是玩家
  （实测 2 队恒 16–22 席）。改成采样顺序后，相邻座位天然相距很远，2/3/4 队的分块都散开
  （实测全部 0 席）。
- 起点候选**只取 4×4 建造厂地基能落进可玩区菱形**的格（`veramap.starts_deployable`）：
  原来这张图有 34 个起点展不开，那 34 家电脑永远不落建造厂、工厂一直不产兵。

### 2.4 只补触发器

已有地图只删 `AIHunt*`、其余行逐字节保留（不重建四段，`add_spectator_anchor.py` 加的
`ObserverAnchor` / `ZAIKEEPANCHOR` 不会被碰）：

```bash
python tools/build_maps.py nohunt --src maps/SuperAI-Flat200.yrm
```

`maps/` 下 9 张图就是这样处理的。**别再对成品图跑 `retrigger`**：它会重建
`[Triggers]/[Events]/[Actions]/[Tags]` 四段，把观察者锚点一起删掉。若确实要从零换触发器：

```bash
python tools/build_maps.py retrigger --src maps/X.yrm --out maps/X.yrm --triggers full --no-hunt
python tools/add_spectator_anchor.py --all --out maps
```

`--no-hunt` 让 `flat` / `ice` / `ice120` / `retrigger` 不写 `AIHunt*`；`nohunt` 只删它们。
**当前图包不带 `AIHunt*` 定时器**（2026-11-29 移除：它每 5 分钟按户 `All_To_Hunt`，会把
坦克碉堡里的盖特也一起送去 `Hunt`，碉堡因此不再还击）。需要它的图仍可省略 `--no-hunt`，
间隔由 `HUNT_INTERVAL`（300 秒）+ 按户错峰算出。

### 2.5 模式名单：离线 Skirmish 也全列出

引擎在离线 Skirmish 里只列 Battle / FreeForAll 两个模式类（LAN 房间不过滤类）。
`mod/SuperAI/mpmodesmd.ini` 覆盖零售名单，把 4/5/6/7/8 这五行放进 `[Battle]` 段，
于是 9 个模式都会出现在离线 Skirmish 的游戏类型下拉里；`mod/SuperAI/mod.ini` 通过
`[Files] Modes=mpmodesmd.ini` 指定这份名单。

- 9 行 id 必须保持 **1..9 连续**，不能删行、跳号（联机 agreement 会按行数核对每个模式的覆盖 INI）；
- 每行仍是零售的 5 个字段：`UINameKey, TooltipKey, OverrideFile, MapFilter, RandomMapsAllowed`；
- 代价：4 号「邪恶联盟」退化成普通 Battle 类，失去"苏盟双 MCV"和 Bases=on 强制；
- 模式名单是联机 digest 的比较对象，联机双方必须用同一版本的模组；
- 地图 `GameMode` 第 4 字段与这里的 `MapFilter` 必须逐字一致（大小写敏感）。

## 3. 校验

```bash
python tools/check.py --game-dir "<游戏目录>" --mod SuperAI
```

它会对模组和 `maps/` 下所有 `.yrm` 跑 `--probe`，打印 `starts` 与错误。

单张地图的摘要：

```bash
python tools/build_maps.py info --src maps/SuperAI-Flat120.yrm
```

一次校验整包（`maps/` 下每张图的 `[Basic] GameMode=` 都要含全部 6 个过滤名，缺一个退出码非 0）：

```bash
python tools/build_maps.py modes --dir maps
```

起点布局的选敌审计（FFA + 2/3/4 队；任何一家电脑把玩家当「最近的敌人」就退出码 1）：

```bash
python tools/build_maps.py audit \
  --src maps/SuperAI-FlatSnow-120-Center.yrm \
  --setups "<游戏目录>/SkirmishSetups.ini"
```

判据就是引擎的规则：`[General] AINearestEnemy=yes` 下，一家没有敌人的电脑挑「最近的非同盟
基地中心」，距离按格里欧氏平方算、同分算房序在前的（玩家排最前）。`--setups` 读上一局
`SkirmishSetups.ini` 里真实存下的「座位 → 起点 / 队伍」，不给就只按地图自身的座位顺序查。

同队是否**连成一片**（`sectors` 编号图必跑；PASS = 每队 1 个连通块且户数差 ≤1）：

```bash
python tools/build_maps.py audit --placement --simulate-auto \
  --src maps/SuperAI-FlatTemperate-120-Center.yrm --teams 2,3,4
```

`--simulate-auto` 会把引擎默认 `Auto` 的重放结果一起打出来（首座随机 + 其余取最远距离和）：
默认分配下每队 3–8 个连通块 —— 这就是「不点 Team Starts 就一定被劈开」的证据。
要保证聚集，跑 `python tools/team_setup.py --teams 3`（写显式起点，先备份 `SkirmishSetups.ini`）。

两个必须记住的边界（2026-11-27 的误判就是这么来的）：

- **它算的是「选敌」，不是「出兵时机」**。一家房子要等 `TeamDelays + 175 × 房序` 帧才做
  第一次组队检查（120 人图里末尾房子 20 分钟以上）；这期间「它会打谁」根本还没生效。
  模组用 `[General] AIMassTeamPhase=yes` 把这段相位收回 8 个座位。
- **结果只对 `--setups` 指向的那份存档成立**。大厅每重排一次起点，座位→起点/队伍就变了，
  必须重跑。2026-11-27 16:00 那份存档复算是 3 席，不是 0。

## 4. 可复现性

发布版（v3.13.5）与仓库内的构建脚本结果：

| 产物 | 结果 |
| --- | --- |
| `mod/SuperAI/rulesmd.ini` | 逐字节一致 |
| `mod/SuperAI/artmd.ini` | 逐字节一致（原版复制） |
| `mod/SuperAI/aimd.ini` | 逐字节一致 |
| `mod/SuperAI/ares.csf` | 逐字节一致（`tools/csf.py` 按标签排序写出） |
| `SuperAI-IceLake-1v7.yrm` | 逐字节一致 |
| `SuperAI-IceLake-1v7-NoOre.yrm` | 逐字节一致 |
| `SuperAI-IceLake-120-NoOre.yrm` | 逐字节一致（用 2.1.1 的 `ice120` 重建） |
| `SuperAI-Flat30.yrm` | 逐字节一致 |
| `SuperAI-Flat120.yrm` | 逐字节一致 |
| `SuperAI-Flat200.yrm` | 逐字节一致（构建时加 `--terrain-newline crlf`） |
| `SuperAI-FlatSnow-120-Center.yrm` | 逐字节一致（269061 B，SHA256 `71F050C850883EDA54C59D3041CB795D392EE6D3BD501A4001EFAD84CEA541A7`；clearance 60 + `--seat-order sample`） |
| `SuperAI-FlatTemperate-120-Center.yrm` | 逐字节一致（353506 B，SHA256 `BD1B1AA7C7731D05E63B78CE3EF03D41DB3FAF14A29D71C68456F44B9E973F98`；160×160、clearance 45 + `--seat-order sectors --seat-rotate auto`，本图选到移位 15） |

> v3.13.5 的地图带 20 秒 AIHunt；本仓库 2026-11-29 起**地图不带 AIHunt**
> （`retrigger … --no-hunt`），因此表中地图产物不再与 v3.13.5 逐字节一致。
> `rulesmd.ini` / `aimd.ini` / `ares.csf` 仍一致。
>
> 2026-12-03 起 `encode_terrain` 默认 **FA2 写法**（70 字符行、无结尾标记、LZO 块首字节 ≤17），
> 产物能被官方编辑器 FinalAlert 2 打开。上表地图的“逐字节一致”是 **legacy** 编码下
> 的结果；要复现表中 hash，在 `flat` / `uniform` 上加 `--map-encoding legacy`。
> 旧图转 FA2 写法用 `python tools/reencode_fa2.py --src <图> --in-place`。

模组构建依赖原版规则文件的字节内容；不同语言版本（`rulesmd.ini` 被本地化修改过）
会导致 `RULES_EDITS` 找不到原值而报错，这是有意的保护。

## 4.0 诊断用：队伍集结版（`--assembly-teams`）

```bash
python tools/build_mod.py --rules-dir "<原版规则目录>" \
    --out "<游戏目录>/Mods/SuperAI-assembly" --assembly-teams
```

**默认关闭，只用于诊断。** 它跳过"把 151 支队伍的脚本换成不集结脚本"这一步，
让 AI 恢复原版"先回基地集结、再成队出击"。产出的模组与正式版**只差这 160 行 `Script=`**，
其余（`rulesmd.ini`、`artmd.ini`、`aimd.ini` 的其它行）逐字节相同。

用途：判定"铁幕/超时空不放"到底是**我们的进攻逻辑消灭了 3×3 集群**，
还是**引擎没有对应的 AI 发射路径**。判定规则见
[ai-tuning-playbook.md §13.1.3](ai-tuning-playbook.md#1313-铁幕超时空一个是不是我们自己把机会弄没了的对照实验)。

## 4.1 规则键的「无头判定器」（tools/probe_rules.py）

```bash
python tools/probe_rules.py --game-dir "<游戏目录>" --selftest
```

想确认某个 INI 键到底被不被引擎解析时用这个工具：它把模组复制到临时的
`Mods/_probe`，改一处键、跑一次 `--probe`、比对 `rules_digest`，测完删掉临时目录。

用例文件：`tools/sw-cases.txt`（每一行 `键=值`，`-键` 表示删除该键，`[段名]` 切换段）。
`--log` 参数对 `tools/analyze_log.py` 是**必填**的，没有内置默认路径。

`--selftest` 会先做三个对照（改注释 / 改活键 `TeamDelays` / 改死键 `WarRatio`）。
**注意：目前的自检结论是"这个判定器不可用"** —— `rules_digest` 连注释都会影响，
说明它是文件哈希而不是解析摘要。工具因此会拒绝给出结论。
留着它是因为：换引擎版本后重跑一次，就能知道这个判定器有没有变得可用；
它也是「非法值一律被静默接受」这个事实的可复现证据。

## 5. 安装到游戏

```bash
python tools/install.py --game-dir "<游戏目录>" --enable --mod SuperAI
```

见 [install.md](install.md)。

## 6. 加一张自己的观战图

1. 生成底图（或找一张 8 人图）。
2. 用 `build_maps.py flat` 统一地形、加触发器。
3. 玩家位用 `--player-inside 2` 放在可玩区菱形内，保证 4×4 建造厂地基能落地；
   不要用可玩区外的位置，MCV 能生成但无法就地展开。
4. `check.py` 确认 `starts` 数量正确。
5. 在 `docs/spectator-guide.md` 的地图表里补一行。

如果地图本身有 `[Triggers]`，`add_triggers` 会拒绝覆盖。
需要先合并原有触发器，或删掉该段再构建。

## 7. Mass Skirmish（默认模组）

从**纯净官方** `rulesmd.ini` / `aimd.ini` / `artmd.ini` / `mpmodesmd.ini`
生成独立模组 `mod/MassSkirmish`，**它就是现在的默认模组**（`install.py` / `check.py`
不带 `--mod` 时指向它），不覆盖 `mod/SuperAI`：

```powershell
python tools/build_mass_skirmish.py --rules-dir <red2 数据目录> --out mod\MassSkirmish --profile stage1
python tools/install.py --game-dir <游戏目录> --no-maps
python tools/check.py --game-dir <游戏目录> --only-map SuperAI-IceLake-120-NoOre.yrm
```

- `--profile stage1`：4 座厂 + 每类 3 座超武，先跑通。
- `--profile max`：20 厂 / 每类 20 超武的 `AIBuildCounts` **计划目标**；`BuildLimit` 已移除，不是硬上限。
- `GACNST/NACNST/YACNST` 保持 `AIBuildThis=yes`（基地计划种子）；设为 `no` 会让 AI 只造电厂/防御，已实测失败。
- `tools/build_mod.py` 是旧 SuperAI 的 builder，不是 Mass Skirmish 的真相源。
- 参数与引擎证据见 [mass-skirmish-design.md](mass-skirmish-design.md)。
