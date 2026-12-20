# Slot Data Format

**Canonical status**: This document defines the future per-seed spawned-check payload contract for Archipelago alpha. It replaces the older generic-slot draft.

Related docs:

- [Archipelago-State-Sync-Architecture.md](../../Docs/Archipelago/Operations/Archipelago-State-Sync-Architecture.md)
- [Archipelago-Logic-Implementation-Guide.md](../../Docs/Archipelago/Planning/Archipelago-Logic-Implementation-Guide.md)
- [Archipelago-Implementation-Todo.md](../../Docs/Archipelago/Planning/Archipelago-Implementation-Todo.md)

## Current Foundry Candidate

### Optional Promotions and General's Powers (October 26 Proposal)

`general_promotions: shuffled_optional` is a separate opt-in mode. The default
`earned` and the existing progression-classified `shuffled` mode are unchanged.
All promotion items in the optional mode are useful, never progression. Required
camp and mission rules cannot use these permissions, including access to units
that need them. Incomplete required routes still block seed generation.

Slot version remains 3. This mode requires logic model
`generalszh-foundry-optional-promotions-v1`, promotion policy
`{"schemaVersion":2,"mode":"shuffled_optional"}`, and current free-upgrade
policy version 3. Earlier readers must reject the new model/policy. Do not
change policy within an existing seed or reinterpret old receipts.

`contracts/optional_promotions_registry.json` records 78 selectable native
promotion families and 142 science levels across the nine supported generals.
Only selected generals contribute items. Existing ten unit-promotion IDs stay
unchanged; new family IDs are persistent, including reserved retired IDs.
Each received copy advances its family's exact native level, capped at its
native maximum. Runtime `grant_promotion` records retain the original AP
sequence and item ID and carry the exact permission key. Missing predecessor,
duplicate level, wrong ID/general, or non-increasing sequence is rejected.
Legitimate excess AP copies have no additional effect.

Grants cost no General's Points and grant no rank or XP. Unit unlocks,
buildings, technology, native cooldowns and mission-hidden/disabled sciences
remain separate. Entitlements persist while the current mission may prevent
their application. Reconciliation grants only missing sciences; it does not
cast powers or re-grant owned levels on receipt replay.

This is an offline implementation, not gameplay qualification or a complete
seed. The three-camp Tank fixture contains 22 roots plus Tank victory, with no
child-unit checks or added filler locations. Its placements, counters and
independent Hold/Win rules remain unqualified.

### Separate Promotions (Offline Implementation)

`general_promotions: earned` preserves native purchases and remains the default.
Its AP availability rules must still prove native rank, experience and competing
point costs; owning a unit never grants its promotion. The new opt-in `shuffled`
choice adds separate, per-general promotion items only for referenced verified
build paths of the seed's selected generals. It does not add XP, rank, General's
Points, buildings or the corresponding unit unlock.

Shuffled seeds retain slot-data version 3 but use the distinct logic model
`generalszh-foundry-promotions-v1`, with
`"promotionPolicy": {"schemaVersion": 1, "mode": "shuffled"}`. This is an
intentional reader compatibility gate: older Foundry readers must reject the
new model instead of silently keeping normal science purchases. Earned/legacy
v3 payloads keep `generalszh-foundry-v1`; an absent policy means earned only.
Changing policy for an existing seed/profile is refused, never silently migrated.

The bridge preserves AP item sequence numbers and sends a typed
`grant_promotion` receipt. Its existing `groupId` transport field carries a
registered permission key such as `infantry:SCIENCE_NukeLauncher`, not an unlock
group. Stable separate item IDs are reserved at `270100200..270100209`; all
previous item/check IDs stay unchanged. Python owns the registry in
`promotions.py`; `archipelago_generate_promotions.py` checks/generates matching
bridge/native tables.

Native version-5 saves add optional `promotionMode` and `receivedPromotions`
fields. Older saves default to earned with no permissions. Entitlement and
receipt cursor commit together before player state changes; entitlement remains
independent of the cursor so map/native-save reloads can restore a received
science without replaying the item. Only the matching local selected general in
an admitted single-player AP session is affected. Invalid, hidden, disabled or
non-grantable sciences are not forcibly enabled; ordinary enemies, retail play,
menus and replays retain their native behavior.

