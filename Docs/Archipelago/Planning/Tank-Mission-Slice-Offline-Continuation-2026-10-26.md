# Tank Slice: Offline Continuation

October 26, 2026. Work stays in `codex/ap-framework-main-integration`.
Outputs: `build/archipelago/tank-slice-resume-20261026-a/`.
No game, GUI, browser, audio device, server, simulation, install or playtest
replacement is authorized or performed. Foundry requires no human authoring.

## Compiler Helper Fix

The first pass's `native-v3` failed process qualification because installed
MSVC's optional `vctip.exe` remained alive after the compiler exited. That failed
receipt remains unchanged. No worker timing, failure rule or cleanup policy was
relaxed and no unrelated process was terminated.

`scripts/archipelago_private_msvc.py` makes an independent exact-byte copy of the
existing Hostx64/x86 compiler tools, omitting only `vctip.exe` and its config.
It hashes every copied file and both omitted original files, verifies installed
sources remain unchanged, and refuses a modified private layout. It does not
patch, rename or remove installed tools or write registry/global settings.

The console jobs also set process-local developer-shell, PowerShell, vcpkg and
.NET telemetry opt-outs. The developer-shell variable alone is not claimed to
disable compiler uploads; this compiler build is qualified by actual clean
owned-job receipts. There is no promise that arbitrary future MSVC versions have
the same behavior. The existing worker still rejects GUI roots and incomplete,
timed-out or forced-cleanup work.

Research references: [Microsoft's compiler environment reference](https://learn.microsoft.com/en-us/cpp/build/reference/cl-environment-variables)
and [LibreOffice's actual developer-shell change](https://gerrit.libreoffice.org/c/core/+/146677).
The latter establishes the developer-shell opt-out only, not a general VCTIP
guarantee. The installed compiler binary's own strings identify the optional
uploader and its process behavior; no uploader command or permanent opt-out was run.

## Connected Checks

- **66 Python tests:** optional promotions, required-rule exclusion, legacy
  policies, stable camps, production requirements, private compiler copies,
  bridge source staging and exact map lookup.
- **2,145 native assertions:** current production admission/reconciliation,
  exact receipt parsing, durable permissions and actual bounded recorder
  writer/reader, including the final missing-mode parser fix.
- **735 managed optional-promotion assertions**, plus the existing receipt,
  legacy-promotion, medal and Boss-goal checks on production bridge sources.
- **45 connected progress assertions:** 22 through actual root-dispatch,
  seeded reward, save/outbound and load methods; 17 through actual bridge
  mapping, session files, reconnect and simulated acknowledgment; six through
  the native receipt reader after acknowledgment. There are 22 camp checks and
  one separate synthetic Tank-victory dispatch, with no direct medal or Boss goal.
- **33 existing lifecycle tests:** actual extracted selection/general-handoff,
  victory/score-return, runtime-dispatch and guard methods, plus camp contracts.
  No compiled test is skipped. Deliberately failing old-guard controls remain
  separate expected negative cases, not positive gameplay evidence.
- **3,437 shared loadout vectors** through native validation, with frozen
  health/damage/protection, assistance, leash and child-order policy checks.
- **Actual AP exporter:** 22 exact roots and the optional policy survive.
  Staged Ranger, Missile Defender, Humvee/factory and Tomahawk/technology
  ownership still works; incomplete real generation correctly refuses.

The root check uses production code extracted verbatim, with inert service
objects; it does not run an engine or pathfinder. Corrupt saves, wrong seeds,
unregistered children, ordinary/nonlocal kills, duplicate callbacks, failed
commits, pending checks and replay are negative controls. A failed save retains
the old committed file and does not publish a new outbound reward; the live
pending state commits when saving succeeds. This is not a guarantee that a
process killed before its first successful commit can recover memory-only work.

`loadFromFile` is executed, including its durable decoding and state swaps;
engine unit/cache services are inert. The final acknowledgment is simulated
using the actual bridge's in-memory network state, not a live AP connection.
Neither synthetic Tank victory nor recorder output qualifies natural victory,
combat balance, earned XP, a mission route or server acceptance.

## Build and Packaging

The one preparation entry remains `scripts/archipelago_prepare_tank_slice.py`.
Default `inspect` stays read-only. Building now requires a verified `--toolchain`
as well as SDK/dependencies, qualified component checks and a new output.
The existing candidate builder receives explicit private compiler/linker paths;
it only configures and links, never runs install or the resulting game.

Three additional offline defects were found and fixed:

1. PowerShell combined an absolute output path with the repository path. It now
   distinguishes absolute versus relative requests before the containment check.
2. A production bridge build with an external intermediate directory included
   stale generated C# under its original `obj`. It now builds an exact
   source-only copy, keeping those old files untouched. A regression test
   confirms generated files are excluded rather than deleted.
3. Packaging looked for the map among geometry-database hashes. The exact map
   is actually pinned by the placement survey. Packaging now verifies that
   survey and requires exactly the Tank map, rejecting changed/wrong map bytes.

All failed source/build/package receipts remain in this output directory. New
attempts use new directories and changed inputs; none overwrites a failure or
weakens qualification. Native compile/link warnings from older engine code are
retained in bounded-run logs; they are not described as a warning-free build.

The final intended candidate is `candidate-v4/`; the inert private overlay is
`package-v2/`. `delivery-verification.json` is the authoritative completion
receipt after checking both. It checks current source locks, executable/bridge
hashes, exact package contents, clean worker exits and absence of active flags
or userdata. The GUI game executable is inspected as bytes only, never executed.

Retail archives are referenced by hash, not duplicated. The overlay contains
the matched candidate, production bridge, map/config/Marauder correction and
self-contained candidate AP world. It is not an activated installation; no
launch permit, player profile or launcher is created.

## What Remains Outside Offline Proof

Three Tank camps and their positions/weaknesses remain proposed, not qualified
combat results. Medium retains its original six identities and boundaries.
The frozen combat profile and authored donor files are unchanged. The native
pathfinder, camp assistance/return under real scripts, exact spawned effects,
actual promotion/power behavior and natural kill/victory/save play still need
separately authorized foreground checks.

Independent mission Hold/Win qualifications remain empty, including Boss;
current-profile counter evidence is not manufactured. Optional promotions are
useful-only and cannot satisfy required rules. This slice does not enlarge the
23 Tank locations to fit its item pool, precollect everything, substitute a
medal for victory or turn a component fixture into a playable AP seed.

After final preservation and delivery receipts pass, the next live step is
still one fresh, explicitly authorized Tank check, not a full matchup batch.
No such launch is authorized by this offline continuation.

## Delivery Status

`delivery-verification.json` passed. Offline connections are verified with the
limits above; the separate native candidate linked; the matched production bridge
built with zero warnings/errors; the inert private overlay is prepared and its
exact file inventory verified. Gameplay, server acknowledgment and a playable
generated seed are not tested or approved. Candidate SHA256:
`20a550634a30629029f82a91122294a40c05ba36afdaca61f20c3ee583f091ed`.

The preservation check rehashes the starting source/evidence inventory, verifies
all changed originals remain backed up, and separately compares the playtest
installation to the existing retained installation inventory. Its final results
are in `preservation-report.json` beside the delivery receipt.
