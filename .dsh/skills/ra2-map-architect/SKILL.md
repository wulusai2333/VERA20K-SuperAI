---
name: ra2-map-architect
description: "生成、编辑与校验《红色警戒2：尤里的复仇》与 VERA20K 的 .yrm/.map/.mpr 地图，覆盖 [Basic]、[Map]、[Header]、[Lighting]、[Waypoints]、[Terrain]、[CellTags]、[Triggers]、[Events]、[Actions]、[Tags]、[OverlayPack]、[OverlayDataPack]、[Units]、[Structures]、[Infantry]、[Aircraft] 等全部区块与任意合法键，支持地图内嵌 rules 覆写，把触发器、事件、动作、标签、单元格标签与路点放在同一份地图上下文里做编号与引用联动校验，并优先复用 tools/veramap.py 与 tools/build_maps.py。"
---

# 地图架构师（.yrm / .map / .mpr）

一次请求落成一张 VERA20K 可载入的地图，或对既有图做最小、可回退的修改。地图和触发器是同一次交付：触发器靠 `[Waypoints]` 定位、靠 `[Tags]` 挂载、靠内嵌 rules 找单位和队伍，任何一环单独改都会断引用。尺寸、剧场、席位、对象、触发器与规则覆写全部来自本次请求或源图，本文不预置任何地图、阵营或玩法数值。

## 何时加载

- 生成、重建、编辑、校验 `.yrm` / `.map` / `.mpr`。
- 增删改 `[Triggers]`、`[Events]`、`[Actions]`、`[Tags]`，或给动作挂航点。
- 给地图写内嵌 rules（国家、房屋、队伍、脚本、AI 触发器）。
- 需要把内嵌 rules、触发器与地图几何放在同一张图里一起验收。
- 排查“触发器写了却没反应”。

## 何时不加载

- 只调单位数值、武器、弹头、Art，用 `ra2-yr-vera20k-ini`。
- 只想对成品图跑一遍通用结构门禁，用 `ra2-ini-validator` 的 `check_ini.py --profile map`；要叠用例期望再用 `ra2-write-validator`。
- 只做观感或帧率评估。本 skill 只出静态证据。

## 事实基线

先接受这些事实再动手。

- 三种扩展名共用同一套 INI 解析，不按扩展名分支：`tools/veramap.py:4` 把地图当纯 INI，`tools/install.py:104` 把 `.yrm` / `.mmx` / `.map` / `.mpr` 并列处理，`scripts/check_triggers.py:2` 也同时接受三者。
- 文件按 latin-1 字节读写，保留原有换行（`tools/veramap.py` 的 `read_text` / `write_text`；`scripts/map_codec.py:50-51` 取首个换行风格）。UTF-8 另存会把高位字节变成多字节序列，地图名与引用静默损坏。
- 代码只对 `[IsoMapPack5]` 做二进制编解码：8 KiB 分块（`tools/veramap.py` 的 `BLOCK`）、LZO1X、base64 每行 120 字符（`BASE64_LINE`）、解码后 11 字节记录（`RECORD_SIZE`，见 `decode_terrain`），legacy 写法以四个零字节收尾（`encode_terrain(style="legacy")`）。`[OverlayPack]` / `[OverlayDataPack]` 同样是压缩流，但仓库没有它们的编解码器（`scripts/map_edit.py` 模块说明「Not implemented yet」）。
- `[Map]` 持 `Size` / `LocalSize` / `Theater`，`[Basic]` 持 `Name` / `GameMode` / `MaxPlayers` 等元数据（`maps/SuperAI-Flat120.yrm:1-16`）。`[Preview]` 的 `Size=` 是缩略图尺寸，`[PreviewPack]` 是缩略图数据，都不能回答地图几何（`tools/veramap.py` 的 `map_geometry_value` 明确不读 `[Preview]`）。
- 可玩区是菱形，不是 `LocalSize` 矩形（`tools/veramap.py` 的 `playfield_bounds` / `in_playfield`）；出生点可展性用 `starts_deployable`。
- 引擎对未知键与非法值通常静默接受；载入成功只证明结构没崩，不证明语义生效（`docs/troubleshooting.md:229`）。
- 本文仍以 `maps/SuperAI-IceLake-120-NoOre.yrm` 作少数段落样例；该图当前 `check_ini --profile map` 有 7 error（航点越出菱形/不可部署），**不是 PASS 基线**。验收基线用 `maps/SuperAI-Flat120.yrm` 等干净图。

## 首轮门（Grill-me）

- 先分叉：这次是「建/改结构图」还是「只加触发器」？两者必问项不同，混着做必断引用。
- 结构图最常缺：尺寸与地形 donor、玩家数与出生点排布、矿/资金机制。
- 触发器反问必须逐条覆盖 6 项（可用一句话带过，不许省）：① 事件与间隔（hunt 默认 60；通用触发器 60/300 必须问，无全局默认）② 动作码与 P1–P6 ③ REPEAT 0/2 与 Tag 回指 ④ 作用对象写法（HOUSE 编号 vs 国家名）⑤ 路点/CellTag 联动 ⑥ 非 stock 动作（发钱改 `ProduceCash`）。
- 新建标签/触发器 ID 默认 `WLS` 前缀；历史 `ZAIKEEPANCHOR` 等保持原名；地图文件名仍用 `SuperAI-*`。
- 缺项先回问，不猜着开工；一次问清 3–6 项，反问阶段不写文件、不跑生成。
- 详见 `.dsh/skills/_shared/first-round-grill.md`（B / C 两节）。

## 工作流

