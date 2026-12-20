# AP World Skeleton Notes

**Status**: checkpoint notes for the first GeneralsZH AP world skeleton.

**Target Archipelago version**: `0.6.7`.

**Skeleton source reviewed**: `hoppel16/APSkeleton`.

---

## 1. What We Kept From APSkeleton

The world keeps the useful APSkeleton shape:

- a small `World` class that delegates to item, location, region, rule, and option modules
- a separate item table
- a separate location table
- explicit `create_item`, `create_regions`, `create_items`, `set_rules`, and `fill_slot_data` hooks
- an `archipelago.json` manifest

This structure is intentionally simple so future agents can replace scaffold data without rewriting the whole world.

---

## 2. What We Rejected From The Attached Edits

The attached APSkeleton edits were not copied directly because they conflict with GeneralsAP's current vision.

Rejected assumptions:

- `44000` item/location IDs. GeneralsAP owns namespace `270000000+`.
- campaign missions as alpha checks. Current alpha goal is Generals Challenge plus boss.
- 63 challenge mission checks. Current model is one mission victory per challenge map plus selected cluster-unit checks.
- skirmish honors and skirmish medals as checks. These are outside alpha-core. Main challenge victory medals are different: they are core shuffled AP progression items.
- all locations accessible from start. Medium/hard cluster and boss logic need gates.
- empty `fill_slot_data`. GeneralsAP requires immutable seed slot data.
- `minimum_ap_version` below `0.6.7`.
- abstract mission items standing in for actual unit/building/general-power progression.

The edits are useful as beginner AP-world scaffolding, but not as the logic model.

---

## 3. Current Skeleton Contract

The committed skeleton now provides:

- AP overlay package under `vendor/archipelago/overlay/worlds/generalszh`
- manifest targeting Archipelago `0.6.7`
- canonical map keys and slots
- mission-victory AP IDs
- cluster-unit AP ID helper
- mission and cluster runtime-key helpers
- empty v2 slot-data shell
- deterministic testing slot-data payloads for `default` and `minimal`
- a slot-data validator shared by AP-world tests and the local bridge fixture path
- seven shuffled main challenge victory medal items
- boss gate requiring all seven victory medals
- boss mission victory location carrying the locked final `Victory` item as an AP event location with no normal AP address
- tests for IDs, runtime keys, manifest version, and slot-data shape
- real AP 0.6.7 generation/fill smoke and packaged bridge smoke against a local real `MultiServer.py`

The skeleton intentionally does not yet implement:

- real cluster selection
- weakness/capability logic
- final authored unit capability data and normal YAML starter-selection policy
- mission `Hold` / `Win` rules
- final AP launcher/connect UI

---

## 4. Logic Expectations For Future Agents

Do not regress to generic randomizer logic.

GeneralsAP logic must preserve these rules:

- Player progression is concrete: usable units/items require their production facility.
- Units/items satisfy explicit weaknesses; players do not unlock a whole weakness category directly.
- Cluster weaknesses start mechanically derived from spawned enemy units, then become author-edited truth.
- Economy and buffs do not replace missing cluster weaknesses.
- Medium clusters require mission `Hold`.
- Hard clusters require mission `Win`.
- Mission `Hold` / `Win` logic is hybrid and hand-authored per map where needed.
- Detection, radar, and special powers can be true mission requirements.
- Slot data is immutable per seed and separate from mutable bridge state.
- Runtime consumes selected checks from slot data; it must not invent AP location IDs.

---

## 5. Next Framework Work

Recommended next framework tasks:

1. Replace the deterministic testing catalog with the authored cluster catalog exported by the visual authoring tool.
2. Wire the approved starting-general YAML options to the explicit seed-starter path without silently choosing defaults; unsupported explicit inputs already fail before fill. Never use aggregate fixture routes as gameplay qualification.
3. Add the per-map mission `Hold` / `Win` table when the mission design pass is complete.
4. Teach runtime to ingest `Seed-Slot-Data.json` and spawn only selected cluster-unit checks.
5. Add AP-world smoke generation once Archipelago dependencies are installed in CI.

Do not implement final weakness tags here if another thread owns that schema.

### Production Prerequisite Audit (2026-10-23)

Facility ownership is not an entirely missing design table. Existing source establishes:

- `Data/Archipelago/groups.json` marks `Shared_Barracks` as non-pool, and
  `Data/INI/Archipelago.ini` places the faction/general barracks in `AlwaysUnlocked`.
- `Shared_WarFactoriesArmsDealers` is a separate pool-eligible group, absent from
  `AlwaysUnlocked`. It now has an AP progression item and bridge translation.
- `Data/INI/CommandSet.ini` connects the base vehicle producers to tank,
  machine-gun vehicle, and artillery build commands. `FactionUnit.ini` also
  requires a Strategy Center for Tomahawks, a Palace for Rocket Buggies, and a
  Propaganda Center for Inferno Cannons. A factory-only rule is insufficient.
