# Corrected Build: Snapshot Load Still Fails

Offline follow-up: [camp team preparation and deferred tracking](Tank-Saved-Camp-Teams-2026-10-29.md).
The failed runtime record below remains unchanged evidence, not a passing load.

Case `tank-mission04-9a80a58b8dd6` was launched once under Matthew's explicit
visible/windowed/muted request. All 2,012 protected inputs matched before
admission. Correct executable SHA256:
`78bdf1bd000952cd464934df8dc9ca43ff55d0aa2cc3f7e7b0d6f39b81fde3bf`.
Matthew confirmed visible and silent. The initial receipt applied with no camp
checks completed; the starting snapshot is in `live/before-save/`.

## Observed Failure

Matthew saved near the base, tried loading, then supplied screenshots of an
Error dialog and an empty base/terrain after dismissing it. The new phase log
reports `GameState::loadGame() - snapshot load failed` for `00000000.sav`.
The app remained open. This confirms that the earlier application-exit problem
and the underlying snapshot restore failure were separate. Save/load has not
passed, and the failed restore must not count as a usable world state.

The save container has 17 complete top-level blocks, including its EOF token,
and the parser reaches its exact 2,321,249-byte length. This rules out a simple
missing container tail in this inspected file, not invalid data inside blocks or
a serializer/deserializer mismatch. Do not claim all save semantics or bytes
are valid. The load log reaches the embedded-map setup and zero-root rebuild
before failing; it does not yet identify the individual failing snapshot.

Promotion display and lock-overlay appearance were not accepted by Matthew in
this attempt. Do not infer a visual pass from the compiled primitive tests or
from a screenshot showing only the load error and terrain.

## Stop and Preservation

On the reported error, the exact owned process 36660 was verified by executable
path and creation time, then terminated to obey the stop-on-problems instruction.
The recorded 110.859-second exit code `4294967295` is the agent's forced stop,
not evidence of a spontaneous native crash or guard timeout. The launcher then
closed its owned job and released its exact reservation. No unrelated process
was stopped and no retry occurred.

`build/archipelago/tank-load-ui-check-20261029-a/live/failed-load/` preserves the
manual save, extracted map, native progress, bridge documents, full native log,
attempt receipt and both supplied screenshots, with hashes in `failure.json`.
Source files and screenshots were not edited. The exact consumed grant was
archived with its release receipt under
`native-authority/settled-tank-f16b055454264febb3ecd9543a9fcee1-20261029-a/`;
the consumed token remains. The case is consumed and must not be re-armed.

No code, combat setting, authored data, receipt grant or balance change was made
during this failed check. Do not relaunch the game to search blindly. The next
work is offline diagnosis of the exact failing snapshot, using this preserved
save and production transfer routines. If existing logging cannot pinpoint it,
add narrowly bounded block/error-code diagnostics rather than waive validation,
skip saved entities, manufacture a new save or change combat behavior.
