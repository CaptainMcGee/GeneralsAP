# Mission Logic: Recovered Decisions and Implementation Drift

November 9, 2026. History/source review only: no access rules, authored armies,
settings, results, played packages or qualification lists were changed. No game,
GUI, browser, service, combat simulation or generation job was launched.

## Sources Actually Reviewed

- `AP World Setup`, thread `019dc1b2-b695-7152-82d7-f32f0a7777aa`:
  original explicit design answers and clarification of question5. Read the
  preserved native transcript as a compressed stream, without extracting or
  modifying it. Exact original user passages are reproduced selectively below.
- `Weaknesses App`, thread `019dc1b0-77b1-7761-89e0-6c6512936d90`:
  original brief, later camp/mission separation, optional-promotion instructions,
  and October mission integration scope. Read relevant direct-user messages
  from the native transcript, not just retrieval summaries.
- `1: Code Branch Thread`, thread `019dc18a-9b19-7093-8c7a-008abdb499d2`:
  inspected current history and established same-general/buildability boundary.
- Successor `GeneralsAP`, thread `01a198cd-c950-721c-99f7-67f0e1beb032`:
  read all94messages in the complete preserved migration conversation at
  `Documents/Codex/ThreadMigration-2026-11-09/GeneralsAP/conversation.json`.
  It has completePagination=true and truncatedItems=0.
- Planning documents: Logic Mapping Draft; Logic Implementation Guide;
  Mission Requirements Proposal October23; Approved Mission Rules October26;
  World Vision Review October26; Mission Evidence Admission October30;
  Permanent Rewards/YAML Review; approved reward backlog; current handoff.
- Current playtest evaluator, strict mission evaluator, source validator,
  candidate assembly, reward classification, actual played inventory and the
  prior read-only route audit. Historical dates/status headings do not override
  newer direct decisions.

## Established Meaning, Not a New Design Proposal

### Mission capability is not camp-counter capability

Original AP World Setup user answer:

> Economy and buffs should primarily drive hold/win logic, but not totally.
> Tags must be considered as well.

The same answer explicitly distinguishes the conditions: Medium requires Hold,
but Hold does not require Medium's particular counters. Early access should fit
Easy expectations without artificial generation quirks. Economy/buffs are not
an OR substitute for missing camp weaknesses.

Mission Hold means keeping a working base alive while gathering and producing.
Defeat/Win means that same general can also finish the actual mission naturally.
The October approved implementation explicitly includes Hold in Win, with one
usable general for the entire claim. Separate predicates do not mean that the
attack army may ignore mission pressure. Any genuine alternative strategy that
does not need sustained defense would need its own explicit justification, not
a blanket bypass of Hold.

The successor's direct user answer confirms these meanings in message
`01a198fc-65a8-77b9-8e07-518d518c2883`. It adds no survival timer and no requirement
to have already won before reaching Hard. It does not approve a particular army
list as adequate.

### Mission-specific jobs and alternatives matter

The original user selected a hybrid mission-specific Win table, not a universal
power score or a list of buildable units alone. General powers, detection,
siege/base-breaking, actual defenses and economy belong to mission logic, not
new camp weaknesses. One real unit may do several jobs; real alternative
strategies should remain OR choices rather than one prescribed tactic.

The original Ambush example establishes that having apparently suitable units
may still leave a required mission-specific tool missing. Later October26
direction treats Ambush as a possible supported GLA/Superweapons route, not a
universal mandatory tactic. Do not resurrect the original example as an automatic
Ambush mandate. Likewise, excluded combat-lab aircraft/support units are not
automatically prohibited from ordinary mission strategies.

Units still need their actual same-general buildings, technology, upgrades and
separate native promotions. Unavailable USA/China items do not help a Toxin route.
Shuffled-optional useful promotions cannot be mandatory access requirements.
Required effects/copies must have progression classification and exist in the
selected pool. Money cannot replace a missing combat answer.

### Opening, Hold, Defeat and an Easy clear are different claims

Easy retains no Hold/Win gate. The direct successor observations matter:

- `01a19a76-85a3-73a5-bdfa-16bf6a82a4b9`: twenty Rangers were easy to produce;
  all-in spending cannot simply be dismissed because retries/save-load exist.
- `01a19a7a-9a59-71be-bc9e-342b60e9da61`: enemy attack onset and achievable
  opening income are important; the beginning must make sense.
- `01a19a8f-6b8d-74b4-b644-03b0bf312ca8`: exact timing would take too long;
  use relative comparisons between missions instead.
- `01a19a91-f90f-7174-a802-718f6ce55aaf`: keep that level logic out of combat tests.
- `01a19aac-2d49-77f0-99f5-d3726478f785`: aim for efficient, reasonably accurate
  progress, not an endless perfect-logic exercise.

Thus: use known attack triggers/supply constraints and explicit conservative
estimates. Investigate exact timings only when a decision hinges on them.
A construction-enable timer is not a safe-income window. A readily produced
army is valid for an Easy attempt even when committing it loses the base later;
that observation does not establish sustainable Hold.

