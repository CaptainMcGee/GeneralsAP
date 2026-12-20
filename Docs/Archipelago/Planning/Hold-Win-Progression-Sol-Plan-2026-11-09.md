# Hold, Win and Practical Army Progression

Implementation owner: GPT-6.1 Sol. Planning date: November 9, 2026.

## Current Implementation Checkpoint

Read `Hold-Win-Player-Readiness-Pro-Review-2026-11-09.md` for the latest owner
clarification and follow-up Pro advice before continuing this sequence. Matthew
now makes in-game testing AI optional. Pro recommends pausing AI/calculator
expansion, retiring its universal two-wave/investment convention and prioritizing
a connected provisional seed with understandable readiness explanations. Those
recommendations have not yet been implemented; code still checks that convention.
Do not treat the longer work sequence below as a newly approved requirement to
finish an AI or all 21 pairings before making useful progression progress.

See `Hold-Win-Offline-Checkpoint-2026-11-09.md` for completed source work,
verification, AI research and remaining work. This plan is not yet complete.
The prior mission-player prototype is optional preparation, not a prerequisite
for the next milestone. If pursued later, it still needs native command and
observer integration. Do not
transplant stock or third-party AI with hidden knowledge or unqualified resource
allowances. Retain the strict offline/no-GUI boundary below.

Hold/Win must account for available units AND buildings, starting cash, genuine
income and the approved permanent reward families. Implemented item effects and
copies present in the actual seed take precedence over brainstormed effects or
configured caps. Useful-only optional powers cannot establish required access.

## Intended Result

Build a coherent, offline mission-rules candidate that can explain **what this general can field, how its base keeps working, and how it can finish**. Repair the Hold/Win mismatch and generate fresh progression under the new rules. Do not merely repair the old Boolean lists or invent a universal money floor.

This is an implementation plan, not an implementation receipt or gameplay approval. No game, simulation, browser, GUI, AP server, deployment or playtest-file replacement is part of Sol's work.

Work in `C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP`, branch `codex/ap-framework-main-integration`. Preserve `C:\Users\Matt\.codex\worktrees\46e5\GeneralsAP` and both dirty trees. Do not create another branch, merge wholesale, reset, clean or commit unrelated work.

## Independent Design Basis

The earlier Pro review diagnosed the current implementation. Matthew clarified that the main request was **creative rule design**, without steering the reviewer toward our preferred answer.

A fresh Pro conversation therefore received only `01-DESIGN-AND-SYSTEM-FACTS.md` and an open design brief. It did not receive the current algorithm, failed-seed diagnosis, previous review or a preferred model. Pro compared Boolean recipes, scores, separate thresholds, complete army plans and a general optimizer. It independently chose **a small portfolio of complete army plans, checked against actual resources**.

- Creative design: https://chatgpt.com/c/6af22ce3-915c-83ea-8644-a59f8fdb22e9
- Earlier implementation challenge: https://chatgpt.com/c/6af22528-259c-83ea-85e1-d93ccd3fd00f
- Complete captured design: `C:\Users\Matt\Documents\Codex\2026-11-09\mission-threshold-independent-review\PRO-CREATIVE-DESIGN.txt`
- Exact brief and cited links: adjacent `PRO-CREATIVE-BRIEF.txt` and `PRO-CREATIVE-SOURCES.json`.
- Recovered owner decisions: `Mission-Logic-Decision-Recovery-2026-11-09.md` in this directory.

Use the creative design for the proposed rules and the earlier review for regression cases. Neither is measured game evidence. The choices below are proposed candidate design, not retroactive owner approval of balance thresholds.

Matthew subsequently required testing that does not depend primarily on him playing or watching. Pro independently compared testing methods in the same design conversation. Its captured addendum is `PRO-AUTOMATED-TESTING.txt`, with the exact request and source links in adjacent files. The automated testing workstream below supersedes any implication that Matthew must execute the routine qualification cases himself. It is still a proposal, not an existing autonomous player or a launch authorization.

