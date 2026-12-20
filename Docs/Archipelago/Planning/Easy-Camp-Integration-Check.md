# One Easy camp: AP integration check

Prepared October 23, 2026. **Offline plan only; no game or GUI authorized.**
The current background-only gate remains active. This is a check of the joined
AP/game parts, not a balance trial, real seed, or full matchup batch.

## Selected camp

Use the existing authored example `technical_screen_easy` (Technical Screen),
on Toxin General's map (`GC_ToxinGeneral`, AP map key `toxin`). It has **three
Technicals**, resolved through the existing general-specific resolver to
`Chem_GLAVehicleTechnical`. This deliberately preserves this example's count;
it does not change normal lab/camp count rules or imply three is the approved
Easy camp balance. The test uses no mixed defender army or upgrades.

Frozen medium-YAML / Easy-camp values are HP multiplier **1.75**, damage
multiplier **0.75**, and starting rank **1**. Existing protections, range behavior
and the Easy-only 60-logical-frame crush cooldown remain unchanged. Check actual
object values after setup: applying tier HP twice or confusing rank-adjusted
health with the base would fail. These multipliers are not a claim that final
weapon damage ignores veterancy or protection rules.

Suggested player route: Tank General with Tank Hunters. Actual unit/building/
technology ownership must be recorded and valid, without unrelated faction
items, precollecting everything or inventing promotion availability. Use a small
manually controlled force to exercise the checks, not to score the matchup.
No test budget, free money, power, forced speed or automatic army orders are
added to AP gameplay. The frozen lab 2x evidence remains a separate artifact.

## What the one encounter will verify

1. **Correct setup:** exactly three registered roots, correct owner/template,
   rank, initial health, damage/protections and no unexpected upgrades. Record
   initial positions and the unchanged player setup.
2. **Shared defense:** attack one Technical naturally. The living campmates
   must acquire/help against the threat; ordinary enemy armies must not inherit
   the camp's modifiers or controller.
3. **Camp boundary:** lure them outside the reviewed chase boundary, let them
   return, then re-engage. Look for stalls, repeated reversals, lost acquisition
   or a permanent escape. Do not disable/tune leashes to make the check pass.
4. **Easy crushing:** when infantry are crushed, confirm the cooldown between
   confirmed crushes without slowing ordinary movement. If the encounter never
   exercises two crushes, record this assertion as **not exercised**, not passed.
5. **Natural completion:** kill the first root. Its exact runtime key must map
   to the listed numeric check; no living root or child gets a check. No smoke
   flags or injected completion files may stand in for a natural kill.
6. **Reload and reconnect:** save with two roots alive. On reload, keep the first
   completion, correct surviving setup and continued engagement; no stacked HP
   modifiers or duplicate logical rewards. Repeated transport messages are not
   themselves duplicate rewards: item/check histories must prove deduplication.
7. **Finish and stop:** kill the remaining two roots. Exactly three distinct root
   completions are expected. No mission Hold/Win, medal or Boss victory is implied.

Preserve initial, first-kill, saved/reloaded and final outbound/bridge snapshots
and compact observations in a new run directory. Keep original saves/results.
If a server is not separately authorized and connected, only file translation
and local persistence can pass; **server acknowledgment/reconnect stays pending**.

Stop on setup mismatches, unsafe placement, failure to engage, camp escape,
oscillation/stalls, wrong/extra checks, corrupted reload state, duplicate logical
rewards or unexpected focus/input/audio effects. No automatic retries or AI/stat
changes during the check. Record the failed stage and preserve its evidence.

## Prepared files and remaining gates

`build/archipelago/easy-integration-check-20261023-a/` contains:

- `check-plan.json`: exact camp/profile/candidate identity, root IDs, expectations,
  negative controls, stop rules and outstanding gates.
- `input-hashes.json`: saved source, profile, candidate receipt and executable
  hashes. Candidate remains uninstalled and unlaunched.
- `pending-observations.json`: every live stage is explicitly `not_run`.

The registry is **test-only** and starts empty; its reserved IDs must never be
merged into the real registry or pointed at an existing player/server session.
There is no `Seed-Slot-Data.json`, launch script, grant or runtime installation.
No fake three-trial combat evidence was generated to satisfy AP access rules.

Before any live work: review placement/terrain and defend/chase radii; prepare
the separately labelled v3 runtime-check package and isolated session through
the actual bridge/native readers; review required gameplay flags; and obtain
Matthew's fresh foreground authorization with a reviewed launch path. Those are
explicit outstanding tasks, not claims this packet has already fulfilled them.
Real Foundry seed generation remains blocked by the documented mission,
promotion, placement and counter-evidence work.

## Offline reproduction

From the AP integration worktree, use a **new** output directory:

```powershell
python scripts/archipelago_prepare_easy_check.py `
  --source build/archipelago/foundry-integration-20261023-f/final-proposals/camp-proposal.json `
  --profile Data/Archipelago/contracts/foundry_combat_profile.json `
  --candidate-receipt build/foundry-d/candidate-1.json `
  --out build/archipelago/easy-integration-check-NEW
```

The input is the separate proposal wrapper, not a replacement for original
authored data. The selected Technical camp is unchanged by that wrapper's
Toxin-Rebel/Laser-Tank proposals. No real map position is guessed: placement
remains null. The helper verifies the candidate's actual bytes, and refuses
profile/count drift, an installed/launched candidate, or an existing output
directory. All writes are new packet files under this checkout's build directory.

Verification: eight focused packet tests and all 44 Foundry offline tests passed.
These prove packet contents and existing code contracts, **not live behavior**.
Preservation check: 10,385 prior protected inputs were rehashed. Only the five
already documented background-policy changes differ from that earlier baseline;
there are zero unexpected changes. Settings, authored logic, results, ledger and
the isolated candidate remain unchanged by this preparation.

