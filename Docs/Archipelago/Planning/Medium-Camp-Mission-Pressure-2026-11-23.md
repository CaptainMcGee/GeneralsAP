# Medium camps and mission pressure on Normal

**Supply-truck timing correction.** The current replay starts the included truck as soon as the Supply Center completes. The tables below retain the older scenario in which it waited for truck two. On the updated Nuke order against Laser and Superweapon the eight-unit expedition is paid at 13:05 with uninterrupted collection and 14:35 after the modeled collector loss. That leaves 55 seconds before a hypothetical 14:00 strike in the first case, and 1:25 before a hypothetical 16:00 strike in the second. Travel and fighting still consume that time. [Updated economic checks](../../../scripts/tests/test_medium_mission_pressure.py)

A Medium check should be within reach when the same general can keep collecting through ordinary attacks **and** send the camp's authored counter. A player who has to knock out the enemy's superweapon to save the only affordable factory is already being asked to solve part of Win. Calibrate the opening and the camp approach together. Keep time out of the AP access rule.

Only Tank has an authored Medium. Its Rocket Tank Screen has four Tank Hunters and four Battlemasters at 3.5× HP and 1.5× damage. It requires answers to both rocket infantry and tanks. The selected unqualified bundle contains zero qualified combat counter records. The recorded Ranger attempt was a poor fit against the armor. A suitable mixed force while the dock is under pressure will tell us much more about the camp's actual difficulty. [Review of the played result](GeneralsAP-Comprehensive-Review-Findings.md) / [Authored playtest access rule](../../../vendor/archipelago/overlay/worlds/generalszh/authoring_playtest.py)

## What a $5,000 opening buys

I priced one modest expedition on all 65 legal general/opponent pairs. Each route buys two pairs of home defenders, replaces one loss, builds and dispatches four separate units covering Tank Medium's two authored weaknesses, and retains collection, a working producer and the next replacement allowance. Each uses its own general's prices, facilities, AP permissions and finite dock. The purchases are serial and the deliveries assume uninterrupted collection. Neither the force size nor the replacement allowance is a damage simulation.

The times below are the earliest funded departures among the tested build orders. The larger expedition buys two more of each departing unit type from the same income and queues. General-specific prices explain why the two USA opponents have different fastest eligible players.

| Player general | Against Laser, 4 away / 8 away | Against Superweapon, 4 away / 8 away |
| --- | ---: | ---: |
| Air Force | 7:05 / 9:25 | 7:05 / 9:25 |
| Laser | Own mission | 6:25 / 8:40 |
| Superweapon | 7:05 / 10:05 | Own mission |
| Infantry | 8:00 / 11:00 | 8:00 / 11:00 |
| Tank | 9:30 / 12:30 | 9:30 / 12:30 |
| Nuke | 10:16 / 13:15 | 10:16 / 13:15 |
| Toxin or Demolition | 9:45 / 12:40 | 9:45 / 12:40 |
| Stealth | 9:20 / 11:52 | 9:20 / 11:52 |

For Nuke, one truck and Battlemasters took 20:35 for the four-unit expedition. Buying a second truck from the same Supply Center brought departure to 11:46 with the same AP permissions. A paid second truck and Tank Hunters brought it to 10:16 with the relevant infantry permission. The trucks shared one stockpile. Across all 115 purchase orders, sending one extra defender failed the home checkpoint. Omitting either type of departing unit failed the actual local counter rule on each order. The economic test measures neither travel nor the fight itself. [Purchase results](<C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks/medium-sortie-size-comparison-20261123-a/purchase-comparison.json>) / [Evaluator](../../../scripts/archipelago_review_medium_pressure.py)

## Calibrating the threshold with an interrupted supply line

At the first four-unit departure, I removed one working collector from its own income stream. The playtest evaluator charged for its replacement, required it to finish production and return to the original dock, and checked for a resumed delivery while buying the other four attackers. The same home army, AP inventory, $5,000 start and finite stock applied on both runs. In the second run the player waited before departing until the bank and queues could replace both a collector and a home defender.

| Result | Depart as soon as the four-unit squad is funded | Keep the replacement money at departure |
| --- | ---: | ---: |
| Orders that recovered and funded eight attackers | 86 of 115 | 115 of 115 |
| Orders stranded at the replacement purchase | 29 | 0 |

The stranded examples had a single collector. All three USA generals were represented. Tank Hunters with a second truck gave Nuke the fastest tested eight-unit departure against Laser and Superweapon. After the collector loss the full force was funded at **14:45**, up from **13:15** with uninterrupted income. A 16:00 first heavy strike would leave **1:15** at that point for a full-strength expedition. Travel, the camp fight, the loss of a factory and the timing of a second strike can each change the verdict. This stress case belongs on missions where the collector is exposed. A second safe income stream can keep a different build viable. [All 65 matchups and both recovery controls](<C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks/medium-threshold-reserve-20261123-a/purchase-comparison.json>)

### Tank gives a practical first test

Seven consecutive trips by one Air Force Chinook in the historical $3,000 Tank run took **636–668 logic frames** per $600 delivery, or **21.2–22.3 seconds**. I used just the pre-save intervals. The first delivery in that run came at 3:42, which includes the player's opening build decisions. Applying the observed steady cadence to the $5,000 example leaves its original first-trip delay in place. This measures sensitivity to income on Tank. It establishes no trip rate on another map. [Recorded deliveries](../../../build/archipelago/tank-recorder-package-20261101-b/live-20261101-b/user-confirmed-results/TankOpeningObservation.ndjson)

