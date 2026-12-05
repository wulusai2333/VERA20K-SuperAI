---
name: ra2-ini-validator
description: 共享 INI 静态门禁。校验 YR/VERA20K 的 rulesmd/artmd/aimd 等 INI 与 .yrm/.map/.mpr 地图的节键格式、注册表编号唯一性、武器/弹头/抛射体/Art/AI 链/触发器引用闭环；写 INI、加单位、改 AI 队伍、改地图触发器或做提交前检查时使用。
---

# ra2-ini-validator：唯一静态门禁

## 定位

本 skill 是地图与 INI 静态检查的**唯一权威**：结构、注册表、引用闭环、触发器、航点几何
都在 `tools/ini_validator/` 里实现，入口是 `tools/check_ini.py`。结构/引用结论只以这个入口为准，
地图、AI、验收三侧的 Skill 只调用它或消费它的结论，不再各自复制校验代码，也不另设结构判定。

先库/CLI、后薄 skill 的原因：

- 校验逻辑要同时被脚本、CI、其他 skill 和人工调用，只有库和 CLI 能同时满足。
- 规则会随引擎与数据变化；把逻辑放进 Python 才能测试、复用和逐步收紧，SKILL.md 只留调用与解读。
- 薄层避免把大段断言写死在说明里，减少“说明与实现不一致”的漂移。

## 何时加载

- 改完 `rulesmd.ini`、`artmd.ini`、`aimd.ini` 或任何 YR INI。
- 改完地图的 `[Triggers]`、`[Events]`、`[Actions]`、`[Tags]`、`[Waypoints]` 或内嵌 rules。
- 提交前、构建链、交接前需要一条可重复的静态门禁。
- 看到“引用找不到”“编号重复”“触发器不生效”一类症状，先跑它定位。

## 首轮门（Grill-me）

- 本方向最常缺：校验目标是地图还是 INI、用哪个 `--profile`、失败要 error 还是含 warning。
- 命名前缀不参与校验；新建 ID 默认 `WLS`，历史 `ZAI*` 不改名。
- 缺项先回问，不猜着开工；一次问清 3–6 项，口径不明不给结论。
- 详见 `.dsh/skills/_shared/first-round-grill.md`。

## 调用

在仓库根执行（Python 3.11+，只用标准库）：

    python tools/check_ini.py --fail-on error <目标目录或文件>

    python tools/check_ini.py --profile map <地图文件>

    python tools/check_ini.py --profile aimd <aimd.ini>

    python tools/check_ini.py --json --fail-on error <目标...> > ini-report.json

    python tools/check_ini.py --selftest

示例（只在说明里使用，不是断言）：

    python tools/check_ini.py --fail-on error mod/MassSkirmish

常用参数：

- `--profile auto|rules|art|aimd|map|all|generic`：默认 `auto`，按文件名和区段自动分派；多文件混合时保持 `auto`。
- `--as rules|art|aimd|map`：单个无扩展名或临时文件指定角色。
- `--fail-on error|warn|never`：默认 `error`；`--strict` 等价于 `--fail-on warn`。
- `--severity CODE=LEVEL`：覆盖某条检查的默认级别，可重复；`warhead`/`Image` 目标默认 warn，要严格闭环时可用 `--severity ref/warhead=error --severity ref/image=error`。
- `--legacy`：放宽旧格式地图的触发器字段数，默认严格。
- `--json`：机器可读结果；`--notes` 显示提示级问题；`--max-examples N` 控制每种代码的样例数。
- `--selftest`：跑内置用例，不触碰仓库文件。

退出码：

- `0`：没有达到阈值的发现。
- `1`：达到阈值（默认存在 error）。
- `2`：用法错误、文件读不到、或自检失败。

其他脚本直接调用库：

    import sys
    sys.path.insert(0, "tools")
    from ini_validator import validate_paths

    report = validate_paths(["<目标>"], profile="auto")
    if not report.ok("error"):
        print(report.render())
        raise SystemExit(1)

`validate_paths` 只返回结果，不打印、不退出；`parse_ini(path)` 返回带行号的 `IniDocument`，可用于自定义检查。进程内已有文本时用 `validate_text(text, path=..., profile="map")` 或 `validate_texts([(text, path, role), ...])`，不要为了检查再落盘。

## 读结果

文本输出一行一个定位：

    <path>:<line>: error [ref/weapon] [UNIT] Primary: weapon section '...' does not exist

字段依次是 `文件:行: 级别 [检查码] [节] 键: 说明`。`ref` 出现在编号或引用类问题里，指向具体的注册表项或触发器 ID。

级别：

- `error`：语法坏了或必须解析的引用不存在，门禁应失败。
- `warn`：可疑但可能是引擎或数据特例，需要人判断。
- `note`：信息与统计，默认不打印。