## Offline placement and packaging follow-up

The inert private overlay is now staged at
`build/archipelago/easy-runtime-check-20261023-a/`. Its `package.json` hashes
every staged file and explicitly keeps `runtimeReady`, `productionReady` and
`launchAuthorized` false. No complete retail installation was copied. There is
no launch script, no live `Game/UserData`, no prepared receipt granting a game
launch, and no runtime-smoke flag. This is a private local test overlay, not a
distributable release. The retail map remains private and must not be published.

### Placement recommendations, not approvals

The existing editor's WASM parser ran as a Node console job, without the editor,
renderer or a browser. `GC_ChemGeneral.map` parsed as 380x440 height samples with
a 70-tile border, approximately 2390x2990 playable-coordinate extent, 1,065
objects, 27 build-list entries and 17 polygon triggers. The survey includes
terrain heights, water-height samples, nearby object/build origins and trigger
bounding boxes. It does not implement native pathfinding, prove object collision
footprints, or interpret every mission script.

The first recommendation is **(1500, 2100)**, height 31.25. The roughly 190-unit
spawn-footprint survey is dry, with 5.625 height variation. But the 600-unit
surrounding survey has 159.375 height variation and 46 potentially wet samples;
the nearest mapped origins are road objects about 31 units away. Their mere
presence is not proof of a collision obstruction, but was not silently ignored.
**This site has not passed static clearance and is not approved for launching.**
It is the staged inspection candidate, not a safe-placement claim.

The alternate **(900, 800)** is worse: 18.75 spawn-height variation, substantial
surrounding water samples, and nearby mapped structures/PlayerArea triggers.
Do not use it as an automatic fallback. No candidate in the scanned conservative
600-unit-clearance search passed all checks. We did not shrink defend/chase
radii, delete obstacles, move original map objects or change authored camps to
force a pass. Further terrain/object/script review or a clearly labelled test
arena is needed before live use; neither is approved by these recommendations.

Proposed values stay at the existing seeded-spawner defaults: spread 225
(effective spawn radius 157.5), defend radius 375 and chase radius 500. They are
**proposed test boundaries**, not previously authored/reviewed placement values
for this camp. The original camp has no reviewed coordinates or radii to import.
Reports are `easy-placement-20261023-c/survey.json`; the earlier `-a`/`-b`
reports remain separate and are superseded by `-c`. The initial conservative
water-bounding-box exclusion found no candidates; the revised survey distinguishes
wet spawn samples from risks outside the spawn footprint. No result was relabelled.

### Map-name discrepancy

The editor asset is `GC_ChemGeneral.map`, while the compiled AP reader maps
`toxin` to `GC_ToxinGeneral` and compares leaf names without an alias. Simply
launching the original Chem map would not select this camp. The new overlay
contains an explicit **test-only copy** under
`Game/Maps/GC_ToxinGeneral/GC_ToxinGeneral.map`, with byte-identical map content.
Original files/native mappings are untouched. This does not verify the normal
challenge-menu route; resolving that discrepancy in the real product remains
separate work. The alias does not imply mission scripts or team ownership have
been live-qualified.

### Staged content and reader verification

The overlay contains the unchanged pinned game executable, zlib, the existing
AP unlock configuration, exact Marauder correction required by APCampSetup,
the test map alias and the separately built console bridge. There are no lab
configs, speed orders, free resources or demo-spawn INI. The v3 path configures
its frozen protection rules from the compiled profile. No legacy demo fallback
is installed to conceal a failed seeded setup.

`Inputs/Seed-Slot-Data.fixture.json` selects just this three-root camp, carries
the frozen profile and an unmistakable isolated non-server test identity, and
marks itself fixture-only, runtime-check-only, not-for-AP-generation and pending
placement review. It stays **outside Game/UserData**. Root IDs match the original
plan's test-only registry. `Inspection/content.json` has zero counter results;
no fabricated three-trial victories, real AP fill, promotion availability or
mission rules were added to make the test package compile.

The actual production native validator accepted the exact staged file and
rejected changed profile, duplicate identity and changed HP. The actual packaged
console bridge translated one explicitly synthetic root completion to its exact
AP ID, preserved session state on a new-process replay, and rejected wrong-seed
progress without modifying the saved session. These are **offline file tests**,
not natural-kill, game save/load, server or gameplay acceptance. Synthetic test
outbound files exist only in `easy-bridge-verification-20261023-a/`, never in the
staged Game directory or historical combat results.

Receipts: `easy-native-worker-20261023-b/` and `easy-bridge-worker-20261023-b/`
report completed, exit 0, zero GUI launches, no forced termination and zero
remaining owned processes. Jobs were bounded to 60 seconds/1 MiB output using
the existing console worker. The initial compiler job passed the native check
but failed to find Python after the VS environment setup; its failed receipt is
preserved under `easy-runtime-worker-20261023-a/`. A fixed explicit Python path
is in the helper; subsequent independent console native/bridge jobs passed.
That earlier job's owned descendant cleanup was not presented as a clean pass.

Helpers: `archipelago_survey_easy_map.mjs`, `archipelago_stage_easy_runtime.py`,
`archipelago_check_easy_bridge.py`, `verify_easy_runtime_console.ps1`, and
`tests/foundry_native/EasyPacketTests.cpp`. The verifier only executes the
new console validator and file-mode console bridge; never the game. Use the
existing owned console worker when running it. SDK paths in this local build
helper are not runtime requirements or shipped game paths.

Remaining gates: safe reviewed placement, mission/team/flag and player-item
setup, isolated retail-runtime assembly if later authorized, normal mission
map-name resolution, and fresh explicit foreground authorization with a reviewed
launcher. All live stages in the earlier packet remain `not_run`.

