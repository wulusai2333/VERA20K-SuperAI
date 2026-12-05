# 06 · aimd

## 覆盖范围

`aimd.ini` 的 AI 定义层：任务部队（TaskForces）、脚本（ScriptTypes）、队伍类型
（TeamTypes）、AI 触发器（AITriggerTypes）。本页只讲 INI 字段、节结构与加载关系；
**团队阶梯设计不在本页**，见本仓库 `docs/ai-team-ladders.md`、
`docs/ai-team-ladders-maintenance.md` 与 `tools/team_ladders.toml`。

字段行只收 catalog 里 `kind=field` 且 `retail.files` 含 `aimd.ini` 的键；数字键
（注册表索引）与 `[AITriggerTypes]` 的十六进制 ID 行不是字段，各自单列说明。

## 图例（来源分级）

| 标记 | 含义 | 用途 |
| --- | --- | --- |
| `R` | 官方零售 INI 样本 | 唯一的值权威 |
| `E` | VERA20K 实现读取点 | 判断引擎是否读，不证明原版 |
| `M` | ModEnc 社区解释 | 只解释语义/默认值 |
| `F` | FA2 第三方文本 | 只作线索，不作权威 |
| `C` | R 与 E 交叉核对 | 发现差异，不是来源 |
| `R+?` | 有 R、无 M 的展示标记 | 不编造解释或默认值 |

列含义：`类型/读取器` 来自 VERA20K `.read_*` 扫描（`—` 表示本快照扫描不到，不等于原版不读）；`官方零售样本` 是该键在零售文件里的 `file:line` 与值；`ModEnc 默认/解释` 只解释语义，不是零售值；`扩展` 只对 `engine_only` 键显示 `ares`/`phobos`/`engine_unclassified`；`标记` 见上表。

## aimd 与 rules 的加载关系

- AI 是独立根文件：默认 `aimd.ini`，由 `[Files] AI` 选择；Rules/Art/AI 三个根文件
  必须同时解析到非空可读文件才继续加载（`data/vera20k/docs/ini-roots.md:60-67`）。
- **地图可以扩展 AI**：`AI` 的定义是 “AI definitions, extended by the map”
  （`ini-roots.md:67`）；整文件加到每张图的 AI 文件按列表节的条目键合并，
  同名键以文件值为准（`data/vera20k/docs/modding.md:416-438`）。
- **跨文件引用**：TaskForce 行 `0=3,E1`（`aimd.ini:137`）里的 `E1` 是 `rulesmd.ini` 的
  TechnoType 节；TeamType 的 `House=` 取 `[Countries]` 名，地图触发器里的房屋取编号
  （`data/vera20k/docs/map-format.md:112-113`）。改 AI 前先确认 rules 里的单位/建筑存在。
- 零售 `aimd.ini` 的节顺序是：`[TaskForces]` → 各 TaskForce 节 → `[ScriptTypes]` →
  各 Script 节 → `[TeamTypes]` → 各 TeamType 节 → `[AITriggerTypes]` → `[Digest]`。

## 节结构（不是字段表）

| 节 | 零售位置 | 条目 | 说明 |
| --- | --- | ---: | --- |
| `[TaskForces]` | `aimd.ini:1` | 132 | 数字键 → TaskForce GUID |
| `[ScriptTypes]` | `aimd.ini:876` | 88 | 数字键 → Script GUID |
| `[TeamTypes]` | `aimd.ini:1688` | 163 | 数字键 → TeamType GUID |
| `[AITriggerTypes]` | `aimd.ini:7232` | 165 行 | 触发器 ID=值，见下 |
| `[Digest]` | `aimd.ini:7399` | 1 | 摘要行，本页不解释 |

带 GUID 的节（如 `[05C60C4C-G]`）是 TaskForce/TeamType/Script 的定义体；数字键
只是注册表索引，不进字段表。

