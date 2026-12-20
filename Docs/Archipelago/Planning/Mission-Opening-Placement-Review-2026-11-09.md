# Mission Opening Placement Review

Continuation of the approved practical-readiness plan. Offline only; no game,
GUI, server, simulation, native build, installation or historical rewrite.
Output: `build/archipelago/mission-readiness-v2-placement-20261109-a/`.

## Concrete Source Review

Selected near-home supply center/stash: (400,235), angle3.030691499 radians.
Air Force power: (550,320). Toxin barracks: (570,300), angle-3.001137536.
Terrain, rotated footprints, supply construction border, static obstacles and
conservative Command Center clearance were checked with existing map/source
tools. Ordinary native tree clearing is an assumption where documented; no map
object was removed. These checks do not certify native pathfinding.

The player dock holds400 native boxes at75 credits:30000 total. Native Chinook
stationary loading/unloading takes13.7s, including the final full-cargo check;
Worker stationary service takes0.5s at30 logic frames/second. Source-reviewed
proposals leave additional travel, turning and contention allowances. They are
estimates, not observed rates or proved upper bounds.

No native mobile enemy opener is preplaced. Static hostile bunkers/turrets are
about2873 units from the player start. Scripted AI starts with production off;
the Normal construction-enable countdown begins at intro completion. This is
not a promise of invulnerability. The200-240s first-contact estimate is NOT a
hard access deadline. The erroneous120s full-defense requirement was withdrawn.

Scorpion Rockets' ordinary1000-credit/30s research exists natively, but current
free-upgrade AP policy blocks that paid research and the seed omits its separate
item. Generic Vehicle Upgrades does not supply it. No route credits that upgrade.

## Reviewed Opening Only

`opening-only.content-r2.json` binds the unchanged authored source to one newly
admitted, explicitly provisional Toxin Opening example. It buys the stash,
three Workers, barracks and four Rebels. Four Workers collect; one remains a
builder. Total paid3400. Twelve individual75-credit deposits through93s provide
900, leaving500 at the95s checkpoint, including400 replacement reserve.

Only900 of the30000 stock is allocated to this finite example. No future delivery,
discount, Production copy, promotion, rocket infantry or omitted upgrade is needed.
Actual source ownership evaluation supports Opening with baseline inventory.
Hold and Win remain unresolved, not false positives. Four Rebels describe a
near-home initial screen, NOT a camp-clearing minimum or proof of camp balance.

R2 explicitly requires one home Worker at the checkpoint in addition to the four
Rebels. Verification caught that the first draft's prose mentioned the builder
without enforcing it; R2 prevents assigning every Worker to collection. Original
draft and admission artifacts remain preserved, not overwritten.

Air Force remains a separate incomplete approach: its power/supply costs2800,
not2300. At the proposed conservative first600 at90s and40s cycles, barracks
finishes100s, two MD140s and the three-MD/two-Ranger screen185s. Its825-credit
reserve arrives250s. None of those numbers establishes tactical Hold or a safe
camp outing. Original failed cost notes remain preserved; use threats correctionR2.

## Correctness Fix

Testing reproduced a monotonicity bug: faster Production completed a prerequisite
before the next deposit and made a previously supported plan fail. V2 now waits
for actual deposits from already-established income, without crossing a declared
timed action. It cannot borrow future cash, create a source, exceed finite stock
or count unfinished defenders. V1 retains its original behavior. Exact before
bytes, failing reproduction and regressions are retained in the new output.

## Remaining Work

Actual AP-state counter diagnostic: baseline Toxin Rebels are buildable, but the
saved group_rifle_infantry_clearers does NOT contain them. Toxin Easy access needs
Machine Gun Vehicles plus Arms Dealers (Quad), or Miscellaneous Vehicles plus
Arms Dealers (Tractor). Each lone item is insufficient. Full-inventory Easy
access uses those units, not an implicit Rebel grant. No membership was changed.
Air Force Rangers ARE in that authored group and baseline-buildable; their
financial/pressure opening is therefore the next relevant starter-check path to
review. Do not label the Toxin Opening as new baseline Easy checks or claim the
fixed pool impossible from that single route's denial.

Continue the Tank RPG/vehicle and Air Force approaches into defensible Hold and
separately funded Win operations, then complete minimal connected mission/Boss
coverage. The baseline Toxin Opening removes one data gap; it does not complete
that catalog. No fresh seed has been generated from incomplete routes, and no
cash, pool, placement or combat-setting change is justified by this review.

Verification:87 dependent tests passed after the Production fix. Independent
selected-R2 checks validated actual source ownership, native mechanical hashes,
finite stock, individual deposits, retained builder, exact bank/reserve, wrong
general and negative mutations. All949 starting pins were checked:946 unchanged,
two authorized code/test changes and one authorized documentation append; zero
unexpected differences. New review documents/artifacts are separate. Detailed
reports are under the output's tests directory.