This is source/offline contract work, not live qualification or a solvable seed.
Independent mission rules, earned availability and upgraded-attacker evidence
remain held. See
[AP-Separate-Promotions-Implementation-2026-10-26.md](../../Docs/Archipelago/Planning/AP-Separate-Promotions-Implementation-2026-10-26.md)
for exact verification and remaining native-build limits.

The registered AP world now defaults to packaged Foundry content. Version 3 uses
`generalszh-foundry-v1`, the source hash and the exact compiled combat-profile
hash. Stable camp/root IDs come from the packaged registry, including reserved
retired IDs. One spawned root owns one check; passengers, Mob members and drones
do not create extra locations. Missing or blocked content never selects the old
catalog. `content_mode: development_fixture` explicitly selects version-2 test
content; the version-2 examples below remain historical fixtures.

Normal Foundry seed generation currently stops on incomplete content and missing
independent Hold/Win/promotion rules. Offline hook tests can export a candidate
payload (`candidateOnly: true`) to exercise both readers, but that is not a
solvable production seed. Boss admission still requires seven shuffled medals;
none of the medals establishes Boss victory. See the current pass in
[Foundry-Offline-Integration.md](../../Docs/Archipelago/Planning/Foundry-Offline-Integration.md).

---

## 1. Purpose

`Seed-Slot-Data.json` is immutable per seed/slot.

It exists to answer:

- which mission-victory locations exist for this seed
- which cluster-unit locations exist for this seed
- which future non-cluster location sections exist, even when empty/disabled
- which AP numeric IDs map to which runtime keys
- which cluster class and tier each selected cluster uses
- which mission-gate schema applies to each map
- which alpha economy-item effects the bridge should apply when AP sends those items

It does **not** replace progression-state sync.

It also does **not** carry shuffled item placement. The AP world item pool contains one progression medal for each main challenge general (`Air Force General Medal`, `Laser General Medal`, `Superweapons General Medal`, `Tank General Medal`, `Nuke General Medal`, `Stealth General Medal`, `Toxin General Medal`). Boss-map access requires all seven medals. `Mission Victory - Boss General` carries the locked final `Victory` item, not an eighth medal.

Boss victory is AP goal/event state, not a normal AP location check. Slot data may still expose `mission.boss.victory` and marker ID `270000007` so the runtime and bridge share one canonical key, but the live bridge must not send `270000007` as `LocationChecks`. When Boss victory is complete, the bridge sends Archipelago goal `StatusUpdate` instead.

Keep these separate:

- `Bridge-Inbound.json` / `Bridge-Outbound.json`: mutable session state
- `Seed-Slot-Data.json`: immutable seed contract

Reason:

- smaller per-frame bridge churn
- easier save/load stability
- easier duplicate-submission protection
- easier profile/session validation

---

## 2. Transport Model

### File location

Recommended profile-local path:

```text
UserData/
  Archipelago/
    Bridge-Inbound.json
    Bridge-Outbound.json
    Seed-Slot-Data.json
```

### Ownership

| Layer | Owns |
|------|------|
| AP world | selected locations, numeric IDs, seed-facing options, grouped item model, seven victory medal items, boss access/completion condition |
| Bridge sidecar | writes `Seed-Slot-Data.json`, writes inbound reference metadata, translates runtime keys to AP location IDs |
| Game runtime | consumes `Seed-Slot-Data.json`, spawns selected checks, tracks local completion by runtime key |

### Inbound reference metadata

`Bridge-Inbound.json` should reference, not inline, the seed payload:

```json
{
  "bridgeVersion": 1,
  "sessionVersion": 1,
  "seedId": "example-seed",
  "slotName": "Player 1",
  "sessionNonce": "run-001",
  "slotDataVersion": 2,
  "slotDataPath": "Seed-Slot-Data.json",
  "slotDataHash": "sha256:example",
  "sessionOptions": {
    "startingCashBonus": 0,
    "productionMultiplier": 1.0,
    "disableZoomLimit": false,
    "starterGenerals": []
  }
}
```

Rules:

