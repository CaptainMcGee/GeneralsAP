# Offline Testing And Camp Placement Review

October 25, 2026. Current checkpoint; no Computer Use, browser, server, native
application, game or simulation was launched. No asset rebuild or download.
Work is in `codex/ap-framework-main-integration` (19f6). The authoring branch
(46e5), all settings, authored logic, combat records and playtest remain intact.
Both branches and the editor submodule already contain substantial dirty work;
none was reset, merged, committed or replaced.

## Current Checkpoint

This table supersedes interim completion wording below; earlier sections remain
as the record of what was known at each step. Review existing receipts before
repeating checks. None of these console checks establishes live game acceptance.

| Recent work | What is verified | Still missing |
| --- | --- | --- |
| Cluster editor offline workflow | Existing 14-group baseline, five focused review groups, strict TypeScript; deterministic map images, stable-ID proposals/diffs and read-only inputs | GPU appearance, native collision/pathfinding and live placement acceptance |
| Seeded camp update caller | The actual GameLogic object compiled; nine extracted caller cases plus three source checks passed | Native job had an unidentified surviving descendant; clean qualification, combined link and real spawning remain incomplete |
| Natural Boss win reporting | 26 actual-callback cases passed in a console fixture | Production callback compilation/link and real mission-to-bridge acceptance; native worker qualification remains incomplete |
| Bridge goal identity | Managed build and 28 focused assertions passed with clean job exit; duplicate keys/location IDs are rejected | Combined native/network acceptance, not another unchanged fixture run |
| Medal delivery and native admission | Bridge's 36 assertions plus three new native-path tests (81 compiled assertions) pass; the two affected production translation units compile separately | Combined candidate link, real Boss entry/save/reconnect and natural-win acceptance remain unverified |

The final medal preservation receipt confirms all **717 protected inputs** match,
with no game, browser, server, deployment or combat-setting change. Source and
worker hashes are recorded in
`build/archipelago/bridge-medals-20261025-a/verification.json`. The authoring tree
is preserved; current editor improvements live only in the AP integration copy.

### Work That Needs No Gameplay Decision

- Prepare separate camp-position proposals with `inspect`, `validate`, `propose`
  and `review`. Keep stable IDs, exact counts/radii, notes and originals. A
  candidate position is not an approved position or proof of a reachable fight.
- Extend focused console tests only when a new code path changes or an existing
  receipt exposes a concrete gap. Use fake/inert network inputs and actual
  production decision code, rather than counting absence of errors as success.
- The separately authorized medal-to-native source connection is complete; see
  `Operations/Native-Boss-Admission.md`. Its next follow-up also connects the
  existing Mission Intel dropdown to verified selected maps and that admission
  API (two focused tests, 37 compiled assertions, State/Shell objects compiled).
  The subsequent chosen-general handoff is also source-connected: five focused
  checks (55 new compiled assertions) and four affected production objects pass.
  Its native workers required owned-descendant cleanup and remain incomplete.
  The following AP ScoreScreen slice also source-connects return to Mission Intel
  (two focused checks, 32 new compiled assertions, one ScoreScreen object). Its
  native workers likewise remain incomplete after owned-descendant cleanup.
  Combined linking/live acceptance are still pending; no new medal/mission rule
  or fixture fallback was introduced.
- Investigate the native worker's exact owned descendants in a separately scoped
  observation. Do not guess their identity, weaken cleanup, or repeat the same
  already-passing caller fixtures to hide the incomplete qualification.

Concrete Hold/Win requirements, promotion availability and unfinished content
remain separate gameplay decisions. Natural camp rewards, leashes/assistance,
exact loadouts, save/reconnect and final display still need later authorized
runtime checks. The full matchup collection remains unstarted.

### Using The Editor Without Computer Use

