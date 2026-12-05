# 07 · VERA20K 差异

## 覆盖范围与读法

本页只答四类「零售没有或与零售不同」的问题：注册表数字键的**空号处理**、include/继承/
重复键的**覆盖顺序**、`engine_only` 扩展键的**统计与口径**、**VERA 自有扩展**（不是
Ares/Phobos，也不是原版）。字段级语义不在这里，查 `data/reports/field-catalog.json`、
`references/02-global-sections.md`。

两种证据路径：

- `src/...:line` —— VERA20K 引擎实现（本机检出 `<VERA20K-src>`），只证明 VERA
  怎么读，**不证明原版 gamemd**。
- `data/vera20k/docs/...:line` —— 引擎 docs 快照（本地只读副本），解释行为与前提。

图例（完整定义见 `data/reports/provenance-legend.md:5-24`）：

| 标记 | 来源 | 权威 | 本页用法 |
| --- | --- | --- | --- |
| `R` | 官方零售 INI（`data/retail/`，29 文件） | official_retail | 只引样本 `file:line` 证明「零售里有什么」 |
| `E` | VERA20K 实现（`src/rules/**` `.read_*` 调用点与源码） | engine_implementation | 证明引擎读取/行为，**不得冒充原版** |
| `M` | ModEnc `{{Flag}}` 社区文档 | community_modenc | 本页不靠 M 下结论 |
| `F` | FA2/第三方文本 | 无 | 不作证据 |
| `C` | R 与 E 交叉核对 | 过程 | 只用来发现差异 |

`engine_only` 的定义是「零售没有、VERA 读」，见 `provenance-legend.md:20`；本页所有
扩展键结论都在 E 层，不回写零售。

## 注册表空号

### 零售样本（R）

本表所列 `rulesmd.ini` 注册表的数字键**从 1 起且带空号**，不是「0 起连续」：

| 节 | 行范围 | 条目数 | 数字范围 | 空号 | 证据 |
| --- | --- | --- | --- | --- | --- |
| `[InfantryTypes]` | 998–1063 | 65 | 1–65 | 无 | `data/retail/rulesmd.ini:998-1063` |
| `[VehicleTypes]` | 1069–1153 | 80 | 1–84 | 29/31/71/72 | `data/retail/rulesmd.ini:1069-1153` |
| `[AircraftTypes]` | 1159–1171 | 12 | 1–12 | 无 | `data/retail/rulesmd.ini:1159-1171` |
| `[BuildingTypes]` | 1177–1593 | 403 | 1–406 | 253/273/304 | `data/retail/rulesmd.ini:1177-1593` |
| `[OverlayTypes]` | 1736–1989 | 250 | 1–253 | 40/41/183 | `data/retail/rulesmd.ini:1736-1989` |
| `[Animations]` | 1998–2783 | 611 | 1–1071 | 多处（共 460 个空号） | `data/retail/rulesmd.ini:1998-2783` |
| `[Warheads]` | 2876–2981 | 105 | 1–105 | 无 | `data/retail/rulesmd.ini:2876-2981` |

所以：**零售编号带空号是常态**（`[Animations]` 611 个条目就有 460 个空号）；写 INI
时不要假设「0 起连续」或「缺号即止」。

### VERA20K 是否在首个缺号处停止（E）

**结论：不停。** VERA 的显式注册表加载遍历该节的**全部键**，按文件存储顺序（首次插入
顺序）取值；数字键名只作为键存在，不参与遍历控制、不参与索引；空号既不截断读取，也不
预留槽位。类型索引是「已出现条目的分配顺序」，处理后的投影 INI 再把注册表重写成
`0..N-1` 连续编号。

