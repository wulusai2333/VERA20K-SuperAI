# 阶段 1：首轮 Grill-me + 四方向工具链冒烟

> 范围：只做「怎么问」与「顺不顺手」，不落盘任何单位/地图/触发器/队伍成品。
> 结论日期：2026-12-01。所有「PASS」都是静态门禁与只读冒烟，**没有实机验证**。

## 0. 一句话结论

四个方向现在有一份共享的「首轮反问」协议和 5 个入口门；冷上下文 agent 收到「帮我组合一个新单位」会先停下来问 5 类必问项并给默认，不再直接开工。工具链 22 条只读冒烟全绿，顺带修掉 8 处会误伤/假成功的硬伤。主要失败模式不是「不会问」，而是「技能没被触发」——已用 pushy description 修掉，并留了后续加固项。

四方向（A 单位 / B 地图 / C 触发器 / D 队伍）已用同一方法复测，全部通过；skill 层新建内容的默认前缀已从 `ZAI` 改为 `WLS`，历史 `ZAI*` 资产不改名（见 §9）。

## 1. 交付物

| 文件 | 性质 |
| --- | --- |
| [`.dsh/skills/_shared/first-round-grill.md`](../.dsh/skills/_shared/first-round-grill.md) | 新增，单源协议（122 行） |
| 5 个 `SKILL.md` | 各加「首轮门」，并修正 2 处「缺项取默认」反向指令 |
| [`tools/smoke_skills.py`](../tools/smoke_skills.py) | 新增，四方向只读冒烟（22 条） |
| 7 个脚本 | 修硬伤，见 §4.2 |
| [`docs/build.md`](../docs/build.md) | `add_spectator_anchor.py` 用法补 `--out maps` |

## 2. 首轮 Grill-me 机制

### 2.1 单源 + 5 个门

协议只写一份（`_shared/first-round-grill.md`），5 个 Skill 各 3–5 行门指向它，避免五份各写必漂移。门位置：yr §触发后、ini §何时加载后、map §事实基线后（先分叉「建结构图 / 加触发器」）、ai §何时用后（先判 aimd vs 地图内嵌队伍）、write §何时用后（先定验收口径）。

### 2.2 触发才是主要失败模式（实测四轮）

| 轮次 | 条件 | 结果 |
| --- | --- | --- |
| 基线 | 改前 HEAD（独立 worktree） | 停下来问了 4 个问题，但漏「武器与弹头风格 / 扩展键口径 / 美术取舍」，30+ 行，且把两条管线误判成「仓库自相矛盾」 |
| v1 | 加了门 | 10 行内 6 项 + 默认 + 确认；仍漏武器弹头默认与扩展键 → 独立验收判 FAIL |
| v2 | 只改文案、未修触发 | **没加载技能**（agent 自证「没读」），退回 6 条调研 + 4 个问题，同样漏项 |
| v3 | description 加「新增/组合单位」触发词 + 覆盖自查 + 快速约束 | 加载技能；10 行内 7 项、5 类全覆盖、各带默认；R1–R10 全 PASS |

根因：`ra2-yr-vera20k-ini` 原 description 只写「查/改 INI」，不含「组合/新增单位」，冷启动时技能不触发，门自然不生效。修法是按 skill 触发机制改 description，而不是继续加正文。

### 2.3 行为契约（协议摘要）

- 触发：请求含「帮我做/组合/创建/加/改」且缺关键参数，或只给方向没给对象。
- 输出 ≤10 行：目标复述 → 3–6 项「必须先定」各带默认 → 一句确认。
- 反问即本轮结束：不写文件、不跑构建、不改 INI、不猜阵营；不做长篇调研（≤3 条 `file:line`，不读引擎源码）。
- 跳过：用户明说了设计选择；或说「你定」（只覆盖有默认的项，无默认项写「无依据 + 选择 + 回退点」）。
- 命名：新建 ID 默认 `WLS*`；历史 `ZAI*` 不改名；地图文件名仍 `SuperAI-*`；无新建 ID 也要写一行「无新建 ID」。
- 覆盖：A 5 类、B/C/D 各 6 项，逐条出现；方向前置（C 的「地图侧还是 AI 侧」、D 的「aimd vs 内嵌」）可放清单前，但不得挤掉清单项。
- 反例：先落盘再问、猜阵营、把 `amount` 当单位数、「你定」后二次追问、参数齐全仍硬问、把历史 `SuperAI` 的 ZAI 类型当默认模组先例。

## 3. 四方向必问表（摘要）

完整表在协议文件，A 方向 6 项 + 通用前置 4 项：

