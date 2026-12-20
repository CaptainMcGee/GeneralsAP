# Foundry offline integration

Current work sequence, October 23, 2026. Implementation owner: GPT-6.1 Sol.

Current status after the sixth offline pass: the registered AP world has an
explicit packaged Foundry path, both readers accept its candidate export, and a
separate Zero Hour executable links. The camp stat/loadout/object-template path
is implemented and compiled, not yet qualified in-game. Real seed generation is
blocked by unfinished content and independent mission/promotion rules, not
silently redirected to test content. Earlier pass records below are historical.

1. Snapshot both dirty worktrees, the Foundry submodule, and protected combat files.
2. Compile explicit authored source, evidence and placements into a self-contained
   AP bundle with stable camp/root identities and automatic counter decisions.
3. Connect version 3 (`generalszh-foundry-v1`) through AP rules, bridge and native
   parsing. Keep fixture mode explicit; missing real content must fail closed.
4. Transfer accepted combat behavior into AP-specific shared code, preserve camp
   leashes and player commands, and exclude ordinary enemy armies.
5. Verify offline and compile a separate candidate without deployment.

This supersedes older requirements for browser acceptance of evidence. Three
usable seeded clears or strong partial answers (every trial removes at least 75%
of starting health, including a clean loss) may automatically establish a specific
counter. Partial answers assume replacements, not tested repeated attacks.
Authored camp requirements remain separate and unchanged. Broad tags require all
relevant defenders to have evidence; single-unit tests cannot infer Elite combos.

The lab remains leash-free. Final AP camps keep their existing authored leashes,
shared assistance and accepted combat fixes. Player passenger, Mob, Helix and
Tomahawk fixes carry over without camp bonuses. Ordinary enemy armies stay
unchanged. No combat tuning, game/server launch, simulation, playtest replacement,
new item mode, new location family or economy effect belongs to this phase.

Missing mission gates, native-promotion availability, placements, supported item
effects and general variants are blockers rather than permission to invent rules.
Seven medals grant Boss admission; actual Boss victory remains the goal.

## Verification record

### October 23 follow-up: mission proposal and placement connection

Matthew approved replacing the example Toxin mission's ordinary Rebels with
Toxin Rebels, and the Laser mission's Paladins with Laser Tanks. Apply these to
a separate proposed source, not the preserved authoring export. A possible later
Toxin Rebel nerf is not approved combat tuning now. Existing authored weaknesses,
counts, gates and notes remain unchanged; a unit substitution is not proof that
the old weakness requirements or combat evidence still apply.

Current work: locate the existing placement app; connect its file format through
explicit camp identities; research and write a separate Hold/Win proposal for all
eight maps, covering actual and planned items, money, production and starting
restrictions; check exact tested-counter/item prerequisites without permissive
fallbacks. Promotion handling should support normal earned promotions and
separately shuffled promotions as YAML choices. That authorizes the design of
both paths, not silently granting sciences or claiming an unimplemented delivery
path works. Defaults and current seed settings stay unchanged. Proposal files
must not be accepted as approved mission rules or production placements.

`tools/cluster-editor` is the separate terrain/placement app; Logic Foundry is
the unit/weakness tool. AI may propose placements for later editing, but terrain
sampling alone cannot establish pathability, script safety or approved camp
positions. No browser-state writes, game/server launch, simulations, installation
or historical-result conversion belong to this follow-up. New receipts use
`build/archipelago/foundry-integration-20261023-f`.

Implementation and test results are appended below as work completes. Offline
passing results do not qualify the combined build's live combat behavior.

### Implemented: compiler and AP rule entry point

The script `scripts/archipelago_build_foundry.py` accepts explicit `--source`,
`--evidence`, `--cases`, `--placements`, `--donor`, `--out`, and either `--registry`
or `--new-registry`. The output directory must be new. It writes `content.json`,
`counters.json`, `registry.json`, `report.json` and `report.txt`. Pass the previous
registry to subsequent builds; IDs are never recycled. The registry is an output
proposal, never an in-place write to the input file.

`foundry_source.py` and `foundry_evidence.py` are mechanical copies of the donor's
pure importer and evidence helpers. The new compiler uses their build-fact,
variant and scoring functions, not their legacy slot/ID exporter. The compiler
creates no new gameplay items and never grants native promotions.

Evidence is rebuilt against its manifest-bound case file, independently of the
displayed answer or review decision. Unknown upgrades and ability-driven tests
are held until their native loadouts and item requirements are connected; they
cannot silently establish a base-unit answer. Broad coverage requires all
relevant variants, and a test against fewer defenders cannot authorize a bigger
camp. Elite combinations are deliberately not inferred.

The Combat Lab ledger covers authored camp encounters. Compiled counters can
establish the tested portion of a camp rule. Challenge Hold and Win use the
same-general mission path. The authored playtest replays reviewed mission plans
against the player's inventory and economy, while qualified mission alternatives
require an independent native mission observation. Changed camp context can
invalidate a map's estimate. Scripted preplaced teams, campaign production,
target selection and objective completion need evidence from their own map.

`rules.install_foundry_camp_rules` installs the evidence rules on explicitly
created AP locations after verifying the whole location set. It translates the
existing eight runtime item groups to their AP names. It is not called by the
registered world's existing fixture generation hooks yet. Bundle hashes detect
changes during JSON round trips. Candidate seed serialization uses version 3 and
`candidateOnly: true`; it must not be used for publication or gameplay.

### Verified this pass

- New offline tests: 12 pass, including real AP 0.6.7 CollectionState/Location and
  actual generic rule installation. Invalid records, edited advice, diagnostics,
  partial answers, wrong ownership/general/promotion, count and ID preservation,
  JSON integrity and missing placements are asserted on resulting data.
- Existing AP world contracts: all 26 pass. Actual managed bridge receipt tests
  pass unchanged, including reconnect/replay and progressive-item handling.
- Existing ArchipelagoState.cpp and ArchipelagoSlotData.cpp compile as x86
  production callers with the saved SDK and `test_foundry_native_contract.ps1`.
  These are compilation checks of the existing v2 reader, not v3 ingestion tests.
- Default SDK discovery failed. The saved SDK contains x86 libraries, allowing
  caller compilation. The existing progress helper explicitly requires x64;
  an initial x86 attempt correctly failed that assertion. It was not weakened.
  No SDK or Python dependencies were installed.
- The real donor export was compiled with an explicitly empty placement test
  input and an existing diagnostic evidence file. It reports four held camps:
  Toxin ordinary Rebel, Laser Paladin, and two missing placements. Zero counters
  are accepted from those diagnostic fights. No replacement content was invented.
