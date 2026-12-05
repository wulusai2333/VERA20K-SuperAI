# 地图格式与触发器笔记

这里的结论都来自 VERA20k 源码与实测日志，适用于 `.yrm` / `.mmx` / `.map` / `.mpr`。
地图本质上是一个 INI 文本文件，只有 `[IsoMapPack5]` 是二进制压缩数据。

## 1. 基本区段

```ini
[Basic]
Name=Super AI Flat 30
Size=0,0,254,262          ; 整张地图，含四周填充
LocalSize=2,5,250,250     ; 可玩区 (left, top, width, height)
MaxPlayers=30

[Map]
...

[Waypoints]
0=251006
1=...
```

- `Size` 是整张地图的格子范围；`LocalSize` 是可玩矩形。
  可玩区之外仍属于地图，单位可以站，但通常没有地形装饰。
- 两者之间通常有 2 格左边距、5 格上边距和若干下/右边距。
  把观战者放在 `LocalSize` 下方 3 格，正好有空间放下 3×3 的 MCV。

### 1.1 `[Basic] GameMode`：这张图属于哪些模式

`GameMode=`（单数）是逗号分隔的过滤名列表，引擎按**大小写敏感的相等**匹配：
选某个模式时，只有列表里含该模式 `MapFilter` 的地图才进候选；没有这个键的地图只算 `standard`。
`GameModes`（复数）本引擎不读。

本仓库 9 张图统一写：

```ini
GameMode=standard, teamgame, megawealth, duel, meatgrind, navalwar
```

| 过滤名 | 匹配的模式（id） |
| --- | --- |
| `standard` | Battle(1)、FreeForAll(2)、邪恶联盟(4) |
| `teamgame` | TeamGame(9) |
| `megawealth` | Megawealth(5) |
| `duel` | Duel(6) |
| `meatgrind` | MeatGrind(7) |
| `navalwar` | NavalWar(8) |

- 必须全小写。写成 `Standard` / `TeamGame` 会静默匹配不到，日志里也没有提示。
- 不加 `cooperative`：Coop 类最多 2 人，且 Start 要绑定战役记录。
- `nukewar` 不是任何模式的过滤名（老图里残留过），没有任何效果，不要写。
- 引擎的随机图导出硬编码 `GameMode=standard`，所以重建必须走 `tools/build_maps.py`：
  `flat` / `ice` / `ice120` 都会写入并断言 6 个过滤名齐全。整包校验：

  ```bash
  python tools/build_maps.py modes --dir maps
  ```

## 2. 航点编码

```text
packed = y * 1000 + x
```

例如：

| packed | 格子 | 用途 |
| --- | --- | --- |
| `27180` | (180, 27) | Ice Lake 玩家位，可玩区右边缘外 |
| `256019` | (19, 256) | Flat 30 玩家位，可玩区左下角，4×4 建筑厂可展开 |
| `506019` | (19, 506) | Flat 120 玩家位，同上 |
| `198082` | (82, 198) | Flat 200 普通角落位 |

`x` 必须小于 1000，所以地图宽度上限是 1000 格。

**可玩区是菱形，不是 `LocalSize` 那个矩形。** `MapClass::IsCellInPlayfield`
用的是 `(x+y, x-y)` 两条对角线：`LocalSize` 左下角那一块（比如 `(6,251)`）
在菱形外面，单位落位、建筑展开都会被拒绝。格子坐标也按菱形走，
可以超过 `Size=` 的宽高（250×250 的图，坐标最大约到 500）。

**玩家位要同时满足两个条件**：在菱形内，且 4×4 的建造厂地基放得下。
展开时地基原点是单位格 `-(1,1)`（`deploy_origin_from_unit_cell`），
所以玩家格 `(19,256)` 的地基是 `(18..21, 255..258)`。

`tools/build_maps.py --player-inside N` 就是按这套判定扫出来的：
在所有「4×4 地基 + N 格余量都在菱形内」的格子里，取屏幕最左下角的一个
（`x-y` 最小，再取 `x+y` 最大）。Flat 30/120 用 `N=2`，得到 `(19,256)` / `(19,506)`。