| 事实 | 证据 |
| --- | --- |
| 15 个显式注册表节由 `EXPLICIT_RULE_TYPE_FAMILIES` 固定列出（含 `InfantryTypes`/`VehicleTypes`/`AircraftTypes`/`BuildingTypes`） | `src/rules/native_processing/processed_type.rs:69-85` |
| 每个注册表都走 `allocate_explicit_family` | `src/rules/native_processing/pass_processor.rs:319-325` |
| `allocate_explicit_family` 的循环是 `for key in section.keys()`：读每个键的值，非空即分配；没有「读到缺号就 break」的计数逻辑 | `src/rules/native_processing/pass_processor.rs:522-538` |
| `keys()` 返回 `key_order`，即文件首次插入顺序，不是数字排序 | `src/rules/ini_parser.rs:388-390` |
| 回归测试：键 `36,1,40,2,5` 得到 5 个值，顺序照文件，无截断 | `src/rules/ini_parser_tests.rs:348-355` |
| 官方注释明确「RA2/YR 可跳号；内部 id 跟随有序列表，不为缺失的原始键留洞」 | `src/rules/overlay_types.rs:292-297` |
| 投影读取按 `registry_ids()` 顺序、过滤空值、大小写去重（保留首个拼写） | `src/rules/ruleset/loading.rs:2109-2144` |
| 处理后的投影把每个注册表重写为 `0..N-1` 连续键 | `src/rules/native_processing/pass_processor.rs:1195-1203` |

直接推论：

- 空号**不影响** VERA 读取：后面的条目照常读到（与零售 `[VehicleTypes]` 的空号、
  `[Animations]` 的大量空号相容）。
- 键号**不决定** VERA 的类型索引；索引由分配顺序决定。空号也不占位。
- 因此「0 起连续 / 断号截断」都不能当通则；新增条目沿用「现有最大编号 +1」只是
  **人类可读的约定**，不是引擎要求，也不是安全边界。
- 扫描 `src/rules/**` 未发现「按 0..N 逐号读取、遇缺号停止」的注册表路径；这是
  「未发现」，不是形式化反证。

### 未验证（原版侧）

- 原版 gamemd 读数字键时是否按 `0..N` 顺序、是否在首个缺号停读、类型索引是否等于
  键号 —— **未验证**。本轮只有 VERA 源码/测试与零售样本，没有原版二进制或行为测试。
- 零售编号是否就是原版的 type index —— **未验证**。不要用「零售空号」推断原版内部
  索引，也不要反过来用 VERA 的分配顺序推断零售。

## include 与覆盖顺序

### 指令与方言（扩展语法，不是原版 YR 语法）

| 指令/语法 | 何时生效 | 证据 |
| --- | --- | --- |
| Ares `[#include]` | 「Ares 方式」读取的游戏（含 `ares.mix`） | `data/vera20k/docs/ini-directives.md:3-10`；`src/rules/ini_directives.rs:50,97-102,637-687` |
| Phobos `[$Include]` | `--features phobos` 构建 | `data/vera20k/docs/ini-directives.md:3-10`；`src/rules/ini_directives.rs:51,99-100,443-466` |
| `$Inherits=A,B` | VERA 适配（ra2-mono 移植策略） | `data/vera20k/docs/ini-directives.md:12-14,66-68` |
| Ares `[Child]:[Base]` | Ares 方式读取 | `data/vera20k/docs/ares-ini-syntax.md:37-47`；`src/rules/ini_ares_syntax.rs:21-42` |
| `+` 键 → `var_<n>` | Ares 方式读取 | `data/vera20k/docs/ares-ini-syntax.md:32-36`；`src/rules/ini_ares_syntax.rs:17-20` |

方言选择：文档同时含 `[$Include]` 且 Phobos 能力可用时，`$Include` 接管并使
`[#include]` 失效（Phobos `-Include` 语义）——
`src/rules/ini_directives.rs:356-366`、`data/vera20k/docs/ini-directives.md:28-33`。
每个文件每次根加载只读一次；缺文件 Ares 跳过、Phobos 视为致命——
`src/rules/ini_directives.rs:527-592`、`data/vera20k/docs/ini-directives.md:45-49`。

### 读取与覆盖顺序

- **当前文档先读，被包含文件后读；后代覆盖祖先，后读项覆盖先读项**（零售
  `[E1] Strength=200` + include `Strength=300` → `300`）：
  `data/vera20k/docs/ini-directives.md:38-44`、`src/rules/ini_directives.rs:478-507`、
  `data/vera20k/docs/ares-ini-syntax.md:22-30`。
