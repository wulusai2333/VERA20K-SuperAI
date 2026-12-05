# 01 · 语法与加载顺序

## 覆盖范围

INI 文本层（节/键/值、注释、大小写、重复节与重复键、空值）与文件层（根文件选择、
profile、mod 覆盖、include 与继承）。不解释具体字段；字段查
`data/reports/field-catalog.json` 或 `references/02-global-sections.md`。

## 加载顺序

VERA20K 每个 INI 家族只取一个根文件；根文件由 profile（默认 `yr`）或所选 mod 的
`mod.ini [Files]` 决定。默认根：

| 家族 | 默认文件 | 读取方式 |
| --- | --- | --- |
| Rules | `rulesmd.ini` | 有序场景 Rules 加载（地图可再叠加） |
| Art | `artmd.ini` | 固定 Art 定义 |
| AI | `aimd.ini` | AI 定义，地图可扩展 |
| Sound | `soundmd.ini` | 不叠加的 sound 定义 |
| Eva | `evamd.ini` | 不叠加的 EVA 定义 |
| Theater | `<suffix>md.ini`（`TheaterSuffix` 默认 `md`） | 各剧场控制 INI |
| Theme | `thememd.ini` | 主题目录 |
| Battle / Mission / MapSelect / Modes | `BATTLEMD.INI` / `MISSIONMD.INI` / `MAPSELMD.INI` / `MPModesMD.ini` | 战役、任务、选图、模式名册 |
| MapCatalog | `missionsmd.pkt` | 初始多人地图目录 |

- 名字只能是纯 basename，不能带目录或通配符；`MapCatalog` 必须 `.pkt`，其余必须 `.ini`。
- `Rules`、`Art`、`AI` 三者必须都解析到非空可读文件才继续加载；其余可选。
- `config.toml [ini] profile = "yr"` 用默认三件套；`custom` 必须同时给 Rules/Art/AI；
  `auto` 只校验默认三件套，不发现 mod。
- 所选 mod 的 `mod.ini [Files]` 覆盖默认名；未写的条目仍用默认名。mod 文件夹里与游戏
  同名的文件（如 `rulesmd.ini`）会替换游戏副本，且必须直接放在 mod 根目录。
- 地图自带的规则**压过** mod 的规则（`modding.md` 的 “a map's own rules win over the
  mod's”）；但“加进每张图”的辅助 INI 合并到地图时，文件值压过地图值、后读文件压过先读
  文件（同一文档 §Add to every map）。这是不同层，不要混用。

事实来源（相对 skill 根）：

- `data/vera20k/docs/ini-roots.md`：`[Files]` / `[Archives]` 表、profile 校验、mod 文件替换。
- `data/vera20k/docs/modding.md`：mod 文件夹替换、地图与文件覆盖、Ares 开关。

## include 与继承（扩展语法，不是原版 YR 语法）

- Ares `[#include]` 在“Ares 方式”读取时生效；Phobos `[$Include]` 在 `--features phobos`
  构建中生效。两者都是扩展指令，普通 build 当作未使用内容。
- include 列表按**存储顺序**读取；数字键只为唯一命名，不重排。当前文档先读，随后读
  被包含文件；后代覆盖祖先，后读项覆盖先读项（零售 `Strength=200` + include
  `Strength=300` → `300`）。
- 每个文件每次根加载只读一次；Ares 跳过重复名（大小写不敏感），缺失文件跳过；
  Phobos 缺失 `$Include` 是致命错误。Ares 的嵌套 include 共享一个列表，父级剩余项先读。
- `$Inherits=A,B` 在 include 全部展开后执行，只复制子节**缺失**的键：子节自己的值优先，
  其次第一个提供该键的父节；父节名大小写敏感；指令键不继承。
- 缺文件/坏引用/环/深度超限产生结构化诊断；默认警告并跳过，独立引用继续。VERA20K
  默认深度上限 64 条引用边（原版无此限制），并有 include 引用数与展开文本预算上限。

事实来源：`data/vera20k/docs/ini-directives.md`。

## 文本层与覆盖

