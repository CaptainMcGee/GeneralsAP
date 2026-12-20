# Tank Load and Lock UI Fixes

**Live check failed:** the new build stayed open but displayed a snapshot load
error and an empty world. See `Tank-Corrected-Snapshot-Load-Failure-2026-10-29.md`.
The source shutdown correction is not a complete save/load fix. Promotion and
badge appearance still lack live acceptance. No repeat launch is authorized.

**Latest launch request stopped before admission:** the corrected runtime/profile
was prepared, but a historical asset changed between preservation checks. No game
started. See `Tank-Corrected-Launch-Stopped-2026-10-29.md`; the source fixes and
linked candidate below remain intact, with live acceptance still pending.

October 29, 2026. Implemented offline on `codex/ap-framework-main-integration`
after Matthew said to proceed. No game/GUI, installation, playtest replacement,
combat-setting change or balance change occurred. The real save and natural
eight-root clear from the failed load attempt remain preserved.

## Load Transition

`GameLogic::clearGameData` previously treated any cleanup with a nonempty
command-line initial file as an application exit. Save loading uses that cleanup
for mission transitions and error recovery, so it can close the application
instead of continuing or showing a recoverable load error. The actual run exited
normally before its guard timeout; that was not a forced test shutdown.

Cleanup now has an explicit `quitInitialFile` argument, defaulting to true for
existing ordinary callers. Both cleanup paths in `GameState::loadGame` and the
save/load menu's failure cleanup opt out. Real exit requests are never cleared.
Global-data fields are not temporarily rebound across resets, which can delete
map override objects. Snapshot and post-process failures now log their phase.

This fixes a definite shutdown path, not proof that the preserved save completely
restores. A later live check must still establish a successful load, all surviving
camp roots and unchanged health scaling. The earlier zero-root tracking log can
occur before objects restore; it must not be guessed into a successful restore
or a separate diagnosed bug without evidence. No save file or serializer was
modified to force acceptance.

## Promotion Display and Lock Badge

Terra implemented the scoped UI changes at low reasoning, as requested.
Three promotion-rank menus now use the existing AP purchase/availability checks:
managed promotions cannot appear point-purchasable, pending permissions show a
lock, and the tooltip explains that they come through Archipelago. Native
script-disabled, hidden, prerequisite and point behavior remains in force.
No science, rank, point, grant, item or AP access rule changed.

A separate review caught that receiving permission is not the same as a science
already being granted. Final coloration follows actual `player->hasScience`;
receipt availability controls only the lock. This covers delayed reconciliation,
missing prior levels and other reasons a received promotion may not yet apply.

Unit/building locks no longer name a potentially missing `ArchipelagoLock.tga`
or overwrite the veterancy image. A separate resettable button flag draws a
small light padlock on a dark corner badge using native primitives in all three
renderer paths. Button creation/reuse/unlock clears it correctly. The reported
purple texture is consistent with the old missing-asset path; no screenshot or
GPU rendering acceptance is claimed. The new badge has no raster dependency.

## Verification and Build

Outputs: `build/archipelago/tank-load-fix-20261029-a/`.

- Exact dirty originals are preserved in `before/` and the separate
  `tank-ui-fix-20261029-a/` hash manifest and backups.
- Actual extracted old load/cleanup code fails the regression. Corrected code
  passes 26 native assertions, including successful/failed transitions, missing
  saves, real pending exits and legacy ordinary direct-map exit behavior.
- Final promotion loops/button state/drawing pass 217 native assertions and six
  focused Python checks across the two suites. Drawing checks inspect primitive
  bounds and state without initializing a renderer, window or audio device.
- All eight changed production callers compiled with fresh headers. A rejected
  first check omitted the required prefix include; its receipt remains. The
  corrected check retained that textual include without reusing stale PCHs.
- Independent review found the ownership-color issue above; its focused retest
  and updated real caller compile passed. Unchanged passing receipts were reused
  only after matching their source/fixture inputs.
- The established isolated builder linked all 1,082 build steps and the matched
  production bridge. The unchanged native policy qualification inputs still
  match; no admission rule was bypassed.
- The first package attempt selected a historical proposal whose helper pin was
  stale. That rejection is retained. Packaging against the current qualified
  proposal passed without regenerating content, placements or historical proof.
- Final checks verified 1,632 protected inputs, unchanged native save/log/check
  evidence and exact source/candidate/package hashes. Workers are terminal with
  empty owned jobs and no forced cleanup. Usage remained above the 20% reserve.

Candidate: `tank-load-fix-20261029-a/candidate/`.
Package: `tank-load-fix-20261029-a/package-v2/`.
Executable SHA256:
`78bdf1bd000952cd464934df8dc9ca43ff55d0aa2cc3f7e7b0d6f39b81fde3bf`.
Final receipt: `tank-load-fix-20261029-a/delivery.json`.

**Offline checks passed; candidate linked; inert package prepared; gameplay and
visual acceptance not tested.** No private player session or launch permission
was created for this build. Old candidate source locks remain historical, not
rewritten to describe the changes. Do not rerun either consumed Tank case.

Next authorized foreground check should focus on save/load and promotion/lock
appearance, with camp assistance/return still requiring confirmation. Preserve
the existing independent mission Hold/Win and promotion-earning evidence gaps;
this work does not qualify those rules or change Easy balance.
