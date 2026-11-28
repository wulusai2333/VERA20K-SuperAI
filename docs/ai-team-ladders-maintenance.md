# AI 队伍阶梯维护手册

> 从 `AGENTS.md` 抽出的长篇：**设计原则全文、引擎事实与陷阱、修改纪律、验收链、现状**。
> 本文是派生文档，不持有任何「真相」：
> - 设计真相源 = [`tools/team_ladders.toml`](../tools/team_ladders.toml)；
> - 分档阶梯表与触发条件速查 = [`docs/ai-team-ladders.md`](ai-team-ladders.md)（§2 由 `--markdown` 生成）；
> - 交接与待办 = [`docs/handoff-team-reorg.md`](handoff-team-reorg.md)；
> - 本文与之冲突时，以 TOML + 两条门禁的实际输出为准。

## 1. 设计原则（展开）

**模型**：队伍阶梯 = 把「这户自己有几座生产建筑」映射成「一次能拉出多大的队」。
它不是死队清单，也不是固定兵表：建筑被打残会自动降档，AI 超建会自动升档；
正常座数区间内不会出现空档，也不会同一档命中两次（空指部例外）。

1. **预算先于出队**。停机位与队伍槽位是硬约束：先算「sum(队伍规模) ≤ 座数 × 每座容量」
   和「并发 ≤ slot_cap」，再谈兵种搭配。1 座空指部 = 4 个停机位；槽位目标
   `TotalAITeamCap=16,16,16`（Hard, Normal, Easy）。没有停机位的机场机造出来就报废。
2. **两种叠加语义不能混**。空指部是**并集**（同一档可 4A + 8A 并存；3–4 座 = 12 架 ≤ 16 pads）；
   战车工厂 / 兵营 / 基洛夫 / 幽浮 / 恐怖机器人 / 脑车是 **exclusive**（同一座数只命中一档，
   单侧槽位恒为 1）。并集段要算 pad 总和，exclusive 段不用。
3. **一条触发器只有一个条件**。所以有界与不连续区间只能逐值写 `==`：
   `<=4` 会含 0 座（还没造出空指部就组 4 架机场队 → 坠机）；
   `>=1` 会盖到 12 座，和 8A / 20 叠加后爆 pad 预算。
   只有「下界确定、上界正好等于 `max_count`」的档才能用单条 `>=`（如 8A `>=3`、20 `>=7`）。
4. **`condition=1` 只数「自己拥有的、该精确 type」的建筑**，不按族合并。
   每户只建一种空指部（`AMRADR` 仅 Americans，`GAAIRC` 反之），所以同一步阶梯要按建筑类型
   各写一套条件行；地面同理按 `GAWEAP`/`NAWEAP`/`YAWEAP` 各一套，用 `side` 1/2/3 过滤。
5. **可达性要诚实**。`AIBuildCounts` 是**规划目标**，每轮 replan 按该数插入副本、不查现存，
   所以「5 座以上空指部」「>3 座战车工厂」「>=3 座兵营」这些档正常对局不会出现 ——
   它们是「AI 超建时才生效」的自适应上限，不是死队。写文档时要标明，别当成日常会出的队。
6. **职能队不分档**。`condition=-1` 常驻，门槛交给 TaskForce 单位的 `TechLevel`：
   造不出来就不会组队，因此不需要额外触发器。

## 2. 引擎事实与三处坑（写错会静默失效）

- **mask（`AITriggerTypes` 第 7 字段）必须正好 64 hex**，否则整条触发器被丢弃；前 8 字节是
  两个**小端 u32**（`amount` / `operator`），后 24 字节补 0。operator：`0 <`、`1 <=`、`2 ==`、
  `3 >=`、`4 >`、`5 !=`。生成侧用 `struct.pack("<I", …)`，不要手拼字符串。
- **坑 1：档位号 ≠ 单位数**。mask 的 `amount` 是条件里的档位 N，不是 TaskForce 的单位数。
  反地面队四档条件是 `==1` / `==2` / `==3` / `>3`（第四档 amount=3、operator=`>`），
  单位却是 4 / 6 / 8 / 10。上一轮幽浮把单位数当 amount，生成出 `==2/==4/==6/>8`，
  `--aimd` 一次报 8 条 error；Kirov 只是因为两组数字碰巧相等才没暴露 ——
  「巧合正确」比错更危险，写表时把 `(bracket, units)` 分成两个字段。
