# Hold/Win Offline Checkpoint

November 9, 2026. Worktree: `codex/ap-framework-main-integration` (`19f6`).
This is an implementation checkpoint, not a finished seed or gameplay receipt.

Later clarification and Pro recommendations are recorded in
`Hold-Win-Player-Readiness-Pro-Review-2026-11-09.md`. In-game testing AI is now
optional. The earlier remaining-work list below records that implementation
checkpoint; it must not make AI or all 21 pairings a prerequisite for a useful
connected provisional seed. No code was changed by the follow-up consultation.

## Owner Clarification

Hold and Win depend on the actual units and buildings available to one general,
starting money, continuing income and the approved permanent AP rewards. Merely
owning counters is not enough. Matthew wants routine tests not to depend on him
playing or watching; he subsequently clarified that an actual mission-playing AI
is optional.

Keep the small complete-army-plan design. Do not turn this into a generic combat
score, full economy simulator, universal cash floor or fixed mandatory buff count.
Mission rules remain independent of camp counter measurements.

## Completed This Pass

- Corrected the playtest composition so Win requires Hold on the same general,
  using the same stage-composition helper as strict mission rules. Native mission
  restrictions remain in force. Seven medals still admit Boss, not mission Win.
- Replayed the saved post-Easy inventory against the unchanged old catalog:
  three old Win rows passed despite failing Hold. The corrected legacy catalog
  still locks that inventory. This is a reproduced defect, NOT a repaired seed.
- Added a pure, bounded mission-plan calculator: one wallet, finite actual
  deposits, actual item counts, paid production, occupied queues/builders, power,
  physical prerequisites, separate promotions, estimated casualties, replacements,
  a useful next investment and continuing Hold-to-Win asset assignments.
- Reserved collection workers separately from builders/defenders. A worker cannot
  fund income while simultaneously constructing a building. Destroyed collectors
  cannot continue depositing imaginary income. Home and attack troops are separate.
- Connected version-1 derived `missionRules` to bundle validation, playtest access
  and economic-item classification. Unsupported versions/hashes never fall back
  to the old lists. Strict evidence admission remains unchanged and empty.
- Changed the candidate helper to require an explicit rules file and preserve the
  saved source exactly. Removed automatic admission of all 99 old proposal rows.
  Existing saved-source readers are unchanged. No historical package was rebuilt.
- Extracted the initial armies' prerequisite closure from the loaded retail and
  private loose definitions: 24 templates, no unresolved extraction facts within
  that limited closure. Native costs, not Combat Lab equivalent prices, are used.
- Added an offline mission-player decision core and fake-state tests. It waits
  for legitimate permissions, money, idle owned producers and valid placements;
  acknowledges orders once and requires their appearance in ordinary state. It
  can replenish lost units without claiming that a ready army proves Hold/Win.

The new calculator is intentionally opt-in through a derived bundle. No new
real-map plan has been admitted yet, no fresh seed has been generated, and the
played room has not been reinterpreted under new rules.

## Money and Rewards

The calculator considers only copies actually owned. The current 31-check pool
does NOT contain Starting Money, Infantry Discount or Aircraft Discount, even
though those families are configurable. A configured cap is not an inventory.

| Item or mechanism | How it may affect a mission plan |
|---|---|
| Unit unlocks and grouped/individual modes | Exact same-general usable unit, with its native producer, technology and separate promotion. No borrowing another faction's army. |
| Building permissions | Permission is not a free or already-built structure. Charge its native price and builder time, and account for power and prerequisite structures. |
| Custom/native starting cash | Custom cash replaces native cash, never adds to it. Unknown native cash remains unresolved. |
| Progressive Starting Money | Actual capped received increments only. No unreceived money or removed Supply Cache item. |
| Progressive Production | Changes work/queue timing, not unit strength, affordability or missing technology. A paid second producer is a distinct possible plan, not free parallel capacity. |
| Infantry/Vehicle/Aircraft Discount | Per-purchase native-general price and existing capped discount, rounded per unit. Does not discount buildings or grant units. |
| Building Repairs | Can improve an explicitly budgeted building-repair job; does not repair instantly or provide troop replacements. |
| Capture Training | Shortens an otherwise legal capture task. It does not grant Capture Building, an eligible infantry unit or ownership of a distant oil derrick. |
| Free upgrade items | Require an explicit applicable army variant. They do not grant the unit or justify a generic damage score. Required shortcuts must be progression-classified. |
| Optional promotions/powers/passives | Remain useful-only and cannot establish required access. Cash Bounty, summons and strike powers are not assumed income or mandatory answers. |
| Supplies/oil/Hackers/Markets/Drop Zones | Need a legal funded setup and map-specific collection/ownership assumptions. Count finite supply stock and first deposits; no invented flat universal income. Unsupported permission/effect bindings stay unresolved. |
| Production/Radar traps | The current seed still has no traps. Their saved sequential timing and native effects are unchanged. Future trap-enabled plans need their own bounded pressure treatment, not imaginary compensation. |
| Proposed but unimplemented economy/debuff effects | Keep visible as future work. Never credit an effect merely because it was brainstormed. No new items, copies, settings or filler were added in this pass. |

If an economic item or upgrade changes a required rule, AP must classify it as
progression, even when it is one optional OR shortcut. Useful-only promotions
are expressly excluded instead of being silently promoted. This does not change
the current pool's counts or force a particular reward order.