## Chosen Design

### Hold Means a Working Base, Not Bare Survival

A same-general plan must establish legal production and income, handle the relevant pressure, replace its expected losses and still complete a meaningful next investment. Examples are another core combat unit, a necessary second producer or a real income improvement. A token cheap purchase does not prove productive capacity.

### Win Continues the Same Plan

Win uses the bank, remaining supplies, surviving force, built structures, queues and defensive obligations left by Hold. Add a concrete way to reach and destroy the actual objectives, with the required detection, transport, range, power disruption or rebuilding cleanup. Defense and attack cannot spend the same money or use the same troops in two places.

### What Changes Access

Money can fund an otherwise unaffordable opening or replacement batch. Production can meet a real opening, replacement or exposed-operation deadline. Another paid producer can sometimes replace a production bonus. An applicable upgrade can support an explicitly reviewed smaller or more resilient army. Extra money never supplies a missing native unit, detector, promotion or objective-access method.

No mandatory buff count, universal buildup deadline, permanent-income mandate, generic combat-power score, army optimizer or mixed-army combat simulator. A finite supply field may fund a finite complete mission. Ordinary-speed routes remain valid when they work.

## Preserve the Existing Game

- Keep all current YAML values/defaults, $3,000 playtest starting cash, selected Air Force/Tank/Toxin generals, grouped unlocks and no traps.
- Keep the current 31-location playtest scope, 22 core items and nine optional copies. Do not add money items, locations, precollection or traps to rescue generation. Classification may change only where an item is actually used by a new access rule; do not change its ID, quantity or effect.
- Keep all camp roots, IDs, compositions, placements, radii, weaknesses, combat profiles, ranks, protections, no-leveling policy and AI. There is no camp rebalance or native targeting work here.
- Easy retains its own counter rule and no Hold gate. Medium adds same-general Hold. Hard adds same-general Win capability, not a previously earned victory check. Do not add a new camp-sortie budget gate.
- Retain separate promotion requirements, native general restrictions and useful-only promotion behavior. Combat-lab exclusions do not ban legal mission units.
- Seven shuffled medals admit Boss; natural Boss victory completes the world. Neither receiving a medal nor clearing a camp synthesizes a mission victory.
- Existing rooms, earned checks, item receipts, saves, old packages and results remain byte-for-byte historical records. New rules require a fresh candidate and seed identity, never an in-place reinterpretation of the played room.

## Bounded Data and Calculation Contract

### Three Kinds of Data

1. **Mechanical facts:** exact loaded templates, permissions, physical prerequisites, prices, native work, power, capacities, sciences, upgrades, starting objects and income mechanisms.
2. **Mission facts:** native objectives, pressure sources/triggers, relevant sectors, supplies and restrictions.
3. **Plan estimates:** finite force quantities, assignments, opening order, estimated losses, collection placement and objective steps.

Every consequential estimate has its basis, confidence and source reference. Use `source_fact`, `reviewed_estimate` and `observed_in_loaded_mod`; do not call menu legality tactical proof. Missing native legality fails closed. Uncertain collection or tactical quantities can be explicit reviewed estimates in labelled playtest mode. Missing a harmless exact timestamp must not trigger a new measurement project.

### Small Plans, Not a General Scheduling Engine

Represent finite, explicitly authored opening/order variants. Replay their actions and income through a deterministic calculator; do not search arbitrary armies, implement pathfinding or simulate combat. Prefer sequential phases with only the concurrency actually used by a selected plan. Expand existing native prerequisites; do not build an unrelated dependency framework.

Actions cover construction, paid production, collection activation, replacement/repair and objective transitions. An action names its cost, actual native work, occupied producer/builder, prerequisites, relevant sector and resulting assets. Record purchase costs when ordered, not when finished. Two jobs cannot occupy the same queue or builder simultaneously.

For each payment checkpoint:

```text
bank = starting_cash + deposited_income - purchases
bank >= remaining_required_buffer

reported_starting_cash_needed = max(checkpoint_spending
                                   - checkpoint_income
                                   + checkpoint_buffer)
```

This derives a threshold for that plan, not for every army on that mission. Recalculate deposits/checkpoints when speed, discounts, opening order or income activation changes. A positive final bank cannot finance an earlier deficit.

Use existing `RewardPolicy.benefit` and source-backed cost rules:

```text
benefit = min(received_copies * configured_step, configured_cap)
starting_cash = resolved_native_or_custom_cash + starting_money_benefit
production_speed = 1 + production_benefit / 100
unit_price = ceil(actual_general_price * (1 - eligible_discount / 100))
```

Disabled families contribute zero. Only copies actually in the inventory count, and pool feasibility uses only copies actually present in the seed. Custom cash replaces native cash. No future delivery is assumed. Do not use Combat Lab's cheapest-equivalent pricing or army budgets.

Collection needs a legal, paid setup, real collectors, a chosen plausible location and finite supply stock. No income before the first deposit. Oil needs a real capture route. Markets, Drop Zones and Hackers need legal funded startup. AP-free upgrades incur no fictional research purchase or queue time, but do not grant units or unrelated prerequisites.

### Explicit Draft Conventions

These are Pro's initial **tuning proposals**, isolated in the proposed rules, not changes to game stats:

- Examine two representative pressure recurrences and relevant one-off events to establish productive recovery. This creates no gameplay survival timer. Missions without a recurring pattern use their actual relevant pressure sequence instead.
- Where loss information is absent, begin by budgeting one primary combat-unit replacement per representative recurrence, including genuinely lost cargo. Record the uncertainty; override it for obvious burst, air, infantry or strike differences. Do not double-charge it again in the reserve.
- For unmeasured collection, budget 80% of the mechanically estimated rate, with startup/first-payment delay separate. This is not 80% of an invented flat dollars-per-minute number.
- Require an explicit next useful investment while maintaining defense. Win must retain the resulting resources and obligations.

Do not turn these conventions into claims of measured reliability. If a reasonable uncertainty interval changes access, report that boundary and the smallest later observation needed.

### Output and Versioning

Return an explainable result: status, general, mission, plan/variant ID, missing permissions, resource bottleneck, minimum cash or production condition, Hold end state and evidence basis. Failed and unresolved candidates remain distinguishable; neither fabricates access.

Keep existing authored-source bytes and its schema-2/3 readers intact. Add an AP-side, versioned `missionRules` section to a **new derived candidate bundle**, rather than rewriting the protected Foundry export or adding app work. Bind it to the input source hash and loaded-mechanics hashes; the enclosing bundle/package hash includes the new section. Reject unknown versions or mismatched hashes; never fall back to old unit-list rules after a new policy fails.

Use the existing APWorld packaging path to carry this section. Keep slot-data version 3 and existing runtime spawning semantics. Do not invent a new native permission protocol: these are AP access rules. Bind the policy hash to the AP package/generation report and fresh seed identity. Test actual bridge parsing of the resulting slot data; alter native/bridge readers only if a concrete consumed-field incompatibility requires it, not preemptively.

Strict mode still accepts only registered qualified evidence. Labelled playtest mode accepts explicitly admitted reviewed estimates. The meanings and resource calculations are shared; evidence admission differs. Legacy data remains readable and identifiable, not silently upgraded into a new plan.

## Starting Army Proposals

These are draft **mission forces**, not new camp defenders, combat-test army counts or universal minimums. Adapt to the mission threats and actual general costs.

| General | Initial Hold family | Deliberate alternatives |
|---|---|---|
| Air Force | 3 Humvees, 9 separately available Missile Defenders, 1 Ambulance, baseline Rangers where needed | A separately costed aircraft-supported opening; more modest barracks/static alternatives only where defensible |
| Tank | 4 Battlemasters and 3 Gattling Tanks | More air cover where needed; Dragon or detector support for the actual mission |
| Toxin | 6 Scorpions and 3 Quads | A separate 4-Scorpion variant with Scorpion Rockets, only when owned and tactically credible |

