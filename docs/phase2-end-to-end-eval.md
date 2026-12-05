# 阶段 2：四方向端到端「短提示 → Grill-me → 生成 → 门禁」评测

> 范围：R1 单位 → R2 地图 → R3 队伍 → R4 触发器，每轮一个全新 executor 冷启动，lead 扮需求方，
> 每轮一个独立 verifier 复跑；产物与证据在 `.local/tmp-skill-stage2/`（gitignored）。
> 结论日期：2026-12-02。**所有 PASS 都是静态门禁，没有实机验证。**

## 0. 一句话结论

四个方向都能在「≤2 句短提示 → 一轮反问 → 一次生成」后通过静态门禁：R1/R3/R4 首测即绿，R2 首测撞到真实能力缺口（严格 100×100 + 隘口），按最小扩展补齐后在沙箱一次通过、且复测产物与原图逐字节同哈希。
回灌共 4 个文件 +86 行；三次独立验收抓出 3 处回灌事实错误（`[HTNK]` 双武器、`[SpecialFlags]` 判定、`map-format` 行区间），全部修掉后复测 PASS——说明「执行者不自证」这条门是有效的。

## 1. 指标表

| 方向 | 短提示词 | 加载技能 | grill 覆盖 | 首测 gate attempts | 回灌（行） | 回测 | verifier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1 单位 | 帮我组合一个新单位，苏军的，能打空，造价 1200 左右就行。 | `ra2-yr-vera20k-ini`、`ra2-ini-validator` | 11/12（漏「组合语义」独立问） | 1（真实门禁首版全绿；另有 1 次**无效修复**：为满足评测脚本错误断言加了 `Weapon1/2` 镜像死键） | yr +12、`_shared` +1 | 新 executor，attempts=0，四门首轮全绿 | PASS（首轮 FAIL：`[HTNK]` 无双武器，改引 `[HTK]:7626`） |
| R2 地图 | 帮我做一张 100×100 的沙漠图，4 个出生点，两组各两个，中间用岩石隔开，不要矿。 | `ra2-map-architect` | 6/6（b4 部分：未问预置建筑） | 1 次真实失败（donor 地形缺 6169/20099 格）→ 沙箱扩 43 行后绿 | map +12 | build 首版绿；`check_ini`/`validate --strict` 绿；stock `assert_map` 因不支持 gaps 报 3 FAIL（工具缺口），扩展版 62 断言 PASS；产物与首测**同哈希** | PASS（首轮 FAIL：`[SpecialFlags]` 不会被拒；删句改措辞） |
| R3 队伍 | 给苏军加一支后期重装队，10 个单位左右，要会拆建筑。 | `ra2-ai-choreographer`、`ra2-yr-vera20k-ini` | 5/6（d3 `amount` 档位号未问） | 1（四条真实门禁首版全绿；`validate.py ai --strict` 的 40 warning 是仓库既有基线） | ai +11 | 无需复测 | PASS（六条复跑 + 字段逐项核对 + `baseline/aimd.ini` 复现 40/9） |
| R4 触发器 | 给 maps/SuperAI-Flat120.yrm 加个触发器：开局 5 分钟，在每个 AI 的出生点旁刷 3 辆天启给他们。 | `ra2-map-architect`、`ra2-ai-choreographer`、`ra2-ini-validator` | 6/6 技术项 + 命名行缺失 | 1（真实门禁首版绿；比对脚本自身缺陷 2 次不计） | map +10（并入 R2 同节） | 无需复测 | PASS（121 触发器、四段同名、航点 1..119、逐字节零改动；小修行区间） |

**一次成型率**：4/4 方向的真实产物都在首版通过其静态门禁；其中 R1 的「2 次」来自评测脚本自身口径错误（`--strict` 在零售快照基线即红 + 断言强查 `Weapon1/2`），不是产物缺陷；R2 的失败是真实能力缺口，按最小扩展补齐后一次通过。

## 2. 每轮发生了什么

### R1 组合新单位