- bridge writes slot-data atomically
- bridge writes inbound metadata only after slot-data file is complete
- `slotDataHash` is SHA-256 of the exact written `Seed-Slot-Data.json` bytes, not a recomputed semantic/canonical payload hash
- runtime reloads slot-data only when `sessionNonce` or `slotDataHash` changes
- bridge should refuse silent reseed of a live profile unless reset/rebind is explicit
- version remains `2` while future non-cluster sections are empty or read-only parsed; do not bump until runtime must reject older payloads or needs incompatible behavior
- production slot-data generation must reject non-empty `capturedBuildings` and `supplyPileThresholds` until runtime completion and persistence exist; test fixtures may still exercise translation plumbing

### Explicit Seed Starters

`Seed-Slot-Data.json` may contain `starterGenerals`, a non-empty array of distinct
runtime IDs `0..8` (the ArchipelagoState general enum, not enemy-map slots).
This is immutable seed input shared with AP access rules. It is not inferred from
local save state, nor selected or randomized by the bridge. Omission preserves
legacy aggregate plumbing fixtures only; an empty/invalid explicit array is rejected.

The bridge persists the binding as `seedStarterGenerals` and emits that marker in
inbound along with matching `startingGenerals`, `unlockedGenerals`, and
`sessionOptions.starterGenerals`. Reconnect cannot change/drop the binding. Native
admission verifies agreement and refuses pre-existing generals outside the selected
set before merging. A fresh profile with bridge data ready avoids accidentally
retaining the runtime's old Superweapons-only fallback.

The registered world resolves `starting_generals_usa/china/gla` during `generate_early`:
one general per faction, default `random`, drawn once with the per-world seeded RNG.
Explicit YAML choices are preserved. Programmatic `configure_starter_generals(ids)`
remains available before generation for explicit integration inputs. Rule installation
and export reject unresolved selections; only the existing testing payload helper
retains omission for aggregate fixtures. A selection unable to satisfy a required
cluster on one general's route fails before fill or export with a concrete diagnostic.
Rejected random results remain locked; no reroll or extra-general grant is permitted.

---

## 3. Top-Level JSON Shape

```json
{
  "version": 2,
  "logicModel": "generalszh-alpha-grouped-v1",
  "seedId": "example-seed",
  "slotName": "Player 1",
  "sessionNonce": "run-001",
  "unlockPreset": "default",
  "locationNamespaceBase": 270000000,
  "economyItemEffects": {
    "Progressive Starting Money": {
      "effectKey": "starting_cash_floor",
      "runtimeField": "startingCashBonus",
      "classificationPolicy": "useful_until_mission_logic_uses_it",
      "amountPerItem": 2000
    },
    "Progressive Production": {
      "effectKey": "production_speed_bonus",
      "runtimeField": "productionMultiplier",
      "classificationPolicy": "useful_until_mission_logic_uses_it",
      "multiplierStep": 0.25,
      "maxMultiplier": 4.0
    }
  },
  "maps": {
    "tank": {
      "mapSlot": 3,
      "missionVictory": {
        "runtimeKey": "mission.tank.victory",
        "apLocationId": 270000003
      },
      "missionGate": {
        "statusModel": "hold_win_v1",
        "hold": {
          "requirements": [],
          "startingMoneyFloor": "none",
          "productionFloor": "none"
        },
        "win": {
          "requirements": [],
          "startingMoneyFloor": "none",
          "productionFloor": "none"
        }
      },
      "capturedBuildings": [],
      "supplyPileThresholds": [],
      "clusters": [
        {
          "clusterKey": "c03",
          "tier": "medium",
          "clusterClass": "armor",
          "primaryRequirement": "anti_vehicle",
          "requiredWeaknesses": ["anti_vehicle"],
          "yellowRequirement": "siege_units",
          "requiredMissionGate": "hold",
          "center": {
            "x": 1042.0,
            "y": 2210.0,
            "radius": 180.0
          },
          "tierScaling": {
            "hpMult": 3.0,
            "dmgMult": 1.5,
            "veterancyRank": 2
          },
          "units": [
            {
              "unitKey": "u01",
              "runtimeKey": "cluster.tank.c03.u01",
              "apLocationId": 270040301,
              "defenderTemplate": "ChinaTankOverlord"
            },
            {
              "unitKey": "u02",
              "runtimeKey": "cluster.tank.c03.u02",
              "apLocationId": 270040302,
              "defenderTemplate": "ChinaTankOverlordGattlingCannon"
            }
          ]
        }
      ]
    }
  }
}
```