The Toxin and Tank vehicle families deliberately avoid making rocket infantry universal. Neither passes solely because these units are unlocked. Price and schedule the opening, losses and actual mission response. No generic percentage damage credit for upgrades; use explicit variants.

## Mission Proposals to Author

Cover Normal difficulty and all **21 legal pairs** for the current three generals. Supply one primary Hold-to-Win proposal per legal pair, plus the few useful substitutions. Unsupported pairs stay visibly unresolved; do not invent a route to satisfy a coverage count. The other six generals are a later content expansion, not guessed menus.

| Mission | Hold job | Additional Win job |
|---|---|---|
| Air Force | Protect working collection/production from air and transport-delivered pressure; allocate Gattlings/Quads to the economy | Retain air cover during a ground or strike advance through the actual defenses and objectives |
| Laser | Defend against ground pressure without treating intact laser defenses as an opening target | Separate ranged dismantling, a real power-disruption assault, and a supported direct breach; Tank has no invented artillery |
| Superweapons | Keep essential functions separated or recoverable through relevant air/special strikes | Reach every separated objective via a legal air, transport, firing-position or superweapon operation |
| Tank | Meet armor and supporting pressure with funded replacement capacity; test vehicle alternatives without RPGs | Protected advance or supported armored breakthrough that suppresses production and completes objectives |
| Nuke | Pre-empt, disperse or fund recovery from actual armor/artillery/nuclear pressure | Resolve the nuclear schedule and objective sequence; include lost production/rebuilding where applicable |
| Stealth | Protect collection from hidden raids/ambushes with coverage assigned to relevant sectors | Detection during the advance and actual hidden-target/hole cleanup; a home detector cannot also escort remotely |
| Toxin | Protected mobile firepower plus an appropriate garrison/toxin response | Sustained structure/hole cleanup and resolution of the real SCUD-related threat |
| Boss | Mixed defense and funded recovery against relevant conditional attacks and strikes | Staged natural victory while defending or causally eliminating home threats; secondary economy only when needed |

Do not turn construction-enable timers into attack-free windows, mission names into blanket requirements, or every possible enemy branch into simultaneous pressure. Owning a building item does not force construction or trigger its scripted attack.

## Sol Work Sequence

### 1. Freeze Inputs and Add the Semantic Regression

Record current Git/submodule status and back up exact dirty bytes of files to be edited. Hash settings, authored exports, registries, played bundle/profile, inventory, placements, combat evidence and ledgers. Use a fresh output directory; outputs must refuse replacement.

Add the actual post-Easy inventory and old 31 placements as a negative fixture. With the **old alternatives unchanged**, corrected Win must be false wherever Hold is false. Share the same-general Hold-in-Win composition between `authoring_playtest.py` and `foundry_missions.py`; do not route playtest through the empty strict registry.

Report the unchanged placement's resulting lock, not a successful repair. This test freezes the distinction between the old bad model and any later proposed route.

### 2. Extract Only the Needed Mechanical Facts

Reuse `archipelago_generate_shared_units.inspect`, `archipelago_audit_opening_money.py`, existing build facts, mission-script reports and effective override handling. Extract the proposed armies' prerequisite closure, real producer/build costs and work, relevant upgrades, power, cargo and income setup. Resolve the ordinary/Combat Chinook distinction and source-backed starting assets.

Use exact per-general costs, not lab equivalents. Read available pinned data; do not install tools or start a game to obtain missing values. Clearly identify any fact still missing.

Deliver a small, hashed mechanical table and the initial mission-plan JSON. Keep these in a separate proposal/candidate path, never overwrite authored exports or historical evidence.

### 3. Implement the Bounded Calculator

Add one pure AP-side `mission_readiness.py` module containing the minimal types, validation and evaluator; split it only if the implementation actually benefits. Use the existing ownership/science adapters and reward policy. Keep a count callback separate from Boolean `has` so progressive copies work correctly. Do not add a general solver, new runner or UI.