## Map-name correction and safer-placement investigation

Current authorized sequence (October 24): recover and check the historical Tank
mission placements first, including collision footprints, authored cliff bits
and sampled static ground connectivity; then build a separate candidate with
generated outputs isolated from source; then exercise exporter/bridge/native
ingestion offline. No browser, game, server, playtest installation change or
automatic approval of a placement is authorized. Settings, authored sources and
historical evidence stay frozen. Reports go in a new
`build/archipelago/offline-integration-20261024-a/` directory. Earlier Toxin
inspection artifacts remain preserved, not silently replaced with Tank content.

The production reader source now uses `APMapNames.h`, qualified against the
existing retail `Data/INI/Campaign.ini` inside SHA-pinned INIZH.big. Canonical
leaves match the cluster editor's eight map assets: AirGeneral, LaserGeneral,
SuperWeaponsGeneral, TankGeneral, NukeGeneral, Stealth, ChemGeneral, ChinaBoss
(all with the `GC_` prefix). Explicit legacy AP aliases remain accepted, so no
authored mission metadata, seed/check IDs or saved contracts were renamed.
Unknown and cross-mission leaf names are rejected. Only the lookup/mapping code
changed; no combat AI/profile/stat settings changed.

The actual ArchipelagoSlotData.cpp caller compiles. Compiled native tests cover
all eight retail leaves, cross-mission rejection and old aliases, alongside the
v3 reader's existing profile/identity/scaling checks. Five Python contracts and
44 existing Foundry tests pass. Receipts are under
`build/archipelago/mapname-fix-20261023-a/`. The MSVC compiler job exited zero
but required cleanup of an owned lingering descendant; its worker status remains
incomplete, not a clean unattended-launch qualification. Running the compiled
console native checker separately completed cleanly with no GUI/forced cleanup.
The candidate game executable and old staged overlay were deliberately NOT
relinked/replaced; source/object compilation is not a claim the old executable
contains this fix. A new isolated candidate is needed before normal-menu testing.

**The earlier (1500,2100) / nearby (1500,2150) proposal is rejected for this
isolated encounter.** A planned Stinger Site is about 69 units from the latter,
and a planned Barracks about 121 units away. Their build-list presence matters
even if not initially constructed. Those sites could collide with or contaminate
the encounter. The old private overlay remains preserved and blocked; do not
treat it as cleared for live use.

The updated survey expands the search from the old arbitrary 800-unit inset to
600 units, uses a 50-unit grid, excludes only native road endpoints from physical
object-origin checks (retaining bridges), and rejects any candidate within 600
units of any build-list origin. It retains existing spread/defend/chase values.
Native water queries use the first polygon vertex Z (highest containing water
polygon), not the largest vertex Z or a scaled height; the survey now follows
that source rule. Six geometry regressions test water selection, concave shapes,
road-versus-bridge flags and refusing clearance for wet/uneven/obstructed ground.

Final current report: `build/archipelago/easy-placement-20261023-g/survey.json`.
It excluded 254 road endpoints and 635 candidate centers near planned buildings.
It still found **no statically cleared position**. The remaining leading sites
are not safe approvals: (750,600) has rocks/house origins within about 84-120
units; (1250,600) has walls/arch/fuel tank origins within 33-81 units; (600,1450)
is near existing defenses and steep/wet ground. These are rejection/review leads,
not automatic fallback placements. Surveyed origin distances are not full native
collision/pathfinding proof. We did not move/delete objects, shrink leashes,
alter authored camps, or conceal the absence of a cleared site.

The placement program is the **separate `tools/cluster-editor` submodule**, not
Logic Foundry. It includes eight maps, terrain/object viewing, Add/Select controls,
per-camp unit counts and Easy/Medium/Hard tiers, spread/defend/chase settings,
undo/redo and single/all-map JSON import/export. Its outputs can be linked to
stable Foundry camp IDs with the existing `archipelago_import_camp_positions.py`;
unreviewed coordinates are not automatically promoted to authored placement.
Matthew separately requested an Astra agent to improve its file-based agent
workflow and render handling. That work is inside the submodule and remains
offline; no editor, browser, game or other GUI was opened for this investigation.

### Cluster editor offline follow-up

The requested Astra subagent implemented the bounded editor pass in the existing
`tools/cluster-editor` submodule, without changing its checkout/commit or any map
bytes. `scripts/cluster-tool.mjs` now inspects source maps, validates placement
documents and writes SHA-bound, stable-ID patch proposals to new files only.
It neither opens the app nor applies proposals to the AP game. Placement checks
report sampled water/slope, nearby objects, planned structures and bridges;
they do not prove native collision or path access.

Rendering corrections cover radians and terrain-relative object heights,
unscaled model dimensions, native bridge endpoint/section placement and texture
overrides, concave water/river geometry in world-height units, terrain quadrant
selection and texture filename normalization. Map switching disposes old GPU
resources and prevents stale async loads from refilling a disposed scene.
Imports validate map identity and preserve undo, while dirty map switches require
saving or canceling. Missing assets and approximate terrain coverage are reported.

The owned console receipt is
`tools/cluster-editor/.offline-evidence/verify-worker-04/result.json`:
strict TypeScript, 14 regression groups, all eight actual maps, read-only
extracted Kandahar bridge geometry and the Vite static build passed. Source map
hashes are unchanged. The worker completed with exit 0, zero GUI launches, no
forced termination and zero remaining owned processes. Two earlier failed
verification receipts were retained. Detailed scope and commands are documented
inside the submodule. Visual/browser acceptance remains NOT_RUN; legacy atlases
still omit some source-tile variants and native cliff/extra-blend details.

