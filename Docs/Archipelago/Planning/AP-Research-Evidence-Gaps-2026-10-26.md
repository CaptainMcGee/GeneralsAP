# Player Research and Combat Evidence

**Superseded acquisition decision:** Matthew subsequently chose free native
upgrade grants, separate Buggy Ammo, and separation of every upgrade from
building unlocks. See `AP-Free-Upgrades-2026-10-26.md`. The purchase-facility and
research-price recommendations below are preserved history, not current gates.
Saved combat proof is still required; free grants do not create that proof.

October 26, 2026. Offline continuation after the separate-promotion parser compile.
Worktree: `codex/ap-framework-main-integration`. The authoring worktree remains a
read-only source. No game, browser, compiler, server, installation or playtest write.

## Work Sequence

1. Preserve the current source and relevant input hashes in a new receipt folder.
2. Inventory saved configured attackers and the native research menu paths.
3. Check those paths against existing AP permissions; report missing mappings
   rather than adding new items or granting research through broad unit unlocks.
4. Close any path by which importing a content bundle could count upgraded or
   specially controlled attackers as tested base units.
5. Run only the new affected headless checks, then rehash protected inputs.

## Evidence Boundary

The exported records in the saved 61-file evidence index contain no populated
purchased attacker-research entries. This is an export inventory, not fresh
qualification of every manifest-bound case file. Its configured attackers are
six distinct full-scrap Marauder trials repeated
across raw/validated exports. Salvage is not research. These fights cannot establish
an unmodified Marauder counter, a research permission, or an attainable scrap state.
They also retain their original profile qualifications and exclusions.

Native menu availability, AP permission to use that menu, and usable combat
evidence are different facts. This pass must not turn one into another. Research
cost and a qualified upgraded configuration still need to be bound to actual
recorded cases before upgraded attacker evidence can be admitted. The existing
base-attacker evidence rule therefore stays in effect.

Separate promotions remain separate. `earned` remains the default; unproved XP,
rank or combined promotion-point availability remains blocked. Mission Hold/Win
and existing medal rules are not substitutes for research or promotions.

## Changes and Findings

The previous content reader validated defender loadouts but ignored attacker
research/salvage/special-order fields on imported counters. A preserved synthetic
reproduction accepted an upgraded counter and granted base-unit access even
after the bundle was rehashed. The content reader and actual camp rule now
reject these unsupported configurations, as the evidence compiler already did.
Rejected trials now state whether research, salvage or special orders are missing
their acquisition/evidence contract. Legacy base-counter output stays identical.

`scripts/archipelago_audit_research.py` is a repeatable, read-only menu/permission
inspection tool. It refuses to replace previous output. It uses the existing lab
INI readers and explicit source/runtime paths; it does not launch the executable,
call any installer, update source data or grant research. Its report retains
native costs, exact general/producer/button identities, prerequisite expressions,
source references and hashes. `foundry_research.research_available` evaluates
those diagnostic paths against a real ownership callback, the same general's
unit/build requirements and separate science ownership. It is not an active
counter entitlement or proof of an upgrade's effect on a particular unit.

The audit is deliberately limited to the eleven existing supported loadout
upgrade names. It reads the lab loader's INIZH/loose source layers, not a fresh
retail PatchINI/load-order qualification. Later `CommandSetUpgrade` menus are
not mistaken for the object's initial research menu. Cinematic/script-only paths
can appear in the inspection report but do not establish ordinary buildability.

Concrete gaps in the current AP branch:

- `Tank_Upgrade_ChinaTankAutoLoader`: native Tank Propaganda Center command
  exists, but this exact upgrade has no AP unlock-group entry.
- `Upgrade_AmericaCountermeasures`: native Airfield commands exist, but this
  exact upgrade has no AP unlock-group entry.
- `Upgrade_AmericaBattleDrone`: its `Shared_Drones` permission has no supported
  AP delivery binding. An object addon also needs its exact owned chassis.
- `Upgrade_GLABuggyAmmo`: the upgrade permission exists, but its Black Market
  requires `Shared_AltMoneyBuildings`, which has no supported delivery binding.
- Black Napalm and legal Overlord attachments have observed supported paths.
  Scorpion Rockets do too for the generals listed in the report.
- Arm the Mob is already in `Shared_StrategyBuildings`; do not create an extra
  item merely because the first inventory looked at Vehicle Upgrades alone.
- Anthrax Beta is also in `Shared_StrategyBuildings`, but its observed research
  menus are Base GLA/Stealth, not Toxin/Demolition. Toxin Shells' observed menu is
  Base GLA only. Do not borrow those menus for other generals or infer their
  automatically granted/native alternatives without exact configuration proof.

No new AP item, group membership, native upgrade effect or bridge receipt was
invented. Purchased attacker research remains held: there is no qualified saved
configuration to connect yet. Salvage remains separately held, not reclassified
as purchasable research. This pass does not complete upgraded-attacker AP logic.

## Verification

Receipts: `build/archipelago/ap-research-20261026-a/`.