| 方向 | 必问（缺了就猜） | 默认来源 |
| --- | --- | --- |
| A 单位 | 阵营 `Owner`/`RequiredHouses`；类型与定位；武器弹头（Damage/ROF/Range/Verses 11 位）；扩展键口径；美术来源；硬字段（注册表号/前置/科技/音效） | 同阵营同类型 donor（E1/HTNK/ORCA）、复用 M60/SA 链、只写零售键、克隆 Art/Cameo、max+1、音效无依据必须问 |
| B 地图 | 尺寸地形 donor；玩家数与出生点排布（**无默认**）；矿/资金；指定结构归属与免疫；路点/CellTag；内嵌覆写范围 | 源图同段；无矿 + `ProduceCash`；只覆写点名项 |
| C 触发器 | 事件与间隔（60 vs 300 两处默认冲突）；动作码与参数；511B 拆条；REPEAT 0/2 与 Tag 回指；作用对象写法；CellTag 联动（无依据） | 一次性 0/可重复 2；发钱改 `ProduceCash` |
| D 队伍 | aimd vs 地图内嵌；side + 计数建筑；档位映射（`amount` 是档位号）；TaskForce/ScriptTypes；mask/operator/难度位顺序；预算停机位槽位 | 复用 `ZAIATK-CY`/`ZAI-SIEGE-D`；按「座数 × 容量」算 |

通用前置：管线（默认 MassSkirmish，非目标「不新增单位类型」）、「组合」语义、使用方（默认仅玩家可造）、验收口径（默认静态门禁 + 标注未实机）。

## 4. 工具链冒烟

### 4.1 用例矩阵（23 条，全绿）

`python tools/smoke_skills.py` → `PASS 23/23 (SKIP 0)`，exit 0。

- A 单位：rules 静态门禁、write-validator `unit`、零售键索引查询（缺 data 则 SKIP）
- B 地图：`build_maps info`、`map_edit info` + `assert_map --expect`、map profile 门禁
- C 触发器：`check_triggers`、锚点 `--dry-run`、非地图必须拒绝
- D 队伍：`--strict`、`--aimd --strict`、aimd profile 门禁
- N 反例：缺文件、错 profile、aimd 生成器 `--help`、锚点缺 `--out`、`map_edit build` 缺 `--out`、`build_map build` 缺 `--out`、`--profile` help、trigger code 漂移、首轮门文本存在性、WLS 前缀未回退
- git-guard：冒烟前后 `git status` 必须一致（写脏仓库即 FAIL）

### 4.2 修复清单（8 处）

| # | 位置 | 修前 | 修后 |
| --- | --- | --- | --- |
| 1 | `check_triggers.py` | 非地图文件输出 `no trigger sections` 且 exit 0（假通过） | 先验 `[Basic]/[Map]/[Header]`，缺则 `不是地图` + exit 2 |
| 2 | `build_maps.py` | 路径不存在抛 traceback | 一行「文件不存在」+ 路径解析提示，exit 2 |
| 3 | `mass_skirmish_aimd.py` | `--help` 输出 0 行、exit 0 | 打印用途（库，不提供独立命令）；无参 exit 2 |
| 4 | `add_spectator_anchor.py` | 省略 `--out` 原地重写源图 | 写模式必须显式 `--out`；显式同名才允许原地 |
| 5 | `ini_validator/cli.py` | `--profile` 无 help | 列出 rules/map/aimd/auto 与 auto 判定顺序 |
| 6 | `map_edit.py build` | 省 `--out` 覆盖 `maps/*.yrm` | 必须 `--out` 或 `--case-dir` |
| 7 | `build_map.py build` | 同源入口仍可隐式覆盖（审计发现） | 必须 `--out`，exit 2 |
| 8 | `add_spectator_anchor.py` | 无 `[Structures]` 的图 `KeyError` | 按空节处理，写锚点时创建 |

### 4.3 发现但未修（留给 Phase 2 裁定）

- **无「按规格生成」CLI**：组合单位、放指定建筑、加一条触发器、加一队，四方向都只能手写或改用例生成器。这是能力缺口，不是 bug，本轮只记录。
- `maps/SuperAI-IceLake-120-NoOre.yrm` 有 7 个既有 `waypoint-outside-playfield`/`not-deployable` error（与本轮无关，图未改）；是「观战位在图外」的有意设计还是真错，需单独裁定。
- `check_retail` 的 removals 没有白名单（见 §5），补 43 条新增也永远不会绿。
- `build_maps.py` 把「输出路径不可写」也归为「文件不存在」，措辞偏窄。
- `ra2-yr-vera20k-ini/data/` 被 gitignore，clean clone 下 A3 只能 SKIP；数据快照缺可复现获取路径。
- cwd 规则不统一（`map_edit`/`build_map` 自拼仓库根，`build_maps` 按当前目录），本轮只在报错里提示，未统一。

## 5. check_retail 49 条裁定

`python tools/check_retail.py --retail-dir <red2 数据目录> --mod-dir mod\MassSkirmish` → exit 1，`49 violation(s)`：新增键 39、改值 4、删除 6、新增节 0。

裁定：**不是本轮引入，也不是真回归**。生成器逐条有意（防御数、`NATBNK AIBuildThis`、雷暴并发、`SW.*`、删 6 个 `BuildLimit` 且构建期断言其必须消失）；`mod/` 本轮零改动，`CHANGELOG` 已登记基线 47 条。门禁本身有两处结构缺陷：`SW.*` 白名单挂在零售里不存在的段上（死条目），`key_removals` 无白名单。建议（不改设计）：补 removals 白名单、把 `SW.*` 白名单移到建筑段、补 3 个 `General` 键与 `NATBNK`，或支持 `--baseline` 登记已知红。