- 节/键大小写：VERA20K 原生词法保留精确节/键大小写；INI 键查找按大小写不敏感处理，
  但写回时不要依赖“引擎会帮我改回”。本 skill 的索引按 `key_lower` 归并，展示名取首次
  出现拼写（零售有 6 组键存在大小写变体）。
- 重复节、重复键、空值、行内 `;` 注释、BOM/CRLF、非 ASCII 都按原字节保留在
  `data/index/` 中；索引不合并、不丢行。**重复键胜出规则分路径**：非 Ares 原生解析
  初始加载 **首个胜出**（`src/rules/ini_parser.rs:73`）；Ares 语法
  （`INIClass_Parse_Override`）与跨层覆盖才是后写胜（`src/rules/ini_parser_tests.rs:75`
  注、`data/vera20k/docs/ini-directives.md`）。不要笼统写“后出现覆盖先出现”。
- 不含指令的文件保持原生解析表示与重复节行为；include/继承只在扩展读取路径合并。
- 空节与空值在原生词法下可能被省略；不要用“空值键”去覆盖另一个已解析节。

## 图例（来源分级）

| 标记 | 含义 | 用途 |
| --- | --- | --- |
| `R` | 官方零售 INI 样本 | 唯一的值权威 |
| `E` | VERA20K 实现读取点 | 判断引擎是否读，不证明原版 |
| `M` | ModEnc 社区解释 | 只解释语义/默认值 |
| `F` | FA2 第三方文本 | 只作线索，不作权威 |
| `C` | R 与 E 交叉核对 | 发现差异，不是来源 |
| `R+?` | 有 R、无 M 的展示标记 | 不编造解释或默认值 |

`data/reports/provenance-legend.md` 是完整定义与权威顺序；改值只信 `R`，
`engine_only` 不得冒充原版，`M` 的 `default` 不得写进零售。

## 怎么用 catalog

```powershell
# 单键全貌（status/markers/retail 样本/engine readers/ModEnc）
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key Verses
# 机器可读目录（4348 条，按 key_lower 排序，无时间戳）
python -c "import json;d=json.load(open(r'.dsh/skills/ra2-yr-vera20k-ini/data/reports/field-catalog.json',encoding='utf-8'));print(d['summary'])"
```

字段含义：

- `status`：`retail_and_engine` / `retail_only` / `engine_only` / `modenc_only` / `unknown`。
- `kind`：`field` 或 `registry_index`（纯数字键；字段表不混入）。
- `retail`：`present`、`occurrences`、`files`、`sections`、`samples`（≤5，含 `file:line:value`）。
- `engine`：`read`、`extension`（仅 `engine_only` 非 null：`ares` / `phobos` /
  `engine_unclassified`；retail 键为 `null`）、`readers[]`（`reader/file/line`）。
- `modenc`：`documented`、`title`、`pageid`、`url`、`files`、`types`、`default`、
  `default_raw`、`values`、`values_raw`、`ra2`、`yr`、`ares`；`default`/`values` 已去
  wikitext（`default` 截断 120 字符），`*_raw` 保留原始参数。
- `sources[]`：`kind/authority/ref`；零售 ref 是 `data/retail/<file>:<line>`，引擎 ref 是
  `<src/rules file>:<line>`，ModEnc ref 是页面 URL。
- `value_authority` / `explanation_authority` / `markers`：分别回答“值信谁”“解释信谁”“有哪些来源”。

改 INI 的顺序：先用 catalog 找键并确认 `R` 样本 → 用 `E` 判断 VERA20K 是否读取 →
`M` 只补语义 → 回到 `data/retail/` 原文核对再改。

## 数据来源

- `data/retail/`（29 个权威零售 INI 快照）
- `data/index/`（无损行级索引：节名、行号、原始大小写、值、注释）
- `data/vera20k/supported-keys-raw.json`（`.read_*` 字面量键扫描）
- `data/modenc/flags.json`（`{{Flag}}` 解析结果；正文 Public Domain，须署名）
- `data/fa2/`（第三方文本，本 skill 不解析）
- `tools/check_ini.py`（本仓库共享静态门禁；本 skill 不复用其解析逻辑）

## 状态

已按 VERA20K docs 快照与零售索引填充；include/继承的源码级残余行为以
`data/vera20k/docs/ini-directives.md` 为准，本页不复制其全文。
