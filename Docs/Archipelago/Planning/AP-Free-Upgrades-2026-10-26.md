# Free Upgrade Delivery

The four-entry implementation below is the preserved first slice. The current
26-entry connection, exact intrinsic/held accounting and compatibility version
are documented in `AP-Free-Upgrade-Catalog-2026-10-26.md`.

Current approved sequence, October 26, 2026. This supersedes the purchase-permission
recommendations in `AP-Research-Evidence-Gaps-2026-10-26.md`.

Receiving an upgrade grants its real native effect for free. It does not unlock a
research building, spend research money, grant a promotion, or prove a combat
counter. Buggy Ammo is separate from Vehicle Upgrades and all money buildings.
Buildings and upgrades always remain separate entitlements.

This bounded slice connects the four pending entries: Autoloader, Countermeasures,
Battle Drones and Buggy Ammo. It does not silently reinterpret old grouped-item
receipts or grant all unreviewed upgrade effects. Existing source/group data and
historical results remain unchanged. Other grouped upgrade effects remain an
explicit follow-up, not an assumed free grant.

Implementation order: protected source snapshot; four-item registry and AP
ownership rules; explicit versioned free-delivery seed/bridge/native contract;
durable receipt entitlements before real native grants; safe reconciliation after
player creation/load and for later vehicles; focused ownership/replay/lifecycle
checks and affected caller compilation. No game, UI, server, installation,
playtest write or combined executable rebuild.

Autoloader still applies only to Tank General's native compatible units.
Countermeasures use each eligible USA general's native PLAYER upgrade. Battle
Drones use native OBJECT upgrades on exact verified owned chassis. Buggy Ammo
uses the native GLA PLAYER upgrade. A unit still needs its own AP unlock, build
facilities, technology, applicable general and independent promotion. A research
producer or purchase price is not an extra requirement for these free items.

Native grants must be idempotent and retain received entitlements across reload.
Object grants must not overwrite a player's existing conflicting Scout/Hellfire
Drone choice. No saved ObjectID cache may apply a grant to a recycled/unrelated
object. No camp or ordinary enemy-general army is upgraded by these receipts.
The policy is internally explicit (`delivery: free`) for future extension; there
is no new current YAML/UI choice for paid research.

## Implemented Connection

The four independent stable items are `Autoloader` 270100300, `Countermeasures`
270100301, `Battle Drones` 270100302 and `Buggy Ammo` 270100303. No old ID moved.
The Foundry world includes an item only when a selected general has a verified
applicable unit in the actual catalog; unrelated synthetic catalogs do not get
unnecessary items or require extra locations. These items remain useful while
upgraded attacker proof is unqualified; they cannot establish a progression
counter merely by existing in the item table.

New real-world exports explicitly use version 3 with `upgradePolicy` version 1,
`delivery: free`. New model IDs distinguish free delivery from both legacy
Foundry and shuffled-promotion-only data. Existing saved bundles/receipts and
version-2 fixtures are not rewritten or silently opted in. Existing seed sessions
cannot switch delivery policy. There is no new user-facing setting.

The bridge issues `grant_upgrade` receipts with exact item ID, key and original
AP sequence, without unit/building groups or money effects. Native admission
validates the free policy and selected general before saving received upgrade
keys and the cursor together. A missing/failed save blocks actual effects.

After the admitted local player exists and map/save loading finishes, native
PLAYER upgrades complete through `Player::addUpgrade(...COMPLETE)` only when
not already complete. Native completion updates current units and future-unit
masks. It spends no money or points and runs no research queue. OBJECT upgrades
use `Object::giveUpgrade` on exact verified, live, owned chassis, after native
applicability/conflict checks. The loop rechecks current objects each frame;
there is no persistent ObjectID target cache. The native UI and production queue
both refuse purchases of these managed free upgrades in a free AP profile.
Ordinary enemies, legacy profiles and other generals retain native behavior.

The AP ownership helper keeps the unit's real item/build/tech/general/science
requirements. It removes only the upgrade's purchase-building/price requirements.
Thus Autoloader does not require a Propaganda Center solely for research; Buggy
Ammo does not require a Black Market or Alt. Money Buildings. A Rocket Buggy
still needs its genuine Palace path. Countermeasures can be received before an
Airfield exists, but a Comanche still cannot count as usable before it can be
built. The historical research-availability helper now uses these explicit free
rules for the four entries instead of reintroducing purchase gates.

