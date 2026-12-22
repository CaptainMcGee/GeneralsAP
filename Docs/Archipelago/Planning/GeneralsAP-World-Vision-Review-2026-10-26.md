# GeneralsAP: What Should Make a Seed Fun

Design review only. No item classifications, YAML defaults, camp requirements,
combat values, placements, medals, or results are changed by this note. Matthew's
new suggestion about useful promotion items is a proposal, not an implemented
policy. The current approved mission/promotion direction and frozen combat
settings remain in place.

## The Experience

A seed should give the player a different war plan, not just make them rebuild
the usual tech tree in a random order. The interesting question is:

**With the army and buildings I have right now, which fight is worth taking?**

The enemy general keeps the base under pressure. Camps offer opportunities that
different units can exploit. Buildings determine what can actually be produced.
Upgrades change the usefulness of the army the player already has. Better money
and production allow more ambitious fights without replacing missing counters.
Seven shuffled medals eventually admit the Boss, whose real defeat ends the seed.
The medal items are not proof that their corresponding missions were beaten.

This can be distinctive without inventing more item or location families. It is
the interaction between familiar Generals systems that matters. A unit already
available in unmodified Generals can still be a great AP item when receiving it
changes a real decision immediately.

## Recommendations

1. **Make army choices matter more than checklist length.** A new unit should
   open a worthwhile camp, provide another way to beat a general, or substantially
   improve an existing army. Preserve actual general variants and real building
   prerequisites. Do not add cosmetic duplicates, unusable items for unselected
   generals, or more tiny permissions merely to inflate the pool. Separate native
   promotions remain separate as already decided, but their pacing should not
   repeatedly leave the player with a unit that has no practical use yet.
2. **Make camp placement part of the fight.** Prefer plausible enemy positions
   near meaningful routes, expansion space or existing map landmarks, while
   keeping the starter base and mission paths viable. A camp should feel like a
   decision to commit an army, not a scattered collection of targets. Keep the
   existing per-root checks and their stable IDs; members, passengers and drones
   do not create extra rewards. Good encounters matter more than having many
   checks. Do not silently turn proposed placements into approved content.
3. **Keep the early, middle and late game different.** Early play is about making
   a small force count, even with heavy losses. Medium play is about holding the
   base and choosing counters while expanding production. Hard play is about
   using a developed army well, not waiting to build a hundred Overlords. Keep
   the approved budgets and combat values frozen while verifying this. Neither
   every Easy camp nor every mission needs to be possible with the starter kit;
   another AP player may hold the needed item. That is different from a seed
   whose entire multiplayer group has no reachable next check.
4. **Let missions keep their personality.** Hold means being able to maintain a
   working base under that general's attacks; Win means having a realistic way
   to defeat that general. Support multiple genuinely different ways where
   evidence supports them. Do not require a specific power just because it is
   a familiar strategy, do not borrow another general's units, and do not make
   Hard camps necessary to prove the Win that unlocks those same camps. A
   ten-minute observation is not automatically a Hold rule.
5. **Use buffs to make the army feel better, not to erase the rules.** Money,
   production, free upgrades and optional powers should be welcome rewards.
   They must actually arrive and have their advertised effect. Do not make
   generic damage/health increases the main source of progression or substitute
   money for a missing counter. If an exact upgrade becomes necessary to a
   supported route, its AP classification and rule must reflect that dependency.
6. **Do not fill location pressure with chores.** Capturable buildings and supply
   checks are already planned, but their production support is unfinished.
   Favor captures and resource opportunities that involve a meaningful choice;
   avoid numerous percentage milestones from one safe supply pile merely to
   pad the count. Do not add new location families in this phase. Replays must
   not duplicate rewards or force repeated chores for already-sent checks.

## Useful Promotion Items

Shuffling promotions as optional, useful rewards is a reasonable first target.
It can make a received promotion a pleasant new option rather than another
mandatory hurdle. It is valid only if required camp and mission routes do not
depend on those promotions or on units whose only legal production path needs
them. The world must remain beatable without collecting any particular useful
promotion. Do not silently assume a substitute counter exists; it must be
supported by evidence too.

The current implementation differs: `general_promotions` still defaults to
earned, and the separate promotion items are classified as progression.
Its registry currently covers ten general-specific **unit-unlocking sciences**,
such as Pathfinder, Marauder and SCUD access. It does not shuffle the entire
General's Powers menu. General powers and promotion-locked units should not be
treated as the same feature when deciding scope.

The [AP World API](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20api.md)
requires items used by access rules to carry progression classification. Merely
changing these entries to useful while leaving their existing rules would be
incorrect. A later implementation would first ensure complete supported routes
without those items, then adjust the pool and rules together. If a promotion is
ever required, classify it as progression for that configuration. Money and
production have the same rule once mission requirements actually depend on them.
This review does not make that change.

## What the Current Code Does Not Yet Prove

- The registered world is an incomplete, fail-closed candidate. The real Hold/Win
  and qualifying mission-evidence lists remain empty; incomplete content does
  not silently fall back to the development fixture.
- The current active item mode is grouped. The more granular specific-unit modes
  discussed earlier are not implemented by the inspected options. Do not present
  them as finished or add them as part of recorder work.
- Combat evidence tells us about exact unit fights at a tested size. It does not
  prove a whole mission, a player's income, or the final AP leash behavior.
  Strong partial answers remain distinct from clears and assume replacement
  troops, not a repeated-attack experiment that never happened.
- The framework has planned starting-money and production copies, but the current
  base pool includes only one copy of each. The remainder is padded with Supply
  Caches. The planning copy counts are not active seed behavior or proven item
  delivery. These differences matter more to the feel of progression than a
  larger catalog of optional novelty items.
- Earlier mapping/implementation documents contain historical tags, exclusions,
  support classifications and counts that conflict with newer decisions. Use
  `AP-Approved-Mission-Rules-2026-10-26.md`, current source contracts and the
  preserved combat plan for current behavior; old 'locked alpha' headings do not
  authorize restoring excluded units or old weakness rules.

## Next Delivery Target

Finish one small, coherent Tank-mission slice before expanding the catalog:
real item receipts, legal production, one sound camp placement, normal mission
pressure, a natural check reaching the bridge once, and durable replay behavior.
Then establish practical Hold/Win alternatives and extend across the remaining
missions. The smallest useful playthrough should already feel like making army
choices, not exercising a recorder or operating Foundry. Nobody needs to open
the weaknesses app to author the final data manually.

Evaluate the next separately authorized playable slice by asking: did a received
item change a sensible choice, were there worthwhile reachable fights, was
avoiding a bad matchup useful, and did the player spend more time fighting than
waiting or rebuilding already-completed work? These are proposed review criteria,
not fabricated test results or new game rules.
