# Upgrade Pool and Camp Count Audit

November 9, 2026. Integration checkout `19f6`; authoring checkout `46e5` preserved.
No game, GUI, server, simulation or seed generation. No camp-count decision.

## Decisions Applied

- Building Repairs is excluded at both new-pool entry points, even when an old
  policy has `repairs_enabled=true`. The policy, ID 270100400, native effect and
  old receipt readers remain unchanged. No existing seed/package was rewritten.
- The historical 31-check preset still describes its original two Repairs.
  New construction refuses that retired preset and reports 29 meaningful items
  for 31 checks. It does not choose two replacements or change the played room.
- Six to nine camps per mission is the working range, NOT three. Exact counts,
  density, tier mix and unit grouping still require Matthew's decision.
- No new upgrade effects, item IDs or grouping mode were silently implemented.

## What Was Audited

The console audit follows all nine generals' normal Command Centers, builders,
construction menus, unit producers and alternate command sets through the pinned
retail INIZH/PatchINI archives and the existing private loose overrides. Each
purchase retains its exact producer, button, general and definition hash. Missing
menus, buttons, objects and upgrade definitions are reported, not skipped.

Result: **68 native purchase labels**, with no unresolved menu/definition links.
Seven are fake-building conversion/Worker-menu operations, not research rewards.
Two are already delivered by Upgrade Radar. Four label pairs share an upgrade
family while preserving their different native effects: Control Rods, Helix
Bunker, Nationalism/Fanaticism, and Satellite Hack levels I/II.

This leaves **55 meaningful upgrade/addon families, 56 item copies** across all
nine generals. Satellite Hack contributes two progressive copies. **30 families
are currently implemented**, leaving 25 candidate families, plus variant-effect
coverage work. This is a purchase/effect catalog audit, NOT proof that all 55 can
already be delivered by AP. Promotions and General's Powers are counted separately.

### Complete Upgrade/AddOn Inventory

`Existing` means present in the AP upgrade catalog, not available to every general.
`Candidate` means native purchase identified but AP delivery remains unfinished.
Capture Building appears once in the shared section, not once per faction.

| USA | Status | USA | Status |
|---|---|---|---|
| Advanced Training | Existing | Composite Armor | Existing |
| Flashbangs | Existing | TOW Missiles | Existing |
| Countermeasures | Existing | Battle Drones | Existing |
| Scout Drones | Existing | Drone Armor | Existing |
| Laser Missiles | Existing | Rocket Pods | Existing |
| Advanced Control Rods | Candidate | Bunker Busters | Candidate |
| Chemical Suits | Candidate | Hellfire Drones | Candidate |
| MOAB | Candidate | Sentry Drone Gun | Candidate |
| Supply Lines | Candidate | Stealth Comanche | Candidate |

| China | Status | China | Status |
|---|---|---|---|
| Autoloader | Existing | Aircraft Armor | Existing |
| Black Napalm | Existing | Chain Guns | Existing |
| Nuclear Tanks | Existing | Uranium Shells | Existing |
| Subliminal Messaging | Existing | Nationalism / Infantry Fanaticism | Existing family; Infantry effect missing |
| Land Mines | Existing | Overlord Bunker | Existing |
| Overlord Gattling Cannon | Existing | Overlord Propaganda Tower | Existing |
| EMP Mines | Candidate | Helix Battle Bunker | Candidate |
| Helix Gattling Cannon | Candidate | Helix Propaganda Tower | Candidate |
| Isotope Stability | Candidate | Neutron Shells | Candidate |
| Progressive Satellite Hack (2) | Candidate | Tactical Nuclear MiG | Candidate |
| Helix Napalm Bomb | Candidate | Helix Nuclear Bomb | Candidate |

| GLA | Status | GLA | Status |
|---|---|---|---|
| AP Bullets | Existing | AP Rockets | Existing |
| Anthrax Beta | Existing | Arm the Mob | Existing |
| Junk Repair | Existing | Scorpion Rockets | Existing |
| Buggy Ammo | Existing | Anthrax Gamma | Candidate |
| Camo Netting | Candidate | Fortified Structures | Candidate |
| Worker Shoes | Candidate | Demolition upgrade | Candidate |
| Bomb Truck Biological Payload | Candidate | Bomb Truck High Explosive Payload | Candidate |

Shared: **Capture Building (Existing)**. Radar is an existing group effect,
not another two research items. Innate Toxin Shells/Anthrax traits, automatic
starting rank, combat salvage, unit weapon modes and native menu operations do
not become extra purchases simply to increase the pool.

### Delivery Work Exposed by the Audit

- Native-menu applicability and saved-source applicability differ. In the current
  Air Force/Tank/Toxin selection, Aircraft Armor and Subliminal Messaging appear
  in native purchase menus but are excluded by the saved-source target filter.
  Investigate actual target coverage before crediting them as delivered rewards.
- Infantry Fanaticism needs its own effect dispatch while retaining that general's
  intrinsic Nationalism. Toxin Gamma must retain intrinsic Beta. Superweapon
  Control Rods and Infantry Helix Bunker also retain exact native variants.
- Drone and Helix attachments are choices, not permission to install mutually
  exclusive attachments together. EMP Mines retains its ordinary mines stage.
  Satellite Hack must grant ordered distinct levels, not level I twice.
- MOAB does not grant Fuel Air Bomb or cast it; native power permission and
  cooldown remain separate. Supply Lines and Worker Shoes must not double-apply
  an AP income effect. Their owned effects matter to mission readiness.
- Bomb Truck, Demolition and Helix-bomb research remain meaningful mission-item
  candidates despite combat-lab exclusions. They do not acquire counter evidence
  or required access status through this audit.