- 列表按**存储顺序**读取；数字键只为唯一命名，不重排（`10=late.ini` 先于
  `2=early.ini`）——`data/vera20k/docs/ini-directives.md:34-37`、
  `src/rules/ini_directives_tests.rs:88-114`。
- Ares 嵌套 `[#include]` 共享 root 的一条列表，父级剩余项先于子级新增项读取——
  `data/vera20k/docs/ini-directives.md:54-61`、`src/rules/ini_directives.rs:615-687`。
- `$Inherits` 在 include 全部展开后执行，只复制子节**缺失**的键：子节自己的值优先，
  其次第一个提供该键的父节；父节名大小写敏感；指令键不继承——
  `data/vera20k/docs/ini-directives.md:66-68`、`src/rules/ini_directives.rs:689-761`。
- Ares `[Child]:[Base]` 的 base 必须已加载（同文件更早、包含文件或更早的 include）；
  缺失/后定义的 base 记警告且不复制；在 include 文件里子节自己的键覆盖复制值；在
  主 rules 文件里会形成两个同名节、读者看到哪一个由 CRC 索引决定（Ares bug 895552）；
  map 不能继承 rules 节——`data/vera20k/docs/ares-ini-syntax.md:37-47`、
  `src/rules/ini_ares_syntax.rs:21-42,232-248,278-300`。

### 重复键：后写胜只在 Ares 语法下无条件成立

- **Ares 语法**：后出现的同名键删除旧条目、值胜出并排到最后——
  `data/vera20k/docs/ares-ini-syntax.md:48-50`、`src/rules/ini_ares_syntax.rs:32-35,179-191`。
- **非 Ares（原生解析）**：节内重复键把首个值放进 `entries`，后续重复保留为
  physical 条目；fresh load 的查找走原生排序 CRC 索引——
  `src/rules/ini_parser.rs:73-92,180-190,292-321`。文档口径是「首个胜」
  （`data/vera20k/docs/ares-ini-syntax.md:48-50`），但同 CRC 条目由排序决定、
  未逐例验证（见「未验证」）。
- **跨层覆盖（root → mod → map，或后读文件）**：后写胜——
  `src/rules/ini_parser.rs:192-210`、`data/vera20k/docs/ini-directives.md:38-44`。

与 `references/01-syntax-and-load-order.md` 的关系：01 已写文档层的 include/继承
事实；本页补源码级引用，并把「重复键后写胜」限定到 Ares 语法与跨层覆盖，避免当成
原生单文件通则。

## 扩展键：`engine_only` 965 条

catalog 的 `summary`（`data/reports/field-catalog.json`）给出：4348 条中
`engine_only=965`，按 `extension` 分为 **ares 425 / phobos 92 /
engine_unclassified 448**（425+92+448=965）。

分类口径是**读者函数名前缀**，不是语义归属：只对 `status=engine_only` 的键，任一
reader 名以 `read_ares_` 开头 → `ares`；否则任一以 `read_phobos_` 开头 → `phobos`；
否则 `engine_unclassified`（ares 优先于 phobos；零售键恒为 `null`）——
`scripts/build_field_catalog.py:236-250`，`scripts/verify_data.py:922-935` 用同一
规则复核。

| 组 | 条数 | 含 `.` 的键 | 典型 reader | 含义 |
| --- | --- | --- | --- | --- |
| `ares` | 425 | 293 | `read_ares_bool`/`read_ares_int` 等 | 任一读者是 `read_ares_*`，按口径归 Ares（ares 优先于 phobos） |
| `phobos` | 92 | 70 | `read_phobos_*` 等 | 无 `read_ares_*`、有 `read_phobos_*`：Phobos 扩展键 |
| `engine_unclassified` | 448 | 153 | 通用 `read_bool`/`read_int`/`read_name`/`read_list` | **口径无法仅凭读者名归属**：既含 Ares/Phobos 键经通用 reader 的，也含 VERA 自有键 |

关键提醒：

