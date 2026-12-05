# 地图内置对象：1 格阻挡物与 LandType

> 证据路径约定：`RULES` = `.dsh/skills/ra2-yr-vera20k-ini/data/retail/rulesmd.ini`；
> `ART` = `.dsh/skills/ra2-yr-vera20k-ini/data/retail/artmd.ini`；
> `MAPFMT` = `docs/map-format.md`；`VERA` = `<VERA20K-src>\src`（独立引擎 checkout）。
> 本页每条结论后面是「文件:行」；标「未测」的需引擎实跑确认。

## 1. `[Terrain]` 是内置障碍的入口（不需要新 tile/codec）

- 地图写 `packed=ObjectType`，`packed = ry * 1000 + rx`（`MAPFMT` §2）。
- 引擎同式解码：`ry = pos / 1000`、`rx = pos % 1000`；`NewINIFormat < 4` 时 radix 退化为 128（`VERA\map\overlay.rs:246-247,263,278-281`）。
- 值是**不带方括号的 TerrainType 名**，引擎只在 `[TerrainTypes]` 表里查（`VERA\map\overlay.rs:249,268-282`）。
- **OverlayType 名（`SROCK01`/`TROCK01`）写进 `[Terrain]` 不报错，但不会渲染**：引擎造一个空 TerrainType 占位（没有 Rules/ART 回溯），art 目录不绑定、atlas 直接跳过。实测：写进 `[Terrain]` 的 `SROCK01` 会被 `Parsed/Constructed`，但 `Terrain sprites` 的计数里没有它的 sprite。
- `rx >= 1000` 的格子不能这样打包，读回会变成别的格子；宽+高接近 1000 的地图注意最右缘（`.dsh\skills\ra2-yr-vera20k-ini\data\vera20k\docs\map-format.md:58-66`）。
- 打包/解包与航点共用 `y*1000+x`（`tools\veramap.py` 的 `pack_cell` / `unpack_cell`）。

## 2. 零售内置对象（可直接用，不用新建）

| 对象 | 行 | 说明 |
| --- | --- | --- |
| `TREE01`…`TREE36` | `RULES:27660-27910` | 每节只有 Name/IsFlammable/RadarColor/两个 occupation 键 |
| `TIBTRE01`…`TIBTRE03` | `RULES:28109-28152` | `SpawnsTiberium=yes`、`Immune=yes` |
| `SROCK01`…`SROCK05` | `RULES:28693-28934` | Sand Rock，`Land=Rock`、`NoUseTileLandType=true`、`LegalTarget=false`、`IsARock=true` |
| `TROCK01`…`TROCK05` | `RULES:28936-28979` | Clear Rock，字段与 SROCK 相同 |
| `HDSTN01` | `RULES:28161-28166` | AlringtonStones，石头外观 |

- `[TerrainTypes]` 只注册到 `TREE36`（`RULES:1598` 起，`TREE01=16` 见 `1614`）；`SROCK01=171` **不在这里**，它在 `[OverlayTypes]`（`RULES:1905`）。所以 `TREE*` 能直接写 `[Terrain]`；`SROCK*`/`TROCK*` 必须先在 `[TerrainTypes]` 注册同名（VERA20K 的 merge 写法，见 §6），或改走 `[OverlayPack]`。
- 外观在 `ART` 有同名节（`TREE01` `12665-12668`、`SROCK01` `13286-13287`、`HDSTN01` `12845-12848`），都只有 `Theater=yes`；具体剧场 SHP 是否存在要用 `asset parse-check` / 实机确认。

## 3. occupation bits 决定「1 格挡谁」

