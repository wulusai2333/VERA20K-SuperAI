# terrain_codec：`.yrm` / `.map` / `.mpr` 地形的编解码、补丁与校验

`tools/terrain_codec.py` 处理地图里唯一的二进制段 `[IsoMapPack5]`：

- 解码 / 编码 / CSV / JSON 导入导出；
- 整张地图的 CSV / HTML / 矩形 PNG / 等距 PNG（`export --layout map`，两种视图）；
- 按显示格稀疏打补丁（`patch`）；
- 按格 / sector / iso / 航点打包值查询（`lookup`）；
- 不变量与往返校验（`verify`）；
- 调用 `tools/terrain_render.py` 出诊断 PNG（`render`）。

旧名 `tools/map_codec.py` / `tools/map_render.py` 保留为兼容 shim：只做 `sys.path`
注入与 re-export（含 `main`），实现全部在 `terrain_codec.py` / `terrain_render.py`。
旧命令继续可用，新代码与文档以 `terrain_*` 为准。

它**只替换 `[IsoMapPack5]` 的段体**，段外字节逐字节不变；不写 `mod/**`，也不碰原始地图。
LZO/base64 与 INI 文本读写全部复用 `tools/veramap.py`，本工具不复制这些实现。

## 1. 坐标协议（唯一权威）

```text
显示格 (x,y): 0 <= x < W, 0 <= y < H            （对话、sector、patch、render）
iso 记录 (iso_x,iso_y): [IsoMapPack5] / [Waypoints] 的空间
x = (iso_x - iso_y + (W-1)) // 2
y = (iso_x + iso_y - (W+1)) // 2
ground 逆投影: iso_x = x + y + 1, iso_y = y - x + W
pair   记录: iso_x = x + y + 2, iso_y = y - x + W
```

一个显示格有 1–2 条 iso 记录：`ground`（`iso_x = x+y+1`）和 `pair`（`iso_x = x+y+2`）。
末列 `x == W-1` 允许只有 ground。两条记录必须在同一 `iso_y`、`iso_x` 相差 1。

**不要**混用 `[Header]` 的 `((x-y+512)//2,(x+y+1)//2)` 投影——那是另一套坐标。

## 2. 记录与空覆盖

每条记录 11 字节，按 `[IsoMapPack5]` 原始流顺序编号 `rec = 0..N-1`：

```c
struct IsoCell { int16 x; int16 y; int32 tile; uint8 sub; uint8 z; uint8 legacy; };
```

- `tile == 65535` 是 **no-tile**：VERA20K 回退 ClearTile，**该格本身不因 tile 判 blocked**；
  但它仍按 `|Δz| >= 2` 的高差规则参与判定，可能得到 `BLOCKED_HEIGHT`。
  工具把它标成 `terrain_set=UNPAINTED, terrain_tag=CLEAR_UNPAINTED`。
- 有的地图不填满 `Size=` 菱形：例如一张 W=504,H=112 的图只有 100899 条记录，
  期望 112784 条，56448 个显示格里 5948 格完全无记录。
  这类格 `MapCell.ground/pair` 都是 `None`，但 `mt.cells` 仍覆盖全部 `W*H`，导出的 CSV 行
  记录列留空；`import` **不会凭空造记录**，`patch` 命中空格直接报错。
- `effective_*`：`pair` 存在且 `pair.tile != 65535` 时取 pair，否则取 ground；空格用
  `effective_tile=65535 / effective_sub=0 / effective_z=0` 的哨兵。

## 3. 编码风格与换行

地图不存“风格”字段，工具按原段推断：

| 判据 | 结果 |
| --- | --- |
| 原 `[IsoMapPack5]` 最大 base64 行宽 `<= 80` | `fa2`（70 字符行，无 `(0,0)` 尾记录） |
| 否则 | `legacy`（120 字符行，`lzokay`，补 `(0,0)` 尾记录） |
| 段内 CRLF 多于 LF | `crlf` |
| 否则 | `lf` |

