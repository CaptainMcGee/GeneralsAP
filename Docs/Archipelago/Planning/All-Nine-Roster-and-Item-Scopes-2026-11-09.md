# All-Nine Roster and Item Scopes

Current work sequence, November 9, 2026. Integration checkout: 19f6.

Implement the approved all-nine roster, shared/general-specific unit categories
and research options, retaining legacy selected-three behavior. Finish the native
upgrade catalog, connect AP/bridge/native delivery, test offline and compile one
isolated candidate if the toolchain and qualification checks pass. No game, GUI,
server, installation or combat simulation. Do not force a seed through a pool gap.

Baseline and exact pre-edit source bytes: build/archipelago/all-nine-roster-scopes-20261109-a.
Preserve authored files, settings, historical seeds/results and playtest. Old IDs,
policies and save semantics are immutable; new modes need explicit contracts.

Sequence: catalog and versioned contracts; YAML/AP selection and ownership;
bridge/native delivery and persistence; focused semantic checks; isolated build;
preservation verification and unresolved-content report.

One reward per spawned root remains. Six to nine approved, placed camps per map
is the new full-world range. Children never add rewards. Missing placements and
item/check shortages remain blockers. Hold/Win, combat settings and evidence are
not changed or qualified by this work.

## Implemented Contract

New seeds explicitly use slot-data v3 with model
`generalszh-foundry-roster-scope-v1`, `rosterScopePolicy` schema 1 and research
policy schema 4. The catalog hash binds all three languages. General-specific
categories use unit policy schema 3; existing individual policies retain their
original IDs and hashes. Old readers reject the new model, not partially apply it.

The old defaults, numeric choices and serialized permanent-reward policy fields
remain. Full-world options require an explicit 6-9 camp selection and permanent
rewards; the old `authored` camp sentinel preserves historical packages only.
All-nine makes all nine generals available from the start, not shuffled general
items. The native 65 legal/seven illegal mission combinations remain unchanged.

```yaml
reward_mode: permanent
content_mode: foundry
general_roster: all_nine        # or one_per_faction, the legacy default
unit_unlock_mode: grouped_per_general
upgrade_unlock_mode: per_general
camps_per_mission: 6           # example only; valid new range is 6-9
```

Unit choices: `grouped` (nine shared categories), `grouped_per_general` (65 category
items for all nine), `individual_shared` (96 verified-equivalent unit items), and
`individual_general` (117 exact unit permissions). Research choices are `shared`
and `per_general`; building/radar permissions remain shared. Existing cash,
production, discounts, promotion choices and other settings are not changed.

The completed native purchase catalog has 55 shared research families/56 copies,
or 135 general-specific families/138 copies. The original 30 IDs remain; 25 new
shared IDs and deterministic reserved ranges for scoped research/categories are
generated from one append-only catalog. Intrinsic traits, fake-building menu
operations and radar group effects do not become extra items. Satellite Hack
levels are ordered. Native promotion permissions remain separate/useful-only in
optional mode. No research receipt casts powers, awards XP or resets cooldowns.

New delivery uses native PLAYER completion or exact OBJECT targets. Drone,
Overlord and Helix attachment choices preserve exclusivity and replacement
state; Bomb Truck payload research is not falsely made mutually exclusive.
EMP Mines waits for ordinary mines. Only the bound local player's matching
general receives effects; camps and ordinary enemy armies are not modified.
Existing native research/target witnesses still determine required logic; a new
delivery binding is not new combat evidence or proof of an income strategy.

Camp selection follows stable reserved camp indices, never display order. It
retains placements, root IDs, roster and loadouts exactly. Missing map placements
fail before selection. It does not create camps, change enemy counts, shrink
radii or fill gaps with fabricated locations. Actual pool accounting uses actual
roots, not eight assumed enemies. Every active root still has one reward.

## Offline Checks

Use existing local Python with `PYTHONDONTWRITEBYTECODE=1` and
`PYTHONPATH=scripts/tests;scripts;build/archipelago/archipelago-worktree`.

`scripts/archipelago_generate_scope_catalog.py` checks the pinned native menus
and generated tables by default; `--write` explicitly regenerates source tables.
`scripts/archipelago_inspect_roster_readiness.py --content <content.json>
--camps-per-mission 6` is read-only by default; optional `--out` requires a fresh
report file. It reports actual missing placements and strict proof gaps separately
from illustrative full-catalog item/check math. It never generates a seed.

The focused scope matrix covers both rosters, all four unit choices and both
research choices. Synthetic, clearly labelled eight-root camps are parser test
fixtures only; they are never substituted into real content. Production bridge
handlers produce receipts consumed by native validation/reconciliation with
inert engine services. Tests cover actual AP ownership, wrong-general refusal,
missing buildings/sciences, progressive order, replay, session reload, stale
hashes, policy replacement and ordinary-enemy negative controls.

## Real Content Still Blocking

The preserved current content package has three Tank camps and zero placed camps
in the other seven maps. Six per map therefore needs 45 additional placements in
that package, not invented test fixtures. Its strict readiness inspection reports
19 existing proof/content blockers; this implementation does not qualify them.

All-nine catalog capacities with optional promotions and unchanged default buff
caps remain 242/324 (shared grouped units), 298/380 (general-specific categories),
329/411 (equivalent individual units) and 350/432 (exact general-specific units),
where each pair means shared/per-general research. Some modes are short and some
exceed six eight-root camps per map's 391 checks. Generation refuses either
mismatch. No rewards, buff caps, checks, camp stats or historical seeds were
changed to make it pass. Hold/Win and upgraded-counter qualifications remain
independent required work before a real full-world seed can be called ready.

## Completion Receipt

- 90 focused Python tests passed, including legacy packaged-world regressions.
- 16 additional real AP-world option/selection checks passed. Each deliberately
  refused its unmatched synthetic pool, without precollection or generation.
- Both roster modes and all eight unit/research combinations passed the actual
  bridge receipt/session handlers: 177 assertions for each tested frozen profile.
- The same actual bridge outputs passed native parsing and reconciliation:
  4,514 assertions with engine services inert. This is not live effect acceptance.
- A source-baseline native/bridge control candidate linked. Packaging correctly
  refused to pair it with the saved Tank content's different frozen profile.
  The saved Tank profile was then generated into isolated shadow contracts,
  checked by the same bridge/native matrix, and built without editing settings.
- The first profile-specific build hit the old compiler's path-length limit.
  Failed receipts remain. A shorter fresh output solved that concrete issue;
  no system setting, compiler binary or cleanup rule was changed.
- Primary matched candidate: `build/archipelago/a9p-20261109/candidate.json`.
  AP world: `build/archipelago/all-nine-roster-scopes-20261109-a/APWorld`.
  `tank-profile-binding.json` binds both to the untouched saved Tank content and
  its profile hash `825c479c41b5018f582678f7308b5b8fb2dff1b438056e9a4071736b0816e748`.
- Preservation: 556 protected data/Foundry source files rehashed unchanged;
  all 27 intentional existing-file edits have verified exact before-byte backups.
  Fourteen new source files were added. Other worktrees/submodules, settings,
  authored logic, historical seeds/results and playtest were not changed.

Offline connections verified; candidate linked; AP package prepared; gameplay
NOT tested. No game, GUI, AP server, simulation or real seed generation ran.
No camp rewards/counts, frozen combat values or item caps were changed to make
generation pass. Raw checks, build/source locks, failed attempts and preservation
records remain in the fresh all-nine output directory.
