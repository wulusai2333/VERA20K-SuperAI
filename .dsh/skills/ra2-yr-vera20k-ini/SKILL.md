---
name: ra2-yr-vera20k-ini
description: 查/改《红色警戒2：尤里的复仇》与 VERA20K 引擎的 rulesmd/artmd/aimd/soundmd/evamd/thememd 等 INI 数据（注册表、单位、武器与弹头、Art/AI、地图 INI）时使用；也用于「新增/组合一个单位或武器」这类请求（拼新 ID、克隆 donor、追加注册表、配 Art/Cameo）。任何「帮我组合/新建/加一个单位」的请求，先按本 skill 的「首轮门」做反问补全，再查数据。提供权威零售基线、VERA20K 引擎键名索引与本地数据快照。
---

# RA2 / YR 与 VERA20K INI

字段目录以 `data/reports/field-catalog.json` 与 `scripts/verify_data.py` 输出为准；
`references/02-global-sections.md` 由该目录生成。

## 触发 / 不触发

**触发**

- 查或改 YR 零售 INI：`rulesmd.ini`、`artmd.ini`、`aimd.ini`、`soundmd.ini`、`evamd.ini`、
  `thememd.ini`、剧场/模式/UI/战役 INI。
- 确认某节/键是否被 VERA20K 引擎读取、键名大小写与读取器（`src/rules/**` 的 `.read_*` 调用点）。
- 给单位/建筑/武器/弹头/超级武器/动画登记或改数值，且需要注册表、武器四件套、Verses 位序等硬约束。
- 查/改地图局部 INI 字段（`[Basic]`/`[Header]`/`[Map]`/`[Lighting]` 等；**不是生成地图文件**）
  或写 mod 的 INI 覆盖层。

**不触发**

- 只问 VERA20K 安装、构建、崩溃排障 → 用引擎项目自身文档。
- 只改本仓库 `tools/` 生成器或 `mod/MassSkirmish` 生成物 → 先读 `AGENTS.md` §2 至 §4；
  本 skill 只提供 INI 事实，不替代设计/产物门禁。
- 纯玩法平衡讨论，不需要落到 INI 字段。
- 生成/编辑地图文件（`.yrm`/`.mpr`/`.map`）、地形、waypoints、triggers、ore、preview
  → 用 `ra2-map-architect`。
- 写 INI/地图的共性规则（注册表、四件套、引用闭环、写入契约）
  → 用 `ra2-write-validator` 的“写入契约”。
- 需要零售资产（MIX 内容）分发或打包 → 本 skill 只允许本地快照，不提供再分发。

## 首轮门（Grill-me）

- 最常缺 5 类：阵营归属、对象类型与定位、武器与弹头风格（默认 M60/SA 链）、扩展键口径（默认只写零售键）、美术来源（默认复用 donor 的 Art/Cameo）；**武器与扩展键两项必须显式问**。
- 新建单位/武器/弹头默认 `WLS` 前缀；复用历史 `ZAI*` 资产（`ZAIKEEP` 等）保留原名，不改名。
- 管线默认 `MassSkirmish`（非目标「不新增单位类型」）；缺项先回问，不猜着开工。
- 详见 `.dsh/skills/_shared/first-round-grill.md`（A 方向与覆盖自查）。

## 加载顺序（本 skill 内部）

1. 先读 `references/00-index.md`，按主题选一篇 `01` 至 `08` 与 `11`。
2. 需要某个键的解读或真实键名/节名时，**先跑
   `python .dsh/skills/ra2-yr-vera20k-ini/scripts/lookup.py --key <KEY>`** 拿 `key_summary`
   （R/E/M 标记、engine readers、ModEnc 默认值、来源 `file:line`；只看解读加 `--explain-only`，
   即 `python .dsh/skills/ra2-yr-vera20k-ini/scripts/lookup.py --key <KEY> --explain-only`）；
   再按需查 `data/retail/`（29 个权威零售 INI 快照）与
   `data/vera20k/supported-keys-raw.json`（引擎源码字面量键索引）。
