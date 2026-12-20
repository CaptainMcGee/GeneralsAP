# Tank Mission Progression and Optional Promotions

## Approved Implementation Sequence

October 26, 2026. Matthew approved the expanded plan in chat. Implementation is
in `codex/ap-framework-main-integration`; the authoring branch is preserved.
The earlier narrower handoff below is historical wherever it conflicts with
this sequence. No game, GUI, browser, server, simulation or deployment is allowed.

1. Snapshot dirty source, submodules, settings and historical evidence, and back
   up exact existing implementation bytes. New outputs only.
2. Prepare a separate three-camp Tank proposal: eight Red Guards (Easy), existing
   four Tank Hunters/two Battlemasters (Medium), four Emperors/four Helixes (Hard).
   Preserve the existing Medium IDs and frozen stats. Placement/counter evidence
   remains unapproved; do not force generation or alter authored source.
3. Add `shuffled_optional` without changing earned/shuffled modes or the default.
   Include real selectable unit promotions and General's Powers for supported
   generals. Items grant free permissions, not rank/points; native buildings,
   cooldowns and mission restrictions remain. Multi-level powers are progressive.
4. Keep every new-mode promotion useful and unavailable to required AP logic.
   Extend Python/bridge/native policy and progressive receipts consistently;
   preserve old IDs/policies and reject incompatible same-seed replacement.
5. Check staged item/build paths, mission/camp handling, durable synthetic
   progress and recorder I/O with actual production components and inert services.
   Propose Hold/Win separately; no fabricated gameplay qualification.
6. After affected checks pass, link/package one isolated candidate with bounded
   owned-console work. Stop on tool/build/qualification problems. Never install
   or launch it. Report connections, build, package and live gaps separately.

Starting preservation and work receipts: `build/archipelago/tank-slice-20261026-a/`.
The baseline pins 19,799 files, including 2,469 additional evidence paths.

### Current Implementation Status

The continuation completed the offline component connection, separate candidate
link and inert package verification. Gameplay and full seed generation remain
unqualified. The current completion receipt is
`build/archipelago/tank-slice-resume-20261026-a/delivery-verification.json`.

October 26 continuation: the private compiler fix and final native component
checks now pass without forced process cleanup. The connected 22-root progress
round-trip and mission/guard lifecycle checks also pass with inert services.
See [Tank-Mission-Slice-Offline-Continuation-2026-10-26.md](Tank-Mission-Slice-Offline-Continuation-2026-10-26.md)
for the current candidate/package receipts. The earlier stop below remains a
preserved historical result, not the current compiler status.

The expanded sequence is partially implemented. See
[Tank-Mission-Slice-Offline-Results-2026-10-26.md](Tank-Mission-Slice-Offline-Results-2026-10-26.md)
for current receipts, exact limits and remaining work. Do not treat the older
narrower handoff's status or a successful older native receipt as current build
qualification.

The three-camp proposal, persistent identities, native promotion inventory,
optional Python/bridge/native implementation, staged ownership checks and actual
AP exporter checks are present. No production mission or counter qualification
was added. The final native component compiled but failed process qualification
because its owned `vctip.exe` telemetry child remained active after compilation.
The worker cleaned it up and marked the receipt incomplete. Candidate building,
final native execution and combined runtime packaging stopped at that boundary.
No unchanged compiler retry or global telemetry setting change was made.

## Historical Narrower Handoff

October 26, 2026. Implementation handoff for GPT-6.1 Sol or GPT-6.1 Terra.
Status: planned, not executed. This plan follows the current World Vision Review.
It supersedes older work-order suggestions to keep extending the Pathfinder
recorder before connecting the mission. It does not supersede approved gameplay
rules, preservation requirements, or the prohibition on game and GUI launches.

## 1. Deliver One Connected Mission, Not Another Testing Subsystem

Prepare the smallest coherent Air Force versus Tank mission package: receive
real AP item identities, make their legal build options available, enter the
correct Challenge mission, spawn the existing camp, carry a natural root check
through the bridge, save progress, and return to mission selection. Offline work
must exercise those connections with clearly identified test inputs. The later
gameplay check establishes whether the connected experience actually works.

