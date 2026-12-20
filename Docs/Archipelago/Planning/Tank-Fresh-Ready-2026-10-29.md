# Fresh Tank Case Ready

**Consumed, not ready to rerun:** Matthew cleared the Easy camp; all eight natural
kills mapped correctly through the local bridge. Attempting save/load then closed
the game before the time limit. See `Tank-Natural-Clear-And-Load-Failure-2026-10-29.md`.
The original readiness facts below are historical. Preserve this case and save;
do not re-arm it or mark reload accepted.

October 29, 2026. Matthew authorized resolving the texture-archive discrepancy.
The differing original archive was backed up and verified before restoring the
exact protected bytes from the independent private copy. No gameplay, combat
setting, authored logic or historical result was changed. No game/GUI launched.

## Repair

`build/archipelago/tank-texture-repair-20261029-a/repair.json` records the exact
before/after hashes, original metadata and backup path. `TexturesZH.before.big`
retains the differing archive (222,753,036 bytes), verified and read-only.
The repaired playtest archive matches its original saved SHA256:
`aa975400abd70e45e13eacf4ab22505ea322941dfc492097c68245cd35d4b791`.
No other playtest file was written. The cause of the one-bit difference remains
unknown; restoring the exact expected file does not establish a hardware fault.
The rejected preparation and comparison receipts remain unchanged.

## Active Unused Case

- Case: `tank-mission04-a1200da4d49c`.
- Directory: `build/archipelago/tank-followup-next-20261029-b/packet/future-case/`.
- Plan: `player-case/launch-plan.json`.
- Packet: `build/archipelago/tank-followup-next-20261029-b/packet/packet.json`.
- Candidate SHA256:
  `9c0d32029edaedcd2a15c14d4dd025d2761f892ac1dbacf678ab6c8fa70e7a47`.
- Plan SHA256:
  `aaecb19e12bafe580eac947560915e34d2ce4e96653d2d09ab47a5ede4bc8ff3`.
- Slot SHA256:
  `1bea94a4c461b33228486c6f4a3dbb011941dfdf4ab8c8da84e4f4686cb8bbe9`.

The same existing preparers produced a new seed/nonce and independent runtime
and profile. Exact root IDs/loadouts remain unchanged: eight Easy, six Medium,
eight Hard. Only Shared Rocket Infantry receipt 0 is present, with no progress,
promotions, upgrades or medals. Private mute settings and the reviewed visible,
windowed, one-launch, ten-minute plan are unchanged. There is no native save,
attempt result, reservation marker or launch authorization for this case.

## Verification and Next Step

The fresh profile passed the actual matched local file bridge and complete
preflight. Final checks verified 1,632 protected inputs, including the original
1,277 pins, consumed attempt/live records, and the repair backup. Recorded old
case inventories match. No old receipt or baseline was rewritten. Both bounded
console jobs finished successfully with closed owners, empty jobs and no forced
termination. Receipts are in `tank-followup-next-20261029-b/ready.json`,
`prepare-worker/`, and `packet/future-case/profile-worker/`.

The old case `tank-mission04-dd930883a31b` remains consumed and must not run again.
Use `Tank-Waking-Test-Card-2026-10-29.md` for the human-controlled procedure with
this new case. A fresh explicit foreground request and current slot review are
still required. Repair/preparation is not permission to launch. Camp behavior,
natural kill and actual game save/load remain untested.
