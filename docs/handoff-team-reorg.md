# 交接：AI 队伍按建筑数量分档（已落地）

> 截至 2026-11-29（Asia/Shanghai）。
> 本文是下一会话的入口；只记录状态、决策、顺序和坑。
> 2026-12-01 状态更新：HEAD eefdfc1，99 个提交；工作树有未提交的清理与门禁归一改动（未 commit）；4 个写侧 Skill 已建。本文以下内容为 2026-11-28 的历史记录。

---

## 1. 30 秒入口

按顺序读：

1. 本文。
2. [`docs/ai-team-ladders.md`](ai-team-ladders.md) —— 六段阶梯表（空指部/战车工厂/兵营/基洛夫/幽浮/职能队）、触发条件速查、P0 记录。
3. [`tools/team_ladders.toml`](../tools/team_ladders.toml) —— 设计单一数据源（40 队，每队带 `team_id`）。
4. [`tools/check_team_ladders.py`](../tools/check_team_ladders.py) —— 验算器；`--aimd` 是「设计 vs 产物」门禁。
5. 实现：[`tools/mass_skirmish_aimd.py`](../tools/mass_skirmish_aimd.py)、[`tools/build_mass_skirmish.py`](../tools/build_mass_skirmish.py)。
6. 深背景：[`.research_ra2_ai/2026-11-28-review-ai-siege-and-wasm.md`](../.research_ra2_ai/2026-11-28-review-ai-siege-and-wasm.md)（§3.16 是本轮实现记录）。

一句话：**阶梯已经落地并安装、门禁全绿；本轮已把 Hard 空指部从 3 座抬到 7 座（韩国另有 `ZAIKRAIRC` 克隆 3 座 = 10 座）；下一步是 120 AI 实机验收（出动率、停机位、帧率/CPU）。**

---

## 2. 当前状态（可核对）

### 工作树

- `M`：
  - `mod/MassSkirmish/aimd.ini`
  - `mod/MassSkirmish/build-report.txt`
  - `mod/MassSkirmish/rulesmd.ini`
  - `tools/build_mass_skirmish.py`
  - `tools/mass_skirmish_aimd.py`
- `??`（未跟踪的新资产）：
  - `docs/handoff-team-reorg.md`（本文）
  - `docs/ai-team-ladders.md`
  - `tools/check_team_ladders.py`
  - `tools/team_ladders.toml`
- **历史状态（2026-11-28）：当时未 commit / 未 push；现状见文首状态更新。**

### 当前构建

- `TF=176 / Team=208 / Script=103 / Trigger=246`（本轮只动 rulesmd 的建筑/计数与 `Dock`，aimd 触发器结构不变）
- `build-report.txt`：
  - `pruned={'teams':9,'triggers':6,'taskforces':4,'team2_cleared':26}`
  - `reclaimed={'reclaimed_existing':7,'reclaimed_new':6}`
  - `total_ai_team_cap='16,16,16'`、`aibuildcount_triples={'GAAIRC': (7, 2, 2), 'AMRADR': (7, 2, 2)}`、`aibuildcounts` 里 `GAAIRC`/`AMRADR` 均为 7
  - `airfield_plan={'GAAIRC': (7, 2, 2), 'AMRADR': (7, 2, 2), 'ZAIKRAIRC': (3, 1, 1)}`
  - `air_ladder`：1–2 座 4 架 / 3–4 座 12 架 / 5–6 座 20 架 / 7–9 座 28 架 / 10 座 40 架 / 11–12 座 28 架
- 已安装到 `<游戏目录>\Mods\MassSkirmish`；安装后 `check.py` 在 IceLake 120 图 `all maps OK`（120 起手位）。
- 回滚备份：
  - `MassSkirmish.bak-20261128-1722`（本轮安装前：加 Kirov/幽浮 2 队 + 机器人/脑车队）
  - `MassSkirmish.bak-20261128-1602`（阶梯第一版安装前）
  - `MassSkirmish.bak-20261128-0415`（清理前）
  - `MassSkirmish.bak-20261128-0240`（空中第一步前）

### 门禁（三条，全绿）

```text
python tools/check_team_ladders.py --strict                          -> error 0 / warn 0 / note 3, exit 0
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict -> error 0 / warn 0 / note 3, exit 0
python tools/build_mass_skirmish.py ... --out mod/MassSkirmish        -> exit 0（全部断言通过）
```

---

## 3. 已锁定决策