The player-facing purpose is simple: a received unit or building should give the
player a sensible new choice against Tank's army, while the mission continues
applying its normal pressure. No manual Foundry work, copied JSON, new menu,
new location family, or larger item catalog is required to deliver this slice.

"Complete offline" means all supported components exchange the same data, the
candidate contains the reviewed source, and the remaining live observations are
precise. It does not mean a beatable AP seed, qualified mission route, accepted
camp placement, successful server exchange, or completed game has been proved.

## 2. Preserve the Existing Decisions

- Implement in `codex/ap-framework-main-integration` at
  `C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP`.
- Treat `codex/logic-foundry-authoring` at
  `C:/Users/Matt/.codex/worktrees/46e5/GeneralsAP` as a preserved source. Do not
  merge dirty trees, change its submodules, regenerate its data, or relabel results.
- Preserve combat values, budgets, YAML defaults, authored weaknesses, placements,
  item/check identities, old packets, profiles, saves, launch cases and receipts.
  All new artifacts go into a fresh integration output directory.
- No game, GUI, browser, desktop inspection, focus/input change, audio-device
  initialization, AP server, deployment, playtest write, or combat simulation.
  Do not create or consume a launch permit. Hidden games are not headless.
- Use the existing bounded console worker for audited headless/audio-free jobs.
  Keep its process ownership, cleanup policy and truthful incomplete receipts.
  No global compiler/telemetry/security changes or unchanged retries for a green log.
- Do not retune AI. Preserve camp assistance, AP leashes, accepted player fixes,
  Easy-only crush delay, exact rank/loadouts, no defender leveling and tier HP
  applied once. Ordinary enemy armies and player-issued commands stay outside
  camp behavior. No lab army orders, speed, money, power or staging in gameplay.
- Hold/Win are AP estimates of what a usable general can achieve, not new timers,
  extra reward locations, or an instruction to beat the mission before a Hard
  camp physically exists. Keep current runtime behavior and separate AP rules.
- Easy needs no mission gate; Medium needs Hold; Hard needs Win. Win also needs
  Hold on the same usable general. Seven shuffled medals admit Boss; natural Boss
  victory completes the world. A mission win does not directly grant its medal.

## 3. Starting Point Verified for This Plan

| Area | Current state | Implication |
| --- | --- | --- |
| Mission | Air Force, `CHALLENGE_0`, `Mission04`, `GC_TankGeneral` | Resolve by real chosen general and exact map; never first-mission fallback. |
| Seed starter IDs | `[0,3,6]`: Air Force, Tank, Toxin | Preserve this fixture selection; do not repeat the old Stealth label for ID 6. |
| Camp | `rocket_tank_hold_medium`, `c00`: four `Tank_ChinaInfantryTankHunter`, two `Tank_ChinaTankBattleMaster` | Existing six-root component, not a new default camp-size policy. |
| Root checks | `cluster.tank.c00.u01` through `u06`, IDs `270040001..270040006` | Preserve each root and index across stages/replays. |
| Camp requirements | Medium, Hold, Anti-Rocket Infantry and Anti-Tank | Do not remove requirements to make the component into generated content. |
| Proposed center | `(1370.599839791881,731.4448688937007)`, spread 225, defend 375, chase 500 | Existing unapproved test placement; native path/mission review still needed. |
| Camp scaling | Existing fixture: HP 3.0, damage 1.25, rank 2, plus frozen profile protections | Copy the full hashed profile, not just these three numbers. |
| Six receipt fixture | Rocket Infantry, Infantry Vehicles, War Factories/Arms Dealers, Artillery, Strategy Buildings, Miscellaneous Infantry | Preserve exact existing AP IDs and sequence; no live automatic grant schedule. |
| Native production candidates | Air Force Missile Defender, Humvee, Tomahawk; Pathfinder separately | Source proves build requirements, not these armies' ability to hold/win. |
| Evidence | No current-profile approved camp counter in the recovered records; real Hold/Win and mission-evidence catalogs empty | Production generation must remain blocked. Do not rerun old diagnostics offline or fabricate trial proof. |
| Recorder | Twelve focused tests and eight-caller `/Zs` check passed in the preceding task | Native writer I/O and linked runtime are not established by syntax checking. |
| Mission/menu/save fixes | Guard entry/return, first-save ordering, selected-general entry, score return, promotions and free upgrades exist in source | A current combined candidate must include them together; old executables do not prove this. |

