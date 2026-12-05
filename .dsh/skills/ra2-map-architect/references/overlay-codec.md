# OverlayPack/OverlayDataPack：格式事实与 clean-room 边界

> 证据约定：`VERA-DOC` = `.dsh/skills/ra2-yr-vera20k-ini/data/vera20k/docs/map-format.md`（本地快照，gitignored）；
> `MAPFMT` = `docs/map-format.md`；`VERA` = `<VERA20K-src>\src`（GPLv3）。
> 本页只做原创归纳；上游原文与实现不在此复制。每条结论后是「文件:行」。

## 1. 先回答「为什么不能抄」

- VERA20K 引擎与文档是 **GPLv3 + LEGAL.md 附加条款**（`<VERA20K-src>/LICENSE-GPL`（第 1–4 行）；`<VERA20K-src>/LEGAL.md`（第 5–9、69–77 行））；本仓库同样按 **GPLv3 + 附加条款**分发（`README.md`「许可」段、`LEGAL.md`）。
- 两边同协议后，许可证冲突不再是障碍；剩下的约束是**来源不得误标**：照抄或逐行翻译仍要保留版权/许可声明、注明来源与改动（`LEGAL.md#additional-terms`）。
- 但 clean-room 仍是默认做法：只按**格式事实**独立实现，避免把上游实现与本文档表述混在一起；确实要移植时先取得用户明确批准。
- 当前不新建 overlay codec。

## 2. 布局事实

- 两个 pack 各一字节/格：`[OverlayPack]` 存类型（255=无），`[OverlayDataPack]` 存 frame/值（`VERA-DOC:47-48`）。
- 布局只看 `Size` 的宽+高：≤512 → 512×512，格索引 `ry*512+rx`；513–1024 → 1024×1024，`ry*1024+rx`；300×300 也用扩展布局（`VERA-DOC:37-45`）。
- 一幅图最多 255 种 overlay（`VERA-DOC:52`）。
- 引擎写回同样按 cell grid 选 side，逐格写 id/frame（`VERA\map\map_export.rs:179-201`，只引行为）。

## 3. 编码事实

- 格式：base64 文本、按编号行存放；解码后是 LCW 压缩块（`VERA-DOC:47-49`）。
- `NewINIFormat=4`；VERA 不读两字节类型，`NewINIFormat=5` 的 pack 会被整体丢弃（`VERA-DOC:49-51`）。
- 单值/单行上限 512 字节（`MAPFMT:139-140`）；超过就拆行。
- LCW 是 Format80 系压缩（`VERA\util\lcw.rs:1-4` 的模块说明；实现细节按 clean-room 自行实现，不抄）。
- 对照：`[IsoMapPack5]` 用 LZO，不是 LCW；别把两者的块格式混用（`MAPFMT:142-150`）。

## 4. clean-room 操作规则

1. 只读格式描述/行为：`VERA-DOC:32-56`、`VERA\map\map_export.rs:179-201`（只看行为，不抄代码）。
2. 不打开/复制 `VERA\util\lcw.rs`、`VERA\map\overlay.rs` 的实现去逐行翻译。
3. 独立写解码/编码，并用自己的测试向量做 round-trip（对已知 pack 读入→写出→再读）。
4. 若必须 vendoring/移植：保留版权/许可声明、注明来源与改动，并先取得用户批准（本仓库已与上游同为 GPLv3，不再需要与 MIT 代码隔离）。
5. 记录来源：commit hash 与快照时间见 `provenance.md`。

## 5. 什么时候才需要实现

- 需要程序化生成/修改矿石、道路、围墙、铺装时；仅删除 overlay 或只读不需要新 codec。
- 实现前先问：能否用现成 `tools/veramap.py`/地图工具完成？能就不写。

## 6. 自检

- [ ] 布局按 `Size` 选，不按矿的位置
- [ ] `NewINIFormat=4`，无两字节类型
- [ ] 255=无 overlay；id 与 frame 分两个 pack
- [ ] 没有复制 GPL 实现/文档原文
- [ ] 若移植：GPL 目录 + NOTICE + 完整源码 + 用户批准