---

## 4. Required Fields

### Top level

| Field | Type | Meaning |
|------|------|---------|
| `version` | int | payload schema version; start with `2` for this contract |
| `logicModel` | string | logic contract name; lets bridge/runtime reject incompatible seeds |
| `seedId` | string | stable AP seed identifier |
| `slotName` | string | human-facing AP slot name |
| `sessionNonce` | string | bridge-run instance guard for profile/session binding |
| `unlockPreset` | string | `default` or `minimal` |
| `locationNamespaceBase` | int | reserved Generals location namespace base |
| `economyItemEffects` | object | bridge/runtime effect contract for active economy items; not mission Hold/Win logic |
| `maps` | object | per-map selected content keyed by canonical map key |

### Economy item effects

These values are alpha runtime effects only. They do not make economy items formal cluster counters, and they do not define final mission `Hold` / `Win` gates.

| Item | Field | Meaning |
|------|-------|---------|
| `Progressive Starting Money` | `amountPerItem` | permanent `startingCashBonus` added per received copy |
| `Progressive Production` | `multiplierStep` | production multiplier added per received copy |
| `Progressive Production` | `maxMultiplier` | final production multiplier cap |

Current AP classification policy for both progressive economy items is `useful_until_mission_logic_uses_it`. They should become progression only when authored mission gates actually require economy floors.

### Per map

| Field | Type | Meaning |
|------|------|---------|
| `mapSlot` | int | canonical slot index from guide |
| `missionVictory` | object | mission-victory runtime key and AP ID |
| `missionGate` | object | gate schema and, later, authored `Hold` / `Win` data |
| `clusters` | array | selected clusters for this map |
| `capturedBuildings` | array | selected captured-building checks; production-disabled until runtime support exists |
| `supplyPileThresholds` | array | selected one-shot supply-pile threshold checks; production-disabled until runtime persistence exists |

### Mission gate object

Use this structure now, even though exact per-general rows are deferred:

| Field | Type | Meaning |
|------|------|---------|
| `statusModel` | string | `hold_win_v1` |
| `hold.requirements` | array[string] | unit-type requirements; may be empty until authored |
| `hold.startingMoneyFloor` | string | `none` / `low` / `medium` / `high` |
| `hold.productionFloor` | string | `none` / `low` / `medium` / `high` |
| `win.requirements` | array[string] | unit-type requirements; may be empty until authored |
| `win.startingMoneyFloor` | string | `none` / `low` / `medium` / `high` |
| `win.productionFloor` | string | `none` / `low` / `medium` / `high` |

Rule:

- per-map gate objects may carry empty requirement arrays until the dedicated mission pass is finished
- schema must still be present so bridge/runtime/UI can stabilize around one shape

### Per cluster

| Field | Type | Meaning |
|------|------|---------|
| `clusterKey` | string | stable local cluster identifier like `c03` |
| `tier` | string | `easy`, `medium`, `hard` |
| `clusterClass` | string | `infantry_swarm`, `vehicle_pack`, `armor`, `fort`, `artillery` |
| `primaryRequirement` | string | cluster green requirement |
| `requiredWeaknesses` | array[string] | one or two explicit green requirements derived from the author-edited cluster rule |
| `yellowRequirement` | string or null | tracker-only yellow route |
| `requiredMissionGate` | string | `none` for easy, `hold` for medium, `win` for hard |
| `center` | object | cluster placement anchor |
| `tierScaling` | object | hp/dmg/veterancy defaults used by runtime |
| `units` | array | ordered per-unit AP locations |

### Per unit

| Field | Type | Meaning |
|------|------|---------|
| `unitKey` | string | stable unit key like `u01` |
| `runtimeKey` | string | game-local completion key |
| `apLocationId` | int | canonical AP numeric location ID |
| `defenderTemplate` | string | ThingTemplate name to spawn |

Optional future fields:

- `displayName`
- per-unit override scaling
- support-role hinting
- explicit placement override if runtime placement algorithm ever needs escaping

### Captured building location

Reserved, not enabled in alpha runtime yet.

