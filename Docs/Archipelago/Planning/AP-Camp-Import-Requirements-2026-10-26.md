# Camp Import Requirements and Remaining Progression Work

October 26, 2026. Implementation branch: `codex/ap-framework-main-integration`.
Offline source work only. No game, GUI, audio, AP server, native compilation,
combined build, deployment, playtest write, or combat collection.

## Completed in This Pass

Astra independently confirmed a missing import check: a bundle with recomputed
hashes could disagree with its own authored camp requirements. An empty compiled
weakness list and removed mission gate could then admit a camp without owning
any counter. A malformed native requirement containing both an item and a science
could also skip the separate promotion: the evaluator chose the item branch,
whereas the existing source validator would reject the malformed expression.

`foundry_content.validate_bundle` now runs that source validator and compares
active camp map, tier, exact weakness list, and mission gate with the authored
projection. Compiler and importer share the original/projection consistency and
Easy/Medium/Hard requirement checks. Valid content and reserved IDs are unchanged.
Import refusal occurs before existing AP location rules are modified.

One old synthetic test used to edit an already-compiled Easy camp into a Hold
camp. It now authors a legitimate Medium/Hold fixture before compilation. This
does not change real camps, their tier values, settings, or requirements.

## Verification

Receipts: `build/archipelago/ap-camp-contract-20261026-a/`.

- Before the fix, six new negative tests failed because inconsistent imports
  were accepted; a valid-content control passed. The failed receipt is retained.
- After the fix, all seven initial tests pass. They cover empty/changed
  weaknesses, removed Hold/Win, downgraded tiers, inconsistent authored rules,
  malformed item/science expressions, valid tier behavior, and atomic refusal
  using actual AP `Location` and `CollectionState` objects.
- Two additional targeted tests pass: changing the compiled map with otherwise
  consistent reserved IDs, and borrowing a reserved entry for an unauthored camp.
- Eighteen affected existing tests pass: compiler/evidence/identity contracts,
  real AP ownership/mission callbacks, and actual registered-world packaging and
  export hooks. Full solvable-seed generation is still correctly refused.
- Astra reviewed the implementation delta without executing another test pass.
  No concrete remaining defect was identified within this requirements fix.

These are **27 passing offline tests**, not live combat acceptance. The optional
AP `_speedups` extension remains absent; the tests use its normal pure-Python
fallback. All bounded workers closed owned handles and finished with empty jobs;
none timed out or required forced cleanup. No successful unrelated native or
bridge campaign was repeated. Protection comparisons are in `preservation.json`.

## What Still Needs a Real Rule, Not Another Permissive Default

The historical October 23 mission proposal remains a draft. Its old statements
that promotion choices/free upgrade delivery are not implemented are superseded
by `AP-Separate-Promotions-Implementation-2026-10-26.md` and
`AP-Addon-Choice-2026-10-26.md`; its numerical mission proposals are NOT approved
by those implementations. No draft or authored input was edited in this pass.

**Earned promotions:** the default mode still needs a mission-specific source
of independent rank/XP and available General's Points, with all simultaneous
required purchases sharing the same point budget. One initial point must not
pay for both Marauder and SCUD access. Native mission scripts can change rank,
caps, and science availability. Native purchase evidence alone does not prove a
seed can earn that promotion before the camp that needs it. Until this is
specified, earned science requirements stay false. Separately shuffled promotion
items already have an ownership/delivery path; buildings and upgrades remain
independent requirements under either choice.

**Sixteen Hold/Win rules:** each of the eight missions below still needs concrete
same-general unit/building alternatives, supported special requirements, and an
approved economy/production floor. Win must include Hold on that same general.
The jobs below restate the existing draft, not newly enabled AP requirements.

| Mission | Hold draft still to turn into a rule | Additional Win draft |
| --- | --- | --- |
| Air Force | Aircraft, stealth aircraft, infantry drops | Reach and destroy airfields and defenses |
| Laser | Armor/Humvees and strikes | Break defenses or power, then finish the base |
| Superweapons | Aircraft, drops, rebuilding after strikes | Reach island objectives; separate GLA Ambush requirement |
| Tank | Repeated armor attacks and supporting units | Break factory/base approaches |
| Nuke | Armor, aircraft, hostile artillery | Survive/interrupt nuclear strikes and finish the base |
| Stealth | Detection, Buggy raids, Sneak Attacks | Find dispersed hidden buildings and cross defenses |
| Toxin | Toxin infantry, vehicles, artillery, rebuilding | Clear toxin defenses/garrisons and handle SCUD Storm |
| Boss | Mixed ground/air/hidden threats and strikes | Break mixed defenses and achieve natural Boss victory |

The proposed 6,000/10,000/12,000 cash and 1.25x/1.5x/2x production floors are
still draft choices, not simulation conclusions or active pool guarantees.
Seven received medals only admit Boss. Money, medals, camp weaknesses, or a
different selected faction cannot substitute for an unresolved mission rule.

**Other independent completion work:** complete approved camp placements and
exact compatible counter evidence, including any upgraded attacker configuration
that is eventually used. Free upgrade delivery is not new combat evidence.
The existing known content/variant exclusions must remain explicit, not replaced
with fixture content to make generation pass.

## Smallest Later Native Step, Not Executed Here

After separate authorization, first produce a fresh isolated combined candidate
from the current integration source using the existing build-only
`scripts/build_foundry_candidate.ps1`, a new output directory, and reverified SDK,
dependency, source, and combat-profile hashes. The October 25 executable predates
later save/promotion/free-upgrade changes and is not proof of the current source.
Do not reuse its old launch permission or install over playtest.

A later, separately authorized foreground check should use a fresh private
profile/runtime and inspect only the changed paths: free upgrade receipt and
existing addon buttons, no retrofit of installed choices, replacement drone and
real save/reload, Radar provider lifetime, separate promotion/unit/building
ownership, and registered camp versus ordinary army behavior. Camp assistance
with AP leashes and one natural kill producing exactly one AP check still need
combined-game acceptance if not already qualified on that exact build. Do not
start the full matchup matrix or claim complete AP seed logic from that check.
