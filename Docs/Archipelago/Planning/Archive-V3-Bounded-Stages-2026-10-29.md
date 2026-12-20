# V3: Two Bounded Archive Stages

**Completed:** [actual stage results and final V3 archive](Archive-V2-V3-Complete-2026-10-30.md).
The forecasts and scheduling stop below describe the earlier review, not a current hold.

V2 is complete and its receipts remain unchanged. The earlier 648.48-second
V3 forecast describes one combined attempt, not an irreducible limit on a
deliberate checkpoint/resume operation. This follow-up reviews that supported
alternative without increasing any cap or starting new bulk I/O.

## Exact Stages

The existing `transaction.py` now has an explicit `--copy-only` stage. It copies
the exact approved V3 tree through the existing owned destination and per-file
hash checks, preserving the original C: tree. It writes a distinct
`copy-stage-checkpoint.json`: `archiveQualified: false`, `sourceRemoved: false`
and `fullFreshVerificationRequired: true`. This branch cannot reach source
removal or create `verified-before-removal.json`.

A later explicit `--resume` opens new writer-denying source handles, checks
fresh source/destination identities and membership, and rehashes every source
and destination payload/stream against the original copied hashes. It then
rechecks exact transferable metadata, source immutability, dependencies and
protected paths before the existing exact-literal removal command may run.
Copy-stage evidence is never substituted for any of those fresh checks.

Each stage has its own unchanged 600-second internal/720-second worker bound.
The plan is two windows, not an unlimited retry loop. Pressure, drift or a failed
stage stops the dependent action; it does not authorize increasing limits.
Both stages retain the 24 MiB/s cap, 256 KiB chunks, 0.25-core stop threshold,
process-local background priority and existing memory/disk pressure guards.

## Qualification and Forecast

`transaction-tests-worker-staged/` passed seven focused tests, including a real
small C: to D: stream/metadata copy, owned resume, incomplete checkpoint refusal
and rejection of a damaged destination after a copy checkpoint. The fixture
original remains. No production removal or archive copy was dispatched by tests.

The previously qualified 2,050-path production scanner is unchanged. Source
bindings cover the staged transaction, CPU scanner, payload pacer, metadata
readers, exact-path allowlist and literal removal script. V3 admission rejects
changed helper bytes, wrong source identity or a phase forecast outside the
original window. Its verification phase additionally requires the completed,
owned copy-stage checkpoint.

Evidence root:
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`.

`v3-phase-review/phase-forecast.json` uses the completed V2 measurements:

- Active payload/control throughput: 20.118 MiB/s. Forecast uses only 90% of
  that, 18.107 MiB/s, rather than assuming the configured cap is always reached.
- Copy forecast includes all four payload passes, actual extra control bytes
  scaled by file-count squared, two protected scans, measured source metadata,
  two conservative ancestor passes and 90 seconds of control/flush margin.
- Verification forecast uses the actual 341.219-second V2 finish, scaled for
  V3's count, four measured cold-source metadata deltas and 10% extra margin.

| Stage | Forecast | Internal limit |
| --- | ---: | ---: |
| Copy only; original retained | 591.71 s | 600 s |
| Fresh full verification/removal | 412.57 s | 600 s |

These are admissible forecasts, not completed archive proof or guarantees.
The first has little remaining time beyond its already included margins; the
unchanged live time/pressure guards must checkpoint safely if it runs slower.
V3 still has no D: destination or archive attempt.

## Scheduling Stop

The managing parent assigned Atlas the serialized I/O slot for its authorized
small isolated h5 staging/sealing after independently verifying V2 completion.
No V3 bulk copy/hash may begin until the coordinator forwards that terminal
yield. Small source review and these retained fixtures are finished. No game,
GUI, duplicate Tank package, saved-unit rerun, playtest write or further cleanup
occurred. The prepared Tank case remains ready and unused.
