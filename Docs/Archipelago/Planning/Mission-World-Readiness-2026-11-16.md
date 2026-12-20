# Other Missions and Future Rewards

Offline continuation in integration worktree 19f6. Preserve 46e5, settings,
authored data, seeds, results and playtest. No game, GUI, browser, server or combat
simulation. New artifacts and exact before-bytes live in
`build/archipelago/mission-world-readiness-20261116-a`.

Sequence: inspect native scripts, supplies and production; prepare funded,
same-general Hold/Win approaches for the seven remaining maps; replace retired
rewards only in an explicit future pool revision; run bounded console checks and
rehash protected inputs. Do not turn arithmetic into gameplay qualification.

Keep the previous Tank approaches and their v3 interpretation intact. Boss's
Normal starting dock is scripted to 19,000 credits (subject to native whole-box
rounding), not Tank's 30,000. A lasting-income approach must name and purchase a
real native income building; it cannot duplicate the warehouse or invent income.
Any new income semantics must use a new derived-rules version while preserving
older evaluation and slot-data version 3.

Keep the historical nine-reward tuple readable. Matthew approved replacing its
two Building Repairs with **Income Buildings** and **Superweapon Buildings**.
This supersedes the initial Scorpion Rockets/Buggy Ammo suggestion, which was
withdrawn after finding the missing native building permissions. The explicit
future content revision has 24 core items and seven retained rewards, still 31
checks and 24 Tank roots. Unknown revisions fail closed; unmarked old content
does not silently acquire the replacement list.

Reinforced strategies require an enabled seed policy and actual copies/unlocks.
Do not enable that setting, add reinforcement copies to the old pool, or pretend
that an unavailable approach connects the historical room. Report that distinction
and any other real content/pool conflict explicitly.

## Implementation and Sources

- Added stable item IDs 270100019/270100020 in the existing group registry, AP
  item registration/classification and actual bridge receipt mapping. They grant
  existing native groups, not cash, constructed buildings or automatic casts.
  Income Buildings opens native Supply Drop Zones, Black Markets and Internet
  Centers. Hackers/other unit permissions and all normal prerequisites remain
  separate. Superweapon Buildings does not grant General's Powers/promotions.
- `playtestPoolVersion: 2` is explicit derived content metadata, not a changed
  YAML setting. Old pools retain their tuple and retirement error. Existing
  receipt/seed handling remains available, and old saves/rooms were not migrated.
- Derived mission-rules v4 adds source-bound recurring income and bounded relative
  waits. Versions 1/2/3 retain their semantics; slot data stays v3. Native Black
  Markets provide $20 every 2 seconds. The drafts conservatively credit $20 every
  3 seconds per completed, permitted Market, with distinct physical capacity.
  Two schedules require two actual Markets. No Supply Drop Zone/Hacker income is
  invented or credited in these approaches.
- The 90-minute accounting horizon is a finite calculator bound, NOT a game timer
  or an extra-money grant. Funds arrive only through scheduled deposits after
  construction, ownership and producer checks. A spent warehouse stays depleted.
- Native `setCashValue` uses ceiling to whole $75 boxes: Boss's $19,000 script
  therefore leaves $19,050 collectible, not $30,000 or a truncated $18,975.
- Native SCUD Storm reload is 300,000ms. The draft uses six-minute operating
  windows for ordinary scouting/aiming. Native buildings/mission powers are not
  optional useful-only General's Powers. Camp counter evidence stays separate;
  this does not make SCUDs a camp weakness answer.

The saved audit, terrain survey, decoded scripts and pinned retail definitions
are the factual basis. Community walkthroughs were considered only as inspiration,
not proof of AP access, current prices, safe timing or tactical success. The code
and archived definitions override those reports. Native source/power receipts are
in the fresh task directory. No mission or combat simulation was run.

## Mission Proposals