Implement fixed opening variants, cash checkpoints, finite deposited income, queue/builder occupancy, power, expected losses, productive Hold and coherent Win continuation. Respect actual native restrictions and separate promotions. Missing mechanics fail closed; tactical estimates require explicit playtest admission.

Use Pro's financial examples only as **synthetic arithmetic tests**, not gameplay defaults: the $5,400 illustrative opening needs five default $500 increments from $3,000; 160 seconds of work fits a synthetic 145-second window at 1.25x but not 1.10x; a paid second producer can substitute when both cash and builder scheduling permit it. Preserve exact boundary tests and per-purchase discount rounding.

### 4. Author and Connect the Creative Rules

Populate the 21 legal-pair proposal table from the eight mission jobs above. Use shared openings/mechanics, finite army variants and concrete objective steps. Prioritize Toxin-on-Tank without RPGs and a plausible Tank vehicle route, but do not stop after opening only one Medium camp. Finish the path to all required mission victories and Boss in the proposed candidate.

For each route, document the spending/production constraint that actually changes access. Where ordinary production and native cash/income suffice, retain a zero-buff alternative. Where a promotion, power or upgrade is needed, prove its availability under the selected policy. Useful-only powers never make canonical access true, even in an OR branch.

Update `rules.py` to use the same mission result for victory rules, Medium/Hard gates and reports, retaining one general around the entire conjunction. Stop mechanically stamping all 99 old rows reviewed in `archipelago_mission_candidate.py`; old rows may be design leads, not admission authority. Remove the rigid count-of-99 assumption in the new path.

Use `money_status`/existing benefit logic for starting cash rather than the current cash-only playtest helper. Do not alter the safe-opening facts to hide a deficit. If a Command Center sale is used, it must be a distinct verified legal opening with a one-time refund and its lost capabilities accounted for; it is not a default hidden rescue.

In parallel with calculator/data work, implement the offline preparation portion of **Automated Mission Testing** below. The first automation deliverable is one bounded Toxin-on-Tank opening controller and independently tested recording/analysis, not a request for Matthew to play all 21 routes or a project to build a general RTS AI.

### 5. Validate Pool, Progression and Compatibility

Reuse the current candidate generator and packager, extending them narrowly for an explicit rules file and new output directory. No second generation framework.

Before fill, use the actual pool to determine attainable effects and logical item classifications. Every item referenced by canonical access, including optional OR shortcuts, must be progression. Disabled or omitted families cannot satisfy a rule. A configured cap never supplies imaginary copies. No changes to quantities/options to make this phase pass.

Then perform normal restrictive generation and trace the full progression frontier with a supporting general/plan at each newly reachable location. Use AP's global completion/accessibility sweep, not a local-slot-only assumption. Preserve all 31 real IDs, 24 camp roots and seven shuffled mission victories; Boss's locked goal event is not a new filler location.

Keep the original played placements as a diagnostic fixture. Generate a **fresh** seed under corrected rules; do not manually relocate Rocket Infantry, force a reward order or patch the existing room. If the new model still cannot support completion with the unchanged pool/settings, deliver the exact remaining obstruction instead of weakening requirements or repeatedly rolling seeds until one looks good.

Run at most three recorded deterministic headless generation cases after semantic tests pass, plus a small inert two-slot remote-frontier fixture. Preserve failed attempts. Package the APWorld and verify resulting slot data through the actual offline bridge handler. No AP server, native game, GUI or repeated native rebuild is needed for AP-only rule changes.

### 6. Independent Acceptance and Handoff

Review resulting data and actual CollectionState behavior, not source-text matches alone. Rehash all protected inputs. Deliver the proposed plan catalog, source facts, calculation traces, fixed-regression report, generated seed or explicit generation blocker, isolated APWorld/package, unchanged-settings report and the smallest later gameplay check list.

