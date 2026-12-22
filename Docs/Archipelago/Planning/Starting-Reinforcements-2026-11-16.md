# Permanent Starting Reinforcements

Approved implementation, November 16. Integration worktree 19f6; authoring
worktree 46e5 is preserved. Offline only: no game, GUI, server or installation.
Baseline and exact source backups: build/archipelago/starting-reinforcements-20261116-a.

Implement the proposed 82 general/unit permissions and maximum 155 copies.
One copy grants one starting root, with native children, never another AP check.
Infantry limits are four, ordinary combat vehicles two, other units one.
No extra upgrades, salvage, veterancy, power or combat-stat changes are granted.
Reinforcements are opt-in for new seeds, independently general-specific in all
unit/research modes. Preserve old serialized policies and old seed behavior.
An explicitly configured smaller pool is allowed; never silently trim a pool
to force generation or change camp rewards. Selection is fixed in the contract.

Sequence: protected baseline; fixed catalog and new contract; AP ownership/pool;
bridge receipts and native ingestion/persistence; fresh-opening deployment;
mission-readiness accounting; focused offline cross-language checks; preservation.

Hold/Win remains separate from combat. Receiving troops cannot establish either
stage. Only explicit version-2 mission approaches may use named, owned, eligible
reinforcements, accounting for native passengers and the same home/attack force.
No invented income, omitted upgrades, useful-only promotions or waived threats.
Existing incomplete mission approaches remain unresolved. No new qualification
or connected-seed claim is authorized by adding this reward.

Gameplay still needs later authorization to check placement, native child setup,
starting restrictions and the combined opening force. A compiled console test is
not game acceptance. Historical settings, authored source, seeds, results and
playtest files must remain unchanged.

## New-Seed Options

```yaml
starting_reinforcements: per_general  # default: off
reinforcement_item_count: 151        # default: all, within selected generals' cap
```

These are independent of grouped/individual unit and research settings. One
reward is one named root for one general. Existing unit/technology/infrastructure
permissions and separate native sciences still apply; native passenger units
must also be permitted. Infrastructure permissions do not require the player to
have physically built a factory before receiving a starting unit. No factory,
science, upgrade or power is supplied by the reinforcement itself.

The explicit budget selects deterministically across generals, one copy of each
type before additional copies. It is fixed in the seed policy, never adjusted to
make the item count fit. Budget 0 (`all`) means the selected roster's full cap,
not always 155. For all nine, full is 155; 151 is a deliberate smaller choice.
Other shared-mode pool shortages still fail rather than invent filler or checks.
Off by default preserves existing settings and serialized reward policies.

The new slot-data model is `generalszh-foundry-starting-reinforcements-v1`, still
version 3. Its separate policy pins the catalog and all 82 limits. Readers refuse
unknown models/catalogs, policy replacement and wrong-general receipts. Stable
item IDs occupy their own append-only registry. Game AP progress uses version 11
only when this policy exists; old version 5-10 saves retain their readers.

## Fresh-Start Behavior

Only a bound local player in a registered challenge mission can receive troops.
The opening freezes the committed receipt cursor once, after initialization and
the actual money opening when that policy is active. It has a ten-second logical
opening admission bound: late binding defers troops to a later fresh mission,
not a surprise mid-mission army. Save loading never arms deployment, including
older saves made before receiving the item. Starting a genuinely new mission or
restarting earns the owned starting force again; saving/loading does not.

Formation positions are all planned before objects are created. Native clear-cell
search, full collision geometry, map bounds and water checks reject unsafe
formations rather than moving existing objects, shrinking units or removing a
reward. A failed deployment logs the problem and does not retry that mission.
Native player production ranks and children are retained. No guard/attack orders,
camp protection, free resources, enemy changes or combat-stat modifiers are added.

## Hold/Win: Next Content Work, Not Forgotten

The mission calculator accepts explicit `startingReinforcements` in version-2
approaches. It requires actual owned copy counts, the matching general and full
unit permissions. Exact passenger facts are required and expanded once. These
troops enter the same home/attack allocation as bought troops, at zero purchase
cost; there is no second imaginary army or income credit. Required reinforcement
items become progression-classified. Missing policies, copies, permissions,
mechanics or passenger access block the approach. Additional inventory never
forces an approach to spend more or field a larger force.

