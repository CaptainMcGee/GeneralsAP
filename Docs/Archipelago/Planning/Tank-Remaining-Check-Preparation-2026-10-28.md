# Remaining Tank Check

The private runtime has since been assembled and checked offline. See
`Tank-Followup-Runtime-Ready-2026-10-28.md` for current readiness, the retained
real-bridge rehearsal and its evidence-checker correction. The planning packet
and original receipts below remain unchanged historical inputs.

## What Is Ready

The corrected build has already rendered visibly and muted. The remaining check
is one small gameplay session: confirm the Easy camp helps its attacked units and
returns correctly, earn a real camp check, then save and load the actual game.
No mission win, balance run, AP server or full matchup run is part of this check.

The offline packet is under
`build/archipelago/tank-followup-prep-20261028-b/`. It contains a new proposed seed
identity, minimal player receipt, the exact 22 root-to-location mappings and input
hashes. It references the same corrected candidate and inactive content package.
It does not copy retail archives, assemble a runtime, create a player profile,
issue a permit, alter the old rendering case or launch anything.

The `-a` packet is retained as an earlier preparation. Its helper pin predates the
final receipt-cursor checks; use `-b`, not an edited or relabeled `-a` packet.
The full source/retail preflight and fresh independent runtime are deferred until
the gameplay hold ends and a new foreground check is explicitly authorized.

## The Later Gameplay Check

1. Prepare a new private case using `archipelago_prepare_tank_slice_check.py`,
   the packet's package/candidate and `futureCase` path. Compare its slot bytes,
   case ID, minimal receipt and arguments to the packet before obtaining fresh
   one-shot authorization. Keep the existing visible/windowed/muted, one-launch,
   ten-minute limit. Do not reuse either consumed Tank case.
2. Confirm Air Force versus Tank, normal mission difficulty and normal starting
   resources. The only receipt is Shared Rocket Infantry. Buildings and legal
   production still matter. Do not add money, technology, promotions, units or
   automated army commands to make the test succeed.
3. Find the Easy camp near map coordinates `(750, 1300)`: eight exact Tank Red
   Guards. Medium remains four Tank Hunters plus two Battlemasters; Hard remains
   four Emperors plus four Helixes. Do not fight Medium or Hard in this check.
   The current proposed spread/defend/chase radii remain 225/375/500.
4. While no check is complete and the initial receipt has applied, capture
   `before_fight`. Visually confirm eight roots, appropriate owner/rank, plausible
   terrain/guard positions and no change to ordinary Tank armies. Stop on setup,
   targeting or pathing trouble rather than tuning values during the test.
5. Engage an Easy root. Observe whether nearby camp units help, then withdraw and
   check return behavior before committing to the kill. No oscillation, frozen
   targeting or unlimited chase is acceptable. Take a quiet pause before taking
   file snapshots; a save/outbound mismatch means the files have not settled,
   not that the checker should waive the mismatch.
6. Kill at least one root naturally with the local player's army, then capture
   `after_kill`. It can be any of the eight roots, not necessarily `u01`. If more
   die, account for every actual root separately. No smoke completion, debug kill,
   save editing or manual AP completion file is allowed. A native registered-root
   `source=spawned-kill` trace must accompany every recorded key.
7. Make an actual in-game manual save. Record its name and the surviving camp
   units, health and rank. Load that save in the same authorized attempt, then
   capture `after_reload`. Visually check that killed roots do not respawn, their
   checks remain complete, survivors retain sensible health/rank and tier health
   was not applied twice. Merely rereading `ArchipelagoState.json` is not a game
   reload test. Do not finish the mission.
8. At a settled point run the matched file bridge once, then once again as a
   replay, using `dotnet runtime/Bridge/GeneralsAPBridge.dll --once` with this
   case's `--archipelago-dir` and `--slot-data` paths. Both are local console
   handling, not an AP server. Capture `after_bridge_replay`. Exactly the real
   killed-root keys must map to their stable location IDs, with the same consumed
   item receipt and no extra permission, medal or locally awarded item.
9. Use the normal in-game Exit control and inspect the original runner's terminal
   receipt and final small private files. Do not assume the window's close button
   works: it did not close the last case within twenty seconds. Do not introduce
   alternate messages, input automation or a new shutdown controller. The
   existing bounded owner guard remains the fallback; never release a live owner.

If the session cannot fit the approved limit, stop with retained partial evidence.
Do not silently extend the deadline, reuse a consumed case or force acceptance.
Save/load, camp behavior and natural completion require actual observation.

## Read-Only Evidence Helper

`scripts/archipelago_tank_followup.py` defaults to a read-only description and has
no launch, process, network, receipt-grant or profile-write operation.

For each of the four stages, use `capture --packet <packet.json> --phase <phase>
--out <NEW checkpoint directory>`. The profile location comes from the pinned
packet, not a guessed user save directory. It copies only four bounded JSON
records and the native log into a new evidence directory. Source data is never
opened for writing. Debug/smoke flags, duplicate arrays, wrong identity, wrong
slot bytes, unexpected roots, unstable save/outbound pairs, missing kill traces,
extra grants and wrong receipt cursors are rejected. Failed captures remain for
diagnosis; take a separately named snapshot after a transient write settles.

Use `compare --packet <packet.json> --snapshots <before> <kill> <reload> <replay>`
to check exact root/ID retention and replay results. A successful report still
says `gameplayAccepted: false` and `serverAcknowledged: false`. Visual camp
behavior, a truly natural kill and an actual loaded game save cannot be proved
from matching JSON. Keep those observations with the file report. Local file
mapping does not establish server acknowledgment or reward delivery from AP.

## Offline Verification and Boundaries

Focused Python tests use synthetic files in isolated temporary folders, including
lost progress, permission changes, duplicated/unknown/child/mission keys, session
and slot mismatches, absent kill traces, wrong bridge IDs, receipt replay/cursor
errors and refusal to overwrite. They assert data changes and unchanged source
profile bytes, not merely successful clicks or absence of exceptions.

The existing compiled root/save/bridge/reload component checks remain historical
offline evidence; no unchanged native suite or game is rerun here. The new helper
does not change the native candidate, AP world rules, authored camp requirements,
combat settings or old results. No UI work, installation, heavy build or large
runtime copy is performed during the HD2 gameplay hold.

Final result: 16 focused tests passed. The `-b/verification.json` report confirms
22 unchanged root identities/loadouts, eight Easy roots, unchanged minimal receipt
and settings, unchanged completed-rendering progress files and five small protected
source/settings inputs. Input pin verification passed. Neither a runtime/profile
nor a native authorization was created. This is preparation, not live acceptance.