If delegated at implementation time, freeze interfaces first and give exclusive ownership: one Sol worker owns mechanical/mission proposal data, another owns calculator/tests, and the coordinator owns `rules.py`, candidate generation and package integration. A verifier does not edit those files concurrently. This planning task itself starts no implementation agents.

## Required Offline Tests

- Win implies Hold for the same general in both modes. A different general's defense, counters, technology or money route cannot be borrowed.
- The exact old inventory/alternatives reproduce the old contradiction before the fix and the old seed's stall after it. New profiles get separate tests; they cannot erase this regression fixture.
- Toxin's proposed vehicle Hold does not automatically imply Win. A finishing extension that overspends, needs missing technology or reuses home defenders fails.
- Missing unit, producer, technology, power, upgrade, passenger permission or separate promotion prevents the dependent action. Baseline ordinary collectors remain available.
- Custom versus native opening, capped starting-money increments, actual pool counts, disabled benefits, 1.25x production, category-specific discounts and per-unit rounding are exact.
- No deposit before startup, no spending future income, no double use of finite supplies, no imaginary secondary income, no duplicate builder/queue occupancy and no double-charged loss/reserve.
- A higher bank with the wrong army fails. A credible ordinary-speed alternative can pass without buffs. Extra inventory preserves prior alternatives and never forces construction, spending or a larger army.
- Free AP upgrades are not purchased again. Upgrade-specific variants need the actual received effect. Earned science is causal and spends a shared point budget; useful-only powers do not affect reachability.
- Easy stays independent of Hold; Medium and Hard retain counters plus their mission gate. No new camp evidence or Anti-Elite combination is inferred.
- Seven medals admit Boss but do not synthesize victory; natural Boss victory remains the goal.
- Unknown policy version, mismatched source/mechanics hash, malformed/duplicate plan IDs, missing critical facts and stale package rules fail explicitly. Legacy readers remain identifiable; no new-policy fallback to permissive old recipes.
- All-items feasibility alone is insufficient. A global deadlock and a required item behind its own gate fail; an independently progressing remote slot may supply an early item legitimately.
- Thresholds are checked just below/at/above each boundary. Synthetic fixtures are never exported as mission facts or combat evidence.

Use the existing Python environment at `build\archipelago\ap-smoke-venv\Scripts\python.exe`, not a new installation. Existing affected suites include `test_mission_alternatives`, `test_mission_evidence_admission`, `test_foundry_registered_world`, `test_reward_pool_access`, `test_opening_money`, `test_shared_units_cash` and the relevant packaging tests. Add focused readiness and actual-frontier tests. Audit selected tests for headless/no-network behavior; do not invoke broad release scripts that start AP servers or game probes.

## Automated Mission Testing

### The Selected Method

Use existing console checks and valid historical records now. Prepare a small controller that executes a specific army plan through ordinary player commands, paired with an independent passive recorder and outcome analyzer. After separately authorized engine qualification, Sol runs and analyzes the cases. Matthew is not the routine player, timer, observer or log reviewer.

Console tests prove calculation, legality and progression consistency, not unobserved tactical success. Replaying a legitimate recorded command sequence can detect regressions, but identical replays are not independent success trials. Native skirmish/Challenge AI takeover is not the initial proof: its AP compliance, resource allowances and mission behavior have not been qualified. Combat Lab evidence remains single-unit camp evidence, never mission evidence.

The limited controller follows an authored sequence: economy, defense, recovery/replacements, expedition and objectives. It uses state-dependent milestones rather than rigid mouse clicks. Begin with roughly one-second logical-game-time decisions and group orders, not per-frame micro. Normal native unit AI still carries out the orders. Do not revive the custom targeting/movement controllers removed during combat testing.

### Offline Implementation Now

