# Tank Camp: First Combined-Candidate Attempt

October 25, 2026. Matthew explicitly requested one visible, windowed, muted Tank
camp check and instructed stopping on problems. The existing one-shot case was
used once. No browser, AP server, full matrix, playtest replacement or automatic
retry. No combat settings, authored data or game source were changed.

## Attempt And Observed Progress

Evidence: `build/archipelago/tank-visible-check-20261025-a/`.
Existing runtime/case: `build/archipelago/tank-combined-prep-20261025-a/`.

The preflight rechecked 24,046 protected paths with no starting drift, confirmed
no existing Generals process/reservation, and validated the exact combined
candidate, source locks, external private profile and mute files. The reviewed
Windows PowerShell 5.1 wrapper used a fresh exact current-request permission.
The wrapper/native guards, one-attempt limit, 600-second bound, owned-job cleanup
and prohibition on retries were not changed. Process-local bytecode/module-cache
output controls did not alter permissions or existing files.

Native logs establish:

- The windowed render-device path was selected at 800x600. The startup proceeded
  into `CHALLENGE_0`, Air Force general index 0 versus Tank on `GC_TankGeneral`.
- The real native code consumed receipt sequence 0, applied Rocket Infantry and
  wrote state/outbound files under the external private profile. No progress
  was fabricated. Both completed checks and locations remained empty.
- Version-3 seeded configuration selected one camp and six roots. All four
  `Tank_ChinaInfantryTankHunter` roots and both `Tank_ChinaTankBattleMaster`
  roots spawned, preserving `cluster.tank.c00.u01` through `u06`.
- The engine fitted the complete camp at the proposed `(1370.6,731.4)` center,
  spread 225, with no skipped roots.

No desktop automation, screenshots or video were used. Actual visual quality
and silence are not independently certified by these file observations.

## Stop Reason

The log reported `Unexpected null nemesis in AIGuardInnerState` during camp
spawning and multiple `FindHierarchicalPath failed` messages starting at camp
unit positions. This is enough to withhold placement/guard-behavior acceptance.
The exact cause is not established; do not change radii, stats or movement rules
based on these messages alone.

Following the stop instruction, terminated only the exact private game after
matching its executable, creation time, Python parent and current consumed
permission/reservation. No unrelated process was targeted. Native attempt PID
51024 lasted 82.578 seconds and recorded exit 123, the deliberate stop code,
not a reported spontaneous crash. The original launcher observed the nonzero
exit, preserved its attempt receipt, removed only its owned reservation and
refused automatic retry. The one-shot case is now used and must not be reset.

Two additional log entries remain for offline review: the legacy protection
registry INI was not found, and an initial exclusive-temporary-save creation
failed before later saves succeeded. Neither is resolved or dismissed here;
the registry message alone does not prove the embedded Foundry profile was
missing. No changes or additional launches were attempted.

## Preserved Evidence And Limits

`native-records/` contains copied native logs, the original one-shot/attempt
receipts and private profile state. `native-capture.json` records source/copy
hashes and relevant exact log lines. The final `verification.json` compares
protected inputs, historical results and playtest, lists new/changed private
runtime files, and checks that no game or owned reservation remains. Its final
console worker has a separate completion/empty-job receipt.

The final comparison passed across all 24,046 protected paths: no unexpected
changes and no added/removed playtest files. No Generals process or owned
reservation remains. The only changed pre-existing file was the disposable
private `Options.ini`: the engine sorted the existing zero-volume entries and
added `IdealStaticGameLOD = Low` and `StaticGameLOD = Low`. All five volumes
remain zero. This private file and its resulting hash were captured, not reset;
combat settings, authored logic, historical results and playtest are unchanged.

The consumed authority record and consumed marker are retained, not repurposed.
Private runtime logs/state are new evidence, not authored requirements or
combat-balance results. The private test profile is not a player save and has
not been copied into playtest.

Natural camp kill/check delivery, assistance/leashes, actual loadout/stat
inspection, ordinary player command behavior, save/reload and duplicate-reward
prevention remain **unverified in this combined game**. Next useful work is
offline investigation of the guard/pathfinding messages before requesting a
freshly prepared and separately authorized retry. No full matchup run is ready
or started on the strength of this attempt.