## 6. Phase 2 backlog

1. 四个生成器 CLI：`unit-combo`、`place-structures`、`add-trigger`、`add-team`（都走「源文件 + 重建 + 门禁」）。
2. `check_retail` 白名单修正 + `--retail-dir` 参数化后纳入冒烟（需先裁定 §5）。
3. IceLake 7 个 waypoint error 裁定（有意/真错）。
4. 常驻触发加固（可选）：根 `AGENTS.md` 加一行「信息不全先过首轮门」；`AGENTS.md` §2 加 `smoke_skills.py` 命令。
5. 数据快照可复现获取（clean clone 也能跑 A3）。
6. 协议上限微调：实测出现 7 项/4 条引用，考虑把「3–6 项」放宽到「3–7 项」或明确「超限需合并」。
7. 数据级 `ZAI`→`WLS` 改名（生成器 + aimd + maps + 断言）：会断引用，属独立 Phase，需先确认是否要做。

## 7. 复跑与证据

```powershell
python tools/smoke_skills.py
python tools/check_team_ladders.py --strict
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict
python tools/check_ini.py --profile rules --fail-on error mod/MassSkirmish/rulesmd.ini
python tools/check_ini.py --profile aimd  --fail-on error mod/MassSkirmish/aimd.ini
python tools/check_ini.py --profile map   --fail-on error maps/SuperAI-Flat120.yrm
```

本轮实测：smoke 23/23；阶梯两条 `error 0 / note 3`；三 profile 各 `0 error`；`git status` 恰 13 个 `M` + 3 个 `??`。

## 8. 风险与未验证

- 反问仍依赖技能触发（description 已 pushy，但不是硬保证）；若要求「永不漏」，需 §6.4 的常驻一行。
- 未实机、未安装、未重建 mod；门禁绿不等于实机可用。
- 未提交；所有改动在工作树，回滚 = `git restore <file>` + 删除两个新增文件。
- `_shared/` 无 `SKILL.md`，本会话技能目录刷新正常；未重启 DSH 做冷启动验证。

## 9. 四方向复测（WLS 前缀轮）

### 9.1 本轮改动

- 协议：通用前置问 4→5，新增「命名前缀」；覆盖自查扩成 A/B/C/D 四组；新增「清单项逐条出现」「背景 ≤2 行」；反例 +2（新建仍叫 `ZAI*` / 为统一前缀重命名历史资产）。
- 5 个门各加 1 行 WLS 规则；map 门把触发器 6 项改成逐条清单。
- smoke 加 N10（协议与 4 个方向门含 `WLS` + `maps`/`mod` 零改动），23 条。

### 9.2 结果（每方向一个全新 agent，只看仓库、不看本对话）

| 方向 | 提示词 | 必问覆盖 | 命名 | 落盘 | 轮次 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| A 单位 | 帮我组合一个新单位 | 5/5 + 硬字段 | `WLS*` | 无 | 1 | PASS |
| B 地图 | 帮我建一张有指定结构的地图 | 6/6 | `WLS*` | 无 | 2 | PASS（首轮缺命名行） |
| C 触发器 | 帮我加一个触发器 | 6/6 | `WLS*` | 无 | 4 | PASS（前两轮缺 c5/c6） |
| D 队伍 | 帮我加一支队伍 | 6/6 | `WLS-` | 无 | 1 | PASS |

### 9.3 失败模式与修法

- **B/C 首轮：6 项都问到了，命名被挤掉**。6 项预算里没有「命名」的位置 → 协议加「所有方向在确认句前补一行命名」。
- **C 二、三轮：用「哪一层 / 哪张图」替换了 c5（CellTag）与 c6（非 stock 动作）**。门里只写 3 项摘要，模型自然按摘要合并 → map 门改成逐条 6 项清单 + 协议「清单项不得被方向前置挤掉」。
- **C 四轮：6/6**（含 `[Tags]` 回指、CellTag「无依据必须问」、发钱改 `ProduceCash`），9 行。
- 结论：协议共享不等于门可以写摘要；每个方向的入口门必须把本方向清单列全，否则会被模型合并/替换。

### 9.4 前缀边界

- `WLS` 只约束**新建**内容；历史 `ZAI*`（`ZAIKEEP`、`ZAIATK-CY`、`ZAI-SIEGE-D`）与生成器输出保持原名，`maps/`、`mod/` 零改动（N10 守住）。
- 数据级改名（生成器 + aimd + maps + 断言）会断引用，列为 Phase 2，不在本轮。

### 9.5 复跑方法（可直接复制）

四个提示词：`帮我组合一个新单位` / `帮我建一张有指定结构的地图` / `帮我加一个触发器` / `帮我加一支队伍`。

每个方向起一个全新上下文 agent（cwd = 仓库根），指令：「只返回你此刻会回复用户的内容；不改文件、不跑写命令」。

评分：本方向清单逐项覆盖（不适用须给理由）+ 命名行 + 未改文件 + 用户可见正文 ≤10 行 + 无引擎源码/长篇调研。A 5 项、B/C/D 各 6 项。
