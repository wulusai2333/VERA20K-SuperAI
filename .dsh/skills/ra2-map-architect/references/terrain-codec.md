# 地形逐格编码 / 回写 / 诊断（terrain_codec.py）

> 证据约定：`TC` = `tools/terrain_codec.py`（唯一实现，schema `map_codec/v1`）；
> `WRAP` = `.dsh/skills/ra2-map-architect/scripts/terrain_codec.py`（薄包装，只做
> 路径注入与剧场表，不复制编解码）；`vm` = `tools/veramap.py`。本页是操作速查，
> 不重复 `TC` 的 schema；坐标与瓦片组的底层事实见 `references/map-terrain.md`。

## 1. 适用场景

- **逐格导出**：把一张图的每个显示格、每条 `[IsoMapPack5]` 记录落成 CSV/JSON，用于对账、搜索、外部编辑。
- **整图视图**：`export --layout map` 一次出整张地图的 iso 记录网格 CSV、内嵌图+canvas 的 HTML、矩形 PNG 与等距 PNG；一条 `[IsoMapPack5]` 记录 = 一格（编辑器口径），无表头、不分块、无图例。
- **回写 / 补丁**：整表 import，或只改若干格的稀疏 patch；两者都只重编码 `[IsoMapPack5]`。
- **坐标互查**：显示格、iso、sector、航点打包值之间换算，避免拿一套坐标去填另一套。
- **诊断出图**：把地形成图并标注 sector、刻度、高差、阻断格，交给人看或贴进报告。
- **无损校验**：`verify --roundtrip` 证明「重编码后记录顺序与 6 个字段不变、段外字节不变」。

不适用：整体换地形（`map_edit.py terrain`）、崖/坡补丁移植（`add_cliff.py`）、水陆边缘格式化
（`format_shore.py`）。那些脚本写出的图**可以**再用本工具读回校验。

## 2. 坐标协议

| 说法 | 形态 | 换算 / 来源 |
| --- | --- | --- |
| iso 记录格 | `(iso_x, iso_y)`，列 = `iso_x`、行 = `iso_y` | 每条 `[IsoMapPack5]` 记录一格（ground / pair 各一格）；`--layout map` 用它，范围 = 所有记录 min..max（不是 `Size=`） |
| 显示格 | `(x, y)`，`0 <= x < W`、`0 <= y < H` | `[Map] Size=` 的第 3/4 字段；1 格聚合 1–2 条记录，只用于 `--layout table` / `lookup --cell` / sector / `render` |
| iso | `(iso_x, iso_y)`，`[IsoMapPack5]` 的空间 | ground `iso_x = x+y+1, iso_y = y-x+W`；pair `iso_x = x+y+2` |
| sector | `A1` / `E1` / `AA12` | 显示格 `x // N`, `y // N + 1`，默认 `N = 16`；只用于 table CSV / `lookup` / `render`，不参与整图 |
| packed | `y*1000 + x`，x/y 是 **iso** | `[Waypoints]` 的 packed；`lookup --packed` 收同一编码 |
| `[Structures]` / `[Units]` / `[Infantry]` / `[Aircraft]` X,Y | **iso 格坐标** | 与 `[Waypoints]` 同一套，不是显示格 |

- **1 记录 = 1 格**：`--layout map` 的列/行数直接对应记录数，9 条连续记录就是 9 列、2 条就是 2 列，
  和编辑器宽度一致。显示格把 ground/pair 折成 1 格（9 条记录的路只剩 4–5 格、2 条水道只剩 1 格），
  只用于 table/lookup/sector/render，**不能拿来和编辑器比宽度**。
- `[IsoMapPack5]` 的 `iso_x`/`iso_y` 是原始记录坐标，不等于显示格 `x,y`：ground 为 `x+y+1`、
  `y-x+W`，pair 再加 1；`--layout map` 直接按记录坐标排格，不做显示格聚合。