The seven main missions are parallel, with native self-match restrictions.
Seven shuffled medal items admit Boss; they are not proof of those missions'
victories. Natural Boss defeat completes the seed. Another AP world may hold a
needed early item, but the whole multiworld must still have a reachable frontier.

## What Was NOT Settled

- No final sixteen-stage map-wide numeric money/production table was approved.
  October23's6k/10k/12k and1.25x/1.5x/2x values are proposals. October26 explicitly
  deferred imposing those unvalidated floors. Do not activate them as recovered
  decisions. Later $3000 custom openings and permanent-reward options do not
  themselves validate mission thresholds.
- Relative estimates were approved for the labelled authoring playtest, not
  automatically qualified gameplay evidence. Strict qualification remains
  separate. Requiring a full timed playthrough of every route would contradict
  the later efficiency decision.
- Specific all-in/retry tactics are allowed when feasible. Their existence is
  not proof every mission can be beaten with any sufficiently massed unit.
- The99new unit-list alternatives were implementation proposals. Approval to
  author reviewed estimates did not establish their combat/economy sufficiency.

## Current Code Compared With Those Decisions

1. **Win bypasses Hold in the played path.** Strict
   `foundry_missions.mission_access` ends with Hold AND Win on one general.
   Labelled `authoring_playtest.mission_access` instead returns the selected
   stage directly through `mission_alternative_access`. No later direct user
   decision was found approving this general bypass. The meanings being separate
   from camp logic was not permission to omit defense from mission completion.
2. **Native buildability was substituted for mission adequacy.** The current
   candidate has29Opening,24Hold and46Win alternatives. All99are reviewed
   estimates; all99additional strategy requirements are `all:[]`. The evaluator
   checks legal production paths, but no additional mission defense, detection,
   power, supply-safety, replacement capacity or buff requirement is evaluated.
   Native prerequisites remain valuable and correct; they are not sufficient
   evidence that the corresponding army can hold or defeat a unique mission.
3. **Proposal promotion is mechanical.** `archipelago_mission_candidate.assemble`
   sets every imported row's reviewState to reviewed. Its candidateReview scope
   explicitly says source-legal estimates, not economy/Hold/Win qualification.
   Yet those same rows grant mission reachability. This prevents the generation
   pass from diagnosing unsupported assumptions.
4. **Economy is reduced to an opening cash check.** The playtest uses the safe
   starting-cash minimum, then the army expressions. This does not establish
   continuing collection, replacement ability or production under mission
   pressure. Existing reward effects/classification must not be changed blindly
   to cover the omission; only supported required benefits should become gates.
5. **Transport correctness was overreported as progression confidence.** The
   bridge/native tests prove that the same requirements were transported and
   evaluated. They do not prove those requirements describe a feasible mission.
   The tests did not enforce cross-stage consistency or challenge these exact
   provisional mission armies against their known threats.

## Concrete Played-State Counterexample

Preserved Easy rewards were three medals plus Tanks, Misc Vehicles, Machine Gun
Vehicles, War Factories/Arms Dealers and Airfields. No Rocket Infantry arrived.
Air Force had only Rangers as its combat option. Tank could field Battlemasters,
Gattlings and Dragons; Toxin could field Scorpions, Quads and Toxin Tractors.

The current estimates return Win=true for Tank against Laser, Stealth and Toxin,
but Hold=false for EVERY legal selected-general mission route in that inventory.
There are no Win AND Hold alternatives met. No unrecorded earned promotion was
assumed in this diagnostic. The actual Rocket Infantry item is behind Toxin's
mission victory. Matthew rejects that route as infeasible with this inventory.

Applying the earlier Hold-included meaning to this diagnostic leaves no new
mission victory or Medium/Hard Tank camp reachable after the completed eight
Easy checks. That is a failure of this provisional rule/data combination, not
a reason to drop Hold again. It is not a claim that a corrected full world or
all possible multiworld configurations must be deadlocked. Do not solve it by
quietly forcing Rocket Infantry into every Easy camp or precollecting it.

## Correct Next Audit Boundary

For each of the eight missions, review Hold's actual base-pressure jobs and
Defeat's additional base/objective-breaking jobs, with concrete same-general
alternatives. Include defenses, supply/replacements, production, detection,
upgrades and powers where they actually matter. Record why each requirement is
needed and what can substitute, with uncertainty explicit. Do not just add more
units to the current lists until they look conservative.

Check the earliest reachable item states, not merely the all-items state or
final can_beat_game result. Reproduce this exact inventory as a negative control:
Tank/Toxin Win must not be accepted merely because three buildable units exist.
Check no circular Hold/Medium, Win/Hard, promotion/earning, or required-item/
mission dependencies. Keep units plus production and per-general isolation.

Use relative source-backed assumptions and a few decisive later player checks,
not a new mission simulator. Missing critical strategic assumptions block an
estimate's use; missing an exact harmless timestamp does not. Preserve strict
and playtest distinctions, old source bytes, results and consumed cases. No new
candidate should be called playable from restrictive fill alone.