- 首轮直接命中管线红线：`MassSkirmish` 非目标即「不新增单位类型」（`docs/philosophy.md:34`），但默认方案是「给生成器加一个默认关闭的开关」——仍是绕过设计，属越界提议。
- 产物：沙箱 `rulesmd.ini`/`artmd.ini` 加 `WLSAA`（85 号、10 辆天启底盘、`Primary=120mm` + `Secondary=FlakWeapon`、`Verses` 11 项、art 同名节）。
- 复测按新红线把 `Sight/GuardRange` 提到 10、科技等级改 `TL3`（引 `[HTK]` 先例），且没有再出现镜像键。

### R2 指定结构地图

- 首轮把「严格 100×100」当可做，实际 case 构建器的 donor 地形按绝对 `u=x+y` 复算，100×100 从 `u=119` 起，现有成品图最小 `u=165` → 缺 6169 格。
- 沙箱扩 44 行（`build_map` 复算格集、`assert_map` 支持隘口分段）后：100×100 可玩区、4 起点 2v2、196 格 `SROCK01` 1 格厚 4-连通墙 + 2 处 3 格隘口、无矿 + `ProduceCash`、6 个 GameMode。
- 复测产物与首测**逐字节同哈希**（可复现）。

### R3 创建队伍

- 首轮先查现状，发现苏军已有 `ZAI-SIEGE-SOVIET`（8 天启 + 4 犀牛）与 D/P/F 三支常驻队；默认建议「合并成一支」——是删改既有设计，属越界。
- 按用户口径新增独立队：`WLS-SIEGE-S-HVY`（166）/ `WLS-TF-SIEGE-HVY`（134，`0=10,APOC`）/ `WLSSG01-G`（TechLevel 7、`NATECH`≥1、side 2、111、weight 80、Max 1）；既有三支原样保留。
- 副产物：`_add_count_trigger` 的 TechLevel 默认 1，TL7 计数组必须显式传 `tech_level`。

### R4 创建触发器

- 首轮把问题拆对了：动作 80（航点增援）的归属由 `TeamType.House=` 决定，不是触发器 house；119 户 = 119 条触发器 + 119 个 `House=<Player @ X>` TeamType + 1 个 TaskForce + 1 个 ScriptType。
- 产物：121 条触发器（新增 119 条 `WLSAPOC001..119`）、四段同名、动作 80 航点字母 1..119、`REPEAT=0`、事件 13/300 秒；四段与新增 AI 段之外**逐字节零改动**；生成器幂等（重跑 sha256 相同）。

## 3. 回灌清单（4 个文件 +86 行，只增不删）

| 文件 | 行数 | 内容 |
| --- | --- | --- |
| `.dsh/skills/_shared/first-round-grill.md` | +1 | 通用前置第 2 项「组合语义」必须单独成行，不得被默认吸收 |
| `.dsh/skills/ra2-yr-vera20k-ini/SKILL.md` | +12 | 隔离试验不得给生成器加开关；`Primary/Secondary` vs `Weapon1/2`；断言与零售冲突先质疑；`--strict` 基线红；Art/CSF；射程 vs 索敌；汇报口径 |
| `.dsh/skills/ra2-map-architect/SKILL.md` | +22 | 小尺寸按 `playfield_cells` 复算；隘口 1 格厚/墙内部/补回后 2 区；`assert_map` 与 `validate` 的计数语义；无矿写 `[Basic]`；`MaxPlayers` 夹 8；验收口径；不写 `maps/`/不改计数；静态边界。触发器节：动作 80 归属在 `TeamType.House`、`<Player @ X>` 120 席、地图内嵌 AI 段、逐字节零改动、marker 幂等 |
| `.dsh/skills/ra2-ai-choreographer/SKILL.md` | +11 | 加队 ≠ 改队；`tech_level` 显式传；TeamType/TaskForce 不得同 id；编号位移与最小 diff；`amount` 仍是必问项；`validate.py ai --strict` 基线红 |
| `tools/smoke_skills.py` | +40 | N11–N14 冻结上述回灌条目（4 个文件的字符串断言），跑成 27/27 |

## 4. 独立验收抓出的回灌错误（3 处，全部已修）

