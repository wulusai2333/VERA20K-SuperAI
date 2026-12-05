# 08 · 地图 INI

> **本页只解释地图 INI 的字段/节名，不生成、不解码地图文件。** 生成/编辑地图文件、
> 地形、waypoints、triggers、ore/gems、preview 见 `ra2-map-architect`。

## 覆盖范围

地图/场景 INI：`.map`/`.yrm`/`.mmx`/`.mpr` 本质是一个 INI 文本文件，只有 `[IsoMapPack5]`
是二进制压缩流（本仓库 `docs/map-format.md:3-4`）。本页给格式概览与已知节名/用途；
**地图字段表标「阶段四填充」**，当前不列字段行。地图不参与 `[Files]` 根文件选择，
随房间加载——加载顺序见 `references/01-syntax-and-load-order.md`。

## 节名与用途（概览，不是字段表）

| 节 | 用途 | 证据 |
| --- | --- | --- |
| `[Basic]` | 地图名、`Size`/`LocalSize`、`MaxPlayers`、`NewINIFormat`、`GameMode`、`HomeCell` 等地图级设置 | 本仓库 `docs/map-format.md:9-14,30-37`；`data/vera20k/docs/map-format.md:26,70-75,104` |
| `[Header]` | 地图列表画起点标记用的 `StartX`/`StartY`/`Width`/`Height`/`NumberStartingPoints`/`WaypointN` | `data/vera20k/docs/map-format.md:117-122` |
| `[Map]` | `Size`、`Theater`、`VeraIce` 等地图级设置 | `data/vera20k/docs/map-format.md:25,34` |
| `[Waypoints]` | 航点，十进制键 `0`…`18277`，值按 `ry*1000+rx` 编码 | `data/vera20k/docs/map-format.md:98-104`；本仓库 `docs/map-format.md:61-74` |
| `[Terrain]` | 地形/覆盖物对象；`NewINIFormat` 低于 4 时用 `ry*128+rx` | `data/vera20k/docs/map-format.md:60-66` |
| `[CellTags]` | 单元格标签，坐标规则同 `[Terrain]` | `data/vera20k/docs/map-format.md:60-66` |
| `[IsoMapPack5]` | 地形包：base64 文本 + LZO，解压后每条记录 11 字节 | 本仓库 `docs/map-format.md:129-167`；`data/vera20k/docs/map-format.md:54-56` |
| `[OverlayPack]` | 覆盖物类型，按 `Size` 选 512×512 或 1024×1024 布局 | `data/vera20k/docs/map-format.md:39-52` |
| `[OverlayDataPack]` | 覆盖物帧，布局与 `[OverlayPack]` 相同 | `data/vera20k/docs/map-format.md:39-52` |
| `[Structures]` | 初始建筑；X/Y 分列，格式未变 | `data/vera20k/docs/map-format.md:55-56` |
| `[Units]` | 初始载具；X/Y 分列 | `data/vera20k/docs/map-format.md:55-56` |
| `[Infantry]` | 初始步兵；X/Y 分列 | `data/vera20k/docs/map-format.md:55-56` |
| `[Aircraft]` | 初始飞机；X/Y 分列 | `data/vera20k/docs/map-format.md:55-56` |
| `[Smudge]` | 焦痕/污迹；格式未变 | `data/vera20k/docs/map-format.md:55-56` |
| `[Triggers]` | 触发器：`ID=HOUSE,<none>,NAME,DISABLED,EASY,MEDIUM,HARD,TRANSFER` | 本仓库 `docs/map-format.md:201-213` |
| `[Events]` | 事件：`ID=COUNT,KIND,PARAM_TYPE,VALUE` | 本仓库 `docs/map-format.md:203-207` |
| `[Actions]` | 动作：`ID=COUNT,KIND,P1..P6,WAYPOINT`，首数字是动作条数 | 本仓库 `docs/map-format.md:208-209,217-227` |
| `[Tags]` | 标签：`ID=REPEAT,NAME,TRIGGER_ID` | 本仓库 `docs/map-format.md:210-213` |

## 已知要点（只列本地文档里有证据的）

- `NewINIFormat=4`：双字节 overlay（`NewINIFormat=5`）VERA20K 不读，整包被丢弃，地图
  加载后没有 overlay（`data/vera20k/docs/map-format.md:48-52`）；VERA 的冰图也要求写 4
  （同文件 `:26`）。
- 单格编号 `ry*1000+rx`；`[Terrain]` 与 `[CellTags]` 在 `NewINIFormat` 低于 4 时用
  `ry*128+rx`。`rx ≥ 1000` 的格子写不回原格，编辑器不要把航点/地形/标签放过去
  （`data/vera20k/docs/map-format.md:60-66`）。
- `[IsoMapPack5]` 的值是 base64 文本行（单行不超过 512 字节），拼接解码后是
  `[u16 src_len][u16 dst_len][LZO1X 块] … [0x0000 0x0000]`；解压后每 11 字节一条记录
  （本仓库 `docs/map-format.md:142-167`）。
- `[Actions]` 的第一个数字是「动作条数」，不是动作编号；航点字段是字母
  （`A=0`、`B=1` … `ZZ=701`、`AAA=702`），写成数字会解析失败
  （本仓库 `docs/map-format.md:217-227`；`data/vera20k/docs/map-format.md:98-104`）。
- `[Basic] MaxPlayers=9..120` 需要从 0 起为每个玩家都有起点航点；缺一个就退回普通
  地图（`data/vera20k/docs/map-format.md:70-75`）。
- `[Header]` 的字段只服务地图列表的起点标记：五个字段缺任何一个，地图仍可玩，
  只是列表里不画标记（`data/vera20k/docs/map-format.md:117-122`）。
- 地图里属于本地玩家的预置建筑会在载入时被跳过，不要靠地图预置建筑给玩家加视野
  （本仓库 `docs/map-format.md:112-127`）。这是加载行为，不是 INI 字段。
- `[RandomMap]` 是 SED 随机图描述，不是地图 INI 的节（本仓库 `docs/map-format.md:277-296`）。

## 地图字段表（阶段四填充）

> **字段表不在此处。** 本页只解释节名与已知要点；字段级 R/E/M 表要阶段四单独采集
> （`data/retail/` 只收 29 个根 INI，没有地图文件快照）并标注来源。
> 在此之前只能引用上面的节名概览，**不得凭记忆补字段**；生成/编解码见
> `ra2-map-architect`。

## 数据来源

- 本仓库 `maps/`（8 张 `.yrm`，只读参考）
- 本仓库 `tools/build_maps.py`、`tools/veramap.py`（地图重建/解析工具）
- 本仓库 `docs/map-format.md`（地图格式与触发器笔记）
- VERA 的 `src/map`、`map_render.py`、`run_test_map.py`（引擎侧地图解析/渲染/测试）
- `data/vera20k/docs/map-format.md`（引擎侧地图格式）
- `asset`（本机 `<VERA20K-src>\target\release\asset.exe`，未入 PATH；
  `ini-get`/`ini-type`/`art-for`/`ls`/`info`/`find`/`parse-check` 等运行时/资产查询）
- `data/fa2/StdMapRA2.ini`、`data/fa2/_BATTLE.INI`（解释线索，非权威）

## 状态

已按上述本地文档填格式概览；字段表待阶段四。
