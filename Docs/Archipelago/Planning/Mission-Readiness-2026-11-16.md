# Mission Readiness: Hold and Win

Offline continuation, November 16. Worktree 19f6; preserve 46e5, all settings,
authored source, seeds, results and playtest. No game, GUI, server or combat runs.
Baseline/before bytes: build/archipelago/mission-readiness-20261116-a.

Deliver practical same-general strategies, not a combat score or exact prescribed
build order. Opening establishes income and an appropriate first defense. Hold
keeps income/production usable and can fund reasonable replacement losses. Win
continues that same base into an objective-capable operation with home defense.
Do not rescue an inventory by assuming optional powers or omitted upgrades.

Sequence: reviewed source and mechanical facts; new derived readiness guards;
Tank bottleneck alternatives with finite income and explicit reinforcements;
eight-map threat/route review; real AP ownership and dependency tests; preservation.
New outputs only. No regeneration or reinterpretation of the played seed.

Use derived mission-rules version 3 for the stronger explicit sustain contract;
versions 1 and 2 retain their exact historical evaluation. Slot data stays v3 and
authored source formats stay unchanged. Old readers must reject new mission rules
rather than silently ignore their sustain/reinforcement requirements.

Sustain checks are accounting, not combat simulation: actual collectors and supply
quota, completed producers, legal replacements, native prices and available queue
work. Threat assessments and objective methods remain separately reviewed facts
or estimates. No universal wave count, mandatory artillery, economy floor, or
invented safe construction timer. Owning extra items never forces construction.

Strict qualification registries remain unchanged. New practical approaches are
explicitly provisional; an unresolved mission stays blocked. Do not change camps,
reward counts, items, cash, upgrades or placements to obtain a passing report.

## Implemented

- New derived rules v3 check completed producers, protected collectors, a finite
  shared supply stock, a priced replacement bundle and available production work
  at Hold and throughout the objective operation. Four Workers cannot each claim
  the same entire depot. Alternative strategies may use that depot independently.
- Reserves use actual deposited cash. Faster owned production may wait for real
  deposits, but never cross a declared pressure deadline. No future-income loan.
- Starting reinforcements require the selected seed policy, exact owned copies,
  general and normal unit permissions. Their contribution is not a unit unlock.
  Actual AP mission/camp checks and progression explanations now forward that
  policy and the per-general item settings. Wrong-general research cannot count.
- A home force cannot also be the assault force. Home defense may be released
  only after an explicitly named, completed threat-removal objective, not a prose
  claim that the base is safe. The new Tank examples conservatively retain it.
- Native Strategy Center prerequisites correctly allow War Factory OR Airfield.
  The inspected closure contains 25 templates with zero unresolved native facts.
- Air Force recovery includes the actual retail AFG_ supply Chinook, its $950
  price and Supply Center queue. Its native always-unlocked economy permission is
  source-hash bound, not a guessed combat alias or a new AP item.

## Tank Approaches

These are reviewed, provisional strategies, not observed mission clears. Their
quantities are one affordable example, not mandatory player build orders or a
claim that every smaller army fails. All use the unchanged $3,000 setting and one
real $30,000 near-home warehouse, without assumed discounts or Production copies.

| Approach | Opening | Hold and attack |
| --- | --- | --- |
| Toxin, paid screen | Incremental 4 RPGs and 4 Rebels | Develop Scorpions/Quads; retain 4 Scorpions, 3 Quads, 4 RPGs and 4 Rebels at home. Attack with 6 Buggies, 4 Scorpions and 2 Quads. |
| Toxin, reinforced vehicles | Own 2 Starting Scorpion and 1 Starting Quad copies, plus their unlock/building permissions | No RPG requirement. Retain 4 Scorpions, 3 Quads and 4 Rebels. Same independently funded Buggy operation. |
| Air Force, reinforced screen | Own 2 Starting Missile Defender and 2 Starting Ranger copies, plus normal permissions | Retain 6 MDs, 4 Rangers, 2 Humvees and an Ambulance. Attack with 4 Tomahawks, 3 Humvees, 6 MDs, 2 Rangers and an Ambulance. |

The examples pay for initial losses and two later replacement bundles while
developing. They also retain a further recovery reserve: $1,600 for Toxin, $2,575
for Air Force including a replacement collector. Home and attack forces are
separate. The slow, conservative purchase examples spend $28,450, $25,350 and
$26,975 respectively. Those are total example expenditures, NOT starting money
requirements or new camp-testing budgets.

