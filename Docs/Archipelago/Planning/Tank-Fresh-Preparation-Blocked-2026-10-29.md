# Fresh Tank Preparation Stopped

**Resolved under Matthew's subsequent authorization:** the differing archive was
backed up, restored to its exact original protected hash, and fresh preparation
passed. See `Tank-Fresh-Ready-2026-10-29.md`. The failed receipt and observations
below remain unchanged history; no baseline was silently replaced.

October 29, 2026. Matthew asked to continue after the previous attempt ended.
Work was limited to preparing a fresh private case offline, not another launch.
The consumed `tank-mission04-dd930883a31b` remains preserved and cannot be reused.

The first input check stopped before packet/runtime creation because the playtest
archive `TexturesZH.big` differs from the saved protected hash. No archive was
modified, restored, deleted or accepted under a new hash. No game or GUI launched.
No permission or reservation was created. There is no new ready Tank case.

## Exact Difference

File: `46e5/GeneralsAP/build/win32-vcpkg-playtest/GeneralsMD/Release/TexturesZH.big`.
Both this file and the independently copied, preserved runtime archive are
222,753,036 bytes. A bounded read-only Python comparison and PowerShell hashing
agree that they differ at exactly one byte, offset 93,443,476: current playtest
value 4, preserved value 0. This is one differing bit; its cause is not established.
Do not infer a hardware fault, intentional edit or responsible process from it.

- Saved expected and preserved-copy SHA256:
  `aa975400abd70e45e13eacf4ab22505ea322941dfc492097c68245cd35d4b791`.
- Current playtest SHA256:
  `7a30cbd63f28b2c4083664ac7388cf8bd482348dd7dc505df9cd4c2cae357518`.
- Current reported last-write timestamp: January 13, 2026, 23:48:19 UTC. This
  unchanged old timestamp does not establish when or why the bytes diverged.

The previous completed preservation check matched all 1,277 protected hashes.
The later fresh-preparation check now reports this mismatch. Do not rewrite either
receipt or rebaseline it to claim continued preservation.

## Evidence and Boundaries

Outputs: `build/archipelago/tank-followup-next-20261029-a/`.
`protected-before.json` retains the expected pins plus the consumed case/live
records. `prepare-worker/` retains the rejected preparation; it exited 1 normally
with empty owned job and no forced cleanup. `archive-difference.json` and
`compare-worker/` retain the successful read-only byte comparison. The comparison
made no writes to either archive. No packet directory was created.

The known-good archive remains in the consumed private runtime for diagnosis,
not permission to run that case again. Leave playtest unchanged. Resolve the
archive provenance/integrity discrepancy before admitting a new preparation;
do not silently repair playtest or switch donors to bypass this check. A repair
would require separate authorization because playtest was explicitly protected.
