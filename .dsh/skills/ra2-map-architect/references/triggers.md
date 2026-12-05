# 地图触发器：格式、计时与「发钱」边界

> 证据路径约定：`RULES` = `.dsh/skills/ra2-yr-vera20k-ini/data/retail/rulesmd.ini`；
> `MAPFMT` = `docs/map-format.md`；`FA2` = `.dsh/skills/ra2-yr-vera20k-ini/data/fa2/FAData.ini`（GBK）；
> `VERA` = `<VERA20K-src>\src`（独立引擎 checkout）。
> 本页每条结论后面是「文件:行」；标「未测」的需引擎实跑确认。

## 1. 四段格式

| 段 | 行格式 | 说明 |
| --- | --- | --- |
| `[Triggers]` | `ID=HOUSE,<none>,NAME,DISABLED,EASY,MEDIUM,HARD,TRANSFER` | `MAPFMT` §5.1；示例见 `vm.trigger_block` |
| `[Events]` | `ID=COUNT,KIND,PARAM_TYPE,VALUE` | `MAPFMT` §5.1 |
| `[Actions]` | `ID=COUNT,KIND,P1,P2,P3,P4,P5,P6,WAYPOINT` | `MAPFMT` §5.1 |
| `[Tags]` | `ID=REPEAT,NAME,TRIGGER_ID` | `MAPFMT` §5.1 |

- 同一个触发器在四段里用**同一个 ID key**（`vm.trigger_block`），Tag 的第三字段指回 Trigger ID。
- **`[Actions]` 第一个数字是「动作条数」，不是动作编号**：一条动作 8 个 token（`KIND,P1..P6,WAYPOINT`）；写 `1,16,0,...` 才是「1 条动作 16」（`MAPFMT` §5.2；`vm.trigger_block`）。
- 单值有 512 字节上限，动作多要拆成多条触发器（`MAPFMT` §5.2）。
- 航点字段是**字母**：`A=0`、`B=1`…`Z=25`；两位字母 `26*第一+第二+26`（`MAPFMT` §5.2）。引擎文档的扩展范围 `A..ZZZ`、`ZZ=701`、`ZZZ=18277` 见 `.dsh\skills\ra2-yr-vera20k-ini\data\vera20k\docs\map-format.md:98-101`。

## 2. 计时、重复、归属

- **事件 13 = 计时器，单位秒**；内部按 `value × 15` 帧（`MAPFMT` §5.2），15 帧/秒的来源见 `VERA\util\fixed_math.rs:39-42`。
- `[Tags]` 的 `REPEAT`：`0` 一次性，`2` 可重复（会重置计时器），`1` 是特殊语义、不要当循环（`MAPFMT` §5.2；`vm.trigger_block` 用 0 与 2）。
- 计时器事件（13）归 Logic 标签，每帧轮询，不需要挂到房屋或单位上（`MAPFMT` §5.2；`vm.trigger_block` 的模块说明）。
- 最小可用例子（1 秒后揭全图）：`Trigger=Americans,<none>,RevealAll,0,1,1,1,0`、`Event=1,13,0,1`、`Action=1,16,0,0,0,0,0,0,0`、`Tag=0,RevealAll,<trigger-id>`（`vm.trigger_block`）。

## 3. 本项目用过的 stock 动作 6/16/109

证据集合：`vm.trigger_block`（生成器）与 `MAPFMT` §5.3（动作表）。

- **16 = 揭开全图**：`1,16,0,0,0,0,0,0,0`，tag 用 `REPEAT=0`（`vm.trigger_block`）。
- **6 = All to Hunt**：参数是 Ares `Player @ X` 房屋选择器 `4475 + slot`（`vm.trigger_block`；`MAPFMT` §5.3），tag 用 `REPEAT=2` 周期重发（`vm.trigger_block`）。
- **109 = 在航点施放铁幕**：最后一个字段 `A`（航点 0）（`vm.trigger_block`）。
- 本图包已移除 `AIHunt*`（`--no-hunt`），但四段格式仍是参考（`MAPFMT` §5.4）。

## 4. 原版没有「给钱」动作

- FA2 的 stock 动作表只到 145（`FA2:1518-1664`）；其中没有直接加钱的动作。给钱只能间接：**108 建小木箱**，箱子类型 `0`/`6` 是金钱（`FA2:1627`）；**109** 是铁幕、不是钱（`FA2:1628`）。
- VERA 的 `AddMoney=1015` 属于 **Wasm 扩展模块**的 atomic action，不是 stock：常量定义与实现见 `VERA\sim\ext_modules\actions.rs:27,158,620-625`，导出见 `VERA\sim\ext_modules.rs:158-160`；它只在模块调用 `action` host import 时执行（`actions.rs:1-6`），只读地图触发器不会走到这里。
- 结论：**发钱用 `ProduceCash`（见 `map-economy.md`），不要用 stock 触发器**；`1015` 属后续 Wasm 阶段，写进 stock 地图不会生效（未测，按不生效处理）。
- 顺带：也没有「部署 MCV」的 stock 动作（`MAPFMT:109-110`），别用触发器补部署。

## 5. 写触发器检查清单

- [ ] 四段用同一触发器 ID；Tag 第三字段指回 Trigger。
- [ ] `[Actions]` 首数字 = 动作条数；每条 8 token。
- [ ] 航点用字母（`A`=0），不写数字 0。
- [ ] 事件 13 的 value 是秒（内部 ×15 帧）。
- [ ] `REPEAT` 只用 0 或 2；不要用 1 做循环。
- [ ] 单值 ≤512 字节，超了拆条。
- [ ] 不写 `1015`、不把 `108` 当稳定发钱方案。

## 6. 按户刷兵：动作 80

```ini
[Triggers] <ID>=<none>,<none>,<NAME>,0,1,1,1,0
[Events]   <ID>=1,13,0,60
[Actions]  <ID>=1,80,1,<Team>,0,0,0,0,A
[Tags]     <TAG>=0,<NAME>,<ID>
```

- **`P1` 必须是 `1`（参数类型 = Team），队名放 `P2`**。写成 `80,<队名>` 时 `atoi("WLS-…")=0`，动作静默 `return false`，日志无报错、`check_triggers` 照样 PASS。
- 归属：`[TeamTypes] [<Team>] House=<Player @ A>`；`TaskForce=<TF>`（`0=3,APOC`）；`Script=<Script>`（`0=5,0`）。
- 航点字母与座位一一对应（`A`=0…`D`=3），`<Player @ A..D>` 用同一套字母；引擎最多支持到 `DP`（119）。
- 两波写法：`Event 13=60` + `REPEAT=0`（一次性）+ `Event 13=120` + `REPEAT=2`（每 2 分钟）；每户各一条，共 `2×户数` 条。同一 Tag 重复 fire 是「再生成一队」，不会叠加到同一队。
- 样例（占位）：`WLS-DROP00=1,80,1,WLS-<NAME>,0,0,0,0,A` / `WLS-DROPT00=0,WLS-DropA0,WLS-DROP00`。
- 间隔：本页的 60/120 是示例参数；通用触发器没有全局默认，hunt 默认 60，其余 60/300 必须问用户。
