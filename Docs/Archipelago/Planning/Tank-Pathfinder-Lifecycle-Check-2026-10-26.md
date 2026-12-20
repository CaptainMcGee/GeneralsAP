# Tank Pathfinder Recorder: Offline Check

No game, GUI, browser, server, deployment, playtest replacement, or combined
candidate was launched. Combat settings, authored requirements, original fixtures,
and prior results remain untouched. This supersedes only the pending source-check
statements in the two earlier Pathfinder preparation notes.

## Source Coverage

The isolated observer now samples actual native changes at `Player::addSkillPoints`,
`addSciencePurchasePoints`, `setRankLevel`, `resetRank`, `addScience`, and
`resetSciences`. Change records carry the requested amount and actual before/after
value. Nested rank, point and science records may occur inside an observed kill
or purchase; the reader handles that ordering without counting them as additional
kills or purchases. XP changes outside a scored-kill pair stay explicitly
uncorrelated. No callback grants rank, XP, points, science, money or a mission win.

The context records the actual seed/slot/nonce, source/profile hashes, pristine
map path, current campaign/mission, player template and save-map path. The exact
case requires Air Force in `CHALLENGE_0` / `Mission04` on the Tank map. An empty
save-map name remains empty; it is not a verified save identity. Constructor state,
loaded data, initial sciences, runtime asset load order and external events are
not proved by source inspection. Save/reload is not qualified by this recorder.

Read-only lifecycle hooks observe mission-quit requests, application-quit requests,
the boundary before game data clears, state reset after clearing, and the return
from `GameEngine::execute`. The recorder seals before game data is destroyed,
does not sample destroyed player objects, and closes after the observed engine
return. An unsealed reset faults the recording. The writer rejects embedded line
breaks and cannot be copied, preserving single ownership and the 512-record / 2 KiB
limits. Existing output remains exclusively created, never overwritten.

These callbacks do not certify a normal OS-process exit, successful stream close,
natural victory, a complete XP ledger, or AP acknowledgment. The reader always
reports `completeRunVerified`, `killAttributionVerified`, and `evidenceQualified`
false. An engine return is distinct from a victory script action; neither enables
earned promotions or the still-empty real Hold/Win catalog.

## Focused Verification

Twelve focused Python reader/source-contract tests passed. They cover the earlier
purchase/corruption cases plus nested XP changes, identity mismatches, invalid
change values, clear/return ordering, unknown XP sources and the expected record
size. These are synthetic input and source assertions, not native game events.
The earlier three fixture tests were not repeated unchanged.

`scripts/archipelago_check_tank_recorder_native.py` prepared and consumed one
pinned native command for exactly eight changed callers with `/Zs`, no linking,
45 seconds and 64 KiB output limit. The unchanged audited worker owned the
compiler process tree; an outer bounded worker also owned the controller.
No retry was used. The compiler exited 0, and both workers completed normally,
with no timeout or forced cleanup and zero owned processes remaining. Source/tool
pins were unchanged. Warnings from existing statements outside the recorder edits
are retained in the compiler output rather than being presented as zero warnings.

Native receipt: `build/archipelago/tank-pathfinder-lifecycle-20261026-a/native-check/`.
The compiler was PID 41068, parent/controller 32356; its first observation records
the exact Microsoft `cl.exe` path and creation identity. At root exit, its owned
job was already empty. The outer controller also exited 0 and its job drained
naturally. This is a clean native syntax check, not object linking, a compiled
recorder I/O test, or runtime acceptance. The previous failed/incomplete compiler
receipts remain preserved and are not relabeled.

## Telemetry Investigation

The earlier surviving child was Microsoft's `vctip.exe`, not a game process or a
project compiler task. The inspected official [CL environment documentation](https://learn.microsoft.com/en-us/cpp/build/reference/cl-environment-variables)
and [compiler reference](https://learn.microsoft.com/en-us/cpp/build/reference/compiler-options)
did not supply a supported per-command switch for suppressing that uploader.
The official [Visual Studio privacy documentation](https://learn.microsoft.com/en-us/visualstudio/ide/visual-studio-experience-improvement-program)
describes IDE/registry preferences; none was changed. The previous environment
attempts were not claimed as an effective fix. No service, security setting,
compiler installation, unowned process or cleanup rule was altered.

The new changed-code command completed naturally; this does not establish that
telemetry is globally disabled or that a future unrelated command will drain.
The same safety checks remain mandatory. Do not run an unchanged compile again
to produce another passing receipt.

## Remaining Gate

Native file I/O, actual event delivery, initial conditions, full process/stream
integrity, mission repeatability, and real camp placement still require their own
evidence. Before any foreground check, prepare a separately authorized current
isolated linked candidate and private runtime/profile, validate actual bridge
receipts and the fresh case, review the launch path and resolve the earlier
path/guard warnings. No background/headless Generals runner is qualified.
Offline callbacks and the clean syntax check do not approve a Hold duration,
earned-rank route, full matrix, or actual AP seed generation.