| Mission | Same-General Approach | Current Admission |
| --- | --- | --- |
| Air Force | Toxin Quads for aircraft/PDL pressure; screened Buggies against the base | Provisional Opening/Hold/Win |
| Laser | Toxin RPG/Scorpion screen with protected Buggies against powered defenses | Provisional Opening/Hold/Win |
| Nuke | Toxin mobile armor/AA defense and a priority Buggy operation against missile sites and production | Provisional Opening/Hold/Win |
| Stealth | Toxin army plus owned Radar Van scan; separate operations against BOTH hostile owners | Provisional Opening/Hold/Win |
| Toxin | Air Force mobile defense, spread base and protected Tomahawks; no toxin-immunity assumption | Provisional Opening/Hold/Win |
| Superweapons | Toxin defense, Markets and scanned SCUD strikes against separated Particle Cannon targets | Opening provisional; Hold/Win drafts blocked |
| Boss | Toxin defense/Markets, scanned SCUD strikes and ground follow-up against the five native production/builder types | Opening provisional; Hold/Win drafts blocked |

All seven have complete financial/permission examples, including paid losses and
replacement reserves. **Affordability is not tactical admission.** The Superweapons
and Boss drafts take roughly 54/62 minutes in the conservative serial ledger;
their first disabling strikes and funded rebuilding are not yet convincing under
repeated superweapon pressure. That also prevents admitting productive Hold.
Their Hold/Win assessments are therefore withheld from the exported rules. The
complete drafts and reasons remain available, and these AP gates fail closed.
Do not turn the financial report's successful arithmetic into a
claim those missions are solved. The other five are reviewed estimates, not live
acceptance. Tank's previous three approaches remain available with unchanged
authored source and camp behavior.

Early force contributions require actual starting reinforcement copies, plus
normal unit/building permissions. New unit/buff ownership never forces building
construction or a construction-triggered enemy attack. Optional promotions do not
qualify these routes. Seven medals still only admit Boss; natural Boss victory
remains the completion condition.

## The Small Pool Is Not a Connected World Yet

The replacement pool arithmetic is fixed: **24 core + 7 retained = 31**, without
Building Repairs, extra checks, filler, new caps or precollection. But the declared
approaches collectively use twelve starting reinforcement copies across six unit
types. This preset offers none. Even removing all seven optional rewards would
leave a minimum of 36 places for those declared permissions/forces. They are not
newly approved mandatory universal thresholds; they are the requirements of these
particular provisional approaches.

The generator continues refusing that mismatch. No seed was rolled or forced to
pass. A sufficiently populated real camp bundle (the existing 6-9 camps/mission
vision), or supported alternatives that need fewer/different permissions, is the
honest next route. Do not manufacture locations or silently award copies. The
published component also explicitly blocks Superweapons/Boss Hold/Win pending the
operation review above.

## Outputs and Checks

Use `scripts/archipelago_prepare_world_missions.py` with explicit existing
`--content`, `--ledger`, `--source-audit`, `--decoded`, `--terrain` and NEW `--out`.
It composes the existing source compiler and calculator. It cannot launch or
generate a seed. Final artifacts are under `proposals-e` in the task directory:

- `content.provisional.json`: source-preserving rules, including the two Hold/Win blocks.
- `funding-report.json`: all ten financial cases, exact declared inventories and
  separate financial/admitted rule hashes. A supported financial Win is NOT an
  admitted tactical Win; see `holdAdmitted`, `winAdmitted` and `unresolvedReadiness`.
- `pool.arithmetic.json`: actual pool construction, explicitly not generation.
- `connection-report.json`: exact small-preset copy/count and readiness conflicts.

Focused tests cover real AP CollectionState permissions and counts, wrong general,
native income ownership/capacity, producer loss, intervals/horizons, missing
technology/building/detection access, stage separation, old-format compatibility,
stable roots, deterministic proposals, revision rejection and pool classifications.
The actual bridge is compiled into the existing inert console receipt test,
including exact new group delivery and replay without duplicate grants or cash.
No native game rebuild, installation or gameplay acceptance is claimed.

Final verification: the **136-test dependency suite passed**, followed by **17
focused publication checks** after withholding both unsupported Hold/Win pairs.
The actual bridge receipt test compiled with zero warnings/errors and passed,
including the two new group mappings, original sequence IDs, zero cash bonus and
replay stability. Failed intermediate receipts were retained, not overwritten.

Preservation rechecked 17,545 baseline files. Only ten authorized implementation/
test files changed; every one has an exact before-byte backup. No unexpected
changes or backup failures were found. All 8,481 authoring-worktree files, 233
integration Data files and eight reviewed map hashes were unchanged. Settings,
authored files, native combat code and playtest were not edited. Ignored historical
seed/result/runtime directories were never write targets; the report does not
claim a complete pre-task ignored-directory hash baseline.