- **坑 2：难度位顺序与 `AIBuildCounts` 顺序相反**。难度位是 **Easy, Normal, Hard**；
  `AIBuildCounts` 与 `TotalAITeamCap` 是 **Hard, Normal, Easy**。写反的后果就是 P0：
  `(2,2,3)` 让 Hard 只规划 2 座空指部（8 pads），却排了 12 架机场机 → 超出的 4 架报废/坠毁。
  已修为 `(3,2,2)` + `TotalAITeamCap 16,16,16` + 两条构建断言。
- **坑 3：Korea 的并集假冲突**。`BEAG` 的 `RequiredHouses=Alliance`、`ORCA` 的
  `ForbiddenHouses=Alliance`，一个户只会出其中一种，永不同时占停机位。按并集相加会算出
  「1 座 = 8 架 > 4 pads」这种假冲突。TOML 里 Korea 标 `pads=false`：仍参与 TeamType/触发器
  交叉校验，但不计入停机位求和，也不参与同尺寸重叠判定。
- `Max` = 每户该 TeamType **同时**几队；`units` / `size` = 每队几个。两者是不同维度。
- 队伍**满编才跑脚本**，不满编永不解散、一直占槽；`TotalAITeamCap` 每户实时读，
  到顶时若有 base-defense 队会先销毁最早的腾位。
- 权重 **5000 是接管标记**，只给 MCV / 超武 / 守卫队（当前 12 条），普通队不要用。
- 脚本分工：`ZAI-FN-GROUND`（`0,5 → 0,4 → 49`）只咬地面部队、不啃建筑；
  `ZAI-FN-UNIT`（`… → 0,2 → 49`）先打单位、后打建筑；`ZAIATK-CY` 是本 mod 的通用地面脚本。

## 3. 修改纪律与验收链

1. **只改 `tools/team_ladders.toml` 这份设计源**，并在**同一轮**改 `tools/mass_skirmish_aimd.py`；
   只改一边会被 `--aimd` 门禁拦下。不要手改 `mod/MassSkirmish/aimd.ini`。
2. **不许为了让门禁变绿而改设计迁就产物**：要么改生成器，要么改设计并在同一处说明理由。
3. 改完按序走完整条链（顺序不能反）：

   ```text
   check_team_ladders.py --strict                          -> error 0
   重建（build_mass_skirmish.py，构建断言全过）
   check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict -> error 0
   备份 mod 目录 -> install.py -> check.py --only-map …
   ```

   `install.py` 只备份 `config.toml`、不备份 mod 目录；`check.py` 读的是**已安装副本**，
   所以必须「装完再查」。
4. 不动的边界：单位 `stats` / `warhead` / `Ammo` / `AirportBound`、零售配对、未确认的 Normal/Easy。
5. 改设计后别忘了：`--markdown` 重新生成 `docs/ai-team-ladders.md` §2 的表，不要手抄。

## 4. 现状与未做（2026-11-29）

- 产物：TF / Team / Script / Trigger = **176 / 208 / 102 / 249**（`mod/MassSkirmish/build-report.txt`）；
  设计源 57 队（分档 46 + 常驻职能 10 + Korea 1）。
- 门禁：`--strict` 与 `--aimd … --strict` 均 **error 0 / warn 0 / note 3**，exit 0。
- **未做**：120 AI 实机 —— 出动率、停机位、帧率 / CPU；空指部权重 500 的空中占比；
  脑车（`Cost=1750` + `YATECH`）能否凑满编。这些都还是纸面结论，**不要对外说「已验证」**。

## 5. 边界

- 旧调参模组的管线（`tools/build_mod.py` / `mod/SuperAI`）不服务本模组：
  `ZAIATK01-G` 只在那条管线里，本 mod 的通用地面脚本是 `ZAIATK-CY`。
- 本文只写阶梯的维护约定；进度和待办写在 [`docs/handoff-team-reorg.md`](handoff-team-reorg.md)，不在这里滚动。

## 6. 指针

- [`docs/ai-team-ladders.md`](ai-team-ladders.md) —— 分档阶梯表、触发条件速查（§3）、结构分类、可达性与风险。
- [`tools/team_ladders.toml`](../tools/team_ladders.toml) —— 设计唯一数据源（57 队，每队带 `team_id`）。
- [`tools/check_team_ladders.py`](../tools/check_team_ladders.py) —— 验算器；`--aimd` 是「设计 vs 产物」门禁。
- [`tools/mass_skirmish_aimd.py`](../tools/mass_skirmish_aimd.py)、[`tools/build_mass_skirmish.py`](../tools/build_mass_skirmish.py) —— 生成器与构建。
- [`.research_ra2_ai/2026-11-28-review-ai-siege-and-wasm.md`](../.research_ra2_ai/2026-11-28-review-ai-siege-and-wasm.md)
  §3.16–3.17 —— 本轮实现记录与三处踩坑的原始出处。
