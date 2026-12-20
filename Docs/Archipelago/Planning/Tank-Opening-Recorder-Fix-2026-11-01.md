# Tank Opening Recorder: Offline Repair

## Scope and Evidence

Work is in `codex/ap-framework-main-integration`. No game, GUI, browser, server,
audio initialization, deployment or playtest replacement is authorized here.
This note updates the recorder readiness described in
`Tank-Opening-Recorder-Package-2026-10-31.md`; its historical package and receipts
are preserved, not edited or regenerated.

Case `tank-mission04-addfeb8e9b5c` was consumed in the previous foreground task.
Matthew confirmed a visible, silent $3,000 start. The supervisor stopped that
attempt when no opening recording appeared. The preserved profile contains the
matching recorder configuration, AP seed and receipt state, but no observation
stream or final recorder status. Supply income and save/load were not tested.
The settled attempt remains under
`build/archipelago/tank-recorder-package-20261031-a/live-20261031-a`.

## Findings and Changes

1. The observer depended exclusively on the save system's `pristineMapName`.
   `GameState::friend_xferSaveDataForCRC` clears that field. The earlier test
   replaced map matching with a stub and always supplied a valid map name, so
   it never exercised this condition. The new regression invokes the actual
   checksum metadata function and actual map matcher; the old observer fails
   to emit its opening row afterward. The observer now checks the active
   campaign mission map, as the working starting-money rule does. A nonempty
   conflicting save-map name still rejects the observation. The checksum,
   save system and starting-money implementation are unchanged.
2. `_SH_DENYRW` prevented readers from opening the active observation stream,
   even after the starting row was flushed. A new native test reproduces this
   independent defect. `_SH_DENYWR` now permits passive reads while still
   denying other writers. Exclusive creation, old-file refusal, flushing,
   size limits and final-status validation remain unchanged.
3. The observer silently returned when context or activation failed. It now
   emits at most one diagnostic line for a local private Tank opening, showing
   context rejection or recorder activation, wallet, script and map state.
   This is a debug-log diagnostic, not substitute evidence or a late synthetic
   starting row. No commands, rewards, movement or gameplay values are changed.

The precise rejecting condition in the old live attempt is **not recoverable**
from its logs. The checksum entry is present, but it precedes mission loading;
that alone does not prove the live observer saw an empty map. The map dependency
is a reproduced defect, not a claim of retrospective certainty about the live
call. The sharing defect cannot explain an absent file after process closure.
The bounded diagnostic is retained so a future rejection can be identified
without another speculative change. No historical result is relabeled passed.

## Offline Verification

Outputs are isolated in `build/archipelago/tank-recorder-fix-20261101-a`:

- `baseline.json` and `before`: starting file hashes and exact dirty-byte backups.
- `input-audit`: preserved packaged INIZH campaign resolves CHALLENGE_0 / Mission04
  to the Tank map; no competing packaged Campaign.ini was found.
- `before-fix`: actual observer regression fails after the native checksum
  metadata function clears the saved map; failed receipt retained.
- `read-before-fix`: active-stream read fails with the old sharing mode; retained.
- `combined`: 154 Python tests pass, actual opening-money/script dispatch checks
  pass, native recorder checks pass, and the four native recorder callers compile.
- `final-native`: expanded observer tests and actual writer-to-reader checks,
  including valid and empty save-map metadata, unknown/conflicting mission maps,
  wrong players/settings/identity, map changes after activation, duplicate
  openings, save/load frame rewind, exact unit/permission snapshots, and resumed
  supply deposits. Positive synthetic streams pass the production reader;
  changed-map streams remain Needs review. Synthetic fixtures cannot qualify
  gameplay and are not copied into a live case.
- `preservation.json`: completion comparison of protected starting bytes and
  repository HEADs. Only the five backed-up source/test files may differ.

Final receipts: 154 Python tests, 70 native writer assertions, 192 actual observer
assertions, five native-output reader scenarios, and compilation of all four
recorder callers passed. Preservation checked 20,244 files with no missing or
unexpectedly changed files; all four repository HEADs are unchanged. The complete
combined run preceded the final test-only expansion; the expanded native suite
was then rerun separately, without repeating unrelated checks.

The native writer checks retain malformed configuration, wrong bindings,
interrupted/old output, write limits, duplicate attempts, failed finalization,
and now simultaneous-reader/denied-writer coverage. Tests use the existing
bounded console worker, private compiler and SDK with owned-job cleanup.

## Remaining Step

The corrected source and native callers are checked offline. No corrected game
candidate is linked or installed by this repair; `r31r` and its consumed package
remain the original bytes and are not represented as repaired. Preparing a new
isolated candidate and private case must precede any separately authorized
foreground check. That check must observe an actual opening record, supply
deposits, exact save/load restoration and collection resuming after load.
Live recorder acceptance, full game-save acceptance and AP qualification remain
separate from these offline results.