- The current group data puts AmericaStrategyCenter/GLAPalace in
  `Shared_StrategyBuildings`, but ChinaPropagandaCenter in `Shared_BaseDefenses`.
  Do not silently regroup these buildings or borrow another faction's tech route.

Implemented source-backed subset:

- `worlds/generalszh/production.py` records baseline facility availability separately
  from required AP items. Barracks need no synthetic AP item.
- Vehicle sources require the factory item. Artillery additionally requires the
  matching faction's tech group. Required facilities cannot replace unit items.
- Three additive IDs (`270100009` through `270100011`) cover factories, strategy
  buildings, and base defenses. Existing IDs are unchanged. All three items are
  progression and each has one pool copy plus its actual runtime group mapping.
- A single compatible faction route must satisfy all cluster weaknesses; the rule
  cannot assemble one answer from mismatched factions. Existing fixture weakness
  mappings remain unchanged. The source test checks each witness against unit
  prerequisites, producer build commands, baseline data, and unlock-group ownership.
- Real AP 0.6.7 tests cover missing/wrong/correct facilities, baseline barracks,
  faction isolation, unsupported-general refusal, restrictive fill, and all-items
  reachability for both presets at seeds 12345 and 54321. Actual bridge receipt
  tests cover the three facility item IDs, runtime groups, and duplicate replay.

Remaining boundaries, not a blanket design hold:

1. The old useful-only factory/tech classifications have been corrected in the
   mapping and implementation guide, following the newer usable-unit rule. Runtime
   ownership and grouping are preserved; no factory/tech building was auto-unlocked.
2. The disabled author-owned `capability_sources_schema.json` has only `requiresProductionItems`, and its
   validator requires a non-empty list for green unit sources. It cannot express
   the real baseline barracks state without inventing a Barracks AP item. The
   disabled example literally uses `Example Barracks Item`. The author-owned
   contract still needs to adopt baseline-facility representation before its own
   production enablement. The source-backed production module does not enable or
   consume this fixture and does not require the visual app to run.
3. The explicit seed-starter path now uses 26 retail-verified general-specific
   witnesses. Normal YAML resolves starters in `generate_early`; programmatic
   `configure_starter_generals(ids)` can supply them before generation;
   rules and slot-data `starterGenerals` use the same immutable selection. A
   single selected general must cover the cluster. Unselected, unsupported, or
   absent explicit routes cannot fall back to aggregate faction possibilities.
   Omission is accepted only by the existing testing payload helper, not the
   registered world's generation, rule installation, or export hooks.
4. Normal `GeneralsZHOptions` exposes `unlock_preset` and the approved
   `starting_generals_usa/china/gla`. The schema's one-per-faction, default-random
   policy is consistent with the guide and now implemented using per-world seeded
   RNG. Explicit and random inputs both fail if unsatisfiable, before fill with the
   cluster and missing requirement per selected general. Superweapons + Infantry +
   Stealth has no verified tank/frontline witness; Superweapons + Tank cannot combine
   their separate tank/artillery capabilities into one Boss-cluster route. Neither
   case rerolls, grants extra generals, or inherits aggregate faction possibilities.
5. Runtime's existing fallback remains Superweapons (2). With an explicit seed,
   the bridge binds/persists the exact selected IDs in its session and emits them
   in inbound `seedStarterGenerals`, `startingGenerals`, `unlockedGenerals`, and
   `sessionOptions.starterGenerals`. Conflicting same-seed session selections are
   rejected. Native admission rejects a fallback/unlocked general outside that
   set before merging or loading seed content; use a fresh profile with the
   bridge ready first rather than silently deleting prior state.

This audit does not enable the disabled authoring contracts or qualify current
fixture seeds as gameplay-solvable. The capability validator now rejects blank,
non-string, and duplicate production-item entries and economy/buff combat coverage;
those are contract correctness fixes independent of the missing production mapping.

### Explicit Starter Qualification (2026-10-23)

- Source: installed retail `INIZH.big` and `PatchINI.big`, read-only. Hashes are
  pinned in `scripts/test_archipelago_general_sources.py`; the check follows each
  producer's actual CommandSet and UNIT_BUILD button, object prerequisites, and
  absence of extra science requirements. Raw retail source is not copied into the
  AP package. Generated prefix names alone never qualify a witness.
- Known exclusions: Air Force/Superweapons have no tank witness; Laser/Tank have
  no artillery witness; Infantry has no tank or MG-vehicle witness; Stealth has
  no tank witness. Existing fixture weakness tags were not changed to bypass them.
- Real AP smoke covers both presets and seeds 12345/54321 twice: unresolved export
  refusal and explicitly supplied starters `(2, 5, 6)`. The latter are test inputs,
  not new gameplay defaults. Wrong/missing facilities, incompatible/absent generals,
  same-general cluster coverage, immutable selection, serialization, fill and
  all-items reachability are exercised.
- Actual C# bridge tests cover starter propagation before/after item synchronization,
  disk restart, reconnect, invalid IDs, selection conflicts, malformed session options
  without partial mutation, and serialized inbound output.
  Native helper tests accept those producer bytes and reject conflicting live
  starter sets; actual Win32 callers compile. No native game lifecycle was run.