- 三组都是 `engine_only`，**都不是零售**；写进 mod 必须标注「非原版」，并按扩展
  所需构建/开关（Ares 方式、`--features phobos`）验证。见
  `data/reports/provenance-legend.md:20-22,28`。
- `engine_unclassified` **不等于**「VERA 自有扩展」。例：`AllowParallelAIQueues`
  文档属 Phobos（`data/vera20k/docs/phobos-parallel-ai-queues.md:1-20`），但 VERA
  用通用 `read_bool` 读（`src/rules/phobos_parallel_ai_queues.rs:60`），于是落在
  unclassified；`AbsorbOverDamage` 同理（`src/rules/phobos_shields.rs:482`）。
- 机器可读镜像与复算见 `data/reports/vera-delta.json`；复算一条命令：
  `python -c "import json;print(json.load(open(r'.dsh/skills/ra2-yr-vera20k-ini/data/reports/field-catalog.json',encoding='utf-8'))['summary']['extension'])"`。

## VERA 自有扩展

以下都**不是** Ares/Phobos，也**不是**零售；按证据只列 VERA 明确认领的项。

| # | 名称 | 作用/位置 | 证据 |
| --- | --- | --- | --- |
| 1 | `[General] AIMassTeamPhase=` | rulesmd（mod 或地图）：团队检查相位取 `175*(HouseIndex%8)`，默认 `no` | `data/vera20k/docs/ai-mass-team-phase.md:1-9,46-58`；`src/rules/ruleset/general.rs:2577-2580` |
| 2 | `[General] AINearestEnemy=` | rulesmd：电脑选最近的敌方基地，默认 `no` | `data/vera20k/docs/ai-nearest-enemy.md:1-9`；`src/rules/ruleset/general.rs:2573-2576` |
| 3 | `[JumpjetControls] SmoothFacing=` | rulesmd：Jumpjet 起降转向平滑，默认 `no` | `data/vera20k/docs/jumpjet-smooth-facing.md:1-8`；`src/rules/ruleset/general.rs:2564-2567` |
| 4 | `[JumpjetControls] LandNearby=` | rulesmd：被占停机位时在 0–8 格内找最近空地，默认 `0` | `data/vera20k/docs/jumpjet-land-nearby.md:1-8`；`src/rules/ruleset/general.rs:2568-2572` |
| 5 | `[General] NPatch=` | rulesmd：显式 NPatch 总开关（`yes` 打开全部 NPatch 路径并启用 NPExt 修复链；`no`/缺失按 per-key 检测） | `data/vera20k/docs/npatch.md:5-26`；`src/rules/ruleset/general.rs:18,2581-2584` |
| 6 | artmd `Picture=` / `Model=` | VERA-only 实验性图片/模型美术，替换 SHP/VXL+HVA；零售不声明 | `data/vera20k/docs/picture-model-art.md:1-5,26-31`；`src/rules/art_data.rs:127,157` |
| 7 | `[VERA]` 节 | **VERA.INI**（选项/热键配置），不是 rulesmd；键如 `HdArt`/`HealthBars`/`Ares`/`NPatch` | `data/vera20k/docs/modding.md:82-84`；`data/vera20k/docs/health-bars.md:3,9-10`；`data/vera20k/docs/ares.md:41`；`data/vera20k/docs/menu-reference.md:115-120` |
| 8 | `config.toml` | 宿主配置：`[paths]`/`[ini]`/`[graphics]`/`[gameplay]`（含 `translucent_fog`、`high_terrain_building_lift`） | `data/vera20k/docs/ini-roots.md:144-168`；`data/vera20k/docs/verax.md:53-62` |
| 9 | `mod.ini` / `veraui.ini` | VERA 模组清单（`[Mod]`/`[Files]`/`[Archives]`/`[Extensions]`）与模组 UI 布局 | `data/vera20k/docs/ini-roots.md:36-56,63-76,111-138`；`data/vera20k/docs/modding.md:175,311` |
| 10 | VeraX 命名空间 | 第一方扩展：`--features verax`，目前只编译 Skirmish 地图热重载；AutoLoad 已移出成默认功能 | `data/vera20k/docs/verax.md:1-14,31-42,70-80` |
| 11 | `VERARULES.INI` | 已退役：不再读个人规则文件，改用 mod 的 rulesmd | `data/vera20k/docs/personal-rules.md:1-9` |
| 12 | include 安全上限 | VERA 适配：深度默认 64、引用数 1024、展开文本预算（原生无这些限制）；`$Inherits` 策略同样不是原生声明 | `data/vera20k/docs/ini-directives.md:74-84`；`src/rules/ini_directives.rs:38-45,56-68,104-112` |
| 13 | RMG seed `UrbanAreas=` / `VeraUrban=` | VERA 写入 seed 的键（`UrbanAreas=` 保住网络双方同图），`VeraUrban=` 是 VERA 自有城镇扩展 | `data/vera20k/docs/ares-rmg.md:85-93` |

