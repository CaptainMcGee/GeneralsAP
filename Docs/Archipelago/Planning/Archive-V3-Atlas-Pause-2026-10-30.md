# V3 Safe Pause for Atlas

**Completed follow-up:** [V3 resumed and the verified archive completed](Archive-V2-V3-Complete-2026-10-30.md).
The pause and source-preservation state below remain historical evidence.

The coordinator requested a safe pause of the active V3 copy-only stage for
Atlas h5's separately approved runtime window. The helper's owned `CANCEL` marker
was written; no process was force-killed and no source removal was attempted.

## Terminal State and I/O Yield

Evidence root:
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`.

- `candidate-v3-copy-stage-1/terminal.json`: `checkpoint`, cancellation requested,
  original source and owned destination both exist.
- `candidate-v3-copy-worker-1/result.json`: exit 75, no timeout or forced
  termination, no descendants terminated, owned handles closed and job empty.
- 1,064 payloads are committed copied. `current` is null and `partials/` is empty:
  cancellation settled at a completed-file boundary without discarding data.
- Neither `copy-stage-checkpoint.json` nor `verified-before-removal.json` exists.
  The archive is unfinished and must not be accepted as restored/testable data.
- Source:
  `C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP/build/archipelago/tank-slice-resume-20261026-a/candidate-v3`.
- Owned destination: corresponding `candidate-v3` subtree under
  `D:/Codex/GeneralsAP-archives/20261029/19f6/build/archipelago/tank-slice-resume-20261026-a/`.
  Its adjacent `.archive-records` retains owner identity, immutable source
  inventory, hashes and progress. V2's sealed receipts remain unchanged.

All owned archive I/O has yielded. Observed free bytes: C: 10,372,595,712;
D: 60,436,340,736. No V3 C: reclamation is claimed. No game, GUI, source edit,
playtest write, setting change or duplicate Tank package occurred.

## Resume Only After Coordinator Returns the Slot

Preserve the old cancellation marker and worker records. Resume the same owned
destination using `--candidate candidate-v3 --copy-only --resume` with a NEW
output directory and NEW bounded worker receipt, not the cancelled output.
Existing copied files are not recopied; source/destination ownership, identity,
reparse, dependency, resource and space guards run afresh. Keep the original
600-second internal/720-second outer limits and all CPU/I/O thresholds.

Once copy-only completes, independently verify its distinct terminal state,
source still present, owned-job zero and completed copy-stage checkpoint. Only
then start the separate fresh full verification/removal stage using `--resume`
without `--copy-only`. No stale byte or metadata proof crosses this boundary.

Hold every new archive copy/hash/verification/removal until the coordinator
forwards Atlas h5's verified terminal cleanup and I/O yield. Do not remove the
C: original, discard completed files, overwrite old receipts or create an
automatic retry loop while waiting.
