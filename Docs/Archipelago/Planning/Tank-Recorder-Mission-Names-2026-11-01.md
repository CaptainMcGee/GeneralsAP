# Tank Opening Recorder: Mission Name Repair

## Scope

Offline repair in `codex/ap-framework-main-integration`, following the preserved
foreground failure in `Tank-Recorder-Foreground-2026-11-01.md`. No game, GUI,
browser, audio, server or simulation launch; no installation or playtest writes.
Settings, authored logic and all historical results remain protected.

The actual runtime diagnostic showed `campaign=challenge_0` and
`mission=mission04`. CampaignManager lowercases names, but the opening observer
compared different-case literals through case-sensitive `AsciiString::operator==`.
The earlier native fixture supplied only the differently cased names and missed
the failure. The new lowercase fixture fails against the previous source; that
failed receipt is retained under `before-fix`.

## Repair and Tests

The opening observer now uses the existing `AsciiString::compareNoCase` for the
two exact names. It does not use prefixes, remove the mission check or change
the seed, slot, player, game-mode, map, wallet or settings requirements. Opening,
supply, save and load observations all pass through this same corrected gate.
The unrelated historical Pathfinder observer is not changed by this repair.

The native fixture defaults to the actual lowercase names. Its comparison uses
the production inline comparison implementation extracted from AsciiString.h,
with only the fixture type name substituted. Coverage includes:

- Lowercase names through opening, deposits, saving, loading and resumed deposits.
- Original and mixed-case spellings, plus capitalization changes across save/load.
- Other campaigns/missions, empty names and misleading suffixes: no stream opens.
- Campaign or mission changes after opening: failed stream and Needs review.
- Existing wrong-player/settings/identity checks, cleared checksum map metadata,
  conflicting maps, duplicate openings, frame rewind and passive state snapshots.

The actual native output is checked by the production Python reader. Synthetic
streams remain test inputs only and cannot qualify gameplay.

## Artifacts and Status

`build/archipelago/tank-recorder-casefix-20261101-a` contains the baseline,
exact dirty-byte backups of the three edited source/test files, the failed
before-fix receipt, the combined offline checks and final preservation report.

The combined offline command passed: 154 Python tests, 70 passive writer
assertions, 371 actual observer assertions, ten actual native-output reader
scenarios (six Passed, four correctly Needs review), and compilation of all four
native recorder callers. All jobs used the existing bounded console worker and
private compiler/SDK, with owned-process cleanup. Preservation passed for 22,738
protected files: only the three backed-up source/test files changed, nothing
was missing, and both worktrees and relevant submodule HEADs remained unchanged.
The failed foreground attempt, prior packages/results, settings, authored logic
and playtest bytes are preserved.

Follow-through review confirmed that actual supply deposits and the native
before-save/save-complete/before-load/load-complete hooks already call this
corrected observer. Failed/interrupted observations remain unqualified; the
production report requires matching saved state and positive income after reload.
No separate writer or additional income/save implementation is needed for this
repair. Actual game-save restoration and runtime campaign state across loading
still cannot be established by these inert fixtures.

No new game executable or package is linked here.
`r01r` and its consumed case remain unchanged historical artifacts, not repaired
builds. A fresh candidate/package is required before another separately
authorized foreground check. Live recorder, income and full game-save acceptance
remain unverified.