`import --style auto|fa2|legacy`、`--newline auto|lf|crlf` 可覆盖。两种写法都必须满足
`decode(encode(records)) == records`；FA2 只认 fa2 写法（见 `docs/map-format.md` §4）。

## 4. CSV

### 4.1 显示格（默认）

UTF-8 无 BOM、`\n`、每显示格一行，表头固定：

```text
x,y,sector_id,rec,iso_x,iso_y,tile_num,sub_tile,z,legacy,pair_rec,pair_iso_x,pair_iso_y,pair_tile_num,pair_sub_tile,pair_z,pair_legacy,effective_tile_num,terrain_set,terrain_tag,passable_hint
```

- `rec,iso_x,...,legacy` 是 ground 原始值；`pair_*` 是 pair 原始值。
- 没有配对的列留空。
- `import` 必须拿到全部 `W*H` 个 `(x,y)`，且每格 ground/pair 的 iso 必须与投影一致；
  缺行、重复 `(x,y)`、越界、字段非整数都会以 `文件:行` 报错并 exit 2。
- `import` 收集所有 `rec`，按升序还原原始流，要求恰好是 `0..N-1`。

### 4.2 记录粒度（`--grain record`）

```text
rec,iso_x,iso_y,tile_num,sub_tile,z,legacy,x,y,sector_id
```

一行一条原始记录，`rec` 是流顺序。`import` 首列表头为 `rec` 时走记录模式。

## 5. JSON

`export --json FILE` 或 `--out FILE.json` 输出（默认仍写 CSV）：

```json
{"schema":"map_codec/v1",
 "map":{"path":"<map>","width":100,"height":100,"local_size":[2,2,96,96],
        "theater":"TEMPERATE","terrain_style":"fa2","newline":"lf",
        "records":19900,"sector_size":16},
 "cells":[{"x":0,"y":0,"sector_id":"A1",
   "ground":{"rec":0,"iso":[1,100],"tile":65535,"sub":0,"z":0,"legacy":0},
   "pair":{"rec":1,"iso":[2,100],"tile":65535,"sub":0,"z":0,"legacy":0},
   "effective_tile":65535,"terrain_set":"UNPAINTED",
   "terrain_tag":"CLEAR_UNPAINTED","passable_hint":"PASSABLE"}]}
```

空格写作 `"ground": null` / `"pair": null`。`import` 同时接受 CSV 和本 JSON；
JSON 的 `cells` 也必须是完整的 `W*H`。`newline` 序列化为 `lf` / `crlf`。
`map.sector_size` 是本次加载使用的 sector 边长（默认 16），与 `cells[].sector_id`
一致；CSV 表头不因 `--sector-size` 改变。JSON 的 `schema` 仍固定为
`map_codec/v1`（wire 名不变，避免破坏既有消费者）。

## 6. 地形标签与可通行提示

`tag_for_tile(tile, theater="TEMPERATE")` 从内嵌的 TEMPERATE 表查 `(terrain_set, terrain_tag)`。
表由 `.dsh/skills/ra2-yr-vera20k-ini/data/retail/temperatmd.ini` 的 82 个
`[TileSetNNNN]`（838 tile / 64 个非空区间）生成后内嵌，**运行时不依赖该文件**；
所有子命令都接受 `--theater-ini PATH`（export / import / patch / lookup / render /
verify / info），可从任意 theater 的 tile control INI 重解析表。未知 theater 回退
TEMPERATE 并 warning；未知 tile 也只作为 warning。

主要区间：0 Grass、1 Blank、2–21/29–48 Ramp、22–28/404–417 Height、49–88 Cliff、
89–130 Shore、148–175 Cliff/Water、277–292 Bridge、293–313/449–492 Road、
314–327 Water、328–367 Cliff、418/419–434 Rough Grass、435–444 Crops、
493/494–509/787–803 Sand、679–720 Shore。未命中的 SetName 归 `OTHER`，
`terrain_set` 保留原 SetName。

`passable_hint` 优先级：

