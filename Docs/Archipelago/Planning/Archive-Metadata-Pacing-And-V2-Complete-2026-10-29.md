# Metadata CPU Pacing and Verified V2 Archive

Follow-up: [V3 bounded-stage review](Archive-V3-Bounded-Stages-2026-10-29.md)
qualifies a deliberate copy-only/fresh-verification split. V3 remains unstarted
pending the coordinator's Atlas I/O yield; the single-attempt forecast below is
retained as historical evidence, not treated as an irreducible blocker.

This supersedes the implementation blocker in
`Archive-V2-V3-Checkpoint-2026-10-29.md`. It does not erase the earlier failed or
checkpointed attempts. No game, GUI, audio, deployment or playtest change occurred.

## Source Correction and Review

The existing helper now uses `metadata_work.py` for owned-process CPU accounting
around the production metadata readers. It targets 0.125 of one core while the
original 0.25-core stop threshold remains unchanged. It uses process CPU/wall
deltas and bounded cancellation-aware sleeps, without global scheduler/timer,
filesystem or security changes. No accumulated idle credit can permit a long
metadata CPU burst.

The actual scanner budgets recursive protected-file enumeration, directory-entry
classification, ancestor/reparse checks, identity/stat calls, stream enumeration,
ACL reads, source/destination metadata handling and unchanged-file comparison.
Each comparison rescans current files. No identity cache replaces a required
fresh read. Source files still hold writer-denying handles through full byte and
metadata verification. Reparse and hardlink refusals remain unchanged.

Payload hashes/copies retain the 24 MiB/s cap and 256 KiB chunks. The 600-second
internal and 720-second worker limits, background priority, monitor thresholds,
literal C: deletion scope and full verification/removal gate are unchanged.

## Real Scanner Qualification

Evidence root:
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`.

`scanner-fixture/qualification.json` runs the production scanner on 2,050 retained
files at four to eight nested levels, with 65,897 main/stream payload bytes and
33 actual named streams. It executes actual ancestor, identity, ACL and stream
readers, proves writer denial, cancels and resumes a scan, and detects replacement
of a file despite preserving its name, length and last-write time.

Measured protected scans took 4.265 and 4.125 seconds, with 0.531 and 0.516 CPU
seconds. The ancestor/identity/ACL/stream pass took 21.61 seconds and 1.609 CPU
seconds. Peak measured own CPU was 0.125 of one core; no pressure streak occurred.
The complete qualifier finished in 59.94 seconds, exit zero, no forced termination
and an empty owned job. Fixtures remain retained; existing project inputs were
not modified.

`scanner-forecast/forecast.json` then measured the real 3,965 protected paths
and both actual source metadata trees, without copying or removing either.
The protected scan took 9.266 seconds. Peak measured own CPU was 0.140625;
no guard triggered. The full-attempt forecasts, including full remaining payload
verification, measured metadata work, three protected scans and 90 seconds of
control/flush/removal margin, were:

| Candidate | Forecast | Internal limit | Decision |
| --- | ---: | ---: | --- |
| V2 owned resume | 326.32 s | 600 s | Admit under fresh guards |
| V3 fresh full attempt | 648.48 s | 600 s | Do not start |

These are conservative forecasts, not mathematical lower bounds or promises of
throughput. The V3 estimate exceeds the supported window; it was not attempted,
and no limit was increased to fit it. A future design for bounded staged copying
would need its own reviewed forecast; approval is not a substitute for that work.

## Completed: V2 Only

The fourth V2 attempt passed full final source/destination default-stream and
named-stream SHA256 checks, exact transferable metadata checks, fresh source
identity/metadata verification under writer-denying handles, dependency guards
and protected-path comparisons. Only then did the existing exact-literal
PowerShell command remove the approved C: V2 directory.

- Source now absent:
  `C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP/build/archipelago/tank-slice-resume-20261026-a/candidate-v2`.
- Verified archive: matching subtree beneath
  `D:/Codex/GeneralsAP-archives/20261029/19f6/build/archipelago/tank-slice-resume-20261026-a/`.
- 1,356 files; 1,842,893,921 logical bytes. Reviewed executable SHA256 remains
  `9cfbd033f1634cbb363f09262f53513d98b571a9ec4a9efeb3ada20a75a3f76e`.
- Terminal receipt: adjacent `candidate-v2.archive-records/terminal-receipt.json`.
- Original attempt evidence: `candidate-v2-attempt-4/` and `candidate-v2-worker-4/`.
- Worker completed in 341.41 seconds, exit zero, no forced termination and no
  remaining owned processes. Peak own CPU was 0.15625, with no pressure streak.
- All 3,965 protected paths matched identity/size/write metadata. This is not
  described as a new full byte rehash of every protected file; full source/archive
  payload rehashing did complete.
- Six receipt hashes were independently checked after completion. All matched;
  seven control files are ReadOnly. This is hash-sealed evidence, not WORM storage.

## Restoration and Remaining State

The V2 archive's `verified-before-removal.json` contains `payloadHashes` for every
default/named stream. Its `source-inventory.json` contains original identities
and metadata; `restoration-map.json` records the exact absent C: destination and
restoration steps. `SHA256SUMS.json` verifies the control records. Restore only
with fresh approval, preserve all streams/metadata, then verify those payload
hashes before reusing old paths. Never rewrite an old source lock or claim an old
binary matches newer source merely because its folder has been restored.

V3's C: original remains untouched; its D: destination is absent. V4, the active
private compiler, native qualification, proposal, latest private Tank package,
authored logic, settings and results remain outside the removal target. The
prepared Tank case is still unused and unlaunched.

Final observed free bytes: C: 10,388,373,504; D: 62,057,807,872. Only the verified
V2 tree is claimed as archived/reclaimed. Concurrent changes prevent attributing
all free-space variation to this operation. All owned archive I/O has yielded.
