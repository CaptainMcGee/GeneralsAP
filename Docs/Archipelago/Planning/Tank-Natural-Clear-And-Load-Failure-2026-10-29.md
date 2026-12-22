# Tank Clear Recorded; Load Check Failed

**Offline follow-up completed:** see `Tank-Load-And-Lock-UI-Fixes-2026-10-29.md`.
A separate candidate fixes the direct-map cleanup shutdown path and promotion/
lock display. No new gameplay acceptance is implied; this failed attempt, save
and natural-kill records remain unchanged.

October 29, 2026. Consumed case: `tank-mission04-a1200da4d49c`.
Evidence: `build/archipelago/tank-followup-live-20261029-b/`.
No automatic retry, balance change, source fix or new game launch followed.

## Actual Results

Matthew confirmed visible and silent. The starting snapshot has receipt 0
applied, baseline permissions and zero completed checks. Matthew then reported
destroying the Easy camp and described it as "quite easy, maybe a bit too easy."
The after-kill capture validated all eight registered spawned-kill log entries:
`cluster.tank.c02.u01` through `u08`. Local bridge handling mapped them exactly
to locations `270040201` through `270040208`; a second merge was byte-stable.
The receipt list and entitlements stayed unchanged. No medal, upgrade, promotion
or locally awarded AP item was added. This is local file mapping, not an AP server
acknowledgment or proof of reward delivery over a network.

Matthew attempted an in-game save/load and reported that the game closed.
`Save/00000000.sav` exists (2,744,756 bytes) and is preserved, including a copy
in the evidence folder. The process exited at 448.797 seconds with exit code 0:
no ten-minute timeout and no forced descendant termination. Therefore the runner
did not close the game due to its time limit. Exit code 0 does not establish a
successful reload. No `after_reload` observation or successful four-stage
comparison was fabricated. All eight committed AP checks remain in native state.

The native log entered `loadingSave=1` and rebuilt save runtime state with zero
spawned roots tracked and eight completed checks cached. It subsequently closed
through shutdown. This is a diagnostic lead, not a diagnosed root cause: surviving
Medium/Hard roots, ownership, camp registration and the main load/exit path need
offline investigation. Shared assistance and leash return were not explicitly
confirmed by Matthew and remain unaccepted.

## UI Feedback and Terra Review

Matthew reported locked General's Promotions whose UI did not clearly reflect
the lock, plus a purple unit/building lock overlay. As requested, Terra at low
reasoning reviewed the source read-only while the human test ran. No source,
runtime or asset was changed by that review.

The promotion menu computes native prerequisite/point eligibility separately
from the AP purchase denial in `Player.cpp`/`ArchipelagoState.cpp`. The proposed
fix is to use the same AP-managed-science predicate for all three promotion-rank
UI loops, distinguish already received science from pending science, retain
native hidden/script restrictions, and explain that the promotion is received
through Archipelago rather than bought with points. Grants and access rules must
not change.

`ArchipelagoLock` references `ArchipelagoLock.tga`; the inspected package path
does not supply that texture. The fallback also names the missing file instead
of supplying pixels. This is consistent with the reported purple overlay, but
the actual active texture load was not visually inspected. The current overlay
also stretches across the cameo and shares the veterancy overlay slot.

Terra recommends a separate AP-lock flag with a small dark-backed, light padlock
drawn by the native renderer at the cameo corner, preserving the disabled cameo
and existing veterancy overlay. Reset the flag on button reuse/unlock. Check all
renderer/control paths before implementing; policy/state tests and a later
explicit visual review are required. Do not claim visual acceptance from source
inspection. No new overlay or promotion UI fix is implemented by this note.

## Preserved Stop

The matched bridge was exercised only after the game had exited, using existing
local `--once` handling and bounded console workers. Terminal native state,
outbound/session/inbound/slot files and the manual save were copied before that
merge. Baseline and after-kill snapshots remain intact. `partial-progress.json`
separates the genuine natural kills from the failed reload and unconfirmed AI
observations. No synthetic completion or diagnostic kill was injected.

The exact consumed grant was archived under
`native-authority/settled-tank-15d7c425825a47b19dba5aaafd52aacb-20261029-a/`.
The consumed token remains. The owned game and launcher are terminal and the
exclusive reservation is absent. No new permission or retry is created here.
The next useful work is offline diagnosis of load/exit, followed by the scoped
promotion/lock UI fixes. Do not tune Easy stats based only on this one anecdotal
clear, and do not treat it as mission Hold/Win or full combat qualification.