- **只做 Hard**；Normal/Easy 只在无停机位风险的队上跟随（4A 仍 `111`，Kirov/幽浮 `111`；8A/12A/20 是 `001`）。
- 队伍槽目标 **`TotalAITeamCap=16,16,16`**（已写入 rules，引擎顺序 Hard,Normal,Easy；2026-11-29 由 14 提到 16，给武直三档与间谍队留并发）。
- 三阵营走「**同职能换单位**」，苏/尤里没有对等物的 4 类（光棱/幻影/超时空/火箭兵/机场机）**只做盟军**，用 side 过滤，不造死队。
- 空指部（Hard **7 座 = 28 pads**，韩国另有 `ZAIKRAIRC` 克隆 3 座 = **10 座 = 40 pads**；Normal/Easy 通用 2 座 = 8 pads；韩国 3 座 = 12 pads）：
  - `GAAIRC`/`AMRADR` 的 `AIBuildCounts` 三元组 `7,2,2`；克隆 `[ZAIKRAIRC]` `3,1,1`（`RequiredHouses=Alliance`、
    `Image=GAAIRC`、`NumberOfDocks=4`，追加在 `[BuildingTypes]` 注册表末尾行 408，`ZAIKEEP` 的 407 不动）。
  - 阶梯档位不变：4A `==1..==4`、8A `>=3`、12A `==5/==6/==10`、20 `>=7`；`GAAIRC`+`AMRADR` 各一套触发（每户只建一种空指部）。
    所以 7–9 座 28/28、10 座 40/40 都会正常出现，11–12 座（28/44–48）才是超建档。
  - Korea（BEAG）`>=1` 单条只认 `GAAIRC`，设计里标 `pads=false`（ORCA 与 BEAG 互斥，永不同时占 pad）；
    克隆 3 座只增 pads、不进阶梯求和，韩国 10 座不会多出飞机；但 7 座时会命中 `>=7` 的 20-ORCA 触发器
    却造不出 ORCA，该队空转占槽到解散 —— 已知代价。
- 地面按精确座数分档：战车工厂 `==1/==2/==3/>3`（8/12/16/20 单位）、兵营 `==1/==2/>=3`（10/20/30）。
- 重空军按各自生产建筑分档：Kirov（`NAWEAP`）1/2/>=3 座 → 1/2/3 架；幽浮（`YAWEAP`）1/2/3/>3 座 → 2/4/6/8 架。**每档 `Max=2`（可同时 2 队）**。
- 反地面部队按各自生产建筑分档：恐怖机器人 `DRON`（`NAWEAP`，side 2）与脑车 `MIND`（`YAWEAP`，side 3），
  1/2/3/>3 座 → **4/6/8/10** 单位，`Max=1`，脚本 `ZAI-FN-GROUND`（`0,5 → 0,4 → 49`，只咬地面部队、不啃建筑）。
- 职能队 `condition=-1` + 单位 TechLevel 门槛；地面/职能队脚本用既有的 `ZAIATK-CY` / `ZAI-SIEGE-D` / `ZAI-FN-UNIT`。
- 零售配对**不加条件**，只改本项目研究的队伍。
- 不改单位 stats、warhead、Ammo、AirportBound。
- 设计资产**不进构建**，但由 `--aimd` 门禁强制与产物一致。

---

## 4. 队伍整理清单

### 已落地，不要回退

- **P0 修复**：`BUILD_COUNT_TRIPLES` `(2,2,3)` → `(3,2,2)`（Hard=3 座 = 12 pads）；`TotalAITeamCap` 12→14→16；两条构建断言。
  （2026-11-29 本轮已抬到 Hard 7 座 / 韩国克隆 3 座 = 10 座；上面这条保留的是 3,2,2 那轮的历史。）