The extracted initial-army prices are $5,800 Air Force (3 Humvees, 9 Missile
Defenders, 1 Ambulance), $4,900 Tank (4 Battlemasters, 3 Gattlings), and $6,150
Toxin (6 Scorpions, 3 Quads). These EXCLUDE buildings, collectors, replacements,
travel and ongoing defense. They are starting proposals, not universal minimums
or successful mission observations.

## AI Research and Decision

Primary-source leads inspected offline; source snapshots and commit/hash pins
are in `build/archipelago/hold-win-ai-20261109-a/research/`.

- [EA native source](https://github.com/electronicarts/CnC_Generals_Zero_Hour):
  existing production work orders, AI team support and ordinary player command
  processing are the closest compatible integration points.
- [djamic co-op AI](https://github.com/djamic/GeneralsGameCode/blob/main/AI_HANDOVER.md),
  commit `18f6e3c88bc4bb669498f00860571daf673963b4`: useful human-side building and
  army-control research. Its `assessGlobalThreat()` scans all enemy team members
  without a visibility check. Do not import that hidden knowledge into AP tests.
  Its source also enables automatic purchasing policies not bound to AP ownership.
- [Reforged](https://github.com/olcayseygan/CnCGeneralsZH-Reforged/), commit
  `61dbc593fb4eecb7af891b80c4c491c3ad2b791d`: reports automated skirmish testing,
  but its x64/DX11 engine and test scripts are not qualified for this native AP
  build or General Challenge. Do not install/run it or call its claims local proof.
- [Thrax Edition](https://github.com/philb12312/GeneralsZH_Thrax_Edition): allied
  skirmish orders and Challenge changes are research leads, not a ready AP player.

Use an AP-aware mission player on the existing engine, through ordinary commands.
Keep native targeting. Start with Toxin-on-Tank, then extend the same player to
other reviewed army plans; do not replace the local human player with stock
skirmish AI wholesale. Observe only owned/visible knowledge for decisions; a
separate recorder may inspect hidden state for diagnosis, never for bot targeting.

`scripts/archipelago_mission_player.py` is ONLY the offline decision core, not an
in-game AI. Its finite opener purchases a supply stash, maintains six total
Workers, an Arms Dealer, six Scorpions and three Quads. It still needs native
collection assignments, construction/production command submission, observation
binding and later defense/attack behavior. Six Workers means six total people,
not six collectors plus a free builder. No fake army or operating money is granted.

The existing `TankOpeningObservation.h`/reporter remains passive and unchanged.
It does not yet observe the full mission-player contract or certify Hold/Win.
There is still no qualified headless engine runner. No launch guard was changed.

## Verification and Limitations

Outputs: `build/archipelago/hold-win-ai-20261109-a/`.

- `saved-frontier.json`: actual saved-inventory regression; no state writes.
- `native-ledger.json`: loaded source facts and native army prices.
- `focused-tests-final.log`, `collector-tests.log`,
  `packaging-player-tests.log`: focused Python and actual isolated AP package/world
  checks. These are not simulations or live mission evidence.
- 100 distinct focused tests passed across the affected suites: 84 resource,
  access, admission and content checks; nine mission-player checks; two derived
  candidate checks; five actual registered-world/package checks. Dependency-
  affected calculator/package tests were rerun after worker-allocation changes.
- `preservation.json`: 93 protected inputs unchanged; three deliberately edited
  source files identified separately. All 85 pinned Data files and all 13 played
  package input pins match. Of 848 backed-up dirty files, only 11 integration
  code/doc/test files changed; 240 authoring files and both Foundry submodules'
  69 backed-up files are unchanged. New implementation files are separate.
- The first wider test pass exposed outdated tests expecting Anti-Elite to be
  proved by a single-unit trial, an illegal Air-Force-on-Air-Force fixture, and a
  native-money test selecting Tank's own mission. Updated those assertions and
  fixtures to the already established restrictions; no production rule was loosened.
  The initial queue test also requested two units but checked only one; corrected
  its required force. Initial read-only extraction attempts failed on path/optional
  general fields, with no output replacement or input mutation.

The calculator handles DECLARED finite purchases, deposits and tasks. It does
not yet establish actual collection travel, building placement/movement, hostile
pressure, tactical losses, aircraft operation or objective access. Work estimates
use conservative whole-frame rounding and full power; multi-factory native bonuses
and other unmodeled native modifiers need explicit treatment before boundary proof.
Capture/repair work tests are arithmetic fixtures, not proof of a real captured
income source or repaired base. Do not admit synthetic fixtures as real routes.

## Remaining Work, In Order

1. Bind map-specific supply setup/travel/stock and pressure assumptions, then
   complete the 21 legal Hold-to-Win route proposals with funded defense and
   objective operations. Keep unsupported branches visible, especially separated
   Superweapons objectives, Boss pressure and useful-only required-power conflicts.
2. Produce an explicit derived rules pack. Run restrictive generation/frontier
   checks on the unchanged 31-check pool; never move Rocket Infantry by hand,
   precollect a solution or admit all old rows to manufacture completion.
3. Wire the tested decision core to private native ordinary-command and passive
   observation hooks. Qualify permissions, queue acknowledgments, collection,
   behavior and independent outcomes offline before any authorized engine test.
4. Only after fresh foreground authorization, qualify one bounded native opener.
   Reuse the completed opening/income/save-load milestone; do not replay it as
   another purported Hold/Win test or start the full combat matrix.

No user gameplay decision is required to continue these offline tasks. This pass
does not claim the entire Sol plan complete, an autonomous mission win, a newly
completable seed, a native candidate build, an installation or gameplay acceptance.