- Preservation snapshot and rehash are under
  `build/archipelago/foundry-integration-20261023-a/`. All authoring-worktree,
  submodule and protected combat files remained unchanged. The only pre-existing
  AP program file edited by this pass is `rules.py`, adding the explicit entry
  point; its prior dirty changes remain intact.

### First-pass remaining work (historical; superseded by the second pass below)

The version-3 bridge/native reader and shared combat behavior transfer have not
been implemented. No combined candidate game executable was built. In particular,
the current native reader still rejects v3 instead of spawning it with old stats.
The registered world still generates its explicit fixture catalog. Upgraded
loadouts remain blockers. Missing content blocks real publication but does not
replace the remaining engineering work.

Next implementation must join v3 parsing, exact loadouts/tier/protection values
and extracted behavior, keeping leashes for AP and disabling them only in the
lab. Player fixes need explicit player ownership scope and negative controls for
ordinary enemy armies. Only then connect the registered world's content path and
build an isolated combined executable. Follow the approved plan's offline/live
boundary; do not launch as part of continuing this work.

## Second offline pass: v3 readers and combat hook transfer

Implemented in the existing AP integration worktree, with a fresh preservation
snapshot under `build/archipelago/foundry-integration-20261023-b/`. The authoring
worktree, Foundry submodule, settings, arena, executable and recorded fights are
read-only inputs. No game, AP server or combat simulation was launched.

### V3 ingestion

- The actual file/network bridge validates v3 before writing accepted seed data.
  A Foundry payload cannot fall through legacy validation by removing or changing
  its version. Existing v2 fixtures and receipt behavior remain supported.
- Both readers enforce the same generated combat profile, eight map slots,
  stable per-root keys/IDs, tier cardinality/gates, exact scaling and explicit
  loadout arrays. Three resolved starter generals, one per faction, are required.
  Seed/slot/nonce and the bridge's byte hash remain part of native admission.
- `ArchipelagoSlotData` now retains root IDs, upgrades, weapon-set flags, HP,
  damage, rank, defend/chase radii and source/profile identity. The standalone
  native tests call the same validator as the production reader; production
  engine callers are compiled separately, not linked into a running game.
- Generated profile contracts come from
  `archipelago_generate_foundry_contract.py`. The current hash is
  `b1ec961f9ddf50a25a1bb44952161b4676877cc47c5dd4cfe69c5bdd7aa10e7a`.
  This supersedes the initial metadata-only pin from earlier in this pass; all
  existing combat values and input hashes are identical. The added provenance
  records the actual arena object correction, not a new combat setting.

### Combat code transferred

`APCombatBehavior` has no lab runner, result recording, forced economy/power,
speed control or scenario execution. Inspected donor hooks were transferred with
before/donor/after hashes and backups in `ai-before`, `ai-defense-before` and
`ai-weapon-before`. Existing dirty target files were not mechanically replaced.

The scoped code includes attack-move acquisition, passenger approach/avoidance,
Mob member targeting, Helix approach/aim handoff, guided Tomahawks, fixed-artillery
retargeting, Scorpion cannon selection, narrow light-vehicle crush eligibility,
Easy-only two-second crush cooldown, Paladin point-defense reacquisition/recovery,
and defender pilot suppression. Leash bypass always returns false. Camp help
duration spans the accepted scan interval independently of leash behavior.

New hooks require a verified v3 context and either registered camp ownership or
the local AP player. Donor helicopter changes that were previously global are
scoped accordingly. Explicit player orders cancel inherited passenger handoffs;
Mob fixes yield to direct player orders. Map initialization resets transient
combat state. This is source/compile verification, not live behavior acceptance.

### Important object-data finding

The tested Marauder uses `CombatLab_GLATankMarauder`, defined by arena `map.ini`.
It restores the AI turret omitted from the retail object's AIUpdate, without
changing its weapon stats. That source text and byte hash now travel in the
compiled profile and evidence compatibility checks. This correction must be
materialized and mapped explicitly for AP before activation; substituting an
ordinary retail Marauder would not reproduce the tested setup.

### Verification completed

- All 12 Foundry Python tests pass, including actual AP CollectionState rules.
- All 26 existing AP world contracts pass.
- Existing actual bridge receipt/reconnect tests and a real v3 file-bridge cycle
  pass. Six camp roots map to six checks; malformed versions, profiles, scaling,
  IDs and loadouts are rejected before replacing the accepted file.
- The native validator/policy executable passes: frozen profile and six-root
  parsing, malformed-data rejection, ordinary/player/camp scopes, retained
  leashes, help timing, repeated Easy crush pauses and transport-order eligibility.
- Fifteen affected production engine callers compile as x86 with the existing
  saved SDK. Legacy engine warnings remain; no dependencies were installed.
- `git diff --check` passes. Preservation is rehashed against the new snapshot;
  changed pre-existing files must be confined to the intended integration files.

Reproduce the offline reader fixture with
`python -B scripts/tests/prepare_foundry_reader_fixture.py`, then run the bridge
receipt project with `--foundry <fixture-path>` and the existing native compile
script with the saved SDK. These execute JSON/policy helpers, not the game.

### Remaining engineering before v3 camps can run

The seeded spawner explicitly rejects v3 instead of applying its old Heroic/3x
defaults. It still needs the complete per-root spawn setup: approved tier and
unit modifiers, incoming protection registry, upgraded/salvaged/drone templates,
Marauder turret correction, child ownership/stats and no-leveling rules. Its old
retaliation controller must be replaced for v3 by the accepted guard/return path.
The transferred hooks are not permission to remove that activation block early.

The registered world's Foundry content path and a linked isolated candidate game
build are also unfinished. Real-source content still contains the held Toxin
Rebel/Laser Paladin choices and lacks the supplied reviewed placements. Hold/Win,
native-promotion availability and full item delivery remain separate requirements.
Nothing in this pass establishes a playable complete seed or qualifies combat
with the final camp leashes. Continue offline; no live check is authorized here.

Final preservation receipt for this pass: 8,554 authoring/submodule/protected file
hashes checked, zero authoring changes and zero changes to existing settings or
results. The 27 changed pre-existing paths are the reviewed AP integration source,
tests and documentation. New generated profile contracts are separate files.
The final combat module was recompiled after the last command-ownership check.

## Third offline pass: camp setup and Marauder correction