**电脑起点同样要满足这两条，不只是玩家位。** 任何一家的起点放不下 4×4 建造厂地基，
那家的 MCV 就落不了位：建造厂不落地，`production` 与 `ai_triggers_active` 永远不置位，
工厂一直不产兵、一个 Team 都不抽（`sim/production/factory_ai.rs:88-94`、
`sim/ai_team_creation.rs:236-248`）。`veramap.starts_deployable()` 就是这项判定
（与 `deploy_cell()` 同一套菱形规则），`assert_flat120` 现在对**每个**起点都查。

> 教训：`maps/SuperAI-FlatSnow-120-Center.yrm` 在 2026-11-27 之前有 **34 个起点
> 展不开 4×4 地基**（30 个连格子都在菱形外），而当时的断言只查「起点落在地形记录里」。
> `assert_flat120` 的旧版把「地形里有这一格」当成了「这一格能放基地」，两者不是一回事。
>
> **但别把「有几队电脑不出兵」记在这条缺陷头上**（2026-11-27 的误判）：那局的主因是引擎的
> 首次组队计时器 `TeamDelays + 175 × 房序`，34 个坏起点只是被它掩盖的第二层问题；
> 修好计时器之前，没有任何证据显示这 34 户单独制造过症状 —— 因为那些房子本来也要等
> 8–23 分钟才会轮到第一次组队检查。

反过来验证过：两张图上 29 / 119 个 AI 出生点全部落在菱形内，只有旧的
玩家位 `(6,251)` / `(6,501)` 判在外面 —— 这正是「MCV 展不开、铁幕撒不到」的原因。
`RUST_LOG=debug` 跑一局，日志里第 1 秒出现 `IRONBLST.SHP` 的帧解码，
说明 `TAction109` 在 0 号航点上确实执行了。

> 引擎没有“部署单位”的触发器动作；地图里给本地玩家预置的建筑又会被
> `skips_local_player_authored_buildings` 跳过，所以无法让 MCV 进场自动展开。

## 3. 地图上的建筑会被跳过

VERA 沿用原版多人规则：**地图里属于本地玩家的建筑，在载入时被删除**。

```text
Skipping map Techno SPYSATX owned by Americans before constructor resolution
```

遭遇战里 AI 房屋叫 `Computer1`、`Computer2`…，地图里写的国家名（`Americans` 等）
匹配不上，所以给 AI 预置建筑也不会生效；只有 `Neutral` / `Special` 的保留。

结论：

- 不要靠地图预置建筑给玩家加视野或基地。
- 观战者的全图用触发器（动作 16）或引擎的 `/spysat`。
- 建筑增益（如建造厂 `SpySat=yes`）放在 `rulesmd.ini` 里。

## 4. `[IsoMapPack5]` 地形包

### 4.1 文本格式

```ini
[IsoMapPack5]
1=AAAA...
2=AAAA...
```

每个值是 base64 文本，单行不超过 512 字节（引擎的通用上限）。把所有值按顺序拼接、
base64 解码后得到压缩流。

> 行宽有两套：官方编辑器 FinalAlert 2 写 **70 字符/行**，仓库旧写法写 120 字符/行。
> VERA20K 两种都读；**FA2 只认 70 字符行 + 下面 4.2 的 FA2 流**。
> `veramap.encode_terrain(..., style="fa2")` 是默认，`style="legacy"` 保留旧字节。

### 4.2 压缩流

```text
[u16 src_len][u16 dst_len][src_len bytes LZO1X]  ...
```

- 解压后每 8192 字节为一个块；`dst_len` 是该块解压后的长度。
- 生成时按 8192 字节切块，逐块用 LZO1X 压缩，写入 `src_len/dst_len` 和压缩数据。
- **FA2 写法**（默认，`vm.encode_terrain(style="fa2")`）：70 字符行；不写结尾的
  `0x0000 0x0000` 记录（解码以缓冲结束为界）；每块 LZO 流的首段字面量**不用**
  `17+count` 形式（块首字节 ≤17）。
- **legacy 写法**（`style="legacy"`）：120 字符行；末尾追加 4 个零字节；用
  `lzokay.compress`。VERA20K 两种都读，FA2 只读前者——旧写法会让 FA2 报
  “corrupt” 或直接退出（`tools/reencode_fa2.py` 可把旧图转成 FA2 写法）。

