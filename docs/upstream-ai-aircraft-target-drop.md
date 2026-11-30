# 提案：AIAircraftTargetDrop（drop-only，未实现）

状态：**未实现**。`AIAircraftLocalThreat` 已在 2026-11-29 从本地 main 回滚；本文件保存修正后的设计，
等确认后再动引擎源码，避免再次偏离「不覆盖 INI 编队目标」的原意。

## 为什么回滚

现实现（`src/sim/world/techno_ai/aircraft_local_threat.rs`）每 16 帧在「当前目标距离 > 自身
`Threat_Range`（`GuardRange=`，没写则回退武器射程）」时，用 `greatest_threat_represented`（mask `0x39`）
扫描最近的地面威胁并**覆盖**当前目标。120 户混战里前线上全是单位，于是编队脚本指定的战车工厂/敌方基地
目标被前线部队截胡，`aimd.ini` 的小队配置实际失效。

原意只有「不要盘旋」：目标被 `GetFireError` 判 `Cant/Illegal` 时清除它，让 `Mission_Attack` 退出，
重选按队伍脚本的 mission target 走（`src/sim/team_script_vm/team_ai.rs:311-322`：目标消失而 mission
target 还在时，下一次 team update 会重新取 mission target），而不是就近抓一个威胁。

## 修正设计（drop-only）

- **键**：`[General] AIAircraftTargetDrop=`，默认 `no` = 零售；只在 mod/地图显式开启时生效。
- **逻辑**：仅电脑方、`Mission_Attack`、持有实体目标的飞机；每 16 帧（`0x006FA472`）用
  `GetFireError` 探测当前目标；`Cant`/`Illegal` → `assign_target_represented(id, None)`。
  **不扫描、不安装、不替换**任何新目标；可攻击的目标一律不动（远处建筑 + 近距离单位也不换）。
- **重选**：清空目标后 `Attack` 退出，重选交给 team AI 的 mission target（即 INI 编队意图）。
- **改动点**：
  - `src/sim/world/techno_ai/aircraft_local_threat.rs`：删 `local_threat_radius`、
    `greatest_threat_represented` 扫描、`assign_target_represented(Some(found))`；保留 held-target
    的 `GetFireError` 探测与清除。
  - `src/rules/ruleset/general.rs`：字段/默认/读取/两处字面量改名为 `ai_aircraft_target_drop`。
  - `tools/build_mass_skirmish.py`（与 `tools/build_mod.py`）：写新键；重建 `rulesmd.ini`。
  - `docs/ai-aircraft-local-threat.md` 改写为 drop-only；mod `CHANGELOG.md` 同步。

## 测试清单

- `Cant`/`Illegal` 目标 → 被清除，`Attack` 退出而非 4→4 重试；
- 可攻击目标 + 近距离单位 → 目标保持不变（不再就近改打）；
- key off → 保持零售的 4→4 / 1→10→1 循环；
- 清空后 team update 取回 mission target（或至少不再无限重试）。

## 英文 issue 草稿（drop-only 版，待提交）

> **Title:** `Add VERA [General] AIAircraftTargetDrop=: clear an aircraft's un-fireable Attack target`
>
> ## Motivation
>
> Computer aircraft can hold a target `GetFireError` answers `Cant`/`Illegal` for and retry
> `Mission_Attack` forever (`4 -> 4` in range, `1 -> 10 -> 1` with no fire location). The Ares
> `TechnoClass_Update_ZeroOutTarget` hook (`0x10056D80`, hook `0x6FA4C6`) skips the common
> sixteenth-frame Illegal/Cant drop for an `Aircraft`, so retail leaves the plane circling a target
> it can never shoot.
>
> ## Implementation
>
> - `[General] AIAircraftTargetDrop=`, default `no` = retail.
> - Every sixteenth frame (`0x006FA472`), a computer house's `Aircraft` on `Mission_Attack` probes its
>   held entity target with `GetFireError`; on `Illegal`/`Cant` the target is cleared, so Attack exits
>   instead of looping. No scan, no replacement target is installed.
> - Re-targeting stays with the team script: when a member's target goes while the mission target
>   remains, the team takes the mission target up again on its next update. Cell targets, human owners,
>   attack-move and mission-only planes are skipped.
> - Scope: an Ares-only residual; key off keeps the retail loop exactly.
> - Docs: `docs/ai-aircraft-target-drop.md`. Test: `aircraft_target_drop`.
>
> ## Limitations and follow-ups
>
> - Three older frame-level tests written for the previous "local threat" version need rewriting for
>   this drop-only rule.
> - Not yet observed in a live mass-air battle on this branch.
>
> ## Testing
>
> - `test -p vera20k-core --lib aircraft_target_drop` — key-off loop and key-on drop.
> - `test -p vera20k-core --lib target_scan` — 5 passed.
>
> ## Request for feedback
>
> - Would you accept this as a narrower VERA key than the earlier `AIAircraftLocalThreat` proposal?
> - Should the drop also run for non-Ares rules (where the common drop already clears the target)?
