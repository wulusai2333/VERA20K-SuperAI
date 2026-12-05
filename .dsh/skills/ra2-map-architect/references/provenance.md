# 许可与来源边界（provenance）

> 本页是原创归纳与索引，不转载上游原文；原文见下列文件与 commit。
> 三句话：本仓库与 VERA20K 同协议（GPLv3 + 附加条款）；上游引擎/文档另见其 LICENSE-GPL 与 LEGAL.md；lzokay 是 MIT 依赖。
> 引用格式统一为「文件:行或文件#小节」；外部 checkout 的路径按本机为准。

## 1. 本仓库：GPLv3 + 附加条款

- 根 `LICENSE`：GPLv3 全文，与 `<VERA20K-src>\LICENSE-GPL` 文本一致（行尾按本仓库 `.gitattributes` 归一为 LF）。
- 附加条款：`LEGAL.md`（不得商用、不得误标来源、不授予商标权、联机规则）。
- 版权与第三方声明：`NOTICE`（粉丝数据边界、VERA20K 商标与无隶属、lzokay MIT）。
- 覆盖范围：Python 工具与 `docs/` 文档按 GPL-3.0-or-later（`README.md`「许可」段）。
- 例外：`mod/`、`maps/`、`previews/` 是 EA 粉丝数据/游戏美术渲染，不因 GPL 而重新授权（`NOTICE` 第 1 段）。

## 2. VERA20K：GPLv3 + LEGAL 附加条款

- GPLv3 全文：`<VERA20K-src>/LICENSE-GPL`（第 1–4 行）。
- 使用条件：`<VERA20K-src>/LEGAL.md`（第 5–9 行）（只在 GPLv3 + 附加条款下复制/修改/分发）。
- 附加条款：`<VERA20K-src>/LEGAL.md`（第 69–77 行）（不得误标来源；许可不授予商标权）。
- 本机快照 commit：`2cf01e99063686e26efb3a92b6b790acaa60e9a0`（`data/vera20k/engine.json:2-5`，generated_at 2026-11-30）；快照会漂移，重查 `git -C <VERA20K-src> rev-parse HEAD`。
- 商标：VERA20K™ 归 Halvor Nikolai Rusten（`<VERA20K-src>/LEGAL.md`（第 46–49 行））；本仓库非官方、无隶属（`NOTICE` 第 2 段；`LEGAL.md` 的「The VERA20K name」）。

## 3. 本地快照与数据：不进仓库

- `.gitignore` 忽略 `.dsh/skills/ra2-yr-vera20k-ini/data/`；`git ls-files data` 计数为 0。
- 快照只作参考，不入库、不再分发（`LEGAL.md#upstream-vera20k`）；内容含 VERA docs 本地副本（`data/vera20k/engine.json:23-31` 记录拷贝数量与来源目录）。
- 零售 `.mix`/提取 INI/美术/音频不提交（`LEGAL.md#fan-data-mod-and-maps`）；本仓库不含原始二进制游戏资产（`NOTICE` 第 1 段）。

## 4. 外部工具：只调用，不 vendoring

- `vera20k.exe`/`asset.exe`/`map_render.py`/`scale_map.py` 按绝对路径调用，不复制进仓库，文档标 GPL。
- 例：`tools/check.py:30-39` 在游戏目录用 subprocess 调 `vera20k.exe --probe`。
- `lzokay` 是 MIT 依赖：`tools/requirements.txt:1`、`tools/veramap.py` 的 `import lzokay`（本机 2.1.0，`License-Expression: MIT`）。
- 若确实要连上游代码一起复制进仓库（此前按「MIT 隔离」处理）：现在两边同为 GPLv3，不再需要目录隔离，但仍必须保留上游版权/许可声明、注明来源与改动，并先取得用户明确批准（`LEGAL.md#additional-terms`）。

## 5. mod/ 与 maps/：粉丝衍生数据

- `mod/`、`maps/` 是 YR 粉丝数据；游戏、规则、美术、地图格式归 Westwood/EA（`NOTICE` 第 1 段）。
- `mod/MassSkirmish/*.ini` 是生成物、不是手写源（`AGENTS.md`）；`maps/*.yrm` 是引用游戏美术的 INI 地形/触发器数据（`LEGAL.md#fan-data-mod-and-maps`）。
- 仅限非商业、需合法拥有游戏；不销售、不冒充原作（`NOTICE` 第 1 段）。

## 6. 提交/发布前自检

- [ ] `git ls-files data` 为空；无 `.mix`/零售提取 INI
- [ ] `LICENSE` 仍是 GPLv3 全文；`LEGAL.md` 附加条款未被删改；`NOTICE` 仍含商标/无隶属/粉丝数据声明
- [ ] 新文件没有上游 GPL 头、Rust `//!` 代码块或 VERA 长段原文
- [ ] 引用上游只给「文件:行 + commit」，不贴原文
- [ ] 若引入上游代码：保留其版权/许可声明、注明来源与改动 + 用户批准

## 7. 边界速查

| 事项 | 结论 | 依据 |
| --- | --- | --- |
| 抄/翻译 VERA Rust 代码 | 需保留版权/许可声明并注明来源，且先获批 | `LEGAL.md#additional-terms` |
| 复制 VERA docs 原文进仓库 | 禁止；快照只本地 gitignored | `LEGAL.md#upstream-vera20k`；`.gitignore` |
| 调用 vera20k/asset/render 工具 | 允许（不 vendoring） | `tools/check.py:30-39` |
| mod/maps 数据 | 粉丝衍生、非商业、不冒充原作 | `NOTICE` 第 1 段；`LEGAL.md#fan-data-mod-and-maps` |
| 使用 VERA20K 名字 | 可如实说明「基于/兼容」，不得冒充官方 | `LEGAL.md`「The VERA20K name」；`NOTICE` 第 2 段 |
| 零售资产 | 不提交、不再分发 | `LEGAL.md#game-files`；`NOTICE` 第 1 段 |
| 商用本仓库代码 | 不允许（项目要求，非 GPL 限制） | `LEGAL.md#commercial-use-of-the-code` |