### 4.3 单元格记录

解压后的数据是连续的 11 字节记录：

```c
struct IsoCell {
    int16 x;       // 等距坐标
    int16 y;
    int32 tile;    // TileType 索引
    uint8 sub;     // 子格 0..3
    uint8 z;       // 高度 0..15
    uint8 legacy;  // 原版保留
};
```

legacy 写法在记录末尾追加 4 个零字节（`x=0, y=0`）作为结束标记；FA2 写法省略它，
解码以压缩流结束为界。`veramap.decode_terrain` 两种都接受。

已知地块：

| tile | 外观 | 可建造 |
| --- | --- | --- |
| 418 | 单格平地（橄榄绿） | 是 |
| 323 | 水面 | 否 |
| 493 | 沙地 | 是 |

Flat 系列地图把**全部记录**改成 `tile=418, sub=0, z=4`，
所以整张图是一块同高平地，没有海岸线、水、悬崖。

### 4.4 为什么删掉 `[OverlayPack]`

`[OverlayPack]` / `[OverlayDataPack]` 存的是矿石、道路、围墙、铺装等 overlay。
矿石会占住格子，导致 AI 的基地选址失败：

- 有矿的 Ice Lake：100 秒 632 栋，70 秒后掉到每 10 秒 5 栋。
- 删掉 overlay 后：100 秒 863 栋，全程稳定。

删掉这两个段，矿石和道路一起消失。再用：

```ini
TiberiumGrows=no
TiberiumSpreads=no
```

阻止重新生长。经济由矿场的 `ProduceCash` 补上。

## 5. 触发器

### 5.1 四个区段

```ini
[Triggers]
ID=HOUSE,<none>,NAME,DISABLED,EASY,MEDIUM,HARD,TRANSFER

[Events]
ID=COUNT,KIND,PARAM_TYPE,VALUE

[Actions]
ID=COUNT,KIND,P1,P2,P3,P4,P5,P6,WAYPOINT

[Tags]
ID=REPEAT,NAME,TRIGGER_ID
```

### 5.2 容易踩的坑

- **`[Actions]` 的第一个数字是「动作条数」，不是动作编号。**
  一条动作是 8 个 token：`KIND,P1..P6,WAYPOINT`。
  写 `1,16,0,0,0,0,0,0,0` = 1 个动作，动作 16。
  写成 `16,0,0,...` 会被读成 16 个动作，整条失效。
- **航点字段是字母**：`A=0`、`B=1`、…、`Z=25`，
  两位字母是 `26 * 第一个 + 第二个 + 26`。写成数字 `0` 会解析失败，
  `waypoint_index = None`，动作直接返回。
- **事件 13 是计时器，单位是秒**（内部 `value × 15` 帧）。
- **`[Tags]` 的 `REPEAT`**：`0` 一次性，`2` 可重复（会重置计时器），
  `1` 是特殊语义，不要拿来当循环。
- **单值 511 字节上限**：引擎按 512 字节截断，门禁取更严的 511；动作多时拆成多条触发器，不要指望截断后还能跑。
- 计时器事件（13）归类为 **Logic 标签**，每帧轮询，不需要挂到房屋或单位上。

### 5.3 本项目的动作

| 动作 | 含义 | 参数 |
| --- | --- | --- |
| 6 | All to Hunt | 目标房屋选择器 |
| 16 | 揭开全图 | 无 |
| 109 | 在航点施放铁幕 | 航点字母 |

房屋选择器 `0x117B + slot` 是 Ares 的 `Player @ X`：

```text
4475 = Player @ 0（本地玩家）
4476 = Player @ 1（1 号位）
...
```

所以 `4476..4482` 对应 1–7 号位的 7 个电脑。

### 5.4 历史上的 AIHunt 触发器（本图包已移除）

`AIHunt*` 曾经是**每个电脑户一条触发器**，timer = `300 + (slot % 30) * 2` 秒，避免全图在同一帧回头。
2026-11-29 起本图包不再生成它（`build_maps.py … --no-hunt`）：它会把坦克碉堡里的载具也一起
送进 `Hunt`，碉堡因此不还击、堡毁后还会朝目标走。格式本身仍保留，供需要它的地图参考。
单户示例（slot 1，timer 302 秒）：