1. **提取参数**。从请求里取源图或“从零”、输出扩展名、剧场、尺寸、席位、要增改的区段与键、内嵌覆写、验收方式。缺项先回问；用户明确授权才取默认，并在报告里写明假设；不要发明玩法数值。
2. **无源图先造底图**。用 `vera20k.exe --generate-map --sed <SED> --output <raw> --no-mod` 生成 INI 底图，SED 由用户提供或从 `tools/sed/` 的模板改写（`docs/build.md:116-120`）。生成后先跑 `info` 复核几何，再进入编辑；不要手写 `[IsoMapPack5]`。
3. **盘点工具**。先跑 `python tools/build_maps.py --help` 与目标子命令的 `--help`，再列 `tools/veramap.py` 的函数（`Select-String -Path tools/veramap.py -Pattern '^def '`）。把需求逐条映射到已有子命令或函数，映射不上的才规划新代码。
4. **读图**。跑 `python .dsh/skills/ra2-map-architect/scripts/map_edit.py info --src <地图>` 取名称、尺寸、席位、触发器与地形统计；再用 `veramap.section_body` 读目标区段原始行，记录字段数与编号规律。
5. **规划最小 diff**。列出新增、替换、删除的区段与键、受影响行、必须保持不变的字节。能追加就不重排，能改一个键就不重写区段，能复用触发器块就不新建四段。
6. **编辑**。文本走 `veramap` 区段读写；地形走 `decode_terrain` / `encode_terrain` / `uniform_terrain`；触发器整块重建用 `build_maps.py retrigger`（四段整块替换），只加一条用 `python tools/build_maps.py addtrigger`；对象按同区段样行追加；二进制段没有往返验证就不写。
7. **校验**。按“校验”章逐项执行，先静态后引擎、先局部后整包。失败就停下修，不带病交付。
8. **报告**。给出路径、改动区段与键、关键参数、每条校验命令与结果、未验证项与风险。

## 工具地图

先找现成工具，再考虑写新脚本。

| 需求 | 命令 |
| --- | --- |
| 看一张图有什么 | `python .dsh/skills/ra2-map-architect/scripts/map_edit.py info --src maps/<name>.yrm` |
| 读回并原样写回 | `... map_edit.py read --src <in> --out <copy>` |
| 改任意合法键 | `... map_edit.py set --src <in> --out <out> --set Section:Key=Value` |
| 改单个航点 | `... map_edit.py waypoints --src <in> --out <out> --set <index>=<packed>`，坐标写法用 `--set <index>=<x>,<y>` 或 `--cell <index>=<x>,<y>`（`scripts/map_edit.py` 的 `cmd_waypoints`） |
| 整体换地形 | `... map_edit.py terrain --src <in> --out <out> --tile <tile> --z <z>` |
| 地形逐格导出 / 回写 / 补丁 | `... terrain_codec.py export --src <map> [--out <csv>] [--grain cell\|record] [--layout table\|map]`（`--layout map` 出**整图**、无表头：iso 记录网格 CSV + 内嵌图/canvas 的 HTML + 矩形/等距 PNG，1 记录=1 格）、`... terrain_codec.py import --src <map> --table <csv\|json> --out <out>`、`... terrain_codec.py patch --src <map> --patch <csv\|json> --dry-run --out <out>` |
| 地形坐标互查（cell / sector / iso / 航点） | `... terrain_codec.py lookup --src <map> --cell 12,34`（显示格）、`--iso <x>,<y>` 或 `--packed <n>`（iso）、`--sector E1` |
| 带坐标诊断图 / 无损往返 | `... terrain_codec.py render --src <map> --sector E1 --view both --out <png>`；`... terrain_codec.py verify --src <map> --roundtrip` |
| 格式化水陆边缘（陆侧 ClearTile + 水侧 WaterSet 首格，统一 z） | `... format_shore.py --src <in> --out <out> --axis h\|u\|x\|y --anchor <N> --rows <R> --land-rows <K> [--land-side +\|-] [--z <Z>]`（先 `--dry-run`；`--selftest`） |
| 移植崖/坡补丁（逐格照抄 `(tile,sub)`，z 加偏移） | `... add_cliff.py --stamp --src <in> --out <out> --patch <NAME> --at <x>,<y> --dz <N>`；另有 `--extract` / `--verify` / `--list` / `--selftest`，补丁数据在 `references/cliff-patches.toml` |
| 查剧场瓦片区间 / 诊断崖件 | `... theater_terrain.py --dump-bands --theater snow`、`--verify-cache`、`--selftest`；`... cliff_oracle.py --map <map>`（RMG 件号表诊断，非真理来源） |
| 修复放大图地形（越界格 / 杂 z / 过渡带 / 崖面 / 坡道） | `... repair_terrain.py --src <in> --out <out> --drop-stray --normalize-z --shore auto --lip auto --ramp auto [--name "<ASCII>"]`（先 `--dry-run`；`--verify --before <src>`；`--selftest`），模板在 `references/cliff-run-template.toml` |
| 增删 `[Terrain]` 对象 | `... map_edit.py objects --src <in> --out <out> --add <packed>=<Object> [--remove <packed>]` |
| 改灯光 | `... map_edit.py lighting --src <in> --out <out> --set Key=Value` |
| 按用例整图生成 | `... build_map.py build --case <case> --out <out>` |
| 加/换一道岩石墙（四朝向） | `... scripts/add_wall.py --src <in> --out <out> --rock SROCK01 --axis h|u|x|y --thickness 3 --gaps "3,3" --replace --register-terrain-type --immune`（`--selftest`） |
| 按户刷兵（动作 80） | `... scripts/add_drop.py --src <in> --out <out> --team-prefix WLS-APOC --units "3,APOC" --at "60:0" --at "120:2" --seats 4`（`--selftest`） |
| 追加单条触发器 | `python tools/build_maps.py addtrigger --src <in> --out <out> --name <NAME> --event 13:60 --action "1,16,0,0,0,0,0,0,A" [--repeat 0\|2] [--dry-run]`；只往已有四段里各追加一行，不改原有字节 |
| 用用例验证既有图 | `... build_map.py verify --src <map> --case <case>` |
| 生成侧断言（Header/布局/部署） | `... assert_map.py --src <map> [--expect <case>]` |
| 触发器断链视图 | `... check_triggers.py --src <map> [--json]`，共享门禁的薄封装 |
| 唯一结构门禁（结构/触发器/几何） | `python tools/check_ini.py --profile map --fail-on error <map>` |
| 用例验收（期望 + 基线） | `python .dsh/skills/ra2-write-validator/scripts/validate.py map --src <map> --expect <toml> --strict` |
| 内嵌 rules 归属 | `... rules_gate.py --rules <rulesmd.ini> --map <map> --expect <toml>` |
| 批量重建与审计 | `python tools/build_maps.py <sub>`，sub 取 `audit`、`modes`、`uniform`、`retrigger`、`nohunt`；`modes` 用 `--dir`，其余用 `--src`（`uniform`、`retrigger` 还要 `--out`） |

