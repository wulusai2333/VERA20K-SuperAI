# scripts 用法

阶段一：采集与校验。阶段二 2A：`ini_index.py` 建零售 INI 结构化索引，`lookup.py` 查询并
生成零售 ↔ VERA20K 键覆盖报告。阶段二 2B：`fetch_modenc.py` 抓取 ModEnc 字段页并解析
`{{Flag}}` 模板。阶段二 2E：`lookup.py` 增加 `key_summary` 字段解读、`--missing` 清单，
以及只薄封装 `asset ini-get` 的 `--runtime-check`。**这些脚本都只读零售 INI**，只写
`data/` 下的派生目录。

## 脚本

- `collect_data.ps1`：幂等采集。校验路径 → staging 跑 `extract-ini` → `data/retail/` →
  docs/FA2/runtime 复制 → 16 MIX 哈希 → lightning/red2 对照 → `engine.json` →
  调 `scan_engine_keys.py` → ModEnc 索引（失败不致命）→ MANIFEST。
  `-Force` 强制重采；`-SkipModEnc` 跳过网络步骤。
- `scan_engine_keys.py`：标准库；扫 `src/rules/**/*.rs`（排除 `*_tests.rs`、`tests.rs`），
  正则 `\.read_[a-z0-9_]+\s*\(\s*"([^"]+)"` 只取首参字符串字面量，
  输出 `data/vera20k/supported-keys-raw.json`（key/reader/file/line + 统计）。
- `ini_index.py`：标准库；把 `data/retail/*.ini` 解析成无损结构索引，输出
  `data/index/<ini-basename>.json`（如 `rulesmd.ini.json`）+ `data/index/summary.json`。
- `lookup.py`：标准库；查 `data/index/`，并用 `supported-keys-raw.json` 标注
  `engine_read` / `retail_only`；读 `data/reports/field-catalog.json` 输出 `key_summary`
  （`--explain-only` 只要解读）；`--missing` 列无 ModEnc 解释的零售键；`--coverage` 写
  `data/reports/key-coverage.json` + `.md`；`--runtime-check` 薄封装 `asset ini-get`。
- `sections.py`：标准库；按 `--sections`/`--keys` 从任意 INI 一次抽取（复用
  `ini_index.py` 的无损解析），支持 `--json`/`--list-sections`；只读，`--selftest`
  覆盖重复节/重复键/行内注释/BOM/CRLF/空值。
- `fetch_modenc.py`：标准库；把零售唯一键与 `data/modenc/page-index.json` 的页面标题求交集，
  按批抓取（每批 ≤50、1 req/s）ModEnc 页面 wikitext 并解析 `{{Flag}}`，输出
  `data/modenc/target-keys.json`、`flags.json`、`fetch-report.md` 与逐页 `pages/<pageid>.wikitext`。
- `verify_data.py`：标准库；17 项门禁（见下）。`data/index/`、`data/reports/` 与
  `data/modenc/` 的抓取产物是派生目录，MANIFEST 比对时显式排除
  （`data/modenc/page-index.json` 仍是采集元数据，受 MANIFEST 校验）。

## ini_index.py

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\ini_index.py --selftest
python .dsh\skills\ra2-yr-vera20k-ini\scripts\ini_index.py
python .dsh\skills\ra2-yr-vera20k-ini\scripts\ini_index.py --check
```

- 编码固定 latin-1（零售快照是 CP1252 风格字节，latin-1 可逐字节回环）；保留原始大小写、
  1-based 行号、重复节、重复键；不合并、不覆盖。
- 节头：`^\s*\[([^\]]+)\]\s*(;.*)?$`。另有一个零售格式回退：`[MirageWH]\t// ...`
  这类带 `//` 尾注释的节头也会识别（记入 `format_notes`，不丢节）。
- 键行按首个 `=` 切分：`key`（左侧 trim）、`key_lower`、`raw`（`=` 后原文）、
  `value`（首个行内 `;` 之前 trim）、`comment`（该 `;` 起、右 trim）、`line`。
- 空值 `Key=`、行内注释、BOM、CRLF、非 ASCII 均逐文件记录；空白行、整行 `;` 注释、
  整行 `//` 注释忽略。其余行进 `unparsed`（line/text/reason），**不静默丢弃**。
  当前零售快照有 6 条：5 条缺 `=` 的残行（artmd 2、rulesmd 2、soundmd 1）+
  soundmd 的 ` $vifvseg` 续行；`verify_data.py` 会逐条列出。EVA 多行文本里的 0x85
  （CP1252 省略号）按字节保留在值里，不当作换行，避免行号漂移。