Do not replace Opening/Hold/Win with reinforcement counts or a combat score.
Continue the existing mission work in this order:

1. Air Force and Toxin into Tank: compare an ordinary purchased opening with a
   reinforced opening. Keep actual $3,000, collection exposure and native threats.
   Reallocate saved purchase money to protected income or funded replacements;
   do not simply move more soldiers out and accept a base-wipe reward run.
2. Hold: name the defensive army, producers and sustainable/recoverable income.
   Include which troops stay home, foreseeable losses and a funded recovery.
   Reinforcements help the first force, not unlimited replacements.
3. Win: continue that same viable base into an objective-capable operation.
   Remove a defensive obligation only when its source is credibly eliminated.
   Allow separate same-general strategies rather than one universal threshold.
4. Add enough supported mission/Boss connections for a provisional connected
   seed. Keep strict evidence registries empty until qualified; no combat-lab
   result establishes mission economy or Hold/Win on its own.

No real mission approach or strict qualification was admitted by this change.
The pre-existing missing placements, counter proofs and mission routes remain
blockers. No seed was generated or edited to hide them. Foundry UI is unchanged.

## Offline Verification

The bounded command is:

```powershell
build/archipelago/ap-smoke-venv/Scripts/python.exe scripts/archipelago_check_reinforcements.py --out build/archipelago/NEW-UNUSED-CHECK-DIRECTORY
```

It uses the established owned console worker, local dependencies and isolated
outputs. It tests AP pools, legacy behavior, mission accounting, the actual bridge
receipt/session handlers, native readers/history/file writer and the real
deployment function with inert services. Actual engine callers are compiled with
their qualified Release flags, with new object/debug outputs. No install, game,
simulation, GUI, browser, audio or network entry point is invoked.

Later gameplay acceptance must verify formation connectivity/native pathfinding,
helicopter takeoff, full Mob/passenger initialization, mission-opening timing,
player commands, actual save/load and the strength of the combined starting force.
The per-general maximum is 15-20 extra roots, with additional native children;
individual small rewards do not prove that the full force leaves camps balanced.

## Completion Receipt

Final qualification: `build/archipelago/sr-checks-20261116-h/`.

- 106 Python tests passed: exact catalog/IDs, every bounded budget, all eight
  all-nine unit/research combinations, old defaults, explicit pool equality,
  ownership/classification, native permissions, passengers and mission accounting.
- 16 roster/unit/research combinations passed 3,529 assertions through the actual
  bridge history/session/inbound handlers. Human reward names and AP origin
  metadata survive delivery. Replay, malformed data and policy replacement refuse.
- The established legacy bridge receipt/gap/reconnect suite also passed. Its
  explicit compile list now includes the new delivery files.
- 1,190 native assertions passed, including actual progress-file commit/load,
  interrupted writes, publication failures, ownership rollback and policy removal.
- 49 checks executed the actual deployment function with inert engine services,
  covering fresh/repeated starts, save loading, late receipts, missing permissions,
  wrong general/seed/policy, unsafe formations, camp boundaries and native ranks.
- Actual ArchipelagoState.cpp and ArchipelagoSlotData.cpp Release callers compiled
  to isolated objects against the preserved candidate's qualified include flags.
  This is not a newly linked or installed game build.
- Source hashes bind the final checks, including borrowed generated headers. All
  failed check attempts remain separate in their earlier fresh directories.

Review also caught and fixed an optional receipt-label dereference in the native
announcement path. New reinforcements carry their human names; an older typed
receipt without display metadata now skips its notice instead of crashing.
Native Object construction already sets starting ranks; no second rank modifier
is applied by reinforcements.

No game, GUI, server, simulation, installation or real seed generation occurred.
The next work is mission approach admission and placement/reward completeness,
then a separately prepared matched candidate before any authorized gameplay.
Reinforcement delivery is implemented offline; complete Hold/Win remains open.