3. 查某个单位/武器的现场数值（射程/星级/限制）时，**先读
   `references/11-evidence-first-lookup.md`**，用
   `python .dsh/skills/ra2-yr-vera20k-ini/scripts/sections.py --file <ini> --sections <SECTION_LIST> --keys <KEY_LIST>`
   一次抽取；不要整读 INI。
4. 需要“这个键是什么、谁在读、有没有官方样本、社区怎么解释”时，**先查合并目录**
   `data/reports/field-catalog.json`（条数以文件为准，来源分级见
   `data/reports/provenance-legend.md`；人读版 `field-catalog.md`，全局节表
   `references/02-global-sections.md`）。
5. 需要语义解释细节时查 `data/modenc/flags.json`（ModEnc `{{Flag}}` 已解析字段：
   `files`/`types`/`values`/`default`/`ra2`/`yr`/`ares`，另含参数原文 `params` 与页面 URL；
   逐页 wikitext 缓存在 `data/modenc/pages/`，`data/modenc/page-index.json` 仍是页面索引）。
   `data/fa2/` 是第三方自由文本，只作找键线索，**不解析、不作权威**。
6. 需要判断「零售 vs VERA20K / red2」差异时查 `data/crosscheck/` 与 `data/vera20k/engine.json`。
7. 改 INI 前按目标先跑结构门禁，并按 `references/01-syntax-and-load-order.md` 核对加载顺序：

    ```powershell
    python tools/check_ini.py --profile rules --fail-on error mod/MassSkirmish/rulesmd.ini
    python tools/check_ini.py --profile art --fail-on error mod/MassSkirmish/artmd.ini
    ```

## 硬约束

1. **加载顺序与 include 规则**：根文件按 profile（默认 `yr`）声明顺序加载，mod 的 INI 在根文件之上叠加；
   `config.toml` 的 `[ini]` 可改根文件名。事实与 include/覆盖/重复节语义见
   `references/01-syntax-and-load-order.md` 与 `data/vera20k/docs/ini-roots.md`；
   本页只记录事实，不推断。
2. **注册表登记**：新增单位/建筑/步兵/飞机/武器/弹头等必须在对应注册表节登记
   （如 `[VehicleTypes]`、`[BuildingTypes]`、`[InfantryTypes]`、`[AircraftTypes]`、
   `[WeaponTypes]`、`[Warheads]`），否则不会被实例化；注册表条目必须与对象节一一对应。
3. **注册表编号：零售样本从 1 起且带空号；VERA20K 读注册表不在首个缺号处停止**：
   `[InfantryTypes]` 1 至 65、`[VehicleTypes]` 1 至 84（空号 29/31/71/72）、`[AircraftTypes]`
   1 至 12、`[BuildingTypes]` 1 至 406（空号 253/273/304）
   （`data/retail/rulesmd.ini:998-1593`）。VERA20K 的显式注册表加载遍历该节**全部键**
   （按文件出现顺序），只取值、不用数字键名做遍历控制或索引；空号既不截断读取也不占位，
   类型索引按分配顺序，处理后的投影再重写成 0..N-1 连续编号
   （`src/rules/native_processing/pass_processor.rs:522`、`src/rules/ini_parser.rs:388`、
   `src/rules/native_processing/pass_processor.rs:1195`；回归
   `src/rules/ini_parser_tests.rs:348`）。因此「0 起连续 / 断号截断」都不能当通则；
   新增条目按现有最大编号 +1 追加只是可读约定。原版引擎是否在首个缺号停读仍**未验证**
   （证据与残余见 `references/07-vera20k-deltas.md`）。
4. **武器四件套**：`Primary=` → `[Weapon]` 节 → `Projectile=`/`Warhead=` → `[Warhead]` 的 `Verses=`；
   任一环缺失即无伤害或回退默认，改武器必须四环同查。