Parent verification also reran all 13 Easy packet/package tests successfully.
The preservation audit checked 10,385 donor/evidence paths, with only the five
previously authorized background-policy differences; there were no unexpected
changes. All 14 staged overlay files and 15 staging inputs match their hashes,
including the existing executable and frozen combat profile. No safe placement
was authored, no old results were relabeled, and no game or GUI was launched.

## October 24: recovered Tank placements, separate build, full offline path

Matthew correctly recalled the existing Tank mission positions. The old demo
uses `Player_1_Start` at (422.0716,432.9169) and configured polar offsets:

| Camp | Desired Center | Existing Rule |
| --- | --- | --- |
| TG_Easy | (1422.0716,432.9169) | angle 0, distance 1000 |
| TG_Medium | (1270.5998,1281.4449) | angle 0.785398, distance 1200 |
| TG_Hard | (422.0720,1682.9169) | angle 1.570796, distance 1250 |

The native legacy path also has six authored Hard preferences near
(860,1735). These are desired/preferred centers, **not evidence of the final
runtime position**: the old search can relocate/enlarge layouts. Legacy spread
82 for Easy is clamped to 90 by native code. These historical values were
recovered, not changed or substituted for the v3 spread/defend/chase baseline.

New read-only helpers recover geometry from repository INIs plus targeted retail
object INI entries, resolve reskins/overrides, compare rotated primary collision
footprints including offsets, read native packed cliff bits, and check sampled
static ground connectivity. Each proposed root gets the native minimum 28-unit
body/54-unit spacing and local 6-unit terrain check; the terrain tolerance is
**not** applied across the entire camp. A gentle slope is not automatically a
failed camp. Unknown/multiple geometry, bridge access, scripts and native paths
remain explicit gaps, never an approved zero-size obstacle or a safe placement.

Current report: `offline-integration-20261024-a/tank-placement-audit-c.json`.
The old seven-root Easy target fails the bounded root-layout check; the same
general site can fit a separate three-root review layout at v3 baseline radii.
Old Medium and several Hard preferences have sampled fits. Nearby local-search
suggestions also remain unreviewed. None is an authored placement or a live
acceptance. The six-root current-radius Tank review at the old Medium center
has sampled space/connectivity but unresolved props and two object footprints
inside the overall spawn disk. Its separated candidate root points avoid the
known footprints; only the real native planner can confirm its final layout.

### Separate Candidate

`build/foundry-mapname-20261024-a/GeneralsMD/Release/generalszh.exe`
linked successfully (1082 Ninja build steps), SHA-256
`3a3657d4d8ba863ae65e395b3c04554fc0d7cff98ac3d9bd51d764e56a890d32`.
It contains the production map-name fix and the unchanged approved AP combat
implementation/profile. It was neither installed nor executed. The earlier
candidate and all playtest files remain untouched.

The candidate helper now redirects generated name maps and coverage reports
through `ARCHIPELAGO_GENERATED_METADATA_DIR` into the candidate build, rather
than writing source data. Existing normal-build defaults are unchanged. It
requires free disk space, reuses the existing SDK/vcpkg and four dependency
checkouts, and performs no install target. CMake still reports the direct LZHL
populate path does not use `FETCHCONTENT_SOURCE_DIR_LZHL`; its seven compiled
source/header files were separately compared and match the existing pinned
donor byte-for-byte. Do not interpret that flag alone as proof of offline fetch
handling. Existing compiler warnings remain in the captured logs. The bounded
build worker exited zero with no forced cleanup, no GUI and no owned descendants.

### Data-Path Check

`offline-integration-20261024-a/data-path/` contains a separate **component-only**
subset of saved content: `rocket_tank_hold_medium`, four exact
`Tank_ChinaInfantryTankHunter` roots and two `Tank_ChinaTankBattleMaster` roots.
Its six-unit count, authored weaknesses and independent Hold gate are unchanged.
The proposal uses the historical Medium center with unchanged v3 radii
225/375/500. It does not replace the earlier Easy Toxin plan, change real
placements, or publish a production registry. No counter trials were invented;
the bundle has zero counters and remains marked for placement review.

The real staged AP world's `fill_slot_data` exporter emitted v3 content. Its
normal `generate_early` correctly refused missing independent Hold/Win/Boss
rules and missing tested answers. Exporting this component is not a completed
seed-generation pass, and did not precollect items or weaken those rules.

The actual console bridge translated **all six** synthetic completion keys to
their exact IDs once, survived fresh-process replay, and refused wrong-session
progress without changing saved state. The original three-root Easy packet
also passed this expanded bridge check in a new disposable directory.
The production native JSON parser/Foundry validator then read the bridge-written
payload and matched its entire map/unit/loadout/profile/session data against the
actual AP export. Wrong profile, changed HP and invalid loadout negatives fail.
The base Tank loadouts are empty upgrade arrays; existing upgraded-world tests
still verify an approved Countermeasures payload separately. No natural kill,
gameplay save/reconnect, AP server acknowledgment or visual behavior is proven.

Receipts and exact command arrays are in the current run directory. Verification
includes 44 Foundry tests, 13 Easy packet tests, five map-name tests, four placement
parser tests, three component-path tests, two build-isolation tests, 11 JavaScript
geometry tests, the separate full native link and the compiled console reader.
The final hash/ownership audit is `verification.json`. New helper commands are
`archipelago_prepare_placement_audit.py`, `archipelago_audit_tank_placements.mjs`,
`archipelago_verify_offline_path.py`, `verify_offline_path_native.ps1` and
`archipelago_finish_offline_check.py`; all inputs/outputs and source references
are in their machine-readable receipts. No original authored logic, combat
settings, historical results, game installation or browser storage was changed.

Still required before a game check: a genuinely reviewed placement/native
layout, mission/team/flag and player-ownership setup, isolated retail runtime
assembly, and fresh foreground authorization with a reviewed launcher. Seed
completion additionally needs the existing mission, counter-evidence and item
availability blockers resolved. No game/browser/server was launched here.