The supported route is the AP copy's `tools/cluster-editor/OFFLINE-WORKFLOW.md`:
inspect an existing map, validate the existing camp document, apply a hash-bound
patch to a **new** proposal, then generate the overview and selected close-ups
against the original. Read the PNG/JSON artifacts directly; do not open a browser
or create a WebGL/audio device. The field diff, warnings, counts and source hashes
are the review record. This is sufficient for offline manipulation and review;
adding a second automation service or redesigning the UI is not needed now.

## What Was Rechecked

- October 23 combat-to-AP assessment, current Foundry integration notes,
  recovered-evidence report, mission requirement proposal, Tank check preparation
  and its stopped launch records, and the October 25 runtime caller correction.
- The AP branch's actual cluster-editor working files, not the older clean editor
  still checked out in the authoring branch. Both use submodule base e13c765;
  only the AP copy has the prior offline tool and renderer changes.
- File-based inspection/proposals, stable camp IDs, preservation checks, WASM map
  parsing, geometry tests, renderer resource handling and their documented limits.

Historical memory was a navigation aid only. Its initial Foundry architecture
notes are obsolete; Foundry remains a separate app and nobody needs to use its
interface to perform this integration. No UI was reopened or redesigned here.

## Findings That Still Matter

1. **The corrected AP game caller is not built or live-qualified.** The saved
   test omitted the legacy demo INI, exposing a caller that never dispatched
   verified seeded camps. The October 25 fix admits explicit slot references and
   restores regular ArchipelagoState updates. Three source-contract tests are
   useful, but they are not compiled or live lifecycle proof. The old candidate
   must not be used as though it contains that correction.
2. **Offline payload acceptance did not prove the camp spawned.** The stopped
   attempt's flushed log shows correct Tank Challenge selection, object loading
   and CRC frames through 1000. A black desktop capture is not a confirmed game
   renderer failure. The mission-options flag normally has a 90-second window,
   longer than the 46.578-second attempt. No natural camp reward or save/reload
   behavior was accepted. Keep receipt/parser, actual spawning and live gameplay
   as separate results.
3. **Recovered fights are not new counter approvals.** The retained recovery
   report verifies 45 distinct historical records across 21 exports: six
   calibration and 39 diagnostic fights. It explicitly approves no current-profile
   counters. Do not silently turn these or the 500-attempt ledger into completed
   full-matrix evidence, or repeat those fights just because exports overlap.
4. **Real seed content is still incomplete.** The saved-content path still has
   fixture-derived camps, incomplete placements/counter coverage, independent
   Hold/Win rules, promotion availability and item-effect limits. The mission
   table remains a proposal. Seven shuffled medals admit Boss; they neither beat
   Boss nor stand in for mission wins. Do not bypass these gaps with fixture
   fallback or free starting items.
5. **Editor geometry is not native collision or appearance proof.** Bridges,
   water, heights, tile quadrants and resource disposal have source/geometry
   checks. Actual GPU textures, picking, model hierarchy and dynamic mission
   state remain unverified. Proposed camp rings cannot prove locomotor paths,
   runtime center relocation or final spawned footprints.
6. **A real false obstacle was found and fixed.** `*Waypoints/Waypoint` entries
   were counted as spawn obstacles because the name filter only excluded bare
   waypoint names. The shared offline predicate now excludes waypoint metadata
   and native waypoint paths, while keeping actual object/build-list warnings.
   Tests retain a real warehouse as an obstacle negative control.
7. **Do not treat generic editor defaults as approved army sizes.** The old
   UI defaults remain 3/5/8; actual camp files have explicit root counts. No
   defaults, budgets, stats or placements were changed. The new report shows the
   exact counts instead of inferring them from a tier. The six-root Tank packet
   is still an isolated integration fixture, not a balance policy.

## Useful Improvement Completed

The existing `inspect -> validate -> propose` file workflow now has `review`:

```text
node scripts/cluster-tool.mjs review --input proposal.json --baseline original.json --map public/maps/GC_TankGeneral.map --out NEW-REVIEW-DIRECTORY
node scripts/cluster-tool.mjs review --input proposal.json --map public/maps/GC_TankGeneral.map --cluster STABLE_ID --out NEW-CLOSEUP-DIRECTORY
```

Run from `tools/cluster-editor` through the audited bounded console worker.
The command writes a deterministic 640px PNG and compact JSON with camp/root
counts, world coordinates, terrain height, spawn/guard/chase rings, water,
waypoints, bridge endpoint pairs, object/planned-building origins, warnings,
nearest engine labels and source/image hashes. The baseline comparison uses
stable IDs and shows exact changed fields, additions, removals, order and metadata.
No external image/font package, browser, graphics/audio device or service is used.

Malformed or wrong-map data, unknown focus IDs and existing output directories
are refused. Errors remain inspectable in a report with `ok:false`; a warning-
free schematic is not placement approval. Changes are proposals only. No browser
storage, authored data, native files or AP rules are written.

The real staged Tank check was projected into a separately labelled example;
no production source was substituted. Its original false obstacle warning was
the two waypoint markers above. The final review is under
`tools/cluster-editor/.offline-evidence/review-20261025-tank-qualified/`.

## Verification

- Existing 14-group offline suite, strict TypeScript and static build passed as
  the baseline, with eight real map hashes unchanged. No browser or WebGL.
- Five targeted groups pass on the final change: deterministic/nonblank PNG and
  projected pixels, focus/water/planned-building errors, exact stable-ID diffs,
  waypoint versus real-object checks, and real-map proposal/review round trips.
  Round trips also assert source hashes, notes/counts, malformed/wrong-map inputs,
  duplicate-output refusal and deterministic repeated artifacts.
- A final strict TypeScript check passes without rerunning assets or a build.
- Console receipts show bounded output/time, no GUI launch, no forced termination
  and exact owned-job cleanup. An initial snapshot used a wrong sibling path and
  failed read-only; its diagnostic is retained. The corrected snapshot completed
  before edits. No native launch was attempted.
- Preservation covers 392 previously recorded files, including 149 combat result/
  ledger files and the editor's source maps. Only the listed editor implementation/
  workflow files changed; new helpers/tests and this note are separate. Receipt:
  `build/archipelago/editor-review-20261025-a/`.

## What Can Continue Without A Design Decision

1. Compile and test the corrected native caller in the isolated candidate; then
   prepare fresh pinned runtime files offline. Current disk space is about 70 GiB,
   so the earlier 1.2 GiB storage blocker has cleared. This checkpoint does not
   perform that build or authorize launching it.
2. Use the existing geometry surveys plus the new close-ups/diffs to prepare
   clearly unreviewed camp placement proposals. Preserve map/camp IDs and radii;
   don't join different example IDs by proximity or rename them to force a match.
3. Strengthen caller/lifecycle tests where current checks only inspect source
   text. Keep bridge/parser and generated-data regressions narrow and offline.

Still requiring later human decisions or separately authorized live evidence:
adopting concrete mission/promotion rules, approving final content where gameplay
judgment is missing, and the single combined camp check (assistance/leashes,
stats/loadouts, natural kill/reward, save/reload). No full matchup run is started.
No new design question is needed to complete the current tooling checkpoint.

## Subsequent Single-Object Runtime Qualification

The separately requested follow-up stayed within one production compile target
and narrow caller checks. No placement proposals, UI changes, asset rebuild,
candidate executable link, runtime staging, deployment or GUI/game launch.

Executed checks:

- Ninja dry run for the Release `GameLogic.cpp.obj` target showed exactly a git
  metadata check and one C++ compilation. No CMake regeneration, PCH build,
  library/executable link, asset task or full runtime build was required.
- The actual x86 Release `GameLogic.cpp` compilation succeeded using that target
  and the existing MSVC/SDK/PCH. Five signed/unsigned warnings occurred outside
  the changed dispatch statements; no unrelated warning cleanup was attempted.
  The previous object was copied into the evidence directory before compilation.