5. **多值列表按位对齐**：`Verses=` 为 11 项（对应 11 类 Armor），`Armor=` 枚举顺序固定；
   插入/删除项会让后续整体错位，只能按位改值。
6. **距离与速度单位不统一**：`ReadRange` 类字段（`Range=`、`GuardRange=`、`AirRangeBonus=` 等）
   在 INI 里写**格数**，引擎读取时 ×256 转 lepton（`src/rules/ini_value.rs:1494`、
   `src/rules/object_type/reader.rs:66`）；`Speed=` 是 0 至 100 百分比再映射 0 至 255
   （`ini_value.rs:1432`/`1451`）；另有字段直接以 lepton 计。字段级读取器需逐个确认，
   禁止一律 ×256。
7. **`%` 语义**：带 `%` 的字段按百分比解释（0 至 100 与 0.0 至 1.0 两种写法不可混用），
   具体字段以零售样本为准；未核对的字段不要按直觉填。

## 来源分级与使用规则

`data/reports/field-catalog.json` 的每条都有 `sources[]`、`markers` 与
`value_authority`/`explanation_authority`；完整定义见
`data/reports/provenance-legend.md`。

| 标记 | 来源 | 权威 | 规则 |
| --- | --- | --- | --- |
| `R` | 官方零售 INI（`data/retail/`） | official_retail | **改零售只信 R**；值/默认值/结构以样本 `file:line` 为准 |
| `E` | VERA20K 实现（`src/rules/**` 的 `.read_*`） | engine_implementation | 只证明引擎读；`engine_only` **不得冒充原版** |
| `M` | ModEnc `{{Flag}}` 社区文档 | community_modenc | **M 只解释**；`modenc.default` 永不写进 `retail` |
| `F` | FA2 / 第三方文本（`data/fa2/`） | 无 | 不作权威；本 catalog 不解析 FA2，恒 `fa2.documented=false` |
| `C` | R 与 E 交叉核对 | 过程，不是来源 | 只用来发现“零售有/引擎没读”等差异，不能单独当值来源 |
| `R+?` | 有 R、无 M 的展示标记 | 无 | 无解释零售键标 `R+?`，**不编造**默认值/语义 |

使用顺序：查 `R` 样本 → 用 `E` 判断 VERA20K 是否读取 → 用 `M` 理解语义 →
回 `data/retail/` 原文核对 → 再改。`kind=registry_index` 是数字注册表索引，不进入字段表；
`status` 与 `markers` 的机器可读定义以 JSON 为准（`R+?` 只在人读表出现）。

注意：`E` 只覆盖 `.read_*` 字符串字面量调用点；表驱动读取（例如
`src/rules/native_processing/pass_techno.rs` 的 `("Primary", false, 0)`）不在扫描内，
所以 `E` 缺失**不等于**引擎不读。`engine.extension` 只为 `engine_only` 键设置；
零售键即使被 Ares/Phobos reader 读取也为 `null`。`modenc.default`/`values` 是清洗后的
展示文本（`default_raw`/`values_raw` 保留原文），`M` 的默认值仍不得写进零售。

## VERA20K 权威边界

本 skill 只做**查询与解释**：给 INI 事实、来源与解释，不重建 VERA20K 的运行时、
资产与地图实现。需要运行时/资产/地图结论时，调用下表的权威工具并引用其输出。

