# 地图经济：矿石/宝石 overlay 与 ProduceCash

> 证据约定：`MAPFMT` = `docs/map-format.md`；`VERA-DOC` = `.dsh/skills/ra2-yr-vera20k-ini/data/vera20k/docs/map-format.md`（本地快照，gitignored）；
> `RULES` = `.dsh/skills/ra2-yr-vera20k-ini/data/retail/rulesmd.ini`；`VERA` = `<VERA20K-src>\src`（GPLv3，只引行为不抄）。
> 每条结论后是「文件:行」；「未测」= 需引擎实跑确认。本页是原创归纳，不转载上游原文。

## 1. 三种来源，先选再写

| 来源 | 适用 | 代价 |
| --- | --- | --- |
| 矿石/宝石 overlay | 常规图、要可采集经济、AI 有矿车 | 需要 `[OverlayPack]`/`[OverlayDataPack]`；密 AI 图上矿石占格会让基地选址失败（`MAPFMT` §4.4） |
| `ProduceCash` | 无矿图、观战图、只要稳定现金流 | 建筑落地后按周期发钱；必须玩家/AI 自造（见 §4） |
| 无矿模式 | 明确要「无矿」的用例 | 删 overlay + 关生长 + ProduceCash 补；**是选项，不是默认** |

- 选择规则：能接受采集玩法就写矿石；不想让 AI 被矿卡基地就无矿 + `ProduceCash`；不要为了「看起来完整」默认塞矿。
- 无矿模式的三个动作：删 `[OverlayPack]`/`[OverlayDataPack]`、`TiberiumGrows=no`/`TiberiumSpreads=no`、矿场 `ProduceCash` 补（`MAPFMT` §4.4）。
- 两种做法都不需要新写 overlay codec。

## 2. 矿石/宝石的格式事实（不涉及实现）

- 矿石与宝石都是 overlay 类型：`TIB01`（`Name=Tiberium (Green)`、`Tiberium=yes`，`RULES:28187-28192`）、`GEM01`（`Name=Gems`、`Tiberium=yes`，`RULES:29035-29040`）；注册在 `[OverlayTypes]`（`RULES:1736`，`GEM01=28` 见 `1764-1766`）。
- 每格一字节：`[OverlayPack]` 存类型（255=无），`[OverlayDataPack]` 存 frame/密度（引擎行为描述：`VERA\map\overlay.rs:4-8`，只引行为）。
- 布局按 `Size` 的宽+高选：≤512 用 512×512（`ry*512+rx`），513–1024 用 1024×1024（`ry*1024+rx`）；只按尺寸选，不看矿在哪（`VERA-DOC:37-45`）。
- `NewINIFormat=4`；VERA 不读两字节类型（`NewINIFormat=5` 的 pack 会被丢弃，地图变无 overlay），一幅图最多 255 种 overlay（`VERA-DOC:47-52`）。
- 生长/扩散是 `[General]` 键，零售默认都 `yes`（`RULES:44-45`）；无矿图必须显式关（`MAPFMT` §4.4）。
- 引擎写回时按 header 的 cell grid 选 side（512/1024），逐格写 id/frame（`VERA\map\map_export.rs:179-201`，只引行为）。

## 3. clean-room 边界

- 不复制/逐行移植 `VERA\util\lcw.rs`、`VERA\map\overlay.rs`、`VERA\map\map_export.rs`；只按 `VERA-DOC` 的格式事实独立实现。
- 若确实要移植：保留上游版权/许可声明、注明来源与改动，并先取得用户明确批准（`LEGAL.md#additional-terms`）。本仓库与上游同为 GPLv3 + 附加条款，不再需要目录隔离（`README.md`「许可」段）。
- 细节见 `overlay-codec.md` 与 `provenance.md`；`scripts/` 当前不写 overlay 编解码。

## 4. ProduceCash（无矿/混合时用）

- 键：`ProduceCashStartup`/`ProduceCashAmount`/`ProduceCashDelay`，缺省 0（`VERA\rules\object_type\reader.rs:1070-1072`）。
- `[CAOILD]` 例子（`RULES:13949-13951`）：Startup=1000（从 Neutral 捕获时给）、Amount=20、Delay=100（帧）。
- 模组 `[GAREFN]` 已有 Delay=60/Amount=100（`mod\MassSkirmish\rulesmd.ini:11725-11728`）。
- **周期 = `Delay-1` 帧**（`VERA\sim\credit_income.rs:144-153`）；15 帧/秒（`VERA\util\fixed_math.rs:39-42`）→ `Delay=16` = 15 帧 = 1 秒；`Delay=15` = 14 帧 ≈0.93 秒。
- 语义：任意 Structure、operational、非 MultiplayPassive 房，每周期发 Amount；负数扣钱（`credit_income.rs:411-457`）。Startup 只在旧房是 Neutral 时易主发一次（`209-214`），对自造矿场无意义。
- 地图预置的本地玩家建筑载入即删，AI 房名也对不上 → 发钱必须来自玩家/AI 自造建筑（`MAPFMT:112-127`；`VERA\sim\world\world_spawn.rs:786-796`）。

## 5. 地图内嵌覆盖

- 地图 INI 是 Scenario 层，覆盖任何 rules 节（`VERA\rules\mod.rs:29`；实测 `VERA\app\loading\init_helpers.rs:1136-1155`）。
- 例（无矿模式）：地图末尾写三阵营矿场 `ProduceCashDelay=16` / `ProduceCashAmount=100`；`[SROCK01] Immune=yes` 同理。

## 6. 验收

- 有矿图：`[OverlayPack]`/`[OverlayDataPack]` 存在且尺寸/布局符合 `Size`；生长键按设计。
- 无矿图：无这两个节、`TiberiumGrows=no`/`TiberiumSpreads=no`、矿场 `ProduceCashDelay/Amount` 存在。
- 动态（每周期到账）与实机 AI 行为**未测**；不要写成已验证。
