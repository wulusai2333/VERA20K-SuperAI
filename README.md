# VERA20K-SuperAI —— 为「看 AI 打 AI」而生的混战模组

[![repo](https://img.shields.io/badge/GitHub-VERA20K--SuperAI-blue)](https://github.com/wulusai2333/VERA20K-SuperAI)
[![license](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)
[![Mass Skirmish](https://img.shields.io/badge/Mass%20Skirmish-v0.1.0-orange)](mod/MassSkirmish/mod.ini)

> **VERA20K-SuperAI 不是竞技 AI。** 它面向「电子斗蛐蛐」与观战：把 8 / 30 / 120 家电脑放进同一张地图，
> 让它们带满编部队互相撞在一起。不追求胜率最高、微操极致或冷冰冰的最优解，更在意多方势力交火时的
> **进攻欲望、兵种碰撞与战场观赏性** —— 每局要打得**热闹、胶着、充满戏剧张力**。
>
> 一局"好"的判据不是谁赢，而是：前 5 分钟打起来了、10 分钟还在拉锯、有一家挨打后翻了回来、
> 满屏一直有仗在打。为此我们刻意接受非最优：铺满地图持续进攻、超武充满就放、全员冲锋 FFA 乱战。
>
> 默认模组是 **Mass Skirmish AI**（`mod/MassSkirmish`，0.1.0 / Stage 1，纯净官方 INI 生成）：
> `tools/install.py` / `tools/check.py` 不带 `--mod` 就装/验它；理念见 [docs/philosophy.md](docs/philosophy.md)。

> English summary: a spectator-first AI mass-battle mod for VERA20k. It is not a
> competitive AI — it does not chase the highest win rate, perfect micro, or the
> coldest optimal solution. It optimises for aggression, unit collisions and how
> the battle reads on screen: 8 / 30 / 120 computer players on one map, colliding
> at full army strength. A good match has a fight inside five minutes, a
> tug-of-war at ten, a comeback after somebody gets mauled, and something burning
> all the time. The default mod is **Mass Skirmish AI** (no `--mod` needed).

![Flat 200 观战地图](previews/flat200.png)

## 这不是竞技 AI

它不追求胜率最高，不追求微操极致，也不追求冷冰冰的最优解。它面向**「电子斗蛐蛐」与观战场景**：
把 8 / 30 / 120 家电脑放进同一张地图，让它们带满编部队互相撞在一起。更在意的是多方势力交火时的
**进攻欲望、兵种碰撞与战场观赏性** —— 每局要打得**热闹、胶着、充满戏剧张力**（拉锯、翻盘、
满屏单位互撞、基地被打穿又重新铺起来）。

一局"好"的判据不是谁赢，而是：

- **前 5 分钟有没有打起来** —— 开局不能是各建各的家。
- **10 分钟有没有拉锯** —— 一边倒不算好局。
- **有没有哪一家挨打后翻回来** —— 翻盘是最好看的部分。
- **满屏是不是一直有仗在打** —— 中间空两三分钟，观感就断了。

为此我们刻意接受非最优：铺满地图持续进攻、超武充满就放（被打掉就重建）、全员冲锋 FFA 乱战、
观战位无敌 + 全图常亮 + 错峰 All to Hunt、数据改动可复现可审计。完整版见
[docs/philosophy.md](docs/philosophy.md)。

如果你要的是能赢的 AI，这个项目不是；要的是一局值得录下来、看着爽的混战，那它就是了。

## 模组与地图包

本项目面向 [VERA20k](https://github.com/YuriPlanet/vera20k)（YR 的开源重制引擎），
由一个模组与一套地图包组成。

`Mass Skirmish AI` 是**默认模组**（`0.1.0` / Stage 1）：数据来源是**纯净官方** `rulesmd` / `aimd` / `artmd` / `mpmodesmd.ini`，经 `tools/build_mass_skirmish.py` 生成；规模 120 人混战；不带 `--mod`（`tools/install.py` / `tools/check.py` 默认就是它）。只改规则与 AI 脚本，不替换任何美术资源。

**地图包**：10 张地图，从 1v7 观战图到 30 人 / 120 人超大混战图（含一张 1v119 大图与一张纯平雪地 120 人图）。

## 快速开始

前置：VERA20k 本体 + 一份可用的 YR 游戏数据（`ra2.mix` 等），Ares 设为 **Auto** 或 **On**。

```bash
git clone https://github.com/wulusai2333/VERA20K-SuperAI.git
cd VERA20K-SuperAI
python -m pip install -r tools/requirements.txt   # 只有 lzokay，重建地图时才需要
python tools/install.py --game-dir "<游戏目录>" --enable                 # 默认装 Mass Skirmish AI
python tools/check.py   --game-dir "<游戏目录>"   # 可选：无头校验模组与 10 张地图
```

`--enable` 会备份并改写 `config.toml` 里的 `mod = "MassSkirmish"`。也可以手动把 `mod/MassSkirmish` 复制到 `<游戏目录>/Mods/`、把
`maps/*.yrm` 复制到 `Maps/`，再在 **选项 → 模组** 里选择「Mass Skirmish AI」。

启动后：

1. **单人游戏 → 遭遇战**
2. 地图选 **Super AI Ice Lake 1v7 No Ore**（或任意一张 Flat 图）
3. 自己坐 **Start 1**，加 7 个电脑、难度 **冷酷**、队伍 **关闭（FFA）**
4. 游戏选项：基地开、快速游戏 **关**、战争迷雾 **关**、资金 10000–100000
5. 开始。1 秒后全图自动点亮，基地车自动套铁幕，不需要输入任何指令

详细步骤见 [docs/spectator-guide.md](docs/spectator-guide.md)。

## 模组（Mass Skirmish AI）

`mod/MassSkirmish`，0.1.0 / Stage 1。构建起点是**纯净官方** `rulesmd` / `aimd` / `artmd` /
`mpmodesmd.ini`，由 `tools/build_mass_skirmish.py`（+ `tools/mass_skirmish_aimd.py`）生成，
只改规则与 AI 脚本、不替换任何美术资源。

`--profile stage1` 的关键参数（超武/生产建筑/空指部是**计划目标**；基地档位是触发器侧的硬约束）：

| 项 | stage1 值 |
| --- | --- |
| 基地档位 | **单基地**（`build-report.txt` 的 `max_bases=1`；不生成扩建触发器，只有 0 厂救急会重建） |
| 超武 `AIBuildCounts` | **每类 3 座**（计划目标，不阻止 AI 继续建） |
| 空指部 | Hard **7 座** = 28 pads（`GAAIRC`/`AMRADR` `AIBuildCounts=7,2,2`；韩国另有 `ZAIKRAIRC` 克隆 `3,1,1` → **10 座 = 40 pads**），Normal/Easy 通用 **2 座**（韩国 3 座：2 + 1 克隆；计划目标，不阻止 AI 继续建） |
| 维修厂 | `AIBuildThis=yes`（解锁 MCV，基地被打掉才能重建） |
| 重建节流 | `AIRestrictReplaceTime=15`（15 fps 下 1 秒，只是节流） |

产物可逐字节复现：`mod/MassSkirmish/build-report.txt` 记录构建参数、计数与五个文件的 SHA256，
重复构建逐字节一致。设计取舍见 [docs/mass-skirmish-design.md](docs/mass-skirmish-design.md)。

- [docs/boundaries-and-lessons.md](docs/boundaries-and-lessons.md)：边界手册 —— 动手前先确认改动属于地图/玩家/全局哪一级，附已验证的正确路径与黑名单

## 地图包

| 地图 | 可玩区 | 出生点 | 玩家位 | 触发器 |
| --- | --- | --- | --- | --- |
| **Super AI Ice Lake 1v7** | 176×114 | 8 | 可玩区外右侧 | 揭图 + 铁幕 + 猎杀 |
| **Super AI Ice Lake 1v7 No Ore** | 176×114 | 8 | 可玩区外右侧 | 揭图 + 铁幕 + 猎杀，无矿 |
| **Super AI Ice Lake 120 No Ore** | 176×114 | 120 | **右上角 (180,27) 独占** | 揭图 + 铁幕 + 猎杀（120 槽），无矿 |
| **Super AI Flat 200** | 200×200 | 8 | 普通角落 | 揭图 + 铁幕（1 秒起）+ 猎杀 |
| **Super AI Flat 30** | 250×250 | 30 | 可玩区左下角 (19,256) | 揭图 + 铁幕（1 秒起）+ 猎杀 |
| **Super AI Flat 120** | 500×500（引擎上限） | 120 | 可玩区左下角 (19,506) | 揭图 + 铁幕（1 秒起）+ 猎杀 |
| **Super AI Flat Snow 120 Center** | 300×300（菱形全平） | 120 | **正中 (150,150)** | 揭图 + 铁幕（开局即罩、每 10 秒）+ 猎杀 |
| **Super AI Flat Temperate 120 Center** | 160×160（菱形全平） | 120 | **正中 (168,168)** | 揭图 + 铁幕（开局即罩、每 10 秒）+ 猎杀 |
| **Super AI Desert 500 120 Air** | 500×100（全平沙漠） | 120 | 120 席之一 | 120（揭图 + 每户猎杀） |
| `wls-150x500 fill` | 500×144（草地 + 两侧海域） | 120（134 航点） | — | 3（间谍队 / 箱子 / 发兵） |

> 第 10 张 `wls-150x500.fill.yrm` 的地形由无石头基线填海成草地（`z=0`），外海出口逐层 +2
> 外扩并入东岸；细节见 CHANGELOG。

所有 Flat 地图的地形都是**同一块平地**：没有水、海岸线、高地、悬崖、树、石头、矿石、
中立建筑，建筑可以任意摆放。`Flat30/120/200` 与 **`Flat Temperate 120 Center`** 用草地砖
`tile 418 / z=4`；**`Flat Snow 120 Center`** 用雪地砖 `tile 696 / z=1`。

**Flat Temperate 120 Center**（160×160，`Size=0,0,164,172`、`LocalSize=2,5,160,160`）是
**按队伍出生**做的图：起点编号按**角度扇区**排序（`--seat-order sectors`），于是「连续座位」
= 「图上连续的扇形区域」——「快速队伍设置 → 2/3/4 队」按连续座位切块时，每一队就是一片相邻地，
不会被劈到两侧。实测（`build_maps.py audit --placement`）：2 队 / 3 队 / 4 队下每队都是
**1 个连通块**，队间户数 60-59 / 40-40-39 / 30-30-30-29，队内最近邻中位数 20–24 格。

> **必须显式起点**：大厅的 Start 列默认是 `Auto`，而 `Auto` 是「首座随机 + 其余取最远距离和」
> （`start_positions.rs:713-749`）—— 它**刻意打散**，任何地图都救不了。所以本图配套
> `tools/team_setup.py --teams 3`（把显式起点写进 `SkirmishSetups.ini`，先备份），
> 或在大厅点 **Team Starts**（本布局让它有干净的全局最优）。`audit --placement --simulate-auto`
> 会把 `Auto` 的打散结果一起打出来当证据。

**Flat Snow 120 Center** 由 `IceLake 120 No Ore` 改造而来：43080 格**全部**改成雪地
（`696/0/1`），`OverlayPack`/`Terrain`/`Structures`/`Units`/`Infantry`/`Aircraft`/`Smudge`/
`CellTags`/`Preview` 全部清空，玩家放**地形正中 (150,150)**、开局就被铁幕罩住，
119 个电脑用最远点采样铺满全图，**玩家周围 60 格内不生成电脑**（实测最近 60 格），
电脑之间最近邻 **20–31 格**。起点编号按**采样顺序**发牌而不是屏幕光栅顺序，所以
2/3/4 队的分段在图上都是散开的；`build_maps.py audit` 会对**当前存档**
（`SkirmishSetups.ini` 里的座位→起点/队伍）复核「谁会把玩家当最近的非同盟」。

> 这条只保证**选敌**，而且只对**那一份起始分配**成立 —— 换一局、大厅重排一次起点就要重跑
> `audit`。2026-11-27 16:00 那份存档就是 **3 席**（team 0 的 16/22/28 席，离玩家 64.6/51.0/47.4 格，
> 而它们最近的敌方队席位在 70.6/63.8/57.3 格）：队伍占连续地块时，靠玩家那一侧的队内侧
> 席位仍可能把玩家算成最近的非同盟。想压到 0 就加大 `--player-clearance`（≈90 以上）
> 或让队伍在座位上交错，而不是连续切块。

> 这条只保证**选敌**：任何一队开始组队后，都不会把玩家挑成首要目标。
> **出兵时机**是另一件事 —— 引擎把每户第一次组队检查排在 `TeamDelays + 175 × 房序` 帧，
> 120 人图末尾房子会等到 20 分钟以上；模组用 `[General] AIMassTeamPhase=yes` 把这段
> 相位收回 8 个座位，才有「三队开局都出兵」。

`assert_flat120` 每次构建都复核：玩家→最近电脑 ≥ `--player-clearance`、电脑间距 ≥ 8 格、
且**每个**起点（含玩家）的 4×4 建造厂地基都落在可玩区菱形内 —— 起点展不开的那家电脑
永远不落建造厂，工厂就一直不产兵。

**Ice Lake 120** 是同一张冰湖图的 120 人版：**地形一格没动**
（`IsoMapPack5` 逐字节相同，43080 格），只改了出生点列表 —— 玩家仍站原 `wp0`（右上角
高台），119 个电脑全部铺在玩家的左下方向、落脚于原图 7 个电脑出生点所站的同一块冰面
（`tile 696` / 高度 1），用最远点采样铺开，相邻间距 11–19 格（大致相等，且按你的要求
不预留扩张空间）。

## 已验证

### Mass Skirmish AI（默认模组）

| 项目 | 结果 |
| --- | --- |
| 单图无头 probe | `tools/check.py --only-map SuperAI-IceLake-120-NoOre.yrm` → `all maps OK`，`349638 bytes  starts=120` |
| 产物可复现 | 五个文件重复构建**逐字节一致**，SHA256 记在 [`mod/MassSkirmish/build-report.txt`](mod/MassSkirmish/build-report.txt) |

## 已知限制

### Mass Skirmish AI（默认模组）

以下 6 条都出自 [docs/mass-skirmish-design.md](docs/mass-skirmish-design.md) 与
[`mod/MassSkirmish/build-report.txt`](mod/MassSkirmish/build-report.txt)，按原文口径写，不美化：

- **`AIBuildCounts` 是基地计划目标，不是实时硬上限**。AI 会继续建，建筑被打掉还会重建。
- **`BuildLimit` 已从 3 个建造厂 / 3 辆 MCV / 6 个超武删除**：VERA20k 的 AI 工厂不执行它，
  它只限制玩家侧边栏；删掉这 12 处后，玩家侧也不再受这些上限约束。
- **建造厂必须保持 `AIBuildThis=yes`**：它是 AI 基地计划的种子，设为 `no` 会让 AI 只造电厂/防御，
  已实测失败并回退。
- **`AIRestrictReplaceTime=15`（1 秒）只是节流，不是硬上限**：它只延迟"丢失建筑节点的重新规划"，
  不阻止 AI 工厂新建。
- **Stage 1 是单基地档**：不生成那 3 条扩建触发器，每户只保留 1 座建造厂，被打掉后由零售的
  「0 厂救急」基地车重建。`--max-bases N`（N>1）才会写回 `< N` 的扩建触发器；多基地档要再给
  三座建造厂加 `ForbidParallelAIQueues=yes`，否则工厂侧会按「家里有几座厂」并行克隆。
- **Stage 2 的实机帧率 / 观感联调尚未执行**。这是最重要的一条诚实声明：现有数据只到"单图无头
  probe 通过"与"重复构建逐字节一致"，还没有一局实机的帧率与观感结论。

## 兼容性

- 目标引擎：VERA20k（`mod.ini` 声明 `Ares=yes`，依赖 Ares 扩展键）。
- 需要完整的 YR 规则与 AI 文件作为基底，仓库中的 `rulesmd.ini` 等即为完整替换文件。
- 本项目不包含任何原版美术、音频或影片资源；地图仅包含地形、触发器与地图内嵌规则数据。

## 项目结构

```
VERA20K-SuperAI/
├── mod/MassSkirmish/      # 默认模组：纯净官方 INI 生成的 Stage 1 计划
├── mod/SuperAI/           # 历史模组目录（保留在仓库中，未随本 README 展开）
├── maps/                  # 10 张 .yrm
├── tools/
│   ├── build_mass_skirmish.py  # 从纯净官方 INI 生成 Mass Skirmish（默认模组）
│   ├── mass_skirmish_aimd.py   # Mass Skirmish 的 AI 脚本生成器
│   ├── build_mod.py       # 历史模组重建工具（默认模组不用）
│   ├── build_maps.py      # 重建/改造地图（ice / ice120 / flat / uniform / info）
│   ├── veramap.py         # 地图 INI + IsoMapPack5 读写库
│   ├── install.py         # 安装到 VERA20k
│   ├── check.py           # 无窗口加载校验
│   ├── analyze_log.py     # 从 ra2.log 统计 AI 实际建成了什么
│   └── sed/               # 随机地图生成参数
├── docs/                  # 安装、观战、AI 设计、AI 调参、地图格式、排障、构建
└── previews/              # 地图预览
```

AI 设计取舍见 [docs/ai-design.md](docs/ai-design.md)，每个键该调到哪、怎么用日志验收见
[docs/ai-tuning-playbook.md](docs/ai-tuning-playbook.md)。

## 许可

与 [VERA20K 引擎](https://github.com/YuriPlanet/vera20k) 同协议：**GPLv3 + 附加条款**。

- **代码与文档**：GPL-3.0-or-later，全文见 [LICENSE](LICENSE)，
  附加条款（不得商用、不得误标来源、不授予商标权、联机规则）见 [LEGAL.md](LEGAL.md)，
  版权与第三方声明见 [NOTICE](NOTICE)。
- **规则/地图数据**：`mod/`、`maps/` 属于《命令与征服：尤里的复仇》粉丝衍生数据，
  版权归其权利人所有，仅用于非商业的模组与联机游玩，不受上面 GPLv3 重新授权。
  详见 [LEGAL.md](LEGAL.md#fan-data-mod-and-maps)。
- **关系声明**：本项目是非官方模组，与 VERA20K 官方及其作者无隶属、未获背书；
  VERA20K™ 是 Halvor Nikolai Rusten 的商标。`VERA20K-SuperAI` 这个名字只是如实说明
  「面向 VERA20K 的模组」，不表示官方版本。
- 想要更宽松的条款？旧版本曾以 MIT 发布，已发出的 MIT 授权对已获得副本的人继续有效；
  从本次变更起的版本按 GPLv3 + 附加条款分发。

## 致谢

- [VERA20k](https://github.com/YuriPlanet/vera20k) —— 引擎、地图格式与模组加载机制。
- 原版 Westwood / EA 的规则与 AI 脚本，本模组是在其基础上做数值与流程改造。
- `ice lake (1v7)` 地图作者 —— Ice Lake 两张观战图的地形来源。
- 版本与改动历史见 [CHANGELOG.md](CHANGELOG.md)。