- Three source-contract tests passed. A new tiny console fixture also passed
  nine cases using the actual map/tick caller statements extracted from production:
  absent systems, ordinary map, state without a seed reference, seed without the
  demo INI, changed map/save flag forwarding, legacy demo, state polling without
  enabled camps, ordered/exactly-once calls over two ticks, and null-safe ticks.
  Stub callees record calls only: this does not test real camp spawning, bridge
  IO, mission effects, combat behavior or save/reconnect acceptance.
- An initial fixture extraction selected a similarly named block from an earlier
  function and failed compilation. Extraction is now anchored inside
  `GameLogic::update` and bounded to the small dispatch block. The failed fixture
  and receipts remain preserved. Only the fixture was rerun, not production.

The combined compile/test worker and the later fixture worker required termination
of an owned descendant after the root command ended. The identity/cause is not
established. All four tests passed in the later worker (nine compiled caller
cases plus the three source checks), but its receipt remains **incomplete** under
the existing cleanup policy. The owned jobs reached zero active processes and
all handles closed. No cleanup rule was weakened, unrelated process killed or
background helper investigation expanded. Stop here: clean worker qualification
and the separate final link/live acceptance are still pending.

All protected hashes matched: original candidate executable, original private
runtime bytes, PCH, production source, map and combat records. `verification.json`
records the exact object/source hashes and protection count under
`build/archipelago/runtime-dispatch-qualification-20261025-a/`.

Exact source changes in this slice:

- `scripts/tests/test_tank_runtime_dispatch.py`: explicitly requested isolated
  fixture compilation/execution, bounded time and extraction checks. Without the
  explicit compiler/output settings it skips that build rather than starting one.
- `scripts/tests/tank_runtime_dispatch_caller.cpp.in`: tiny console-only caller
  recording fixture; no game libraries, graphics or audio.
- This review note. The already-corrected production `GameLogic.cpp` was not
  changed again. Generated object/fixture/logs stay under ignored build output.

### Focused Exit Diagnosis

Existing receipts and directly relevant caller/worker code were reviewed only;
no fixture, compiler, game, browser or native GUI application was rerun. The
premise that the fixture failed normal exit is incorrect: its subprocess return
code was asserted to be 0, its nine-case success message matched, all four tests
were OK, and the outer root command returned 0. The fixture source returns 0
after its checks and contains no process-launch or asynchronous worker code.

The **owned job**, not the fixture's root exit, remained incomplete. The console
worker waited for the root to exit, observed a nonzero active-process count for
up to two seconds, then terminated the owned job. Its receipt explicitly records
descendant cleanup, closed handles and zero active owned processes afterward.
No root timeout, pipe error, output overflow or failed assertion occurred in the
successful lifecycle-worker-b run. The initial extraction failure remains a
separate earlier test failure and was not relabeled.

Neither receipt records the surviving descendant's PID, image or parentage.
The existing evidence therefore cannot attribute it to a particular compiler,
linker, shell helper or runtime component. No concrete harness defect was
established; no code, grace period or cleanup policy was changed and no new
fixture run was justified by this review. All 717 protected hashes still match.
The immutable old failure receipts are hashed in `exit-diagnosis.json` in the
same qualification directory.

The next real gate is a separately scoped, console-only observation of exact
owned job members during the compile/test path, before forced cleanup. Do not
claim the fixture hangs, guess a helper identity, suppress the incomplete flag,
rebuild the product, launch the game or alter gameplay to investigate it.

## Independent Source Milestone: Natural Boss Victory Reporting

The approved completion review identified a missing natural Boss victory path:
ScoreScreen mapped only the nine playable general personas, so China Boss could
not obtain a mission runtime key. This follow-up implements that existing goal,
without waiting on the unrelated Tank/worker qualification or inventing mission,
promotion, economy or item rules.

