---
name: ra2-write-validator
description: 验收层：结构/引用走共享门禁 tools/check_ini.py，本 Skill 叠加 --expect 用例期望、--baseline sha256、provenance 许可审计与内存自检。
---

# ra2-write-validator

**验收层**：结构与引用的唯一实现在 `tools/ini_validator`，入口 `tools/check_ini.py`；本 Skill 的
`validate.py` 只做三件共享门禁不做的事：叠加 `--expect` 用例期望、用 `--baseline` 锁定旧产物、
跑 `provenance` 许可审计。它不重复实现结构检查，也不生成、不修复、不跑游戏。

脚本：`scripts/validate.py`。结构检查（含航点几何）由共享库完成，本层额外依赖
`tools/veramap.py` 与 `lzokay` 做地形期望与 `--expect` 解码；缺依赖时先
`python -m pip install -r tools/requirements.txt`。

## 何时用

**触发**

- 新建或编辑地图后，要证明结构合法（航点可部署、内嵌节可解析、无重复键等）。
- 改 `mod/*` 的 INI 生成物后，要查注册表 / `Image` / 武器 / 弹头 / 抛射体 / AI 链。
- 需要一个用例门禁：同一份 `--expect` 既能给生成器断言，也能给外部验收复跑。
- 需要许可/来源审计（GPL、零售资产、`data/` 边界）。

**不触发**

- 只做玩法平衡、实机观感、帧率测试 → 本 skill 只出静态证据。
- 想生成地图或改地图 → 用地图 skill；本 skill 只读产物。
- 只查某个 INI 键的语义 → 用 `ra2-yr-vera20k-ini`。

## 首轮门（Grill-me）

- 先定验收口径：走 `--expect` 用例、`--fail-on error|warn`（`--strict` = warn）还是 `--baseline` 旧产物？三者结论不可互换。
- 本方向最常缺：验哪个产物/地图、期望项从哪来、旧图 sha256 由谁提供。
- 新建产物/用例 ID 默认 `WLS` 前缀；历史 `ZAI*` 资产不改名，验收时按原名核对。
- 缺项先回问，不猜着开工；一次问清 3–6 项，验收口径未定不跑结论。
- 详见 `.dsh/skills/_shared/first-round-grill.md`。

## 命令

仓库根执行（Python 3.11+）：

```powershell
# 唯一结构门禁（结构/引用/触发器/航点几何），先跑它
python tools/check_ini.py --profile map --fail-on error maps/<name>.yrm
python tools/check_ini.py --fail-on error mod/MassSkirmish

# 内存 fixture 自检
python .dsh/skills/ra2-write-validator/scripts/validate.py --selftest

# 通用地图检查（结构走共享门禁，本层只加地形/内嵌/期望项）
python .dsh/skills/ra2-write-validator/scripts/validate.py map --src maps/<name>.yrm

# 叠加用例期望
python .dsh/skills/ra2-write-validator/scripts/validate.py map --src maps/<name>.yrm `
  --expect .dsh/skills/ra2-map-architect/cases/<case>/expect.toml --strict

# 用 sha256 锁定一张已审阅的旧图（图一改就失效，重新按新产物检查）
python .dsh/skills/ra2-write-validator/scripts/validate.py map --src maps/<legacy>.yrm --baseline <sha256>

# INI 三入口（结构/引用仍先跑 check_ini；本层只叠期望，--fail-on error 是默认档）
python .dsh/skills/ra2-write-validator/scripts/validate.py unit --rules-dir mod/MassSkirmish --fail-on error
python .dsh/skills/ra2-write-validator/scripts/validate.py ai   --rules-dir mod/MassSkirmish
python .dsh/skills/ra2-write-validator/scripts/validate.py all  --src maps/<name>.yrm --rules-dir mod/MassSkirmish

# 兼容旧名：mod 不带 --src 时 = unit + ai；带 --src 时 = all
python .dsh/skills/ra2-write-validator/scripts/validate.py mod --rules-dir mod/MassSkirmish
python .dsh/skills/ra2-write-validator/scripts/validate.py mod --src maps/<name>.yrm --rules-dir mod/MassSkirmish

