# Mission Requirements Proposal

October 23, 2026. **Draft for Matthew, not enabled seed rules.** No game or combat
tests were run for this proposal. Saved camp requirements, combat settings and
results remain unchanged. The companion JSON is deliberately a proposal, not a
Foundry import. Online walkthroughs describe retail play; they do not validate
this mod's modified camps or every playable general.

## The Short Version

- **Easy camps:** the player needs the right available units. No Hold/Win gate.
- **Hold:** the player can keep a base working against that mission's attacks.
- **Win:** the player can also get through the defenses and finish the mission.
- **Medium camps:** their own tested counters **and** that mission's Hold rule.
- **Hard camps:** their own tested counters **and** that mission's Win rule.
- **Boss:** all seven shuffled medals open the mission. They do not beat it.
  The Boss still has separate Hold, Win and camp requirements. Natural Boss
  victory completes the game. A medal received from another world is not proof
  the corresponding mission has been beaten.

All requirements for a mission/camp must work on one usable general. A USA unit
cannot fill a missing China answer unless that particular playable route can
actually build it. Each alternative must include its buildings, technology,
research, power needs and any separate General's Promotion. A broad unit unlock
is permission to use its legal units, not proof those units win every fight.

## Proposed Mission Table

These are proposed jobs for the army, **not new weakness tags or abstract AP
items**. Each needs concrete, legal unit/building alternatives before activation.
Siege, detection and special powers stay here, outside camp weaknesses. Win
includes Hold on the same general, not Hold with one faction plus an attack with
another. Do not require a specific tactic just because one guide uses it.

| Enemy general | Hold: keep the base alive | Win: also finish the mission |
| --- | --- | --- |
| Air Force | Sustained anti-air that deals with missile interception; detect attacking stealth aircraft; stop infantry drops. | Destroy airfields and ground defenses using a legal ground, air or superweapon route. Maintain anti-air while attacking. |
| Laser | Stop Laser Tanks and Humvees without assuming slow unsupported infantry can handle every wave; keep a working economy under strikes. | Break laser defenses or disable their power, then destroy the base. Laser/Tank player routes need alternatives to unavailable artillery. |
| Superweapons | Handle Comanches and infantry drops while replacing losses from Alpha Auroras and Particle Cannon strikes. A static anti-air turret alone is not a complete survival plan. | Reach or destroy the protected island objectives through an actual ranged/air/transport/power route. The GLA Ambush exception remains mission-specific. |
| Tank | Stop repeated armor attacks, including Emperors, and handle the aircraft/infantry that support them. | Break the defended factory/base approaches while keeping anti-air and an armor answer available. Do not assume destroying supplies stops scripted reinforcement funding. |
| Nuke | Stop armor and aircraft, and reach hostile artillery without losing the whole defensive line. | Survive or interrupt nuclear strikes, then remove the fortified base with a legal assault or long-range route. |
| Stealth | Detect nearby threats, stop Rocket Buggy raids and handle Sneak Attacks inside the base. | Find and destroy dispersed hidden buildings; cross defended approaches or use a supported long-range alternative. Blind firing/remembering every building is not the default logic route. |
| Toxin | Fight toxin infantry without relying on exposed rifle infantry; stop vehicles and artillery; maintain a rebuildable base. | Clear toxin defenses and garrisons; deal with the SCUD Storm and rebuilding. Do not copy the lab's camp protection values onto the ordinary enemy army. |
| Boss | Handle mixed ground/air pressure, hidden threats and strikes while holding the starting area. | Seven medals **plus** a supported way through the mixed defenses and superweapon pressure; then the real Boss victory event. Exact Boss variants still need source verification. |

Do not make every listed threat a mandatory separate item. One legal unit may
cover multiple jobs; alternative tactics should be OR choices. Buildings may be
valid mission defenses even though they are not mobile camp counters. Aircraft,
support units and powers excluded from the combat matrix can still be mission
alternatives, but require their own evidence, not single-unit camp scores.

### Recommended Money And Production Starting Point

I recommend **small, shared floors first**, not a separate economy simulator for
every matchup. These numbers are proposals, not measured mission thresholds:

| Stage | Effective starting-cash floor | Production speed | Funding for replacements |
| --- | ---: | ---: | --- |
| Hold, seven main missions | 6,000 | 1.25x | A verified safe supply route; no free income assumed. |
| Win, seven main missions | 10,000 | 1.50x | Renewable income **or** verified sufficient accessible map supplies. |
| Boss Hold | 10,000 | 1.50x | Sustainable supplies/income while defending. |
| Boss Win | 12,000 | 2.00x | A verified ongoing source for replacements and rebuilding. |

The floor is a check on `max(native mission starting cash, AP cash floor)`, not
cash added on top and not the player's current bank balance. A 10,000-credit
native start already meets the first two cash floors. Initial script gifts,
starting builders/buildings and later script deductions still need checking per
map; do not assume a skirmish cash setting proves a challenge start.

At the current 2,000-per-item cash setting, the suggested floors need 3/5/6 copies
only where native cash does not already meet them. At the current +25%-per-item
production setting, 1.25/1.50/2.00x need 1/2/4 copies. Different future YAML steps
must calculate the effective value, not hardcode these item counts.

**The active pool currently supplies just one Starting Money and one Production
item.** These draft floors therefore cannot simply be switched on. Required buff
copies must be present in the pool and classified as progression before access
rules use them. Do not precollect them to make generation pass. The older 6-copy
money/production targets remain planning, not guaranteed inventory.

Supply Drop Zones, Black Markets and Hackers need their own unlocks, technology,
cash and safety. An Internet Center without Hackers is not income. Capturable oil
requires Capture Building and an actual accessible map object. Supply Cache has
no verified seeded cash-delivery path yet and cannot fund a required attack.
Money/production never replace a missing camp counter. Lab budgets remain
3,000 / 10,000 / 30,000: they are reference army costs, not mission cash floors.

## Playable-General Differences

| Player general | Candidate mission routes and restrictions |
| --- | --- |
| Air Force | Missile Defenders, Humvees, Avengers and air units; Tomahawks where legal. No invented Crusader/Paladin access. Airfield availability and aircraft research matter. |
| Laser | Laser Tanks, Humvees and Avengers; legal aircraft/superweapons as alternatives for fortified targets. No Tomahawk route. Extra Laser Tank/turret power is a real construction need, not the lab's forced power. |
| Superweapons | Missile Defenders/Humvees, EMP Patriots, Comanches and Tomahawks; no Crusaders/Paladins. A cheaper Particle Cannon does not grant its building or technology. |
| Tank | Battlemasters, Gattling Tanks and Emperors; air/superweapon alternatives where artillery is unavailable. Preserve starting-rank differences and the native Emperor upgrades. |
| Infantry | Mini Gunners, Tank Hunters, Assault Troop Crawlers and Attack Outposts; legal artillery/Helix routes. No ordinary Battlemaster/Gattling/Overlord substitute. Transport passengers stay part of the purchased vehicle. |
| Nuke | Nuclear Battlemasters/Overlords, Gattling Tanks, legal artillery and air. Native nuclear upgrades do not prove every optional research upgrade is owned. |
| Toxin | Distinct Toxin Rebels and stronger Toxin RPGs; Scorpions, Quads, Buggies and legal promoted units. Gamma is not Beta and neither may be assumed merely from the unit item. |
| Demolition | Ordinary Rebels/RPGs where equivalent, but retain distinct explosive vehicles/SCUD configurations. Do not assume purchased Demolitions or a chosen Rebel Ambush rank. |
| Stealth | Quads, Buggies, infantry and legal mission support. No Scorpion/Marauder path. Detection/camouflage cannot be used as a substitute for the missing unit. |

These are candidate alternatives, not yet per-route victory proofs. In
particular, normal challenge scripts skip some same-general matchups. Verify
victory/loss scripts for every AP-enabled general/map pairing before enabling
that route. Another selected faction may provide the valid route; do not assume
the player can change factions inside a running mission.

### GLA Against Superweapons

Keep the previously requested **GLA Ambush** requirement on the proposed GLA Win
route. It is not detection, a camp weakness, or something supplied by an unrelated
USA/China item. Verify its exact native science/rank and seeded delivery. Native
mission mobility options and alternative strategies should be checked before
declaring it the only possible route. A walkthrough's exploit that makes the AI
sell a building is not the default proof. Until the power path is implemented,
that proposed route remains blocked rather than treating the exception as owned.