The starting content is a mixed camp. Single-unit trial data is not proof of this
mixed encounter or the whole Tank mission. Keep the existing conservative broad
weakness rule: do not shrink the approved defender catalog to make a tag pass.

## 4. Work Order

### Step 1: Establish One Current Source and Package Inventory

Use `archipelago_integration_snapshot.py` and the existing source locks to record
the actual dirty starting state, not only HEAD. Include native/AP/bridge sources,
both submodule states, loaded INI/map inputs, combat profile, authored exports,
results/ledger, candidate dependencies and relevant test tools. Back up exact
dirty bytes before editing any existing file. Distinguish already-existing drift
from this implementation's changes; never repair a historical receipt in place.

Create one small slice manifest and a human-readable status file. Reuse the
existing schemas instead of inventing another AP seed-data version. The manifest
identifies the source/component/profile/map/build, exact camp roots, fixture
inventory, files produced, and pending gates. Use paths relative to the package;
keep developer-machine source paths in the local build report, not exported data.

Every stage must separately report input preservation, component tests, build,
packaging and gameplay qualification. `launchAuthorized`, `gameplayVerified`,
`serverAcknowledgmentVerified` and `productionSeedReady` remain false.

Acceptance: repeating a preparation with identical inputs into a different new
directory produces equivalent content after excluding output paths/run IDs.
Reusing an existing output directory or detecting changed protected inputs refuses
before replacing files. A missing dependency stops that stage; no auto-download.

### Step 2: Connect the Item-to-Army Path

Build a small offline sequence using the current registered AP identities and
actual bridge handlers, not direct insertion into native unlocked sets. Keep the
old six-item fixture intact. Derive disposable test sessions for these stages:

| Stage | Receipts available | What must be checked |
| --- | --- | --- |
| Baseline | Explicit existing starter permissions only | Native baseline buildings/units stay separate from received items; no guessed starting money or rank. |
| Rocket Infantry | Add the existing Rocket Infantry receipt | Missile Defender's exact Air Force path opens; unrelated general variants do not. |
| Mobile force | Add Infantry Vehicles and factory receipts in both orders | Humvee becomes logically fieldable only with both; physical production still needs the real finished factory. |
| Siege option | Add Artillery and Strategy Buildings in both orders | Tomahawk still needs its own unlock, factory and actual technology path. |
| Optional promotion observation | Add Miscellaneous Infantry | Pathfinder remains unavailable without its separate native science; it is not needed to validate the base receipt path. |

These are receipt scenarios, not a proposed forced item order for generated seeds
or an automatic delivery script for the later game check. Baseline permissions
must come from verified native build facts. AP ownership of a building permission
is not the same thing as an already-built structure.

Exercise missing item, missing facility, missing technology, wrong general,
cross-faction mixing, malformed receipt, sparse sequence, duplicate/reordered
delivery, reconnect and policy mismatch. Assert exact changed state and unchanged
rejected state. Use the actual `CollectionState` and installed location rules
where relevant, with synthetic qualifications kept inside tests only.

Add bounded component coverage for the already-supported money/production and
free-upgrade receipt paths if it is missing from this connected route. Use
separate disposable cases, current values and one relevant native upgrade, not
extra grants in the base mission fixture. Assert idempotence and the actual
documented point of effect; do not turn Starting Money into repeatable mid-mission
cash or retroactively assume a production rule. Do not change copy counts,
prices, classifications, defaults or useful-item dependencies.

