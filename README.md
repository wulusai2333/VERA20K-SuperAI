# VERA20K-SuperAI —— 为「看 AI 打 AI」而生的混战模组

[![repo](https://img.shields.io/badge/GitHub-VERA20K--SuperAI-blue)](https://github.com/wulusai2333/VERA20K-SuperAI)
[![license](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)
[![Mass Skirmish](https://img.shields.io/badge/Mass%20Skirmish-v0.1.0-orange)](mod/MassSkirmish/mod.ini)

> **VERA20K-SuperAI 不是竞技 AI。** 它面向「电子斗蛐蛐」与观战：把 8 / 30 / 120 家电脑放进同一张地图，
> 让它们带满编部队互相撞在一起。不追求胜率最高、微操极致或冷冰冰的最优解，更在意多方势力交火时的
> **进攻欲望、兵种碰撞与战场观赏性** —— 每局要打得**热闹、胶着、充满戏剧张力**。
>
> 一局「好」的判据不是谁赢，而是：前 5 分钟打起来了、10 分钟还在拉锯、有一家挨打后翻了回来、
> 满屏一直有仗在打。为此我们刻意接受非最优：铺满地图持续进攻、超武充满就放、全员冲锋 FFA 乱战。
>
> 默认模组是 **Mass Skirmish AI**（`mod/MassSkirmish`，0.1.0 / Stage 1，纯净官方 INI 生成）：
> `tools/install.py` / `tools/check.py` 不带 `--mod` 就装/验它；理念见 [docs/philosophy.md](docs/philosophy.md)。

> English summary: a spectator-first AI mass-battle mod for VERA20k. It is not a
> competitive AI — it does not chase the highest win rate, perfect micro, or the
> coldest optimal solution. It optimises for aggression, unit collisions and how
> the battle reads on screen: 8 / 30 / 120 computer players on one map, colliding
> at full army strength. The default mod is **Mass Skirmish AI** (no `--mod` needed).

![wls-150x500 fill 地图预览](previews/wls-150x500-fill.png)

*`wls-150x500 fill`（1v119 填海版，500×144 可玩区 / 120 席）：草地由无石头基线填海而成，
东端出口逐层外扩并入东岸。*

## 目录

- [一分钟了解](#一分钟了解)
- [快速开始](#快速开始)
- [三种玩法](#三种玩法)
- [地图包（10 张）](#地图包10-张)
  - [wls-150x500 fill：1v119 填海大图](#wls-150x500-fill1v119-填海大图)
- [默认模组：Mass Skirmish AI](#默认模组mass-skirmish-ai)
- [观战与录像](#观战与录像)
- [验证状态](#验证状态)
- [已知限制](#已知限制)
- [项目结构与工具链](#项目结构与工具链)
- [兼容性](#兼容性)
- [许可](#许可)
- [致谢](#致谢)
- [文档索引](#文档索引)

## 一分钟了解

**是什么**：一个面向 [VERA20k](https://github.com/YuriPlanet/vera20k)（《尤里的复仇》开源重制引擎）
的观战混战模组。它由**一个默认模组**（`Mass Skirmish AI`，0.1.0 / Stage 1）和**一套 10 张混战地图**
组成，目标只有一个：让电脑之间打出一局值得录下来的混战。

**不是什么**：

- 不是竞技 AI，不追求胜率最高、微操极致或最优解；
- 不替换任何美术、音频、影片资源，只改规则与 AI 脚本；
- 不是 VERA20k 官方版本（非官方模组，见 [许可](#许可)）。

一局「好」的判据（不是谁赢）：

1. **前 5 分钟有没有打起来** —— 开局不能是各建各的家；
2. **10 分钟有没有拉锯** —— 一边倒不算好局；
3. **有没有哪一家挨打后翻回来** —— 翻盘是最好看的部分；
4. **满屏是不是一直有仗在打** —— 中间空两三分钟，观感就断了。

为此刻意接受非最优：铺满地图持续进攻、超武充满就放（被打掉就重建）、全员冲锋 FFA 乱战、
观战位无敌 + 全图常亮 + 错峰 All to Hunt、数据改动可复现可审计。完整版见
[docs/philosophy.md](docs/philosophy.md)。

## 快速开始

前置：VERA20k 本体 + 一份可用的 YR 游戏数据（`ra2.mix` 等），Ares 设为 **Auto** 或 **On**。

```bash
git clone https://github.com/wulusai2333/VERA20K-SuperAI.git
cd VERA20K-SuperAI
python -m pip install -r tools/requirements.txt   # 只有 lzokay，重建地图时才需要
python tools/install.py --game-dir "<游戏目录>" --enable   # 装模组 + 10 张地图，并切到 Mass Skirmish AI
python tools/check.py   --game-dir "<游戏目录>"            # 可选：无头校验模组与 10 张地图
```

`--enable` 会备份并改写 `config.toml` 里的 `mod = "MassSkirmish"`；`--no-maps` 只装模组。
也可以手动把 `mod/MassSkirmish` 复制到 `<游戏目录>/Mods/`、把 `maps/*.yrm` 复制到 `Maps/`，
再在 **选项 → 模组** 里选择「Mass Skirmish AI」。

装好后进游戏：

1. **单人游戏 → 遭遇战**
2. 选图：新手用 **Super AI Ice Lake 1v7 No Ore**；想看大场面用 **Super AI Flat 120**；
   想看 1v119 用 **wls-150x500 fill**（见[下节](#wls-150x500-fill1v119-填海大图)）
3. 席位：自己坐 Start 1，按图加电脑（1v7 加 7 个；120 人图加 119 个），难度 **冷酷**
4. 游戏选项：基地开、快速游戏 **关**、战争迷雾 **关**、资金 10000–100000；队伍按需（FFA 或 2/3/4 队）
5. 开始。1 秒后全图自动点亮、基地车自动套铁幕，不需要输入任何指令

详细步骤与每张图的观战位见 [docs/spectator-guide.md](docs/spectator-guide.md)。

## 三种玩法

| 场景 | 推荐地图 | 席位 | 适合谁 |
| --- | --- | --- | --- |
| **1v7 观战**（最稳） | Super AI Ice Lake 1v7 / 1v7 No Ore | 8 | 第一次玩：地形漂亮、帧率稳、玩家在场外看戏 |
| **30 人混战** | Super AI Flat 30 | 30 | 想看多方乱战、机器还行 |
| **120 人大场面** | Flat 120 / Ice Lake 120 No Ore / Flat Snow 120 Center / Flat Temperate 120 Center | 120 | 想看满屏单位互撞，CPU 要够 |
| **1v119 大地图** | **wls-150x500 fill** | 120 | 想在自己的大图上打 120 家，带两侧海域 |

120 人图对 CPU 与寻路压力最大；帧率表现**尚未实机验证**（见[验证状态](#验证状态)）。
队伍怎么切、`Auto` 起点为什么会打散，见 [docs/spectator-guide.md](docs/spectator-guide.md)。

## 地图包（10 张）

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
| `wls-150x500 fill` | 500×144（草地 + 两侧海域） | 120（134 航点） | — | 3（`WLS-SPYTEAM` / `WLS-CRATES` / `WLS-GIVEALL`） |

**Flat 系列**（200 / 30 / 120）是同一块平地：没有水、海岸线、高地、悬崖、树、石头、矿石、中立建筑，
建筑可以任意摆放。`Flat30/120/200` 与 **Flat Temperate 120 Center** 用草地砖 `tile 418 / z=4`；
**Flat Snow 120 Center** 用雪地砖 `tile 696 / z=1`。

**Ice Lake 系列**来自同一张冰湖图：`1v7` 与 `1v7 No Ore` 保原样（玩家在可玩区外右侧），
`120 No Ore` 把 119 个电脑席位铺在玩家的左下方向、地形一格没动、并去掉矿石。

**两张 120 Center 图**把玩家放在地形正中：一个纯平雪地（周围 60 格空场、开局铁幕每 10 秒刷新），
一个纯平草地（按角度扇区编号，2/3/4 队切出来都是连续地块）。后者要保证「队内聚集」需要显式起点，
用 `python tools/team_setup.py --teams 3` 或在大厅点 Team Starts。

**Desert 500 120 Air** 是 500×100 全平沙漠、120 席，120 条触发器 = 1 条揭图 + 每户 1 条猎杀，
适合当「纯平面 120 人」的另一种口味。

### wls-150x500 fill：1v119 填海大图

第 10 张图：500×144 的可玩区、两侧开阔水域、120 席。

- **规格**：`LocalSize=2,4,500,144`（500×144 可玩区）、`MaxPlayers=120`、`[Waypoints]` 134 条、
  3 条触发器（`WLS-SPYTEAM` / `WLS-CRATES` / `WLS-GIVEALL`）、45 个中立建筑、
  无 `[OverlayPack]` / `[Terrain]` 段。
- **地形**：两条锚点边界（`iso_y=486` 与 `iso_y=522`，`iso_x=107..154`）围合的中间海面
  统一填成草地 `tile 0 / z 0`，共改 **2184 格**；掩码之外一格没动。
- **外海出口**：从 `x=154` 的 37 格宽起，往东每列南北各 +1 格，到 `x=166` 长到 61 格后并入东岸；
  层差恒 +2，没有持平、跳变、回折或收口。北侧与南侧海域各自保持连通，没有孤立水格或一格宽水缝。
- **状态**：静态门禁 `check_ini --profile map` **PASS**、地形往返 `verify --roundtrip` **PASS**、
  引擎无头 probe `starts=120`；**实机寻路与观感尚未验证**。
- **怎么开**：大厅选 `wls-150x500 fill`，自己坐 1 席、加 119 个电脑；想分队就把 120 席按 2/3/4 队切，
  想纯乱战就全 FFA。

地形怎么做出来的、`[Digest]` 为什么不更新，见 [CHANGELOG.md](CHANGELOG.md) 与
[docs/map-codec.md](docs/map-codec.md)。

## 默认模组：Mass Skirmish AI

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
| 组队间隔 | `TeamDelays=2000,2500,3500`（15 fps → 133/167/233 秒，回零售量级） |
| 玩家队列 | `MaximumQueuedObjects=99`（只影响玩家建造栏，AI 不会排这么深） |

**它到底怎么打**：

- **一直进攻**：All to Hunt 由触发器按户错峰派发，不靠 AI 自己想起来；
- **超武充满就放**：每类超武计划 3 座，被打掉重建，不攒着；
- **单基地**：每户 1 座建造厂，被打掉后由零售的「0 厂救急」基地车重建，不会无限扩张；
- **空指部决定空军**：4 pads/座，Hard 7 座（韩国 10 座）才有满编机场队；
- **观战位安全**：1 秒揭图、基地车铁幕、中心图每 10 秒刷新，玩家不会被秒。

产物可逐字节复现：`mod/MassSkirmish/build-report.txt` 记录构建参数、计数与五个文件的 SHA256，
重复构建逐字节一致。设计取舍见 [docs/mass-skirmish-design.md](docs/mass-skirmish-design.md)，
每类队伍的档位见 [docs/ai-team-ladders.md](docs/ai-team-ladders.md)，
每个键怎么调、怎么用日志验收见 [docs/ai-tuning-playbook.md](docs/ai-tuning-playbook.md)。

## 观战与录像

- **大厅设置**：基地开、快速游戏关、战争迷雾关、资金 10000–100000；队伍按图决定（FFA 最热闹，
  2/3/4 队看战线）。
- **观战位**：Ice Lake 与 Flat 图在可玩区外或角落；两张 Center 图在正中，开局即被铁幕罩住。
  观战位不吃地图上的中立建筑阻挡，但不能移动。
- **全图常亮**：开局 1 秒触发揭图，不需要手动探路，也不会因为迷雾影响录像观感。
- **录像**：用引擎内置录像或 OBS；120 人图建议先看 2–3 分钟再决定机位，前期单位密度最高。
- **想看什么图打什么节奏**，见 [docs/spectator-guide.md](docs/spectator-guide.md)。

## 验证状态

「门禁绿」不等于「实机验证过」。这里分开写：

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| 10 张图静态结构 | **9 PASS + 1 既有 DEFERRED** | `tools/check_ini.py --profile map`；`SuperAI-IceLake-120-NoOre.yrm` 的 7 个航点错误是既有问题，未新增 |
| 单图无头 probe | 通过 | `tools/check.py --only-map <图>` → `all maps OK`，`starts` 等于该图席位数 |
| 产物可复现 | 通过 | 五个文件重复构建逐字节一致，SHA256 在 `build-report.txt` |
| 设计 ↔ 产物 | 通过 | `check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict` → `error 0` |
| 1v119 新图 | 静态 + 引擎载入通过 | `check_ini` PASS、`verify --roundtrip` PASS、`check.py` probe `starts=120` |
| **120 AI 实机（出动率、停机位、帧率/CPU）** | **未验证** | 还没有一局实机结论 |
| **Stage 2 观感联调** | **未验证** | 同上 |

修改地图/模组前后该跑哪些门禁，见 [docs/build.md](docs/build.md) 与
[docs/boundaries-and-lessons.md](docs/boundaries-and-lessons.md)。

## 已知限制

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

## 项目结构与工具链

```
VERA20K-SuperAI/
├── mod/MassSkirmish/      # 默认模组：纯净官方 INI 生成的 Stage 1 计划（产物，不手改）
├── mod/SuperAI/           # 历史模组目录（保留，未随本 README 展开）
├── maps/                  # 10 张 .yrm
├── previews/              # 地图预览图（README 头图与缩略图）
├── tools/                 # 构建、校验、安装、地图工具
├── docs/                  # 设计、观战、构建、排障、交接
└── .dsh/skills/           # 地图/INI 相关的 agent 技能（可选的开发辅助）
```

| 工具 | 用途 |
| --- | --- |
| `tools/build_mass_skirmish.py` | 从纯净官方 INI 生成默认模组（`--profile stage1`） |
| `tools/mass_skirmish_aimd.py` | 生成默认模组的 AI 四级链（AITriggerTypes/TeamTypes/ScriptTypes/TaskForces） |
| `tools/install.py` | 装模组与地图到 VERA20k（`--enable` 切模组） |
| `tools/check.py` | 无窗口加载校验（模组 + 每张地图） |
| `tools/check_ini.py` | 静态结构门禁（地图 / INI / aimd） |
| `tools/check_team_ladders.py` | AI 阶梯设计门禁，以及「设计 vs 产物」对账 |
| `tools/build_maps.py` | 重建/改造地图（ice / ice120 / flat / uniform / info / audit） |
| `tools/veramap.py` | 地图 INI + `IsoMapPack5` 读写库（编解码、航点、触发器块） |
| `tools/terrain_codec.py` | 地形逐格导出/回写/补丁、坐标互查、诊断出图、无损往返校验 |
| `tools/team_setup.py` | 把显式起点与队伍写进 `SkirmishSetups.ini`（先备份） |
| `tools/analyze_log.py` | 从 `ra2.log` 统计 AI 实际建成了什么 |

地图格式与地形编码见 [docs/map-format.md](docs/map-format.md) 与 [docs/map-codec.md](docs/map-codec.md)；
构建/安装/排障见 [docs/build.md](docs/build.md)、[docs/install.md](docs/install.md)、
[docs/troubleshooting.md](docs/troubleshooting.md)。

## 兼容性

- 目标引擎：VERA20k（`mod.ini` 声明 `Ares=yes`，依赖 Ares 扩展键）。
- 需要完整的 YR 规则与 AI 文件作为基底，仓库中的 `rulesmd.ini` 等即为完整替换文件。
- 本项目不包含任何原版美术、音频或影片资源；地图仅包含地形、触发器与地图内嵌规则数据；
  `previews/` 里的图是对这些数据的渲染。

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
- `wls-150x500` 底图 —— 1v119 大图的地形来源（底图不在本仓库）。
- 版本与改动历史见 [CHANGELOG.md](CHANGELOG.md)。

## 文档索引

| 想做什么 | 读哪篇 |
| --- | --- |
| 理解「为什么这样设计」 | [docs/philosophy.md](docs/philosophy.md) |
| 第一次装/开一局 | [docs/install.md](docs/install.md)、[docs/spectator-guide.md](docs/spectator-guide.md) |
| 改地图、看地形编码 | [docs/map-format.md](docs/map-format.md)、[docs/map-codec.md](docs/map-codec.md) |
| 改 AI 行为/队伍阶梯 | [docs/ai-design.md](docs/ai-design.md)、[docs/ai-team-ladders.md](docs/ai-team-ladders.md) |
| 调参并验收 | [docs/ai-tuning-playbook.md](docs/ai-tuning-playbook.md) |
| 构建 / 安装 / 排障 | [docs/build.md](docs/build.md)、[docs/troubleshooting.md](docs/troubleshooting.md) |
| 动手前的边界与黑名单 | [docs/boundaries-and-lessons.md](docs/boundaries-and-lessons.md) |
| 这功能能不能做（能力边界） | [docs/skill-capability-boundaries.md](docs/skill-capability-boundaries.md) |
| 地形能力的现状与搁置项 | [docs/handoff-terrain-2026-12-03.md](docs/handoff-terrain-2026-12-03.md) |
| 历史证据 | [CHANGELOG.md](CHANGELOG.md) |