## Item And Starting-Restriction Coverage

The offline follow-up adds AP/bridge bindings for seven **existing** native
groups, reserving IDs 270100012..270100018. Old item/medal IDs and the development
fixture pool stay unchanged. Foundry adds a group to its item pool only when
verified native unit paths reference it. A group is not a researched upgrade.

| Family | Treatment in this proposal |
| --- | --- |
| All unit unlock categories | Only the actual selected general's buildable variants; individual/general-specific future modes must resolve to those same units, not pool all factions. |
| Barracks, Command Centers, supply buildings, power | Current native starting availability is explicit. A future YAML that removes it must supply its own valid start and producer chain. |
| War Factories/Arms Dealers, Airfields, Strategy/Propaganda buildings | Require the real producer/technology path. China Propaganda Center is currently in Base Defenses, not Strategy Buildings. |
| Base Defenses, miscellaneous buildings | Can support Hold/Win where legal; never mobile camp answers by themselves. Do not count beta/helper entries as player purchase choices. |
| Weapons, infantry, vehicle, aircraft, drone upgrades and mines | Exact legal research and AP unlock required when a proposed route relies on them. Vehicle Upgrades now has a delivery binding; other missing groups/research paths remain pending. Addon/salvage evidence cannot prove base-unit capability. |
| Capture Building, alternate-money buildings, Hackers, pre-captured buildings | Only actual income opportunities, with dependencies. No guaranteed oil/secondary economy on every map. Pre-capture effects are still future work. |
| Radar, scans and detection | Mission-only alternatives. Radar UI alone does not prove a detector can travel with the army. |
| General powers and superweapons | Concrete optional mission routes; require power/science/technology and any enabling YAML. No automatic camp-counter credit. |
| Starting Money / Production | Effective floors as above; required copies must be progression and supplied in the pool. |
| Supply Cache, future filler, traps | Not dependable progression resources. Traps are not permanent debuffs in logic; do not invent their effects. |
| Medals, mission access, future general unlocks | Access only. Seven shuffled medals admit Boss; Boss Win is separate. Only currently usable generals count. |
| Helper units, drones, passengers and Mob members | Child behavior and scoring, not extra independent unlocks or checks. Excluded lab units remain excluded. |
| Starting debuffs | No explicit implemented starting-debuff system was found in the inspected AP options, bridge and native session path. Locked units/buildings are real restrictions; arbitrary starting HP/damage/range/income penalties are not assumed. |

If future YAML starts the player with worse production or combat stats, compute
floors from the real baseline and received items. A recovered baseline is not
automatically a buff. Combat-changing options need compatible evidence; reject
unsupported combinations instead of letting a difficulty label reuse the average
profile. Native hard/easy mission AI and Easy/Medium/Hard camp tiers are separate.

## Promotion YAML Design

Suggested name: `general_promotions`, with two choices. These are **not active
options yet**; defaults and existing settings were not changed.

| Choice | Player experience | What AP must prove |
| --- | --- | --- |
| `earned` | Spend normal General's Points after earning the needed rank. A unit unlock does not grant its promotion. | The science is native to this general, its rank/point cost is obtainable without the same blocked camp, and competing required purchases do not overdraw available points. |
| `shuffled` | Receive separately shuffled promotion items. Receiving a unit still does not grant the promotion. | Own the exact promotion permission for this general. Deliver the matching native science once, including after reload/reconnect. No additional XP/point charge for the same AP-granted science. |

The shuffled path needs stable item IDs, route/science mappings, receipt handling
and native save/replay support. The earned path needs rank/points availability
rules, not a callback that always returns true. Model **all required sciences**,
not just the Paladin/Marauder/SCUD examples. General powers can have ranked costs
and mutually competing uses of points.

Keep choices that change play preference as YAML options. Do **not** add an
option to ignore missing counters, assume promotions, borrow another faction's
units, or silently count unsupported buffs. If a required special power is
disabled, the generator needs another proved route or must reject the setup.

## Camp Positions And AI Assistance

The existing app is **`tools/cluster-editor`**, not Logic Foundry. It has all eight
challenge maps, terrain/water views, movable camp markers, unit counts, spawn
spread, defense/chase rings, undo, import/export and seed-selection previews.
Its seed button chooses among existing markers; it does not find safe positions.
Its default 3/5/8 unit counts are older than the current lab's eight-root reference;
neither default should silently change saved authored camps.

