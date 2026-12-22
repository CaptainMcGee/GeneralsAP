# Scoped Archive Dependency Review

Subsequent explicitly approved action: [case archive completion and separate
proposal-only build review](Storage-Archive-And-Build-Prevention-2026-10-29.md).
The original pre-action findings below are historical; the case-prep C: tree
has since been verified into D: and removed under that approval.

Read-only review of these two exact directories under
`C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago`.
No archive, move, deletion, build, test, game or global scan was performed.
Only this small report was written. Free-space figures supplied by the parent
were not independently remeasured.

| Directory | Supplied logical bytes | Queried file allocation bytes |
| --- | ---: | ---: |
| `tank-slice-resume-20261026-a` | 5,780,478,907 | 5,788,992,608 |
| `tank-slice-case-prep-20261026-a` | 5,743,812,482 | 5,745,542,856 |

Allocation was queried using built-in Windows `FILE_STANDARD_INFO.AllocationSize`
and file identities, metadata-only, bounded to these roots. 4,663 and 715 files
respectively; no query errors, reparse paths or multi-link identities. Combined
unique queried allocation: 11,534,535,464 bytes. This excludes directory/MFT,
filesystem deduplication and snapshot effects; it is not guaranteed reclaimed space.

## Resume Folder: Not Safe to Relocate Wholesale Yet

- Current `tank-object-restore-fix-20261029-a/build_candidate.py` passes this
  folder's `native` qualification and `private-msvc` directory to the builder.
- Current `tank-object-restore-fix-20261029-a/verify.py` uses its private compiler.
  `native/compile-plan.json` pins `native/fixture.cpp`,
  `private-msvc/manifest.json` and current policy sources. The builder checks
  `native/compile/result.json`, `native/tests/result.json` and those exact pins.
- The compiler manifest also checks its original installed Visual Studio source:
  `C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x86`.
  Archiving the folder does not make this a standalone portable toolchain.
- `tank-save-restore-check-20261029-a/prepare_v2.py` compares newly generated
  proposal content with this folder's `proposal`. Previous package helpers also
  consume that proposal. Its historical source pins can be stale; keep the
  original record rather than silently rewriting it to claim current qualification.
- Unique evidence includes `before/` dirty-byte backups, baseline/preservation
  records, failed controller/build attempts, qualification receipts, proposed
  content, connected progress/acknowledgment tests and candidate-v4 delivery pins.
- The three main allocation consumers are `candidate-v2` (1,845,468,408),
  `candidate-v3` (1,846,235,936), `candidate-v4` (1,846,227,744 bytes). The private
  compiler is only 83,313,888 bytes. These older native output trees are better
  later archive candidates than the active compiler/qualification/proposal core.

## Case Folder: Better Whole-Folder Archive Candidate

- `case-v2/player-case/attempt-result.json`: consumed case
  `tank-mission04-3c912180ac1a`, PID 30884, terminal after 163.672 seconds,
  exit 4294967295, no timeout. Do not reinterpret this as a successful check.
- No process executable currently points into either reviewed directory.
- Scoped Save-folder inspection found no manual `.sav`; case-v2 retains unique
  `ArchipelagoState.json` with zero completed checks and receipt cursor 0.
  Preserve it, the private profile, native logs, launch plan, consumed-attempt
  markers, preparation/verification and failed/negative test evidence.
- `case-verification.json` explicitly pins original C: profile filenames.
  Both case manifests/source locks, runtime manifests, original launch plans,
  worker commands and baseline inventories retain absolute original paths.
- Allocation is almost entirely `case/runtime` and `case-v2/runtime` copies:
  2,870,011,160 and 2,871,039,984 bytes for their enclosing case trees.
- No references to either reviewed folder occur as protected keys in the latest
  2,035-file preservation baseline or latest candidate source lock, nor in the
  last fresh case's source locks. This is scoped evidence, not a global proof
  that every historical record or external chat is independent.

## Later Reversible Archive Requirements

Prefer the case folder first, subject to Matthew's explicit archive/removal
approval. Keep the resume compiler/native qualification/proposal core in place;
review its older native build subtrees separately before any removal decision.

A proposed destination, not created or authorized, is
`D:\Codex\GeneralsAP-archives\20261029\19f6\build\archipelago\<directory>`.
Stream-copy only after approval; preserve exact relative names, bytes, attributes,
timestamps and a complete before/after hash inventory plus original-path map.
Verify the independent D: copy before separately approved C: removal. Preserve
failed receipts and consumed markers; do not rewrite historical manifests.

While archived, historical original-path validators/rebuild commands are expected
to fail. Restore verified bytes to the exact original C: paths before using them.
Do not substitute a junction: `archipelago_stage_tank_runtime.plain_path` rejects
linked/reparse sources. The current qualified Tank build path does not accept
an arbitrary D: output: `archipelago_tank_slice_build.new_output` requires
integration `build/archipelago`; `scripts/build_foundry_candidate.ps1` independently
requires output and the private compiler inside this checkout's `build` directory.
The console worker alone accepts a new absolute output directory, but that does
not override either build boundary. There is no currently valid drop-in D: build
command. Future D: build support needs explicit reviewed changes to both checks,
fresh path/source-lock manifests and focused qualification, not an old CMake
cache reused in a different directory. This would require Matthew's separate
approval; no elevated permission is established or requested here.
None of these archive or relocation changes is implemented or authorized by this
review. Do not modify the current protected 2,050 paths.
