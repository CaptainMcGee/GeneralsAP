# Approved Case Archive and Further Proposals

Latest V2/V3 state: [both verified restorative archives complete](Archive-V2-V3-Complete-2026-10-30.md).
The [metadata pacing and V2 completion](Archive-Metadata-Pacing-And-V2-Complete-2026-10-29.md)
records the earlier stage, not a current V3 hold.
The earlier [safe checkpoint](Archive-V2-V3-Checkpoint-2026-10-29.md) remains historical evidence.

## Completed: Exact Approved Case Tree Only

Original:
`C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago\tank-slice-case-prep-20261026-a`

Verified archive:
`D:\Codex\GeneralsAP-archives\20261029\19f6\build\archipelago\tank-slice-case-prep-20261026-a`

Read-only, hash-sealed records are in the sibling
`tank-slice-case-prep-20261026-a.archive-records` directory. They include full
source/destination inventories, per-file and alternate-stream hashes, original
file identities, attributes, timestamps, owner/group/DACL, restoration map,
authorization, exact native PowerShell removal output and terminal receipt.

715 files / 5,743,812,482 logical bytes / 81 directories were verified. All copied
file bytes, streams, attributes, creation/write times and ACL fields matched.
The first verification stopped without deletion because 696 destination
last-access times differed. That failure and its inventories are retained with
their own hashes. Only destination access times were repaired; full content,
metadata and unchanged-source checks then passed. No bulk recopy was needed.

Directory-internal EOF/allocation bookkeeping differs for 20 directories; it is
recorded, not treated as transferable payload. NTFS file IDs/allocation layout,
journal history and audit SACL are not copied. Owner/group were not reassigned
but compared equal; DACL was copied and verified. Last-access times can change
again on future reads; the original values remain recorded.

Only after successful verification was the exact original C: tree removed via
`Remove-Item -LiteralPath` with absolute target/reparse/process checks. All 2,050
protected paths still matched after removal. No resume/compiler/proposal tree,
current world, authored data, combat setting, playtest or other case was removed.

At the terminal receipt: C: free **9,610,866,688 bytes**; D: free
**68,150,546,432 bytes**. A subsequent read showed D: 68,150,525,952 bytes after
receipt metadata was finalized. These are completion-time snapshots, not current
global-space guarantees. The owned worker exited 0 with an empty owned job and
no forced cleanup. The AP large-I/O slot is yielded; no further large read/copy
or gameplay/native check is started during the coordinator's Atlas operation.

The archive records are read-only plus SHA256-sealed, not WORM media. Restoring
requires fresh approval, an absent original C: path, exact byte/metadata checks
and preservation of historical C: paths. No junction or historical seal rewrite.

## Proposal Only: Three Older Native Builds

Only the already identified `tank-slice-resume-20261026-a/candidate-v2`,
`candidate-v3` and `candidate-v4` were reviewed through their existing manifests,
controller receipts, small log tails and targeted current references. No broad
resizing, move, deletion or build was performed for this proposal.

| Tree | Evidence and dependency | Recommendation requiring new approval |
| --- | --- | --- |
| `candidate-v2` | Native linked; whole controller failed during bridge build. Unique failed receipts and native executable/PDB; no completed combined candidate receipt. | First further archive candidate; retain complete failed evidence. |
| `candidate-v3` | Native/bridge completed, controller exit 0. Superseded by v4; no direct reference in the five latest reviewed save-fix helper directories. | Second archive candidate, preserving executable, PDB, bridge and provenance. |
| `candidate-v4` | Completed delivery baseline. `delivery-verification.json` pins it; `package-v2` and the now-archived case-v2 source locks reference its candidate, source lock, native receipt and compile commands at original C: paths. | Archive only with an explicit historical-package restoration plan; lower priority than v2/v3. |

Previously measured allocations were approximately 1.85 GB per tree; no new size
scan was performed here. Their native executable hashes are distinct:

- v2: `9cfbd033f1634cbb363f09262f53513d98b571a9ec4a9efeb3ada20a75a3f76e`
- v3: `275472ece3220045bafb7683ccfc918955eab887e2b7a1a2cc9b64118dfcb7ed`
- v4: `20a550634a30629029f82a91122294a40c05ba36afdaca61f20c3ee583f091ed`

Do not assume equal-length binaries are duplicate bytes. Preserve matched PDBs,
generated metadata, source locks, CMake/compile commands, logs and receipts. Object
files and libraries are build outputs, but bit-identical regeneration has not been
proved and source hashes alone are not complete historical source snapshots.
Whole-subtree archival is more conservative than deleting selected outputs.

