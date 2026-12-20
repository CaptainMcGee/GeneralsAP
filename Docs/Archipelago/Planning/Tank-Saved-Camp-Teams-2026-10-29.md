# Tank Save Restore: Camp Team Preparation

Live follow-up: [fresh check still fails later during object restore](Tank-Save-Restore-Check-2026-10-29.md).
The team preparation change passed its former failure point, but native
save/load acceptance remains failed. Do not treat this offline fix as complete.

## Cause and Scope

Follow-up to `Tank-Corrected-Snapshot-Load-Failure-2026-10-29.md`, using the
preserved failed save from consumed case `tank-mission04-9a80a58b8dd6`.
No game, GUI, browser, audio or simulation was started during this work.

The saved `CHUNK_TeamFactory` contains **155 prototypes**. The embedded map has
150 distinct team definitions, including its default teams. The challenge startup
adds the local player's team and observer team (152); fresh camp spawning then
creates three dedicated camp teams (155). Loading took the early return before
camp spawning, leaving only 152 prepared prototypes. `TeamFactory::xfer` rejects
that mismatch before object restoration. The preserved log has no loaded-object
transfer entries after the map setup. Its disabled `DEBUG_CRASH` diagnostic did
not name the failing snapshot, so the old log alone cannot establish the exact
thrown exception; the source path and count mismatch are reproduced offline.

A second ordering defect rebuilt camp tracking during the bare map load, before
the saved objects existed. Even getting past the team rejection would leave the
spawner with zero tracked roots.

## Changes

- Prepare all selected Foundry camp teams in configured order on both fresh
  startup and save loading, independently of completed checks. No units are
  spawned during this preparation. Legacy demo creation remains unchanged.
- Defer root tracking until every native snapshot has completed post-processing
  and the partition manager has updated. Reconnect existing saved objects only;
  do not heal, rescale, grant upgrades, respawn completed roots or issue AI orders.
- Do not post-process a partially failed snapshot transfer.
- Add persistent log messages naming failed load blocks and showing saved versus
  prepared prototype counts. Keep the strict mismatch rejection.

This does **not** redesign the save format, infer missing team IDs, skip failed
objects or rewrite the failed save. A historical save created with a different
subset/order of dynamically created camp teams can still be incompatible and
must be rejected rather than mapped to guessed identities. New saves prepare
the complete configured team set even when some AP checks are already complete.
Changed seed content is not a save migration.

## Verification

Evidence folder: `build/archipelago/tank-snapshot-diagnosis-20261029-a/`.

- Exact dirty originals and SHA256 values backed up under `before/` before edits.
- Reused the editor's existing native map-reader/decompression source in a
  bounded, audio-free console inspector, not a renderer or game process.
- Inspected all 17 outer save blocks and 475 framed objects across 74 template
  identities. This proves framing only, not complete snapshot semantics.
- 14 extracted native saved-camp assertions: actual strict rejection for
  155-versus-152, preparation/order/idempotence, completed checks, delayed root
  tracking, demo/unqualified controls, missing owner and incompatible counts.
- 26 existing extracted native transition assertions remain passing.
- Seven Python extraction/order tests pass.
- Three changed production translation units compile with fresh headers and
  their real Release compiler options, without reusing a binary PCH.
- Initial helper receipt `checks/saved-camps-test` is retained: its test harness
  caught `int` instead of the native enum type. Corrected to `SaveCode`; passing
  receipts are separate under `checks-v2/`. No game failed in that helper check.

The full isolated native candidate and matched production bridge linked:
`candidate/candidate.json`. Executable SHA256:
`b4c11cc39bec846502ee055ad1bfa0012cfa7325dc47fe908a03f207dbaf581e`.
The candidate source lock passed after linking. No runtime package was replaced
or launched. `preservation.json` confirms all 2,012 protected files and all 11
failure-source files still match. Historical packages, launch grants, results,
combat values and authored content remain unchanged.

## Remaining Acceptance

The current consumed case must not be re-armed. Offline checks do not prove
that all later save sections restore or that the lock overlay looks correct.
A later, explicitly authorized foreground check must verify save/load with the
new candidate, no missing/duplicated camp roots or rewards, unchanged health and
loadouts, and continuing camp behavior. Promotion UI and lock visuals remain
unaccepted by the user. No automatic retry is authorized here.