Acceptance: a compact report shows which exact unit each real receipt permits,
which building/technology/science is still needed, and what the native build
component actually accepted. No ordinary enemy, camp, wrong-general or retail
negative control receives these player entitlements.

### Step 3: Finish Recording Only Where It Supports This Mission

Close the known gap with a small compiled console test of the actual
`TankPathfinderObservation.h` writer. Do not start the engine to test a file writer.
Use disposable files and inert callbacks; no graphics, audio, networking or real
player profile. Exercise exclusive create, flush/readback, pre-existing output,
invalid configuration, escaped labels, record/size bounds, failure reporting,
seal/close and interrupted/truncated files. Feed emitted bytes to the existing
Python inspector. Do not relax its rules merely to accept a synthetic transcript.

Retain current kill/XP/science/lifecycle hooks. Confirm hook order with actual
extracted production methods where feasible, and identify stubbed services.
Unknown XP sources, reset without clear, exhausted record limits, lost context,
unmatched before/after pairs and missing return remain unknown/incomplete. Add
only a missing field needed to distinguish a concrete acceptance failure.

The recorder must remain passive, bounded and optional. Saturating it must not
stop the game, lose AP progress, or make a partial record count as complete.
Do not increase caps or add per-frame/unit tracking for a general-purpose mission
analytics system. Do not expand the exact Pathfinder observer to imply coverage
of earlier inventory stages when its context requires all six receipts.

Acceptance: compiled writer bytes round-trip through the real reader; duplicate
output is preserved; faults cannot change game state. Report process exit,
engine return, successful file close, script victory, natural victory and server
acknowledgment as different facts. Recorder output alone qualifies none of them.

### Step 4: Verify the Existing Camp and Mission Lifecycle Together

Refresh the read-only Tank placement/source audit using the cluster editor's
console/map utilities. Keep the current proposed center, radii, six roots and
original map intact. Check full root footprints, native placement predicates,
sampled connectivity, start/build-list neighborhoods and script/team references.
Do not silently relocate failed roots, trim the camp or approve a sampled site.
If it fails a known static condition, retain the failure and prepare a separate
placement recommendation; do not package that camp as cleared for a game check.

Connect the existing component tests across camp registration, owner/team, rank,
exact templates, frozen protections, loadout and health application. Include
guard entry without a target, valid/stale targets, assistance with leashes on,
inside-area return without center convergence, outside return and reset cleanup.
Retain ordinary armies and player guard commands as negative controls. These
tests use decisions, not a fake pathfinder presented as terrain proof.

Use the actual root-death and progress methods with recording stubs to show:
one registered root produces its stable runtime key once; children, ordinary
enemy kills, stale object IDs and duplicate callbacks do not create extra checks.
Assert the current death/cleanup distinction. Test mission reload, ownership
changes and root tracking cleanup without redesigning reward timing.

Connect exact mission selection, chosen-general validation, ordinary game-queue
preparation, natural victory reporting and score return through existing extracted
methods. Stub the actual game/window/sound calls and assert they are not executed.
Wrong campaign, self-match, stale seed/source, loss, quit, replay and repeated
Continue must not fabricate victory, choose another mission or grant a medal.
Do not execute a synthetic victory through a real runtime.

Acceptance: six stable root records; no double scaling/reward; correct Tank/AF
ownership and mission identity; no legacy demo fallback; both path/guard fixes
present in tested source. Actual pathfinding, assistance, visuals and pressure
remain pending, even if all static and component checks pass.

### Step 5: Prove Durable Progress Across the Whole Offline Path

Reuse `archipelago_verify_offline_path.py`, bridge receipt tests, native progress
fixtures and actual AP exporter. Add only the glue needed to carry the Step 2
receipts and Step 4 synthetic completion through the same disposable case.

Trace one explicitly synthetic camp death through:

`registered root -> native committed progress -> outbound runtime key -> bridge
location ID -> fake server handler/ack -> reconnect state -> native reload`.

Use real production parsers/handlers and atomic file code wherever testable, with
in-memory network transport. Do not open a socket or claim a real server accepted
it. If a native persistence method needs engine globals, extract/call the actual
method with inert services rather than rewrite its algorithm in a test.