**成品配方（参数 + 可复制行）**：三列岩墙/缺口见 `references/map-objects.md` §7；按户刷兵（动作 80）见 `references/triggers.md` §6。两页都给出了可复制的参数组合；实机结论按页内标注，没观察到的只写静态推断。

`tools/veramap.py` 是纯库，没有 CLI；要么被上面的脚本 import，要么自己写几行调用。`map_edit.py` 故意不实现触发器与 overlay 编辑（`scripts/map_edit.py` 模块说明「Not implemented yet」），触发器整块走 `build_maps.py`。

## 区块与行契约

键是开放的：任何引擎可接受的键都允许写，禁止维护键白名单。安全来自结构、引用与坐标的闭环，而不是限制键名。

| 区段 | 行契约 | 要点 |
| --- | --- | --- |
| `[Basic]` | `Key=Value` | 地图元数据；`GameMode` 过滤名大小写敏感且全小写，缺失时按 `standard` 处理（`docs/map-format.md:30-31`） |
| `[Map]` | `Key=Value` | `Size`、`LocalSize`、`Theater` 的事实来源（`maps/SuperAI-Flat120.yrm:13-16`） |
| `[Lighting]` | `Key=Value` | 光照明细；缺键让引擎用默认值，不要整段复制 |
| `[Header]` | `WaypointN=X,Y` | 大厅半格坐标，`N` 从 1 起；`NumberStartingPoints` 等于航点数（`scripts/map_codec.py:212-214`） |
| `[Waypoints]` | `序号=packed` | 序号从 0 连续；值是 `y*1000+x`，x/y 是 iso 格坐标（`tools/veramap.py` 的 `pack_cell`），不是显示格 |
| `[IsoMapPack5]` | `序号=base64` | 只经 `decode_terrain` / `encode_terrain` / `uniform_terrain` 修改 |
| `[Terrain]` | `packed=类型名` | 键是格子，不是序号；类型名必须已在该剧院/`[TerrainTypes]` 注册。Overlay 名（`SROCK01`/`TROCK01`）写进来只会得到空占位、**不渲染**（除非先注册 TerrainType，见 `references/map-objects.md`） |
| `[CellTags]` | 格子到标签的映射 | 当不透明段；样例为空段（`maps/SuperAI-IceLake-120-NoOre.yrm:1048-1049`），仓库没有写入代码 |
| `[Triggers]` | `ID=所有者,<none>,名称,禁用,Easy,Medium,Hard,转移` | 键是触发器 ID；与 `[Events]`、`[Actions]` 同名，`[Tags]` 第三字段引用它 |
| `[Events]` | `ID=<COUNT>,种类,参数类型,值` | 行形状与 `COUNT` 语义见触发器四段模型 |
| `[Actions]` | `ID=<COUNT>,种类,P1..P6,航点` | 行形状与 `COUNT` 语义见触发器四段模型 |
| `[Tags]` | `键=重复,名称,触发器ID` | 键可以是数字或字符串（样例 `ZAIKEEPANCHOR`，`maps/SuperAI-Flat120.yrm:171`） |
| `[Structures]` | `序号=所有者,类型,生命,X,Y,朝向,标签,...` | 最小行可只写到标签；已有长行原样保留 |
| `[Units]` | `序号=所有者,类型,生命,X,Y,朝向,任务,标签,...` | 字段位置固定，不要省略中间字段 |
| `[Infantry]` | 与 `[Units]` 同形，可能多一个子格字段 | 以同区段样行为准 |
| `[Aircraft]` | 与 `[Units]` 同形 | 以同区段样行为准 |
| `[OverlayPack]` 与 `[OverlayDataPack]` | base64 压缩流 | 成对编辑；没有往返验证就整段保留或成对删除（`tools/build_maps.py` 的 `cmd_ice` 成对 `drop_sections`） |

对象区段的通用规则：

- 字段位置固定，最小行形可以省略尾部字段，但不能省略中间字段。写前复制一行同区段样行，逐槽替换。
- 新键取 `max(现有数字键)+1`，不要重排或复用已删除的编号，因为标签、索引与触发器都按编号引用。
- 标签字段必须指向 `[Tags]` 里存在的键；否则对象能载入但触发器不生效。

## 坐标与几何

- 航点打包：`packed = y*1000+x`，x/y 是 **iso 格坐标**（不是显示格），`x` 必须小于 1000，`unpack_cell` 是逆运算（`tools/veramap.py` 的 `pack_cell` / `unpack_cell`）。
- `[Header]` 用另一套半格坐标：`WaypointN=((x-y+512)//2,(x+y+1)//2)`，`N` 从 1 起，`WaypointN` 对应航点 `N-1`（`scripts/map_codec.py:193-214`）。改完 `[Waypoints]` 必须同步改 `[Header]`，否则大厅会列出地图上不存在的出生点。
- 所有对象坐标都要落在菱形内，且该格在地形记录里存在；只出现在缩略图或 `LocalSize` 里不算（`tools/veramap.py` 的 `playfield_bounds` / `in_playfield`；缩略图字段由 `map_geometry_value` 跳过）。
- 每个出生点都要能放下建造厂地基：以单位格为 MCV，展开原点在 `cell-(1,1)`。用 `starts_deployable` 逐个检查（`tools/veramap.py` 的 `starts_deployable`），别只查格子存在。

### 地形逐格编码与诊断（terrain_codec.py）

```powershell
... terrain_codec.py export --src <map> --out <csv>            # 逐格导出；--grain record 导记录
... terrain_codec.py patch  --src <map> --patch <csv|json> --dry-run --out <out>   # 稀疏改格
... terrain_codec.py lookup --src <map> --sector E1           # cell/iso/sector/航点互查
... terrain_codec.py render --src <map> --sector E1 --view both --out <png>        # 带坐标诊断图
... terrain_codec.py export --src <map> --layout map --out <map>.map.csv           # 整图：iso 记录网格 CSV + 图/canvas HTML + 矩形/等距 PNG
```

