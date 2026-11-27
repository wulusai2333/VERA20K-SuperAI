# PR draft（待审核，尚未提交）

- 仓库：`YuriPlanet/vera20k`
- base：`main`（`79faf0a24`，2026-11-24）
- head：`wulusai2333:fix/dead-aircraft-dock-reentry`（单提交 `0551950a7`，已推到 fork）
- 分支：<https://github.com/wulusai2333/vera20k/tree/fix/dead-aircraft-dock-reentry>
- 改动：2 个文件，+117 / −8（`fly_orders.rs` +30/−8，`receive.rs` +95 测试）

## Title

```
fix(aircraft): do not run the dock handshake for a dead aircraft
```

## Body

```markdown
## Summary

A destroyed aircraft that is still in the frame keeps entering the dock
handshake, so it and its airfield bounce `DOCKING` (0x0E) -> `HELLO` (0x02) ->
`NEED_TO_MOVE` (0x13) -> `MOVE_HERE` (0x12) -> `DOCKING` inside a single tick
until the simulation worker's stack is exhausted (`0xC00000FD`).  The fix stops
the handshake for a dead aircraft before any radio is sent.

## Why this is not retail behaviour

Retail clears `Object+0x90` when the ordinary death `UnInit`s the object inside
`ReceiveDamage`.  VERA defers that `UnInit` (documented as a VERA-only deviation
in `GameEntity::is_ai_alive`, src/sim/game_entity.rs), so the object stays in the
logic vector with its AI bit still set.

Native never lets a dead object reach `Assign_Destination`:

- `MissionClass::AI` (`0x005B3060`) gates the mission handler on IsAlive,
  the dispatch timer and Health > 0 (`0x005B306C..0x005B30A7`).
- `FootClass::AI` (`0x004DA53E..548`) re-reads `Object+0x90` after the Techno
  phase and returns before the locomotor Process; `AircraftClass::AI`
  (`0x00414DA8..DB0`) does the same.

Only the radio path can still re-target the object: the airfield answers
`NEED_TO_MOVE`/`MOVE_HERE` unconditionally (`0x0043C8A4..0x0043CA62`) and Foot
`MOVE_HERE` (`0x004D9139`) re-runs the class setter without checking the
receiver.  With Health 0 the airfield's `HELLO` is refused by `radio_hello`
("a dead receiver answers 0", `0x0065A8AD..0x0065A966`), so the contact can
never form and `holds_aircraft` never becomes true: the handshake cannot make
progress and repeats forever.

The merged #527 confirms the retail rule on the other side of this path: dock
slots ignore a crashing/destroyed aircraft.  No upstream issue or PR reports this
stack overflow.

## Reproduction

- 12-AI skirmish, large map, dense air combat: `0xC00000FD` after a few minutes.
- Deterministic headless capture (40 000 ticks, 7 AI) reproduced the ring; a
  local diagnostic depth bound (not part of this PR) printed the live state
  instead of crashing:

```
radio re-entry bound hit at depth 65 on message 14 from 24169 to 22384;
24169:ORCA  ... mission=7/-1 ammo=0 hp=0 alive=false limbo=false contacts=[-]
22384:AMRADR ... hp=600 contacts=[24476,23860,23541,-]
recent 24169->22384:14 22384->24169:2 22384->24169:19 22384->24169:18 (repeat)
```

- Symbolized minidump `vera20k.exe.4676.dmp`: ~3535 identical levels
  (~2.3 KB each) on the 8 MiB simulation worker stack, fault on the guard page
  (`can_load_query+0x382`).

## Fix

`src/sim/world/fly_orders.rs`, `aircraft_enter_destination`: after reading the
aircraft and the dock, if the aircraft is not alive, archive the dock and return
`Continue(Some(dock))` without transmitting.  A dead object has no radio peer, so
the handshake can only repeat the same state.

## Tests

```
cargo test -p vera20k-core --features tests-sim-p-s dead_aircraft   # 2 passed
cargo test -p vera20k-core --features tests-sim-p-s live_aircraft   # 1 passed
cargo test -p vera20k-core --features tests-sim-p-s radio           # 47 passed
cargo test -p vera20k-core --features tests-sim-p-s docking         # 88 passed
cargo test -p vera20k-core --features tests-sim-p-s aircraft        # 180 passed
```

`dead_aircraft_does_not_send_docking` and `live_aircraft_opens_the_dock_handshake`
use the same ORCA-next-to-helipad fixture (Health 0 vs 200) and assert on the
radio transcript: no `0x0E` from the dead one, still `0x0E` from the live one, so
the dead assertion cannot pass by never sending radio.  Before the fix the dead
fixture re-entered the handshake within milliseconds.

## Behaviour change and risk

- Only objects with Health <= 0 are affected; live docking, reload and repair
  paths are untouched, and the live message sequence is unchanged.
- No new state, no timing change.
- A dead object may still fall through to the Foot setter / pad-departure code
  after the archive; the guard removes the `DOCKING` handshake, not every radio
  send.

## Follow-up (for review, not in this PR)

The same deferred-alive state can re-target a dead receiver through Foot
`MOVE_HERE` (`receive.rs`, `0x004D91E1`) or through `Foot AI`'s
`object_alive()` gate (`object_turn.rs`, `0x004DA53E`), which still reads the
deferred bit.  A receiver-side aliveness gate, or gating that Foot AI entry on
`is_ai_alive()`, would remove the whole class of dead-object radio loops.  This
PR keeps the change minimal and targeted; happy to extend it if you prefer the
deeper fix.
```

## 提交命令（审核通过后才执行）

```powershell
gh pr create --repo YuriPlanet/vera20k --base main `
  --head wulusai2333:fix/dead-aircraft-dock-reentry `
  --title "fix(aircraft): do not run the dock handshake for a dead aircraft" `
  --body-file "F:\Games\VERA20K-SuperAI\docs\pr-body-dead-aircraft-dock.md"
```

## 审核要点（请你确认）

1. 是否接受“窄修复”（只挡握手）而不是“深修复”（改 Foot AI 的 aliveness 门）——深修复改动面更大。
2. 是否在 PR 里公开 `vera20k.exe.4676.dmp` 的符号化细节（不含 45 MB 文件）。
3. 是否同意 English-only 的 PR 描述（仓库 issue/PR 均为英文）。