Final preservation result: `verification.json` passed across **19,060** protected
paths. Only the five intended documentation/build/helper edits differ from the
starting snapshot; compiled runtime source, authored logic/settings and historical
evidence have no changes. All 14 earlier overlay files and 15 staging inputs still
match. The final owned verification job also completed/exit 0 with no GUI, forced
cleanup or remaining owned processes. Candidate and parser/profile source hashes
are recorded in the verification report. This is offline completion only.

## October 24: Tank mission check prepared, not activated

Current packet: `build/archipelago/tank-check-prep-20261024-a/packet-b/`.
This is a separate mission integration fixture, not an Easy balance test, a
production seed, or a replacement for the earlier Easy Toxin packet. The earlier
`packet/` and its receipts remain intact; `packet-b/` uses the exact campaign map
path in the inert proposed arguments instead of relying on native leaf matching.
Both contain the same camp settings and test-only placement.

### Mission, Player and Teams

Read-only retail/source inspection established these facts:

- Air Force is AP general index **0**, template
  `FactionAmericaAirForceGeneral`. Its Tank challenge is **CHALLENGE_0 Mission04**,
  `Maps\GC_TankGeneral\GC_TankGeneral.map`. Tank cannot fight its own challenge;
  selecting AP index 3 for this test would be wrong.
- The retail map declares human `ThePlayer` (placeholder `FactionChina`) and
  mutually hostile `AIOpponent` (`FactionChinaTankGeneral`). The Challenge setup,
  not the placeholder map faction, must select the human general. The default
  map teams are `teamThePlayer` and `teamAIOpponent`; the camp's separate runtime
  team is `ArchipelagoCluster_c00`, owned by `AIOpponent`. Ordinary enemy teams
  must remain untouched. Runtime ownership is not yet observed.
- The source launch wrapper sets the selected general, campaign/mission,
  Challenge slot and Normal mission difficulty. Raw `-file` alone is not this
  setup. Candidate Release compiler definitions enable the guarded
  `-apSmokeChallenge` parser; this verifies source/build availability, not startup.
- The editor map decompresses byte-identically to retail `MapsZH.big`. There is
  no companion file in that map directory. The parsed side/team metadata and
  source hashes are saved; the remaining 183,514 player-script bytes are hashed,
  not claimed to be semantically verified.

The player fixture contains exactly one test receipt: `Shared_RocketInfantry`,
sequence 0, corresponding to **Shared Rocket Infantry**. The selected build path
is `AirF_AmericaInfantryMissileDefender` from `AirF_AmericaBarracks`; existing
baseline Command Center/Barracks unlocks are not extra receipts. The physical
Barracks must still be built normally. Missing Rocket Infantry and the wrong
general fail the source ownership check. There are no medals, mission progress,
promotion, money/production buffs, forced power or generated combat armies.
Native Command Center/Dozer and baseline Rangers remain normal starting content.
`StartMoney=0` in PlayerTemplate is **not proof** of mission starting funds:
Challenge initialization/map scripts still require an in-game check.

### Separate Placement

The more exact source check revealed a limit in the previous generic survey:
native `isValidClusterCenter` tests the center plus eight ring points at
`max(55, spread * .55)`, rejecting water, cliffs and height differences over 10.
The historical Medium center `(1270.5998,1281.4449)` fails that predicate even
though individual desired roots could fit. Earlier bridge/parser proofs remain
valid data-path tests, not native placement acceptance.

The new test-only proposal is **(1370.5998,731.4449)**. It keeps spread **225**,
defend **375**, chase **500**, the same four Tank Hunters and two Battlemasters,
all six existing check IDs, independent Hold gate, empty base loadouts, and
Medium **3.0 HP / 1.25 damage / rank 2**. No authored center or map was edited.
The preview mirrors native seed 77 unsigned hashes, golden-angle desired points,
source-verified footprints and minimum 54-unit separation. It passes sampled
terrain/ground connectivity and known static-object/build-list exclusions.
One unresolved ambient-loop object near a desired root remains listed explicitly.
The native planner can search the full 225-unit disk, beyond the desired points;
its actual choice, pathing and mission-script interference are still unverified.

### Inert Files and Verification

The 18 hashed packet files include the separate candidate, zlib, original map,
unchanged Archipelago INI, approved Marauder correction, console bridge, fixture
inputs, inspection reports and check plan. Retail Challenge definitions are
copied byte-identically to `Game/Data/INI/ChallengeMode/ChallengeMode.ini`, the
directory the current Challenge loader reads. No retail BIG archives or working
installation were copied or replaced.

Inputs are outside `Game/UserData`. No active user folder, Options file, smoke
flag, launcher, automatic-completion file or lab/demo configuration was created.
Optional dump flag names are recorded only. A future approved review must
exclude `Runtime-Smoke-Complete.json`; the shared smoke-enable switch would also
enable that companion if present. The native launch refusal remains in force.

Eleven new preparation/safety tests, 44 Foundry regressions, 13 Easy-package
regressions, five map-name tests and 13 geometry/math tests pass. The packet
checker rejects changed/unlisted files, path escape, active user folders and
case-varied smoke/lab/settings files. The real file bridge preserves the minimal
receipt and empty progress on replay, rejects wrong-session progress without
mutating its session, and rejects an unsupported combat profile. The production
native console reader matches all six roots, loadouts, profile and session to
the expected export. Receipts are `bridge-verification-c/`,
`bridge-setup-worker-c/` and `native-setup-worker-c/` in the current run directory.
All helpers are bounded, audio-free console jobs with owned-process cleanup.