1. `BLOCKED_WATER`：Water / Waterfall；
2. `BLOCKED_CLIFF`：Cliff / Cliff-Water / destroyable cliff；
3. `BLOCKED_HEIGHT`：4 邻域存在 `|Δz| >= 2`；
4. `DIAGONAL_PINCH`：以格为左上的 2×2 里恰有一对对角全通、另一对全被水/崖/高差阻断，**或** 1 格宽走廊（见下）；
5. `Z_JUMP_EDGE`：4 邻域存在 `|Δz| == 1`；
6. `RAMP` / `SHORE`；
7. `PASSABLE`。

`DIAGONAL_PINCH` = **2×2 对角挤缝** 或 **1 格宽走廊**：格本身可通行，且东+西
都被 block，或南+北都被 block（走廊宽度=1）。它仍算可通行，仅用于诊断高亮。

`is_blocked()` 只对前 3 项返回 True；65535 与无记录格**本身**不 blocked，但邻格高差
`>= 2` 时仍可能是 `BLOCKED_HEIGHT`（例如 `(0,100)` 本身是 65535，却因邻崖 `|Δz|=4` 被判阻断）。
这是沟通/高亮用的保守推断，不是引擎寻路复刻。

## 7. CLI

所有写命令都做覆盖保护：目标已存在需 `--force`；`--out` 与 `--src` 同一路径
（大小写不敏感）无条件 exit 4。默认输出目录是系统临时目录下的
`map_codec\<map-stem>\`（Windows 为 `%TEMP%\map_codec\<map-stem>\`）；
设置 `MAP_CODEC_TMP` 可替换临时根目录，`--out` 始终优先。

通用参数：

- `--sector-size N`：sector 边长（显示格数），默认 16，范围 1..256；决定
  `sector_id`（A1/E1/AA12…）、`lookup --sector` 的 bounds、cell/record CSV/JSON 的
  `sector_id` 与 render 的粗白线。`export` / `patch` / `lookup` / `render` /
  `verify` / `info` 支持；`import` 不支持（它按表还原记录，不需要 sector 网格）。
  `--layout map` 不分块，此参数只影响 `load`/table 数据，不改变四份地图输出的视觉。
- `--theater-ini PATH`：所有子命令支持，见 §6。
- `--tick-step N`、`--max-edge N`：仅 `render`，默认 4 / 6000；前者控制坐标
  刻度步进，后者是整图最大边，超出时按视图降 scale。
- `--sector-size` 不在 1..256 时 exit 2。

```text
export --src <map> --out <table.csv> [--json <table.json>] [--grain cell|record]
       [--layout table] [--sector-size 16] [--theater-ini <ini>] [--force]
export --src <map> --layout map [--out <stem>.map.csv]
       [--map-token full|compact] [--map-scale 6]
       [--map-html <file> | --no-html]
       [--map-png <file>] [--map-iso <file>] [--no-png]
       [--json <map.json>] [--sector-size 16] [--theater-ini <ini>] [--force]
import --src <map> --table <table.csv|json> --out <new.yrm>
       [--style auto|fa2|legacy] [--newline auto|lf|crlf]
       [--theater-ini <ini>] [--force]
patch  --src <map> --patch <patch.csv|json> --out <new.yrm> [--layer both|ground|pair]
       [--sector-size 16] [--theater-ini <ini>] [--dry-run] [--force]
lookup --src <map> (--cell X,Y | --sector E1 | --iso X,Y | --packed N)
       [--radius 1] [--json] [--sector-size 16] [--theater-ini <ini>]
render --src <map> --out <out.png>
       [--center X,Y --radius R | --sector E1 | --bbox x0,y0,x1,y1]
       [--view top|iso|both] [--scale N] [--sector-size 16] [--tick-step 4]
       [--max-edge 6000] [--theater-ini <ini>] [--title T] [--force]
verify --src <map> [--roundtrip] [--out <dir>] [--json] [--strict]
       [--sector-size 16] [--theater-ini <ini>]
