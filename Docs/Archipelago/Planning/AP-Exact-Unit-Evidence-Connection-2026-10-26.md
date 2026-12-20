# Exact Unit Evidence Connection

October 26, 2026. Offline follow-up in `codex/ap-framework-main-integration`.
No game, browser, AP server, native compiler, build, deployment or playtest write.
The Tank guard/source fixes and the successful one-object save-order compile
remain intact. This pass does not qualify them in the running game.

## Confirmed Defect

The compiler, camp access rule, readiness report and item audit associated
combat evidence with `gameCodeLabels`. Native production facts instead name
the actual verified engine object in `sourceBuildFacts.engineLabel`.

A synthetic record proved that keeping a tested metadata label while giving
its production proof a different engine label still granted camp access.
Conversely, real saved `Toxin_` metadata aliases were not associated with
evidence recorded for their verified native `Chem_` labels. No unit equivalence
or balance conclusion was invented to resolve this discrepancy.

## Narrow Correction

`foundry_content.unit_matches_counter` now requires a verified build record
whose exact native engine label belongs to the evidence's established attacker
variants. The content compiler, actual camp access rule, readiness diagnostic
and item-connection audit use that same check. Missing, empty, unavailable or
non-string native identities cannot borrow a build path from metadata labels.

General selection, unit ownership, buildings, technology, upgrades and separate
native promotions still go through the existing buildability checks. Evidence
equivalents remain those already recorded in the trial file; no new equivalence
is inferred from a common name or prefix. Legacy labels remain preserved in
authored source and audit display. No source/export/result is rewritten.

## Verification

New receipt directory: `build/archipelago/ap-unit-proof-20261026-a/`.

- Preserved pre-fix reproduction: mismatched native proof compiled without an
  error and granted access. The new regression checks fail on that old code.
- Seven focused Python tests pass, with no skips. They cover stale Toxin aliases,
  unproved additional labels, absent/unavailable native identity, correct versus
  wrong general, ownership, buildings and separate promotions, plus consistent
  readiness and item reports. Assertions check actual access and report contents.
- Sixteen existing targeted tests pass, with no skips: content/evidence/identity
  contracts, real AP `CollectionState`/`Location` rule installation, and the
  relevant extra-item and promotion audit checks. Synthetic fixtures remain
  labelled test-only; they do not become real mission or counter content.
- Original dirty bytes of the three edited implementation files are backed up.
  `preservation.json` records the before/after comparison of directly relevant
  settings, authored input, result/receipt and candidate files. The three small
  source diffs are retained beside the test receipts.
- Console-only checks used the unchanged owned-job worker with finite limits.
  Worker receipts distinguish test failure during the old-code reproduction
  from resource cleanup. No game/native runtime or compiler retry occurred.

The saved 277-row catalog was inspected, not regenerated. Its exact native
identity and legacy-alias counts are in `catalog-identity-review.json`.

## What Still Blocks Completion

This fixes one AP evidence-to-unit connection defect; it does not finish the mod.
Independent approved Hold/Win rules, promotion availability/delivery, complete
placements and missing compatible combat proof remain real content dependencies.
Do not replace any of them with permissive defaults or fixture content.

The current game executable also predates the Tank guard and first-save fixes.
A separately authorized isolated combined build and fresh private test case are
still needed before any newly authorized visible Tank retry. Old launch permits
and the consumed case stay untouched. Compilation and offline ownership tests
are not live combat, leash, natural-kill or reconnect acceptance.