The remaining foreground check plan covers correct mission/ownership, native
funds/buildability, exact spawned stats/positions, shared assistance and return,
Medium crushing without the Easy pause, one natural kill/check, and save/reload.
Every observation is **not_run**. Retail runtime assembly and a freshly approved,
reviewed foreground launch path are still required. Independent mission rules,
counter evidence and full seed generation remain separate blockers. No game,
browser, server or simulation was launched; `runtimeReady`, `productionReady`
and `launchAuthorized` remain false. Final preservation receipt: current run
`verification.json`; prior settings, authored logic and results are protected.

## October 24: private Tank runtime assembled offline

The separate local runtime is now
`build/archipelago/tank-runtime-prep-20261024-a/runtime/`. This is **private test
material, not a release package**: it contains copyrighted local retail assets,
stays under the ignored build directory and must not be committed or distributed.
It contains 319 hashed files and **2,870,024,154 copied bytes** (about 2.87 GB).
Every file is an independent copy with a single hardlink; no source installation,
profile or setting is shared through a link. A 2 GiB free-space reserve is
required before copying. No playtest or installed game files were replaced.

The runtime adds 19 explicitly selected Zero Hour archives, 15 original-Generals
archives in `Game/ZH_Generals`, the normal cursor/movie/script/water files, audio
plugins and required local DLLs to the existing Tank packet. The donor's loose
Data/INI, extra maps, player data, PDBs/logs, old executables, graphics wrappers,
expanded-lobby/decal mods, smoke runners and flags are excluded. Only the approved
packet supplies Archipelago.ini, the Marauder correction and Challenge setup.
Camp stats, loadouts, IDs, placement, Hold gate and player receipt are unchanged.

### Reviewed Load and Launch Path

`launch-review.json` is an inert description, not an executable launcher. It pins
the existing candidate and working directory to the new `Game` folder, uses the
exact Tank campaign map with `-apSmokeChallenge 0`, requests a windowed game, and
points `-userDataDir` at that runtime's own absolute `Game/UserData` path. The
correct Air Force CHALLENGE_0 Mission04 setup is retained. No command was run.
There is still no Game/UserData, active inbound, Options file, smoke flag, copied
progress or automatically completing test. The bridge and original fixture
inputs are separate, awaiting a later approved activation. Never use a prior
synthetic-completion verification profile as the live starting profile.

Source review established recursive, case-insensitive archive loading with local
archives first and first entry winning. All **25,294** distinct selected archive
members were indexed; required campaign/player/game definitions come from
INIZH.big and the Tank map from MapsZH.big. Map and Challenge bytes match the
prepared packet. Retail PatchZH.big has a literal empty `Data/*` index marker;
the first strict audit rejected it before any copy. It is now recorded explicitly
as an empty marker, with malformed ranges and duplicate members still rejected.
The failed receipt is retained.

The engine also consults installed registry paths. Read-only 32-bit registry
inspection finds the existing Steam Generals installation; it is not redirected.
Two extra base patch archives are not byte-identical staged archives, but their
three members (WindowTransitions.ini, MainMenu.wnd and MapSelectMenu.wnd) are all
shadowed by the already-loaded local files. The audit distinguishes byte-identical
archives, shadowed members and genuinely uncovered content; uncovered content
fails review. No registry writes occur. This is file isolation, not an OS process
isolation guarantee: GlobalData also constructs its default user directory
before the startup override. Future foreground approval must account for that.

Static PE/dependency inspection confirms an x86 game and the three local imported
DLLs, and finds all 15 directly imported non-API-set Windows/x86 DLLs including the
VC runtime. Twelve API-set imports remain OS loader contracts, not manually
loaded DLLs. The x86 system Direct3D8 file exists. **No DLL was loaded for testing,
no graphics device was created, and no sound device was initialized.** Driver,
graphics startup and actual loader success remain live-only; no wrapper or old
graphics setting was added to claim otherwise.

Nineteen runtime/safety/dependency tests, 11 Tank preparation tests and 13 existing
Easy-package tests pass, plus the production native console reader against the
staged six-root slot data. Tests cover source drift, archive precedence, unknown
fallback members, missing assets, malformed indices, case-varied forbidden files,
extra launch arguments, hardlinks, changed/unlisted files, existing destinations,
and insufficient disk space before copying. Verification uses bounded, audio-free
console workers with zero GUI launches and clean owned-process completion.

Current helpers are `archipelago_stage_tank_runtime.py` and
`archipelago_audit_tank_runtime.py`; exact argument arrays and outcomes are saved
under `tank-runtime-prep-20261024-a/`. `runtime/runtime-manifest.json` pins every
staged file and `runtime/protected-inputs.json` pins 328 source files. The final
`verification.json` records preservation against 19,079 protected paths, the
registry/dependency review and native reader. Earlier packets/results remain
unchanged. Runtime activation and every live observation remain **not_run**;
`runtimeReady`, `foregroundCheckReady`, `productionReady` and `launchAuthorized`
are false. Native launch refusal is unchanged. Fresh foreground approval, a
reviewed one-shot launch path, profile/display/audio setup, and the existing
mission/placement/kill/save observations are still required. No game, browser,
server or simulation was launched.

## October 24: private player profile and locked one-shot launcher

The prepared player case is
`build/archipelago/tank-player-prep-20261024-a/player-case/`. Its separate
`Profile/UserData/Archipelago` folder was created from the original unused
fixture and populated by the actual file bridge with `--once`. It contains only
LocalBridgeSession.json, Bridge-Inbound.json, Seed-Slot-Data.json and the bridge's
own event log. There is exactly one pending Rocket Infantry receipt, sequence 0;
the game's applied-item sequence remains -1. Starting generals remain 0/3/6,
selected player Air Force remains 0, and every completion and unit/building/group
unlock-state array is empty. Money bonus 0, production multiplier 1, normal zoom and existing camp
settings are unchanged. No old save, Options.ini, medal, promotion, automatic
completion or smoke flag was imported or created.

