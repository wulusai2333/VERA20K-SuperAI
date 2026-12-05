# 地形：tile / sub / z、剧场瓦片区间与两条改地形路线

> 证据约定：`VERA` = `<VERA20K-src>\src`（**引擎源码路径属本机**，换机器要替换）；
> `vm` = `tools/veramap.py`；`MF` = `docs/map-format.md`；`TT` = `scripts/theater_terrain.py`。
> 本页只写静态事实与工具边界；没有实机、没有渲染器验证的部分统一落在 §9。
> 逐格导出 / 回写 / 坐标互查 / 诊断出图 / 无损往返见 `references/terrain-codec.md`（脚本 `scripts/terrain_codec.py`，自带 `--selftest`）。

## 1. 一个单元格的四个字段

`[IsoMapPack5]` 解压后是连续的 11 字节记录（`MF` §4.3），`vm.decode_terrain` 读成
`[x, y, tile, sub, z, legacy]`，`vm.encode_terrain` 反向打包。

| 字段 | 宽度 | 语义 | 要点 |
| --- | --- | --- | --- |
| `x`,`y` | int16 ×2 | 等距格子坐标 | `x=0 且 y=0` 是结束标记，不是格子（`vm.decode_terrain` 的终止判断） |
| `tile` | int32 | 绝对瓦片号（TileType 索引） | 由剧场 `[General]` 组号经 `TilesInSet` 累加得到（§2） |
| `sub` | uint8 | 子格 / 瓦片变体 | `MF` §4.3 记 0..3，但实测数据有 4/5（§9）；不能按坐标奇偶反推（§5） |
| `z` | uint8 | 高度，0..15 | 只影响通行与射界，**不会**让引擎补崖面（§4） |
| `legacy` | uint8 | 原版保留位 | `format_shore` 写盘时置 0（`scripts/format_shore.py:194`），`uniform_terrain` 也置 0（`vm.uniform_terrain`） |

- 只经 `decode_terrain` / `encode_terrain` / `uniform_terrain` 改写。8 KiB 分块 + LZO1X + base64 是编码约定（`MF` §4.1–§4.2）；写法有两套：默认 **FA2**（70 字符行、无结尾标记、块首 LZO 字节 ≤17），`style="legacy"` 是旧仓库写法（120 字符行 + 4 个零字节 + `lzokay`）。VERA20K 两种都读，FA2 只认前者。手写必错。
- 改地形是**改现有记录**，不是增删格子：记录数应保持不变，格子集变了 `format_shore` 的 `cell_set` 门会拦（§5）。

## 2. 剧场瓦片区间怎么算

零售剧场 INI 的 `[General]` 只给组**序号**（`ClearTile`、`WaterSet`、`CliffSet`…），地图存的却是**绝对** tile 号。桥是 `[TileSetNNNN]` 的前缀和：

```text
absolute_lo(group) = Σ TilesInSet(TileSet0000 .. group-1)   # 升序，遇到第一个缺号即停
absolute_hi(group) = absolute_lo(group) + TilesInSet(group) - 1
```

- 缺号即截断，后面的组不可寻址，也不参与前缀和（`TT:203-225`，`:206-210`）。
- `ClearTile` 取单值 `starts[group]`，其余取区间；`TilesInSet=0` 是合法的空区间（desert 的 `WaterCliffs`），不要放宽成一格（`TT:228-235`、`:253-256`）。

`snow` 的冻结结果（`TT --dump-bands --theater snow`）：

| 组 | 绝对区间 | 组 | 绝对区间 |
| --- | --- | --- | --- |
| ClearTile | `0` | ShorePieces | `89..130` |
| WaterSet | `314..327` | RampBase | `29..48` |
| CliffSet | `49..88` | RampSmooth | `444..455` |
| WaterCliffs | `148..175` | Rough / Sand | `131` / `696` |
| CliffRamps | `384..393` | Green / Pave | `713` / `734` |

- 缓存 `references/theater-tilesets.toml` 是**换机器后唯一能用的答案**：零售 INI 在 `data/` 下，被 `.gitignore:29` 排除。
- 缓存不是真理来源：`--verify-cache` 重新解析 INI 对账，0 drift 才算对（当前 4 剧场全 OK）。

## 3. 载入时会改写哪些瓦片（LAT）