### Production Starter Admission (2026-10-23)

The registered world previously allowed ordinary default options to reach aggregate
rules and export without starter IDs. AP 0.6.7 `Main.py` calls `generate_early` and
later `fill_slot_data`; neither was a fixture-only caller. This was a real admission
gap, not merely a documentation issue.

- `generate_early` resolves the approved one-per-faction YAML choices once. It,
  rule installation, and `fill_slot_data` require a supported resolved set and
  validate every selected cluster before proceeding.
- Direct rule installation/export before resolution fails. Invalid explicit or
  random selections report the cluster and unavailable requirements. Neither a
  repeated generation call nor direct export can reroll or bypass validation.
- Existing `build_testing_slot_data` and direct rule-helper tests retain aggregate
  fixture behavior. No production fixture option or new gameplay default exists.
- Real AP tests now include YAML files passed to `Generate.main`, then full
  `Main.main` generation and decoded multidata archives. Valid exported payloads
  pass through actual bridge sources and the native parser. Native-game acceptance
  remains untested.

### Normal YAML Starter Policy (2026-10-23)

The earlier claim that count/default policy was missing was too broad.
`Data/Archipelago/options_schema.yaml` specifies one choice per faction with
default `random`; the canonical guide retains exactly those three option names.
Only those consistent starter sections were adopted, not the historical numeric,
chaos, or granularity fields.

- Canonical choices: `air_force/laser/superweapon` (0/1/2), `tank/infantry/nuke`
  (3/4/5), and `toxin/demolition/stealth` (6/7/8).
- Verified retail prefix aliases: `AirF_/Lazr_/SupW_`, `Tank_/Infa_/Nuke_`, and
  `Chem_/Demo_/Slth_`. The old `Toxin_` entry was not a fourth general or verified
  retail prefix; it is rejected rather than creating another route.
- AP's ordinary Choice parser rolls `random` using global RNG. These options
  retain a `seeded_random=-1` sentinel until the world's `generate_early`, then
  draw once in USA/China/GLA order using `world.random`. Explicit choices consume
  no selection RNG. The resolved set is locked even when validation rejects it.
- `UnlockRegistry.cpp::parseGeneralSetting` is not the mapping authority: its
  `atoi` branch accepts nonnumeric names as zero and its later name mappings use
  stale China/GLA ordering. Its getters currently have no consumers. The AP path
  uses the verified `ArchipelagoState` numeric enum via bridge JSON, not that
  dormant INI parser. No runtime-parser behavior was silently changed here.
- Tests retain the fixed random-failure seed 3, plus successful default seeds
  12345/54321, explicit valid/invalid selections, minimal preset, mixed choices,
  repeated resolution, and unrelated global RNG activity. Failure never grants
  another general, retries a draw, or emits a seed archive.
- The initial broader data-pipeline regression run was not fully green: capacity assertions
  still expect 20/36 extra filler copies from the old 15-item pool (current
  18-item pool yields 17/33), and the packaging/source contract expects the removed
  `decodeJsonStringLiteral` helper in `ArchipelagoState.cpp`. These were not hidden
  by changing unrelated assertions during the starter-options work. Both failures
  were subsequently investigated and repaired as described below.

### Broader Gate Repairs (2026-10-23)

Retained failed output from the initial run:

```text
FAIL: test_item_location_capacity_report -
  assert report["presets"]["minimal"]["extra_supply_cache_copies"] == 20
AssertionError
FAIL: test_release_manifest_and_packaging_contract -
  assert "decodeJsonStringLiteral" in runtime_state_source
AssertionError
```

- Capacity: the three already-approved facility progression items increased the
  fixed pool from 15 to 18. Extra filler is now 17/33 for minimal/default; total
  filler includes the fixed Supply Cache and is 18/34. Added assertions retain
  35/51 total items, 15 progression and 2 useful items. The planning-only target
  inventory consequently changes from 109 to 112, required buffered locations
  from 137 to 140, and default shortfall from 86 to 89. No inventory or location
  generation policy was changed to satisfy the test.
- JSON: the private helper-name assertion was brittle, but the remaining smoke
  request scanner really did fail JSON escape decoding and complete-document
  validation. The existing shared strict parser now handles that production path
  through `ArchipelagoProgress::parseSmokeChecks`, staging all requested keys
  before mutation. Invalid input grants nothing; existing smoke flag and selected
  runtime-key admission remain unchanged.
- The removed helper-name assertion is replaced by compiled production-code tests
  in `native_progress/ProgressTests.cpp`: escaped periods, quotes/backslashes,
  surrogate pairs, top-level member selection, deduplication, empty arrays,
  malformed JSON/types, embedded NUL, and unchanged output on rejection. This is
  not another assertion about source spelling.
- Post-correction validation: the full data-pipeline suite passed; native contracts
  passed under `/W4 /WX`; actual Win32 `ArchipelagoState.cpp` and
  `ArchipelagoSlotData.cpp` compiled. No game or native lifecycle was launched.
