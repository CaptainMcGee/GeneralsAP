# Remaining AP Delivery Dependencies

Read-only source reassessment, October 30, 2026. No game, GUI, server, native
build, simulation, archive or package change. This is an audit, not a completed
gameplay milestone or evidence that every remaining task requires a game launch.

## Closed UI Defect

Cloud recheck of the canceled Combat Results replacement passed, including
invalid file -> valid replacement -> Cancel and notes/reviews surviving reload.
Coordinator receipt: `libfile_5cb5f03e94748191b3c1687b0ca62610`.
Do not repeat that suite or make human Foundry review a release requirement.

## Current Connections

- The AP world uses exact tested counter identities, concrete selected-general
  build paths and separate buildings/sciences. `foundry_content.camp_access`
  refuses unsupported Anti-Elite combinations and incompatible configurations.
- `free_upgrades.py` is now policy version 3. Free upgrade delivery and addon
  choices exist; those grants are not combat qualification. Keep buildings
  separate and preserve the accepted free-grant policy.
- Optional promotions, separate progression promotions and earned mode have
  distinct rules. Optional useful items cannot establish required access.
- Seven received medals admit Boss. `rules.set_rules` still requires separate
  mission Win for mission checks and a Victory event for completion.
- The preserved Tank attempt established eight natural Easy root kills and
  local bridge ID mapping. It did not establish AP network acknowledgment,
  successful reload, mission Hold/Win or balanced camp difficulty.

## Work Requiring Specific Native Facts

| Work | Missing fact; do not substitute a permissive rule |
| --- | --- |
| Current save/restore fix | A new save must restore the base, surviving camp roots and committed progress on the corrected build. Offline tests do not establish this. |
| Camp AI transferred into AP | Assistance, authored leash return, exact loadouts/stats and child cleanup in a normal challenge mission. Lab no-leash results cannot prove it. |
| Earned promotions | Same-general reachable XP/rank, caps, mission script changes and a shared point budget before the required fight. Definition costs alone are insufficient. |
| Sixteen mission gates | Independently supported Hold and Win alternatives for eight maps. Both `PROVEN_MISSION_ALTERNATIVES` and `QUALIFIED_EVIDENCE_REFS` remain empty in `foundry_missions.py`. Money floors and Ambush remain drafts, not facts. |
| Missing/upgrade counters | Exact compatible trials, including owned upgrades and approved sizes; free receipt delivery cannot qualify an upgraded counter. |
| Other camp content | Reviewed full footprints/paths and exact legal enemy-general variants, followed by native placement checks. Static editor checks are necessary but not gameplay proof. |
| Victory/reconnect | Natural Tank/Boss completion, no victory on quit/defeat, durable save/revisit and real acknowledgment/reconnect behavior for the combined current build. |
| Native item effects | Accepted free grants/addons/powers must retain real effects, ownership, cooldowns and persistence without affecting ordinary armies. Existing component stubs do not qualify those effects. |

## Independent Work That Does Not Inherently Need Native Facts

These must not be falsely described as blocked only by the Tank check:

1. **Supply Cache delivery is unfinished.** `items.py` includes it as filler and
   pads the pool with it. `content_framework.py` calls it `cash_drop_once`, with
   `runtime_field=None`. Matthew approved $1,000 per item on October 30 and the
   catalog now records that amount; native cash delivery remains unfinished.
   Source inspection of the current
   bridge and `ArchipelagoState.cpp` found no Supply Cache receipt/effect branch.
   Starting-money and production receipt aggregation are different effects and
   must not be repurposed. Implement exact one-time persistence across
   mission/menu/save/replay using the approved amount.
   A meaningful cash filler must not silently remain a dead item.
2. **Player connection/tracker interface remains a real implementation lane.**
   Its existing native Hub/Connection/Check Tracker now have a tested real
   status/progress connection; see [Player Connection and Check Status](AP-Player-Status-2026-10-30.md).
   The conservative private handoff, profile/package admission, exact owned
   child, worker and actual menu/input wiring are now implemented with focused
   synthetic integration checks; see
   [Private Connection Control](AP-Private-Connection-Control-Design-2026-10-30.md).
   Actions remain disabled pending separately authorized native acceptance.
   Actual field-parser/caller compilation is offline proof, not visible input,
   rendering or real AP connection acceptance. Foundry is not the player interface.
3. **Mission evidence admission/provenance was a source implementation gap.**
   The source boundary is now implemented and tested in
   [Mission Evidence Admission](AP-Mission-Evidence-Admission-2026-10-30.md).
   Qualified native observer contracts, runtime contexts and real records remain
   absent; no Hold/Win rule was enabled. The new admission validator does not
   define what Hold means or populate qualification lists. Its native verifier
   still needs complete, identity-bound observations from the existing recorder
   and supported mission-stage criteria; do not add another runner.
   The existing recorder now shares a packaged strict reader with actual AP
   admission. Its known-but-unqualified contract produces identity/lifecycle
   diagnostics and always rejects; this closes the parser connection, not the
   missing native facts. Exact route inventory, loaded runtime hashes, process
   settlement and supported Hold/Win criteria are still required. See the
   "Existing Recorder Connection" section of the admission document.
4. **Release metadata and clean-install delivery remain unfinished.** A final
   release must pin AP/mod/bridge/vendor versions and reject retail redistribution.
   Final packaging cannot honestly be called release-ready while real content,
   item effects and progression remain incomplete. A clean Windows installation
   and player connection test eventually need separate authorization.

The April-oriented `Archipelago-Implementation-Todo.md` contains historical
grouped-only/default and author-tool statuses. Do not reactivate those decisions
over the October source contracts or pretend this audit completed their checkboxes.

## Recommended Order

Keep the unused Tank package frozen. Its first separately authorized foreground
check is still save/load before fighting; no launch is authorized here. In
parallel, implement the approved $1,000 Supply Cache receipt/persistence path with
offline replay/duplicate/wrong-seed tests. Finish
mission evidence admission against the existing recorder, without qualifying
unobserved mission rules. Proceed with bounded camp/mission evidence and the
player connection interface rather than further Foundry polish.

No new gameplay or integration milestone was claimed by this assessment. No
settings, authored source, grants, buildings, combat results, production/AP/native
implementation, ready Tank package or playtest installation was changed.