- 统计：`sections` / `unique_sections` / `duplicate_sections`（多出的节出现次数）、
  `keys` / `unique_keys` / `duplicate_keys`（多出的键出现次数）、`empty_values`、
  `inline_comments`、`unparsed_lines`。
- 确定性：无时间戳、固定键序、`indent=2`、`ensure_ascii=False`、UTF-8 + LF；同一输入
  两次运行输出逐字节相同。`--check` 在内存重算并与磁盘 JSON 比对，不一致 exit 1。
- `--selftest`：覆盖重复节/重复键/空值/行内注释/CRLF/BOM/latin-1 非 ASCII/确定性/篡改检测。

## lookup.py

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key Verses --json
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --key Verses --explain-only
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --section SonicWarhead --key Verses
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --file rulesmd.ini --value "200%"
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --missing --json
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --coverage
python .dsh\skills\ra2-yr-vera20k-ini\scripts\lookup.py --section SonicWarhead --key Verses `
  --runtime-check --domain rules --reader raw --map <map> --mode-id 1 --ra2-dir <零售根>
```

- 过滤：`--section` / `--key` / `--file` 为精确匹配（默认大小写不敏感），`--value` 默认
  子串匹配；`--exact` 改为大小写敏感且 `--value` 精确相等。每条结果带 `file`、`line`、
  `section`、`key`、`value`、`raw`、`comment`、`status`。
- `status`：键在 `supported-keys-raw.json` 的唯一键集合中（按小写比较）→ `engine_read`；
  否则 `retail_only`。
- `--json`：输出合法 JSON（`query` / `count` / `status_counts` / `results`，有 `--key` 时加
  `key_summary`，`--runtime-check` 时加 `runtime_check`）；无结果时 `count=0`、
  `message="no matches"`，stderr 也打印 `no matches`，退出码仍为 0。
- 无结果（文本模式）打印 `no matches`，退出码 0；参数错误 / 缺索引 / 缺引擎键文件退出码 2。
- `--coverage`：全局统计，不接受过滤参数。额外算 `engine_only`，按 reader 前缀分组
  （`read_ares_*` / `read_phobos_*` / 其他，互斥，优先级 ares > phobos > other）。
  报告含 retail 唯一键数、engine 唯一键数（大小写不敏感，另记 reported 值）、交集、
  retail_only、engine_only、分组计数与 top 列表；报告无时间戳，可重复生成。
- `--key` 查询额外输出 `key_summary`（来源 `data/reports/field-catalog.json`）：
  `key`/`official_retail`/`status`/`markers`/`retail{present,occurrences,files}`/
  `engine{read,extension,readers}`/`modenc{documented,default,values,ra2,yr,ares,url}`/
  `value_authority`/`explanation_authority`/`sources`。目录缺失时 `key_summary=null` +
  stderr 警告，查询照常 exit 0；文本模式首屏打印 KEY/R+E+M/status/retail/engine、
  ModEnc 默认值与 sources `file:line`。
- `--explain-only`：只输出 `key_summary`，不列命中行；必须 `--key`，不接受
  `--section/--file/--value`。
- `--missing`：列 `official_retail=true && modenc.documented=false` 的键（当前 **1815**），
  每条带 `sections` 与最多 3 条 `file:line` 样本；`--json` 输出 `{count, entries}`。
- `--runtime-check`：必须与 `--section` + `--key` 同用。参数：`--asset-exe`（默认取环境变量
  `VERA20K_ASSET`；未设且用 `--runtime-check` 时报错）、`--ra2-dir`、`--domain rules|art`、
  `--reader raw|int|bool|double|string|range|speed|coord`、`--map`、`--mode-id`、
  `--default`、`--capacity`。执行 `asset ini-get <SECTION> <KEY> --domain ... --reader ...
  [--map ...] [--mode-id ...] [--ra2-dir ...]`，stdout JSON 进
  `runtime_check:{status:"ok",command,report}`；exe 不存在/超时 → `unavailable`，
  非零退出/非 JSON → `error`，lookup 仍 exit 0。**只转发 asset，不复制其解析逻辑**。
- 组合校验：`--coverage` 不能带过滤或 `--missing`/`--explain-only`/`--runtime-check`；
  `--missing` 不能带过滤；`--explain-only` 必须 `--key` 且不能带其他过滤；
  `--runtime-check` 必须 `--section` + `--key`。违规 exit 2。