info   --src <map> [--json] [--sector-size 16] [--theater-ini <ini>]
```

### 7.1 export / import

`import` 只替换 `[IsoMapPack5]` 段体，保留段头行与段尾空行。写盘前有 4 条断言：

1. `rec` 恰为 `0..N-1`（能还原原始流）；
2. 每格 0–2 条、role/投影合法，`tile` 为 i32，`sub/z/legacy` 为 0..255；
3. `decode(encode(records))` 与输入记录顺序和 6 字段全等；
4. 段外字节逐字节相等。

任何一条不过都 exit 2，不落盘。写入使用同目录临时文件 + `os.replace`。
没有记录变化且 `--style/--newline` 都是 `auto` 时，`import` 直接复制源文本，
保证 no-op 导入逐字节不变（SHA 等于源图）；显式指定风格/换行才重编码。

### 7.2 patch

`patch` 输入只要求 `x,y`，字段 `tile_num / sub_tile / z / legacy` 按需给出：

- `--layer both`（默认）：`tile_num` 同时改 ground 和 pair（存在的层）；只有 `z` 就只改 z。
- `--layer ground|pair`：只改指定层，该层不存在（如末列无 pair）则 exit 2。
- 命中无记录格 exit 2；不会创建记录。
- 摘要：`changed cells=N, changed records=M`，逐格打印
  `x,y,sector z: old->new tile: old->new` 前 100 行；全量记录级 diff 写 `<out>.diff.csv`。
  `--dry-run` 不写地图也不写 diff.csv。
- 写后提示 `[Digest] 未同步（既有行为）`；`[Digest]` 不在本工具维护范围内。
- 没有实际变化时直接复制源文本，输出与源图逐字节相同。

JSON patch 接受 `{"cells":[...]}` 或裸数组，元素可写扁平字段，也可用
`ground`/`pair` 嵌套对象只改某一层。

### 7.3 lookup

- `--cell 83,84`：sector、effective tile/sub/z、ground/pair 原始记录、tag/passable、
  radius 内的邻居（默认 1 = 8 邻域）。
- `--sector E1`：按当前 `--sector-size`（默认 16）裁剪出 `x0..x1,y0..y1`，再给
  格数、空数、tag/passable 统计、z 直方图。默认 `E1` 是 `x=64..79,y=0..15`；
  改为 `--sector-size 8` 后同一标签是 `x=32..39,y=0..7`。
- `--iso X,Y`：反查记录并换算显示格；`sector_id` 用当前 `--sector-size`。
- `--packed N`：先 `veramap.unpack_cell` 得到 iso，再换算显示格。

### 7.4 verify

`verify` 复验不变量，输出逐项 `OK/WARN/FAIL` 和末行 `PASS/FAIL`，exit 0/3。

- 覆盖不足（记录数/显示格少于 `Size=` 菱形）默认只报 WARN 并打印 coverage；
  `--strict` 才 FAIL。期望值按 `height*(2*width-1)` 与 `width*height` 现算，
  不写死某张地图的计数。
- `--roundtrip` 按源图风格/换行重编码，写 `<out>/<basename>.<ext>.roundtrip.yrm`，
  断言 `list(decode(roundtrip)) == list(decode(src))`（顺序 + 6 字段）且段外字节相等。
  保留源扩展名，避免同名不同扩展名的地图互相覆盖。
- 未知 theater / 未知 tile 只作为 WARN。

### 7.5 render

`render` 只做区域换算（`--center/--sector/--bbox`，闭区间）并调用
`terrain_render.render_png(mt, out, *, x0, y0, x1, y1, view=..., scale=...,
sector_size=..., tick_step=..., max_edge=..., title=...)`。
`sector_size` 省略时取 `mt.sector_size`；`--sector-size` 同时影响 sector 粗白线与
`lookup` 的标签。`--max-edge` 超出时按视图降 scale；`--tick-step` 控制刻度密度。
本工具**不自己实现渲染**；`terrain_render`（含旧名 `map_render` shim）不可导入或
Pillow 缺失时给出明确 exit 2 提示。Pillow 只在 render 路径使用，其他子命令不 import PIL。

### 7.6 info

打印 path、W×H、LocalSize、theater、`terrain_style`、换行、`sector_size`、
记录数/期望、覆盖格数、tag 统计、warnings、SHA256。`--json` 输出同内容的结构化结果，
其中包含 `sector_size` 字段。

## 8. 整块地图（两种视图，`export --layout map`）

默认 `--layout table` 保留旧的 cell/record CSV，行为与文件名不变。`--layout map` 导出
**整张地图的 iso 记录网格**：一条 `[IsoMapPack5]` 记录 = 一格，不把 ground 与 pair
折叠（否则连续河道/道路记录会被折半）。不分 sector、没有表头/索引/图例/标题，默认
一次写四份：

| 文件 | 视图 | 内容 |
| --- | --- | --- |
| `<stem>.map.csv` | iso 网格 | `H_iso` 行 × `W_iso` 列 token，列 = iso_x、行 = iso_y |
| `<stem>.map.html` | 等距 | 内嵌 base64 PNG + 透明 canvas 命中层 + tooltip |
| `<stem>.map.png` | iso 网格 | 每条记录 `--map-scale` 像素色块，记录外白 |
| `<stem>.map.iso.png` | 等距 | 每条记录一个 2:1 菱形，记录外白 |

`iso_x` 列从左到右递增，`iso_y` 行从上到下递增，范围取记录的最小/最大值
（wls 为 1..653，Flat200 为 1..415）。所有视图直接读 `mt.records` 的原始 `tile` 和
`z`；tag 由 `_tag_with_table(mt.terrain_table, tile)` 决定。

### 8.1 方向与投影（不要反）

矩形/CSV 不旋转、不转置：

```text
列 = iso_x -> right, 行 = iso_y -> down
```

等距 PNG/HTML 图片按引擎投影，`hw = 2 * scale`、`hh = scale`：

```text
screen_x = (iso_x - iso_y) * hw
screen_y = (iso_x + iso_y) * hh - z * hh
菱形四点 = (sx, sy-hh), (sx+hw, sy), (sx, sy+hh), (sx-hw, sy)
```

HTML 内嵌图片的 scale 固定 2（`hw=4, hh=2`）；`--map-scale` 只作用于两张落盘 PNG
（默认 6）。先算全部记录菱形的包围盒，平移到正坐标，再按 `(iso_x+iso_y, iso_x)`
从后往前画（后画盖前画）。A1 一侧在左上、AF10 一侧在右下；不做旋转/镜像。
`iso_x`/`iso_y` 就是编辑器/航点空间的 iso 坐标；HTML tooltip 的 `iso x/y` 直接使用
它们，`screen x/y` 是 `(u-MIN_U, v-MIN_V)`，其中 `u=iso_x-iso_y`、`v=iso_x+iso_y`。

### 8.2 CSV（无表头纯网格）

默认文件名 `<stem>.map.csv`；UTF-8 无 BOM、`\n`。文件**恰好 `H_iso` 行**，每行
**恰好 `W_iso` 个逗号分隔 token**；没有注释、表头、行号、sector 或图例。

`--map-token full`（默认）每格 `TAG:z`，无记录格 `OUTSIDE`：

```text
RAMP:2,GRASS:4,WATER:0,...
CLEAR_UNPAINTED:0,OUTSIDE,...
```

`--map-token compact` 用 `<代码><z:02d>`，无记录格 `--`：

```text
R02,G04,W00,...
.00,--,...
```

- 无记录位置固定 `OUTSIDE` / `--`，不要与真实 `tile=65535` 混。
- 真实 `tile=65535` 仍是 `CLEAR_UNPAINTED:z` / `.zz`。
- z 用原始 `record.z`。
- 9 条连续 iso_x 记录就是 9 个连续非 `OUTSIDE`；2 条就是 2 个。
- `--map-token` 只影响 CSV；HTML/PNG 的颜色和 HTML tooltip 不受它影响。
- `--out` 只决定 CSV 路径；HTML/PNG 从 CSV 换后缀（见 §8.5）。
- 该网格故意不能被 `import --table` 还原：首行没有 `x,y` 表头也没有 `rec` 列，`import` 会 exit 2。

### 8.3 HTML（内嵌 PNG + canvas 命中层）

- 默认文件名：CSV 的 `.csv` 换成 `.html`（`<stem>.map.csv` → `<stem>.map.html`）；
  `--map-html FILE` 指定，`--no-html` 跳过。
- 不再生成 151k SVG 元素。HTML 只有：1 个内嵌 base64 的 iso PNG（scale 2，约
  4041×619）、1 个透明 `<canvas id="hit">` 覆盖图片、1 个隐藏 tooltip `div`、1 段 JS；
  无 `<table>`/`<thead>`/`<th>`/`<h1>`/页面 `<title>`/legend/sector/坐标轴/外链。
  图片是第一个可见内容（外层只有定位 `div`）。
- 记录数据压成二进制 `Uint8Array`（每条 `uint16 iso_x LE, uint16 iso_y LE, uint8 z,
  uint8 tagIndex`，151050 条约 906KB，base64 约 1.2MB）；嵌入 `MIN_U/MIN_V/LEFT/TOP/
  HW/HH/WIDTH/HEIGHT`、`ISO_X0/ISO_Y0/ISO_W/ISO_H/ZMAX` 和 tag 名数组，原始 iso 不重写。
- JS 建 `GRID = new Int32Array(ISO_W*ISO_H)` 填 -1，再按
  `GRID[(iso_y-ISO_Y0)*ISO_W+(iso_x-ISO_X0)] = i` 填记录索引（wls 653×653 约 1.7MB）；
  **不再画 151k 次 pick canvas**，也不再用 `getImageData`。
- 命中：`findCell(px,py)` 取 `u=(px+LEFT)/HW`，对 `z=0..ZMAX` 反投影
  `v=(py+TOP+z*HH)/HH`，`x0=Math.round((u+v)/2)`、`y0=Math.round((v-u)/2)`，查 3×3
  `GRID`；命中记录用真实 z 算中心 `cx=(x-y)*HW-LEFT`、`cy=(x+y)*HH-z*HH-TOP`，
  菱形内 `|px-cx|/HW+|py-cy|/HH <= 1.05`，取距离最小者；没有则隐藏。
  `pointermove` 用 `requestAnimationFrame` 节流；`pointerleave` 隐藏 tooltip。
- tooltip 文本：`screen x=<u-MIN_U> y=<v-MIN_V> | iso x=<iso_x> y=<iso_y> | <TAG> z=<z>`，
  `u=iso_x-iso_y`、`v=iso_x+iso_y`。左上 `(1,504)` → `screen 0,0`；`(158,347)` →
  `screen 314,0`；`(165,340)` → `screen 328,0`。
- 点击格子复制当前坐标行：tooltip 显示 `<currentText>  (click to copy)`。点击后先在 click
  手势内同步走隐藏 `<textarea>` + `document.execCommand("copy")`；只有它返回 false 才试
  `navigator.clipboard.writeText`，并加 300ms 超时（超时/拒绝即失败，不会卡在
  click to copy）。成功临时显示 `已复制: <currentText>` 约 1.2s；失败显示
  `复制失败，已选中，按 Ctrl+C`，并在左上创建临时可选 `<textarea>`（fixed、520×48、
  12px monospace、value=currentText、自动 focus/select），blur/点击外部移除；空/外部
  点击不复制。canvas `cursor:copy`，tooltip 仍 `pointer-events:none`。
- 图片固定 scale 2，不受 `--map-scale` 影响；`--no-png` 只跳过落盘 PNG，HTML 仍内部
  生成 scale2 图片。wls HTML 实测约 1.2MB，GRID 约 1.7MB，单次命中最多
  `9*(ZMAX+1)` 次 GRID 查询；`<svg>`/`<polygon>` 0，`<img>`/`<canvas>` 各 1，
  Edge 1200×800 可正常打开。

颜色（PNG/HTML 同一套；`OUTSIDE`/`--` 只是网格空洞，没有颜色、不绘制）：

| code | tag | 颜色 |
| --- | --- | --- |
| `.` | CLEAR_UNPAINTED | `#e8ead8` |
| `G` | GRASS | `#d9f2d9` |
| `G` | CLEAR | `#d9f2d9` |
| `g` | ROUGH_GRASS | `#e6f0c0` |
| `W` | WATER | `#cfe8ff` |
| `F` | WATERFALL | `#d6ecff` |
| `C` | CLIFF | `#ffd6d6` |
| `R` | RAMP | `#ffe0b3` |
| `S` | SHORE | `#d0f0f0` |
| `s` | SAND | `#f5e6c8` |
| `=` | ROAD | `#e0e0e0` |
| `p` | PAVEMENT | `#e0e0e0` |
| `H` | HEIGHT | `#f0d0e0` |
| `B` | BRIDGE | `#e6d9c0` |
| `T` | TUNNEL | `#dccfc0` |
| `b` | BLANK | `#f2f2f2` |
| `c` | CROPS | `#f0f0c8` |
| `i` | ICE | `#e4f7ff` |
| `k` | ROCK | `#e4dcdc` |
| `?` | UNKNOWN | `#ffd6ff` |
| `#` | OTHER | `#eeeeee` |