Recommended workflow: AI reads the map and proposes markers in a new editor file;
Matthew moves/removes them as desired; an explicit link records which marker
belongs to which stable Foundry camp. Review water, cliffs, building footprints,
bridges/chokes, scripted waves, travel access, player starts and enemy bases.
Easy must not be placed behind compulsory Medium/Hard combat. Do not restrict
essential start supplies or a required promotion's only XP source circularly.

`scripts/archipelago_import_camp_positions.py` converts actual editor exports
through that link file. It rejects wrong maps, tiers, root counts, duplicate
assignments, unreviewed links, invalid radii and overlapping spawn areas. It
preserves spread/radii without applying the 0.70 spawn factor twice. It cannot
certify pathfinding or approve a location by itself. No sample coordinates have
been promoted to real content, and no browser storage was changed.

The deliberately unreviewed `Camp-Placement-Links.example.json` shows the four
current camp IDs and the editor's canonical map names. In particular, the real
editor uses `GC_ChemGeneral` for Toxin, not the old `GC_ToxinGeneral` label. The
converter uses the mission key to check that association; it never joins by label
or array order. AI can fill the link file when preparing a proposal so Matthew
does not have to work with IDs.

## What Still Needs Approval Or Proof

1. Review this mission table and the proposed shared money/production floors.
   Exact unit alternatives and map starting facts come next; the table is not
   enough to claim mission generation works.
2. Implement both promotion paths end to end, then enable their YAML choice.
3. Make map-aware placement proposals, then review/edit positions using the
   existing editor. Neither existing app needs to become mandatory for routine
   combat-result import or counter generation.
4. Use compatible existing three-trial evidence automatically; collect missing
   evidence only after a separately authorized combined-game qualification.
   Old/diagnostic/incompatible records remain preserved and cannot be relabelled.
5. Verify mission completion scripts, camp leashes, supported item research and
   natural Boss victory before publishing a playable seed.

## Sources And Limits

Local authority: current `options.py`, `items.py`, `content_framework.py`,
`production.py`, `foundry_source.py`, `foundry_content.py`, bridge receipt/options
code, `ArchipelagoState.cpp`, the saved 277-unit build-fact export, and the
separate cluster editor. The October 15 donor economy review distinguishes
planned pools from actual delivery. Older `enemy_general_profiles.json` numeric
scores and erroneous unit names are historical, not mission-rule inputs.

External references were checked October 23. The proposed requirements are our
inference for AP, not copied rules from the guides:

- [AP World API](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20api.md): items used by access rules must be progression.
- [AP Options API](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/options%20api.md): real choices need option classes, documentation and world handling, not merely YAML names.
- [Air Force walkthrough](https://www.cnclabs.com/generals/zerohour/challenges/usa-air-force-general.aspx): aircraft, interception and faction-specific defensive approaches.
- [Superweapons walkthrough](https://www.cnclabs.com/generals/zerohour/challenges/usa-super-weapon-general.aspx): early strikes, island access and GLA alternatives; a particular tactic is not automatically mandatory.
- [Toxin walkthrough](https://www.cnclabs.com/generals/zerohour/challenges/gla-toxin-general.aspx): toxin, garrisons and scripted threats; retail mission modifications are not lab camp modifiers.
- [Tank challenge reference](https://cnc.fandom.com/wiki/Tank_General_Challenge), [Nuke challenge reference](https://cnc.fandom.com/wiki/Nuke_General_Challenge), [Stealth challenge reference](https://cnc.fandom.com/wiki/Stealth_General_Challenge): threat/terrain leads, not proof of our installed mission scripts.
- [Laser army reference](https://strategywiki.org/wiki/Command_%26_Conquer%3A_Generals_-_Zero_Hour/Laser): reinforces why a Laser player cannot borrow a Tomahawk/Paladin route.
- [EA source release](https://github.com/electronicarts/CnC_Generals_Zero_Hour): code reference; neither the release overview nor unrelated ShockWave/Contra guides establish this mod's content.

The detailed Boss walkthrough could not be retrieved in this pass. Its mixed
threat proposal follows the project goal and needs direct map/script verification;
do not invent exact Boss unit variants or launch timings from an inaccessible page.