**整图视图（`--layout map`）**：每个视图一个文件（CSV、HTML、矩形 PNG、等距 PNG），
**无表头、无索引、无图例、无页面标题**。坐标是
**iso 记录格**（编辑器口径），不是显示格：**1 条 `[IsoMapPack5]` 记录 = 1 格**，ground 与 pair 各算一格，
所以 9 条连续记录就是 9 列、2 条就是 2 列。`.map.csv` 的列是 `iso_x`（向右）、行是 `iso_y`（向下），
范围取所有记录的 min..max（不是 `Size=`，wls 图 653×653），纯网格、无注释/行号/列号；每格 `TAG:z`
（`RAMP:2`、`WATER:0`、`CLEAR_UNPAINTED:0`——65535 是真实瓦片，不聚合）；包围盒内没有记录的位置
默认写 `OUTSIDE`，`--map-token compact` 时写 `--` 并把有记录的格缩成 `R02`/`W00`/`.00`。
**原始 iso 是唯一事实**（CSV/PNG 的记录格不变）；HTML 的 screen 只是派生显示：
`u = iso_x - iso_y`、`v = iso_x + iso_y`、`screen = (u - min_u, v - min_v)`，wls 图左上 `(1,504) → (0,0)`；
等距轴上顶边从左到右 iso_y 递减（x 增、y 减）是正常轴方向，不是错位。
`.map.html` 是单页：**一个内嵌 `<img>`（base64 的 scale=2 等距 PNG）+ 一个透明 `<canvas>` 命中层 +
隐藏 tooltip**，记录数据以 base64 二进制内嵌（约 1.2MB），悬停 O(1) 命中并显示
`screen x=0 y=0 | iso x=1 y=504 | RAMP z=1`；没有 151k 个 `<polygon>`、table、表头、图例、标题、
坐标轴；JS 不可用时 `<img>` 仍显示整图。旧版 28MB / 151k polygon 近崩溃，新版约 1.3–1.8MB。
`.map.png` 按 iso 网格画色块，`.map.iso.png` 每条记录画一个菱形（z 参与纵向偏移）；两张 PNG 都
无文字/轴/标签。默认四件全出；`--no-html`/`--no-png` 可裁（`--no-png` 不影响 HTML 内嵌图），
`--map-html`/`--map-png`/`--map-iso` 指定路径，`--map-scale` 设独立 PNG 每格像素（默认 6；HTML
内嵌图固定 2）。
全量 wls 图（653×653）的 CSV 约 8MB，要小就 `--map-token compact`，或 `--no-html`/`--no-png`。
token 的 z 取 `cell.effective_z`（可见层），不是 table 的 ground 原始 z（`--layout table` 的 `z` 列）。
**显示格只服务 `--layout table`、`lookup`、`sector`、`render` 诊断**，1 显示格聚合 1–2 条记录，
不能拿显示格宽度去和编辑器比。给另一个会话指格时直接发整图或 CSV 的对应行/格；`map.csv`/HTML/PNG
都是只读展示格式，**不能** `import`（`import --table <map.csv>` 与 `--layout map --grain record`
都是 exit 2）；回写仍用 `--layout table` 的 cells/records 表。

- **地图视图用 iso 记录格**：`--layout map` 的列/行是 `iso_x`/`iso_y`，**1 条记录 = 1 格**（ground、pair
  各一格），所以 9 条连续记录是 9 列、2 条是 2 列，宽度直接对得上编辑器。
- **显示格 vs iso（table / lookup）**：`[IsoMapPack5]` 用 `iso_x,iso_y`（`iso_x = x+y+1`、`iso_y = y-x+W`，pair 再 +1）；
  `[Waypoints]` 的 packed、`[Structures]`/`[Units]`/`[Infantry]`/`[Aircraft]` 的 X,Y 都是 **iso 格坐标**
  （`packed = y*1000+x` 里的 x,y 是 iso）；`lookup --cell` 收显示格，`--iso` 收 iso，`--packed` 收航点
  packed（内部先 unpack 成 iso 再投影）。三者不要混。
- **显示格会折记录**：1 个显示格聚合 ground 与 pair 两条记录，`--layout table` 的 `x,y`、`lookup --cell`、
  sector 与 `render` 都按显示格；所以**画 9 条连续记录的路，显示格表只会看到 4–5 格**，不能拿它和编辑器宽度比。
- **`[Header]` 是第三套坐标**：`WaypointN=((x-y+512)//2,(x+y+1)//2)` 是半格投影，与上面的 iso packed
  不同；改完 `[Waypoints]` 必须同步重算（`scripts/map_codec.py:193-214`）。
- **sector 只服务表格与查询**：`x // N, y // N + 1`（默认 `N=16`），只出现在 `--layout table` 的
  `sector_id` 列、`lookup --sector` 和 `render --sector` 的定位里；整图视图是 iso 记录网格、不分块，
  `--sector-size` 不影响 CSV/HTML/PNG 的形态。
- **`tile=65535`**：`CLEAR_UNPAINTED`，引擎回退 ClearTile，**不因 tile 判 blocked**；邻格
  `|Δz| >= 2` 才给 `BLOCKED_HEIGHT`。只有 `BLOCKED_WATER`/`BLOCKED_CLIFF`/`BLOCKED_HEIGHT` 是阻断提示。
- **无损**：只重编码 `[IsoMapPack5]`，段外字节与记录顺序、6 个字段（iso_x, iso_y, tile, sub, z, legacy）
  必须不变；`--out` 等于 `--src` 是 exit 4，改图写副本；`[Digest]` 不更新。
- **输出位置**：默认 `%TEMP%/map_codec/<stem>/`（`MAP_CODEC_TMP` 可改根），要别的落点就 `--out`；
  不要写进仓库或 `.dsh/tmp`。
- **改图后必须 `render` 预览**改动区，与 `verify --roundtrip` 的 PASS 一起交付；只跑 verify 不算完成。