# 许可 / 来源审计（--license 是同一检查的别名）
python .dsh/skills/ra2-write-validator/scripts/validate.py provenance --strict
```

退出码：`0` 通过；`1` 达到阈值；`2` 参数或依赖错误。阈值由 `--fail-on` 选：
`error`（默认，保持旧行为）只把 error 判失败；`warn` 连 warning 一起判，`--strict` 是它的别名，
同时给出时 strict 优先；`never` 只输出报告、恒 exit 0，不能当验收门禁。输出行：error 为
`file:line: check: message`，warning/info 在行号后多一个 `warning:` / `info:` 标记。`--json` 输出
`{command,file,strict,fail_on,expect,baseline,ok,exit,counts,issues[]}`。

## 默认 generic 语义（重要）

`map` 默认**不**把下面这些当失败，只记录 info：

- GameMode 不是 6 个过滤名（甚至没有 GameMode）；
- 有 `[OverlayPack]`/`[OverlayDataPack]`（矿石）；
- 地形高度不恒定（非纯平）；
- 没有地图内嵌 `ProduceCash` 经济节；
- 没有 `[Terrain]` 隔离带，或障碍多于/少于 2 条长条带；
- `[Terrain]` 对象落在 playfield 菱形外 1 到 2 格（引擎仍能载入，generic 只 warning；
  用例可用 `terrain_outside_playfield` 显式升为 error 或放行）。

这些是**用例期望**，只在 `--expect` 声明时检查。共享门禁仍会报 error 的是：缺
`[Basic]`/`[Map]`/`[Waypoints]`、读不出 `Size/LocalSize`、航点键/值非法、航点重复或
越界或放不下 4×4 建造厂、触发器 ID 重复、触发器/事件/动作/标签引用断链、动作航点缺号、
单值超过 511 字节、`IsoMapPack5` 帧损坏。结构重复键默认 warning，写方仍须按 error 标准清零。
地形解码、`[Terrain]` 对象归属与 `--expect` 项由本层补充。

## `--expect <toml>` schema

调用方给文件，validator 不 import 任何 `cases/` 代码。两种写法都支持：

*a) 平铺（最小写法）*

```toml
players = 120
flat = true
ore = "absent"            # absent | present | any
gamemodes = ["standard", "teamgame", "megawealth", "duel", "meatgrind", "navalwar"]
layout = { groups = 3, cols = 8, rows = 5, order = "column" }
barriers = { count = 2, regions = 3 }
economy = { sections = ["GAREFN", "NAREFN", "YAREFN"], delay = 16, amount = 100 }
```

*b) 用例目录写法（`[build]` + `[expect]`，地图 skill 的 `cases/*/expect.toml`）*

读取规则：`[expect]` 优先，未写时回退 `[build]` 的 `players` / `game_modes` /
`layout` / `barriers` / `economy`；`[build.economy.keys]` 的
`ProduceCashDelay/Amount` 作为经济期望；`[expect]` 里的 `flat`、`no_overlay`、
`regions` 直接生效。其余未识别的键记 info，不失败。

字段语义：

| 键 | 含义 |
| --- | --- |
| `players` | 期望的 MaxPlayers 与 0..N-1 航点数量 |
| `layout` | `groups` +（`cols`+`rows` 或 `group_size`）+ `order=column/row`；按 `(h,v)`/`(v,h)` 检查组内顺序、组间 h 带不重叠 |
| `flat` | `true` 要求 `max(z)-min(z)==0`，`false` 要求存在高度差 |
| `ore` / `overlay` / `no_overlay` | 期望有无矿石 overlay |
| `gamemodes` | 精确集合（大小写不敏感），并要求地图里写的是小写 |
| `barriers` | `count` 长条带数、`regions` 8 邻域 free 区数、`require_4conn`（默认 true） |
| `economy` | 要求内嵌的节名列表、`ProduceCashDelay`/`ProduceCashAmount` 精确值 |
| `terrain_outside_playfield` | `error` / `warning`（默认）/ `allow`：控制 `[Terrain]` 对象落在菱形外的级别 |

## `--baseline <sha256>`

给一张**已审阅的旧产物**一个内容指纹；哈希匹配时只把 `map/waypoint-outside-playfield` 与
`map/waypoint-not-deployable` 这两类既有偏差降为 info，其他检查照旧。哈希不匹配会报
`baseline-mismatch`（图变了就必须按新产物重查），不会静默放行。取代按文件名放行。

## 写入契约

本 Skill 只读：契约由写方（生成器或手工编辑）执行，本 Skill 负责验。四条是共性规则，
`ra2-map-architect` 的地图与 `ra2-ai-choreographer` 的 AI 表述是它们在各自领域的展开。

1. **注册表追加**：新 ID 取 `max(现有数字键)+1`，不复用已删编号、不填零售空号、不重排。
   写前读回目标注册表，写后查编号唯一与重号。
   执行时机：新增单位、建筑、武器、弹头、抛射体、AI 链实体之前与之后。
   落点与命令：`[InfantryTypes]`/`[VehicleTypes]`/`[AircraftTypes]`/`[BuildingTypes]` 等
   数字键注册表；`python tools/check_ini.py --fail-on error <目标>`。

2. **重复键处理**：同一节重复键属于错误状态，写前必须读回并消除。
   `check_ini` 对结构重复键默认 warn（`tools/ini_validator/spec.py:77`），
   地图内触发器 ID 重复是 `map/duplicate-id` error；写入方一律按 error 标准处理，
   不得依赖后写覆盖。原生解析首个胜出，跨层覆盖另算（见第 3 条）。
   执行时机：改任一已有节之前，写后回读确认只剩一个同名键。
   命令：`python tools/check_ini.py --profile map --fail-on error <地图>` 或
   `python tools/check_ini.py --fail-on error <目标>`。

3. **加载顺序**：根 INI 先加载，mod 同名文件覆写根，地图内嵌段再压过 mod。
   改覆写前核对 `references/01-syntax-and-load-order.md`（`ra2-yr-vera20k-ini`），
   不要假设后写一定生效。
   执行时机：决定键写进根、mod 还是地图内嵌段之前。
   落点：`mod.ini [Files]`、`mod/<mod>/*.ini`、地图内嵌节。

4. **备份/回滚**：写前把目标复制为 `<目标>.bak-<时间戳>`，装 mod 前整目录备份；
   任一校验失败或中断立即还原，不带着半写状态继续。
   执行时机：任何写入之前，回滚在校验失败或中断时。

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item '<目标>' "<目标>.bak-$stamp"
Copy-Item -Force "<目标>.bak-$stamp" '<目标>'          # 校验失败即还原
Copy-Item -Recurse '<游戏目录>/Mods/<mod>' "<游戏目录>/Mods/<mod>.bak-$stamp"
```

## 检查项

### `map`（generic + expect）

| check | 级别 |
| --- | --- |
| `map/missing-section` / `map/map-key` / `map/waypoint-key` / `map/waypoint-value` / `map/duplicate-id` / `map/trigger-fields` / `map/event-tokens` / `map/action-tokens` / `map/orphan-*` / `map/action-waypoint` / `map/waypoint-outside-playfield` / `map/waypoint-not-deployable` / `map/value-too-long` | error |
| `structure/duplicate-key` / `map/waypoint-gap` / `map/waypoint-count` / `map/inert-trigger` / `map/tag-*` / `map/trigger-name` | warning |
| `map/action-waypoint-literal` / `structure/mixed-eol` / `map/isomap-missing` | note |
| `terrain-decode` / `terrain-empty` / `terrain-key` / `terrain-cell` / `terrain-object-unknown` / `embedded-section-unknown` | error（本层） |
| `terrain-outside-playfield` | warning（generic；用例可设 error/allow） |
| `terrain-flat` / `overlay` / `economy` / `terrain-barriers` / `gamemode` / `waypoint-layout` | info（generic 只报告，不判定） |
| `expect-*` | 按 `--expect` 判 error/info |
| `map/waypoint-outside-playfield` / `map/waypoint-not-deployable` | `--baseline` 匹配时降为 info |

### `unit`

结构由共享引擎的 `registry/*`、`ref/weapon`、`ref/warhead`、`ref/image` 检查，本层只做转换：

- `[InfantryTypes]/[VehicleTypes]/[AircraftTypes]/[BuildingTypes]` 的数字键唯一、值唯一、不跨表重复。
- 单位 `Primary/Secondary/Elite*/OccupyWeapon/WeaponN` 指向的武器节存在。
- 武器节 `Warhead=` 在 `[Warheads]` 注册或存在节；`Projectile=` 有对应节。
- 单位 `Image=`（缺省为单位 ID）在 `artmd.ini` 有节。

目标节缺失默认 warn（零售存在大量历史例外），要严格闭环时用
`--severity ref/warhead=error --severity ref/image=error` 提升。

### `ai`

由共享引擎的 `aimd/*` 检查，本层只做转换：

- `[TeamTypes]` 每个 ID 有节，`TaskForce=`/`Script=` 落在 `[TaskForces]`/`[ScriptTypes]`。
- TaskForce 有节，其 `数量,单位` 的单位在四张单位注册表内；ScriptType 有节。
- `[AITriggerTypes]` 的 18 字段与 Team1 注册在共享引擎里检查；设计 vs 产物的档位一致性仍由 `check_team_ladders.py --aimd` 负责。

### `provenance` / `--license`

- `git ls-files` 中没有 `data/` 目录下的文件、没有 `.mix`、没有 `mod/` 之外的零售
  INI 名（`rulesmd.ini` 等）。
- `.dsh/skills/**` 文件不含 GPL 全称标题、FSF 版权行或 Rust `//!` 文档代码行。
- `LICENSE`/`NOTICE` 含 VERA20K、GPL、商标/无关联声明。
- `data/vera20k` 数据快照路径被 gitignore。

## 零售既知例外

零售既知例外（`NAPSYA` 重复、`METEOR01/02` 的 `Warhead` 无节、个别单位无 art 节等）
统一由 `tools/ini_validator/spec.py` 的规则集与 selftest 维护，本层不再保留第二份白名单。
新增例外必须有零售快照或引擎源码证据，并同步 `spec.py` 与它的自测，不要只改文档。

## 失败处理

1. 先跑 `python tools/check_ini.py --fail-on error <目标>`，结构/引用/几何问题改生成器或数据，不改校验器迁就产物。
2. 再看 `file:line: check`；本层只补期望、基线与许可，不重复结构判定。
3. INI 断链先重建产物（生成物不手改），再跑 `unit`/`ai`。
4. 用例失败：核对 `expect.toml` 是否与实际设计一致；不要为了过门禁改期望值。
5. `--strict` 会把共享引擎的 warning 也判失败；`unit`/`ai` 在 MassSkirmish 上带既有 warning，验收新产物才用 `--strict`，旧产物用 `--baseline` 记录指纹。

## 边界

- 不生成/改写地图、不改 `mod/`、`tools/`、`docs/`、`LICENSE`。
- 不实现结构检查：结构/引用/触发器/几何归 `tools/ini_validator` 与 `check_ini.py`，本层只消费其结论。
- 静态通过不等于实机：引擎载入、寻路是否真的被隔离带阻断、`ProduceCash` 是否每秒
  到账、120 AI 出动率/帧率，都需要引擎/观战实测，本 skill 不宣称已验证。
- 不替代生成侧断言（地图 skill 的 `assert_map.py` 更严：间距、Header、组内同区等），
  也不替代装后无头 probe。
- 不自动修复、不 commit、不 install。