- 引擎把 INI 的低 3 位映射到单元格的 3 个子格位：`(bits & 7) << 2`（`VERA\sim\terrain_object.rs:1270-1275`），即 1/2/4 → 0x04/0x08/0x10。
- **载具**：该格 occupation 非 0 即 `Occupied`（`VERA\sim\cell_rect.rs:467-479`）。
- **步兵**：只有 0x1C（bits=7，三个子格全占）才关门；bits=4 时仍能进 2 个步兵、能穿过（`VERA\sim\pathfinding\core.rs:1449-1456`）。
- 两个键缺失默认 **7**（`VERA\rules\terrain_object_type.rs:197-201`）；雪地取 `SnowOccupationBits`，其余剧场取 `TemperateOccupationBits`（`VERA\map\resolved_terrain\build.rs:360-361`、`VERA\rules\terrain_object_type.rs:279-284`）。
- 候选判定：
  - `TREE01` 4/6（`RULES:27660-27665`）→ 只挡载具，**挡不住步兵**，不能当完整隔离带。
  - `TREE04` 7/6（`RULES:27681-27686`）→ 温带/沙漠挡步兵，雪地 6 会漏。
  - `TIBTRE*` 不写这两个键 → 默认 7/7，但 `SpawnsTiberium=yes`（`RULES:28111`）会在无矿图长矿，避开。
  - `SROCK01`…`05` 不写键 → 默认 7/7，石头外观，沙漠主题首选；`HDSTN01` 4/7（`RULES:28161-28166`）温带会漏步兵。

## 4. 攻击性/耐久：不是「不可摧毁」

- **默认只是「不可直击」**：原版树木不显示攻击光标（`TreeTargeting=no`，`RULES:903`）；`LegalTarget` 默认 false（`VERA\rules\terrain_object_type.rs:414-421,464`）。
- `SROCK01` 明细（`RULES:28693-28700`）：`LegalTarget=false`、`Land=Rock`、`NoUseTileLandType=true`、`IsARock=true`；**没有** `TemperateOccupationBits`/`SnowOccupationBits` → 引擎默认 **7/7**（`VERA\rules\terrain_object_type.rs:197-201`），挡步兵+载具。
- 默认仍可被 Wood 溅射破坏：没写 Strength → 回退 `[General] TreeStrength`（零售 200，`RULES:398`；`VERA\rules\terrain_object_type.rs:444-447`）；没写 Armor → `wood`（`terrain_object_type.rs:164-167`）；Wood=yes 的溅射会扣血/摧毁（`VERA\sim\terrain_object.rs:1020`）。
- **要让「不可摧毁」成立，必须 `Immune=yes`**：引擎读入该键（`VERA\rules\terrain_object_type.rs:73,187`），命中后 `sim\terrain_object.rs:1020` 直接跳过普通地形伤害；stock 的 TIBTRE 就是例子（`RULES:28109-28121`，`Immune=yes` 在 `28121`）。地图内嵌覆盖即可：`[SROCK01]` + `Immune=yes`（覆盖机制见 `map-economy.md` §5）。
- 结论：默认隔离带=「不可直击、可被溅射打穿」；要不可破就写 `[SROCK01] Immune=yes`。不写 Immune 时关键分隔仍建议双排/加宽。

## 5. `[Rock]`/`[Wall]` 是 LandType 行，不是对象

- `RULES` 的 `[Rock]`（`30244-30253`）和 `[Wall]`（`30255-30264`）字段是 `Foot/Track/Wheel/...=0%` 与 `Buildable=no`，注释分别写「cliffs」「walls and other man made obstacles」。
- 它们是 `LandType` 的速度代价行：引擎把这些行读成 12 类地面的 `LandTypeSemantics`（`VERA\rules\terrain_rules.rs:239-243,243-309`），并让 Rock/Wall 地面 `ground_blocked`（`239-240`）；悬崖瓦片由 TMP 类型映射到 Rock（`105-121`）。
- 所以它们用于悬崖/墙的瓦片，**不能**写进 `[Terrain]` 当对象名（`[TerrainTypes]` 里也没有 Rock，见 `RULES:1598` 起）。

## 6. 选 1 格障碍并验证