## 触发器四段模型

```ini
[Triggers]
<ID>=<HOUSE>,<none>,<NAME>,<DISABLED>,<EASY>,<MEDIUM>,<HARD>,<TRANSFER>

[Events]
<ID>=<COUNT>,<KIND>,<PARAM_TYPE>,<VALUE>

[Actions]
<ID>=<COUNT>,<KIND>,<P1>,<P2>,<P3>,<P4>,<P5>,<P6>,<WAYPOINT>

[Tags]
<ID>=<REPEAT>,<NAME>,<TRIGGER_ID>
```

- 四段共用同一个 ID。`[Triggers]`、`[Events]`、`[Actions]` 的键必须同名，`[Tags]` 第三个字段指向它。
- ID 惯例是 8 位十六进制（`01000000`），但 `[Tags]` 的键允许任意名字，样例里有 `ZAIKEEPANCHOR`（`maps/SuperAI-Flat120.yrm:171`）。
- `[Actions]` 第一个数字是动作条数，不是动作编号。一条动作 8 个 token，`1,16,0,0,0,0,0,0,0` 读作“1 条动作 16”（`docs/map-format.md` §5.2）。
- 第 8 个 token 是航点，写字母：`A` 是 0，两位字母是 `26 * 第一个 + 第二个 + 26`（`docs/map-format.md` §5.2）。
- 计时器是事件 13，单位秒，内部按 1 秒 15 帧换算（`docs/map-format.md` §5.2）。
- `[Tags]` 的 `REPEAT`：`0` 一次性，`2` 可重复并重置计时器，`1` 是特殊语义，别拿来当循环（`docs/map-format.md` §5.2）。
- 单值上限按 511 字节卡（`check_ini` 的 `map/value-too-long`），文档写 512，取更严的那个。动作多就拆触发器，不要指望引擎截断后还能跑。
- 计时器事件是 Logic 标签，每帧轮询，不需要挂到房屋或单位上（`docs/map-format.md` §5.2），`<HOUSE>` 写 `<none>` 也能跑（样例 `maps/SuperAI-Flat120.yrm:161`）。

## 联动约束

- 航点动作必须落在真实航点上。动作里的字母解出索引，索引要在 `[Waypoints]` 里；航点还得同时满足“在可玩区菱形内”和“放得下 4x4 建造厂”（`tools/veramap.py` 的 `starts_deployable`）。两条缺一条，动作静默不执行，日志里没有报错。
- 航点编号保持 0 起连续。`replace_waypoints` 会重排成 `0..n-1`（`tools/veramap.py` 的 `replace_waypoints`）；手工插单个航点时别留空洞，缺号会被 validator 判 error，`[Header]` 的计数也会对不上。
- 动作里的航点只认 `[Waypoints]` 的 0 起索引，不认 `[Header]` 的 `N`；两者错位时以 `[Waypoints]` 为准，再把 `[Header]` 投影回去。
- `[CellTags]` 当不透明段。样例该段为空（`maps/SuperAI-IceLake-120-NoOre.yrm:1048-1049`），仓库没有写入代码；`flat` 重建会把它连同其他对象段整段清掉（`tools/build_maps.py` 的 `cmd_flat` 调 `vm.drop_sections(vm.OBJECT_SECTIONS)`）。没有验证过的写入样例，就别把业务引用挂在这里。
- 局部变量是运行时状态。触发器里的局部变量、计数、随机数只活在局内，地图文件没有持久化键（`scripts/rules_gate.py:38-45` 的段清单里没有它），不要为它编造 section 名或键名。
- 内嵌 rules 决定触发器能引用谁。动作里写的国家、房屋、队伍、脚本、单位类型，必须在同一张图的内嵌段或 `rulesmd.ini` 里存在，`rules_gate.py` 查的就是这层归属（`scripts/rules_gate.py:36-45`）。
- 地图预置的建筑不可靠。属于本地玩家的建筑载入时被删；写国家名（如 `Americans`）的 AI 建筑对不上 `Computer1..N`；只有中立与特殊房屋保留（`docs/map-format.md:114-121`）。要开局有东西，用部署单位或触发器生成。
- 触发器与地图其余部分共享编号空间。新增触发器前先读回现有键，撞了 ID 会被共享门禁当 `map/duplicate-id` 报 error，也会让 `[Tags]` 指向错的触发器。

## 校验

### 引用闭环

闭环有四层，缺一层就会出现“门禁全绿但不生效”。

1. `[Tags]` 第三个字段命中 `[Triggers]` 键。
2. `[Triggers]` 键在 `[Events]` 与 `[Actions]` 里同名存在。
3. `[Actions]` 的航点字母解出的索引在 `[Waypoints]` 里。
4. 内嵌段与 rules 里的类型名真实存在。

四层由共享门禁一次检查，不要拆成三条命令：

```powershell
python tools/check_ini.py --profile map --fail-on error maps/<name>.yrm
```

判据：退出 0 且末行 `PASS` 通过；退出 1 打印 `map/orphan-tag`、`map/orphan-event`、`map/orphan-action`、`map/action-waypoint`、`map/waypoint-outside-playfield`、`map/waypoint-not-deployable` 等 code 就是断链或几何失败；退出 2 是参数或读文件失败。

`map/action-waypoint-literal` 是 note 不是错。不吃航点的动作（例如动作 16 揭图）在第 8 字段写 `0` 是既有样例的写法（`maps/SuperAI-Flat120.yrm:166`）；但吃航点的动作写成数字会静默失效，所以只认字母。要叠加用例期望或旧图基线，再用 `ra2-write-validator` 的 `validate.py`，它只补期望层，不重复结构检查。

### 校验链

每次写出后按序执行；失败即回退，不进入下一步。