1. Inventory reusable traces and their exact claims. The existing `TankOpeningObservation.h` and `archipelago_report_tank_opening.py` cover starting cash, deliveries, unit identities, permissions/receipt cursor and save/load. They do not already measure complete mission pressure, production queues or tactical adequacy.
2. Extend that recording path compatibly with case-bound money transactions, command acceptance/rejection, build/production starts and completions, queue/builder/power state, relevant health/deaths/ownership, and selected attack/strike/objective transitions. Keep events compact and bounded, with coarse snapshots where events are insufficient. Old records retain their original meaning. Recorder saturation, missing fields or interrupted writes invalidate the affected claim; they cannot silently pass it.
3. Add a narrowly scoped private command adapter using existing file/bridge and native player-command paths. Implement only the actions required by the first opener, then add actions when a selected case needs them. Check native and AP permissions, funds, ownership, technology and sciences exactly as normal play would. Add case/seed/source binding, sequence deduplication and accepted/rejected results; duplicate delivery cannot purchase another unit.
4. Keep this adapter disabled by default and unavailable to ordinary games, camps, other players and production AP network messages. The presence of a server-supplied item or arbitrary file must not enable control. Use the established private-case safeguards; do not introduce a remote command endpoint.
5. Implement the Toxin-on-Tank opener and its state machine against fake clock/state/command fixtures. Test insufficient funds, missing production, rejected orders, duplicated receipts, stalled builds, path/visibility failures and interruption. Compile affected native callers and a private candidate offline; do not execute the GUI engine.
6. Implement a separate analyzer that reads observed engine facts, not the readiness calculator's verdict or the controller's claimed success. Preserve ordinary logs/results and use new case/output directories. No routine video or screenshot polling; concise diagnostics first, short bounded clips only when a later permitted investigation actually requires them.

Only the observer may inspect full engine state. The controller receives owned assets and legitimately visible/detected/remembered information. Observer-only enemy IDs and hidden coordinates cannot drive attacks. Purchases and movement must use the ordinary legal mechanics; AP locks enforced only in UI code must not be bypassed by the adapter.

### Later Engine Qualification, Not Authorized by This Plan

There is no qualified headless Generals runner. Do not equate a hidden window with headless operation or bypass the existing launch guard. Fresh explicit authorization and review of the permitted launch path are prerequisites. Automation can remove the need for Matthew to watch; it does not create permission to take desktop focus or initialize audio in the background.

First qualify the recorder and command adapter on one bounded opener. Check the same fixed command sequence with observation on/off using available state checksums or predeclared state comparisons; instrumentation must not consume RNG or change decisions. Check real AP/native rejection of forbidden commands before trusting tactical results. Reproducibility is a measured property, not an assumption.

Start from the declared mission, real selected inventory and normal seed/AP application path. Buy/build all armies and economy normally. Preserve AI, scripts, stats, supplies, camp configuration and difficulty. No free operating cash, free armies, instant construction, disabled attacks, forced damage or forced victory. Saved checkpoints may save time only when their complete legitimate prefix and matching configuration are preserved. A checkpoint with unexplained units cannot establish feasibility.

### Independent Success Checks

| Claim | Required recorded evidence |
|---|---|
| Protected income | Supply deposits continue through relevant hostile exposure, or recorded interruption and actual recovery; collector losses and resource depletion remain visible |
| Timely buildup | Real payments, completed structures/units and travel precede consequential pressure, including attacks triggered by the controller's construction |
| Recovery | Actual casualties/damage lead to paid replacements or real repairs, including queue time and interrupted collection; if no loss occurs, that recovery claim remains unexercised |
| Productive Hold | Relevant pressure episodes occur or are legitimately prevented/eliminated; essential functions continue/recover and the next useful investment actually completes |
| Defense during attack | Identified home forces keep relevant base functions working while a separate expedition operates away from home |
| Objective access | Real units discover/travel to/damage objectives from legal positions; hidden-state knowledge or a theoretical range circle is not proof |
| Win | The same continuous Hold-to-attack operation reaches native mission victory; no controller flag, injected victory call or expected target checklist substitutes |