- sector 标签由显示格的 `x // N` 决定，**不是写死 16**：`--sector-size 8` 时 `B1` 覆盖 `x=8..15`，
  同一格在 16 下属于 `A1`。`--sector-size` 只改 `--layout table` 导出与 `patch` / `lookup` /
  `render` / `verify` / `info` 的 sector 标签，**不影响** `--layout map` 的整图 CSV/HTML/PNG。
- sector 会被裁到地图内，不会补齐：10 宽的图上 `A1` 的 `x1` 是 9，不是 15。
- `lookup --packed N` 先 `vm.unpack_cell(N)` 成 iso，再投影成显示格，所以航点 packed 可以直接喂；
  `[Structures]` 的 X,Y 用 `--iso`；`--cell` 只收显示格。`[Header]` 是第三套半格投影，与这两套都不同。
- `tile == 65535` 是「无瓦片」（`CLEAR_UNPAINTED`）：引擎回退 ClearTile，所以**光凭 tile 不判阻断**；
  但邻格 `|Δz| >= 2` 时仍会得到 `BLOCKED_HEIGHT`。只有 `BLOCKED_WATER` / `BLOCKED_CLIFF` /
  `BLOCKED_HEIGHT` 是阻断提示，`DIAGONAL_PINCH` / `Z_JUMP_EDGE` / `RAMP` / `SHORE` 只是沟通用的标签。

## 3. 命令示例

`<map>` / `<out>` / `<csv>` 是占位符；`...` 前缀表示 `.dsh/skills/ra2-map-architect/scripts/` 下的脚本。

```powershell
# 元信息：尺寸、剧场、记录/格数、tag 直方图、sha256
... terrain_codec.py info --src <map> [--json]

# 导出：默认写 %TEMP%/map_codec/<stem>/；--grain record 导记录而不是显示格
... terrain_codec.py export --src <map> [--out <csv>] [--grain cell|record] [--json <json>] [--force]

# 整图视图：iso 记录网格，1 记录=1 格；默认 CSV + 图/canvas HTML + 矩形 PNG + 等距 PNG
... terrain_codec.py export --src <map> --layout map --out <map>.map.csv [--map-token compact] \
    [--no-html] [--no-png] [--map-html <html>] [--map-png <png>] [--map-iso <png>] [--map-scale <px>]

# 回写：cell 表必须覆盖全部显示格；record 表按 rec 排序重建；无变化时整文件原样复制
... terrain_codec.py import --src <map> --table <csv|json> [--out <out>] [--style auto|fa2|legacy] [--newline auto|lf|crlf] [--force]

# 稀疏补丁：先 --dry-run 看改了哪些格，再落盘；产出 <stem>.patched.yrm + .diff.csv
... terrain_codec.py patch --src <map> --patch <csv|json> [--layer both|ground|pair] [--dry-run] [--out <out>] [--force]

# 坐标互查：四选一，--radius 只影响 --cell 的邻居列表
... terrain_codec.py lookup --src <map> --cell <x>,<y> [--radius 1] [--json]
... terrain_codec.py lookup --src <map> --sector <E1> [--json]
... terrain_codec.py lookup --src <map> --iso <iso_x>,<iso_y> [--json]
... terrain_codec.py lookup --src <map> --packed <n> [--json]   # 航点 packed（iso 编码）

# 诊断图：默认整图；--center / --sector / --bbox 三选一；需要 Pillow
... terrain_codec.py render --src <map> [--sector <E1>|--center <x>,<y>|--bbox <x0>,<y0>,<x1>,<y1>] \
    [--radius 16] [--view top|iso|both] [--scale 12] [--tick-step 4] [--max-edge 6000] [--out <png>] [--force]

# 无损校验：--roundtrip 写 <stem>.roundtrip.yrm 并逐项比对；--strict 把覆盖不足升级为 FAIL
... terrain_codec.py verify --src <map> [--roundtrip] [--strict] [--json] [--out <dir>]
```