Check interruption before commit, after native commit but before bridge pickup,
and after submission but before acknowledgment. Pending checks must survive and
be eligible for retransmission; observable rewards/progress must not duplicate.
Require durable deduplication, not an unrealistic promise of exactly-once network
transmission. Test the repaired first-save directory ordering with actual temporary
I/O, denied/unavailable destinations through a test seam, corrupt/truncated
snapshots, wrong seed/slot/profile and reconnect with delayed item names.

Also trace one synthetic `mission.tank.victory` through its distinct mission
location mapping. It must not produce a Tank medal receipt or Boss victory. A
received Tank medal is an independent item. Other missions/Boss remain regression
negative controls, not additional content work.

Acceptance: local completion, pending submission, fake acknowledgment and loaded
progress are separately inspectable. Only recognized seed-bound roots/mission
events affect progress. Existing save files and real results are never inputs to
write tests. A failed persistence step cannot be reported as a delivered item or
committed reward.

### Step 6: Prepare Tank Hold/Win and Promotion Decisions Without Inventing Proof

Keep real `PROVEN_MISSION_ALTERNATIVES` and `QUALIFIED_EVIDENCE_REFS` unchanged.
Do not implement an evidence-label allowlist shortcut or use camp trials as full
mission proof. Write a separate Tank-only candidate route description referencing
actual unit/building requirements and the existing map-script findings.

Candidate Hold question: can a functioning base maintain resources, production
and defenses against Tank's actual normal attacks with this non-promoted force?
Candidate Win question: can that same general reach and destroy the enemy's
build facilities without requiring a Hard camp whose own access depends on Win?
Missile Defenders/Humvees/Tomahawks are hypotheses, not already-qualified answers.
Do not require all three by default if future evidence supports a cheaper route.

The candidate record must distinguish units used from units actually necessary,
starting permissions from receipt items, physical structures from permissions,
innate effects from acquired upgrades, and native money from AP buffs. Record
the expected decision the receipt changes. No arbitrary timer, economy floor,
loss threshold, mission repeat count or guaranteed XP source becomes a rule.

Validate the proposed dependency graph offline: one usable general throughout;
no self-locked promotion; no Hard/Win cycle; no required useful-only item; no
unproven broad weakness or Anti-Elite combination. Preserve the difference between
an impossible whole-seed starting state and a Generals player legitimately waiting
for another AP game's item. Do not require the base kit to clear every Easy camp.

Promotion policy for this slice:

- Keep current earned/shuffled options, default and classifications unchanged.
  Matthew's useful-only shuffled idea remains a recommendation, not permission
  to silently flip existing progression items or require an optional reward.
- Keep the base Tank candidate independent of Pathfinder and other unproved
  promoted-unit paths. Earned promotion observations are supplemental, not a
  prerequisite for receiving/building the base candidate units.
- Existing shuffled delivery can be checked in a separate offline fixture using
  the existing policy. It must not leak into the earned fixture or grant unit,
  facility, rank, XP or unrelated sciences. Mission hide/disable rules still apply.
- A later useful-only implementation first needs supported required routes that
  do not rely on those promotions. If a route needs one, that item's logical
  classification cannot remain useful. The current registry concerns ten
  unit-unlocking sciences, not the full General's Powers menu.

Acceptance: a readable Tank route proposal, precise missing gameplay evidence,
and unchanged production rejection for insufficient evidence. The one-camp
component has too few locations for the whole existing item pool; do not add
dummy checks, truncate items, precollect everything or weaken generation to force
a self-contained random seed. Future full-world filling remains separate.

### Step 7: Link and Assemble One Current Isolated Candidate

Do this only after relevant component tests pass and the build command has been
audited as console-only. Reuse `build_foundry_candidate.ps1` and existing local
dependencies, adjusting only demonstrated isolation/connection defects. Review
the actual configure/build targets for hooks, GUI tools, downloads, install and
post-build execution before invoking them. None is permitted.

