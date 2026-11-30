# AI 队伍阶梯（空指部 / 地面 / 武直 / 间谍 / 重空军 / 反地面 / 职能队）

> **设计资产，不参与构建、不安装。** 但**由门禁校验实现**：
> `python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict`
> 会逐档比对「设计」与「生成器真的产出的 aimd」，不一致即 error、exit 1。
>
> - 唯一数据源：[`tools/team_ladders.toml`](../tools/team_ladders.toml)
> - 验算器：[`tools/check_team_ladders.py`](../tools/check_team_ladders.py)（Python 3.11+，只用标准库）
> - 本文 §2 的阶梯表由 `python tools/check_team_ladders.py --markdown` 原样生成，**不要手改表**；
>   改数据后重跑、重贴。

## 0. 一句话

空指部按**座数**分档（并集）；战车工厂 / 武直 / 间谍 / 兵营 / 基洛夫 / 幽浮 / 恐怖机器人 / 脑车按**各自生产或前置建筑座数**分档
（exclusive，同一座数只命中一档）；职能队常驻（`condition=-1` + 单位 TechLevel 门槛）。

| 段 | 建筑 | 模式 | 依据 |
| --- | --- | --- | --- |
| `[airfield]` | `GAAIRC` / `AMRADR` | exclusive · **并集** | 每户只建一种空指部（`AMRADR` 仅 Americans），两种各写一套条件行 |
| `[war_factory]` | `GAWEAP` / `NAWEAP` / `YAWEAP` | exclusive | 按 side 1/2/3 各一套，同一座数只命中一档 |
| `[siege_chopper]` | `NAWEAP` | exclusive | `SCHP` 是 JumpJet 车辆、由重工生产；1/2/>=3 座 → 6/12/20 架，3+ 固定 20 |
| `[spy]` | `GATECH` | exclusive | `SPY` 的高科闸门；1 SPY，静态优先级 重工→兵营→电厂 |
| `[barracks]` | `GAPILE` / `NAHAND` / `YABRCK` | exclusive | 同上 |
| `[kirov]` | `NAWEAP` | exclusive | `ZEP` 的 `Prerequisite=NAWEAP,NATECH`；每档 `Max=2`（可同时 2 队） |
| `[disk]` | `YAWEAP` | exclusive | `DISK` 的 `Prerequisite=YAWEAP,YATECH`；每档 `Max=2` |
| `[terror_drone]` | `NAWEAP` | exclusive | `DRON`（Terror Drone）`Prerequisite=NAWEAP`；专打地面部队 |
| `[mastermind]` | `YAWEAP` | exclusive | `MIND`（Master Mind，即「脑车」）`Prerequisite=YAWEAP,YATECH`；专打地面部队 |
| `[functional]` | — | 常驻 | `condition=-1`；门槛由 TaskForce 成员的 TechLevel 决定 |

## 1. 数据模型

| 位置 | 字段 | 含义 |
| --- | --- | --- |
| 任一段 | `label` / `building(s)` / `mode` / `max_count` / `slot_cap` | 建筑集合、exclusive 或 additive、座数上限、单侧并发槽位上限 |
| `[airfield]` | `pads_per_building` | 1 座空指部 = 4 个停机位（`NumberOfDocks=4`） |
| `[[<段>.team]]` | `id` / `label` | 设计用短名（`4A`、`ZAI-WF-S3`、`Drone-4`） |
| 同上 | **`team_id`** | **aimd 里真实的 TeamType id**，`--aimd` 交叉校验靠它对上号 |
| 同上 | `size`（空指部） / `units`（其余） | 每队飞机数 / 单位数 |
| 同上 | `slots` / `script` / `max` / `difficulty` / `weight` / `side` | 槽位、脚本、TeamType 的 `Max`（每户同时几队）、三位难度位、触发器权重、阵营 |
| 空指部/重空军/反地面 | `intervals` | 激活座数闭区间，可多段：`[[1,4]]`、`[[5,6],[10,10]]` |
| 同上 | `condition_rows` | 触发条件行 `==N` / `>=N` / `>N` / `<=N` / `<N` / `!=N`，与 `intervals` 描述同一集合 |
| 地面 | `min_count` / `max_count` | 激活座数下界 / 上界（省略 = 建筑上限） |
| 队级 | `pads`（可选，默认 true） | `false` = 参与交叉校验但**不计入**停机位求和与同尺寸重叠判定（目前只有 Korea 用） |
| 队级 | `building_types`（可选） | 覆盖段级建筑集合（目前只有 Korea 用，限定 `GAAIRC`） |