1. **编码与结构**：文件仍能按 latin-1 解码；换行风格与源文件一致；没有新增 BOM 或 UTF-8 多字节序列。每个区段头唯一且成对闭合；同一区段内键不重复（触发器 ID 重复是 error，其他结构重复键是 warning，写方按 error 标准清零）；没有失去区段归属的续行。文本 diff 除目标行外逐行相同，空白、注释、区段顺序没有顺带变化。
2. **编号**：对象与触发器键唯一；新键等于旧最大值加一；没有把既有编号重排；`[Header]` 的 `NumberStartingPoints` 等于航点数。
3. **引用**：按“引用闭环”四层跑一次 `check_ini --profile map`；每个触发器引用的航点都存在；内嵌类型名在 rules 里存在。对象 tag 字段的归属仍由写图者按 `[Tags]` 约定自查，门禁尚未覆盖这一层。
4. **坐标**：所有对象格在菱形内且有地形记录；每个出生点通过 `starts_deployable`；`[Header]` 的每个 `WaypointN` 与 `[Waypoints]` 的 `N-1` 号逐一对应。
5. **地形与二进制**：`decode_terrain` 的记录数与改动前同量级；重编码后再解码得到相同记录序列；只有 `[IsoMapPack5]` 变化；`[OverlayPack]` 与 `[OverlayDataPack]` 同时存在或同时缺失，没有往返验证就不要改其中任何一个。改过地形就跑 `python .dsh/skills/ra2-map-architect/scripts/terrain_codec.py verify --src <图> --roundtrip`：末行 `PASS`，且 `roundtrip-records` 与 `roundtrip-outside` 都是 `OK`。
6. **引擎载入**：`vera20k.exe --probe --ra2-dir <数据目录> --mod <模组> --map <绝对路径>` 退出码为 0，且 `max_start_waypoints` 等于航点数。该模组已安装时可用 `python tools/check.py --game-dir <游戏目录> --mod <模组> --only-map <地图>` 包装这项检查（`tools/check.py:127-132`）。新增地图后跑 `python tools/build_maps.py modes --dir maps`；改出生点后跑 `python tools/build_maps.py audit --src <地图>`。
7. **语义标注**：`--probe` 只证明能载入；规则与触发器效果必须在游戏内或启动日志里看到。没观察到就写“未验证”，不要写成“已生效”。

## 内嵌 rules 覆写

目标是让规则只在这张图上生效，且 diff 能一眼看完。

- 区段名与 `rulesmd.ini` 完全一致；只写要改的键，不整段复制，不重述默认值。
- 覆写块集中放在地图原生区段之后；若 `[Digest]`、`[Preview]`、`[PreviewPack]` 在文件末尾，就插在它们之前，保持这些区段原位原值。
- 在覆写块前写注释清单，逐条记录区段、键、原值、新值与原因，便于审查与回退。注释不参与引擎解析。
- 一次只服务一个意图。不要在同一张图里混入互不相关的规则、单位与触发器改动。
- 覆写区段不要与 `[Basic]`、`[Map]`、`[Lighting]` 等地图元数据区段混用；它们同名但不是规则。
- 归属先用 `rules_gate.py` 判：`MAP_SECTIONS` 里的段归地图自身，其余段被当作内嵌覆写去 `rulesmd.ini` 找同名段（`scripts/rules_gate.py:36-45`）。
- 语义验证只能靠实际观察：`--probe` 只证明能载入，`rules_digest` 是文件内容哈希而不是解析摘要，未知键也不会报错（`docs/troubleshooting.md:229`）。没观察到效果就写“未验证”。

## 复用契约

工具地图表回答“用哪个”，这一节回答“要新增时怎么写”。

- 直接调用现有子命令完成整类操作（重建、只改地形、替换触发器等）。
- 调用 `veramap` 现成函数完成单点操作（区段定位、键读写、航点打包、地形编解码、触发器块）。
- 在 `veramap` 上新增函数扩展接口，保持 latin-1、CRLF 与区段语义不变。
- 仅当现有模块无法覆盖该格式时，才在 `tools/` 新建模块，并复用上述读写与打包函数。
- 新模块放在 `tools/`，注入路径后 `import veramap as vm`，不要复制 base64、LZO、航点打包或触发器拼装逻辑。
- `scripts/terrain_codec.py` 是 skill 包装层，主实现是 `tools/terrain_codec.py`：包装只注入 `tools/` 路径、转发子命令、按 `[Map] Theater=` 补 `--theater-ini`，不复制编解码。
- 子命令加进 `build_maps.py` 时三件齐备：`cmd_<name>` 函数、`argparse` 入口、写出前断言。
- 读入用 `vm.read_text`，写出用 `vm.write_text`；中间不要用文本模式 `open` 改写编码。
- 需要第三方库时只依赖 `tools/requirements.txt`；地形包缺 `lzokay` 就安装依赖，不要手写 LZO。
- 不改 `mod/` 下的生成物；地图改动留在 `maps/` 或用户指定路径。

写入共性规则（注册表追加、重复键、加载顺序、备份/回滚）见 `ra2-write-validator` 的写入契约。

## 编辑铁律

- 用文本切片改地图，不要整图重写。切片只替换目标键，未知 section 和未知键原样保留，这是“任意合法键可加”的前提。
- `set` 拒绝凭空创建 section，缺段直接抛 `KeyError`（`scripts/map_codec.py:110-112`）。这层保护是为了让拼错的段名不会静默多出一个块。`objects` 是唯一允许建段的动词，且只建 `[Terrain]`（`scripts/map_edit.py` 模块说明）。
- 保持编码与行尾。`read_map` / `write_map` 成对用，中间不要过一遍 UTF-8（`scripts/map_codec.py:39-47`）。
- 二进制段只碰 `[IsoMapPack5]`，且只走 `decode_terrain` / `encode_terrain` / `uniform_terrain`。单行 120 列、8 KiB 分块是编码约定，手写 base64 基本必错。
- 悬崖与边缘同样只走这组 decode/encode，不新增 codec：`format_shore.py` 只改带内记录的 `tile`/`sub`/`z`，`add_cliff.py` 只照抄补丁的 `(tile, sub)` 再加 `z` 偏移——两者都不合成瓦片、不碰别的区段。
- `retrigger` 是**四段整块替换**：一次替换 `[Triggers]`/`[Events]`/`[Actions]`/`[Tags]` 全部内容，不能靠它加单条。只加一条触发器的入口是 `python tools/build_maps.py addtrigger`（只向已有四段各追加一行，原有字节不变，要求图里已有四段）；只删 AIHunt 一类用 `nohunt`。`drop_sections(vm.TRIGGER_SECTIONS)` 只写在“明确要求清空全部触发器”的分支，并注明它会删这四段且不可回退（`tools/build_maps.py` 的 `cmd_retrigger`、`cmd_nohunt`；常量 `vm.TRIGGER_SECTIONS`）。不要对已有 `[Triggers]` 的图直接 `add_triggers`，它抛 `ValueError`（`tools/veramap.py` 的 `add_triggers`）。
- 内嵌 rules 段先用 `rules_gate.py` 判归属，再决定写在原生段还是覆写块。
- 新增合法键不需要改脚本。合法键集合由引擎决定，不由我们的白名单决定；脚本只保证不改坏别的行。
- 逗号列表值（如 `[Basic] GameMode=standard, teamgame, ...`）按**原样字符串**处理：整串读写，不按逗号取首项、不截断、不重排；取首项会静默改变模式过滤。
- 在副本上编辑，保留源图以便回退。报告里给出源图路径与回退方式，不要只给结果。

