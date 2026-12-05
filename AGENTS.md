# AGENTS.md — VERA20K-SuperAI

> 面向 AI 编程/任务代理：只写「代码里一眼看不出、猜错就出事」的约定。
> 设计细节按 §7 指针展开，不要凭印象改 AI 数据。最后更新：2026-12-01。

## 1. 项目概览

- **是什么**：VERA20K（YR 开源重制引擎）的观战混战模组。默认模组是 `mod/MassSkirmish`
  （Stage 1，纯净官方 INI 由脚本生成），配 `maps/` 下 10 张观战/混战图
  （9 张 `SuperAI-*.yrm` + `wls-150x500.fill.yrm`）。
  只追求「多 AI 交火热闹、胶着、有翻盘」的观感，不追求胜率或微操最优；理念见 `docs/philosophy.md`。
- **地图命名**：地图文件名与游戏内显示名都是 `Super AI …`，是历史命名，与旧的调参模组无依赖关系；
  例外是 `wls-150x500.fill.yrm`（保留原文件名与显示名）。
- **目录**（工作目录 = 仓库根）：
  - `mod/MassSkirmish/` —— 默认模组；其中的 `*.ini` 是生成物，不是手写源。
  - `mod/SuperAI/` —— 历史调参模组（另一条管线，本模组不依赖；改默认模组时不要动它）。
  - `maps/` —— 10 张 `.yrm`；`tools/` —— 生成器、验算器、构建/安装/检查、地图工具。
  - `docs/` —— 设计、阶梯、构建、安装、排障、交接；`.research_ra2_ai/` —— 调研与实现记录（只读参考）。
- **数据流（改 AI 必看）**：
  `tools/team_ladders.toml`（设计唯一源）→ `tools/mass_skirmish_aimd.py`（生成器）
  → `mod/MassSkirmish/aimd.ini`（产物）。「设计 ↔ 产物」由 `--aimd` 门禁逐队对上号。

## 2. 常用命令

