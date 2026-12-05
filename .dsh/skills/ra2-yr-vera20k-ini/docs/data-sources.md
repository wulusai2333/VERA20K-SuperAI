# 数据来源

阶段一只固化「来源 + 版本 + 许可 + 刷新方式」；ModEnc 正文抓取已由阶段二 2B 完成，
字段语义标注仍待收尾。

| 类别 | 路径 / URL | 版本 / commit | 许可证 | 刷新命令 | 阶段二抓取 / 现状 |
| --- | --- | --- | --- | --- | --- |
| 零售（Steam YR） | `<Steam YR 目录>` | EA 数字版（Steam 安装，16 个 MIX） | 商业零售，不入库、不再分发 | `collect_data.ps1 -Force`（哈希） | 只经 `extract-ini.exe` 读 MIX；不直接解析 MIX |
| 零售（GameData 权威副本） | `<VERA20K-GameData>` | 16 个 MIX，与 Steam 逐字节一致（16/16） | 同上 | `collect_data.ps1 -Force` | `extract-ini.exe <dir>`（`MediaArchiveMode::STOCK_DIGITAL`，输出 CWD 下 `ini/`） |
| 零售提取对照 | `<VERA20K-src-lightning>\ini` | 29 个 INI | 零售数据派生，仅本地 | `collect_data.ps1 -Force` | 只做核心 6 全等对照，不复制入库 |
| 二次修改对照（非权威） | `<red2 数据目录>` | 34 个 INI；仅 `rulesmd`/`soundmd` 与零售不同 | 零售数据派生，仅本地 | `collect_data.ps1 -Force` | 仅差异证据；**不作基线** |
| VERA20K 源码 | `<VERA20K-src>` | HEAD `2cf01e990`；`vera20k` 0.4.4；`src/rules` 258 个 `.rs` | GPL-3.0（`LICENSE-GPL`） | `git -C <VERA20K-src> pull` 后重跑脚本 | 扫 `.read_*( "Key"` 字面量调用点；阶段二读加载/include 实现 |
| VERA20K docs | `<VERA20K-src>\docs` | 顶层 153 md + `_config.yml`；递归 md 200 | GPL-3.0（随源码） | 同上 | 本地只读快照；阶段二按主题摘录并保留出处，不整仓搬运 |
| VERA20K 运行时 | `<游戏目录>`（`VERA.INI`、`SkirmishSetups.ini`、`MapLibrary.json`、`README.txt`、`config.toml.example`） | 安装版 0.4.1 目录；`config.toml` 仅记 SHA256 与键名 | 同 VERA20K | `collect_data.ps1 -Force` | 只读配置结构与节名；不记录机器路径值 |
| FA2（解释源） | `<red2 数据目录>\FinalAlert2联盟版`：`FAData.ini`、`FALanguage.ini`、`FALangmdcs.ini`、`字典.txt`、`rule.ini翻译.txt`、`rules.ini`、`StdMapRA2.ini`、`_BATTLE.INI` | 联盟版（随附文本） | 许可不明确，仅本地参考 | `collect_data.ps1 -Force` | 作为字段/枚举的中文解释源，逐条与零售样本交叉验证 |
| ModEnc | `https://modenc.renegadeprojects.com/api.php` | MediaWiki API（`formatversion=2`）；19 类 / 5982 页索引；2B 已抓 1581 页正文（1568 页含 `{{Flag}}`） | Public Domain，**必须署名** | `collect_data.ps1 -Force`（索引）+ `python scripts/fetch_modenc.py`（正文，失败不致命） | 2B 已交付：`data/modenc/pages/<pageid>.wikitext` 缓存 + `flags.json` 解析 `files`/`types`/`values`/`default`/`ra2`/`yr`/`ares`；1 req/s、`--offline` 可完全离线重解析 |
| GitHub 候选 | `https://github.com/YuriPlanet/vera20k`（upstream）、`https://github.com/wulusai2333/vera20k`（fork） | upstream 主干；fork 为本机分支来源 | GPL-3.0 | `git -C <VERA20K-src> fetch --all` | 阶段二核对引擎行为时读 commit/diff；不复制大段源码进仓库 |

## 可复现获取步骤

前置：本机有 PowerShell 7、VERA20K 源码构建出的 `extract-ini.exe`，以及上表列出的 Steam YR /
GameData / lightning / red2 / FA2 / VERA20K 安装目录。这些路径**不进仓库**，由环境变量提供：
`VERA20K_GAMEDATA` / `VERA20K_SRC` / `VERA20K_LIGHTNING_INI` / `YR_DATA_DIR` / `FA2_SRC` /
`VERA20K_DIR` / `VERA20K_EXTRACT` / `YR_STEAM_DIR`；缺一个 `collect_data.ps1` 直接报错。
采集会读本机零售数据，产物只落本地。

1. **采集**（幂等；`-Force` 清空 `data/retail/` 后重新从 MIX 提取，`-SkipModEnc` 完全离线）：

   ```powershell
   pwsh -NoProfile -File .dsh/skills/ra2-yr-vera20k-ini/scripts/collect_data.ps1 -Force
   ```

   产出的关键文件是 `data/steam-source.json`（Steam 与 GameData 16 个 MIX 的 SHA256 对照，
   `all_equal=true`）与 `data/crosscheck/`；ModEnc 抓取失败不致命。

2. **校验快照**：

   ```powershell
   python .dsh/skills/ra2-yr-vera20k-ini/scripts/verify_data.py
   ```

   退出 0 表示全部自动检查通过；其中 `steam-source` 一项要求 16/16 MIX 逐字节一致，
   `gitignore` 一项要求 `data/` 被忽略，`manifest` 一项要求清单覆盖 `data/` 下每个源文件。

3. **`data/` 不入库**：`.gitignore:29` 忽略 `.dsh/skills/ra2-yr-vera20k-ini/data/`。干净 clone
   没有 `data/`，此时 `python tools/smoke_skills.py --only A3` 会报
   `[SKIP] A3 ... 缺前置数据`——这是预期而不是失败；先跑第 1 步（或确认本机已有快照）再要求 A3 PASS。

## 备注

- 权威顺序：零售 GameData/Steam（A）> lightning（B 对照）> red2（B− 非权威）> FA2/ModEnc（C 解释）> 引擎源码（D 实现事实）。
  解释源与引擎源码冲突时，先按零售样本判定「零售行为」，再标注「VERA20K 实现差异」。
- ModEnc 索引若因网络不可用写 `{"status":"unavailable","error":"..."}`，`collect_data.ps1` 不失败；
  `data/modenc/page-index.json` 会保留该状态，重跑采集即可恢复。
- ModEnc 2B 现状：目标键 1581（零售唯一键 3383 ∩ 页面标题，1581 之外另有 1802 个零售键无 ModEnc 页）；
  parsed 1568、`no_template` 13、failed 0。13 个无模板页是消歧义/转写页或旧式 HTML 页，正文确认无
  `{{Flag}}`。派生文件（`target-keys.json`、`flags.json`、`fetch-report.md`、`pages/`）无时间戳，
  `flags.json` SHA256 `64EF81C6…98ED`，两次 `--offline` 逐字节相同；正文缓存不入库。
- 本机绝对路径只出现在脚本与本地快照中；`config.toml` 的值与机器路径**不**进入 `engine.json`。