Use a new build directory, isolated generated metadata, objects, PDBs, bridge
outputs and source lock. Do not link old objects/PCH against changed headers
without a valid dependency build. Compile all affected callers and link the
candidate from one coherent source state. Do not repeat a syntax-only pass as a
substitute for linking. Pin the actual compiler, SDK and dependency inputs; no
system repair or telemetry work belongs to this plan.

Use bounded jobs with limits recorded before execution: ordinary focused console
checks at most 120 seconds/1 MiB output each; a separately declared candidate
configure/build budget at most 20 minutes/4 MiB output, with existing concurrency
limits. Stop on timeout, output overflow, unowned work, failed cleanup, unexpected
file changes or an incomplete receipt. Preserve diagnostics. Do not extend limits
or retry unchanged commands automatically. Independently useful offline analysis
may continue while a blocked build remains honestly blocked.

Stage only a new private runtime/profile using the current copied retail assets
or verified read-only source copies. Estimate size first. Do not duplicate the
multi-gigabyte archives unnecessarily, use writable hardlinks to playtest, or
delete previous packages to make room. All writable profiles, receipt files and
progress outputs must be new and private. Muted private configuration may be
prepared as inert files, never by initializing audio.

The existing six-root content and six-item mission fixture must remain distinct
from real generated seed data. Preserve supported version-3 model/promotion/free-
upgrade policies consistently through Python, bridge and native parsing; do not
downgrade to legacy data to get a pass. Keep launch policy disabled and no game
command executable by the default preparation entry point.

Acceptance: a linked, uninstalled, unlaunched candidate and matched bridge/package
with source/tool/asset hashes, fresh manifest and accurate pending status. Verify
the final bundle with the actual native console reader and network-free bridge
handling. No stale binary, stale source lock, leaked user path, overwritten
profile or unqualified placement is labelled ready for play.

## 5. Required Test Assertions

Use existing suites where they cover the same current bytes. Re-run changed and
dependency-affected cases, not every historical suite after each edit. Source-text
assertions may supplement, not replace, actual state/file/handler assertions.

| Risk | Required negative or interruption case |
| --- | --- |
| Receipt makes an impossible army | Missing unlock/factory/tech/science; unrelated selected general; unfinished building. |
| Optional item becomes mandatory | Removing useful money/upgrades/promotion cannot secretly satisfy or break an unapproved required route. |
| Fixture passes as real content | Full generation still refuses missing counters, placements or mission evidence. |
| Tag overgeneralization | Untested defender/general/loadout, wrong profile, duplicate trial seed and insufficient trials remain unavailable. |
| Extra camp rewards | Child/ordinary/stale/duplicate death produces no extra check; six roots stay six IDs. |
| Save/reconnect loses or duplicates work | Interrupted durable write/submission/ack, reload, wrong identity and replay. |
| Mission outcome confused with items | Loss/quit produces no victory; Tank win produces no medal item or Boss completion. |
| Observer makes false proof | Native output truncation/limit/reset/unknown XP cannot become a qualified route or complete run. |
| Packaging reuses stale work | Changed source/header/profile/map/bridge invalidates the associated current artifact, not old history. |
| Offline command launches GUI | No game/renderer/browser/audio/network entry; test launch guards with inert mocks and production refusal intact. |

Fix only reproduced connection/persistence/scope defects within this slice. A
combat redesign, new money floor, item mode, location family, promotion policy,
camp relocation or substantive new UI remains a separate decision. Keep failed
tests and the smallest regression demonstrating each correction.

## 6. Delivery and Stop Point

Deliver one entry command, following existing script conventions, that prepares
or verifies this slice without launching anything. It should compose existing
helpers, not create another runner framework. Default behavior is read-only
verification; preparing/building requires an explicit new output directory and
named stage. No automatic stage may enable a later game or server launch.

The delivery directory should contain the current manifest, concise status/report,
receipt scenarios, camp/mission inventory, Tank route proposal, test receipts,
preservation comparison, current candidate/bridge receipts and private package
index. Keep synthetic events outside real result/ledger paths and label them.

