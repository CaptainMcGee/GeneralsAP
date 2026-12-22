# Tank Saved-Unit Restore and Failed-Load Cleanup

Fresh offline package prepared: [Tank Restore Package Ready](Tank-Restore-Package-Ready-2026-10-29.md).
No new gameplay or save/load acceptance is implied.

Follow-up to `Tank-Save-Restore-Check-2026-10-29.md`. Work stays in
`codex/ap-framework-main-integration`; the authoring worktree, playtest, settings,
authored data, saves and historical results are not edited. No game, browser,
GUI, server or audio is launched.

## Confirmed Causes

The preserved save from `tank-mission04-da477682ab58` has 478 framed objects and
155 team prototypes. Its complete TeamFactory section was parsed to its exact
boundary, then replayed through extracted production team-restoration methods.

**Premature camp instances:** the preceding team preparation fix created live
singleton camp teams as well as prototypes. During a save load, normal map setup
has team instances 1-7; garrison teams 8-14 are restored later. Preparing live
camp instances took IDs 8-10. `TeamPrototype::xfer` reused those existing IDs for
the saved garrisons, then singleton camp restoration reused the same instances
and renamed their IDs to 15-17. Team 10 disappeared. The saved Tank Hunter 171
belongs to team 10, so `Object::xfer` rejected it. The previous source replay
reproduces exactly `saved garrison team 10 missing=1` against this actual save.

**Cleanup registration corruption:** `UpdateModule::xfer` reset its live scheduler
index to -1 even though the constructor had already registered the module.
Successful `GameLogic::loadPostProcess` normally rebuilds these registrations,
but a rejected transfer cannot run full post-processing on an incomplete world.
Cleanup then attempted removal with an invalid index and corrupted its update
list. Using the matched executable/PDB and actual relocated module base from the
preserved minidump, address 0x00C81407 resolves to
`GameLogic::processDestroyList`, line 2590. The old update-transfer function also
fails the extracted cleanup-index regression. This distinguishes the original
load rejection from its subsequent access violation.

## Changes

- `TeamFactory::initTeam` has an explicit `createSingleton` argument, defaulting
  to true. Ordinary map and fresh-game creation retain their existing behavior.
- Saved Foundry camp preparation creates singleton **prototypes only**, leaving
  native snapshot restoration to create instances with their actual saved IDs.
- After native post-processing, reconnect the camp-team cache to restored teams
  without creating instances, changing targets or issuing commands.
- Reject a saved team ID already attached to the wrong prototype, rather than
  corrupting another team's identity. No ID guessing, skipped object or weakened
  count validation is introduced.
- Keep an update module's current live registration index valid while reading
  its snapshot. The existing successful-load rebuild remains responsible for
  rebuilding the final scheduler. No serialized field/version is added or removed.

The failed save is read-only input. No altered save is manufactured to pass.
Historical saves with incompatible camp-definition sets remain explicitly
unsupported; this is not a seed-content migration.

## Offline Verification

Evidence: `build/archipelago/tank-object-restore-fix-20261029-a/`.

- `before/`: exact dirty originals and hashes before editing.
- `evidence.json`, `modules.json`, `teams.json`: bounded read-only framing audit.
- `symbol-relocated-worker/`: matched native crash-address resolution. The first
  symbol lookup did not account for relocation; its result is not used as proof.
- `checks-v2/previous-identity-test`: expected exit 10 reproduces missing team 10
  with the previous production restoration routine.
- `checks-v2/previous-cleanup-test`: expected exit 1 reproduces the invalid index
  using the previous production update-transfer routine.
- 22 new native assertions replay actual saved team data to its exact boundary,
  preserve garrisons 8-14 and camp teams 15-17, restore Tank Hunter 171's five-unit
  garrison and all 22 camp roots, and exercise actual cleanup removal following
  complete/interrupted module reads.
- 17 camp-preparation/reconnection and 26 save-transition native assertions pass.
- 12 Python extraction/order/compatibility tests pass.
- Five actual production translation units compile with fresh headers and their
  Release options: Team, UpdateModule, spawner, GameLogic and GameState.

The native fixtures execute the real selected team/update methods, with inert
services and bounded saved-data readers. They are not a full engine restore,
rendering check, battle simulation or live save/load acceptance.

## Delivery and Stop

The separate native candidate and matched production bridge linked successfully.
`candidate/candidate.json` records executable SHA256
`8b4abed38f05f2eca456d4b223a9bea74ec1ceee503a0aeec583f9cd0afbba74`
and the final source lock. Neither was installed or launched. `preservation.json`
confirms all 2,050 protected paths match, including the 2,035 historical inputs
and the latest failure/crash evidence. Large crash dumps were not duplicated.
Do not replace the working playtest or a historical runtime package.
The last foreground case is consumed; no automatic retry is authorized.
A later explicitly requested fresh foreground check is still needed to prove
the complete native restore, camp behavior and UI. It must not be reported as
already accepted from these offline regressions.

## Fresh Offline Recheck

The follow-up investigation found the correction already present, so no second
production rewrite or duplicate candidate build was introduced. Fresh evidence
is separate under `build/archipelago/tank-object-restore-recheck-20261029-a/`.

- Recompiled and ran the actual saved-team replay, cleanup regression, camp
  reconnection and save-transition fixtures: 65 native assertions passed.
- Recompiled both previous-code controls: the original team-identity and cleanup
  failures reproduced with their expected nonzero exits.
- All 12 focused Python extraction/order/compatibility tests passed again.
- The isolated candidate, matched bridge and complete candidate source-lock
  hashes match their existing receipts. The executable was hashed, not launched.
- All 2,050 protected paths matched before and after, including the original save,
  retained crash dump, combat settings, authored content, results and playtest.
- The bounded console worker finished in 70.58 seconds with exit zero, no forced
  termination and no remaining owned processes. No game, GUI or audio ran.

These checks confirm the existing correction against the preserved failure;
they do not establish successful full-engine loading or visual acceptance.
