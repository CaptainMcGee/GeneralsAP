# Approved Reward Backlog: Current Source Reconciliation

## Decision

The approved permanent-reward, sequential-trap and individual-unit pool/access
connections are implemented in the current source. No missing independent
connection was found in this lane that justifies adding a second delivery path.
This is not a claim that the whole AP world is complete, bug-free or accepted
in-game. No production source, settings, authored logic, qualifications, results
or package files were changed during this review. No game/GUI/server ran and no
test suite was rerun just to obtain another passing receipt.

Read-only evidence is in
`build/archipelago/ap-independent-backlog-review-20261101-a/review.json`.
At the original read-only review, the source inventory and r01s package matched
their sealed hashes. The r01s runtime was subsequently materialized and used.
The November 1 recorder check PASSED: $3,000 start, nine positive deliveries,
matching $5,000 save/load and resumed collection. Its report is preserved at
`build/archipelago/tank-recorder-package-20261101-b/live-20261101-b/user-confirmed-results/report.json`.
The activated successor now changes authoring/AP source separately; this does
not change the frozen r01s game or qualify the full mission.

## Active Successor Playtest Update

Matthew approved labelled full-world authored playtesting:29real checks, all22
required items plus7named useful optional items, seven medals/Boss goal retained.
Strict/default qualification remains unchanged. Hold means defend while gathering;
Win means the same general can finish naturally, with no timer/prior-victory gate.
Those meanings are settled; native route/effect qualification remains unperformed.

The real seed generated and native contract reader passed. The first Tank run
exited cleanly but delivered0checks/items: a native-reader/atomic-file publication
conflict stopped its bridge. That exact failure was reproduced and repaired in P.
The repaired bridge resumed and reconnected the same real AP room/save/profile,
still with empty receipt history. This is background recovery, not mission or
enduring-reward acceptance. Current continuity and exact evidence are in the
existing Clean-Slate-Handoff and task-5/delivery.json activeFullWorldPlaytest.
Latest authority excludes all computer use; Matthew starts/plays the prepared
manual Tank check. No game, browser, focus or input automation ran during recovery.

November2 follow-through made the existing real room restorable from the manual
start command. Seed-bound atomic AP persistence now refuses missing/corrupt/wrong
saves; explicit production-bridge cancellation gives clean shutdown. Two short
real room restores/stops passed with the same profile and no injected checks or
items. Source-only synthetic reward/completion histories were tested separately
in temporary files. Native reward effects, reward-bearing save/reload/reconnect
and natural mission completion still require the pending player check. Full-world
scope and the frozen native/authored data remain unchanged.

## What Is Actually Connected

| Approved work | Current connection | Remaining limit |
| --- | --- | --- |
| Bounded YAML options | `reward_options.py` supplies real AP option classes; `RewardPolicy` validates switches, steps, caps, starting cash and trap ranges. `selected_policy` locks configuration during generation. | Defaults/ranges were not changed or newly balanced here. |
| Starting money and custom opening cash | Versioned Python delivery fields, bridge policy/receipt handling, native money policy, startup adjustment and saved wallet are present. Custom low cash is checked independently of combat budgets. | The recorder-backed $3,000 start, supply, matching restore and resumed supply check passed. This does not qualify a whole mission opening. |
| Production and building repairs | `work_rewards.py`, bridge deliveries, saved receipt ownership and native production/building-repair consumers are present. Effects remain scoped to the usable player. | Real production/repair effects and persistence need native acceptance, not another generic multiplier. |
| Unit discounts and ordinary capture | `unit_support_rewards.py`, bridge/native receipts, paid-price queue/refund preservation and capture-preparation state are present. Buildings, collectors and unrelated abilities are excluded. | Component tests are not acceptance for every general/mission/ownership transition. No vehicle-servicing reward is added. |
| Sequential traps | Python emits the versioned policy and item IDs; the bridge preserves original receipt sequences and rejects policy/item mismatches. Native queue state stores the deterministic chosen delay, phase and remaining time. | In-game timing/effect acceptance remains unperformed; do not describe the existence of tests as a played trap. |
| Trap consumers and persistence | `updateSequentialTraps`, production stepping, radar queries, `saveToFile`/`loadFromFile`, `ArchipelagoProgress::stageSave/commitSave` and receipt replay are connected. Only the next trap advances. Pauses/loading/frame discontinuities do not advance the timer. Radar restrictions from other systems are retained. | A real mission/save/reconnect sequence still needs explicit native acceptance. |
| Grouped/shared/exact units | Actual options select grouped, equivalent shared units or per-general units; `reward_access.unit_access` delegates to same-route purchase rules. Source facilities, technology, upgrades and separate promotions remain required. | Catalog/route and combat evidence is not invented by changing item mode. |
| Active AP pool and access rules | `world.generate_early`, `require_reward_pool`, `create_items`, `fill_slot_data`, `rules` and readiness consume the bounded policy. Precollection/caps/counts are checked. Money cannot stand in for a missing counter. | Real content must fit an exact meaningful pool; no dummy checks, silent truncation or new filler. |
| Optional promotions | Existing optional versus required promotion semantics remain separate. Useful optional permissions cannot prove a required route. | Earned XP/promotion availability and power effects remain native-evidence questions. |

