# Tank Follow-Up: Next Check

**Corrected candidate available offline:** `Tank-Load-And-Lock-UI-Fixes-2026-10-29.md`
records the linked load/UI fix and inert package. It has no new player session
or launch authorization. Old ready-case pointers below must not be reused.

**Latest attempt consumed:** case `tank-mission04-a1200da4d49c` recorded all eight
Easy root kills, but closed during attempted save/load before timeout. No reload
pass or repeat launch is authorized. See `Tank-Natural-Clear-And-Load-Failure-2026-10-29.md`.
The previous ready-case pointers below are retained history, not current admission.

**Active unused case:** `tank-mission04-a1200da4d49c`. Current paths and verified
pins are in `Tank-Fresh-Ready-2026-10-29.md`. No launch is authorized yet.

**Case consumed:** `tank-mission04-dd930883a31b` ran once on October 29. Visibility
and mute were confirmed; no gameplay actions were reported and zero checks were
completed. Normal exit 0, no timeout or forced descendant cleanup. Keep its
records in `build/archipelago/tank-followup-live-20261029-a/`; do not launch this
case again. The procedure below is retained for a separately prepared fresh case
and later explicit approval, not permission to reuse the old plan.

## What This Check Is For

Verify one Easy camp in the combined AP game: nearby defenders help, retreating
defenders return normally, a real kill produces the correct check, and an actual
game save/load preserves it. This is not mission Hold/Win proof, a balance run,
or a server/reward test.

Nothing is authorized to launch by this card. Matthew must explicitly approve
the foreground check and be available to play. Review current ownership and the
launch path first, respecting Sky -> AP -> FURI priority. No computer input is
automated. The agent collects read-only file snapshots and runs the matched
local file bridge at agreed pauses; Matthew controls the army and save/load.

## The Prepared Case

- Unused case: `tank-mission04-a1200da4d49c`.
- Directory: `build/archipelago/tank-followup-next-20261029-b/packet/future-case/`.
- Plan: `player-case/launch-plan.json`.
- Air Force versus Tank; visible, windowed, private muted audio.
- Only AP receipt: Shared Rocket Infantry, sequence 0. Normal starting resources.
- Easy camp: eight Tank Red Guards near `(750, 1300)`.
- Medium and Hard camps exist, but do not fight them during this check.
- Exact executable SHA256:
  `9c0d32029edaedcd2a15c14d4dd025d2761f892ac1dbacf678ab6c8fa70e7a47`.

## Four Pauses

1. Before fighting: confirm the camp is visible and sensible, wait for the
   initial receipt, then capture `before_fight` with no completed roots.
2. Engage and withdraw: watch nearby defenders help and return without freezing,
   oscillating or chasing indefinitely. Then kill at least one root naturally;
   capture `after_kill` after the files settle. Any Easy root is valid.
3. Save and load using the actual game controls: confirm dead roots stay dead,
   surviving units retain sensible health/rank and health is not scaled again.
   Capture `after_reload`. Do not complete the mission.
4. At a settled pause, run the matched file bridge once and replay it once;
   capture `after_bridge_replay`. Compare exact root/location IDs and unchanged
   permissions, then use normal in-game Exit.

The existing helper and full instructions are in
`Tank-Remaining-Check-Preparation-2026-10-28.md`. Do not inject completions, edit
saves, add items/resources, substitute a synthetic trace or reinterpret matching
JSON as proof that gameplay happened.

## Limits and Stop Conditions

One launch only; no retry; ten minutes maximum. There is no configured memory,
CPU or numerical process-count cap. The owned Windows job contains the game and
its descendants. It is not a problem-detecting gameplay monitor: Matthew must
report black screen, noise, setup, targeting or pathing trouble and stop the test.

The launcher waits for normal exit. At timeout it terminates only the owned job,
waits up to ten seconds for the game, and settles remaining owned descendants
with a further five-second check. Job handles close with kill-on-close protection.
Reservation release requires exact matching ownership; never release a changed
or foreign reservation. Keep the attempt marker, consumed permit and all evidence.
An abruptly interrupted controller may leave a stale reservation to investigate.

The prior window-close request was not a reliable exit method. Use the game's
normal Exit control. If the four stages do not fit, retain partial evidence and
stop: do not extend the limit or reuse the consumed case. No playtest or normal
profile changes need restoring; the private profile and logs stay preserved.