For verified AP slot data, the natural Challenge victory callback now resolves
the current mission map and the loaded map through the existing exact retail/
legacy map-name table. They must select the same registered map and its key must
belong to the mission-key set before reporting. Thus a real Boss mission win can
emit the already-established `mission.boss.victory` without a nonexistent playable
Boss general index. Unselected/unknown/mismatched maps, missing metadata, invalid
slot references, non-victories, skirmishes and camp-only keys do not report wins.
The prior no-slot local general-index fallback remains intact. Receipt of medals
does not enter this callback. The seven-medal admission rule, independent Hold/Win
requirements, progression items, stable IDs and runtime check format are unchanged.

Changed source files:

- `GeneralsMD/Code/GameEngine/Include/GameLogic/APMapNames.h`: exact map-leaf
  normalization for native paths, stripping only the `.map` extension. The exact
  existing map names and aliases are not changed or guessed.
- `GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ScoreScreen.cpp`:
  selected-map-based verified victory reporting; legacy fallback unchanged.
- `scripts/tests/test_natural_mission_victory.py` and
  `scripts/tests/natural_mission_victory.cpp.in`: one explicit, bounded console
  fixture using the actual callback statements and real map-name header. Other
  game services are recording stubs, not a game runtime or reward simulation.
- This review note.

The single new check passed **26 cases**, covering Boss retail/legacy/case/path
variants, all seven main missions, mismatched/unselected/malformed map context,
missing systems, unverified data, mission-versus-camp keys, non-victories and
skirmishes, and the original local fallback. It does not execute the old passed
Tank fixture. No production/full build, asset rebuild, deployment, GUI, game,
browser, AP server or Computer Use was invoked. No placement/UI work was added.

The test root exited 0. Its worker again required owned-descendant cleanup and
therefore remains incomplete; all owned processes were removed and handles closed.
No helper identity is guessed, no cleanup rule changed, no retry or diagnosis
loop was started, and the prior clean-run gate remains incomplete. All **717**
protected hashes still match, including settings, maps, runtime and combat records.
Evidence: `build/archipelago/boss-victory-source-20261025-a/verification.json`.

This is a source/caller milestone only. Production compilation/linking of this
callback and natural in-game victory/bridge acceptance are later gates. Boss
admission delivery, concrete mission requirements and full seed completion remain
unfinished; no missing requirement was replaced by `true` or a medal.

## Independent Bridge Milestone: Unambiguous Goal Identity

The newly wired natural callback was traced through existing production code:
`markRuntimeCheckComplete` writes the selected runtime key, `MergeOutbound`
translates it through the seed map after seed/slot checks, and the network cycle
creates `StatusUpdate` status 30 when the selected Boss victory ID is complete.
Boss is intentionally excluded from ordinary `LocationChecks` because the AP
world represents its locked Victory as an addressless goal event. That normal
connection already existed; no new reward, medal condition or protocol was needed.

A real ambiguity was found instead: bridge mapping allowed two runtime keys to
share one AP location ID, and accepted repeated identical key/ID declarations.
For a malformed version-2 seed, a camp key could share the Boss victory ID and
make an ordinary camp kill satisfy the bridge's goal predicate. The reverse map
would also silently replace one identity. V3 has additional strict validation,
but the shared production mapping must not permit this in its legacy path.

`AddLocation` now rejects duplicate keys and reused location IDs before any
progress merge. Valid IDs, names and version-2 numeric progress compatibility
remain unchanged. The existing goal-packet decision was separated into the
small `BuildGoalStatusPacket` builder so the actual merge-to-goal path can be
tested without sockets. The real network caller uses that builder and still
sets GoalSent only after a successful send. No network retry or rule changed.

Exact files changed in this slice:

- `tools/bridge/GeneralsAPBridge/Program.cs`: reject ambiguous identity mappings.
- `tools/bridge/GeneralsAPBridge/ApNetworkBridge.cs`: reuse the unchanged goal
  decision through a network-free packet builder.