引擎载入后对每个格子依次跑 Rough → Sand → Green → Pave，再做坡面平滑（`VERA\map\lat.rs:1-8`）。

- 命中集合 = `{base_tile} ∪ [lat_base, lat_base+0xF]`（`lat.rs:76-80`，`LAT_LAST_OFFSET = 0xF` 见 `:18`）。
- 哪几组执行：Rough 永远执行；Sand / Green / Pave 仅在 INI 给了 `*Lat` 时才执行（`lat.rs:110-176`，`LatEnableGuard` 见 `:65-74`）。
- 坡面窗口：`RampBase` 的 `[base, base+19]`、`RampSmooth` 的 `[base, base+11]`（`lat.rs:23-24`）。
- 换成绝对号（snow），就是「不可用带」：

| 组 | base | LAT 窗口 | 组 | base | LAT 窗口 |
| --- | --- | --- | --- | --- | --- |
| Rough | 131 | `131..147` | Pave | 734 | `734..764` |
| Sand | 696 | `696..712` | RampBase | 29 | `29..48` |
| Green | 713 | `713..729` | RampSmooth | 444 | `444..455` |

- **推论**：画在这些窗口里的「岸线 / 沙地 / 草地」会在载入时被改写成过渡格或 Beach，手绘岸线因而不稳定。`ClearTile`（四剧场都是 `0`）不在任何 band、也不在任何 LAT 窗口内（`TT --dump-bands` 打印 `clear_loose: yes`），载入后保持原样——这就是 `format_shore.py` 只写 `0` 和 WaterSet 首格的原因。
- 豁免很窄：Green 豁免 `ShorePieces`(89..130) 与 `WaterBridge`，Pave 豁免 `MiscPave` / `Medians` / `PavedRoads`（`lat.rs:26-33`、`:124-132`）。别指望它宽到能随手画岸。

## 4. 悬崖为什么必须显式放瓦片

- 载入修正只改 LAT 地面与坡面（§3）；`z` 是通行 / 射界字段，引擎**不按 z 造型**。
- 载入阶段确有崖后判定（崖底六邻居中任一高出 4 级 → 该格 reclass 成 Rock，`VERA\map\resolved_terrain\cell_recalc.rs:12-28`、`:710-721`），但它改的是 LandType，不生成、也不替换崖面瓦片。
- 会按邻居掩码挑崖件的是随机图生成器：`VERA\map\rmg\phases\cliff_materialization.rs:110-209`、`island_passes.rs:48`（`level + 4`）。那是**生成**阶段，不作用于手绘图。
- 所以手绘图的悬崖 = `[IsoMapPack5]` 里显式写的 CliffSet / WaterCliffs / Ramp 瓦片；缺了只剩「一个高台」，没有崖面。
- 反证：`cliff_oracle.py` 用 RMG 件号表反推图上实际崖件，`+4` 与 `-4` 两个方向都是 0/16 命中（§6）——RMG 约定不描述 FA2 手绘图，**它不是真理来源**。

## 5. 两条路线的边界

### 路线 A：边缘格式化（`scripts/format_shore.py`）

- **做什么**：在固定坐标带内把水陆过渡**删掉**而不是画出来——陆侧写 ClearTile、水侧写 WaterSet 首格，统一 `sub=0`、统一 `z`。
- **能做到**：四轴向（`h|u|x|y`，`axis` 是「固定住的那个坐标」）、任意 `--rows` / `--land-rows` / `--land-side +/-`；`--z` 缺省取带内众数，斜坡上不会凭空造新高度。
- **做不到**：曲线海岸、「画一条好看的沙滩」；它只产生两种瓦片，形态完全由几何决定。
- **写盘前门禁**（失败 exit 2 且不写）：带在可玩区内、行数合理、只出现两种瓦片且都不在 LAT 窗口、陆行连续无洞、不压任何出生点 4x4、每出生点仍可部署、带外记录不变、写出的格子集与源完全相同。

### 路线 B：崖 / 坡补丁移植（`scripts/add_cliff.py`）