| Field | Type | Meaning |
|------|------|---------|
| `buildingKey` | string | stable key like `b001` |
| `runtimeKey` | string | `capture.<map_key>.bXXX` |
| `apLocationId` | int | canonical AP numeric location ID |
| `label` | string | author-facing label for review/tracker text |
| `template` | string, optional | expected map object/template if known |
| `position` | object, optional | author/export coordinates if known |
| `sphere` | int, optional | intended progression sphere hint, not AP logic by itself |
| `authorStatus` | string, optional | review status such as `candidate` |

Do not select these into real slot data until game runtime can observe capture completion and persist it across replay.
Current runtime may parse this section read-only and count its runtime keys as selected, but no gameplay completion path exists yet.

### Supply pile threshold location

Reserved, not enabled in alpha runtime yet.

| Field | Type | Meaning |
|------|------|---------|
| `pileKey` | string | stable pile key like `p02` |
| `thresholdKey` | string | stable threshold key like `t03` |
| `runtimeKey` | string | `supply.<map_key>.pXX.tYY` |
| `apLocationId` | int | canonical AP numeric location ID |
| `label` | string | author-facing pile label |
| `startingAmount` | int, optional | authored pile start value if known |
| `amountCollected` | int, optional | absolute collected amount threshold |
| `fractionCollected` | number, optional | fraction threshold from `0` to `1` |
| `template` | string, optional | expected map object/template if known |
| `position` | object, optional | author/export coordinates if known |

Each threshold is one AP location. Runtime must persist depletion/check completion before this family can be enabled.
Current runtime may parse this section read-only and count its runtime keys as selected, but no gameplay completion path exists yet.

---

## 5. Runtime-Key and ID Rules

### Runtime keys

Mission:

```text
mission.<map_key>.victory
```

Cluster unit:

```text
cluster.<map_key>.cXX.uYY
```

Captured building:

```text
capture.<map_key>.bXXX
```

Supply pile threshold:

```text
supply.<map_key>.pXX.tYY
```

### Numeric IDs

Follow guide formulas exactly:

```text
mission victory id = 270000000 + map_slot
cluster unit id    = 270010000 + (map_slot * 10000) + (cluster_index * 100) + unit_index
captured building  = 270090000 + (map_slot * 500) + building_index
supply threshold   = 270095000 + (map_slot * 500) + (pile_index * 10) + threshold_index
```

Rules:

- IDs must be deterministic from seed selection
- runtime keys must be deterministic from selected cluster/unit keys
- bridge owns translation between numeric IDs and runtime keys
- runtime stores only runtime completion keys for cluster checks
- main challenge mission IDs are AP-checkable locations
- Boss mission victory ID is a runtime/AP goal marker only; it is not present in AP `LOCATION_NAME_TO_ID` and must not be submitted through `LocationChecks`

---

## 6. Placement and Scaling Rules

Best implementation split:

- slot-data carries cluster center, tier, scaling, ordered units
- runtime keeps placement algorithm
- runtime does **not** choose which clusters or units exist

Reason:

- payload stays compact
- runtime placement behavior remains in one code path
- seed selection remains deterministic
- save/load rebuild stays tied to runtime order and stable unit keys

Required runtime behavior:

- spawn units in listed order
- use cluster center plus stable local placement algorithm
- assign listed runtime key to each spawned object
- apply cluster-level tier scaling unless unit override exists later

---

## 7. Validation Rules

Reject payload if any of these fail:

- unknown `logicModel`
- duplicate `apLocationId`
- duplicate `runtimeKey`
- map key outside canonical set
- `mapSlot` mismatch for canonical map key
- cluster missing `primaryRequirement`
- cluster unit missing `defenderTemplate`
- cluster unit count zero
- future location-family runtime key / AP ID drift
- mission-victory runtime key mismatch
- payload hash mismatch with inbound metadata

Soft-warning only for now:

- empty `missionGate` requirement arrays
- selected future location-family checks should remain empty in production until runtime completion/persistence exists; tests may cover translation plumbing

Hard-fail later when per-general mission table is authored:

- missing mission-gate data for any enabled map

---

## 8. Bridge and Runtime Responsibilities

### Bridge sidecar

