# Tank Pathfinder Event Observation

Follow-up: `Tank-Pathfinder-Lifecycle-Check-2026-10-26.md` records additional
native XP/lifecycle hooks, twelve focused tests and the clean eight-caller syntax
check. The pending-check statements below describe the preserved earlier
checkpoint, not the latest source-check status. Runtime acceptance remains open.

This is offline source preparation, not a game result, approved mission route,
launch permit, or evidence of a reachable promotion. No game, GUI, browser,
server, combined build, deployment or playtest installation was started.

## Observations Added

The existing isolated fixture and its six receipts remain unchanged. When its
strict observer context is active, `Object::scoreTheKill` now samples the local
player immediately before and after the existing `addSkillPointsForKill` call.
Each pair records the actual killer and victim IDs/templates, victim owner,
under-construction state, registered-spawn flag, check ID, and existing rank/XP/point state.
It does not award points or change the call. The observation covers only kills
that reach that existing native scoring call; other XP changes or kills excluded
earlier by engine rules are not automatically attributed. Empty template names
or missing victim owners remain unknown, not guessed.

The existing script-action dispatch also records that victory, defeat, or quick
victory was invoked. That is an observed action only: debugging or other script
paths could invoke the same action. It is not proof of normal final mission
completion, AP reward delivery, normal process exit, or independent Hold/Win.
The recorder retains its exclusive file, bounds, context checks, reset refusal,
and no-completion-marker behavior. No AP mission or earned promotion rule is
activated by these observations.

Recorder rows use schema 2. The read-only inspector still accepts schema 1,
validates paired scored kills and script actions, and reports interruptions.
It continues to set `evidenceQualified`, `completeRunVerified`, and
`killAttributionVerified` false. This remains true even with a matching kill
pair and a victory action: neither a complete XP ledger nor a normal lifecycle
has been established. Synthetic tests are not game observations.

## Compiler Helper Finding

The prior `state-syntax-worker-final` receipt identifies compiler PID 41164,
parent 48752, executing the pinned Microsoft x86 `cl.exe`; the compiler exited
0 without timeout. Its owned child PID 49908, parent 41164, was
`...\\Hostx64\\x86\\vctip.exe`, identified by its version metadata as
Microsoft's compiler/tools experience data uploader. It remained in the owned
job after the compiler ended; the existing worker's two-second descendant grace
expired, so the worker terminated the owned job and correctly marked the overall
receipt incomplete. Ownership closed and the job reached zero processes.
The separate dispatch receipt shows the same root-success/descendant-cleanup
pattern. `VSCMD_SKIP_SENDTELEMETRY` and `VS_TELEMETRY_OPTOUT` did not prevent
the observed child in that attempt. The telemetry process is external compiler
behavior, not an established bug in project completion tracking. No cleanup
rule, compiler installation, system setting, or prior receipt was changed.

Do not rerun the same compiler command expecting a different result. A minimal
future native check needs a separately reviewed headless compiler route whose
entire owned process tree exits naturally within its existing limit; retain
root/child executable, PID, parentage, exit, and cleanup receipts. A compiler
exit 0 followed by forced descendant cleanup remains an incomplete worker check.

## Checks and Open Gates

Seven focused inspector/source-contract tests passed under the audited console
worker with no timeout or forced cleanup; the three earlier fixture tests were
not rerun. Pre-edit copies of the changed dirty files and all earlier receipts
are preserved under `build/archipelago/tank-pathfinder-events-20261026-a/`.
The new native source has not been compiled or executed in this pass; Python
source assertions cannot establish native ABI, output correctness, or gameplay.
No real event has been recorded.

Still required before a game proposal can be called ready: a clean focused
native/component check; complete XP-event and normal-exit/lifecycle coverage;
actual receipt/session/map and save identity validation; and separately
authorized isolated candidate/profile preparation and a reviewed launch path.
The earlier Tank camp path/guard warnings also remain live-only. Do not qualify
the XP path, hold duration, victory condition, or authored rules from this work.