An Air Force player can send **two Humvees carrying two Missile Defenders each**, leaving two Rangers and two Missile Defenders at home. Each Humvee has five infantry slots and permits passenger fire. The six-unit squad costs $600 more than the four-unit squad. On the published schedule, buying those two extra Missile Defenders leaves $850 at 7:50. One more $600 delivery leaves $1,450 at 8:35, enough to replace the $950 Chinook and a $300 Missile Defender. Using the recorded steady cadence instead gives approximately **5:01–5:10** for the same six-unit squad and cash. A player can recognize that state from their units, working dock and wallet whichever clock proves closer. [Native transport fields](<C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks/medium-tank-mounted-sortie-20261123-a/stdout.log>)

The four-infantry home guard tests an early departure. If the squad loses to the mixed camp while the dock works, examine the expedition. If ordinary attacks collapse the base, repeat with the paid Hold home defense before drawing a conclusion about the mission rule or script. If reaching the camp consumes the opportunity, examine the placement and approach. Record camp kills separately from home losses. [Paired departure times and AP receipt controls](Hold-Win-Matchup-Completion-Plan-2026-11-23.md#tank-calibration-checkpoint) / [Economic regression receipt](<C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks/medium-threshold-reserve-tests-20261123-a/stderr.log>)

## Where to place or tune Medium

| Opponent | What can interfere with a camp attempt | First balance decision |
| --- | --- | --- |
| Laser | Three independent cannons can start targeting at 5:00, 5:50 and 6:30 after cannon setup. A player with no superweapon can still be targeted at factories or the command center. Cutting power also orders air teams to hunt. | Keep the armor waves. Stagger the cannons so a mobile defense can earn a camp before a deep power raid is necessary. |
| Superweapon | A shared 55-second first-encounter clock can start a 240-second charge on cannon one. It targets ordinary Barracks. Cannon two can target War Factories and Arms Dealers. Spectre and MOAB have separate clocks and readiness checks. | Keep the Comanche visit. Separate the heavy strikes from the opening. Place Medium where it can be reached without forcing an infantry rush to sell cannon one or an assault through the EMP line. |
| Nuke | Preplaced silos start with stopped clocks. The first two start charging at 2:00 and 5:03 from setup. With a full native six-minute charge that gives nominal opportunities at 8:00 and 11:03. The named waypoints are north of the player base and at the west choke, alongside a highest-value targeting action. | Check the camp approach against the west choke, and the actual buildings at home against the first strike. A waypoint is not the blast footprint. |
| Toxin | The named SCUD is on the enemy build list and starts unbuilt. Normal allows unit production immediately and opens base construction at 6:00. The native structure takes 60 seconds to build and its ordinary charge is five minutes. The attack requires ownership and readiness. | Assess the early army separately. Check damage and recovery at the player's start once the SCUD actually operates. Its build order makes a fixed first-hit deadline unreliable. |
| Tank | Armor threatens the dock. The nuke dispatch is guarded by power readiness. The actual camp mixes infantry and armor. | Test its existing placement with both counters while keeping a home reserve. Use the result to choose between changing the approach and changing the defenders. |
| Air Force | Collectors can be exposed to aircraft while dropped Rangers need a ground response. A carpet-bomb grant is conditional on a player building advanced structures. | Favor an approach within reach of a mobile force that can leave anti-air at home. Count construction triggers only when the route actually builds the structure. |
| Stealth | Detection matters. A 12-minute Normal timer can start the SCUD countdown. A separate discovery branch can also start it when enabled. | Check the planned path and its scouting footprint against the SCUD site. Destruction of both hostile bases belongs to Win. |
| Boss | Seven medals grant entry. Three superweapons have a 15-minute reset, alongside ordinary attacks. Destroying a named bunker can reset the weapons once. | Allow a demanding camp after entry. Check whether taking it assumes the same deep strike needed to finish the mission. |

[Decoded mission scripts for all eight maps](../../../build/archipelago/mission-readiness-v2-20261109-a/content/decoded-mission-sources.json) / [General-by-general Hold and Win estimates](Normal-Hold-Win-Matchups-2026-11-23.md)

## Two AP Normal timing trials

**14:00 is worth trying for a nearby camp that four counters can handle.** A 12:00 first attack leaves the slowest of the efficient four-unit openings 1:44 after dispatch. At 14:00 it has 3:44. Doubling the expedition puts Nuke's departure at 13:15 and leaves only 45 seconds. For a camp that needs the larger force, start with a shorter approach or compare a 16:00 first attack, which leaves 2:45. The margin assumes an aligned mission/setup clock and successful deliveries. A live test needs to establish whether the force can reach the camp, fight and keep the dock working.

- **Laser.** In a disposable Normal script copy, changing the three arming timers alone moved the earliest targeting checks to 14:00, 19:30 and 25:00. Destruction, power, target selection and the repeat-fire scripts stayed intact. These are earliest first checks for each cannon. Earlier cannons can fire again.
- **Superweapon.** The trial added independent earliest-fire conditions at the same three times to ordinary and capture-retaliation dispatches. The initial 18:00 MOAB proposal coincided with cannon one's first possible repeat at 14:00 + 4:00. The revised copy arms Spectre at 16:00 and MOAB at 18:45, halfway between the repeat and cannon two's 19:30 release. Native readiness and targeting still determine actual attacks. The shared Comanche clock is intact. A packaged variant should display the intended threat window to the player.

Both trials used decoded script copies in memory. An AP-only runtime variant needs its own map/script identity. Neither Laser nor Superweapon has an authored Medium yet. A later Laser observation can test the home defense before placing a camp by checking whether the factory and collector keep working while the squad leaves through an ordinary wave. [Timing and recovery regressions](../../../scripts/tests/test_medium_mission_pressure.py)