Report four separate outcomes: **offline connections verified**, **candidate
linked**, **private package prepared**, **gameplay not tested**. A failure in one
must not erase useful work in another. Rehash protected inputs at completion and
list only intentional source/test/documentation changes. Do not commit unrelated
dirty work or alter old evidence to fit a new report.

Stop here. No extra camps, other missions, complete matrix, economy rebalancing,
production evidence promotion, or automatic launch. No human input is required
to prepare the existing candidate safely. New policy choices can remain deferred.

The next separately authorized foreground check should use this one fresh Tank
case and verify: correct chosen general/mission; real starting conditions; legal
production and receipt effects; actual camp placement/assistance/leashes; one
natural root check; saved/reloaded progress; and the normal mission-return path.
Normal mission pressure and potential Hold/Win should be observed without debug
grants. Do not force a full victory, XP farm or many retries into the first check.
If a complete mission occurs naturally, retain it as exploratory evidence, not an
automatic mission-rule approval. Live AP acknowledgment requires a separately
authorized server/connection test; file-only or fake-server proof cannot replace it.

## 7. Implementation Pointers

Read current contents before edits; several older notes describe superseded
checkpoints. Use source hashes and the latest follow-up, not old claims of readiness.

- Vision and current rules: `GeneralsAP-World-Vision-Review-2026-10-26.md`,
  `AP-Approved-Mission-Rules-2026-10-26.md`, `Tank-Mission-Evidence-Case-2026-10-26.md`.
- Recorder status: `Tank-Pathfinder-Lifecycle-Check-2026-10-26.md`; actual writer
  `GeneralsMD/Code/GameEngine/Include/GameLogic/TankPathfinderObservation.h`;
  `archipelago_inspect_tank_pathfinder_observation.py` and focused tests.
- Fixture/preparation: `archipelago_prepare_tank_pathfinder_fixture.py`,
  `archipelago_prepare_tank_check.py`, `archipelago_tank_mission.py`,
  `archipelago_prepare_tank_player.py`, `archipelago_stage_tank_runtime.py`.
- Placement: `archipelago_audit_tank_placements.mjs`,
  `archipelago_place_tank_check.mjs`, `tank_check_placement_math.mjs` and tests;
  `Tank-Camp-Guard-Fix-2026-10-26.md`. No cluster-editor GUI is required.
- Python world: `vendor/archipelago/overlay/worlds/generalszh/`:
  `world.py`, `rules.py`, `foundry_content.py`, `foundry_source.py`,
  `foundry_missions.py`, `foundry_readiness.py`, `promotions.py`, `free_upgrades.py`.
- Native: `ArchipelagoState`, `ArchipelagoProgress`, `ArchipelagoSlotData`,
  `UnlockableCheckSpawner`, `APCampSetup`, `APCombatBehavior`, `AIGuard`,
  Challenge/Archipelago menus, CampaignManager and ScoreScreen.
- Bridge: `tools/bridge/GeneralsAPBridge/ApNetworkBridge.cs`, `Program.cs`,
  `FoundrySlotData.cs`, promotion and free-upgrade registries.
- Connected tests: `archipelago_verify_offline_path.py`,
  `archipelago_check_easy_bridge.py`, `archipelago_finish_offline_check.py`,
  `tests/test_offline_path.py`, `test_tank_runtime_dispatch.py`,
  `test_tank_guard_entry.py`, `test_native_general_handoff.py`,
  `test_native_score_return.py`, `test_natural_mission_victory.py`,
  `test_archipelago_init_save_order.py`, `test_foundry_mission_defaults.py`,
  `test_foundry_ap_state.py`, bridge receipt and native progress fixtures.
- Build/isolation: `scripts/build_foundry_candidate.ps1`,
  `scripts/tests/test_candidate_output_isolation.py`, existing snapshot/packaging
  helpers, and the unchanged donor `scripts/combat_lab_console_worker.py`.

This turn created only this implementation plan. No application code, test data,
settings, authored logic, historical results or package was changed or executed.