注意 7 和 8 的边界：`[VERA]`、`config.toml`、`mod.ini` 是**客户端/装载层**配置，
不是 rulesmd/artmd 字段；不要把它们混进零售 INI 的键表。

## 未验证 / 残余

1. **原版注册表语义**：gamemd 是否按 `0..N` 逐号读、首个缺号是否停读、类型索引是否
   等于键号 —— 未验证（只有 VERA 源码/测试与零售样本）。
2. **非 Ares 重复键的胜者**：文档写首个胜，但 fresh load 走原生排序 CRC 索引，
   同一 CRC 的多个物理条目由排序决定命中谁 —— 未逐例验证；不要把「后写胜」当原生
   单文件通则。
3. **`engine_unclassified` 448 条的逐键归属**：分类只按 reader 前缀；要断言某键是
   Ares、Phobos 还是 VERA 自有，必须逐键回查实现文件与 docs（本页只抽查了
   `AllowParallelAIQueues`、`AbsorbOverDamage`）。
4. **`[VERA]` 键的全集与默认值**：VERA.INI 不在 `data/retail/`，本 skill 未固化
   该节键表；本页只引 docs 示例，不声称完整。
5. **运行前提**：`[#include]` 需要「Ares 方式」读取、`[$Include]` 需要 phobos 构建；
   本轮未做实机/运行验证，只有源码与文档。
6. **`[WeaponTypes]` 零售存在性**：零售 `rulesmd.ini` 快照中没有 `[WeaponTypes]` 节
   （只有 `[Warheads]`，`data/retail/rulesmd.ini:2876-2981`）；VERA 只在 Ares 读取路径
   显式走 `WeaponTypes`（`src/rules/native_processing/pass_processor.rs:342-345`）。
   原版如何为武器分配索引、新武器是否必须登记，**未验证**；不要照抄「必须进
   `[WeaponTypes]`」当零售通则。
7. **`references/01` 的「后出现覆盖先出现」措辞**：该说法只在 Ares 语法/跨层覆盖成立；
   原生单文件是首个胜（见上）。本轮写范围仅 07/SKILL/plan，01 的这句留待后续校正，
   不要当作已核实通则引用。

## 数据来源与复算

- `data/retail/`（29 个零售 INI 快照）——R 样本。
- `<VERA20K-src>\src\rules\**`、`src/rules/native_processing/**`——E 事实。
- `data/vera20k/docs/`——引擎文档快照（`ini-directives.md`、`ares-ini-syntax.md`、
  `ini-roots.md`、`ai-mass-team-phase.md`、`ai-nearest-enemy.md`、`jumpjet-*.md`、
  `npatch.md`、`verax.md`、`personal-rules.md`、`modding.md`、`picture-model-art.md`、
  `ares-rmg.md`）。
- `data/reports/field-catalog.json`——扩展键计数与 readers；本页统计的机器可读镜像
  是 `data/reports/vera-delta.json`（派生数据，gitignore，不入库）。

复算：

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\verify_data.py   # 16/16
python -c "import json;d=json.load(open(r'.dsh/skills/ra2-yr-vera20k-ini/data/reports/field-catalog.json',encoding='utf-8'));print(d['summary']['status'],d['summary']['extension'])"
```

状态：2D 已按引擎源码/文档证据填充；原版侧语义仍标未验证，见上。
