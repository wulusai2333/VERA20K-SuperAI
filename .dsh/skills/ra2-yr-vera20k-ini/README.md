# ra2-yr-vera20k-ini

YR（《尤里的复仇》）与 VERA20K 引擎的 INI 查询/修改技能：权威零售基线、引擎键名索引、
ModEnc 解释与本地数据快照。

## 来源分级

| 级别 | 来源 | 用途 | 权威性 |
| --- | --- | --- | --- |
| A 权威 | Steam YR 数字版（16 个 MIX）与 `<VERA20K-GameData>`（16/16 SHA256 逐字节一致），经 `extract-ini.exe` 提取的 29 个 INI | 判定基线 | 最高；冲突时以它为准 |
| B 对照 | `<VERA20K-src-lightning>\ini`（29 个） | 同源提取对照，核心 6 必须全等 | 高（对照，不作基线） |
| B− 非权威 | `<red2 数据目录>`（34 个 INI） | 二次修改证据；仅记录差异 | 低；**不得**作基线 |
| C 解释 | FA2 8 个文本文件、ModEnc 页面索引、VERA20K docs 快照 | 语义解释与引擎行为说明 | 解释源，需与 A 交叉验证 |
| D 引擎事实 | `<VERA20K-src>` 源码（HEAD 2cf01e99，Cargo 0.4.4） | 键名/读取器/加载规则 | 引擎实现事实 |

分级细节、刷新命令与采集方式见 `docs/data-sources.md`。

## 许可证边界

- **零售数据**（MIX 与提取出的 INI）：版权归 EA/发行方。只允许本地研究快照，
  **不入库、不再分发**；`data/` 已被 `.gitignore` 忽略。
- **VERA20K 源码与 docs**：GPL-3.0（安装目录 `LICENSE-GPL`）。docs 快照仅本地参考；
  若引用其文字，保留出处与许可，不把快照并入本仓库发布物。
- **ModEnc**：Public Domain，但**必须署名**来源（`https://modenc.renegadeprojects.com`）。
  页面元数据索引与正文快照都只在本地保留，按许可署名引用。
- **FA2**：FinalAlert2 随附文本，许可不明确；仅作本地解释参考，不复制进仓库。
- **本 skill 自身文本**：随本仓库许可。

## 刷新命令

仓库根执行（需要 PowerShell 7，即 `pwsh`；Windows PowerShell 5.1 会因 `#requires` 拒绝运行）：

```powershell
# 全量重采（清空 data/ 后重跑；不加 -Force 时复用已有 retail/）
pwsh -NoProfile -File .dsh\skills\ra2-yr-vera20k-ini\scripts\collect_data.ps1 -Force

# 只重扫引擎键名（collect_data.ps1 已会调用）
python .dsh\skills\ra2-yr-vera20k-ini\scripts\scan_engine_keys.py

# 验收
python .dsh\skills\ra2-yr-vera20k-ini\scripts\verify_data.py
```

`collect_data.ps1` 会依次：校验路径 → staging 跑 `extract-ini` → 移入 `data/retail/` →
复制 docs 顶层 153 md + `_config.yml` → 复制 FA2 8 文件 → 复制 runtime 5 文件 →
16 MIX Steam/GameData 哈希 → lightning/red2 对照 → `engine.json` → 键名扫描 →
ModEnc 索引（失败不致命）→ MANIFEST。

## 目录说明

```
.dsh/skills/ra2-yr-vera20k-ini/
├─ SKILL.md                 技能入口：触发、阅读顺序、7 条硬约束
├─ README.md                来源分级、许可边界、刷新命令、目录说明
├─ docs/
│  └─ data-sources.md       来源表（路径/URL、版本、许可、刷新、采集）
├─ references/              10 篇主题索引（00–08 与 11；只写范围/节类别/来源/状态，无字段表）
├─ scripts/
│  ├─ README.md             ini_index.py / lookup.py / sections.py 说明
│  ├─ collect_data.ps1      幂等采集脚本
│  ├─ scan_engine_keys.py   src/rules 字面量键扫描
│  ├─ sections.py           按节/键一次抽取（复用 ini_index.py 的无损解析）
│  └─ verify_data.py        数据与交付物门禁
└─ data/                    ← 本地快照，gitignore；不入库
   ├─ retail/               29 个零售 INI + extraction.log
   ├─ steam-source.json     16 MIX Steam vs GameData SHA256
   ├─ crosscheck/           lightning/red2 哈希 + baseline-diff.md
   ├─ fa2/                  FA2 8 个解释源文件
   ├─ vera20k/              docs 顶层快照、runtime 快照、engine.json、键名索引
   ├─ modenc/               page-index.json（分类与页面元数据）
   ├─ MANIFEST.json         每文件路径/字节/SHA256/来源
   └─ MANIFEST.md           同上的人类可读版
```

## 边界

- 只读查询/解释：自带无损索引（`ini_index.py`），但不提供「安全批量改」与写回；
  字段事实以 `data/reports/field-catalog.json` 为准。
- `data/` 缺失时先跑 `collect_data.ps1`；`verify_data.py` 会逐条报缺。
- 本 skill 不修改 `mod/`、`maps/`、`tools/`、`docs/`，也不替代本仓库既有门禁。