- **空指部阶梯**：4A/8A/12A(`ZAI-AIR-12ORCA`)/20(`ZAI-AIR-20ORCA`)/Korea，共 19 条 `condition=1` 触发器。
- **地面阶梯**：`ZAI-WF-{A,S,Y}{1..4}` + `ZAI-BR-{A,S,Y}{1..3}` = 21 队 21 触发器。
- **武直阶梯**：`ZAI-HELI-S{1,2,3}`（SCHP，side 2），1/2/>=3 座 `NAWEAP` → 6/12/20 架，`Max=1`，脚本 `ZAI-HELI-WF`；三档权重 60/90/120，钉死不衰减。
- **间谍队**：`ZAI-SPY-KEY`（1 SPY，side 1），`GATECH >=1` 触发，脚本 `ZAI-SPY-CY` 静态优先级 重工→兵营→电厂；权重 50 钉死。
- **重空军分档**：Kirov 3 档、幽浮 4 档（复用原 TeamType，拆了共享 TF `05FC064C-G`/`07C034EC-G` 的两处）；**每档 `Max=2`**。
- **反地面分档**（2026-11-28 二轮）：恐怖机器人 `ZAI-DRONE-S{1..4}`（DRON，side 2）、脑车 `ZAI-MIND-Y{1..4}`（MIND，side 3），4/6/8/10 单位、`Max=1`、脚本 `ZAI-FN-GROUND`；共 8 队 8 触发器。
- **职能队**：12 光棱（`0A6E452C-G`）、10 防空×3（`05CAB5CC-G`/`05C566EC-G`/`05CACB7C-G`）、10 幻影（`0ACCD81C-G`）、10 超时空（`0CE334AC-G`）、30 火箭兵（`ZAI-AIR-0CA0486C-G`）。
- **过强/重复清理**：退役 `09B4E8BC-G`、`0D020EFC-G`（JUMPJET 重复）、`0CE33A8C-G`（CLEG 重复），孤儿 TF `0D082BEC-G`。
- 之前几轮的：死数据清理、韩国黑鹰、7 条旧队补触发、6 条新混编队、空中 8/4、地面三变体 `ZAI-SIEGE-D/P/F`、V3 `ZAI-V3`。

### 待做 / 待实测

1. **120 AI 实机**：空指部 4A/8A/12A/20 各档是否真出动（7 座 28/28、10 座 40/40 应出现）、韩国 20-ORCA 队空转占槽的实际影响、Kirov 6 架/幽浮 12 架/机器人 10 台/脑车 10 台观感、帧率与 CPU。
2. **每户实际建筑座数**：实机确认 `AIBuildCounts=7` 是否真的落到 7 座（引擎是「规划目标、不查现存」，理论上可能超建）。超到 11–12 座是超建档（28/44–48 pads），设计内。
3. **权重**：空指部 500 明显高于地面 50–120，空中占比会上升；一轮观测后再调。
4. **触发器 202→244（+21%）**：`count_teams` 每条触发扫全场队，120 户下要实测。
5. **脑车可能凑不满编**：`MIND` `Cost=1750` 且要 `YATECH`，10 台一队很贵；若实测长期占槽不出动，把 `>3` 档降到 8 或 `Max` 降回 1。
6. **装载/进驻**（BFRT/NABNKR/IFV）：引擎/脚本有，跨阵营要改 `Owner`；`43` 等满编会卡；FV 自杀武器。**单独一轮做**。
7. ~~`AIBuildCounts` 是否抬升~~ —— 已完成（Hard 7 座 / 韩国 10 座，2026-11-29）；剩余：120 AI 实机确认高层档真的出现、`AIRestrictReplaceTime` 是否仍需调。

### 不要动

- 单位 stats / warhead / Ammo / AirportBound。
- 零售配对。
- 未确认的 Normal/Easy。
- 不要手改 `aimd.ini`；改 `tools/mass_skirmish_aimd.py` 后重建。
- 不要为了让门禁过而改 `team_ladders.toml` 迁就产物 —— 要么改生成器，要么改设计并说明理由。

---

## 5. 下一会话 Runbook

1. 读本文 + `docs/ai-team-ladders.md` + TOML；跑
   `python tools/check_team_ladders.py --strict` 与 `--aimd mod/MassSkirmish/aimd.ini --strict` 确认基线（都该 error 0）。
2. 改设计先改 `tools/team_ladders.toml`，再改 `tools/mass_skirmish_aimd.py` 生成器，两者**同一轮**改完。
3. 构建：
   `python tools/build_mass_skirmish.py --rules-dir <red2 数据目录> --out mod/MassSkirmish --profile stage1`
   断言必须过。
4. 交叉门禁：
   `python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict` 必须 error 0。
5. **先备份再安装**（`install.py` 只备份 `config.toml`，不备份 mod 目录）：
   `Copy-Item -Recurse <游戏目录>\Mods\MassSkirmish <游戏目录>\Mods\MassSkirmish.bak-<时间戳>`
   `python tools/install.py --game-dir <游戏目录> --mod MassSkirmish --no-maps --enable`
6. **装完再查**（`check.py` 读的是**已安装**副本，顺序不能反）：
   `python tools/check.py --game-dir <游戏目录> --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm`
7. 120 AI 实机：阶梯 1/2/3/5/7/10 座、槽位 16、空指部出动、Kirov/幽浮分档、帧率/崩溃。
8. 更新 `.research_ra2_ai` 报告与本文「当前状态」。