- `--catalog`：字段目录路径，默认 `data/reports/field-catalog.json`。
- 可选路径参数：`--index-dir`、`--engine-keys`、`--reports-dir`（默认指向 skill 的 `data/`）。

## sections.py

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\sections.py --selftest
python .dsh\skills\ra2-yr-vera20k-ini\scripts\sections.py `
  --file <INI_PATH> --sections <SECTION_LIST> --keys <KEY_LIST> --json
```

- 解析复用 `ini_index.py` 的 `parse_ini_bytes`（latin-1、无损、重复节/重复键保留、
  1-based 行号），不新写第二套解析器。
- 默认节名/键名大小写不敏感；`--exact` 改为大小写敏感；`--keys` 省略时输出整节。
- `--json` 输出 `{file,count,section_count,sections:[{name,line,keys:[{key,value,line}]}]}`；
  `--list-sections` 只列节名/行号。
- 无命中打印 `no matches` 且 exit 0；参数错误/文件不可读 exit 2；只读，不写文件。
- `--selftest` 覆盖 BOM、CRLF、重复节、重复键、行内 `;`、空值、大小写。

## fetch_modenc.py

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\fetch_modenc.py --selftest
python .dsh\skills\ra2-yr-vera20k-ini\scripts\fetch_modenc.py --limit 5
python .dsh\skills\ra2-yr-vera20k-ini\scripts\fetch_modenc.py
python .dsh\skills\ra2-yr-vera20k-ini\scripts\fetch_modenc.py --offline
```

- 目标键 = `data/index/*.json` 的零售唯一键（`key_lower`）∩ `page-index.json` 标题（小写）。
  大小写变体标题（`Underwater`/`UnderWater`、`Occupyheight`/`OccupyHeight` 等 6 组）只取一页：
  优先与零售键拼写一致的标题，否则取最小 pageid；选择结果与全部变体写入
  `target-keys.json` 的 `title_conflicts`。
- 抓取：`action=query&prop=revisions&rvprop=content&rvslots=main&format=json&formatversion=2&maxlag=5`，
  每批 ≤50 标题，默认 `--sleep 1`（1 req/s，重试同样受限），`--timeout 30`，`User-Agent`
  含 skill 名与 ModEnc 署名。失败页记录后继续；不伪造数据，也不跳过限速。
- 缓存：`data/modenc/pages/<pageid>.wikitext` 存在即复用，可断点续跑；`--offline` 只用缓存，
  不联网。`--limit N` 只跑按 key 排序后的前 N 个目标（`target-keys.json` 同步只写这 N 个，
  因此冒烟产物自身自洽）。
- 解析：取页面第一个 `{{Flag}}`（模板名大小写不敏感），按顶层 `|` 切分（嵌套 `{{}}`/`[[]]`
  计深度，`\|` 视为字面 `|` 而非分隔符）。`params` 保留全部顶层参数原文（位置参数记为
  `"1"`、`"2"`…）；`files`/`types` 展开成列表：`{{Categ|ini=...}}`、`{{Categ|Type}}` 的首参，
  加上逗号分隔的普通文件名/类型名；`types` 的纯文本部分会剔除 `(RA)` 这类成对括号限定。
  无 `Flag` 的页面记 `no_template`，不产生 entry。
- 输出（无时间戳、固定顺序、UTF-8 + LF，可重复生成）：
  - `target-keys.json`：`retail_unique_keys`、`retail_only_count`、`count`、`targets[]`
    （key/title/pageid/url，有变体时附 `title_variants`）、`title_conflicts`。
  - `flags.json`：`source`/`license`/`attribution`、`target_keys`、`matched`、`parsed`、
    `no_template`、`failed`、`entries{key: {key,title,pageid,url,params,files,types,values,default,ra2,yr,ares}}`、
    `unmatched_keys`（取不到正文的目标键，正常为 `[]`，数量等于 `failed`）。
  - `fetch-report.md`：计数、大小写冲突、失败页清单、未匹配 top 30、无模板页、许可与署名。
- 本次全量：3383 个零售唯一键中 1581 个命中 ModEnc 页；解析 1568，`no_template` 13
  （消歧义/转写页与旧式 HTML 页，正文确认没有 `{{Flag}}`），失败 0；缓存 1581 页；
  32 次请求、约 144 秒；`parsed/matched = 99.2%`。
- 确定性：`flags.json` SHA256 `64EF81C6484E91D9D0326A6DBC159C102D4595FF3B92C7DE0A286B01DA9F98ED`；
  全量命中缓存与两次 `--offline` 输出逐字节相同。

## verify_data.py（18 项）

```powershell
python .dsh\skills\ra2-yr-vera20k-ini\scripts\verify_data.py
```

原有 12 项保持：位置、25 个文件、MANIFEST、16/16 MIX、核心 6 哈希、29 INI、gitignore、
data 不在 git status、引擎键条目、153 篇 docs、SKILL frontmatter、mod/maps/tools/docs 零改动。
MANIFEST 比对排除派生的 `data/index/`、`data/reports/` 与 `data/modenc/` 抓取产物
（`pages/`、`target-keys.json`、`flags.json`、`fetch-report.md`）。

阶段二新增 6 项：

- `index`：29 个 per-file JSON + `summary.json` 存在；`totals.keys > 0`；逐文件
  `stats.keys` 与节内键行数一致、`stats.unparsed_lines` 与 `unparsed[]` 长度一致、
  summary 汇总等于逐文件之和；未解析行逐条列出。
- `coverage`：`key-coverage.json` + `.md` 存在；`retail_unique = intersection + retail_only`、
  `engine_unique = intersection + engine_only`、交集 > 0；并从 `data/index/` 与
  `supported-keys-raw.json` 重算唯一键集合，与报告数字逐项比对；分组计数之和等于 engine_only。
- `modenc`：`flags.json` + `target-keys.json` 存在；`parsed + no_template + failed == matched`、
  `matched == target_keys`、`entries` 数 = `parsed`；entries 键有序且唯一，每条含
  key/title/pageid/params，并与 target 的 title/pageid 一致；`target_keys > 0`；
  `unmatched_keys` 有序、数量等于 `failed` 且不与 entries 重叠；
  `pages/*.wikitext` 数 ≥ `parsed`，且每个 entry 的 pageid 有对应缓存文件。
- `catalog`：`field-catalog.json` 的 4348 条不变量（status/markers/authority/sources/ref
  可解析），summary 与三源重算一致，references 01/02 带 R/E/M 图例与表。
- `lookup`：子进程跑 `lookup.py` 四个用例——`--key Verses` 的 `key_summary.markers`
  为 `["R","E","M"]`、ModEnc documented、readers 非空、sources 含 retail/engine/modenc；
  `--key 043f40bc-g` 为 `["R"]` 且 `explanation_authority="none"`；`--missing --json`
  `count == 1815` 且每条 `official_retail=true`/`modenc.documented=false`；
  `--runtime-check --asset-exe <不存在路径>` exit 0 且 `runtime_check.status="unavailable"`。
- `sections`：子进程跑 `sections.py --selftest` exit 0；用临时 fixture 跑
  `--sections/--keys --json` 校验 count/行号；再读 `references/11-evidence-first-lookup.md`，
  块名单（`YURI`/`YURIPR`/`PTROOP`/`MindControl`/`SuperMindControl`/`MindControlE`/
  `VeteranSight`）零命中，保证通用文档不被具体单位名污染。

## 约束

- 解析器选择：本 skill 自带一套**无损**解析器（见 `ini_index.py` 顶部规则），
  不复用也不依赖 `tools/` 里语义不同的旧解析器；与旧工具的差异以
  `tools/check_ini.py` 的规则/报错为准。
- 只读零售 INI；不写回 `data/retail/`。`data/` 全部由 `.gitignore` 忽略，
  `data/index/`、`data/reports/`、`data/modenc/{pages,target-keys.json,flags.json,fetch-report.md}`
  是派生输出，可随时删除重生成；`data/modenc/page-index.json` 是采集元数据，由
  `collect_data.ps1` 维护。
- ModEnc 正文为 Public Domain，引用/派生结果必须署名 `https://modenc.renegadeprojects.com`；
  `flags.json` 与 `fetch-report.md` 都带 `license`/`attribution`。
- VERA20K 权威边界：本 skill 不重建运行时 INI 解析（运行时以 `asset ini-get`/`ini-type`
  为准）、不做资产解码（`asset art-for`/`render`/`parse-check`/`corpus-baseline`）、
  不做地图读写/渲染（`tools/veramap.py`/`build_maps.py`、VERA `src/map`/`map_render.py`）。
  `--runtime-check` 只转发 asset 的 JSON，不复制其解析逻辑。
- 阶段三的「读—改—写—回读」不在此实现；`lookup.py` 不提供写入。