- `scripts/tests/bridge_receipts/ReceiptTests.cs`: explicit `--goal-contracts`
  entry point that skips the unrelated receipt suite.
- `scripts/tests/bridge_receipts/GoalTests.cs`: focused in-memory production-path
  assertions with explicitly synthetic version-2 data, never live seed content.
- This review note.

The managed console test project compiled with existing packages, `--no-restore`,
shared compilation off and node reuse off. Zero warnings/errors. Only the new
goal entry point ran: **28 assertions pass** for actual key/ID translation, Boss
status, non-goal camp/main wins, seven medal receipts not being victory, replay,
reconnect, same-seed nonce compatibility, wrong-seed/unselected rejection,
legacy numeric progress, and four collision cases. Rejected inputs and saved
progress remain unchanged. The 26 native caller cases were not rerun.

The first build command's unquoted MSBuild colon switches were split by
PowerShell and refused before compilation. Its receipt is retained; quoting
those arguments resolved the invocation without changing source or build policy.
The corrected build and focused test both exited 0 with no forced cleanup,
closed handles and empty owned jobs. All **717** protected hashes still match.
Evidence: `build/archipelago/bridge-goal-identity-20261025-a/verification.json`.

No socket, AP server, game, browser, native GUI, full game/asset build or deployment
was used. Seven-medal admission and authored Hold/Win remain unchanged. The prior
native-runtime clean-run qualification is still incomplete; this clean managed
check does not replace it. Next runtime dependency remains a separately built
combined candidate and authorized natural mission/bridge acceptance, not another
unchanged caller rerun. Native medal admission delivery and concrete mission/
promotion rules remain separate unfinished work, with no invented defaults.

## Independent Item Milestone: Medal Ownership Reaches Inbound

The next accepted source gap was the missing medal delivery leg. The bridge
previously skipped all seven existing medal items because they are not unit-group
unlocks. It now derives and persists `receivedVictoryMedals` from synchronized,
fully named AP receipt history, and includes a validated independent copy in
inbound. It never uses completed missions to grant medals, never treats receiving
all medals as winning Boss, and leaves the native unlock receipt kinds/sequences
unchanged. Missing history or delayed names preserves the saved set.

Exact source changes in this slice: `ApNetworkBridge.cs` (canonical seven-item
ownership derivation), `Program.cs` (validated optional inbound field),
`ReceiptTests.cs` (focused `--medal-contracts` entry), and new `MedalTests.cs` in
the existing bridge test project. Documentation adds
`Operations/Victory-Medal-Handoff.md` and this note. No authored rule or item value
changed; no money, promotion, medal ID, item mode or location family was invented.

Only the new managed console path ran: **36 assertions passed** for mapping,
history/name synchronization, replay/reconnect, duplicate medals, retained unit
receipt sequence, no automatic mission/goal, legacy omission, malformed data and
inbound isolation. The small managed fixture build used existing packages with
`--no-restore`, no shared compiler/node reuse, zero warnings/errors. Both jobs
exited 0 normally, without forced cleanup, and released all owned processes.
No unchanged goal/native caller suite, product/asset build or GUI/game/server
was run. All 717 protected inputs still match; the older runtime clean-run gate
remains incomplete. Receipts: `build/archipelago/bridge-medals-20261025-a/`.

Native Boss admission is deliberately **not claimed complete**. It must consume
this metadata through the existing native seed/slot admission transaction, not a
menu-side file reader or invented shortcut. That requires changing the currently
protected `ArchipelagoState.cpp` and then the central mission-entry path. The
explicit 717-file freeze prevents safely completing that consumer in this slice.
The next dependency is authorization for those targeted source/lock changes, not
another gameplay decision or another run of already-passing tests. Concrete
Hold/Win and promotion availability rules remain independently unresolved.
