# 00 · 索引

## 覆盖范围

本系列 01–08 与 11 的导航：INI 语法与加载顺序、全局节、TechnoTypes、武器与弹头、artmd、
aimd、VERA20K 差异、地图 INI、证据优先查询。每篇只给「查什么、去哪查」，
字段表以 `data/reports/field-catalog.json` 为准。

篇目：01 语法与加载顺序；02 全局节；03 TechnoTypes；04 武器与弹头；05 artmd；
06 aimd；07 VERA20K 差异；08 地图 INI；11 证据优先查询。

**要查某个单位/武器的现场数值？先读 [`11-evidence-first-lookup.md`](11-evidence-first-lookup.md)。**
11 给“证据清单 → `sections.py` 一次抽取 → 一份源 + 一次 diff → 够用即停”的占位符流程；
具体值仍从 `<INI_PATH>` 现场取，不复制进文档。

**要生成/编辑地图文件？用 `ra2-map-architect`。**
地图生成、地形、waypoints、triggers、ore/gems、preview 都不在本 skill；08 只解释
地图 INI 字段/节名。

**要写 INI/地图的共性规则？用 `ra2-write-validator` 的“写入契约”。**
本 skill 只提供字段事实与查证入口，不充当写入型 skill。

## 主要节类别

- 索引篇，无具体节。

## 先查字段解读：`lookup.py --key`

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key Verses --explain-only
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key Verses --json
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key 043f40bc-g --json
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --missing --json
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --section SonicWarhead --key Verses `
  --runtime-check --domain rules --reader raw --map <map> --mode-id 1 --ra2-dir <零售根>
```

首屏 `key_summary` 给：R/E/M 标记、`status`、零售出现次数、engine readers、ModEnc
默认值/取值范围、`sources` 的 `file:line`。`--missing` 列出 1815 个「有零售、无 ModEnc
解释」的键（展示标记 `R+?`，不编造默认值）。`--runtime-check` 只调 `asset ini-get`，
asset 缺失/超时/非零/非 JSON 时标记 `unavailable`/`error`，lookup 仍 exit 0。

## VERA20K 权威边界

| 问题 | 权威入口 | 边界 |
| --- | --- | --- |
| 零售值/默认值/结构 | `data/retail/` 的 `file:line`（`R`） | 改零售只信 R |
| 字段语义/默认值解释 | ModEnc 页面（`M`，`data/modenc/flags.json`） | M 只解释；默认值不写进零售；引用须署名 |
| 引擎读没读/谁在读 | `data/vera20k/supported-keys-raw.json`（`E`，`.read_*` 字面量） | 静态扫描，不是运行时结论；运行时以 `asset ini-get`/`ini-type` 为准 |
| 运行时 INI 访问器 | `asset ini-get`、`asset ini-type` | `lookup.py --runtime-check` 只是薄封装，不复制解析逻辑 |
| 零售资产 | `asset art-for`、`corpus-baseline`、`render`、`parse-check` | 资产事实归 asset，本 skill 不解析资产 |
| 地图文件 | `tools/veramap.py`、`tools/build_maps.py`；VERA `src/map`、`map_render.py` | 本 skill 不做地图读写/渲染；生成/编解码见 `ra2-map-architect` |

**本 skill 不重建这些实现**：不内置运行时 INI 解析器、不做资产解码、不做地图读写。

## 数据来源

- `data/retail/`（29 个权威零售 INI）
- `data/vera20k/supported-keys-raw.json`（引擎字面量键）
- `data/vera20k/docs/`（VERA20K 文档快照）
- `data/reports/field-catalog.json`（R/E/M 合并字段目录，`lookup.py` 的 `key_summary` 来源）
- `data/fa2/`、`data/modenc/page-index.json`（解释源）

## 状态

状态：提供 `lookup.py` 的字段解读入口与权威边界；读—改—写—回读流程不在本 skill。