## 常见坑点

- **动作首数字写成动作编号**：整条触发器被按 N 条动作解析，静默作废；行形状见触发器四段模型。
- **航点字段写成数字**：动作解析拿不到航点索引就提前返回，没有任何日志；该字段只认字母，见触发器四段模型。
- **以为 512 字节能放满**：共享门禁卡 511，超了就拆触发器。
- **把 `REPEAT=1` 当循环**：`1` 是特殊语义，不是可重复值；取值见触发器四段模型。
- **以为计时器单位是帧**：事件 13 存的是秒，不是帧，写错会早到或晚到十几倍。
- **用 `set` 给不存在的段加键**：直接 `KeyError`。先确认段该不该存在，再走该段专用动词。
- **用全局 `get_value` 读同名键**：它取全文第一处，只跳过 `[Preview]` / `[PreviewPack]`（`tools/veramap.py` 的 `get_value`），`[Basic]` 与内嵌段有同名键时会读错段，用段级 helper（`section_values` / `section_rows`）。
- **对已有 `[Triggers]` 的图再插一块**：`add_triggers` 直接抛 `ValueError`，因为它不合并块。要换整块用 `retrigger`，只删某类用 `nohunt`，加单条用 `addtrigger`。
- **照抄注释里的默认值**：hunt 默认 60 秒（`trigger_block` 的 `hunt_interval`），`build_maps.HUNT_INTERVAL` 是 300，两者都在用；通用触发器没有全局默认，60/300 必须问用户。`docs/map-format.md` §5.4 已按此改。
- **以为 `MaxPlayers` 想写多少写多少**：引擎把它夹到 8 到 120（`tools/build_maps.py` 的 `assert_flat120`），超出的起点不会进对局；声明值小于实际航点数时，多出来的出生点被静默丢弃（同一函数里的 `MaxPlayers` 检查）。
- **在 `[CellTags]` 或预置建筑上挂业务**：前者被 `flat` 重建清空（`tools/build_maps.py` 的 `cmd_flat` 调 `vm.drop_sections(vm.OBJECT_SECTIONS)`），后者被载入逻辑删掉（`docs/map-format.md:114-121`），都会变成“配置写了但没发生”。
- **用 `[Preview]` 的 `Size=` 当地图尺寸**：它是缩略图尺寸，`[PreviewPack]` 是缩略图数据；样例里缩略图 360x120、地图 180x120（`maps/SuperAI-IceLake-120-NoOre.yrm` 的 `[Preview]` 与 `[Map]` 段）。
- **重算 `[Digest]`**：仓库没有它的算法，重写只会制造一个无法验证的值；样例里该段存在（`maps/SuperAI-IceLake-120-NoOre.yrm` 的 `[Digest]` 段），保持原样。
- **只删 `[OverlayPack]` 或只删 `[OverlayDataPack]`**：两者是配对；矿石等 overlay 会占格，可能让 AI 基地选址失败，要纯地形就成对去掉并同时关闭 `TiberiumGrows` / `TiberiumSpreads`（`docs/map-format.md` §4.4）。
- **显示格、iso、航点 packed 混用**：`[Waypoints]` 的 packed 与 `[Structures]`/`[Units]` 的 X,Y 是 **iso 格坐标**（与 `[IsoMapPack5]` 同源），不是显示格；`--cell` 收显示格，`--iso`/`--packed` 收 iso——混用会查错格。
- **把 `tile=65535` 当 void**：它是「无瓦片」，引擎回退 ClearTile，单看 tile 不判阻断；`BLOCKED_HEIGHT` 来自邻格 `|Δz| >= 2`，`CLEAR_UNPAINTED` 不是墙。
- **拿 `--sector-size` 当整图口径**：它只改 `--layout table` 的 `sector_id` 与 `lookup`/`render` 的 `--sector` 标签；整图是 iso 记录网格、不分块，跟它无关，也不存在「改图和看图要对齐 sector」的问题。
- **拿显示格宽度对照编辑器**：编辑器与 `--layout map` 都是 1 条 `[IsoMapPack5]` 记录 = 1 格；显示格把 ground/pair 折成 1 格，9 条记录的路在显示格里只剩 4–5 格、2 条水道只剩 1 格——宽度对不上是显示格口径，不是地图丢了格。
- **模式过滤名大小写写错**：引擎按大小写敏感的相等匹配，键缺失时地图只进 `standard`；重建地图时保留原值或显式重写（`docs/map-format.md:30-31`）。
- **用“载入没报错”证明规则或触发器生效**：引擎静默接受未知键，效果必须在游戏内或启动日志里看到（`docs/troubleshooting.md:229`）。
- **把 `mod/` 下的生成物当地图源来改**：地图改动留在 `maps/` 或用户指定路径。
- **把 Overlay 名写进 `[Terrain]`**：`SROCK01`/`TROCK01` 是 OverlayType，不先在 `[TerrainTypes]` 注册就只是空占位——挡路勉强有、永远不渲染（`references/map-objects.md` §1、§7）。
- **动作 80 少写 P1**：`80,<队名>` 会把参数类型当 0，静默不刷；正确是 `80,1,<队名>`（`references/triggers.md` §6）。