- receive slot data from AP world
- materialize `Seed-Slot-Data.json`
- write inbound reference metadata
- translate outbound runtime keys back to AP numeric location IDs
- dedupe submissions by `sessionNonce` and location ID

### Game runtime

- load slot-data once per `sessionNonce` / `slotDataHash`
- keep local mission and cluster completion state
- expose tracker queries against slot-data + progression state
- use `UnlockableChecksDemo.ini` only when no slot-data reference exists

---

## 9. Migration From Old Draft

Remove these old assumptions:

- generic `location_id` strings as server authority
- generic `slots_per_cluster`
- per-map `spawn_assignments` without AP numeric IDs
- slot-data as a vague future add-on separate from world contract

Keep only:

- tier scaling idea
- map-keyed organization
- clear split between mutable state sync and immutable seed content

---

## 10. Acceptance

Contract ready when:

- AP world can emit this shape from `fill_slot_data`
- bridge can materialize `Seed-Slot-Data.json`
- runtime can load it without recomputing seed choices
- one completed cluster unit can round-trip:
  - spawned object -> runtime key -> outbound -> bridge translation -> AP numeric location ID
- mission victory and cluster-unit IDs stay stable across reloads
# Free Upgrade Delivery (October 26, 2026)

The following version-1 policy describes the initial four-item implementation.
Current exports use the expanded policy described at the end of this section;
existing payloads are not migrated or reinterpreted.

New Foundry exports from the registered AP world carry
`upgradePolicy: {"schemaVersion": 1, "delivery": "free"}`. There is no current paid
research YAML mode. The internal policy is explicit so another acquisition rule
can be added later without reinterpreting old receipts.

The exact models are `generalszh-foundry-free-upgrades-v1` (earned promotions)
and `generalszh-foundry-free-upgrades-promotions-v1` (shuffled promotions).
Version remains 3. Legacy version-2/3 payloads without this policy retain their
identities and never receive free upgrade receipts implicitly. Older readers
must reject the new model, not run it as legacy permission-only content.

Four independently reserved AP items are initially connected: Autoloader
`270100300`, Countermeasures `270100301`, Battle Drones `270100302`, and Buggy Ammo
`270100303`. A `grant_upgrade` receipt retains the original AP sequence and carries
its exact native-registry key in `groupId`, plus the original `apItemId`. The
bridge validates item ID, seed delivery policy and applicable selected general.
It grants no building group, cash, completed checks, rank or science.

The native progress snapshot adds optional `upgradeMode` (`free` or compatibility
`legacy`) and `receivedUpgrades`. Legacy snapshots default to legacy/empty. In
free mode, entitlements and receipt cursor commit durably before actual native
completion. Reconciliation runs after player creation/save loading and covers
later compatible owned vehicles without caching recyclable ObjectIDs. Native
PLAYER completion is deduplicated; OBJECT completion respects native
applicability and existing conflicting drones. These four free items cannot be
purchased again through a native research queue in an admitted free AP profile.

Acquisition does not require a building used only for research, or research
money. The unit itself still requires its genuine unlock/build/technology/general
and separate promotion. In particular, Buggy Ammo does not unlock or require a
Black Market; building a Rocket Buggy still requires its normal Palace path.
No upgraded combat evidence is accepted merely because its grant is implemented.

## Expanded Free Catalog (October 26, 2026)

Current exports use `upgradePolicy: {"schemaVersion":2,"delivery":"free"}`.
Seed-data version remains 3. Models are `generalszh-foundry-free-upgrades-v2`
and `generalszh-foundry-free-upgrades-promotions-v2`; durable `upgradeMode` is
`free-v2`. Readers retain the old `free` four-item catalog but reject newly added
grant keys under that old policy. Existing seed sessions cannot switch catalogs.

The registry has 26 distinct items, IDs `270100300` through `270100325`, preserving
the original four IDs. All keep exact `grant_upgrade` identities, selected-general
checks and original AP sequence numbers. No building, vehicle, cash or promotion
is granted as a side effect of an upgrade receipt. Native OBJECT grants use
upgrade-specific exact targets; unfinished buildings wait until completed.
Native ability buttons are not mistaken for research purchase buttons.

See `Docs/Archipelago/Planning/AP-Free-Upgrade-Catalog-2026-10-26.md` for exact
item coverage, intrinsic native grants, eight held tokens and verification limits.
Upgraded combat evidence and independent earned promotion availability remain
unresolved; this policy is acquisition proof, not permission to invent a counter.