- **做什么**：从真实地图裁一块已验证的崖 / 坡，逐格照抄 `(tile, sub)`，`z` 统一加 `--dz`；**不做瓦片合成**。
- **为什么不能合成**：`sub` 既不是坐标奇偶的函数，也拟合不上 2x3 / 3x2 / 2x2 / 2x4 / 4x2 任何块格点（`add_cliff.py` 移植时测得的拟合上限 20.8%）；没有 TMP 的 width×height，就无法把「几何」映射成 `(tile, sub)`。
- **已证明的是数据层**：补丁的 36/36 格 `(tile, sub, z)` 与母本一致，补丁外 0 格变化；**不需要奇偶对齐**，真正的约束是「目标格必须落在该图等距菱形内」。
- **已取到**：6 个直段（`straight_E/NE/S/SE/SW/W`）、7 个转角（4 个 90° 转弯 + 3 个 5-bit 弧）、1 个复合角、10 个坡道单元。
- **缺**：`straight_N`、`straight_NW`、`corner_N/NE/E/W/NW`、`5bit_corner_N_NE_E_W_NW`——三张 snow 母本里真的没有，不是手工跳过；以 `cliff-patches.toml` 的 `patches.missing` 为准，**不要合成**。
- **做不到**：按任意几何合成崖面；没有补丁的朝向；跨剧场复用补丁（不同剧场的 CliffSet 绝对号不同，§2）。

## 6. 命令速查

```powershell
# 剧场区间与 LAT 窗口
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --dump-bands --theater snow
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --verify-cache   # 与零售 INI 对账，0 drift
python .dsh/skills/ra2-map-architect/scripts/theater_terrain.py --selftest       # 75 checks

# 边缘格式化：先 --dry-run，门禁全过再落盘
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --src in.yrm --dry-run --axis y --anchor 108 --rows 3 --land-rows 2
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --src in.yrm --out out.yrm --axis y --anchor 108 --rows 3 --land-rows 2
python .dsh/skills/ra2-map-architect/scripts/format_shore.py --selftest

# 崖 / 坡补丁
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --list
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --extract --src donor.yrm --window x0,y0,x1,y1 --kind straight --orient S --emit patches.toml
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --stamp --src in.yrm --out out.yrm --patch NAME --at x,y --dz N
python .dsh/skills/ra2-map-architect/scripts/add_cliff.py --verify --src out.yrm --before in.yrm --patch NAME --at x,y [--raise "axis,anchor,side,dz"]

# 诊断：RMG 件号表与图上实际崖件的差距
python .dsh/skills/ra2-map-architect/scripts/cliff_oracle.py --map maps/SuperAI-IceLake-1v7.yrm

# 逐格编码 / 坐标互查 / 诊断图 / 无损往返（用法与输出见 references/terrain-codec.md）
python .dsh/skills/ra2-map-architect/scripts/terrain_codec.py verify --src in.yrm --roundtrip
```

实测（`maps/SuperAI-IceLake-1v7.yrm`，snow，只读 `--dry-run`）：
`--axis y --anchor 108 --rows 3 --land-rows 2` → 带内 603 格、`z=1`、`changed=438`、`ASSERT: PASS`。
同一参数落盘到临时副本后解码：`y=108` 的 199 格 = water `314`，`y=109/110` 的 201/203 格 = ClearTile `0`，
`sub=0`、`z=1`；记录数 43080 不变、带外 0 格变化；`check_ini --profile map` = 0 error / 0 warn / 2 note。

## 8. 放大图修复：`repair_terrain.py`（实测）

2x 放大图的坏法是有规律的，所以修复也是：**删越界格 -> z 归一 -> 过渡带量化 -> 崖面整段替换 -> 开口做坡道**。

| 动作 | 做什么 | 为什么 |
| --- | --- | --- |
| `--drop-stray` | 删掉等距菱形外的记录 | 2x2 复制会把源格铺到菱形外；删完 playfield 恰好被完整覆盖 |
| `--normalize-z` | 把杂 z 归到 `{z_lo,z_hi}` | 复制会产生 2/3/4 这类孤立高度 |
| `--shore auto` | `shore` 组按最近陆/水改写为 `ClearTile`/`WaterSet` | 过渡带被复制成 2 格厚，内圈格只与过渡格相邻 |
| `--lip auto` | 找**北向唇格**（`z=1` 且正北 `z=5`），按源图两行模板逐格盖章：段首 6 格 cap、末 1 格 cap、其余周期 2（奇 x 顶 `.0`/面 `.2`，偶 x 顶 `.1`/面 `.3`） | 崖面 = 顶行 + 面行两格；只有一行会留下无脸高差 |
| `--ramp auto` | 找 9 宽、上方台地 ≥5 行、不压起点的窗口，贴 9x4 坡道单元 | 开口必须真的把台地切开，通道每行降 1 级 |

