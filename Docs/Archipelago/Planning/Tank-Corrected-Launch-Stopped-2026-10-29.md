# Corrected Tank Launch Stopped Before Admission

**Later offline recheck:** current original pins, three native locked-read rounds
and existing-case preflight pass. See `Tank-Integrity-Recheck-2026-10-29.md`.
The cause remains unknown and the failure/changed bytes are retained. No game
has launched and no prior record has been relabeled successful.

Matthew explicitly requested a fresh visible/windowed/muted corrected-build
check, stopping on problems. No game, GUI or native startup probe was launched.
No launch permission or reservation was created and no attempt was consumed.

The existing preparer successfully assembled an independent corrected runtime
and fresh zero-progress profile, with the same 22 roots, minimal Rocket Infantry
receipt and private mute settings. Candidate SHA256 remains
`78bdf1bd000952cd464934df8dc9ca43ff55d0aa2cc3f7e7b0d6f39b81fde3bf`.
Unused case: `tank-mission04-9a80a58b8dd6` at
`build/archipelago/tank-load-ui-check-20261029-a/fresh-case/`.
Its packet exists; the overall `ready.json` was not issued.

## Preservation Failure

The initial protected-input verification passed. The final verification, after
preparation, detected a change in a historical private movie asset:
`tank-corrected-check-proposal-20261028-a/fresh-case/runtime/Game/ZH_Generals/Data/Movies/USA_end.bik`.
This is not the fresh runtime asset or the native save/progress record.

Expected SHA256:
`e2149c34fca288f8f86b43466a4a6aa8cb33a97d4ca8075628d77191c08051cf`.
Observed changed SHA256:
`7465c3756d12c2fe2d2dfcff742fbbc506f0445f3216cc76c596b9472d12278b`.
Both Python and PowerShell observed the difference. A backup retained those
differing bytes and was later marked read-only. It differs from the expected
copy at one byte, offset 10,409,364: observed 183 versus expected 179.

During the subsequent read-only comparison the historical source again read
as the original expected hash, without this work opening it for writing or
repairing it. The first comparison assertion therefore failed and remains
preserved. The differing backup still matches the observed changed hash, and
the fresh runtime movie matches the expected hash. Cause is unknown: do not
claim a hardware fault, intentional edit, responsible process, or safe resolution.
The original file's last-write time still reports October 29 at 02:12:27 UTC;
that timestamp alone does not establish when or why the bytes differed.

## Stop and Evidence

All new records are under `build/archipelago/tank-load-ui-check-20261029-a/`:
`protected-before.json`, `protected-inventories.json`, failed `prepare-worker/`,
failed `inspection-worker/`, successful `anomaly-worker/`,
`USA_end.differing-preserved.bik` and `integrity-anomaly.json`.
Workers completed with empty owned jobs, closed handles and no forced cleanup.
Neither the previous rejected receipt nor historical results were rewritten.

This is the second observed one-bit asset discrepancy today, after the earlier
explicitly authorized texture repair. Do not silently repair/rebaseline the movie,
ignore the failed preservation gate, or infer another game launch. Investigate
the changing input offline before resuming admission. The prepared case is still
unused and can be re-inspected rather than duplicated if the issue is resolved.
The actual save/load, promotion display and lock-overlay check has not happened.