Work continues only in `codex/ap-framework-main-integration`. The current sequence
is complete per-root setup, child ownership/save handling, strict loadout admission,
then offline contracts and caller compilation. This supersedes the second pass's
temporary blanket v3 spawn block, not the separate ban on launching/deployment.
The authoring worktree, settings, authored exports, ledger and historical results
remain read-only. The new preservation snapshot and candidate outputs are under
`build/archipelago/foundry-integration-20261023-c/`.

### Implemented setup

- `APCampSetup` admits only verified v3 content. It copies the current map's seed
  records and checks the exact corrected object asset, native templates and known
  loadouts before admitting camps. V2/demo behavior remains separate. Missing
  assets/templates/upgrades do not fall back to different general variants.
- Roots use the explicit tier HP/damage/rank. Existing rank HP is removed before
  tier HP is applied, once. Aircraft HP, Overlord HP/damage, Medium Laser Tank
  damage, poison output, beam output and Paladin recovery retain the frozen
  profile. No balancing values or attacker budgets changed.
- V3 incoming protections are built in memory from the compiled profile, not the
  older integration-branch protection INI. Matching reductions still use the
  existing strongest-match rule rather than multiplying Gamma and infantry rocket
  protection. Returning to a legacy map reloads the legacy registry.
- Supported native research is granted through each object's upgrade mask, never
  through `Player::addUpgrade`. Camp teams are isolated before constructors run,
  so the general's later/global research cannot silently upgrade base camp units.
  Nationalism/Fanaticism and Propaganda queries use the same local ownership rule.
  Camp Propaganda does not apply its effects to ordinary mission armies.
- Salvage flags are mutually exclusive and only apply to the root hull. The
  implemented combinations include actual Tank-General Autoloader, Black Napalm,
  Scorpion Rockets, Toxin Shells plus Anthrax Beta, full-scrap Marauders, Technical
  salvage, Buggy Ammo, armed Mobs, Countermeasures, Battle Drones and the supported
  Overlord attachments. Unknown/unfinished combinations are rejected by compiler,
  bridge and native reader, rather than silently becoming base units. Pending
  Hellfire Drone/neutron-mode requests were not invented or claimed complete.
- Children retain a separate, saved camp runtime key and owner. They do not gain
  check IDs. Combat children receive tier HP/rank/protections and relevant upgrade
  masks; shells/fields retain outgoing damage provenance without becoming troops.
  SpawnBehavior and OCL finalize combat children before their first update, after
  OCL's initial-health/rank handling. The accepted Assault Transport passenger
  handoff exclusion also prevents its controller from reclaiming those orders.
  The lineage survives parent death and producer clearing, including replacement
  drones. Projectiles do not receive troop HP/rank changes. Defenders cannot earn
  ranks or eject USA pilots. Ordinary player unit stats are unchanged.
- Object save version 11 stores camp lineage, owner and setup-applied state.
  Older object saves leave those fields empty. Loaded, already-initialized bodies
  are not re-scaled or healed. Ownership changes remove camp treatment and check
  identity, restore normal rank-based maximum HP proportionally, and clear combat
  handoff/cooldown state. Destruction detaches tracked pointers before reuse.
- The accepted non-archived guard block was transferred mechanically with a
  before/donor/after receipt. V3 keeps authored centers and radii; it does not use
  the archived retaliation controller, shrink camps or relocate failed placements.
  Released transport infantry keep guard/return boundaries; slaved Mob members
  and drones retain their native controller. Shared camp assistance and Easy-only
  crush pauses remain. Aircraft roots start airborne at the donor's 100-unit height.

### Marauder asset

The candidate contains the exact donor correction, still named
`CombatLab_GLATankMarauder` to avoid silently changing its tested identity. It is
an isolated reskin with the missing PRIMARY AI turret restored. Retail Marauder
definitions and ordinary enemy-general production are not overwritten. Verified
Foundry camp spawning and local-player Marauder creation select this corrected
template; the authored/root engine identities in seed data remain unchanged.

The profile stores normalized text but pins the original CRLF bytes. Offline
staging restores only those line endings and verifies SHA-256
`48eb3e390d436d4700c40ef965dabe0f42df89328d2aef6f04b44a29a4bb7b1e`.
The runtime compares those bytes before loading the isolated object definitions.
Staging refuses to replace an existing directory. No file was installed.

Example from this pass:

```powershell
python -B scripts/archipelago_stage_foundry_assets.py `
  --bundle build/archipelago/foundry-integration-20261023-b/content-check/content.json `
  --out build/archipelago/foundry-integration-20261023-c/candidate-content
```

That existing bundle has real-content blockers. Its asset receipt explicitly says
so; staging the correction is not approval to publish its camps. The main
`archipelago_build_foundry.py` command also emits the correction into its own new
candidate-content directory.

### Verification and remaining limits

The tests exercise frozen health/damage calculations, rank-HP replacement,
one-time setup/save predicates, owner admission, supported and conflicting
loadouts, exact asset hashes, preserved authored input, stable six-root expansion,
and no-overwrite staging. Shared Python/bridge/native vectors cover 3,437 loadout
combinations. Source-wiring assertions check lineage serialization, upgrade scope
and lifecycle hooks. The actual bridge receipt/reconnect/file cycle is tested.

These are offline data/policy tests plus compilation of production callers, not
engine object execution or live save/load acceptance. The separate linked game
candidate, registered-world content path, missing real placements/variants, native
promotion availability and independent Hold/Win rules remain unfinished. Upgraded
combat evidence remains excluded until exact upgraded counter/item requirements
are connected; base evidence cannot unlock an upgraded defender configuration.

The later authorized combined-game check still needs to verify exact modules and
loadouts, new/evacuated/replacement children, save/load without healing, ownership
cleanup, retained leashes/assistance and one natural root kill through AP. No
game, simulations, server or full matrix was started in this pass.

Final offline totals: 17 Foundry Python tests and 26 existing AP contracts pass;
both actual readers pass the 3,437 shared loadout cases; bridge receipt/reconnect
tests pass; 22 affected production callers compile as x86 with the saved SDK.
Existing engine compiler warnings remain. The preservation comparison checks
8,554 authoring/submodule/protected hashes: zero authoring changes, zero existing
settings/result changes. The 22 changed pre-existing files are the intended AP
integration source, tests and this note; new source files are separately visible
in Git. Detailed receipts and compile logs remain in the third-pass directory.

## Fourth pass: registered AP world and isolated linked candidate