**模板数据**在 `references/cliff-run-template.toml`，全部逐格取自 `maps/SuperAI-IceLake-1v7.yrm`（`y=48/49, x=147..161` 与坡道 `x=176..184, y=44..47`），不合成。

实测（对 `maps/SuperAI-IceLake-1v7.yrm` 的 2× 副本运行修复）：
删掉菱形外的记录后，记录数恰等于 playfield 格数；z 归一、`shore` 按最近陆/水量化、北向唇全部盖章、
清掉 2× 重复残件、坡道贴进台地开口；`check_ini` 0 error、`assert_map` 全项 PASS。

**已知残留**：`(286,95) / (287,94) / (287,95)` 三格在被菱形切断的边界上，北邻格不存在、无法凑成顶+面对，
脚本不清它们；E/W 向唇格暂不处理。

## 9. 未验证


- **没有实机加载**：§1–§8 的结论全部来自读文件、静态门禁与脚本自检；没在 VERA20K 里跑过，也没有渲染器截图。
- **可走 / 可建 / 观感均未证明**：水面是否连通、ClearTile 上能不能建、崖面朝向看起来对不对，全部未验证。
- **`sub` 语义未知**：只知道它是多格模板内的槽号（引擎 `place_block` 的 `j*W+i`），不知道 W×H 从哪来；实测 `maps/SuperAI-IceLake-1v7.yrm` 带内还出现 `sub=4/5`（各 3 格）。
- **跨剧场未测**：四个剧场的区间已冻结且 `--verify-cache` 0 drift，但同一补丁在 desert / urban 上的表现没试过。
- **补丁数据不全**：N / NW 直段与部分转角缺失，`cliff-patches.toml` 的 `patches.missing` 是准数。
- **RMG 反推 0/16 只说明「不适用」**：`cliff_oracle.py` 自己提示样本 16 个崖格、证据偏弱，不能反推成「崖件表错了」。
- **`repair_terrain.py` 只修北向唇**：E/W 向唇格不处理；菱形边界上的 3 格残件也不清（北邻格不存在，凑不出顶+面对）。
- **坡道只有一支模板**：9x4 单元来自 IceLake；换成别的台地厚度/朝向没有验证过。

## 10. 已搁置：直绘崖面 / 方形中心岛

**试了什么**：从 sov08u.map（snow）按「台地格拐几个 90°」把边界分成 8 类（4 直边 + 4 角），
提取每类的 2×2 多格块部件，按 `sub = (y%2)*2 + (x%2)` 铺开，在纯平雪图上画 22×22 方形台地。
脚本：`scripts/extract_island_parts.py`、`scripts/draw_island.py`、数据 `references/island-parts.toml`。

**数据层结果（这些是真的）**：

- `check_ini --profile map` 0 error；`assert_map` 14 项 PASS；`--verify` PASS。
- 面行 22/22 连续；`|dz|` 全图只有 0 与 4；footprint 外 0 格变化。
- 修掉了一个真 bug：角件先写会占掉 `boundary+1` 的面件位，导致崖面整体偏内一格。

**实机判定：不合格，搁置**。观感仍有多处 bug（转角、崖面拼接）。已定位的三个结构性缺陷：

1. **角件是母本的"切角"画法**，不是真 90°；硬压成直角会变成相邻双面砖。
2. **四向坡只有 S 向**能从本地母本取到（N/E/W 没有可用通道）。
3. **部件样本太薄**：雪图里陆地朝向的 N/W 只有 10 个样本、四角 1–9 个（`sov08u` 的 N/W 低侧其实是水；
   `Silent(1V7)` 在 Δ4 下只有 N=13/S=11/W=54、**没有朝东的崖**，且它是 temperate）。

**恢复前提**（不满足就别重开）：一张**四面都临陆地**的方形/环形台地，且**四个方向都有可用坡道**；
拿到后用 `extract_island_parts.py --src <它> --report` 先看 8 类的样本数，低于 8 个就停。

**别再走的两条路**：按 z 差自动生成崖面（引擎没有这条载入期分支）；用 RMG 的件号表反推
（`cliff_oracle.py` 实测对手绘图 ±4 双向 0/16）。