```ini
[Triggers]
03000000=<none>,<none>,AIHunt000,0,1,1,1,0

[Events]
03000000=1,13,0,302

[Actions]
03000000=1,6,0,4477,0,0,0,0,A

[Tags]
03000001=2,AIHunt000,03000000
```

间隔来自 `build_maps.py` 的 `HUNT_INTERVAL`（300 秒），
错峰来自 `HUNT_STAGGER=2`；1 号电脑户 302 秒、29 号 358 秒，30 号回到 300 秒。
注意：这与 `veramap.trigger_block` 的 `hunt_interval` 默认值（60 秒）**不一致**。hunt 默认 60；通用触发器没有全局默认，60/300 必须问用户。

`build_maps.py` 的 `flat` / `ice` / `ice120` / `retrigger` 默认仍会生成这种单户触发器
（120 人图 119 条）；加 `--no-hunt` 就完全不写。已有地图只想删这类触发器时用
`build_maps.py nohunt`：它只按 key 删 `AIHunt*` 及其 Events/Actions/Tags，不重建四段，
`add_spectator_anchor.py` 加的 `ObserverAnchor` 会保留（`retrigger` 则会把它一起删掉）。

## 6. 生成 Flat 地图

### 6.1 随机地图尺寸

VERA 的 `--generate-map` 读取 SED：

```ini
[RandomMap]
Description=Flat 120
Width=7
Height=7
NumPlayers=120
Seed=20261122
MapType=1          ; 1 = 单块大陆
Ruggedness=0
WaterAmount=0
Vegetation=0
Tiberium=1
Resources=0
```

尺寸档与 `Width/Height` 对应：

| Width/Height | 可玩区 |
| --- | --- |
| 4 | 160×160 |
| 5 | 250×250 |
| 6 | 350×350 |
| 7 | 500×500 |

`NumPlayers` 支持到 120，生成器会放对应数量的出生点。
`MapType=1` + `Ruggedness=0` + `WaterAmount=0` 会得到一块完整平地；
`MapType=0` 会生成带海岸线的岛屿。

### 6.2 200×200（非标准尺寸）

生成器的尺寸表是硬编码的 `[160, 250, 350, 500]`，没有 200。做法：

1. **复制**一份 `vera20k.exe`，只用于生成地图（不要改游戏本体）。
2. 在副本中搜索小端 i32 数组 `160, 250, 350, 500`，
   把 `250` 改成 `200`。
3. 用 `Width=5 Height=5` 生成，得到 `LocalSize=...,200,200`。

这是未公开的取巧做法，引擎升级后偏移会变，需要重新搜索字节模式。
优先使用 250 / 500 两种标准尺寸。

> **160×160 是标准档**（`Width=4 Height=4`），不需要改 exe：`tools/sed/flat160.sed` 直接生成，
> 得到 `LocalSize=2,5,160,160` / `Size=0,0,164,172`、56244 格。菱形记录集就是
> `x+y ∈ [SizeW+1, SizeW+2·SizeH]` 且 `|x−y| ≤ SizeW−1`（用这条谓词复算 Snow / Flat200 /
> Flat30 / Flat120 四张图，**集合完全相等**）。160 的 120 席图见
> `SuperAI-FlatTemperate-120-Center.yrm`。

### 6.3 统一地形

生成出来的地图仍有草地纹理、海岸线和少量杂物。用：

```bash
python tools/build_maps.py uniform --src raw.yrm --out flat.yrm --tile 418 --height 4
```

它会把 `[IsoMapPack5]` 的每条记录重写成同一块平地。
Flat 200 的发布版使用了 CRLF 地形行（历史原因），重建时加 `--terrain-newline crlf`。

## 7. 校验地图

```bash
python .dsh/skills/ra2-map-architect/scripts/map_edit.py info --src maps/SuperAI-Flat30.yrm
```

输出名称、`LocalSize`、出生点数、触发器数和地形分布，用来确认：
地形是否纯平、出生点数量是否正确、触发器是否写进去了。

引擎侧校验：

```bash
vera20k.exe --probe --ra2-dir "<YR 数据>" --mod SuperAI --map "maps/SuperAI-Flat30.yrm"
```

`max_start_waypoints` 应等于地图的出生点数量。