Use the proposed two representative pressure episodes where applicable, including consequential one-off strikes/escalations. A trigger never exercised does not prove resilience to it. Legitimate destruction/prevention of the threat can support an alternative causal plan. Do not deliberately alter stats or kill friendly units to manufacture naturally observed losses; such interventions are separate diagnostics, not qualification of normal play.

### Initial Automated Matrix

Use short opening checks before expensive finishes. These are proposed case families, not permission to run them or a requirement to test every inventory.

| Case | Principal question and useful control |
|---|---|
| Toxin on Tank | Can the Scorpion/Quad opening work without RPGs? Compare the nearest real money/production boundary |
| Tank on Air Force | Does collection survive air pressure? Compare a legal lower-air-cover purchase allocation |
| Air Force on Toxin | Does home defense continue during the expedition? Compare deliberate legal overcommitment |
| Toxin on Stealth | Does detection accompany discovery/advance? Compare absent or incorrectly assigned detection |
| Toxin on Superweapons | Can the selected legal operation actually reach separated objectives? |
| Tank on Boss | Do real building-triggered attacks, strike recovery and the full natural victory sequence behave as assumed? |

Choose cases whose uncertainty can change generated access. Change one causal input at a time and use only copies available in the seed. In the current pool there are no Starting Money items: do not invent one for a live boundary check. Keep baseline settings frozen; any distinct configuration experiment must be explicitly labelled and separately authorized, not overwrite defaults.

Negative controls need not lose. Unexpected legitimate success challenges a requirement and can reveal a cheaper route. Do not tune the controller, counts or stats merely to force the expected winner. A failed compliant plan is evidence against that plan, not proof that every human strategy with that inventory fails.

### Evidence, Faults and Stopping

Predeclare inventory, plan/controller version, allowed timing/placement variations, assertions and finite work budget. Classify each run independently as `valid_success`, `plan_failure`, `controller_fault`, `harness_fault`, `not_exercised` or `inconclusive`. Outcome and evidence quality remain separate. A logged failure to issue an affordable required command is a controller fault; a controller that follows its contract but loses is a plan failure. Neither is silently converted to a success or discarded.

One valid success supplies an observed witness. Pro proposes three valid successes across predeclared modest variations for **provisional robustness**, not automatic strict qualification. Identical deterministic replay only checks reproducibility. Any valid tactical failure blocks robustness promotion until resolved. Use RNG variation only when controlled and recorded.

Bound each case to at most six total attempts and two controller revisions, with all failures retained. A substantive revision restarts confirmation counting but does not reset the total attempt budget. Keep development and untouched confirmation runs separate. Stop on setup/engagement faults, invalid intervention, native outcome, demonstrated unrecoverable failure or the declared budget. Budget expiry is inconclusive, not an invented gameplay deadline. Expand beyond the first opener only after adapter/recording qualification passes and the next batch is separately authorized.

Records use the existing manifest/append-only conventions with a distinct `mission_engine` evidence kind: engine/mod/map/script/profile hashes, difficulty, resolved YAML, actual pool/inventory, starting assets, plan/controller versions, variation/RNG provenance, command/event references, independent checks, spending/delivery/loss/replacement/queue metrics, result and contradicted assumptions. Missing required coverage cannot be called accepted evidence. Camp-counter evidence remains separate.

## Completion and Later Play

Offline success means coherent, reproducible **graph completion under explicitly named reviewed estimates**. It does not mean every force is gameplay-qualified or the combined mod has been accepted.

The first later check should be the automated non-RPG Toxin-on-Tank opener described above, after the permitted launch and command/observer qualification. Sol handles routine execution, analysis and diagnosis. Matthew's involvement is launch authorization and any genuine gameplay-policy/acceptable-skill choice exposed by evidence; an optional brief visual spot-check is not the primary test method. Reuse valid evidence, do not repeat the completed opening/save-load milestone, and do not start the combat matrix.

No owner question blocks implementation of this candidate. Ask only if source research demands a change to an established gameplay decision, pool/settings, or a claimed route cannot be supported without one. Stop offline and request fresh launch authorization before any game or foreground test.