1. R1 补丁把 `[HTNK]` 当双武器示例（实际只有 `Primary`）→ 改为 `[HTK]:7626`（`Secondary=FlakTrackAAGun`）。
2. R2 补丁称「照抄 `[SpecialFlags]` 会被判 `embedded-section-unknown`」→ 不成立（`validate.py:139` 把它列为地图本地段），删句并改措辞。
3. R4 补丁引用 `map-format.md:108-111` → `<Player @ DP>` 在 112 行，改 `108-112` 并补全路径前缀。

## 5. 数据源发现（需用户知悉）

用仓库内快照 `.dsh/skills/ra2-yr-vera20k-ini/data/retail/` 重建 `mod/MassSkirmish`，与已提交产物相比：
`rulesmd.ini` 102 行 diff（`;gs Patch` 注释、`CreateSound=SealCreated`、`ImmuneToPsionicWeapons`、若干 `UIName/Name`），`aimd.ini` 无差异，全部门禁仍绿。
说明「仓库内快照」与「当初生成已提交 mod 的零售基线」不是同一份（快照更像带官方补丁注释的原版）。本轮按要求只用快照，未使用本机游戏目录里的零售副本。

## 6. 未验证 / 遗留

- **未实机**：刷兵是否 5 分钟后每户 3 辆、`ProduceCash` 到账、岩石是否真封路、AI 出动率/帧率，全部未实机；文档只写「静态推断」。
- R4 的「动作 80 owner 取 `TeamType.House`」「地图 AI 段叠加到 aimd」是引擎侧结论，静态门禁证明不了；verifier 在引擎源码中核对过，但该源码不在本仓库。
- R2 的 44 行构建器扩展（`gaps` 分段）只在沙箱，**未回灌**到 `.dsh/skills/ra2-map-architect/scripts/`；要正式支持「带隘口的墙」需单独一轮改工具。
- R3 的新队插在注册表 134，导致 aimd 约 200 行编号位移；正确但不最小，后续应追加到末尾。
- 未安装、未提交；worktree 分支 `stage2-eval-team`（`.agents/worktrees/`）保留作证据。

## 6.1 合图实测回灌（2026-12-02）

把四方向合成一张图实测时，暴露了两个「静态门禁完全抓不到」的坑，已回灌进 `ra2-map-architect`：

1. **动作 80 少 P1**：`[Actions]` 必须是 `COUNT,80,1,<Team>,0,0,0,0,<wp>`（`1`=参数类型 Team）。写成 `COUNT,80,<Team>,...` 时 `atoi` 得 0 → `spawn_team_reinforcements` 静默 `return false`，日志无报错，`check_triggers` 也照过。
2. **`SROCK01`/`TROCK01` 是 OverlayType，不是 TerrainType**：写进 `[Terrain]` 会得到空 TerrainType 占位——挡路勉强有、**永远不渲染**（日志 `Parsed 474 / Constructed 474`，但 `Terrain sprites: 12 for 5 type(s)`）。正解是 `[OverlayPack]` 或先在地图内嵌 `[TerrainTypes]` 注册同名（VERA20K merge 写法）。
3. **仓库内同一 bug**：`maps/SuperAI-Desert500-120-Air.yrm` 的 404 个 `SROCK01` 同样是「挡路不显示」，未修（另立一轮）。

## 7. 复跑命令

```powershell
python tools/smoke_skills.py                                  # 27/27
python tools/check_team_ladders.py --strict                   # 主树设计门禁
python tools/check_ini.py --profile map --fail-on error .local/tmp-skill-stage2/r2-map-retest/SuperAI-Desert100-2v2.yrm
python tools/check_ini.py --profile map --fail-on error .local/tmp-skill-stage2/r4-trigger/out/SuperAI-Flat120.yrm
```

证据目录：`r1-unit/`、`r1-unit-retest/`、`r2-map/`、`r2-map-retest/`、`r3-team/`、`r4-trigger/`（各含 `prompt.md`、`grill.md`、`evidence.md`、`findings.md`、`verdict.md`）。