This profile is **outside** the immutable runtime's Game folder. The old runtime
and its original proposed profile path are preserved. The new launch plan uses
the new case's absolute private user-data path; it does not edit the old launch
review, seed data, mission/map or candidate. Seven case files plus their manifest
are pinned, together with 336 runtime/helper/Python source locks. No retail
archives were copied again.

`Launch-Tank-Once.ps1` defaults to a read-only offline check. It pins Python and
the runner hash, accepts no extra game arguments, and does not start the game
unless explicitly given its launch switch. **That switch is still refused by
the unchanged native background-only policy**, before the plan is read, any
coordinator record is consulted, any reservation is made or Win32 launch helpers
are initialized. No authorization or permit was created. The script is prepared,
not permission to use it; the current plan cannot authorize itself. Any future
policy/launcher change requires a fresh source-lock review and current-case
permission, not reuse of a historical permit or editing a JSON boolean.

For a later separately authorized foreground check, the source has one-attempt
handling: validate the exact case/executable/arguments through the native permit,
reserve atomically, consume before starting, and retain the marker on failure or
interruption. There is no retry/reset/resume switch. The future owned process is
created suspended, assigned to its own kill-on-close job, then shown normally;
there is no hidden launch, desktop automation or focus manipulation. Its limit
is 600 seconds. Timeout/launcher loss only cleans up that owned job; failed
creation or interruption retains a diagnostic result and never replays progress.
Changed/unrelated coordinator reservations are not removed. No game or native
foreground API was exercised to establish these properties: lifecycle tests use
a fake kernel and fake permit only. Actual foreground behavior remains untested.

Verification covers 15 new player/launcher tests, 19 runtime tests and 11 Tank
preparation tests. The real default CLI passes without changing the profile.
The real launch-request refusal returns the policy error and leaves no attempt
marker. PowerShell syntax was parsed **without running the wrapper**. The
production native console reader accepts the prepared profile's six-root seed
data. A disposable copy is replayed through the actual file bridge, requiring
byte-identical receipt, inbound and seed files; the original prepared profile
is never replayed or used for synthetic kills.

Current helpers: `archipelago_prepare_tank_player.py`, `archipelago_tank_once.py`
and `archipelago_verify_tank_player.py`. Current receipts and `verification.json`
are under `tank-player-prep-20261024-a/`. Preservation checks cover 19,082 paths
plus the runtime/case locks. Settings, authored logic, historical results,
playtest installation and the native launch refusal remain unchanged.

Still required: fresh explicit foreground approval, reviewed current-case permit
and launch path, deliberate display/audio setup, then the previously documented
mission/ownership/placement/stats/assistance/return/natural-kill/save observations.
The launcher starts neither an AP server nor a background bridge. Actual bridge
acknowledgment after a natural kill is a separate console step, not a fabricated
completion or a claim of AP-server acceptance. Nothing in this preparation
qualifies combat counters, unlocks full generation or changes Hold/Win logic.
No game, browser or simulation was launched; no audio or graphics device was initialized.

## October 24: muted private case replaces the unmuted launch preparation

Current case: `build/archipelago/tank-muted-player-20261024-a/player-case/`.
The earlier case, profile and receipts are preserved byte-for-byte as historical
preparation, not silently relabeled. Use only the new reviewed launcher/case;
older launchers reject the changed helper hashes and are not current launch paths.

The new private Options.ini contains **only** MusicVolume, SFXVolume, SFX3DVolume,
VoiceVolume and MoneyTransactionVolume, each zero. Source review found that Bink
video playback keeps a small volume floor even when speech is zero, so sliders
alone are insufficient. The private runtime therefore also has one additive file:
`Game/Data/INI/GameData/zz_TankPrivateAudio.ini`. Its GameData block contains only
AudioOn, MusicOn, SoundsOn, Sounds3DOn and SpeechOn, all No. No original runtime
file or archive was overwritten; all 319 original runtime files retain their hashes.
The original runtime manifest remains the baseline; the new case explicitly pins
this single allowed audio-only addition rather than weakening layout validation.

Verified source paths: the INI loader reads the normal GameData file before its
directory additions; the Release-supported boolean fields disable the Miles
openDevice path before AIL_startup. Without an audio driver, the Bink path selects
zero sound tracks. The private profile path is selected at startup before its
Options.ini is loaded. The debug-only `-noaudio` switch is deliberately NOT used
with this Release candidate. No source/binary rebuild, OS mixer changes, sound
device access, gameplay-speed changes or combat-stat changes were made.

All **41 focused tests** pass: exact five-key options/boolean blocks, rejection of
extra gameplay fields, native source contracts, strict additive-file validation,
muted preflight, existing player/one-shot safety and runtime checks. The new
default check, blocked-launch refusal, PowerShell parse-only check, native slot
reader and disposable real file-bridge replay also pass. The new case retains
the original single Rocket Infantry receipt, zero progress, six-root camp,
selected Air Force route, native ranks/tiers, session options and 600-second
one-attempt cap. No smoke flags or current-case launch authorization were created.

Current receipts and the final preservation report are under
`tank-muted-player-20261024-a/verification.json`. All original settings, authored
logic, combat results and playtest files remain protected. Muting is now configured
and checked offline, **not audibly verified**. Actual graphics/foreground launch,
silence and gameplay are still untested. The native launch refusal remains
unchanged. The next step is separately authorized visible/windowed mission proof:
observe camp behavior, destroy one root, verify one local reward, save/reload and
check no duplicate reward or stat/unlock replay. No game or browser was launched.

## October 24: authorized visible check stopped before launch