- New delivery needs versioned catalog/policy support, stable IDs and actual
  Python/bridge/native tests. The present catalog must not accept unknown labels.

## What Grouped Units Actually Means

There are **nine shared unit-category unlocks**, not 39 grouped-unit items:
Rocket Infantry; Tanks; Machine Gun Vehicles; Artillery; Infantry Vehicles;
Miscellaneous Infantry; Miscellaneous Vehicles; Helicopters; Planes.

Six additional shared building/radar permissions are separate: War Factories /
Arms Dealers, Strategy Buildings, Base Defenses, Airfields, Radar, Vehicle Upgrades.
The seven medals bring the current grouped core to 22 items.

For Air Force/Tank/Toxin, splitting ONLY those nine unit categories by general
would create **7 + 8 + 7 = 22 category items**, instead of nine. The six
infrastructure/radar permissions would remain shared: a 35-item core, not 22.
This is a proposal for approval, not an implemented fourth item mode. Existing
individual modes instead contain 39 unit items for those three selected generals.
No change to either mode has been made.

| General | Individual unit items | Unit categories if split | Existing applicable upgrades | Audited upgrade-copy ceiling | Optional promotion/power copies |
|---|---:|---:|---:|---:|---:|
| Air Force | 12 | 7 | 10 | 18 | 17 |
| Laser | 12 | 7 | 10 | 18 | 15 |
| Superweapon | 12 | 7 | 9 | 17 | 17 |
| Tank | 12 | 8 | 9 | 18 | 17 |
| Infantry | 11 | 7 | 5 | 13 | 18 |
| Nuke | 14 | 9 | 10 | 20 | 17 |
| Toxin | 15 | 7 | 7 | 11 | 14 |
| Demolition | 15 | 7 | 7 | 11 | 14 |
| Stealth | 14 | 6 | 7 | 12 | 13 |

These are catalog counts, not every unit the general can spawn: the normal
starting kit is not turned into more AP items. Common upgrade families shared
between selected generals count once in a shared pool, so columns cannot simply
be added to produce a shared-seed total. Optional promotions remain useful-only.

## Checks Versus Items: Math, Not Generation

Assumptions: eight missions including Boss, eight spawned roots per camp, seven
randomized mission-victory checks, and Boss's non-randomized final Victory event.
One Mob or transport is one root; children never inflate the location count.

`checks = 8 missions * camps per mission * 8 roots + 7`

| Camps per mission | Camps total | Randomized checks | Shortfall with current grouped 116 | Shortfall even with audited grouped ceiling 137 | Shortfall even with individual ceiling 167 |
|---|---:|---:|---:|---:|---:|
| 6 | 48 | 391 | 275 | 254 | 224 |
| 7 | 56 | 455 | 339 | 318 | 288 |
| 8 | 64 | 519 | 403 | 382 | 352 |
| 9 | 72 | 583 | 467 | 446 | 416 |

The current full Air Force/Tank/Toxin pool, without Repairs/traps, is:
**22 grouped core + 24 upgrades + 48 optional promotion copies + 22 permanent
buff copies = 116**. Individual modes use 52 core items instead, total **146**.
This is NOT the played seed's intentionally restricted 31-item subset.

Completing every audited applicable native purchase would give an estimated
ceiling of **137 grouped / 167 individual items**. Splitting unit categories per
general gives a proposed ceiling of **150**, pending permission and delivery work.
The ceilings include native-menu candidates still requiring target verification;
they must not be advertised as finished pools.

All 27 one-USA/one-China/one-GLA combinations were counted offline. Existing
grouped pools span 109-117 items; individual pools 137-149. Audited ceilings span
130-139 grouped and 158-171 individual. The general-specific math introduces no
negative counts, duplicate selected individual identities or camp/root ID
collisions. Six to nine camps fit the existing 100-camp/99-root identity slots.

**Generation is NOT ready for this scope.** Exact item/check equality still fails
by hundreds; current generation correctly refuses it. The authoring preset also
supports only its historical three-camp layout. The current planner accepts one
general per faction; enabling all nine in one seed or splitting grouped items is
additional work, not something these totals silently enable.

Do not solve this by inventing research, duplicating capped buffs or medals,
raising caps, precollecting access, or changing one-check-per-root. Settle the
desired grouping and a meaningful extra-reward/check policy before fixing camp
density. No camp count, reward replacements or new item-mode decision was made.

## Reproduction and Preservation

Run the existing local Python with `PYTHONDONTWRITEBYTECODE=1` and
`PYTHONPATH=scripts/tests;scripts;build/archipelago/archipelago-worktree`:

```powershell
build/archipelago/ap-smoke-venv/Scripts/python.exe scripts/archipelago_audit_reward_catalog.py --game-root build/archipelago/medium-placement-tank-check-20261108-a/Runtime/Game --bundle build/archipelago/medium-placement-tank-check-20261108-a/candidate/content.json --out <new-report.json>
build/archipelago/ap-smoke-venv/Scripts/python.exe -m unittest test_reward_catalog_audit test_permanent_rewards test_reward_pool_access test_ap_free_upgrade_catalog test_ap_free_upgrades test_mission_readiness_v2 -q
```

Fresh receipts, exact before-bytes, baseline and audit revisions are under
`build/archipelago/reward-catalog-audit-20261109-a`. The audit only reads retail
assets and saved content. Existing seeds, authored exports, combat settings,
registries, results, authoring checkout and playtest were not edited.

Verification: **71 focused tests passed**. Full-checkout comparison before the
documentation update found only the five intended pool/test edits; a completion
rehash of 556 protected data/Foundry source files found zero changes. No native
rebuild, installation, generation or gameplay qualification was attempted.