Win requires actual artillery permission and a physically built Palace/Strategy
Center, protected by the same general's army. No Scorpion Rockets, promoted SCUDs,
optional powers or automatic medal/victory grants are credited. The example must
deal with ongoing native pressure and prioritize enemy production/builders and
possible Nuclear Missile sites. Tactical force adequacy, collection disruption
and the ability to execute that operation remain consequential estimates.

The complete pack contains reinforcement alternatives; those require an opt-in
reinforcement policy in a future seed. Nothing enabled that option in an existing
seed. The nonreinforced Toxin approach also works with the policy absent. The
unreinforced Air Force opening is still unresolved; its earlier thin-margin
purchase example has NOT been relabeled as dependable.

## Remaining Missions

The new eight-map report retains actual victory/pressure scripts and all 65 legal
all-nine combinations (21 for the historical Air Force/Tank/Toxin selection).
It does not convert suggestions into admitted rules. Remaining work is specific:

| Mission | Consequential missing review |
| --- | --- |
| Air Force | Fund collection and AA defense against its actual air pressure, then a supported ground advance. |
| Toxin | Fund protected collection and a cloud/garrison-safe operation; do not invent toxin immunity. |
| Laser | Price the screen and protected artillery approach; inspect construction triggers separately from item ownership. |
| Nuke | Review native launch/production triggers and a mobile priority-strike operation with continuing defense. |
| Stealth | Prove the owned detection method and operations against BOTH hostile build-facility owners. |
| Superweapons | Fund an answer to EMP/air pressure and reach separated objectives; legal mission aircraft are not banned by lab exclusions. |
| Boss | Seven medals only admit the map. Fund the actual five production/builder target types and staged native threats. |

Until those approaches exist, the pack is not a connected world and no fresh seed
was generated. The historical 31-check preset also still names retired Building
Repairs rewards. Resolving that future pool is separate; this task did not replace
them, add checks, enable rewards, or reinterpret the played room.

## Offline Verification

Final outputs: `build/archipelago/mission-readiness-20261116-a/proposals-g/`.
`mission-rules-v3.json` and `content.provisional.json` bind the unchanged authored
source and combat profile; `accounting-report.json` lists exact declared test
inventories, stages, spending and reserves. `eight-map-review.json` keeps source
conditions and unresolved route work. These are not an installed package.

The focused suite covers real AP CollectionState inventory, wrong general,
missing unit/building/technology, separate promotions, reinforcement copies,
per-general research, finite stocks, occupied collectors/queues, losses, home vs
attack accounting, release after objectives, malformed input, monotonic inventory,
strict qualification and unchanged v1/v2 behavior. New source-dependent tests
require local preserved review artifacts; portable synthetic tests run separately.
Failed/intermediate receipts remain in the fresh task directory.

Final result: **119 tests passed** in `checks-g`; all three declared scenarios
passed Opening/Hold/Win accounting and actual AP permission checks. No live
acceptance is implied. `preservation-final.json` rechecked 17,541 baseline files:
only the five backed-up implementation files changed, with no unexpected changes
or backup failures. All 8,481 authoring-worktree files and 233 integration Data
files in that baseline were unchanged; all eight reviewed map hashes matched.
Ignored historical seeds/results/runtime folders were never write targets. The
receipt explicitly distinguishes that from a complete pre-task ignored-file hash
baseline. No native code, played package, combat profile or authored file changed.

Example headless preparation command (fresh `--out` required):

```powershell
build/archipelago/ap-smoke-venv/Scripts/python.exe scripts/archipelago_prepare_mission_readiness.py `
  --content build/archipelago/medium-placement-tank-check-20261108-a/candidate/content.json `
  --ledger build/archipelago/mission-readiness-20261116-a/native-ledger-r2.json `
  --opening build/archipelago/mission-readiness-v2-placement-20261109-a/toxin-opening.reviewed-v2-r2.json `
  --decoded build/archipelago/mission-readiness-v2-20261109-a/content/decoded-mission-sources.json `
  --out <new-directory>
```

Use the existing owned console worker for bounded execution. The preparation
entry point cannot launch anything. No native rebuild was needed for these
Python-only mission rules; source/slot-data versions and combat behavior stay put.
