# 用例：desert-500x100-120-air（验收样本，不是 skill 契约）

> 这是**一个被验收的地图用例**，不是 skill 的默认行为或通用契约。
> 通用能力在 `../../SKILL.md` 与 `../../scripts/`；本目录只放这张图的期望值（`expect.toml`）和说明。
> 换图时复制整个目录、改 `expect.toml` 的参数，不要把这些数字写进通用脚本/参考页。

## 1. 用例是什么

- 产图：`maps/SuperAI-Desert500-120-Air.yrm`（500×100 纯平沙漠、120 起点、3 组×40、2 道 `SROCK01` 隔离带、无矿 + `ProduceCash`、空军+防空限制、观战触发器）。
- 期望值源：同目录 `expect.toml`（T8 维护）。本 README 只解释怎么用，不重复其数值作为契约。

## 2. 构建与断言（在仓库根执行）

```powershell
# 1) 构建（case 必填，没有默认用例）
python .dsh/skills/ra2-map-architect/scripts/map_edit.py build --case cases/desert-500x100-120-air --out maps/SuperAI-Desert500-120-Air.yrm

# 2) 唯一结构门禁（结构/触发器/航点几何）
python tools/check_ini.py --profile map --fail-on error maps/SuperAI-Desert500-120-Air.yrm

# 3) 用例断言：生成侧 assert_map + 本用例 expect.toml
python .dsh/skills/ra2-map-architect/scripts/assert_map.py --src maps/SuperAI-Desert500-120-Air.yrm --expect cases/desert-500x100-120-air

# 4) 验收层叠加用例期望（结构仍由共享门禁判定）
python .dsh/skills/ra2-write-validator/scripts/validate.py map --src maps/SuperAI-Desert500-120-Air.yrm --expect .dsh/skills/ra2-map-architect/cases/desert-500x100-120-air/expect.toml --strict

# 5) 引擎载入（headless probe，不等于实机）
python .dsh/skills/ra2-map-architect/scripts/assert_map.py --src maps/SuperAI-Desert500-120-Air.yrm --probe --game-dir "<游戏目录>"
```

- `map_edit.py build` 与 `build_map.py build` 都以 `--case` 为输入；`build_map.py` 没有默认 case。
- 退出码：`0` 全过；`1` 有断言失败（逐条打印）；`2` 参数/IO 错误。
- `assert_map.py --selftest` 不写文件，先跑它确认脚本自身没问题。

## 3. 这张图期望什么（语义，不是通用默认）

| 项 | 期望 |
| --- | --- |
| 尺寸 | `Size=0,0,504,112`；`LocalSize=2,5,500,100` |
| 起点 | 120 个、唯一、0..119、每个能放 4×4 建造厂 |
| 布局 | 3 组×8 列×5 行、列优先、`dx=dy=16`、组间 32 |
| 地形 | 纯平：全图同一 tile/sub/z |
| 隔离带 | 2 道 4-连通 `SROCK01` 阶梯；去掉后 8 邻域 3 区、每组各占一区 |
| 经济 | 三个矿场 `ProduceCashDelay=16`/`Amount=100`；`TiberiumGrows/Spreads=no`；无 `[OverlayPack]` |
| 场景 | 6 个 GameMode 过滤名；`[Lighting]`；`[SROCK01] Immune=yes` |

## 4. 换图怎么复制

1. 复制 `cases/desert-500x100-120-air/` → `cases/<新名>/`。
2. 改 `expect.toml` 的尺寸/起点数/布局/隔离带/经济/场景期望；改本 README 的名称与命令中的路径。
3. 保留通用脚本不动；不要在 `scripts/`/`SKILL.md` 里加这个用例的数字。
4. 跑第 2 节的 1→5；第 5 步需要本机游戏目录，没有就标注**未跑引擎载入**。

## 5. 未测/边界

- 本用例不 install、不跑游戏；`--probe` 只证明引擎能载入，**不是实机验证**。
- `[Preview]` 预览图未生成；`ProduceCash` 每秒到账、120 AI 帧率/出动率未测。
- 用例的产物仍写 `maps/`；不要把测试夹具放进 `maps/`。