- Thirteen focused synthetic tests pass, no skips. Actual camp access, imported
  bundle rejection, unchanged legacy base behavior, same-general ownership,
  unit/building/technology/permission/science requirements, object addons,
  unsupported prerequisites, disabled menus and nested future menus are asserted.
- The old import bypass is reproduced from backed-up dirty source, without
  rewriting the current source. Base bundle/report equality is also checked
  against that original implementation.
- Initial menu-audit output conservatively omitted paths because it counted
  nested future menu fields. That output remains preserved. The corrected audit
  uses only default menu fields. One inefficient inspection exceeded its finite
  deadline; its owned job was closed and its failure retained. Parsing each
  object once corrected the cost; the final audit completed in under three seconds.
- Earlier 42/29/35-check suites and the successful final parser compile were not
  repeated. No native source, bridge source, combat setting, authored data,
  historical evidence, private case or playtest file was changed.

The next gate is exact attacker-configuration acquisition and budget provenance,
plus supported AP delivery for the named missing permissions. Existing source
menu observations are not enough to accept a combat counter. Earned-promotion
XP/rank/point availability, mission rules, remaining content and combined-game
qualification stay outstanding.

## Follow-Up: Ownership Policy Needs a Decision

October 26, 2026. Narrow inspection of only the four named prerequisite gaps.
Receipts: `build/archipelago/ap-research-decisions-20261026-a/`.

An additional native-source issue prevents treating a group/receipt mapping as
a complete fix. `ControlBarCommand.cpp:isArchipelagoDefaultLockedCommand`
currently checks AP ownership for capture research and upgrades issued at
Barracks. Its ordinary vehicle/aircraft research path returns false (not AP
locked). The surrounding template lock uses `getThingTemplate()`, whereas the
four inspected upgrade commands name `Upgrade`, not an `Object` template.
Their normal research cases check affordability, already-completed/queued
research and native science requirements, not the missing AP group entitlement.

Therefore the earlier report's `deliverySupported` means the expression can be
satisfied through the existing supported AP item table. It does **not** prove
that the game enforces that expression at research purchase time. No upgraded
counter was admitted by that report; its use stays diagnostic only.

There is no explicit source rule selecting the missing Autoloader or
Countermeasures permission, nor a stable AP item/bridge binding for Drone
Upgrades, Aircraft Upgrades or Alt. Money Buildings. Historical alpha documents
also call drones/upgrades non-logic helpers and Alt. Money Buildings never
required. The newer tested-counter direction does not justify silently changing
those permissions or making optional economy buildings mandatory.

### Exact Choices for Matthew

Recommended choices, **not implemented**:

1. Require the matching AP upgrade permission before native research can be
   bought, in addition to its normal producer, technology, money and separate
   promotion requirements. Receiving an AP item would enable the purchase, not
   complete research for free. Apply this only to the admitted local AP player;
   enforce purchase eligibility, not just button appearance. Alternative: leave
   ordinary non-Barracks research native/ungated and model it that way explicitly.
2. Put Tank General's exact `Tank_Upgrade_ChinaTankAutoLoader` under the existing
   **Vehicle Upgrades** permission. Its native purchase remains at the Tank
   Propaganda Center, with the Tank War Factory prerequisite. Other generals
   must not borrow that research menu. Alternative: explicitly leave it ungated.
3. Put `Upgrade_AmericaCountermeasures` under the existing **Aircraft Upgrades**
   group and give that group a stable AP item/bridge binding. Keep each USA
   general's own Airfield/Supply Center path. Alternative: explicitly leave it
   native/ungated; do not silently fold it into Vehicle Upgrades.
4. Give existing **Drone Upgrades** its own stable AP item/bridge binding rather
   than making drones free or merging them with tanks. A Battle Drone still
   requires its exact owned/buildable USA chassis and per-object native purchase.
   Counting it in progression needs separate qualified upgraded-unit evidence;
   existing base-unit results do not change.
5. Give existing **Alt. Money Buildings** its own AP delivery binding, retaining
   its full existing contents and normal native income. Buggy Ammo then needs
   **Vehicle Upgrades**, that building permission, and the same GLA general's
   Black Market/Palace/Arms Dealer chain. This also enables the group's USA and
   China money buildings, so it is a real progression/economy choice. Alternative:
   keep the group outside progression and keep Buggy-Ammo-dependent counters
   blocked. Do not pretend Vehicle Upgrades grants a Black Market.

If these permissions later become required by accepted counters, the required
items must be progression items, not useful/filler substitutes. No such item-pool
or classification change is made before the choices and evidence are settled.

Four narrow source-contract checks passed: current research-command lock shape,
the exact four native upgrade menus, existing group membership, and absent AP
delivery bindings. This is source inspection, not compiled/native gameplay
acceptance. The previous thirteen-test suite, parser compile and broad suites
were not repeated. Implementation stops here rather than inventing permissions.
Promotions remain separate, earned XP/point gates stay unresolved, and no
settings, authored logic, combat results or playtest files are changed.