Matthew explicitly approved one visible, windowed, muted check and stopping on
problems. The native guard now has a narrow exception requiring a fresh,
hash-bound, expiring Tank foreground grant. Calls without the exact approved
plan remain blocked, including other/historical runners. Sixteen permission and
launcher tests passed; a fresh unused muted case was prepared at
`tank-visible-check-20261024-a/tank-visible-case/`. Historical cases and records
were not rewritten. The new authorization helper is an operator-only recording
step, never called automatically by the launcher, bridge or profile preparer.

Before any grant was issued or game started, Computer Use initialization failed:
`failed to write kernel assets: The system cannot find the path specified.
(os error 3)`. The agent stopped rather than launch without reliable observation.
No game/startup attempt, launch reservation, current-case grant, browser launch
or automatic retry occurred. Both owned console jobs completed cleanly. Combat
settings, authored logic/results and playtest files were not modified. The
machine-readable stop record is `tank-visible-check-20261024-a/launch-not-run.json`.
This is a desktop inspection dependency failure, not evidence of a game failure.
The mission, camp, kill/reward and save/reload checkpoints remain NOT_RUN.

## October 24: post-restart single foreground attempt

After Matthew restarted Codex, desktop window inspection worked. The current
private case passed read-only preflight. A fresh exact-case foreground grant
authorized one visible, windowed, muted launch; the isolated candidate ran once
as PID 14164 for 46.578 seconds. No retry was made. Captures remained black,
including after foreground activation, so the attempt was stopped under the
requested stop-on-problems rule. Alt-F4 did not promptly close it; cleanup
terminated only PID 14164 after verifying its isolated executable path. The
launcher finished and its exclusive reservation was released.

This is NOT a confirmed renderer failure: a black capture alone cannot prove
what Matthew saw. Matthew subsequently clarified that Computer Use is not
needed. Future checks should use the established launcher and native records,
with Matthew providing any required visual observation, rather than making
Computer Use a mandatory dependency.

The native outbound and private save show the Rocket Infantry receipt applied
once (sequence 0), with the expected seed/session binding and unchanged session
options. However, missionStartOptionsApplied remains false, completed checks
and locations are empty, and no camp kill or save/reload acceptance was obtained.
Startup/receipt handling is partial evidence only; camp behavior, exact stats,
natural rewards, duplicate prevention and mission acceptance remain unverified.
The exit code 4294967295 reflects the agent's forced stop, not a demonstrated
native crash. Audio was configured disabled; audible silence was not independently
measured.

All 346 case source locks and all 319 original runtime file hashes still match.
Private runtime logs, CRC data, outbound state and save state are retained;
Options.ini gained native Low LOD fields while all five volume fields remain 0.
No original settings, authored logic, historical combat results or playtest files
were edited. The consumed case and its receipts must not be reset or reused.

Historical pre-restart inspection recovery: both the direct node_repl kernel reset and the
bundled cua_repl reset still fail before JavaScript executes, with the same
kernel-assets error. The configured runtime binaries, task working directory,
visualization directory and TEMP/TMP paths exist. No Codex configuration/security
changes, software reinstalls, unrelated process termination or game launch were
performed. No fresh grant or reservation exists. The next safe recovery is a full
Codex close/reopen by Matthew, followed by verification of inspection before
issuing the single game grant. A restart is not yet proven to fix this exact
error. See `tank-visible-check-20261024-a/inspection-recovery-not-run.json`.

## October 25: native log review finds missing runtime dispatch

No Computer Use, GUI or game was launched during this follow-up. The previous
attempt's DebugLogFile.txt was buffered while running but contains 97,760 bytes
after exit. It records the correct Challenge campaign/map selection, native map
load, player objects and CRC frames through 1000. Therefore the earlier black
capture and missionStartOptionsApplied=false do NOT establish that the mission
failed to start. That flag normally remains false during its 90-second window;
the attempt lasted only 46.578 seconds. Rendering and audible silence remain
unverified, not confirmed failures.

Two source dispatch gaps were found in GameLogic.cpp:

- runAfterMapLoad was gated solely by the legacy demo INI's isEnabled flag.
  The private seeded runtime intentionally has no demo INI, so valid slot data
  never reached the spawner's existing verified-data checks. The caller now
  also admits an explicit slot-data reference; the callee still rejects invalid
  or missing selected-map data without demo fallback.
- ArchipelagoState was manually initialized but never dispatched for regular
  updates. The logic tick now calls it once before camp/script updates, restoring
  the existing receipt polling, persistence and mission-start update path.

No combat settings, AI, placements, authored requirements or historical fight
records changed. Three new source-contract tests pass, along with 15 existing
private-player tests, one foreground-permission test and seven audio tests:
26 tests total. These are offline caller/safety checks, NOT live acceptance.

The exact expired, consumed prior grant was archived to
`native-authority/settled-431debc6b00a4de8a5bf85d2bb24726f/current.json`, only after
matching the consumed record and finished attempt and confirming no game or
exclusive reservation remained. Its consumed marker remains intact. The five
runtime-generated log files were moved without byte changes to
`tank-visible-check-20261024-a/runtime-output-after-attempt/`; the debug log SHA256
is `21ca56c9256d27e481cf58ad0e120589d8e83a90f7673b3cb3dd3e1eda32e467`.
The stopped private profile, attempt receipt and all original runtime bytes remain.

Rebuild and relaunch are BLOCKED by storage: C: reported 1,327,038,464 free bytes
(about 1.24 GiB), below the reviewed candidate builder's 4 GiB requirement. No
build, new grant, new case, retry, cleanup deletion or safety-threshold override
was attempted. Do not launch the preserved old candidate with the known dispatch
gap. Next: obtain sufficient disk space, rebuild the isolated candidate, prepare
a fresh pinned runtime/case and perform the single visible/muted Tank check
through the established launcher/native logs, with Matthew observing the screen.