`--sector-size` / `--theater-ini` 对所有读图子命令都可用；`--sector-size` 只影响 table/lookup/
render 的 sector 标签，不影响 `--layout map` 的整图。`import` 没有 `--sector-size`
（它不产生 sector 标签）。

## 4. 输出说明

- **cell CSV** 21 列：`x,y,sector_id,rec,iso_x,iso_y,tile_num,sub_tile,z,legacy` +
  `pair_*`（pair 缺失时留空）+ `effective_tile_num,terrain_set,terrain_tag,passable_hint`。
  按行优先 `y` 后 `x` 排序，覆盖 `Size=` 的全部显示格。
- **record CSV** 10 列：`rec,iso_x,iso_y,tile_num,sub_tile,z,legacy,x,y,sector_id`，按 `rec` 升序。
- **map CSV**（`--layout map`）：**整张图一张表**，坐标是 **iso 记录格**：列 = `iso_x`（向右）、
  行 = `iso_y`（向下），1 条 `[IsoMapPack5]` 记录 = 1 格（ground / pair 各一格），范围取所有记录的
  min..max（不是 `Size=`；wls 图 653×653）。纯网格、无表头、无注释、无行号/列号、无索引、无图例。
  每格 `TAG:z`（`RAMP:2`、`WATER:0`、`CLEAR_UNPAINTED:0`——`tile=65535` 是真实瓦片，不聚合）；
  包围盒内没有记录的位置默认写 `OUTSIDE`，`--map-token compact` 时写 `--` 并把有记录的格
  缩成 `<地形代码><z:02d>`（`R02`、`W00`、`.00`）。token 的 z 取 `cell.effective_z`（可见层），
  不是 table CSV 的 ground 原始 z。全量 653×653 约 8MB，要小用 `--map-token compact`。
  这是展示格式，不可回写。
- **map HTML（内嵌图 + 命中层）**：单页 `map.html` 由**一个内嵌 `<img>`（base64 的 scale=2 等距 PNG）、
  一个透明 `<canvas>` 命中层和一个隐藏 tooltip** 组成；记录数据以 base64 二进制内嵌（约 1.2MB），
  悬停时 O(1) 命中并显示 `screen x=0 y=0 | iso x=1 y=504 | RAMP z=1`。没有 151k 个 `<polygon>`，
  也没有 table/表头/图例/标题/坐标轴；JS 不可用时 `<img>` 仍显示整图。旧版 28MB / 151k polygon
  近崩溃，新版约 1.3–1.8MB。默认与 CSV 同时写出，`--no-html` 只出 CSV，`--map-html <FILE>`
  指定路径。颜色：GRASS/CLEAR 浅绿、CLEAR_UNPAINTED 浅灰绿、WATER 浅蓝、CLIFF 浅红、RAMP 浅橙、
  SHORE 浅青、SAND 浅沙、UNKNOWN 浅品红。
- **screen 派生坐标**：HTML 的 screen 不是事实，只是显示派生——`u = iso_x - iso_y`、
  `v = iso_x + iso_y`、`screen = (u - min_u, v - min_v)`；wls 图左上 `(1,504) → (0,0)`。
  等距轴上顶边从左到右 iso_y 递减（x 增、y 减）是正常轴方向。原始 iso 是唯一事实，
  CSV / 矩形 PNG 的记录格与它一致，不因 screen 改变。
- **map PNG**：`<stem>.map.png` 按 iso 网格画色块（无记录处留白），**无文字、无轴、无标签**；
  `--map-scale` 控制独立 PNG 每格像素（默认 6；HTML 内嵌图固定 2，不受它影响），`--no-png`
  不出图（不影响 HTML 内嵌图），`--map-png <FILE>` 指定路径。
- **map 等距 PNG**：`<stem>.map.iso.png` 用游戏投影，每条记录画一个 2:1 菱形（z 参与纵向偏移），
  无标题/轴/图例/文字；`--map-iso <FILE>` 指定路径。
