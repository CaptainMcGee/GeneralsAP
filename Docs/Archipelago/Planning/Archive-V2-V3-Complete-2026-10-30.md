# V2 and V3 Restorative Archives Complete

Only the two explicitly approved historical build directories were removed from
C:, after their complete dedicated D: copies passed verification. No game,
browser, GUI, audio initialization, native build, playtest change or saved-unit
test rerun occurred. Helldivers was not controlled, stopped or reconfigured.

## Completed Scope

Original parent:
`C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP/build/archipelago/tank-slice-resume-20261026-a/`.

Verified archive parent:
`D:/Codex/GeneralsAP-archives/20261029/19f6/build/archipelago/tank-slice-resume-20261026-a/`.

| Directory | Files | Logical bytes | Current state |
| --- | ---: | ---: | --- |
| `candidate-v2` | 1,356 | 1,842,893,921 | D: verified; C: original absent |
| `candidate-v3` | 1,375 | 1,843,637,349 | D: verified; C: original absent |
| Total | 2,731 | 3,686,531,270 | Restorable historical artifacts |

Each archive has an adjacent `.archive-records` directory containing source
metadata, ownership/progress records, restoration map, full payload hashes,
verified-before-removal proof, terminal receipt and control-record hash manifest.
The executable identities remain the original reviewed values; no old candidate
or failed receipt was relabeled as the current game build.

## V3 Bounded Stage Results

Evidence root:
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`.

1. `candidate-v3-copy-stage-1` safely paused at the coordinator's Atlas h5
   request: 1,064 copied payloads, no current partial file, original intact,
   exit 75, no forced termination and owned job empty. That checkpoint remains.
2. After Atlas terminal cleanup/yield, the original resource guards admitted
   low-impact background archive work despite Helldivers running. No game-presence
   exception or threshold override was added. `candidate-v3-copy-stage-2` resumed
   the same owned destination and completed all 1,375 payloads in 181.109 seconds,
   exit zero, handles closed and job empty. Its record explicitly remained
   unqualified for removal and required fresh full verification.
3. `candidate-v3-verification-1` was safely cancelled before removal when source
   review identified a missing explicit destination-hardlink refusal for completed
   resumed files. The source remained. Completed bytes were not recopied.
4. The guard was added before verification/metadata copying and again before
   applying individual file metadata. Seven focused tests passed, including an
   actual retained hardlinked negative fixture. The first test's missing `os`
   import failure remains preserved; it was corrected only in the test, not waived.
   `v3-phase-review-v2` preserves the earlier review and binds the changed helper
   bytes, adding three seconds of timing margin without changing any cap.
5. `candidate-v3-verification-2` started fresh: new writer-denying source handles,
   full current source/destination default-stream and named-stream hashes against
   original copied hashes, fresh identity/membership/reparse/hardlink checks,
   exact transferable metadata, source immutability, dependencies and protected
   paths. Only then did the exact-literal PowerShell command remove C: V3.

The final worker completed in 399.625 seconds, exit zero, with no timeout or
forced termination, handles closed, drained logs and zero owned processes. This
stayed inside the unchanged 600-second internal and 720-second worker bounds.
The 24 MiB/s payload cap, 256 KiB chunks, background process priority and CPU,
memory and disk thresholds remained unchanged. Peak measured own CPU was 0.2122
of one core; minimum available memory was 3,364 MiB. One transient disk-queue
sample reached 7, but no three-sample pressure stop condition occurred. These
measurements do not establish guaranteed gameplay/FPS isolation.

## Final Verification and Preservation

V3's terminal receipt confirms 1,843,637,349 logical bytes, complete payload/stream
hashes, exact transferable metadata, a full source rehash before removal and
source absence. The removal log confirms only the exact approved candidate was
removed. V2's earlier terminal receipt remains unchanged.

All 3,965 protected paths matched identity/size/write metadata before and after
the transaction. This is not claimed as a new full byte rehash of every protected
input; the archive source/destination payloads were fully rehashed. Candidate-v4,
the private compiler, native qualification, proposals, prepared Tank package,
authored logic, settings, results and playtest are outside the removal target.

Twelve stored receipt hashes (six per archive) were independently checked after
completion and all matched. V2 has seven ReadOnly control files and V3 has eight,
including its separate copy-stage checkpoint. ReadOnly/hash-sealed receipts are
not WORM storage. Earlier failed/cancelled records remain preserved separately.

To restore: obtain fresh approval, copy the complete chosen archive to its exact
absent original C: path with streams and recorded metadata, then verify every
`payloadHashes` entry in `verified-before-removal.json` and the metadata in
`source-inventory.json`. Check control records through `SHA256SUMS.json`. Do not
rewrite historical absolute paths/source locks or treat an old binary as matching
newer source merely because its directory was restored.

Final observed free bytes: C: 12,252,368,896; D: 60,209,573,888. Only the two
verified historical trees are claimed as archived/reclaimed; concurrent activity
prevents assigning every free-space change to this operation.

**I/OYIELD:** all owned archive workers are terminal and empty. No further copy,
hash, removal, package duplication or runtime action is queued by this work.
The private Tank check remains ready, unused and unlaunched.