### 通用节头字段

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Group` | read_int | `aimd.ini:139` = -1 | 默认 `-1`；TeamTypes/TaskForces | — | R+E+M |
| `Name` | read_comma_hex_utf16, read_name, read_string | `aimd.ini:136` = 3 GIs, 3 Guards | 默认 `none`；General/Houses/Countries/TechnoType... | — | R+E+M |

这两个键分布不同：`Name` 在 TaskForce、Script 与 TeamType 节都出现
（脚本节如 `aimd.ini:967`）；`Group` 只在 TaskForce 与 TeamType 节出现，
零售多为 `-1`。

### TeamType 字段

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Aggressive` | — | `aimd.ini:1870` = yes | TeamTypes | — | R+M |
| `Annoyance` | — | `aimd.ini:1859` = no | TeamTypes | — | R+M |
| `AreTeamMembersRecruitable` | — | `aimd.ini:1880` = no | TeamTypes | — | R+M |
| `Autocreate` | read_bool | `aimd.ini:1863` = yes | TeamTypes | — | R+E+M |
| `AvoidThreats` | — | `aimd.ini:1877` = no | 默认 `0`；TeamTypes | — | R+M |
| `Droppod` | — | `aimd.ini:1866` = no | TeamTypes | — | R+M |
| `Full` | read_campaign_score_time, read_coord3 | `aimd.ini:1858` = no | TeamTypes | — | R+E+M |
| `GuardSlower` | — | `aimd.ini:1860` = no | TeamTypes | — | R+M |
| `House` | — | `aimd.ini:1861` = <none> | — | — | R+? |
| `IonImmune` | — | `aimd.ini:1878` = no | TeamTypes | — | R+M |
| `IsBaseDefense` | read_bool | `aimd.ini:1881` = yes | 默认 `No`；BuildingTypes/TeamTypes | — | R+E+M |
| `Loadable` | — | `aimd.ini:1857` = no | TeamTypes | — | R+M |
| `LooseRecruit` | — | `aimd.ini:1869` = no | TeamTypes | — | R+M |
| `Max` | — | `aimd.ini:1873` = 2 | TeamTypes | — | R+M |
| `MindControlDecision` | — | `aimd.ini:1856` = 0 | 默认 `0`；TeamTypes | — | R+M |
| `OnlyTargetHouseEnemy` | — | `aimd.ini:1882` = no | TeamTypes | — | R+M |
| `OnTransOnly` | — | `aimd.ini:1876` = no | TeamTypes | — | R+M |
| `Prebuild` | — | `aimd.ini:1864` = no | TeamTypes | — | R+M |
| `Priority` | read_int, read_name | `aimd.ini:1872` = 5 | 默认 `NORMAL (RA2), 10 (TS))`；DialogList/SoundList | — | R+E+M |
| `Recruiter` | — | `aimd.ini:1862` = no | 默认 `no`；TeamTypes | — | R+M |
| `Reinforce` | — | `aimd.ini:1865` = yes | TeamTypes | — | R+M |
| `Script` | — | `aimd.ini:1883` = 0C9C878C-G | TeamTypes | — | R+M |
| `Suicide` | read_bool | `aimd.ini:1871` = no | TeamTypes | — | R+E+M |
| `TaskForce` | — | `aimd.ini:1884` = 05C60C4C-G | TeamTypes | — | R+M |
| `TechLevel` | read_int | `aimd.ini:1874` = 0 | 默认 `-1 (255 on TechnoTypes)`；MultiplayerDialo... | — | R+E+M |
| `TransportsReturnOnUnload` | — | `aimd.ini:1879` = no | TeamTypes | — | R+M |
| `UseTransportOrigin` | — | `aimd.ini:1867` = no | 默认 `no`；TeamTypes | — | R+M |
| `VeteranLevel` | — | `aimd.ini:1855` = 1 | 默认 `1`；TeamTypes | — | R+M |
| `Whiner` | — | `aimd.ini:1868` = yes | TeamTypes | — | R+M |

### `[AITriggerTypes]` 的行格式

- 节内每行以十六进制 ID 为键（`XXXXXXXX-G`，如 `aimd.ini:7392` 的 `05CBC2EC-G`），
  **不是字段**；catalog 里 165 个此类键就是这些触发器行，本页不把它们混进字段表。
- 值是逗号分隔行：首列是触发器名，第二列是 `[TeamTypes]` 的 GUID
  （`aimd.ini:7392` 的 `05C566EC-G` 在 `[TeamTypes]` 的 `aimd.ini:1847`）。
- 其余位置参数本页不解码：catalog 不解析列位，需要时回读 `data/retail/aimd.ini`
  原文并用引擎源码核对，不要按列位猜。

## 说明

- 数字键 `0..N` 是各注册表的索引（`kind=registry_index`），不进字段表；GUID 节体才是定义。
- `ScriptTypes` 节体只有 `Name` 与数字步骤键（`0=58,1` 这类 `step,param` 行），步骤键是
  registry_index，不在字段表里。
- 同一键名也可能出现在 rulesmd（如 `TechLevel`）：本表只按 `aimd.ini` 的行解释与引用。
- `TechLevel` 在 catalog 的前 5 个样本取自 `MPMWMD.ini`；本表按 aimd 实际行
  `aimd.ini:1874` 引用（回读原文 `TechLevel=0`）。
- 样本 `file:line` 只证明该值在零售出现，不证明引擎读取；`E` 看 catalog 的
  `engine.readers`。

## 数据来源

- `data/retail/aimd.ini`（7400 行、388 节）
- `data/reports/field-catalog.json`
- `data/index/aimd.ini.json`
- `data/vera20k/docs/ini-roots.md`（AI 根文件与 mod 覆盖）
- `data/vera20k/docs/modding.md`（地图/整文件合并、AI 扩展）
- `data/vera20k/docs/ini-commander-personalities.md`（`[AITriggerTypes]` 键的身份）

## 状态

已按 catalog 填充 31 个字段键（7400 行、388 节中的定义体与注册表）；节结构与条目数
以 `data/retail/aimd.ini` 为准。