当前内嵌 TEMPERATE 表不会产出 PAVEMENT / ICE / ROCK，但代码表保留，`--theater-ini`
解析出的其它 theater 可直接使用。

### 8.4 PNG（矩形 + 等距）

两张 PNG 都由 Pillow 直接画；缺 Pillow 时给明确的 `CodecError`（exit 2，提示
`python -m pip install Pillow`），父目录自动创建。

- 矩形 PNG：默认 `<stem>.map.png`，按 iso 网格：列 = iso_x、行 = iso_y，每条记录
  `--map-scale`×`--map-scale` 实色块（默认 6），无记录处白；无文字、坐标轴、标签、边框。
  尺寸 `W_iso*scale × H_iso*scale`。
- 等距 PNG：默认 `<stem>.map.iso.png`，每条记录一个 2:1 菱形，按 §8.1 公式；先算内容
  包围盒再加每边 4px margin，白底，按 `(iso_x+iso_y, iso_x)` 排序；无文字、坐标轴、
  图例、sector 线。尺寸由记录包围盒 + margin 决定。
- 两张 PNG 的颜色只按 tag；z 只决定等距图位置，不写数字。
- `--no-png` 跳过两张；`--map-png FILE` / `--map-iso FILE` 单独指定路径。

### 8.5 选项与保护