Current sequence: connect packaged Foundry content to the registered AP world's
locations, ownership rules and version-3 exporter; test the actual hooks and both
readers; configure and link Zero Hour in a new candidate build directory. No game,
server, simulations, installation or playtest replacement is authorized.

Foundry is the default content path. The old catalog remains an explicitly chosen
development fixture, never a fallback for missing real content. The packaged
identity registry is loaded before AP registers its location names; retired root
IDs stay reserved. Source paths are not runtime dependencies of the package.
Independent mission Hold/Win and native promotion availability remain unresolved
and fail closed. Connecting these hooks does not make the current real content
complete or publishable. No fixture is substituted into its missing placements,
unresolved variants or missing evidence.

All new artifacts go under `build/archipelago/foundry-integration-20261023-d`.
The before snapshot includes both working trees, the Foundry submodule and the
existing protected-input list. Authoring files, combat settings and historical
results must match it at completion. The separate candidate uses existing SDK and
dependency files read-only; only its own build tree receives compiler output.

The linked game build uses the shorter `build/foundry-d` path to avoid Windows
object-path limits. Its earlier failed long-path configure is retained under the
fourth-pass directory. All copies of previous results remain untouched.

### Implemented and verified

- The package loader registers the saved camp/root registry before AP freezes its
  location dictionary. Removed roots stay reserved, but only current roots become
  locations. A rehashed bundle with altered root IDs/keys is still rejected.
- The registered hooks create exact root locations, size the existing item pool
  to those locations and install evidence-backed, single-general rules. Facility,
  technology and separate promotion checks use the CollectionState being queried;
  a callback cannot accidentally reuse another state's ownership. Unknown mission
  wins, holds and promotions remain false. Normal generation stops with a useful
  error instead of attempting a dishonest fill. No items were precollected.
- Seven medals open Boss admission. All eight mission-win locations, including
  the locked Boss Victory event, remain blocked until independent rules exist.
  The old catalog is selected only by `content_mode: development_fixture`.
- The compiler now emits `ap-world/generalszh.apworld` as well as its existing
  content/counters/registry/assets. Packaging includes `archipelago.json`, Python
  modules and the exact bundle; fixed archive metadata gives deterministic bytes.
  Folder and zip imports are tested. No donor checkout or browser is required at
  runtime. Blocked inspection packages require explicit opt-in and cannot generate.
- A release build found an unused recording call to the debug-only `peekSleepTill`
  method. That AP no-op call was removed; no state-machine, targeting, stat or
  timing logic changed. Earlier debug-only caller compilation did not catch it.
- The Zero Hour target linked as `build/foundry-d/GeneralsMD/Release/generalszh.exe`.
  Its final hash is recorded in `build/foundry-d/candidate-1.json`; the initial
  link receipt and resumed-build logs remain alongside it. The game embeds build
  information, so a fresh relink need not reproduce identical executable bytes.
  The separate bridge candidate also builds with zero warnings/errors. Neither
  candidate was installed. The game executable was never run.

The actual registered-world hook exercise exports twelve synthetic camp roots,
not manually constructed reader JSON. Both the production bridge file cycle and
native validator accept that export, preserve all twelve IDs and reject damaged
profile/loadout/identity cases. The source fixture is labelled synthetic and is
kept separate from `real-ap-world-final`, whose existing four content blockers
remain unchanged. No synthetic camp or evidence was inserted into real content.

### Commands and results

The Foundry suite passes 22 tests, including real AP state, package loading,
deterministic archives, reserved IDs, missing/blocked content and owner isolation.
The existing 26 world contracts and 55 data/packaging contracts pass. Both readers
pass 3,437 shared loadout vectors and their six-root and twelve-root input tests.
Bridge receipt/reconnect/replay tests pass; the built bridge executable completes
one network-free file cycle with the actual registered-world export. All 22
affected native callers compile, and the complete game target links.

Existing YAML/Main tests run against a new materialized AP copy under this pass,
explicitly in development-fixture mode. Four valid generation/export cases pass;
the two impossible selections are rejected without reroll. The minimal restrictive
fill check also passes. These are fixture compatibility checks, not Foundry fills.