Current build helpers still require the original `private-msvc`, `native`
qualification and `proposal` core. Leave these in place. Archived absolute-path
records remain historical; they are not silently repointed or reclassified.

## Prevention Proposals, Not Implemented

1. Reuse qualified native output for bridge-only packaging changes only after
   separating native, bridge and packaging dependency locks. Between v2/v3 and
   v3/v4, the recorded source-lock differences are the packaging helper and its
   tests, not native C++ files. Still require exact compiler/options/generated
   inputs and honest new receipts before reusing a binary; do not backdate proof.
2. Keep offline content/placement proposals and packages small. Materialize the
   full independent retail runtime only when a fresh foreground case is actually
   needed and all small source/profile/audio checks already pass. Do not build
   repeated 2.87 GB runtime copies merely to retry metadata/preparation reporting.
3. Keep a mutable build workspace distinct from finalized immutable candidates.
   Existing PowerShell `-Resume` checks checkout identity, but finalized receipts
   must never be overwritten or relabeled. Preserve failed receipts separately.
4. Retain independent ordinary files for mutable profiles/worlds and runtime
   files checked by `st_nlink == 1`. No hardlinks, junctions or sealed-path tricks.
   Explicit D: output support needs reviewed changes to both output-location
   guards, fresh manifests and qualification before use; it is not enabled here.

These are one consolidated future storage decision. No additional archive,
deletion, build or permission change is authorized or performed by this proposal.

## Subsequent V2/V3 Approval: Scheduling Review

Matthew subsequently approved exactly `candidate-v2`, then `candidate-v3`, for
the same archive/verify/remove procedure. Approval remains valid; neither has
been copied or deleted yet. Their proposed D: destinations were absent and the
recorded executable identities matched the expected review records.

HD2 process 5368 was active. Three bounded samples showed process reads of
431,757 / 34,795,907 / 3,550,969 bytes/sec and CPU counters of 789 / 696 / 841
(multi-core percentages), but physical-disk queue length remained zero. These
samples do not demonstrate disk saturation or actual gameplay harm. The hold
must not be described as a universal prohibition on copying while a game exists.

The current qualified console worker exposes only time/output limits, not CPU
priority, background I/O, throughput limiting or a contention pause/checkpoint.
Its creation flags do not select a reduced priority. The archive's SHA256 loop
reads 1 MiB chunks without pacing; its current robocopy command is unthrottled.
Throttling robocopy alone would not control multiple full source/destination and
protected-input hash passes. The existing deadline only aborts; it does not adapt
to gameplay I/O. No audited existing low-impact mode was found in these helpers.

Accordingly the exact archive approval is retained, but bulk I/O is held rather
than claiming unmeasured safety. Concrete missing controls are bounded hash/copy
CPU and I/O scheduling plus a safe contention checkpoint before removal. Adding
such a mode would be a new scoped implementation/qualification, not an existing
switch, and was not done here. No limits, global priorities/security, game state,
Atlas policy or native-launch permissions were changed. The AP archive slot is
unused until either scheduling becomes suitable or a qualified method is chosen.

## Low-Impact Helper Qualification

The subsequently approved scoped implementation is under
`build/archipelago/storage-low-impact-20261029-a/`. This supersedes the earlier
statement that no implementation was done, not its bulk-I/O hold.

The helper paces serial main-stream and named-stream copying plus every full
payload hash pass, uses 256 KiB chunks and lowers scheduling priority only for
its own process. Sustained resource pressure, missing counters, cancellation or
its 600-second internal deadline checkpoints without removing the source. This
remains inside the existing 720-second outer worker limit. Monitoring is not a
guarantee of undetectable gameplay impact.

Fresh tiny-fixture evidence is under
`D:/Codex/GeneralsAP-archives/20261029/storage-low-impact-mode-20261029-a/`:

- `tiny-fixtures-v2/result.json`: all 16 tests passed, including corruption,
  source drift, wrong ownership, cancel/resume during copy and verification,
  real NTFS named streams, pacing of all six payload passes and path refusals.
- `windows-qualification-v3/qualification.json`: actual owned background
  scheduling, valid resource counters, metadata-only Robocopy, exact timestamp,
  ACL/attribute and named-stream comparisons, and production-removal refusal
  controls passed. Attribute verification reads back the actual resulting flags.
- Both workers exited zero with no forced termination or remaining owned jobs.
  Earlier failed ACL qualification remains preserved, not relabeled successful.

These qualify the small primitives only. The production orchestration, immutable
source inventory, full final verification and literal-path removal gate still
need their complete review before use. No v2/v3 production archive copy or source
removal has started. The shared disk-work hold remains in effect; no game, GUI,
browser, audio or global scheduling setting was touched.
