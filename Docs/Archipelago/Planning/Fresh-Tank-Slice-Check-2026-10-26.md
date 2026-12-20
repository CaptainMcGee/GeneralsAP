# Fresh Tank Mission Check

October 26, 2026. Prepared offline in `codex/ap-framework-main-integration`.
No game, GUI, browser, audio device, server or simulation was started.
This document does not authorize a launch.

## Subsequent Attempt: Stopped on Black Screen

The later explicitly authorized visible/windowed attempt opened muted but black,
as reported by Matthew. The owned process was stopped without retry. The case
below is now consumed, not unused; its Rocket Infantry receipt was consumed and
no camp checks were recorded. Preserve the case, profile and attempt receipt.
Do not reuse or re-arm it. The preparation statements below describe the earlier
offline state, not current launch readiness.

The offline investigation and correction are recorded in
`Tank-Black-Screen-Offline-Fix-2026-10-26.md`. A corrected executable requires a
separate fresh case and fresh foreground authorization before any later test.

## Prepared Case

Use the new unused case at:
`build/archipelago/tank-slice-case-prep-20261026-a/case-v2/`.

- Game: `runtime/Game/generalszh.exe`, the verified combined candidate.
- Candidate SHA256: `20a550634a30629029f82a91122294a40c05ba36afdaca61f20c3ee583f091ed`.
- Private profile: `player-case/Profile/UserData/`.
- Reviewed description: `player-case/launch-plan.json`.
- Mission: Air Force versus Tank, `CHALLENGE_0` / `Mission04`,
  `Maps/GC_TankGeneral/GC_TankGeneral.map`.
- Exactly one test receipt: Shared Rocket Infantry, sequence 0, still unconsumed
  by the game. Completed checks and locations are empty.
- No medals, promotions, powers, upgrades, completed mission flags, free army,
  extra cash, production boost or forced power are supplied.
- Windowed arguments and private muted audio files are prepared. Live display
  and silence are not tested. No existing Options.ini or save was copied.

The private runtime has independent asset copies and no game userdata directory.
The separate unused profile is selected only in the reviewed arguments. Original
retail/playtest files, previous private cases and the verified source package
remain unchanged. Private retail files are not redistributable.

The same frozen profile and three proposed sites remain:

| Camp | Units | Purpose in this check |
| --- | --- | --- |
| Easy | 8 Tank Red Guards | Primary focus: setup, help/return behavior and one natural root kill |
| Medium | 4 Tank Hunters + 2 Battlemasters | Verify presence; not a required fight |
| Hard | 4 Emperors + 4 Helixes | Verify presence if safely observable; do not fight for this check |

There are 22 camp roots plus the existing Tank victory location. Each root has
its own stable check. Children, passengers and drones have no additional checks.
The first killed Easy unit can be any of its eight roots; never assume it must
be `u01`. Any additional natural kills must be accounted for individually.

## Later Foreground Procedure

1. Obtain fresh explicit foreground approval. Recheck the candidate, source
   locks, unused profile and current launch policy first. The current native
   background-only refusal remains unchanged; no permit, reservation, executable
   wrapper or automatic retry was created by preparation.
2. Confirm the correct Challenge mission, Air Force player and Tank enemy.
   Use the normal campaign path represented by the reviewed arguments, not a
   raw-file-only skirmish. Stop on a black screen, wrong side, missing starting
   buildings or unexpected input/audio behavior.
3. Confirm normal starting resources and manually build the normal base/force.
   Rangers are baseline; Missile Defenders require the single Rocket Infantry
   receipt and a finished Barracks. No laboratory army, budget, speed or money
   setting is applied. No optional promotion is needed for this check.
4. Approach the Easy site. Check the eight exact Tank Red Guards, ownership,
   positions, rank and frozen modifiers. Confirm ordinary Tank armies remain
   ordinary. Stop on missing roots, invalid placement or unexpected script control.
5. Engage one root and observe shared help and return behavior. Boundaries remain
   225 spread / 375 defend / 500 chase. Stop on stalls, oscillation or unsafe
   return. Do not adjust AI or radii during the check.
6. Aim for one natural root kill. Inspect the native committed progress and
   local bridge mapping for the corresponding unique root ID/location. Do not
   inject a completion or grant its reward manually. If more than one root dies,
   map every actual death rather than treating distinct kills as duplicates.
7. Save/reload within the same authorized attempt and confirm the check stays
   complete, surviving roots remain correct, stats are not applied twice and the
   Rocket Infantry receipt does not replay. Quit without winning the mission;
   no Tank victory, Tank medal or Boss completion may appear from quitting.
8. After exit, inspect the saved files with the existing console/file bridge.
   Pending checks may retransmit; rewards must not duplicate. This fixture has
   no AP server, so do not label local mapping as server acknowledgment.

The existing one-shot description limits a future approved attempt to ten
minutes and one launch. It has no automatic retry. Spawn-dump/observer flags,
if later needed, require separate review; none is present now. This is a wiring
and behavior check, not a camp-balance trial, Hold/Win qualification, full mission
playthrough or complete AP seed.

## Offline Verification

Preparation uses the existing archive, mission, geometry, private-audio,
profile-validation and one-shot preflight helpers. The new composer is
`scripts/archipelago_prepare_tank_slice_check.py`; its default is read-only and
it has no launch operation. Existing six-root preparers and launch refusal are
unchanged. The existing one-shot runner's read-only check accepts this case.

Five focused tests cover fresh identities without changing camp data, policy
binding, incorrect counts/IDs, refusal to replace an existing case, and rejection
of extra progress or entitlements. Actual matched file-bridge checks cover initial
preparation, receipt replay, wrong-seed output and unsupported combat data.
Verification uses disposable profile copies; the intended profile stays unused.

The first preparation was rejected because its new empty session omitted the
explicit `shuffled_optional` / `free-v3` bindings. The composer now binds these
only while creating a new profile; it does not migrate existing sessions or
relax the bridge guard. The rejected case and receipt remain in `case/` and
`prepare-worker/`. Only `case-v2/` is the prepared check.

Current receipts are beside the case in
`build/archipelago/tank-slice-case-prep-20261026-a/`:
`case-verification.json`, `tests-worker-v2/`, `verify-worker/`, and
`preservation-report.json`. Gameplay remains untested. No Foundry operation or
manual JSON authoring is required.
