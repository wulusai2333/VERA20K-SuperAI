# 11 · 证据优先查询（单位/武器数值）

> 目标：把“查一个单位”从“扫全库”变成“列证据 → 一次抽取 → 够用即停”。
> 本文只给流程与占位符，不给具体游戏数值；具体值由 `<INI_PATH>` 现场抽取。

## 30 秒入口

1. 先写清单：`<SECTION_LIST>` + `<KEY_LIST>` + `<SOURCE>`。
2. 一条命令抽取：`<SKILL_DIR>\scripts\sections.py`。
3. 只对 `<DIFF_TARGET>` 做一次对照；不三份副本全读。
4. 能回答用户问题即停；补充项放一行 `<NOTES>`。

## 1. 证据清单（先写，后开工具）

- 数据源：`<INI_PATH>`
- 目标节：`<SECTION_LIST>`
- 关键字段：`<KEY_LIST>`（至少包含 `<PRIMARY_KEY>`、`<SECONDARY_KEY>`、`<ELITE_KEY>`、`<RANGE_KEY>`、`<SIGHT_KEY>`、`<LIMIT_KEY>`）
- 全局倍率：`<GENERAL_SECTION>` 的 `<RANK_MULTIPLIER_KEY>`
- 显示名：`<CSF_KEY>`
- 对照源：`<DIFF_TARGET>`

清单之外的内容不读；清单之内的一次取完。

## 2. 一次抽取

```powershell
python <SKILL_DIR>\scripts\sections.py `
  --file <INI_PATH> `
  --sections <SECTION_LIST> `
  --keys <KEY_LIST>
```

需要机器可读时加 `--json`；只想看节名/行号时加 `--list-sections`。

- 解析复用 `ini_index.py` 的无损规则：重复节/重复键保留、行内 `;` 注释剥离、行号 1-based。
- 默认大小写不敏感；`--exact` 改为大小写敏感。
- 无命中退出码 0，打印 `no matches`；参数错误/文件不可读退出码 2。

## 3. 单一源 + 一次 diff

- 权威源：`<SOURCE>`（通常是正在运行的那份产物或零售快照）。
- 对照源：`<DIFF_TARGET>`；只做一次 diff，确认没有被改过。
- 不要同时整读“零售 / 模组 / 已安装”三份；三份一致时，后两份只是重复开销。
- 只有“怀疑安装落后于仓库”时，才查第三份。

## 4. 星级规则（射程为什么常常不变）

- `<ELITE_KEY>` 存在 → 3★ 可能换武器；`<RANGE_KEY>` 以 `<ELITE_WEAPON_SECTION>` 为准。
- `<ELITE_KEY>` 不存在 → 0★/1★/3★ 共用 `<PRIMARY_KEY>`；星级只改 `<RANK_MULTIPLIER_KEYS>`（伤害/射速/速度/装甲/视野）。
- `<RANK_MULTIPLIER_KEY>` 为 0 或空时，连视野也不随星变。
- 显示星级与内部档位不一定一一对应；先确认 `<RANK_LABEL>` 与 `<RANK_LEVEL>` 的映射，再写表。

## 5. 输出模板

| 单位（显示名） | 内部 ID | `<RANK_0>` | `<RANK_1>` | `<RANK_3>` | 备注 |
| --- | --- | --- | --- | --- | --- |
| `<UNIT_NAME>` | `<UNIT_ID>` | `<VALUE_0>` | `<VALUE_1>` | `<VALUE_3>` | `<NOTES>` |

表格后附证据行：`<FILE>:<LINE>`（每个值至少一条）。

- 值必须带单位：`<UNIT_OF_MEASURE>`（如格）。
- 同一单位有主/副/部署武器时，分行写，不混在一个单元格。
- 未确认的假设写进 `<NOTES>`，不要写成事实。

## 6. 停止条件与反模式

**停止条件**：用户问的“几种 / 各自多少 / 随星变不变”能回答，就停。

**反模式**：

- 整读 `<INI_PATH>`（超过约 200 行就该用抽取）。
- 无上限 grep：先 `--count`/`-l`，再决定取多少。
- 为了确认显示效果去读引擎源码；先查 `<RANK_LABEL>` 映射与 `<CSF_KEY>`。
- 三份副本全读；先一份 + 一次 diff。
- 把“顺手多查”当严谨；补充项只写一行 `<NOTES>`。

## 7. 状态

draft。本文只给流程与占位符，不含具体游戏数值；具体值以 `<INI_PATH>` 的现场抽取为准。
