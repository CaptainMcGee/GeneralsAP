# Free Addon Choice and Radar Delivery

October 26, 2026. This follows the read-only eight-token review and Matthew's
18:57 UTC approval of sole-owned automatic fitting, multiple-owned free selection
through existing buttons, and preservation of installed addons. This supersedes
the earlier pending-choice status, not its historical test receipts.

Implementation stayed in the dirty `codex/ap-framework-main-integration` worktree.
Before editing, current inputs and source copies were recorded under
`build/archipelago/ap-addon-choice-20261026-a/`. The authoring branch, combat
settings/data/results and playtest installation remain protected. No app/UI
expansion, new YAML mode, balance adjustment, game, AP server, deployment, broad
game rebuild or shared native-campaign reservation is part of this work.

## Actual Coverage

All **36 existing source tokens are now accounted for**:

- **30 standalone free items**, IDs `270100300` through `270100329`. The prior
  26 IDs are unchanged. The four new entries are Scout Drones `270100326`,
  Overlord Bunker `270100327`, Overlord Gattling Cannon `270100328`, and Overlord
  Propaganda Tower `270100329`.
- **Two delivered effects through the existing Upgrade Radar item**, ID
  `270100005`: China Radar on its exact Command Centers and GLA Radar Van Scan
  through the native PLAYER upgrade. The original single `unlock_group` receipt
  and its Radar Van unit permission remain unchanged. There is no extra item,
  sequence number, free van, Command Center or Black Market.
- **Four intrinsic-only tokens** remain natural: America Radar, GLA Radar,
  Toxin Shells and Stealth Rebel Camouflage. The appropriate Command Center,
  Radar Van or Rebel still has to exist. Anthrax Beta and Nationalism additionally
  retain their previously identified route-specific natural grants.

Thus 32 explicit effect paths plus four intrinsic-only tokens cover the catalog;
this is not 36 new AP items. No still-pending addon-selection decision remains.

Buildings, unit items, actual general, technology and separate native promotions
remain real requirements for fielding an upgraded unit. A research producer or
price is not an extra free-acquisition gate. Owned upgrades remain useful, not
invented progression proof: upgraded-attacker combat evidence is still rejected
until qualified exact-configuration trials and their rule identity are connected.

## Installed Addons and Free Choice

On an eligible bare vehicle, exactly one owned compatible addon fits automatically.
When several are owned, the vehicle's existing native buttons offer the choice.
The real native object upgrade completes immediately: no money withdrawal, research
building, timer or production queue. UI eligibility and the actual production
command both check ownership, exact chassis/general, native applicability,
science conditions, disabled/loading state and an already queued native addon.
The normal tooltip cost/time calculations return zero for admitted owned free
upgrades under the new policy; no replacement controls or new buttons were added.

Existing installed addons win over new receipts and replay. No removal/refresh
shortcut is used: native `removeUpgrade` resets execution but does not undo an
attachment, so it is not a valid retrofit mechanism. Enemy/camp/dead/foreign or
unfinished objects are excluded. Ordinary enemy armies and unmanaged Hellfire
Drone acquisition retain their native path.

- Scout/Battle Drone choice is remembered on the actual vehicle, not in an
  ObjectID cache. Native drone death clears its parent's upgrade bit, but does
  not erase this remembered choice. An owned Scout returns as a Scout after death
  or reload even if Battle Drones are also owned.
- An installed unmanaged Hellfire is preserved, never granted free. Seeing it
  clears any older remembered AP drone choice; after its loss, multiple owned AP
  options wait for a new choice instead of resurrecting a stale Scout selection.
- Nuke Overlords retain their genuine Bunker/Gattling/Tower alternatives. A bunker
  grant does not grant passengers or their unlocks, and creates no new camp variant.
- Tank Emperor only receives its native selectable Gattling addon. Its tower is
  innate; no Tower token, artificial healing/Subliminal bonus or bunker is added.

The two small per-object choice fields are appended to preserve existing field
offsets. Object save version 12 stores owner and choice. Older object saves read
with an empty remembered choice and recover an existing installation from native
flags. Ownership changes clear the previous owner's metadata. New saves require
the corresponding candidate code; no existing saves were opened or rewritten.

## Radar and Version Compatibility

USA Command Centers and GLA Radar Vans keep their normal native radar providers.
China Radar completes once on an owned eligible completed Command Center when
the existing Radar group is owned. GLA Scan is granted without a Black Market,
while actually using it still requires an available Radar Van. Its loaded native
special power has no separate RequiredScience; its normal 30-second reload and
manual targeting are unchanged. Provider death/capture/power handling stays in
native RadarUpgrade; the code does not add radar reference counts on every poll.