---

## 6. 关键陷阱

- **一条 `AITriggerTypes` 只有一个条件**；有界/不连续区间必须逐值 `==`（`<=4` 会含 0 座 → 无停机位坠机）。
- **`condition=1` 只数「自己拥有的、该精确建筑类型」的数量**，不按族合并 → 同一步阶梯要为每种建筑各写一套。
- **mask 必须正好 64 hex**：前 8 字节是两个**小端 u32**（amount / operator），后 24 字节补 0；长度不对整条触发器被丢弃。operator `0< 1<= 2== 3>= 4> 5!=`。
- **档位号 ≠ 单位数**：mask 的 amount 是「条件里的 N」，不是 TaskForce 的单位数。本轮幽浮就栽在这里（生成出 `==2/==4/==6/>8`），Kirov 只是因为两个数字碰巧相等才没暴露。写表时把 `(bracket, units)` 分开成两个字段。
- 队伍必须**满编**才跑脚本；不满编队永不解散，会一直占槽。
- 机场机没有 pads 不排队：造出来报废，空中直接坠毁。
- 20 架单队需要 20 个空闲 pads；10 座 40/40 没有补给余量。
- TaskForce 最多 **6 行**；单行 count 无引擎上限；`Max` 是每个 TeamType 每户同时几队。
- `TotalAITeamCap` 每户、按难度实时读；到顶时若有 base-defense 队会**先销毁最早的**腾位。
- `AIBuildCounts` 顺序是 **Hard,Normal,Easy**；它是**规划目标**不是硬上限。
- 普通队不要用 **5000** 权重；5000 是接管标记，只给 MCV/超武/守卫（当前 12 条）。
- BFRT/NABNKR/IFV：引擎/脚本有，但跨阵营要改 `Owner`；`43` 等满编会卡；FV 是自杀武器。
- **`ZAIATK01-G` 不在本管线**（属于 `build_mod.py`/SuperAI）；本 mod 的通用地面脚本是 `ZAIATK-CY`。

---

## 7. 未决问题（下一会话先定）

- 120 AI 实机后：空指部权重 500 是否过高？地面只有 1 档命中会不会太单调？
- 是否抬 `AIBuildCounts` 让 5 座以上空指部 / `>3` 座战车工厂 / `>=3` 座兵营真正可达？代价是每户经济和 CPU。
- Kirov 一档最多 6 架（2 队 × 3）、幽浮最多 12 架（2 队 × 6）是否过强（再上一轮是单档 3 架 / 8 架）。
- 恐怖机器人（10 台/队、很脆）与脑车（10 台/队、`Cost=1750`）的实际出动率与性价比。
- 苏/尤里的「反基地」是否要补自己的职能队（当前靠零售混编队 + V3 覆盖）。
- 装载/进驻是否本轮做；BFRT/IFV 跨阵营是否改 `Owner`。

---

## 8. 命令附录

```powershell
# 设计门禁（不带产物）
python tools/check_team_ladders.py --strict

# 设计 vs 产物门禁（关键）
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict

# 生成文档用的表（stdout 只有表，报告走 stderr）
python tools/check_team_ladders.py --markdown

# 构建
python tools/build_mass_skirmish.py --rules-dir <red2 数据目录> --out mod/MassSkirmish --profile stage1

# 安装（no-maps；会写 config.toml 的 mod=）
python tools/install.py --game-dir <游戏目录> --mod MassSkirmish --no-maps --enable

# 无头检查（读已安装副本，必须装完再跑）
python tools/check.py --game-dir <游戏目录> --mod MassSkirmish --only-map SuperAI-IceLake-120-NoOre.yrm

# 只读状态
git status --short
git diff --check
```

- 构建报告：`mod/MassSkirmish/build-report.txt`
- 回滚：把 `Mods/MassSkirmish.bak-20261128-1722`（或 `-1602`、`-0415`）覆盖回 `Mods/MassSkirmish`；源码回滚用 git（未提交，谨慎；现状：已提交，可用 git 回滚）。

---

## 9. 本轮边界

- 本轮改了 `tools/build_mass_skirmish.py`、`tools/mass_skirmish_aimd.py`、`tools/check_team_ladders.py`、
  `tools/team_ladders.toml`、`docs/ai-team-ladders.md`、本文；重建了 `mod/MassSkirmish` 三个产物；安装了 mod（备份见 §2）。
- 没有 commit / push。
- 没有做 120 AI 实机。