## Free Addon Choice Catalog (October 26, 2026)

Current exports use `upgradePolicy: {"schemaVersion":3,"delivery":"free"}` with
models `generalszh-foundry-free-upgrades-v3` and
`generalszh-foundry-free-upgrades-promotions-v3`; durable mode is `free-v3`.
Seed-data version remains 3. Old catalog policies remain distinct and cannot be
silently replaced within an existing seed session.

The four added item IDs are Scout Drones `270100326`, Overlord Bunker `270100327`,
Overlord Gattling Cannon `270100328`, and Overlord Propaganda Tower `270100329`.
Existing IDs are unchanged. China Radar and GLA Scan derive from the existing
`Upgrade_Radar` group receipt, AP item `270100005`; they add no duplicate receipt,
item, vehicle spawn or building grant. Native USA/GLA radar remains intrinsic.

Sole-owned compatible addons fit automatically. Multiple-owned compatible addons
use existing native buttons, instantly/free. Installed addons are never replaced.
Per-vehicle remembered choice is in Object save version 12, independent of AP
receipt/cursor storage; old Object saves default to no remembered choice. Native
applicability, current general, durable ownership and separate unit/science/build
requirements still apply. See `AP-Addon-Choice-2026-10-26.md` for exact source and
offline verification limits. No new counter evidence follows from free delivery.

## Shared Units and Custom Opening Cash (October 30, 2026)

These are opt-in permanent-reward options, not edits to existing seed settings.
Seed-data version stays 3. If either feature is present, the exact model is
`generalszh-foundry-shared-cash-v1`; the current free-upgrade catalog is required.
Older readers must reject this model. Existing policies retain their own models.

`unitUnlockPolicy` for `individual_shared` has exactly four fields:
`schemaVersion: 2`, `mode: individual_shared`, `catalogHash`, and
`id: individual-units-v2:individual_shared:<catalogHash>`.
The generated shared catalog contains 96 permissions covering 117 exact native
purchase entries. Its registry reserves IDs in `270120000..270129999`; exact
per-general IDs and retired attachment IDs are unchanged. Renaming/reordering
does not reassign shared IDs; changed membership reserves its former ID.

Source qualification compares native object fields and resolved command buttons,
intrinsic faction sciences and production starting rank. Only Side, purchase
price/time and prerequisite buildings are excluded from equivalence: these
remain native and route-specific. Unresolved inherited/layered definitions and
other differences remain separate. This is a purchase-permission catalog, not
an additional combat-evidence equivalence table. See `shared_units_audit.json`.

The receipt remains `unlock_unit`, with its original sequence, exact shared key
and matching AP item ID. It is valid only if a member belongs to a selected
general. Fielding a member still requires that actual general, its native build
tree, upgrades and separate promotion. Saved `receivedUnitItems` contains shared
keys under this policy. General-mode and shared-mode keys cannot be mixed.

Custom `startingMoneyPolicy` has exactly six fields: `schemaVersion: 2`, `step`,
`cap`, `initialCash` (integer 1000..10000), `rewardsEnabled` (boolean), and
`id: starting-money-v2:<step>:<cap>:<initialCash>:<0-or-1>`.
Existing step/cap bounds are unchanged. Native opening plus enabled rewards
retains the original four-field schema-1 policy. Native opening with rewards
disabled has no money policy. Custom cash with rewards disabled still carries
schema 2, initializes the base once, and rejects Starting Money receipts.

The game recognizes the source-reviewed local-player opening SET_MONEY action
for each of the eight challenge maps and three gameplay difficulties. It does
not rewrite ordinary GIVE_MONEY, AI cash, unrelated scripts or restored saves.
The saved wallet binds seed/slot/policy and the paid reward watermark; committed
new reward increments pay once without restoring spent money. Existing sessions
cannot replace either policy or reinterpret receipt history.

Opening-action delivery is not proof that a lower starting bank is safe. AP
preflight reports missing economic openings explicitly, independently of camp
counter evidence and Hold/Win. No qualified opening, combat result or mission
alternative was added by this connection. Candidate component exports are not
production-generation approval.
