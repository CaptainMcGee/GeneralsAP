# Approved V2/V3 Archive: Safe Checkpoint

**Follow-up:** [metadata pacing qualified and V2 completed](Archive-Metadata-Pacing-And-V2-Complete-2026-10-29.md).
The state below is the preserved earlier checkpoint, not the current V2 state.

This follows the managing parent's forwarded explicit approval to remove only
the original `candidate-v2` and `candidate-v3` C: directories after complete
verified D: copies. No source removal was dispatched in this pass. The latest
private Tank package remains separate and ready; no game or GUI ran.

## Exact State

Both original directories remain under
`C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP/build/archipelago/tank-slice-resume-20261026-a/`.

V2 has an owned, incomplete archive at
`D:/Codex/GeneralsAP-archives/20261029/19f6/build/archipelago/tank-slice-resume-20261026-a/candidate-v2`.
Its adjacent `.archive-records` retains the immutable source metadata, destination
ownership, source hashes, restore map and resumable progress. Progress committed
1,355 files; `source-lock.json` remains the pending completion. Do not call this
a verified or safely reusable archive. There is no `verified-before-removal.json`.
V3's D: destination is absent and its copy was never started.

All three bounded V2 attempts ended with deliberate checkpoint exit 75, no forced
termination, closed owned handles and zero remaining owned job processes. No
unrelated process was stopped. Failed/checkpoint receipts remain preserved at
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`.

## Measured Blocker, Not Missing Approval

1. Attempt 1 copied without resource-pressure warnings but Windows sleep rounding
   reduced the configured 24 MiB/s pacing to about 16 MiB/s. At 594.67 seconds it
   was explicitly cancelled/checkpointed before full verification or removal.
2. A bounded scheduling-debt correction, with one-chunk credit, passed coarse-clock
   and post-stall regressions. The affected 16 tiny copy/hash/cancel/resume tests
   passed again. No global timer, system priority or timeout was changed.
3. Attempt 2 checkpointed on the owned worker's CPU limit. Redundant ancestry
   checks for already-copied files were removed; fresh final hashes were not.
   Six transaction tests, including actual cross-volume streams/metadata and
   resume-name coverage, passed with that correction.
4. Attempt 3 still stopped during the protected-path metadata enumeration, before
   source inventory/copy admission. Three consecutive own-CPU samples were
   0.270, 0.734 and 0.328 of one core, above the existing 0.25-core threshold.
   Host CPU was about 20-23%, disk queue zero, and memory available over 13 GiB.
   This is an unpaced metadata-scan CPU problem, not a game-presence ban or disk
   saturation. The threshold was not relaxed for a passing receipt.

The concrete remaining engineering work is to pace CPU work throughout metadata
enumeration as well as payload I/O, qualify that changed path, then resume this
owned destination under fresh guards. Existing per-entry waits did not cover the
initial recursive enumeration. Do not blindly rerun the unchanged command, begin
V3, extend worker timeouts or issue a standalone source-deletion shortcut.

## Verification and Preservation Limits

The transaction requires complete main-stream and named-stream hashes, exact
transferable metadata, unchanged source identities/bytes and current dependency
checks before removal. All those gates remain in place and have not completed
for V2. Directory named streams are an explicit refusal, never silently dropped.
The source files remain authoritative and must not be deleted manually.

Protected settings/results, the prepared Tank package, v4, private compiler,
native qualification and proposal are outside every copy/removal target. The
transaction's preservation scan compares identity/size/write metadata; it does
not claim a fresh full byte rehash of all protected inputs. Full source/archive
payload rehashing remains mandatory before any removal.

Terminal free-space observations: C: 8,536,059,904 bytes; D: 62,061,629,440 bytes.
No C: reclamation from these two archives is claimed. Other concurrent changes
prevent attributing free-space deltas. All owned archive I/O is now yielded.