```text
export --src <map> --layout map [--map-token full|compact] [--map-scale 6]
       [--out <stem>.map.csv] [--map-html FILE] [--no-html]
       [--map-png FILE] [--map-iso FILE] [--no-png]
       [--json <map.json>] [--sector-size 16] [--theater-ini <ini>] [--force]
```

- 默认写 CSV + HTML + 矩形 PNG + 等距 PNG。`--no-html` 只跳过 HTML；`--no-png`
  只跳过两张落盘 PNG，HTML 仍会内部生成 scale2 图片。
- `--map-html` 与 `--no-html` 互斥；`--map-png`/`--map-iso` 与 `--no-png` 互斥；
  违反 → exit 2。
- `--map-token`、`--map-scale`、`--map-html`、`--map-png`、`--map-iso`、`--no-html`、
  `--no-png` 只在 `--layout map` 下有效；与 `--layout table` 同用 → exit 2。
- `--map-scale` 必须是正整数（默认 6），`< 1` → exit 2；HTML 固定内嵌图片 scale 2
  （`hw=4`/`hh=2`），不受它影响。
- `--sector-size` 对 map 布局不再分块、没有视觉作用，但保留参数给 `load`/table 布局，
  传了不报错。
- `--layout map --grain record` → exit 2（地图布局自带记录网格，不接 table 的 grain）。
- `--out` 只定 CSV；HTML 从 `.csv` 换 `.html`，矩形 PNG 换 `.png`，等距 PNG 换
  `.iso.png`；`--out` 是目录时用默认文件名 `<stem>.map.csv`。即使 `--out` 以 `.json`
  结尾也只当 CSV 路径，要 JSON 用 `--json FILE`（可与四份地图输出同时写）。