## 完成定义

- 输出文件在用户指定路径，扩展名与内容一致，能按 latin-1 读回。
- 请求中的每个区段、键、对象、触发器、覆写都有落点；没有顺手加入的无关改动。
- 校验链与引擎载入全部通过，命令与结果写进报告；`map_edit.py info` 的触发器条数与航点数与本次任务目标一致。
- `check_ini.py --profile map` 末行 `PASS` 且退出码 0；`validate.py map --expect ...` 输出 `RESULT: PASS` 且退出码 0；`assert_map.py` 末行是 `assert_map: N assertions PASS` 且无 FAIL；`check_triggers.py` 末行 `OK ...` 且退出码 0。
- 地形改动必须附**改动区 PNG**（`terrain_codec.py render`）与 `terrain_codec.py verify --roundtrip` 的 `PASS` 输出；没出图的地形改动按未完成处理。
- `[Header]` 的 `NumberStartingPoints` 等于航点数，`WaypointN` 与航点投影一致；内嵌段名能在 `rulesmd.ini` 找到，动作引用的类型名真实存在。
- 语义类改动标注“已观察”或“未验证”，不把静态通过冒充实机验证。
- 改动可回退：保留源图副本或写明回退命令；缺项先回问，用户明确授权才取默认，假设与未验证项写进报告，不把猜测写成事实。
- 新增或修改的工具代码通过自身断言，并保持对既有子命令的兼容。

## 边界

- 只做静态产物：结构、编号、引用。实机出动率、帧率、观感另测，不要把门禁绿当成已验证。
- 不改 `tools/` 既有子命令的行为；需要新检查就按复用契约加到 `tools/` 或脚本里，不要在文档里描述不存在的功能。
- `references/` 下是早期笔记，与本文件或脚本冲突时以本文件和实测为准。

## 实战回灌要点（结构图）

> 从端到端建图总结出的硬规则。只增不改；静态推断与实机结论分开标注。

- **尺寸**：随机图只有 160/250/350/500 四档（`docs/build.md:119`）；小图菱形按绝对 `u=x+y` 定位，复用 donor 会缺格。按 `playfield_cells` 复算格集，并断言「记录格集 == playfield 格集」。
- **隘口**：`barrier_cells` 只产整墙；开口用 `add_wall.py --gaps`，按 `u` 排序、严格在墙内部（两端贴边）、保持 1 格厚 4-连通；补回开口后 4-邻接自由区应为 2 块，否则缺口不是唯一通路。
- **计数语义**：`assert_map` 按 seam 读 `count`，`validate.py` 按 8-邻接长条簇计数；N 个开口 → `seams×(N+1)` 簇。case 在 `[expect]` 覆写 `barriers`/`regions`，不要改 `[build.barriers].count`。
- **无矿**：`TiberiumGrows/Spreads=no` 随 `[Basic]` 写；retail `rulesmd.ini` 没有 `[SpecialFlags]` 段，复制 IceLake-NoOre 的该段不是实现无矿的必要条件（`validate.py` 把 `specialflags` 当地图本地段）。
- **席位**：`MaxPlayers` 会被引擎夹到 8，不能反推可玩席位数；地图没有逐席 Controller/阵营字段，分组只由航点顺序 + 大厅决定。
- **验收口径**：默认静态门禁（`check_ini --profile map` + `assert_map --expect` + `validate.py map --strict`）；`--probe` 与安装必须用户明确要求，不写进默认验收链。
- **落点**：产物写用户指定路径；默认不写 `maps/`、不改 `README.md`/`AGENTS.md` 的地图计数——那是发布动作，不是建图动作。
- **静态边界**：岩石是否真封路、无矿是否真生效只能标「静态推断」，不得写「已验证」。

### 触发器 · 按户刷兵

- **动作 80 的归属不在触发器**：VERA20K 的增援 owner 取 `TeamType.House=`（引擎侧结论，静态门禁证明不了）；触发器 house 只影响条件，写 `<none>` 也能执行。「每家 N 辆」= 每户一条触发器 + 每户一个 `House=<Player @ X>` 的 TeamType，没有一条触发器通吃的写法。
- **动作 80 的落点要留空**：全步兵队落在建筑旁时，引擎会改从该建筑出口出兵、出口被拒就丢弃该队员，出生航点必须选在 3×3 内没有任何建筑的格子。
- **`<Player @ X>` 与航点字母同构**：A..Z、AA..AZ、BA..、CA..、DA..DP 覆盖 120 席（`.dsh/skills/ra2-yr-vera20k-ini/data/vera20k/docs/map-format.md:108-112`）；119 号是 `DP`，航点字段只认字母，写数字会静默失效。
- **`House=` 只认字母槽位**：TeamType 的 `House=` 写成 `<Player @ 0>` 解析不到房屋、队伍静默不建，必须写 `<Player @ A>`（两位块 AA..DP 同理）。
- **地图内嵌 AI 段是正确落点**：`[TaskForces]/[ScriptTypes]/[TeamTypes]` 由 scenario pass 叠加到 aimd；只加触发器四段而不建这些段 = 静默不刷，ScriptType 缺失时动作 80 直接返回。
- **零改动证明**：剥离新增块与新增行后必须与输入逐字节相同；原有行换行字节不变。CRLF 头 + LF 主体混排的图不能用「按首个换行统一」重写。
- **可重入**：块插入带 marker，重跑时整块剥离（含前置空行），否则累积空行、幂等失败。
- **检查**：`check_ini --profile map --fail-on error` + `check_triggers.py` + 每户 ID 四段同名 + 动作 80 航点解出 1..119 且等于 `House=` token。

### 触发器 · 单条与整块

- 加一条触发器走 `python tools/build_maps.py addtrigger`（向已有四段各追加一行，原有字节不变）；`retrigger` 只用于四段整块替换，不能加单条。
- 触发器间隔：hunt 默认 60（`trigger_block` 的 `hunt_interval`）；通用触发器没有全局默认，60/300 必须问用户。