| 问题 | 权威入口 | 边界 |
| --- | --- | --- |
| 零售值/默认值/结构 | `data/retail/` 的 `file:line`（标记 `R`） | 改零售只信 R；值以样本原文为准 |
| 字段语义/默认值解释 | ModEnc 页面（标记 `M`，`data/modenc/flags.json`） | M 只解释；`modenc.default` 绝不写进零售；引用须署名 |
| 引擎读没读/谁在读 | `data/vera20k/supported-keys-raw.json`（标记 `E`，`src/rules/**` 的 `.read_*` 字面量） | E 是**静态源码扫描**，不是运行时结论；表驱动读取不在扫描内，E 缺失 ≠ 引擎不读；运行时以 `asset ini-get`/`ini-type` 为准 |
| 运行时 INI 访问器 | `asset ini-get`（`--domain/--reader/--map/--mode-id/--ra2-dir`）、`asset ini-type` | `lookup.py --runtime-check` 只是**薄封装**：直接调 asset 并回传 JSON，不复制 asset 的解析逻辑 |
| 零售资产（MIX/图像/音频/字符串） | `asset art-for`、`corpus-baseline`、`render`、`parse-check` | 资产事实归 asset；本 skill 只提供 INI 字段与本地快照，不解析资产 |
| 地图文件（`.mmx/.yrm/.map`、地形/预览） | 本仓库 `tools/veramap.py`、`tools/build_maps.py`；VERA 的 `src/map`、`map_render.py` | 地图读写/渲染归这些工具；本 skill 不改地图、不重建地图解析；生成/编解码见 `ra2-map-architect` |

**本 skill 不重建这些实现**：不内置运行时 INI 解析器、不做资产解码、不做地图读写；
`lookup.py` 只索引零售快照并读 catalog，`--runtime-check` 的结论全部来自 `asset` 的输出
（缺失/超时/非零/非 JSON 时明确标记 `unavailable`/`error`，不猜测）。

## 数据与许可

`data/` 全部是本地快照且被 `.gitignore` 忽略；零售 INI、VERA20K docs 快照不得入库或再分发。
ModEnc 正文是 **Public Domain，但必须署名**（`https://modenc.renegadeprojects.com`）：
`data/modenc/flags.json` 与 `fetch-report.md` 都带 `license`/`attribution`，引用时保留。
来源分级、许可证边界与刷新命令见 `README.md` 与 `docs/data-sources.md`。

## 自测

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\verify_data.py
```

退出 0 表示全部自动检查通过；具体 PASS 项与总数以脚本输出为准，
不在文档里手写固定文件/条目清单。改数据后重建目录：

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\build_field_catalog.py --selftest
python .dsh\skills\ra2-yr-vera20k-ini\scripts\build_field_catalog.py --references
```

## 组合新单位（隔离试验与门禁口径）

- **隔离试验的落点**：管线非目标禁止新增单位类型（`docs/philosophy.md:34`）而用户仍要新单位时，只做沙箱数据副本试验；**不得**为此给生成器加「默认关闭的开关」或任何生产代码入口——那仍是绕过设计。
- **普通双武器写 `Primary`/`Secondary`**（`data/retail/rulesmd.ini:7626` 的 `[HTK]`，`Secondary=FlakTrackAAGun`；单武器载体如 `[HTNK]` 只有 `Primary`）；`Weapon1/2` 属 `WeaponCount`/`IsGattling` 体系，不要为凑断言或凑键名混写。
- **断言与零售冲突先质疑断言**：门禁/断言与 `data/retail/` 事实不一致时上报，禁止为了让断言变绿而加非零售键。
- **门禁口径**：`validate.py unit --strict` 在未改动的零售快照上基线即 FAIL（warning 数非零）；新增单位用 `check_ini.py --profile rules` 与 `--profile art`（均 `--fail-on error`）+ `validate.py unit --fail-on error`，并以「与门禁输出的当前基线比，warning/info 数量不增加」判不回归；基线数量以当场输出为准，不写死。
- **Art 与 UI**：`Image=` 指向的 art 键必须在 artmd 存在（同名节或显式 alias）；`UIName=Name:<ID>` 还需 CSF 条目，缺 CSF 只算数据层完成。
- **射程与索敌**：复用长射程武器（如 `FlakWeapon` `Range=12`）要核对 `Sight`/`GuardRange`，否则射程用不满；这是静态推断，不得写成实机已验证。
- **汇报口径**：沙箱数据层产物只写「仅静态检查」，不写「游戏内可用/已验证」。