0. 选 `SROCK*`/`TROCK*` 前先确认它是 OverlayType：要么在地图内嵌 `[TerrainTypes]` 追加一行同名注册（VERA20K merge 写法），要么改用 `[OverlayPack]/[OverlayDataPack]` 放 overlay id。直接写 `[Terrain]` 只会得到空占位。
1. 选 `SROCK01`（或 `02`…`05`，字段相同，`RULES:28900-28934`）；要树外观则用 `TREE04` 并接受雪地漏步兵。要真正不可摧毁，内嵌 `[SROCK01] Immune=yes`（见 §4）。
2. `[Terrain]` 逐格写 `ry*1000+rx=SROCK01`；隔离线用 **4-连通阶梯**（相邻格正交相接，不靠对角）。
3. 验证：8 邻域 flood-fill 必须得到 3 个不连通区；漏了先查 occupation（bits<7 的格步兵能穿），再查打包与剧场外观。
4. 「occupation bits 造成斜漏」需实测（步兵子格行为见 `VERA\sim\pathfinding\core.rs:1449-1456`）；仓库的 `assert_map.py` 已实现 8 邻域 flood-fill（`flood_fill`），可直接用来数连通区。
5. 不要新建 tile/codec；但 `[Terrain]` 只认已注册的 TerrainType 名——Overlay 名要先注册或改走 OverlayPack。

## 7. 三列岩墙 + 缺口

| 参数 | 值 | 说明 |
| --- | --- | --- |
| 岩石类型 | `SROCK01` | 沙岩；`SROCK02..05` 字段相同 |
| 厚度 | 3 列 | 同一 `u=x+y` 的三条 h 阶梯（`h=0/1/2`） |
| 缺口 | 2 处 × 3 格宽 | 开在墙内部（u 跨度 1/3、2/3 处），两端不贴边 |
| 键 | `packed = y*1000+x` | 与航点同一编码 |
| 类型注册 | `[TerrainTypes] 80=SROCK01` | 必须；否则空占位、不渲染 |
| 不可破 | `[SROCK01] Immune=yes` | TerrainType 字段，OverlayType 不读 |

可复制行形状：

```ini
[TerrainTypes]
80=SROCK01

[Terrain]
89090=SROCK01
90090=SROCK01
89091=SROCK01
```

**四种朝向（`scripts/add_wall.py --axis`）**：

| `--axis` | 固定坐标 | 延伸方向 | 屏幕上 | 备注 |
| --- | --- | --- | --- | --- |
| `h` | `x−y` | `x+y` | 竖线 | 静态门禁通过，未实机复验；三行隔列交错，带宽 3 |
| `u` | `x+y` | `x−y` | 横线 | 静态门禁通过，未实机复验；隔列交错 |
| `x` | `x` | `+y` | 斜线（下斜） | 直线行，贴着格子边 |
| `y` | `y` | `+x` | 斜线（上斜） | 待实机验证；直线行 |

- **斜向才是格子边的方向**：三阵营围墙自动连通走的就是 `x`/`y` 这种贴边方向，屏幕上看着是斜的。但 `[Terrain]` 岩石是独立物体，**没有围墙那种自动拼接纹理**；要真围墙外观得走 `[OverlayPack]`。
- 四条轴共用同一条断言：墙两端必须贴到可玩区边界（否则可绕行）、缺口是唯一通路、不压起点 4×4。脚本不满足就 exit 2 不写文件。

- 缺口：把 `u∈[gap_start, gap_start+2]` 的三条 h 行**一起**跳过；只跳一条会留阶梯缺口。
- 断言：留缺口时 4-连通自由区 = 1、补回缺口 = 2（缺口是唯一通路）；墙格不压任何起点的 4×4 展开区；起点离墙 ≥12 格。
- 日志判据：`Parsed N terrain objects` / `Constructed N map terrain objects`；正常渲染时 `Terrain sprites` 的类型计数包含 `SROCK01`（日志判据，未实机复验）。