This table traces Python, bridge and native consumers, not just schema entries.
Important current files are pinned individually in the machine-readable receipt.

## Evidence Reuse Rather Than Duplicate Work

The preserved trap native qualification completed successfully with 75 connected
receipt/save/replay/timing/effect assertions. The review extracted and compared
the six current trap/effect/save/load methods against that tested generated
fixture: **all six are unchanged**. Checks included sequential timing, failed
writes/replacements, consumed-trap reload, older-state refusal, duplicate receipt,
wrong general, native radar restrictions and combined reward/trap ownership.
This is meaningful source continuity, not renewed gameplay qualification.

The actual bridge trap-contract receipt and the later managed/native
shared-unit/custom-cash connection receipt also completed successfully. The
registered-world tests cover actual pool creation, item IDs/classifications,
access rules, packaged export and fail-closed production preflight. The newer
154-test opening/option/pool run and r01s package checks remain preserved and were
not repeated. The audit records receipt hashes and current source hashes rather
than modifying or relabeling any old result.

## Historical Notes That Must Not Drive New Work

- The earlier dependency review's request to implement a $1,000 disposable
  Supply Cache is superseded by Matthew's permanent-reward decision. The current
  bounded pool rejects Supply Cache. Its retained legacy item ID is not an
  unfinished new-mode delivery requirement.
- The October permanent-reward brainstorming note accurately describes its
  inspection date, not today's implementation state. Its missing-trap, missing
  repair/capture/discount and missing-options findings now have source consumers.
- Historical dev-fixture behavior must not be used to enable unqualified real
  content. No mode was enabled or default changed by this reconciliation.

## Practical Army Availability: Latest Player Decision

Matthew could readily produce about20Rangers and clear the8EasyRedGuards with
few losses. Treat that as the available baseline in this opening. Mass production,
all-in spending and repeatable strategies cannot be dismissed through assumed
opportunity cost or restart/save-load risk. Camp difficulty and authored gates must
account for practical currently available solutions. A missing unlock is not a
valid gate if such a solution already clears the camp. Keep legal production,
faction, real mission economy/time and combat capability requirements; do not add
a numeric power simulator or assume arbitrary unlimited resources. The earlier
assistant numerical-advantage interpretation was corrected in the active record.

## Opening Timing and Combat Tuning Follow-through

Latest player direction approves harder Easy and likely Medium, accounting for
readily massed current units, all-in spending and repeat/reload strategies. First
attack dispatch/arrival and income/production under pressure take priority over
fixture budget ratios. Foundry now exports the corresponding real-mission test
plan and checks candidate timelines. Tank source construction delays180/120/60
seconds after intro were decoded; current launch is Normal120seconds. First
arrival is not established: earlier troops, team assembly and travel remain
separate. No free income time or extra queue/travel margin is assumed. See active
continuity and task-5/delivery.json openingCombatCriteria. Live stats unchanged.

## All-Level Mission Logic: Latest Scope and Findings

Level logic is explicitly separate from combat tests. Foundry now keeps relative
mission profiles, openings, pressure and progression in Mission/Goal Logic; fight
cases only consume supplied practical armies. All8map sources were compared.
Native campaign access65/7parity revealed and corrected a source AP route bug;
corrected-source full-world29-check restrictive generation passed. Played room
and progress remain unchanged. Main7missions are parallel; seven shuffled medals
open Boss, and natural Boss victory completes AP. Relative rank is not mapSlot.

The common six-tag Hold/artillery Win playtest approximation remains provisional
and must become authored per-level alternatives. Source-specific review leads are
recorded in task-5/level-logic/comparison.md and active continuity. Do not transfer
Tank timing to all maps, impose exact timing studies on every map, infer required
counters merely from a general's name, or call source profiles played proof.

## Genuine Remaining Gates

1. **Recorder-backed native acceptance: passed and consumed.** Preserve the
   November 1 r01s result; do not repeat it unchanged as the next milestone.
2. **Economy openings and independent Hold/Win:** current `PROVEN_OPENINGS`,
   `QUALIFIED_OPENING_REFS`, `PROVEN_MISSION_ALTERNATIVES` and
   `QUALIFIED_EVIDENCE_REFS` are empty. Code correctly refuses unsupported custom
   money openings and full progression. These need supported mission facts and
   authored criteria; do not populate them with assumptions or medal shortcuts.
3. **Exact camps/counters/placements:** complete qualified evidence and legal
   map/general content without turning prior authored claims into combat proof.
4. **Combined native product acceptance:** item effects, camp assistance/leashes,
   natural mission/Boss completion, real acknowledgment/reconnect and clean player
   connection/install behavior still need their separately bounded checks.

There is no remaining missing reward/trap/pool implementation established by
this audit. Further code changes should follow a specific reproduced failure or
an explicitly selected unfinished product requirement, not another green suite,
invented qualification, or unrelated authoring redesign. The activated Tank delivery explicitly includes visual authoring and its AP/runtime round trip.