New exports retain seed-data version 3 and explicitly use
`upgradePolicy: {"schemaVersion":3,"delivery":"free"}`. Exact models are
`generalszh-foundry-free-upgrades-v3` and
`generalszh-foundry-free-upgrades-promotions-v3`; durable mode is `free-v3`.
The old four-item and 26-item policies remain separately readable and do not
silently acquire the new effects. Existing seed sessions cannot change policy.
Derived Radar effects cannot be forged as separate saved/received free items.

## Changed Files

- `free_upgrades.py`, its generated bridge/native tables, the generator and the
  seed policy carry four new items, two existing-group effects and exact targets.
- `APFreeUpgradePolicy.h`, `ArchipelagoProgress.h`, the slot/state code and bridge
  delivery validate the new catalog without changing older receipt identities.
- `ArchipelagoState.cpp` implements owned/free context, eligible choice, automatic
  fitting, safe replay/replacement and Radar reconciliation.
- `Object.h` / `Object.cpp` retain per-vehicle choice through save/load and clear
  it on owner changes. `ProductionUpdate.cpp` applies approved free commands
  before any payment/queue path. `ControlBarCommand.cpp` enables only those valid
  existing buttons; `Upgrade.cpp` reports their actual free/instant acquisition.
- New focused Python, bridge and native-method fixtures exercise this work.
  Existing historical assertions were adjusted for their version or the four
  added IDs, not rerun as a broad qualification campaign.

## Verification and Limits

Receipts and source locks: `build/archipelago/ap-addon-choice-20261026-a/`.

- Eight new Python tests plus two changed item-pool/registered-world checks pass.
  They cover exact IDs/targets/generals, independent facilities/science, old/new
  models, unchanged Radar mapping, Scout Armor applicability, no passenger/building
  grant and continued rejection of untested upgraded combat evidence. Actual AP
  directory/zip packaging is deterministic, without precollecting/truncating items.
- 23 new network-free bridge checks pass on five actual receipts: one unchanged
  Radar group receipt and four new addon receipts. Reload, exact IDs/sequences,
  selected generals, policy replacement and forged derived Radar grants are checked.
  Isolated managed build has zero warnings/errors.
- 45 native component assertions pass on extracted actual state/pricing methods,
  actual bridge output and the actual versioned Object save block. Engine side
  effects are stubs. These cover sole/multiple ownership, choosing, no retrofit,
  remembered replacement, native science/queue exclusions, ownership/loading/camp
  negatives, Radar and backward-compatible save reading.
- Subsequent code review tightened two edges: reject a mismatched native upgrade
  type; clear stale AP choice when an unmanaged Hellfire is installed. Only State
  and a new five-assertion edge fixture were recompiled/run for these changes.
  The successful 45-assertion executable and earlier receipts remain preserved;
  its unchanged cases were not rerun or relabeled as a fresh full final pass.
- Six affected x86 callers compile with fresh headers: State, SlotData,
  ProductionUpdate, ControlBarCommand, Object and Upgrade. Final State has its own
  newer edge-fix object; the other five source locks still match the first pass.
  ProductionUpdate retains four existing signed/unsigned warnings. The component
  fixture retains a float-to-Int warning in the existing build-time formula. No
  combined game was linked or installed.
- All current bounded worker receipts finish with owned handles closed and jobs
  empty. No global scheduling ownership was taken or another campaign touched.
  Cleanup rules were not weakened. Unlike earlier compiler receipts, these workers
  completed without forced telemetry cleanup.

The earlier `ap-promotions-20261026-a/native-c/promotions.pdb` preservation exception
remains historical and unproved for that original slice. This work uses only new
private output paths and does not claim to repair or reconstruct its old bytes.

## Exact Remaining Gate

This closes the reviewed source catalog and selection policy, not live game
acceptance or complete AP progression. A separately authorized isolated combined
candidate rebuild and foreground check must verify the existing native buttons,
real addon/child creation, drone death/reload, real save compatibility, Radar
provider lifetime and unchanged ordinary armies. There is no qualified headless
Generals runner, and no permission to perform that check in this source-only work.

Qualified upgraded matchup evidence, earned XP/point availability, independent
mission Hold/Win conditions and remaining real content/placements still block a
finished AP world. No money, promotion availability or combat results were assumed.