- 所有启用的目标（CSV/HTML/两张 PNG/可选 JSON）在写任一份前统一做 `_check_target`
  检查，并拒绝两个目标落到同一路径；`--force` 与 `--out == --src` 保护不变。
- `import --table <stem>.map.csv` 会 exit 2 且不写目标：首行既不是 `x,y` 表头也没有
  `rec` 列，导入器不会把它当 cell/record 表。

## 9. 退出码

| 码 | 含义 |
| --- | --- |
| 0 | 成功（verify 为 PASS） |
| 2 | 输入/格式错误（坏段、坏 CSV/JSON、空格 patch、无法导入 terrain_render/Pillow 等） |
| 3 | verify FAIL |
| 4 | 覆盖保护：目标已存在且无 `--force`，或 `--out == --src` |

错误信息会带 `文件:行`（CSV）、`cells[i]`（JSON）或
`[IsoMapPack5] record N`（地图记录）。

## 10. 自测

```powershell
# 旧名兼容 shim 仍可用
python tools/map_codec.py --help
python tools/map_render.py --help

python tools/terrain_codec.py verify --src "<map>" --roundtrip --out "<out>"
python tools/terrain_codec.py export --src "<map>" --out "<out>\cells.csv" --json "<out>\cells.json" --force
python tools/terrain_codec.py export --src "<map>" --layout map --out "<out>\map.csv" --force
python tools/terrain_codec.py export --src "<map>" --layout map --map-token compact --no-png --out "<out>\map-compact.csv" --force
python tools/terrain_codec.py export --src "<map>" --layout map --no-html --map-png "<out>\rect.png" --map-iso "<out>\iso.png" --out "<out>\map-custom.csv" --force
python tools/terrain_codec.py import --src "<map>" --table "<out>\map.csv" --out "<out>\bad.yrm"  # 应 exit 2
python tools/terrain_codec.py import --src "<map>" --table "<out>\cells.csv" --out "<out>\roundtrip.yrm" --force
python tools/terrain_codec.py lookup --src "<map>" --sector E1
python tools/terrain_codec.py lookup --src "<map>" --sector E1 --sector-size 8
python tools/terrain_codec.py lookup --src "<map>" --cell 83,84
python tools/terrain_codec.py lookup --src "<map>" --packed <N>
python tools/terrain_codec.py patch --src "<map>" --patch "<patch.csv>" --out "<out>\patched.yrm" --dry-run
python tools/terrain_codec.py render --src "<map>" --bbox 0,0,31,31 --view both --sector-size 8 --out "<out>\preview.png"
python tools/check_ini.py --fail-on error "<out>\roundtrip.yrm" --profile map
```