Reproduce the isolated game build (never run `install`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_foundry_candidate.ps1 `
  -WindowsSdkRoot <existing-sdk-root> -DependencyBuild <existing-dependency-build> `
  -OutputDirectory build/foundry-candidate-new
```

For a separate managed bridge build, restore and build the actual bridge project
with a new absolute `BaseIntermediateOutputPath`, a new `--output`, and
`-p:DefaultItemExcludes=**/obj/**`. This avoids an old publish cache and prevents
old generated assembly attributes being compiled as source. No old cache was
deleted and no project settings were changed to work around it.

### Still blocked

Real content still contains an unsupported Laser Paladin camp, the ordinary Rebel
camp assigned to Toxin, and two camps without reviewed placements. Its selected
bundle has zero enabled camps/counters and is deliberately unusable. Boss variant
choices, missing combat evidence, exact upgraded counter/item support, native
promotion availability and independent Hold/Win requirements remain unfinished.
None was replaced with a permissive default. Broad weakness and Anti-Elite gaps
remain visible. This build does not establish those progression rules.

The separately authorized combined-game check remains necessary for exact spawned
loadouts/stats, child lifecycle/save/load, assistance plus AP leashes, transferred
player fixes and a natural root kill reaching AP once. No live game, simulation,
AP server, deployment or full matchup run occurred in this pass.

The final preservation comparison checks 8,554 donor/Foundry files plus the
80-file pinned evidence list: zero donor changes and zero protected changes.
The 18 changed pre-existing files are the intended AP source, tests and docs;
the three new implementation/test scripts and package loader are separately
visible in Git. Settings, authored source, historical results and ledger remain
unchanged. `verification.json`, `before.json` and `final-changes.json` record the
comparison. The final game SHA-256 is
`0c08c6ed05080c23d7d4d75aade16a38fd7de37194f28170c959866354439c98`.
The exact Marauder correction was also copied only into this isolated candidate's
`Data/APCampMarauder.ini` and verified against the unchanged pinned hash.

## Fifth pass: remaining seed blockers

Current sequence: preserve both trees again; connect supported upgraded-defender
evidence and the already transferred Marauder runtime identity; reject conflicting
counter claims; check complete native item dependencies; produce a headless,
specific readiness report from the saved bundle; verify AP ownership and readers.
No combat values, saved source, placements, results or game files may change.
Outputs use `build/archipelago/foundry-integration-20261023-e`.

Research confirmed that the exact mission table is deliberately deferred in the
implementation guide, section 3. The saved `missionLogicStubs` are placeholders,
not requirements with defined values. The four saved camps still come from the
Foundry example data (`author: fixture`). Existing coordinate exports use sample
IDs `Cluster_1` through `Cluster_3`, not those camp IDs. They cannot be joined by
position or name guesses. This pass will not silently author a mission table,
replace illegal unit choices, assign sample coordinates or grant promotions with
a unit item. Those are missing content decisions, not parser failures.

### Resolved code gaps

Supported defender upgrades and salvage levels can now qualify exact counter
evidence. Every trial must have the same validated loadout; all three must still
meet the existing outcome, seed, participation, settings and approved-size rules.
The counter file carries explicit upgrade/weapon flags and actual runtime names.
Base/upgraded/salvaged results cannot substitute for each other, including a
different member of a broad weakness family. Attacker-upgrade and ability-driven
evidence remains held until its actual AP item/promotion delivery is connected.

The Marauder lab name is translated only through the byte-verified correction
already installed by AP camp setup. No generic prefix stripping or general
variant merging was added. An uncorrected retail Marauder trial does not qualify
the corrected Marauder. Authored engine labels remain untouched.

Two eligible series for the same configuration now stop import even when one
series is a loss. Previously duplicate detection considered only positive
counters and could overlook the contrary series. Different explicit upgrade
configurations remain separate. No winner is selected from conflicting sets.

Native item prerequisites are checked through their actual AND/OR producer paths,
not only `allRequiredItemIds`. Unsupported native requirements no longer hide in
that summary's omissions. An unsupported alias does not erase another general's
valid production path; its own route remains unusable and is reported separately.
No missing research, technology or promotion is treated as owned.

### Headless readiness check

`scripts/archipelago_check_foundry_readiness.py --bundle <saved-content.json>
--out <new-directory> --starters 0,3,6` writes `readiness.json` and `readiness.txt`.
It does not load browser state, rewrite its inputs, install data or launch anything.
Omit starters for an all-nine-general overview, not a seed approval. The same
check feeds the registered world's preflight and the compiler's new readiness
outputs. Compilation now exits 2 when seed prerequisites remain unfinished,
even if its package was built successfully. This is not an IO/build failure.

The check separates missing content, mission rules, exact counter availability,
native promotions and unsupported item effects. It uses an explicitly hypothetical
maximum supported inventory only to find impossible routes; no AP state is changed
and this diagnostic never grants access. Unused promoted units no longer blanket-
block unrelated counter routes. Unknown mission rules still block generation.

The saved-content report contains the same four camp blockers and sixteen missing
Hold/Win rows (two for each of the eight maps). That input has zero placed camps
and zero eligible counters. The report does not turn the four demo camps into a
finished campaign or treat the planning-only mission schema as an approved table.
Current source review also checked the donor's October 15 economy/promotion
review and October 23 combat-to-AP completion review; neither supplies that table.

### Verification

31 Foundry tests pass. Added cases cover supported drones/Countermeasures,
Autoloader, Toxin Shells plus Beta, salvage and armed Mobs; mixed or unsupported
loadouts; contrary losses; Marauder identity proof; hidden native prerequisites;
route-specific alternatives; separate promotions; read-only/no-overwrite reports;
and actual AP CollectionState access for an upgraded defender camp.

A separately labelled synthetic registered-world export carries twelve upgraded
roots through the actual bridge file cycle and native reader. Both readers retain
the exact configuration and stable IDs. Native tests also pass all 3,437 loadout
vectors; the actual native slot-data caller compiles. Existing 26 world contracts
and 55 data/packaging checks pass. The main build command was exercised with
clearly synthetic manifest-bound cases: one camp, six roots, one upgraded counter,
and the expected blocked-seed exit because mission rules are absent. No synthetic
input was placed in real authored data or historical combat results.

No combat code, profile, budgets, spawn settings or game candidate changed. No
game, server, simulations, deployment, browser work or full matchup run occurred.
Real camp choices/placements, independent mission requirements, promotion
availability and missing bounded combat evidence remain the next content work;
the code does not have enough approved information to invent them safely.

Final preservation: 8,554 donor/Foundry files and the 80-file pinned list have no
changes. Nine pre-existing AP source/test/documentation files changed as intended;
the new readiness module, command and counter-connection tests are separately
visible in Git. No settings, authored data, combat results or ledger changed.
The existing game candidate retains its fourth-pass SHA-256 unchanged. Detailed
receipts are in this pass's `verification.json` and `final-changes.json`; the final
human-readable blocker list is `saved-content-readiness-final/readiness.txt`.

## Sixth pass: approved draft corrections, item delivery and mission proposal

The separate `Mission-Requirements-Proposal-2026-10-23.md` and companion JSON
contain all sixteen proposed Hold/Win rows, nine-general restrictions, shared
starting-cash/production proposals, native income dependencies, starting-
restriction review and both earned/shuffled promotion choices. These are not
enabled access rules or current YAML options. Missing starting facts, rank/point
availability, power delivery, required buff copies and script routes stay
unresolved. The current one-copy economy pool cannot meet all proposed floors;
no items were precollected or reclassified to conceal that. The proposed GLA
Ambush exception remains separate from camp weaknesses.

`tools/cluster-editor` is the existing placement app. Its eight map files and
terrain parser were found; the Tank map parsed offline (540x440 including a
70-tile border, 1,771 objects, 47 build-list entries). Its TypeScript source also
passes a no-emit check using the main checkout's existing dependencies, whose
lockfile hash matches the donor. The donor lacks its own node_modules; none was
installed there and neither app/browser storage was changed. This is a parser
and type check, not rendered placement acceptance. AI-authored marker proposals
and terrain/script/path reviews remain subsequent content work.

The new `archipelago_import_camp_positions.py` accepts single-map or all-map
exports and explicit reviewed links to stable Foundry camp IDs. It refuses
name/order guesses, count/tier/map drift, duplicate assignments, unreviewed links,
invalid values, unsupported reserved-center areas and overlapping spawn areas.
Native and editor spread both use the 0.70 scalar internally; the converter
preserves the raw spread to avoid scaling twice. It never changes camp counts,
units, leashes or authored requirements. Partial placement outputs identify every
missing camp. No real coordinates were invented/promoted in this pass.

The two approved unit replacements are generated by
`archipelago_prepare_foundry_followup.py` into a deliberately non-production
wrapper. Exact native labels are `Chem_GLAInfantryRebel` and
`Lazr_AmericaTankCrusader`. Laser Tanks get a distinct proposed enemy row, not a
false equivalence with ordinary Crusaders. Old spawn-entry keys are explicit so
future application can preserve root check identities. Existing camp counts,
weaknesses, rationale/history and all original source bytes are retained. A
possible later Toxin Rebel nerf was only recorded, not applied. Old weakness
claims still need review after these substitutions.

### Completed existing-group delivery connections

The source audit found seven missing bindings in verified unit producer paths.
`item_groups.py` now reserves additive IDs 270100012..270100018 for Infantry
Vehicles, Miscellaneous Infantry, Miscellaneous Vehicles, Helicopters, Airfields,
Planes and Vehicle Upgrades. AP item names/IDs, progression classification,
Foundry item-pool inclusion and the actual C# receipt mapping agree. Old IDs,
medals and the development-fixture pool are unchanged. Foundry includes these
extra items only when its verified native records reference them, and refuses
insufficient fillable locations instead of truncating required items.

These are existing native unlock groups, not new item granularity modes or combat
effects. Unlocking an upgrade group opens its legal native research; it does not
research it or grant a science. Aircraft excluded from camp tests were not added
to the test roster. Unsupported attacker-upgrade/micro evidence still cannot
stand in for baseline evidence.

The final audit covers 277 source entries (213 with verified build records), all
32 native group definitions and 17 faction/general/science references from unit
build alternatives. Zero unknown runtime groups remain in those unit build
requirements after this change. That is not proof all future item effects or
General's Powers work: unbound helper/starting/future groups are labelled, and
promotion availability is explicitly unresolved. No tested answer is invented
for a merely obtainable unit.

### Saved-evidence reuse check

`archipelago_audit_saved_evidence.py` read 61 existing evidence-named files in the
donor build tree: 60 combat exports and one unrelated receipt. Thirty-nine exports
record differing profile inputs; twenty-one lack the full profile proof needed
by the new connection. Missing proof is distinguished from a demonstrated
difference. None establishes a currently admissible three-trial answer under the
compiler's frozen-profile policy. This does not erase their historical value or
claim every recorded fight was faulty. No manifest, result, recommendation,
ledger or purpose label was rewritten.

Before future collection, ensure its manifests record the required source/data
profile proof (or an explicitly verified executable/source-lock connection).
Do not spend fights producing another export the importer cannot qualify.
Diagnostic trials remain diagnostics. The audit itself admits no evidence; any
future candidate still requires the main compiler's manifest-bound case rebuild,
conflict/seed checks and separately authorized combined-game/leash qualification.

### Verification and limits

44 Foundry tests pass, including actual AP CollectionState ownership, each new
group, missing producer/wrong general, money not replacing a unit, unchanged old
IDs/pool, separate promotion checks, source-preserving substitutions, malformed
and partial placement input, overlap/review/count checks, non-overwrite output,
draft rejection and read-only evidence discovery. The existing 26 world and 55
data/packaging contracts pass. The actual managed bridge tests all seven new
receipts, unchanged cash and replay alongside its existing reconnect/progressive
contracts; the real bridge candidate compiles separately with no warnings.

One initial isolated .NET intermediate-path override included old generated
assembly attributes. A build using the normal ignored intermediate directory
and a separate output succeeds; the failed output was not removed or installed.
A receipt test initially mistook successful replay acknowledgment for a second
grant; the corrected test asserts the real contract: accepted replay with
byte-identical delivered history. No production replay behavior changed.

Receipts/new artifacts are under `build/archipelago/foundry-integration-20261023-f`.
No game, AP server, simulations, playtest-file replacement, combat/stat changes,
new default settings or donor edits occurred. The app and placement tool remain
intact. Real placements, concrete/approved mission alternatives, complete
promotion/research/power delivery and compatible evidence still block a finished
seed; a draft table and passing component tests are not a completed AP game.

Final preservation receipt: 8,524 donor/submodule source files, 76 additional
protected inputs and all 61 discovered evidence-named files were rehashed with
zero changes. Seven existing AP source/test/documentation files changed as
intended; there are no unexpected pre-existing-file changes. The unchanged game
candidate hash is still
`0c08c6ed05080c23d7d4d75aade16a38fd7de37194f28170c959866354439c98`.
See the new pass's `verification.json`, `final-proposals/` and
`saved-evidence-final/` for the receipts and separate proposed source.

## Seventh pass: recover the 21 exports missing build proof (October 23)

This is offline recovery, not a rerun or approval of new AP counters. The earlier
`missing_profile_proof` label does not mean the fight records are missing or bad.
The original manifests, results, settings, authored source and ledger remain
untouched. No game, simulation, AP server or installation was started.

Added `scripts/archipelago_recover_saved_evidence.py` and ten focused tests. It
checks original export hashes against the previous audit, validates manifest
identities, finds case files by the hashes frozen into each experiment, rebuilds
the historical classification with the existing evidence code, and matches the
exported records against compact raw result lines. Runtime fields, upgrades,
health, participation and outcomes must agree; review warnings cannot be removed.
Experiments, retries and repeated exports remain distinct. Diagnostic fights
cannot become calibration trials. Outputs require a new directory outside the
preserved donor checkout.

Recovery outcome:

- All 21 exports were investigated. Their records represent **45 distinct
  historical fights**, not 21 missing fights. All 45 have matching raw records
  and manifest-bound case files and were recorded as usable: 39 diagnostic
  fights and six calibration fights. Repeated aggregate exports add no trials.
- The six calibration fights are two separate three-seed Toxin RPG Trooper
  versus Hard Paladin experiments: 100 RPGs versus eight Paladins. Both series
  cleared the camp. The older build left 67/67/67 attackers; the repaired
  retargeting build left 59/56/52 in seed order. They use the same three seeds
  across **different executables**, not six independent current-build trials.
  Their incomplete native-source proof and the exported untested Toxin alias
  remain visible. Neither series is newly approved as a current-profile counter.
- Found the exact archived attacker source lock under
  `d3d-startup-offline-20261018-a/backups/3-combat_lab_attacker_resolution_lock.json`.
  The final speed exports bind its hash. It recovers four native-source hashes
  missing from the manifests themselves.
- The same directory's `protected-before.json` records the exact final-speed
  executable (`b57be55c...`) alongside **all 15 expected profile input hashes**,
  with no source/settings mismatches. Ten exports reference that executable,
  but two are aggregates: they represent eight diagnostic fights, not ten.
  This is a matching-executable source snapshot, not a newly manufactured
  compilation attestation or a rewritten manifest.
- Recovered all four final 1x/2x diagnostic pairs. Recorded outcomes, survivors,
  remaining health and logical-frame durations match exactly in every pair.
  This checks saved measurements; it does not rerun the movement analyzer or
  prove that leash-enabled AP gameplay matches the leash-free lab.
- The broader raw-file search encountered 59 malformed lines. They are listed
  without deletion or repair; none prevented matching the 45 target records.

**No current-profile counter was added, and no importer gate was relaxed.**
Historical diagnostics and current AP counter approval are different questions.
Do not rerun these diagnostics merely because an old export omitted source
hashes. Keep the recovered speed checks and Paladin comparisons as historical
evidence; missing current-profile counter trials and combined-game qualification
still require their own separately authorized work.

Final artifacts: `build/archipelago/evidence-recovery-20261023-final/` contains
`recovery.json` (per-export provenance, unresolved proof, and speed pairs),
`historical-records.json` (deduplicated records with original export/raw/case
references, explicitly not AP-approved), `report.txt`, and
`protected-inputs.json`. Intermediate investigation outputs `-a`, `-b`, `-c`
remain separate and are superseded by `-final`; none replaced historical data.

Reproduce into another new directory:

```powershell
python scripts/archipelago_recover_saved_evidence.py `
  --audit build/archipelago/foundry-integration-20261023-f/saved-evidence-final/evidence-audit.json `
  --donor C:/Users/Matt/.codex/worktrees/46e5/GeneralsAP `
  --profile Data/Archipelago/contracts/foundry_combat_profile.json `
  --out build/archipelago/evidence-recovery-NEW
```

Verification: ten new recovery tests and all 44 existing Foundry tests passed.
The recovery rehashed **10,385 protected inputs with zero changes**, including
donor/submodule source, authored data, settings, all inspected raw results and
exports, archived cases/locks/snapshots, and the encounter ledger. The expected
AP Python optional `_speedups` warning uses its supported pure-Python fallback;
it did not fail the tests. This pass changes only the recovery script, its tests
and this documentation; no combat/AP runtime code or behavior changed.

## Current handoff: background-only launch boundary (October 23)

This supersedes historical permission for hidden/muted game tests and the
suggested next combined-game camp encounter. That encounter remains a future
proposal, not an authorized background job. Do not launch the game, startup
probes, GUI simulations, browser/previews or desktop automation. Do not change
focus/input, play audio or initialize an audio device. Hidden is not headless;
there is no qualified headless Generals runner at present.

The preserved authoring worktree's launcher policy was updated narrowly in
`scripts/native_case_permit.py`: both creation and use of a native permit now
refuse before validation, reservation, preparation or process creation. This
also blocks the current-case, guarded-harness and startup paths; old permits,
environment variables and `--review-window` cannot grant permission. Existing
permit mechanics remain tested behind a test-only mock of this new restriction.
Five separate policy tests exercise the real refusal with process, file-write
and desktop checks mocked and asserted untouched. No gameplay source, combat
profile, settings, authored data, historical result or ledger was changed.

The existing console worker already provides bounded output, Windows job
ownership and owned-process cleanup. Keep it; do not add a duplicate runner.
Its caller must still audit a command as headless and audio-free before use.
Do not wrap the game or another GUI in that worker, invoke archived runners
directly, use stale approvals, or terminate unrelated processes.

Next permitted work remains offline content/provenance/rule preparation and
bounded source/contract tests. Matthew's fresh explicit request and a reviewed
launch path are needed before any foreground work. Restoring foreground
permission later must not silently undo existing case/ownership/muting guards.
No offline pass or mocked launch establishes game behavior acceptance.

Offline verification: 74 tests ran across background policy, native permits,
launch safeguards, batch/current-case routing, startup handling and batch runner;
73 passed and one existing test was skipped. Initial legacy routing/startup
tests correctly hit the new restriction before their older assertions. Their
fake-only fixtures now mock the policy so those underlying contracts remain
tested; the five new refusal tests do not mock the restriction. No native game,
browser, desktop query or audio device was used to verify this policy.
Preservation comparison rehashed 10,385 previous inputs: only the five intended
existing authoring policy/test/documentation files changed; zero unexpected
changes. Authored logic, combat settings, historical results and ledger match.

## Next check prepared offline: one Easy camp

See `Easy-Camp-Integration-Check.md`. New non-launchable packet:
`build/archipelago/easy-integration-check-20261023-a/`. The preparation helper
reads the unchanged three-root Technical example from the separate proposal,
resolves the Toxin variant, pins the frozen profile and unchanged game candidate,
and emits exact test-only root IDs plus pending observations. Eight new tests
and all 44 Foundry tests pass. No runtime slot file, false combat trials, AP
access-rule bypass, real registry update, deployment or launch grant is created.
Placement/radii, isolated runtime packaging/session setup, flag review and fresh
foreground authorization remain explicit gates. Server behavior cannot be
claimed from file-only evidence. All live observations remain not run.

## Easy check: placement survey and inert runtime overlay

Offline follow-up staged `build/archipelago/easy-runtime-check-20261023-a/`:
14 hashed files, about 9.15 MB including receipts, no retail archive clone,
installation or launch. `Inputs/Seed-Slot-Data.fixture.json` contains one Easy
camp/three exact Toxin Technical roots and zero counters. It is labelled for
runtime ingestion checks only, outside Game/UserData, with placement review
pending and no generated AP world or launch grant. Native protection/profile
values, original authored files, test-plan inputs and the game candidate remain
unchanged. See `Easy-Camp-Integration-Check.md` for reproduction/artifact details.

The existing map parser ran in console Node, not a browser. Best surveyed point
(1500,2100) remains a recommendation, NOT a passed safe placement: dry sampled
spawn area but uneven/wet surrounding chase survey and nearby object origins.
No 600-unit-clearance candidate passed the conservative checks. Native paths,
object footprints, mission scripts and team/flag setup are not proven. Baseline
spread/defend/chase values 225/375/500 were not reduced to force a pass.

Found a real map-name discrepancy: editor/runtime asset GC_ChemGeneral versus
the native reader's GC_ToxinGeneral lookup. The private overlay stages a
byte-identical map under the latter test-only leaf; no source/native mapping or
original map changed. Normal challenge-menu integration remains unresolved.

Verification: 13 Easy plan/package tests and all 44 existing Foundry tests pass.
The production native validator accepted the actual staged file and rejected
profile/identity/scaling corruption. The packaged console bridge translated
one synthetic root, kept state on process replay and rejected a wrong-seed
outbound without changing saved progress. Both final owned-console worker
receipts report completed/exit 0, no forced cleanup, no GUI launches and no
remaining owned processes. Earlier compiler-helper failure/cleanup is preserved
and not counted as a clean pass. No game, GUI, browser, server or audio launched.

Final preservation: 10,385 previous protected inputs checked with zero unexpected
changes (the same five previously documented policy changes remain). All 14
package hashes, its staging inputs and the original Easy plan input hashes match.
Safe-placement review, isolated retail assembly, player ownership/flags, normal
mission-name resolution and fresh foreground authorization remain outstanding;
runtimeReady and productionReady stay false. No live result was invented.

## Retail map identity and placement follow-up

`APMapNames.h` now provides the retail leaves verified from SHA-qualified
Campaign.ini and explicit legacy aliases. The real reader's mapping/lookup uses
it; all eight editor maps agree. Actual native caller compilation, standalone
compiled alias/v3 checks, five map-name contracts, six geometry tests and the 44
Foundry tests pass. No JSON mission names, root IDs, authored settings or combat
profile were changed. See `mapname-fix-20261023-a/retail-qualification.json` and
`Easy-Camp-Integration-Check.md`. Existing candidate/overlay bytes stay unchanged;
this source fix still needs a new isolated link before use in the game.

The prior Easy site is now explicitly rejected: it is near planned enemy base
structures. Expanded native-water-aware survey `easy-placement-20261023-g`
removes road-endpoint false obstacles and conservatively excludes build-list
neighborhoods, without changing boundaries. No remaining candidate is statically
cleared. Do not activate the old inspection overlay or substitute a failed site.
The camp-position program was confirmed as tools/cluster-editor; Matthew's
separately requested Astra subagent owns its offline renderer/agent-workflow
improvements, without editing original maps or AP data. Live checks remain blocked.

## October 24: Tank placement recovery and offline connection verified

The historical Tank mission has three configured waypoint-offset centers and six
native Hard preferences; it was not necessary to invent the existence of Tank
placements. Their actual fallback-resolved runtime positions are not established
by those rules alone. See `Easy-Camp-Integration-Check.md` for coordinates,
footprint/cliff/connectivity checks and their explicit unresolved limits.

A new independent candidate linked under `build/foundry-mapname-20261024-a/`,
with generated metadata isolated from source and no install/launch. The saved
six-root Medium Tank camp was staged as a component-only AP world, exported
through the actual registered AP hook, passed through the real file bridge and
read by the production native JSON/contract validator. All six identities,
placements, loadouts, frozen combat values and the Hold gate survived. Replays
and wrong-session rejection passed. Full AP generation correctly remains
blocked; no missing mission condition/counter was made true and no fake combat
results were introduced. This did not replace the separate Easy Toxin check.
Current receipts: `build/archipelago/offline-integration-20261024-a/`.
All historical evidence, source settings and authored placements stay protected;
there is still no game, browser, server, natural-kill or live-leash acceptance.

## October 24: inert Tank mission/team setup

`tank-check-prep-20261024-a/packet-b/` now prepares Air Force (AP index 0) versus
Tank through retail CHALLENGE_0 Mission04, with map-side ownership and the
dedicated camp team established from source. It stages only a Rocket Infantry
test receipt, no progress or economy/promotion grants, and preserves the six-root
Medium camp's original IDs, Hold requirement, ranks, stats and loadouts.

The historical Medium center fails the newly mirrored native center-ring terrain
predicate. A separate unreviewed candidate at (1370.5998,731.4449) passes the
bounded source/geometry checks without editing authored placements. Actual native
positions, mission scripts, starting funds and ownership remain live-only checks.
See `Easy-Camp-Integration-Check.md` for the exact limitations and future check
sequence. The file bridge and native console reader pass the new packet; 86
preparation/regression/geometry tests pass. No game, browser, server or active
runtime flags were used. This prepares a test; it does not unblock full generation
or qualify leash behavior against the combat evidence.

## October 24: private runtime files and launch review

`tank-runtime-prep-20261024-a/runtime/` now holds independent local retail copies
and the unchanged Tank packet: 319 hashed files, 34 archives, about 2.87 GB. It is
ignored private test material, not redistributable content. No playtest files,
settings, authored logic or results were changed. No player profile, flags or
launcher were activated; the native launch refusal remains intact.

The inert launch review pins Air Force against Tank, the precise candidate/map,
working directory and private user-data path. Source/byte checks cover archive
precedence, registry fallback members and x86 dependencies without executing the
game or loading audio/graphics DLLs. All 43 focused/regression tests and the
production console-reader check pass. See `Easy-Camp-Integration-Check.md` for
receipts, preservation details and limitations. In particular, file assembly does
not establish Direct3D startup, native camp placement, leashes or natural AP
completion. A newly authorized foreground check and reviewed activation/launcher
are still required; full seed-generation blockers are unchanged.

## October 24: private player case and one-shot source prepared

`tank-player-prep-20261024-a/player-case/` contains a new external private profile,
the original single Rocket Infantry receipt, zero progress and an offline-default
`Launch-Tank-Once.ps1`. The actual file bridge populated it; the original runtime,
settings, authored data, results and playtest installation remain untouched.
The unchanged native launch guard refuses the launch switch before reservation
or native process creation. No current-case authorization was issued.

All 45 focused/regression tests pass, including mocked one-shot failure/cleanup,
profile and source drift, and reuse refusal. Actual CLI check/refusal, PowerShell
parse-only inspection, native slot reading and disposable file-bridge replay
are documented in `Easy-Camp-Integration-Check.md`. Foreground APIs and gameplay
remain untested. This prepares the next controlled check; it does not authorize
launch, prove counters or resolve the existing AP-generation blockers.

## October 24: private muting configured without a game launch

`tank-muted-player-20261024-a/player-case/` is the current prepared one-shot case.
Five private volume settings are zero; an explicitly pinned, additive audio-only
GameData file in the private runtime disables the sound device/movie-audio path.
This avoids both Bink's nonzero volume floor and the unavailable Release
`-noaudio` flag. No original runtime bytes, combat settings, authored logic,
results or playtest files changed. The earlier case/receipts remain historical.

All 41 focused tests and the default/refusal, parse-only, native reader and bridge
replay checks pass. See `Easy-Camp-Integration-Check.md` for paths and limits.
Silence/startup/gameplay remain live-only observations. Launch is still blocked
pending fresh explicit foreground approval; no game/browser/audio initialization
or broader simulation was performed.