PowerShell、仓库根执行。引擎与零售数据都不在本仓库：引擎见 [VERA20K](https://github.com/YuriPlanet/vera20k)，
零售数据取自原版 YR。下文占位符按本机路径替换：`<游戏目录>` = VERA20K 安装目录，`<YR 数据目录>` = 含 `rulesmd.ini` 的数据目录。
环境：Python 3.11+（验算器只用标准库），不需要虚拟环境。

- 依赖（只有重建地图才需要 `lzokay`）：`python -m pip install -r tools/requirements.txt`
- 构建默认模组：
  `python tools/build_mass_skirmish.py --rules-dir "<YR 数据目录>" --out mod/MassSkirmish --profile stage1`
- 设计门禁：`python tools/check_team_ladders.py --strict`
- 设计 vs 产物门禁：`python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict`
- 静态结构门禁（地图/INI/aimd）：`python tools/check_ini.py --fail-on error <目标>`（地图加 `--profile map`，aimd 加 `--profile aimd`）
- 生成阶梯表（贴进文档用）：`python tools/check_team_ladders.py --markdown`
- 安装前备份 → 安装：
  `Copy-Item -Recurse "<游戏目录>/Mods/MassSkirmish" "<游戏目录>/Mods/MassSkirmish.bak-<时间戳>"`
  `python tools/install.py --game-dir "<游戏目录>" --mod MassSkirmish --no-maps --enable`
- 装后无头检查（读的是**已安装副本**，必须装在前面）：
  `python tools/check.py --game-dir "<游戏目录>" --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm`
- 回滚：把备份目录覆盖回去 ——
  `Copy-Item -Recurse -Force "<游戏目录>/Mods/MassSkirmish.bak-<时间戳>/*" "<游戏目录>/Mods/MassSkirmish/"`
- 地图工具：`python tools/build_maps.py --help`、`python tools/build_maps.py info --src maps/SuperAI-Flat120.yrm`

## 3. 开发约定

- **产物不手改**：`mod/MassSkirmish/*.ini` 与已安装的 `Mods/MassSkirmish/*` 都是生成/安装结果；
  改 `tools/` 里的源再重建，不要直接编辑产物来「修一下」。
- **改 AI 数据只走两条源**：先改 `tools/team_ladders.toml`，**同一轮**改 `tools/mass_skirmish_aimd.py`；
  两者描述同一组档位，只改一边必然被 `--aimd` 门禁拦下。
- **文档表格不手抄**：`docs/ai-team-ladders.md` §2 由 `--markdown` 生成，改数据后重跑再贴。
- **脚本复用优先**：地面/职能队用既有 `ZAIATK-CY`、`ZAI-SIEGE-D`、`ZAI-FN-UNIT`、`ZAI-FN-GROUND`，
  不要新造近似脚本。
- **旧管线隔离**：`tools/build_mod.py` + `mod/SuperAI` 属历史调参模组；`ZAIATK01-G` 只在那条线上，
  本 mod 的通用地面脚本是 `ZAIATK-CY`。
- **注释写「为什么」**：写清引擎行为与取舍；不要写「把 X 改成 Y」这种和 diff 重复的空话。

## 4. 测试与验收（完成定义）

改 AI 或构建相关时，「做完」= 下面这条链按序全绿：

1. `python tools/check_team_ladders.py --strict` → `error 0`
2. 重建（构建断言必须全部通过，exit 0）
3. `python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict` → `error 0`
   （这是唯一能抓住「设计 vs 产物」错位的门禁）
4. 备份 → 安装 → `check.py --only-map …` → `all maps OK`
5. 静态结构门禁：`python tools/check_ini.py --fail-on error <目标>`（地图 `--profile map`，aimd `--profile aimd`）

- 新增/修改队伍：必须同时进 TOML 与生成器，并过 `--aimd`。
- **不许把「门禁绿」当「实机验证」**：120 AI 实机（出动率、停机位、帧率/CPU）与 Stage 2 观感都还没做，
  不要在文档或汇报里写成「已验证」。
- 改 README 里的地图数/校验数字前，先按 `maps/` 与 `build-report.txt` 核对：
  地图数以 `maps/*.yrm` 为准（当前 10 张），改计数前先核对。

## 5. 红线（Don'ts）

- 不手改生成物与已安装副本；**不为让门禁变绿去改设计迁就产物**——要么改生成器，要么改设计并写明理由。
- 不动单位 `stats` / `warhead` / `Ammo` / `AirportBound`、零售配对、未确认的 Normal/Easy。
- 不提交 `config.toml`、游戏安装目录、密钥或本机路径配置；`install.py` 只备份 `config.toml`，
  不备份 mod 目录，覆盖安装前自己先备份。
- 不 `git commit` / `push` / 对外发布，除非当轮明确要求。
- 不把旧调参模组的特性当成默认模组现状（README 已不含旧模组说明，不要写回去）。
- 不删 `CHANGELOG.md`、`.research_ra2_ai/` 等历史记录来「清理」。

### 引擎侧边界（以原版零售为基准）

- 本仓库是 mod（`mod/` + `tools/`）；VERA20K 引擎是独立开源项目，引擎改动不属于本仓库交付。
- 引擎侧**只修 Bug**（让行为回归原版零售，或修崩溃）与**观测/操作层便利**（观战视角、信息面板、快捷键），
  不得自创或擅改数值、机制、AI 规则、索敌与碰撞。
- 必须改底层机制才能达成目标时：**立即停止并上报冲突点**，不擅自魔改。

## 6. AI 队伍阶梯（提炼）

一句话：**把「这户有几座生产建筑」映射成「一次能拉出多大的队」**；建筑被打残自动降档，
AI 超建自动升档，正常座数区间内不出空档、也不会同一档命中两次（空指部例外）。

1. **预算先于出队**：停机位（空指部 4 个/座）与队伍槽位（`TotalAITeamCap=14,14,14`）是硬约束，
   先算「sum(队伍规模) ≤ 座数 × 容量」再谈兵种。
2. **并集 vs exclusive**：只有空指部可同档多队（3–4 座 = 4A + 8A）；战车工厂/兵营/基洛夫/幽浮/
   恐怖机器人/脑车同一座数只命中一档。
3. **一条触发器只有一个条件**：有界/不连续区间只能逐值写 `==`；`<=4` 会含 0 座
   （还没造空指部就组机场队 → 无停机位坠机）。
4. **`condition=1` 数「自己拥有的精确 type」**，不按族合并 → 每种建筑各写一套条件行。
5. **可达性要诚实**：`AIBuildCounts` 是规划目标不查现存，所以「5 座以上空指部」等档常态不可达，
   是「超建才生效」的自适应上限，不是死队。
6. **别混淆数字**：mask 的 `amount` 是档位号不是单位数；难度位是 `Easy,Normal,Hard`，
   而 `AIBuildCounts`/`TotalAITeamCap` 是 `Hard,Normal,Easy`。

展开（设计原则全文、引擎事实、P0 复盘、验收链、现状）见
[`docs/ai-team-ladders-maintenance.md`](docs/ai-team-ladders-maintenance.md)；档位表见
[`docs/ai-team-ladders.md`](docs/ai-team-ladders.md)。

## 7. 指针

| 场景 | 先读 |
| --- | --- |
| 改阶梯的设计/档位 | [`tools/team_ladders.toml`](tools/team_ladders.toml)、[`docs/ai-team-ladders.md`](docs/ai-team-ladders.md) |
| 改阶梯的纪律/陷阱/验收 | [`docs/ai-team-ladders-maintenance.md`](docs/ai-team-ladders-maintenance.md) |
| 构建 / 安装 / 排障 | [`docs/build.md`](docs/build.md)、[`docs/install.md`](docs/install.md)、[`docs/troubleshooting.md`](docs/troubleshooting.md) |
| 设计取舍与理念 | [`docs/philosophy.md`](docs/philosophy.md)、[`docs/mass-skirmish-design.md`](docs/mass-skirmish-design.md)、[`docs/ai-design.md`](docs/ai-design.md) |
| 当前状态与待办 | [`docs/handoff-team-reorg.md`](docs/handoff-team-reorg.md) |
| 地图地形能力（边缘格式化 / 放大图修复 / 崖坡移植；直绘崖与方形岛已搁置） | [`docs/handoff-terrain-2026-12-03.md`](docs/handoff-terrain-2026-12-03.md) |
| 地图格式 | [`docs/map-format.md`](docs/map-format.md) |
| 判断「这事能不能做」/ 不要许愿 | [`docs/skill-capability-boundaries.md`](docs/skill-capability-boundaries.md) |
| 历史证据 | [`CHANGELOG.md`](CHANGELOG.md)、`.research_ra2_ai/` |
| 查/改 YR 与 VERA20K INI | [`.dsh/skills/ra2-yr-vera20k-ini/SKILL.md`](.dsh/skills/ra2-yr-vera20k-ini/SKILL.md) |