`verify` 至少覆盖：同 stem 的 `.yrm` 与 `.mpr`、fa2 与 legacy 两种风格、
覆盖充足与覆盖不足（后者 `--strict` 应 FAIL）各一。无修改 `export -> import`
的输出 SHA 应与源图一致（wls yrm/mpr、Flat200 实测均一致）。

`--roundtrip` 的承诺是**记录顺序 + 6 字段 + 段外字节**，不是整文件 SHA：
源图的 LZO 压缩流若不等于本编码器的规范形（例如 wls `.mpr`，实测
`5E2FC358…` → `04DD1C62…`，小 1490 B），整文件会不同；记录数与内容仍 PASS。
拿 SHA 当无损证据时，用 `export -> import`，不要拿 `--roundtrip` 比整文件。

## 11. 改图后的固定流程（协议要求）

任何测试版 `.yrm` 改动后，必须在同一轮内跑完：

1. `patch` / `import` 写新文件（不覆盖原图）；
2. `verify --src <新文件> --roundtrip`，确认记录可逆、段外字节不变；
3. `render --src <新文件> --center X,Y --radius R --view both` 生成改动区 top+iso 诊断图；
4. 把 PNG、`changed cells/records` 摘要、逐格 `x,y,sector z/tile 旧->新`、`sha256` 一起交用户预览。

**没有 `render` 预览的地形改动不算交付。**
