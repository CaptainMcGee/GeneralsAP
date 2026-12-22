# Tank Camp Guard Correction

October 26, 2026. Offline follow-up to the
[stopped combined-candidate check](Tank-Camp-Combined-Check-2026-10-25.md).
No game, browser, desktop automation, new launch authorization or simulation.
No changes to combat settings, authored content, camp placement, historical
results, the previous candidate/runtime or playtest installation.

## Cause And Change

The twelve identical startup warnings were two per unit, not twelve missing
enemies. The native guard machine begins in its inner attack state with
`INVALID_ID`, then passes through the outer attack state before idle. Both
states logged that expected initial absence as an unexpected null target;
the outer state also incorrectly named itself `AIGuardInnerState` in the log.
They now explicitly complete the untargeted entry without creating an attack.
A nonzero assigned ID that cannot be found still produces its warning. Valid
attack/enter behavior is unchanged; no enemy is fabricated or forced.

For version-3 camps, spawning assigns the authored shared center as the guard
anchor. Native guard return then tries to move each unit toward that one point,
even when the unit is already inside the authored defend area. The recorded
failed origins `(1434.084717,640.102539)`, `(1416.364990,849.559631)` and
`(1520.015991,703.842712)` are all inside the existing 375-unit defend circle
around `(1370.59984,731.44487)`.

Guard return now finishes without requesting a center path for registered
Foundry camp units already inside that circle, matching the spawner's existing
return-completion boundary. It then follows the existing guard-idle scan.
The center, spread, 375 defend radius and 500 chase radius are unchanged.
Outside-area units retain the original destination adjustment and native
return movement. Ordinary enemy armies and player guards retain their original
movement. Shared assistance, targeting cadence, weapons, stats, upgrades,
crushing and the leash policy were not edited.

Skipping move entry must also skip move exit: native movement cleanup touches
sound/path state and may set a final position. A per-return-state flag now
records whether native movement actually began. It resets on re-entry and
round-trips in version-2 guard-return snapshots; version-1 snapshots retain
their legacy moved-state interpretation. This is not a new AP data version or
a rewrite of player saves. Existing saves/results are never opened for writes.

## Focused Verification

Evidence directory: `build/archipelago/tank-guard-fix-20261026-a/`.
Exact dirty starting bytes of all four edited production files are in `before/`.

- Three Python checks pass, including a compiled console fixture containing
  the actual production methods, not rewritten stand-in decisions.
- The fixture passes 26 cases: untargeted inner/outer entry; real stale and
  valid targets; each recorded failed origin; center and exact defend boundary;
  outside return; inactive/non-camp/missing-area controls; null ownership;
  ordinary object/polygon guards; move cleanup/re-entry; and version-1/version-2
  snapshot handling. No rendering, audio device, real pathfinder or game runs.
- Three negative controls compile/run the preserved pre-fix inner, outer or
  return method instead. Each fails for its intended regression, so the tests
  distinguish the old behavior from the correction.
- `AIGuard.cpp`, `APCombatBehavior.cpp` and `AIStates.cpp` compile with the real
  Release compiler configuration and fresh headers (`/Y-`). Outputs are new
  objects only. Prior PCH bytes, linked candidate and runtime are not replaced.

The first fixture attempt omitted a stub type alias and failed before compiling
the game callers. That diagnostic was corrected in the new test fixture; its
failed receipt remains. A subsequent review added the outer-state and skipped-
move cleanup cases before the final source checks, rather than treating the
earlier narrower pass as complete.

## Compiler Worker Limitation

Final code tests and all three object compiles passed, but the compiler's owned
`vctip.exe` telemetry process outlived the bounded 30-second component wait.
The original worker then terminated only its own remaining helper and closed
all owned resources with an empty Job. Its receipt remains **incomplete**;
this is not an all-checks-passed or clean-process qualification claim.
Earlier failed/incomplete receipts are also retained. No global telemetry,
SDK, compiler, process policy or worker-cleanup setting was changed, and no
extra compiler retries were made solely to obtain a cleaner receipt.

`verification.json` records source-test/compile proof separately from that
process-qualification gap, plus the final protected-file comparison. The final
preservation worker has its own completion and empty-job receipt.

The final hash comparison covered 24,095 existing paths. Inside both project
worktrees, only the four intended production source files changed; settings,
authored content, prior candidates/runtime, all historical results and playtest
matched. The three new test/note files are separately hashed in the checkpoint.

The strict overall preservation worker returned failure because four **external
system PowerShell 7** files changed during this task: `pwsh.exe`,
`System.Management.Automation.dll`, `pwsh.deps.json`, and
`pwsh.runtimeconfig.json` under `C:/Program Files/PowerShell/7/`. No command in
this task installed, repaired or wrote those files. Their cause/owner is not
established here, and they were not reverted, re-pinned or tested by another
launch. The original failed preservation receipt is retained. The actual
verification host was Windows PowerShell 5.1, whose protected executable did
not change. `checkpoint.json` separates the successful project preservation and
source checks from the incomplete overall tool/process qualification. No
further compiler/build work was started after detecting the outside drift.

## Still Pending

This prevents the avoidable startup convergence and correctly distinguishes
an unassigned guard enemy. It does not prove every native terrain path is
reachable, nor does it certify assistance, retreat after leaving the camp,
combat, natural rewards or save/reload in the combined game. The legacy
protection-INI and initial save warnings from the previous attempt were not
changed or dismissed by this task.

The old combined executable does **not** contain this correction. A separate
candidate build, fresh source locks/private case and resolution of the recorded
compiler-worker qualification gap are needed before any newly authorized live
retry. Keep the consumed original case and all its evidence unchanged. No
full matchup run was started or approved here.