## Verification

Receipts: `build/archipelago/ap-free-upgrades-20261026-a/`.

- Eleven new Python ownership/policy/pool tests pass across the focused receipts, including actual AP
  `CollectionState`, missing unit/building/technology, wrong general/effect,
  separate promotion, early Autoloader/Buggy Ammo, the Comanche's genuine
  Airfield requirement, no collateral buildings and no invented combat evidence.
  One initial test fixture omitted the required AP world object; that fixture
  was corrected and only its failed test rerun. The previous thirteen-check
  research suite was not repeated.
- Two affected existing item-ID/pool and registered-world/package tests pass.
  The registered world emits the new policy/model, retains its real ownership
  rules, keeps seven-medal admission separate from Boss victory, precollects
  nothing, still rejects unfinished mission rules, and preserves version-2
  fixture identity. Test expectations account for exactly four added IDs.
- Twenty-one network-free bridge checks pass with an isolated build (zero
  warnings/errors). Actual file session/reload/inbound behavior retains grants,
  original sequences and no collateral effects; wrong IDs/generals/policies,
  policy replacement and old-model fallback are refused.
- Twenty-seven native component checks pass on the actual production
  reconciliation methods and shared parser/policy code. They cover delayed
  player creation, save-before-effect, loading, idempotence, native mask loss
  after reload, future vehicles, conflicts, camp/dead/enemy/foreign objects,
  typed actual bridge receipts and malformed receipt/save negatives. Engine
  side-effect calls are stubs in this test: it is not rendered/native gameplay
  acceptance of weapons, armor, drone spawning or save-game load order.
- Exact native upgrade types and trigger modules were checked for all 22
  configured source witnesses (including the fifteen ordinary drone chassis).
  Native effects use the real upgrade token; Autoloader is not an artificial
  firing-speed multiplier.
- Four actual x86 callers compiled with fresh headers: `ArchipelagoState`,
  `ArchipelagoSlotData`, `ProductionUpdate`, and `ControlBarCommand`. The
  production queue has four existing signed/unsigned comparison warnings; the
  added grant/admission code compiled without errors. No combined game was linked.

## Retained Failures and Limits

The first component link found a missing SDK library search path (`uuid.lib`).
The existing compiled fixture object was retained and linked separately with
the correct private environment; successful object compilation was not repeated.
Both native compiler workers left an owned `vctip.exe` beyond the unchanged
cleanup deadline. The worker cleaned only its owned job and closed its handles,
but correctly reports **incomplete tool lifecycle**, including the second root
whose compiles succeeded. This is not described as a clean compiler-worker pass;
no unchanged compiler retry or cleanup-policy relaxation was attempted.

An isolation mistake in the first test-link command retained the old
`ap-promotions-20261026-a/native-c/promotions.pdb` target. Its observed write time
coincides with that attempt. Its original bytes were not pinned, so preservation
of that older debug-symbol file cannot be claimed. All subsequent link/debug
outputs target this new private directory. The exception is recorded separately
from protected source, combat records/settings, authored logic and playtest
preservation; the old PDB is not used as evidence for this build.

Legacy grouped upgrade effects are **not** all converted by this bounded slice.
Old mixed unlock-group data remains untouched rather than silently changing old
receipts. These four standalone grants do not make the entire upgrade catalog,
AP logic, bridge/mod or seed generation complete. Upgraded-attacker evidence,
remaining exact effects, unfinished mission/content rules and earned XP/point
availability stay held. Research price is no longer a gate for these free items.

The only drone policy not expanded here is replacing an existing conflicting
addon: current behavior preserves the player's already-installed Scout/Hellfire
Drone and gives Battle Drones to eligible bare vehicles. Changing or offering
replacement would need a separate explicit decision, not a silent rebalance.
No game, browser/UI, audio initialization, deployment, playtest replacement or
combat simulation occurred. Native effect/load-order acceptance still needs a
separately authorized combined-game check.