确认是特例时，用 `--severity CODE=warn` 或规则集降级并记录原因；不要改数据迁就工具。

## 接入门禁

- 构建链：在现有构建或设计门禁之后追加 `python tools/check_ini.py --fail-on error <目标>`。
- 写类 skill：编辑完成后、汇报之前跑一次；有 error 先修，warn 逐条判断。
- 自动化：用 `--json`，读 `ok`、`counts`、`problems[].code`；不要解析人类可读文本。
- 静态门禁不替代引擎探针或实机验证；两者检查的是不同层面。

## 关键校验项

- 结构：BOM/UTF-16、NUL、节头格式、节外键、无等号行、空键、重复节、重复键、混用行尾。
- 编号：注册表数字键唯一、值不重复、编号缺口、值指向的节是否存在。
- 规则引用：`Primary`/`Secondary`/`ElitePrimary`、`Warhead`、`Projectile`、`Image`、`Dock`、`SuperWeapon`、`Prerequisite`、`Owner`/`ForbiddenHouses`。
- Art：类型名或其 `Image=` 指向的 art 节是否存在；重复 art 节。
- AI 链：`[AITriggerTypes]` 18 字段、Team1 注册、`[TeamTypes]` 的 `TaskForce`/`Script`、`[TaskForces]` 单位、`[ScriptTypes]` 动作行、孤儿项。
- 地图：`[Basic]`/`[Map]` 必需键、`[Waypoints]` 编号与坐标、`[Triggers]` 8 字段、`[Events]`/`[Actions]` 的计数与 token 数、`[Tags]` 到触发器的引用、对象 tag（`[Structures]` 第 7 字段，`[Units]`/`[Infantry]`/`[Aircraft]` 的标签字段）必须命中 `[Tags]` 的键（断链报 `map/object-tag-dangling`）、511 字节上限、`[IsoMapPack5]` 的 base64 与分块框。
- 地图几何：每个航点必须在可玩区菱形内且放得下 4×4 建造厂（复用 `tools/veramap.py` 的 `playfield_bounds` / `in_playfield` / `starts_deployable`）；动作的航点字母必须命中 `[Waypoints]` 的键。
- 战役图：无 `[Header]` 的战役图也可跑 `check_triggers.py`（`ra2-map-architect`）；是否为地图看 `[Basic]`/`[Map]` 与触发器段，`[Header]` 缺失不单独构成拒绝。

## 常见坑点

- INI 按 latin-1 读，UTF-8 BOM/UTF-16 会让引擎读错；校验器直接报错。
- `;` 是行内注释；`//` 不是标准注释，按非键值行处理，级别由规则集决定。
- 重复节、重复键、编号缺口在既有数据里可能存在；默认 warn/note，可配置；不要为了清零删数据。
- 注册表名称可能随引擎或数据变化；只在注册表实际存在时校验注册，缺失不报错，别名由规则集提供。
- 目标节不存在默认 error；warhead 与 Image 目标默认 warn，确认后可 `--severity` 提升；目标节存在但未注册默认 warn；`none`、`<none>` 是哨兵，跳过检查。
- `Prerequisite=` 可能含引擎通用前置词；通用前置集合由规则集配置，未知项默认 warn。
- AIMD 触发器固定 18 个逗号字段；object 可以是任意已注册技术类型，不限于建筑。
- 地图 `[Tags]` 的键可以是字符串；标签名也不必等于触发器名，只校验 ID 闭环。
- `[Actions]` 第一个数字是动作条数，不是动作编号；`[Events]` 是 `1+3*N` 个 token，`[Actions]` 是 `1+8*N`。
- 动作最后的航点字段用字母（`A` 到 `Z`，两位按 26 进制），不是数字。
- 单个值超过 511 字节会被引擎截断；触发器多时拆条。
- 地图的 `Size`/`LocalSize` 在 `[Map]`，`[Basic]` 用 `MaxPlayer`；不要全局搜第一个 `Size=`（`[Preview]` 也有）。
- `[IsoMapPack5]` 是 base64 分块，结构校验不需要 `lzokay`；解压地形才需要。
- 校验器不认识的新键一律放行；不要用窄白名单误杀合法扩展键。

## 扩展与维护

新增注册表、引用键、哨兵、通用前置或检查项时：

- 改 `tools/ini_validator/spec.py` 与对应 `checks_*.py`。
- 在 `tools/ini_validator/selftest_*.py` 加一条能复现的用例。
- 跑 `python tools/check_ini.py --selftest` 和一次真实语料 smoke test，逐条确认结果。

本 skill 只随“调用方式、结果格式、门禁位置”变化而改；规则细节留在库里。