**口径**：空指部是**并集**（3–4 座 = 4A + 8A 是设计内组合）；地面与重空军是 **exclusive**
（`==1`/`==2`/`==3`/`>3`、`==1`/`==2`/`>=3`，同一座数只会命中一档，所以单侧槽位恒为 1）。
`max` 与 `units` 是**两个不同的东西**：`max` = 同时几队，`units` = 每队几个单位。

## 2. 阶梯表（`--markdown` 原样输出）

<!-- 由 tools/check_team_ladders.py --markdown 生成；改数据请改 tools/team_ladders.toml 后重跑，不要手改本表 -->

### 空指部（exclusive·并集）· 4 停机位/座 · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 飞机/停机位 | 槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | --- |
| 0 | — | 0/0 | 0 | — |
| 1 | 4A, Korea | 4/4 | 2 | 4A ==1; Korea >=1 |
| 2 | 4A, Korea | 4/8 | 2 | 4A ==2; Korea >=1 |
| 3 | 4A, 8A, Korea | 12/12 | 3 | 4A ==3; 8A >=3; Korea >=1 |
| 4 | 4A, 8A, Korea | 12/16 | 3 | 4A ==4; 8A >=3; Korea >=1 |
| 5 | 12A, 8A, Korea | 20/20 | 3 | 12A ==5; 8A >=3; Korea >=1 |
| 6 | 12A, 8A, Korea | 20/24 | 3 | 12A ==6; 8A >=3; Korea >=1 |
| 7 | 20, 8A, Korea | 28/28 | 3 | 20 >=7; 8A >=3; Korea >=1 |
| 8 | 20, 8A, Korea | 28/32 | 3 | 20 >=7; 8A >=3; Korea >=1 |
| 9 | 20, 8A, Korea | 28/36 | 3 | 20 >=7; 8A >=3; Korea >=1 |
| 10 | 12A, 20, 8A, Korea | 40/40 | 4 | 12A ==10; 20 >=7; 8A >=3; Korea >=1 |
| 11 | 20, 8A, Korea | 28/44 | 3 | 20 >=7; 8A >=3; Korea >=1 |
| 12 | 20, 8A, Korea | 28/48 | 3 | 20 >=7; 8A >=3; Korea >=1 |

