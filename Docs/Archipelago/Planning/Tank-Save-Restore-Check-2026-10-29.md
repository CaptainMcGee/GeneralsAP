# Fresh Tank Save/Load Check

Offline follow-up: [saved-team identity and failed-load cleanup corrections](Tank-Saved-Unit-Restore-Fix-2026-10-29.md).
The failed live record below remains a failure; the follow-up does not establish
live save/load acceptance.

Matthew explicitly requested one fresh visible, windowed, muted Tank save/load
check. Case: `tank-mission04-da477682ab58`. Candidate SHA256:
`b4c11cc39bec846502ee055ad1bfa0012cfa7325dc47fe908a03f207dbaf581e`.

## Preparation

All outputs are separate under
`build/archipelago/tank-save-restore-check-20261029-a/`.

The first package preparation refused an obsolete spawner source pin before any
game launch. Recomputed geometry and placement checks with existing helpers,
then recompiled the proposal. Asserted exact unchanged content, roster, seed
fixture and geometry facts; did not waive or rewrite historical hashes.

The reporting process was interrupted after writing the private case manifest.
Its missing terminal receipt remains a failure/incomplete record. Independently
qualified the prepared files through full production preflight and preservation
checks rather than relaunching preparation or assuming it passed. The actual
private bridge worker has a successful terminal/cleanup receipt. The independent
qualification completed successfully. All 2,035 protected files matched.

Reviewed the current exact-case foreground permit, single-attempt launcher,
owned-job cleanup and 600-second bound. Private audio disabled; no shared audio
or playtest options changed. No unrelated game process was present. A new exact
grant recorded Matthew's actual request; no old case or token was reused.

## Live Result: Failed

Matthew confirmed **visible and silent**. Captured empty AP progress and initial
permissions under `live/before-save/` before the save/load attempt. Matthew then
reported **Game closed or froze** after loading.

The native log confirms:

- Loading `00000000.sav`.
- The prior team-count rejection is no longer the first failure: restoration
  reaches `CHUNK_GameLogic` and transfers many saved objects.
- The last recorded object transfer is `ChinaInfantryTankHunter id=171`.
  This is a diagnostic lead, not proof that this unit template is the cause.
- `Failed loading block 'CHUNK_GameLogic'`, followed by snapshot-load failure.
- A subsequent `EXCEPTION_ACCESS_VIOLATION`.

The game exited on its own after 59.562 seconds, code `3221225477` (0xC0000005).
No timeout, agent forced stop or descendant termination is recorded. The owned
launcher has finished; no second launch was attempted.

## Preservation and Stop

Preserve the private save/profile, native log, crash record and attempt under
`live/failed-load-preserved/`. Large native crash dumps stay at their original
private-profile paths with hashes, rather than making another large copy. The
first size-limited preservation helper's failed receipt and partial output are
also retained; it did not modify the source evidence.

The preservation receipt records the final protected-input comparison and exact
consumed-grant archive. No combat values, authored data, historical results or
playtest files were changed. Save/load remains **failed**, not partially accepted.
Promotion and lock-overlay visuals remain unaccepted. Stop here, with no retry.
The next work is offline analysis of the failed object snapshot and subsequent
error cleanup using this save and native crash evidence.