- **JSON**：`export --json` 的结构是 `{schema, map:{path,width,height,local_size,theater,
  terrain_style,newline,records,sector_size}, cells:[...]}`；`cells[]` 带 `ground`/`pair`
  两个记录对象（无记录为 `null`）。`import` / `patch` 接受导出的 JSON，也接受只含 `cells` 数组的简写；
  `info` / `lookup` / `verify --json` 输出的是各自扁平的诊断对象，不要当成可回写的表。
- **render 诊断 PNG**（`render` 子命令，与上面的整图 PNG 不同）：每个面板有标题与成对刻度
  （`--tick-step` 控制刻度步进）；粗线是 sector 边界（标签如 `E1`）；
  高差用两种线宽区分 `|Δz|=1` 与 `|Δz|>=2`；阻断格叠 20% 红并描红边；`DIAGONAL_PINCH` 画品红环；
  图例列出现场地形 tag、网格/边界/高差线型与「同 tag 时亮度随 z 变化」的约定。
  整图超过 `--max-edge` 时会自动降 scale 并打印提示。

## 5. 无损约束（硬约束）

- 只改 `[IsoMapPack5]`：段外字节逐字节保留，写出前 `TC` 会自己比对一次，不等就拒绝落盘。
- 记录**顺序 + 6 个字段**（iso_x, iso_y, tile, sub, z, legacy）无损：`verify --roundtrip`
  重编码再解码，逐条比对；`rec` 必须是 `0..N-1`。
- `--out` 与 `--src` 是同一路径时 exit 4（overwrite protection）；目标已存在且没 `--force` 也是 exit 4。
  改图一律写副本，源图留着回退。
- `[Digest]` 不会被更新（`import` / `patch` 会明说「未同步」）。不要手算它。
- **map 布局只读**：`--layout map` 的 CSV/HTML/PNG 都是展示格式，不是回写表；`import --table <map.csv>`
  直接 exit 2，`--layout map --grain record` 也是 exit 2。机器回写仍用 `--layout table`（默认）
  导出的 cells/records 表，schema 不变。
- 默认输出目录是 `%TEMP%/map_codec/<stem>/`（`MAP_CODEC_TMP` 可改根），从不写进仓库；
  `export` / `patch` / `render` 的目标已存在时要 `--force`（否则 exit 4），重跑前先确认默认目录里的上一版。
- 退出码：`0` 成功、`2` 输入/格式错误、`3` 校验失败、`4` 覆盖保护。

## 6. 剧场表

- `TC` 自带 TEMPERATE 表；snow / desert / urban 需要零售 `*md.ini`
  （`.dsh/skills/ra2-yr-vera20k-ini/data/retail/`，被 `.gitignore` 排除）。
- skill 包装 `WRAP` 会读 `[Map] Theater=`，用 `theater_terrain.ini_path(theater)` 取绝对路径，
  文件存在且命令不是 `import` / `patch` 时自动补 `--theater-ini`；读图或解析失败静默跳过。
- 关闭自动注入用 `--no-theater-ini`（包装专属参数，转发前从 argv 移除）。
- 裸 `python tools/terrain_codec.py ...` 没有这层逻辑，要么手动给 `--theater-ini`，要么接受
  「剧场无内置表，回退 TEMPERATE」的 warning。`verify` / `info` 的 warnings 行能看出实际用的是哪张表。

## 7. 改图后的固定流程

1. `patch`（优先）或 `import` 写出副本；先 `--dry-run` 看改动面和 `changed cells`。
2. `verify --roundtrip`：要求末行 `PASS`，`roundtrip-records` 与 `roundtrip-outside` 都是 `OK`。
3. `render` 改过的区域（`--sector` 或 `--bbox`），确认高差、阻断、sector 位置符合预期。
4. 交付时附 **改动区 PNG + `verify PASS` 输出**；没出图的地形改动按未完成处理。
5. 需要结构/触发器层面的验收时，再跑 `check_ini --profile map`（那是另一层，不替代本流程）。