### 战车工厂（exclusive）· GAWEAP/NAWEAP/YAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-WF-A1(S1), ZAI-WF-S1(S2), ZAI-WF-Y1(S3) | 8/8/8 | 1/1/1 | 1 | ZAI-WF-A1 ==1; ZAI-WF-S1 ==1; ZAI-WF-Y1 ==1 |
| 2 | ZAI-WF-A2(S1), ZAI-WF-S2(S2), ZAI-WF-Y2(S3) | 12/12/12 | 1/1/1 | 1 | ZAI-WF-A2 ==2; ZAI-WF-S2 ==2; ZAI-WF-Y2 ==2 |
| 3 | ZAI-WF-A3(S1), ZAI-WF-S3(S2), ZAI-WF-Y3(S3) | 16/16/16 | 1/1/1 | 1 | ZAI-WF-A3 ==3; ZAI-WF-S3 ==3; ZAI-WF-Y3 ==3 |
| 4 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 5 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 6 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 7 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 8 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 9 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 10 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 11 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |
| 12 | ZAI-WF-A4(S1), ZAI-WF-S4(S2), ZAI-WF-Y4(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-WF-A4 >3; ZAI-WF-S4 >3; ZAI-WF-Y4 >3 |

### 武装直升机（exclusive）· NAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-HELI-S1(S2) | —/6/— | —/1/— | 1 | ZAI-HELI-S1 ==1 |
| 2 | ZAI-HELI-S2(S2) | —/12/— | —/1/— | 1 | ZAI-HELI-S2 ==2 |
| 3 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 4 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 5 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 6 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 7 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 8 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 9 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 10 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 11 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |
| 12 | ZAI-HELI-S3(S2) | —/20/— | —/1/— | 1 | ZAI-HELI-S3 >=3 |

### 兵营（exclusive）· GAPILE/NAHAND/YABRCK · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-BR-A1(S1), ZAI-BR-S1(S2), ZAI-BR-Y1(S3) | 10/10/10 | 1/1/1 | 1 | ZAI-BR-A1 ==1; ZAI-BR-S1 ==1; ZAI-BR-Y1 ==1 |
| 2 | ZAI-BR-A2(S1), ZAI-BR-S2(S2), ZAI-BR-Y2(S3) | 20/20/20 | 1/1/1 | 1 | ZAI-BR-A2 ==2; ZAI-BR-S2 ==2; ZAI-BR-Y2 ==2 |
| 3 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 4 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 5 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 6 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 7 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 8 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 9 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 10 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 11 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |
| 12 | ZAI-BR-A3(S1), ZAI-BR-S3(S2), ZAI-BR-Y3(S3) | 30/30/30 | 1/1/1 | 1 | ZAI-BR-A3 >=3; ZAI-BR-S3 >=3; ZAI-BR-Y3 >=3 |

### 间谍（exclusive）· GATECH · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 2 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 3 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 4 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 5 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 6 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 7 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 8 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 9 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 10 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 11 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |
| 12 | ZAI-SPY-KEY(S1) | 1/—/— | 1/—/— | 1 | ZAI-SPY-KEY >=1 |

### 基洛夫空艇（exclusive）· NAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | Kirov-1(S2) | —/1/— | —/2/— | 1 | Kirov-1 ==1 |
| 2 | Kirov-2(S2) | —/2/— | —/2/— | 1 | Kirov-2 ==2 |
| 3 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 4 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 5 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 6 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 7 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 8 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 9 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 10 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 11 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |
| 12 | Kirov-3(S2) | —/3/— | —/2/— | 1 | Kirov-3 >=3 |

### 幽浮（exclusive）· YAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | Disk-1(S3) | —/—/2 | —/—/2 | 1 | Disk-1 ==1 |
| 2 | Disk-2(S3) | —/—/4 | —/—/2 | 1 | Disk-2 ==2 |
| 3 | Disk-3(S3) | —/—/6 | —/—/2 | 1 | Disk-3 ==3 |
| 4 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 5 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 6 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 7 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 8 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 9 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 10 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 11 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |
| 12 | Disk-4(S3) | —/—/8 | —/—/2 | 1 | Disk-4 >3 |

### 恐怖机器人（exclusive）· NAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | Drone-1(S2) | —/4/— | —/1/— | 1 | Drone-1 ==1 |
| 2 | Drone-2(S2) | —/6/— | —/1/— | 1 | Drone-2 ==2 |
| 3 | Drone-3(S2) | —/8/— | —/1/— | 1 | Drone-3 ==3 |
| 4 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 5 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 6 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 7 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 8 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 9 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 10 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 11 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |
| 12 | Drone-4(S2) | —/10/— | —/1/— | 1 | Drone-4 >3 |

### 脑车（exclusive）· YAWEAP · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | Mind-1(S3) | —/—/4 | —/—/1 | 1 | Mind-1 ==1 |
| 2 | Mind-2(S3) | —/—/6 | —/—/1 | 1 | Mind-2 ==2 |
| 3 | Mind-3(S3) | —/—/8 | —/—/1 | 1 | Mind-3 ==3 |
| 4 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 5 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 6 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 7 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 8 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 9 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 10 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 11 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |
| 12 | Mind-4(S3) | —/—/10 | —/—/1 | 1 | Mind-4 >3 |

### 职能队（gate=always·常驻）

| 职能 | TeamID | 单位数 | 脚本 | 阵营 | 难度 | Max | 权重 |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 12 Prism | 0A6E452C-G | 12 | ZAI-SIEGE-D | 1 | 111 | 1 | 60 |
| 10 AA (Allied) | 05CAB5CC-G | 10 | ZAI-FN-UNIT | 1 | 111 | 1 | 100 |
| 10 AA (Soviet) | 05C566EC-G | 10 | ZAI-FN-UNIT | 2 | 111 | 1 | 100 |
| 10 AA (Yuri) | 05CACB7C-G | 10 | ZAI-FN-UNIT | 3 | 111 | 1 | 100 |
| 10 Mirage | 0ACCD81C-G | 10 | ZAI-FN-UNIT | 1 | 111 | 1 | 80 |
| 10 Chrono | 0CE334AC-G | 10 | ZAI-SIEGE-D | 1 | 111 | 1 | 60 |
| 30 Rocketeer | ZAI-AIR-0CA0486C-G | 30 | ZAIATK-CY | 1 | 111 | 1 | 100 |
| 1 Flak Track + 5 Ivan | 0A42EBFC-G | 6 | ZAI-FN-UNLOAD | 2 | 111 | 1 | 1000 |
| 1 Flak Track + 5 Terrorist | 06BC27CC-G | 6 | ZAI-FN-UNLOAD | 2 | 111 | 1 | 1000 |

### 战斗要塞（exclusive）· GATECH · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 2 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 3 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 4 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 5 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 6 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 7 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 8 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 9 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 10 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 11 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |
| 12 | ZAI-BF-1(S1) | 6/—/— | 1/—/— | 1 | ZAI-BF-1 >=1 |

### 战斗碉堡（exclusive）· NABNKR · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 2 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 3 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 4 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 5 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 6 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 7 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 8 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 9 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 10 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 11 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |
| 12 | ZAI-BUNK-1(S2) | —/10/— | —/1/— | 1 | ZAI-BUNK-1 >=1 |

### 坦克碉堡（exclusive）· NATBNK · 0–12 座 · slot_cap=16

| 座数 | 激活队伍 | 单位数（盟/苏/尤） | Max（盟/苏/尤） | 单侧槽位 | 触发条件行 |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | — | —/—/— | —/—/— | 0 | — |
| 1 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 2 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 3 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 4 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 5 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 6 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 7 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 8 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 9 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 10 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 11 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |
| 12 | ZAI-TBNK-1(S3) | —/—/1 | —/—/10 | 1 | ZAI-TBNK-1 >=1 |

> 空指部是并集（4A + 8A 是设计内组合）；战车工厂 / 兵营 / 基洛夫 / 幽浮 / 恐怖机器人 / 脑车 / 武装直升机 / 间谍是 exclusive（同一座数只有一档命中）；职能队 condition=-1 常驻。Korea 只认 GAAIRC，pads=false 不计入停机位求和。
## 3. 触发条件速查

### 3.1 condition（第 5 字段）

| 值 | 含义 | object |
| ---: | --- | --- |
| `-1` | 恒真（职能队用） | 无意义 |
| `0` | **敌方**拥有该建筑的数量 | 建筑 section id |
| `1` | **自己**拥有该建筑的数量 | 建筑 section id ← 阶梯全靠它 |
| `2` / `3` | 敌方电力 产出−消耗 `<100` / `<0` | 无意义 |
| `4` | 敌方可用资金 | 无意义 |
| `5` / `6` | 自己铁幕 / 超时空接近就绪 | 无意义 |

**建筑数口径**：该户自己的、该**精确 type** 的在图上建筑数（不按族合并；被摧毁立即 −1；
`DontScore=yes` 的建筑不计数，生产中的不算）。

### 3.2 mask（第 7 字段）

必须**正好 64 个 hex 字符**，否则整条触发器被引擎丢弃。前 8 字节是**两个小端 u32**：
`word0 = amount`、`word1 = operator`；后 24 字节无人消费。

| operator | `0` | `1` | `2` | `3` | `4` | `5` |
| --- | --- | --- | --- | --- | --- | --- |
| 含义 | `<` | `<=` | `==` | `>=` | `>` | `!=` |

例：`>=3` → `0300000003000000` + 48 个 `0`；`==5` → `0500000002000000` + 48 个 `0`。
生成侧用 `struct.pack("<I", amount) + struct.pack("<I", op)`，**不要手拼**。

**⚠ amount 是「条件里的 N」（档位号），不是 TaskForce 的单位数。** 恐怖机器人/脑车四档的档位号是
`1/2/3/3`，单位数是 `4/6/8/10`；幽浮是 `1/2/3/3` 对 `2/4/6/8`。这两组数字一旦混用，`--aimd` 会直接报错。

### 3.3 为什么 `4A` 必须逐条 `==1..==4`

`<=4` 展开是 `{0,1,2,3,4}`，**含 0**：还没造出第一座空指部时 4 架机场机照样组队，
`AirportBound=yes`+`Ammo=1` 没有停机位就是坠机。`>=1` 又会盖到 5–12 座，和 8A/12A/20 叠加后爆 pad 预算。
既不包含 0、也不包含 5 以上，单值语法只剩逐条 `==`。

同理 `12A` 是 `==5`/`==6`/`==10` 三条：`[5,6]` 与 `[10,10]` 是两段**有界区间**，没有单条 `<=`/`>=` 能精确表达。
`8A >=3`、`20 >=7` 能单条，是因为它们的上界正好是 `max_count=12`。

### 3.4 为什么要按建筑类型各写一套

`condition=1` 只数**一种**建筑。而每户只会建一种空指部：`AMRADR` 的 `RequiredHouses=Americans`、
`GAAIRC` 的 `ForbiddenHouses=Americans`。所以空指部的 9 条条件行要 × `{GAAIRC, AMRADR}` = 18 条触发器。
地面同理：盟 `GAWEAP`、苏 `NAWEAP`、尤 `YAWEAP` 各一套，且用 `side` 1/2/3 过滤。

### 3.5 Korea 为什么 `pads=false`

`BEAG` 的 `RequiredHouses=Alliance`、`ORCA` 的 `ForbiddenHouses=Alliance`：一个 Alliance 户只出 BEAG，
一个非 Alliance 户只出 ORCA，**二者永不同时占停机位**。把 Korea 的 4 架并按集加进去会算出
「1 座 = 8 架 > 4 pads」这种假冲突。所以 Korea 标 `pads=false`：参与 TeamType/触发器交叉校验，
不计入停机位求和，也不参与同尺寸重叠判定。

本轮 Hard 抬到 7 座后，韩国还会额外汇 3 座 `[ZAIKRAIRC]` 克隆（`AIBuildCounts=3,1,1`，追加在
`[BuildingTypes]` 注册表末尾行 408，`ZAIKEEP` 的 407 不动）：**只增停机位**（韩国 10 座 = 40 pads），
不进 `sum(size)`，阶梯档位也不变 —— 韩国只能出 BEAG（`[ORCA] ForbiddenHouses=Alliance`），
8A/12A/20 那些 ORCA 队即使命中触发器也永远凑不满编（空转占槽，见 §8），所以克隆不会多出飞机。

### 3.6 「专打地面部队」用哪个脚本

| 脚本 | 动作 | 用途 |
| --- | --- | --- |
| `ZAI-FN-GROUND` | `0,5 → 0,4 → 49` | **只咬地面部队**（载具 + 步兵），不转去啃建筑。恐怖机器人队、脑车队用它 |
| `ZAI-FN-UNIT` | `0,5 → 0,4 → 0,2 → 49` | 先打单位、打完再打建筑。幻影队、防空队用它 |
| `ZAIATK-CY` | `53 → 46 建造厂×3 → 0,6 → 0,2 → 0,1 → 0,5 → 49` | 本 mod 的通用地面脚本（拆家优先） |

`0,5` 是载具类（平扫时会顺带加飞机位），`0,4` 是步兵类；`0,1`/`0,8` 是**空步**，写了也不产生目标。

## 4. 四类结构

- **空指部（并集）**：座数决定能养几架机场机；档位是 `1–2`、`3–4`、`5–6`、`7–9`、`10`、`11–12`
  五段，靠多条独立触发器命中。这是唯一允许「同档多队」的段。
- **地面与重空军（exclusive）**：`==1`/`==2`/`==3`/`>3`、`==1`/`==2`/`>=3`，同一座数只有一档命中，
  等于把「产能」直接映射成「一队多重的兵」。被打残到 1 座时自动降档，不会出现空档也不会重复出队。
- **重空军（exclusive + `Max=2`）**：基洛夫/幽浮每档可同时 2 队（3 座时苏联最多 6 架基洛夫、尤里 12 架幽浮）。
- **武直（exclusive）**：`NAWEAP` 1/2/>=3 座 → 6/12/20 架 `SCHP`；3 座以上固定 20 架，不再分 4+ 档；目标为建造厂 → 战车工厂 → 兵营。
- **间谍（exclusive + `GATECH` 门控）**：自己拥有高科后才考虑；1 名 `SPY`，静态优先级 重工→兵营→电厂。`AITriggerTypes` 读不到“自己是否已升星”，所以不会跳过已升星的重工/兵营。
- **反地面部队（exclusive + `Max=1`）**：恐怖机器人 4/6/8/10、脑车 4/6/8/10，只咬地面部队。
- **职能队（常驻）**：`condition=-1`，门槛交给 TaskForce 成员的 `TechLevel`（光棱 8、幻影 9、超时空 10、
  火箭兵 3），所以造不出来就不会组队。

## 5. 怎么改 TOML

1. 只改 [`tools/team_ladders.toml`](../tools/team_ladders.toml)，不要动 `mod/MassSkirmish`。
2. **`intervals` 与 `condition_rows` 必须同步改**：两者描述同一个集合，脚本会逐值比对。
3. 每队必填 `team_id`（aimd 里真实的 TeamType id）；`--aimd` 按它找队伍和触发器。
4. 地面/重空军加队：复制一个 `[[<段>.team]]`，`id` 全局唯一（跨段也不能重名），
   `min_count`/`max_count` 与 `condition_rows` 描述同一档。
5. 改完必须：`--strict` 到 0 error → 重新构建 → `--aimd --strict` 到 0 mismatch → `--markdown` 重贴本文 §2。

示例——让 20 队从 9 座起：

```toml
intervals = [[9, 12]]        # 上界仍是 12，所以单条 >= 精确
condition_rows = [">=9"]
```

示例——把 12A 加进 7 座档（会立刻被 `--strict` 拦住）：

```toml
intervals = [[5, 6], [7, 7], [10, 10]]
condition_rows = ["==5", "==6", "==7", "==10"]
# 7 座：8A + 12A + 20 = 40 架 > 28 pads → error
```

## 6. 怎么跑 / 验收

```powershell
# 逐档表 + 验算报告（默认）
python tools/check_team_ladders.py

# 门禁 1：设计自身（结构/触发一致性/停机位/槽位）
python tools/check_team_ladders.py --strict

# 门禁 2：设计 vs 真的构建产物（关键）
python tools/check_team_ladders.py --aimd mod/MassSkirmish/aimd.ini --strict

# 生成可贴文档的 Markdown（报告走 stderr，stdout 只有表）
python tools/check_team_ladders.py --markdown

# 机器可读
python tools/check_team_ladders.py --json
```

当前数据下的期望结果：

```text
--strict                ：error 0 / warn 0 / note 3，exit 0
--aimd … --strict       ：error 0 / warn 0 / note 3，exit 0
```

`note` = 4A 的 `[1,4]`、12A 的 `[5,6]`/`[10,10]` 属于「有界区间必须逐值 `==`」，加上 Korea 的 `pads=false`。

验收口径（顺带核对构建）：

- 空指部：1–2 座只出 4A；3–4 座 4A+8A；5–6 座 8A+12A；7–9 座 8A+20；10 座 8A+12A+20 = 40 架 /
  40 pads；11–12 座 8A+20。每档 `sum(size) <= 座数 × 4`。
- 地面：战车工厂 1/2/3/>3 座 → 8/12/16/20 单位；兵营 1/2/>=3 座 → 10/20/30 单位。
- 重空军：基洛夫 1/2/>=3 座 → 1/2/3 架、`Max=2`；幽浮 1/2/3/>3 座 → 2/4/6/8 架、`Max=2`。
- 反地面：恐怖机器人 / 脑车 1/2/3/>3 座 → 4/6/8/10 单位、`Max=1`。
- `mod/MassSkirmish/build-report.txt` 必须含 `total_ai_team_cap='16,16,16'`、
  `aibuildcounts={'GAPILE': 2, 'NAHAND': 2, 'YABRCK': 2, 'GAWEAP': 3, 'NAWEAP': 3, 'YAWEAP': 3, 'GAAIRC': 7, 'AMRADR': 7}`、
  `aibuildcount_triples={'GAAIRC': (7, 2, 2), 'AMRADR': (7, 2, 2)}` 与
  `airfield_plan={'GAAIRC': (7, 2, 2), 'AMRADR': (7, 2, 2), 'ZAIKRAIRC': (3, 1, 1)}`。

## 7. P0 记录（已修复）

**原问题**：Hard 每户只规划 **2 座**空指部（8 pads），而 `aimd` 在 Hard 排 **8 + 4 = 12 架** ORCA；
超出的 4 架没有停机位会报废/坠毁。

**根因**：`AIBuildCounts` 三元组按 **Hard, Normal, Easy** 读取，原值 `2,2,3` 等于 Hard=2；
`tools/build_mass_skirmish.py` 的注释又把顺序写反成 Easy/Normal/Hard，所以「Hard 3 座」的意图没落地。

**修复（2026-11-28）**：

- `BUILD_COUNT_TRIPLES = {"GAAIRC": (3, 2, 2), "AMRADR": (3, 2, 2)}`，并新增两条构建断言
  （`AIBuildCounts == "3,2,2"`、`TotalAITeamCap == "16,16,16"`）。
- `TotalAITeamCap` 12 → **14**（2026-11-28）→ **16**（2026-11-29；武直三档与间谍队各占 1 个并发槽）。
- 阶梯按真实座数分档，因此座数错一档就会整条错位 —— 这也是 `--aimd` 门禁存在的理由。

## 8. 可达性与风险

- **可达性**：`AIBuildCounts` 是**规划目标**（Hard：空指部 7 / 战车工厂 3 / 兵营 2），不是硬上限。
  本轮已把 Hard 空指部从 3 抬到 **7 座**（韩国另有 `ZAIKRAIRC` 克隆 3 座 = **10 座**）：
  **7 座 28/28、10 座 40/40 都会正常出现**，11–12 座（28/44–48）才是「AI 超建才生效」的超建档；
  `>3` 座战车工厂、`>=3` 座兵营仍未抬，仍按超建档看。代价：Hard 每户 7 座空指部 ≈ 7000 信用点 / 350 电力。
  120 AI 实机未做，抬升后的实际座数与出动率待实测。
- **韩国会空转一支队**：韩国建到 7 座 `GAAIRC` 时 `>=7` 的 20-ORCA 触发器命中，但
  `[ORCA] ForbiddenHouses=Alliance` 让韩国造不出 ORCA —— 该队凑不满编，一直占槽到
  `DissolveUnfilledTeamDelay=2400`（160 秒）才解散。这是 10 座方案的已知代价，只影响韩国户。
- **7 座 28/28 与 10 座 40/40 都没有余量**：机场机 `Ammo=1`，满编时一次补给回旋就要全部停机位，实机可能因排队/落点损失飞机；7 座是 Hard 的常态档，也就是常态无余量。
- **重空军变强**：基洛夫单档最多 6 架（2 队 × 3）、幽浮最多 12 架（2 队 × 6）。这是本轮要求，
  但相对上一轮的「单档 3 架 / 8 架」明显更凶，实机要重点看观感与 CPU。
- **脑车很贵**：`Cost=1750` 且要 `YATECH`；10 台一队可能长期凑不满编（满编才跑脚本），占着槽位。
  若实测明显，下一轮把 `>3` 档降到 8 或把 `Max` 降回 1。
- **恐怖机器人很脆**：`Cost=500`、`Speed=10`，10 台一队会被防空/狗快速清掉；权重已按档递增（70→100）。
- **权重**：空指部 500、重空军 60–140、反地面 70–100、地面 50–120、职能 60–100。空指部权重偏高，
  空中占比会显著高于旧的 100，需要实机观测再调。
- **触发器数量**：202 → 244（+21%）。引擎每条触发器 `count_teams` 都要扫全场队，120 户下需实测 CPU。
- **`--aimd` 只校验它认识的字段**（TeamType 存在/TaskForce 单位数/Max/Script/condition/object/
  mask/side/难度/权重）。Owner、`Suicide`、`Aggressive`、Team2 不在校验范围。
- 本文件不替代 [`docs/build.md`](build.md) / `tools/check.py` 的构建与实机验收。
