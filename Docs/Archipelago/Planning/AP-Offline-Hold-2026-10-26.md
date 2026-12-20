# AP Integration: Offline Hold

October 26, 2026. No further implementation or runtime work started in this
checkpoint. No game, native GUI app, browser, server, compiler, large build,
deployment, extra agent, model change or repeat test suite.

## Current Source Work

- [Guard correction](Tank-Camp-Guard-Fix-2026-10-26.md): 26 compiled method cases
  and three fresh native translation-unit compiles passed. It is source work,
  not a replacement executable or accepted live camp check.
- [First-save ordering](AP-Save-Initialization-Order-2026-10-26.md): the existing
  save-directory creation now precedes first receipt import. Three source
  checks passed; this caller has not yet been compiled after that small change.
- The used Tank case, candidate, mute files, settings, authored rules, placement,
  combat results and all failed/incomplete receipts remain intact. No case or
  approval was reset, and playtest was not updated.

## Protection Connection Already Exists

The old missing external `ArchipelagoChallengeUnitProtection.ini` message is
emitted before Foundry setup. `UnlockableCheckSpawner.cpp:575` already requires
both `TheAPCampSetup->configure(*slotMap)` and `loadFoundryProtection()` for v3;
failure resets setup and returns false, before any camp roots spawn.
`loadFoundryProtection()` at line 956 parses the frozen embedded profile,
materializes its protection INI, and passes it through the existing protection
registry loader. The captured live log's six seeded spawns followed that gate.

Therefore there is no evidenced missing source connection to add for this
warning. This is a source/data-path finding, not proof of every live damage
multiplier. Do not introduce a legacy-file fallback or duplicate protection
application merely to remove an early log message.

## Exact Next Dependency

1. Review the recorded compiler-process qualification failure. Source tests and
   object compiles completed, but owned `vctip.exe` did not exit within the
   bounded component wait. The unchanged worker cleaned up only its own helper.
   Do not silently treat that incomplete receipt as clean, increase cleanup
   allowances, modify the compiler or set undocumented toolchain switches.
2. Review the separately detected changes to the four external PowerShell 7
   files. No system repair, replacement, rollback or re-pinning is authorized by
   these project checkpoints. Windows PowerShell 5.1 was the unchanged host
   used for the last source checks/compiles.
3. Once the existing tool/resource limits are satisfied, compile the affected
   save-startup caller and create a **separate** combined candidate containing
   both corrections. Preserve the old candidate and results. Do not reuse the
   consumed private Tank case; prepare a new source-locked private case.
4. A live retry then needs fresh explicit foreground authorization. It must
   check actual assistance/leashes, return paths, first receipt persistence,
   natural check delivery and save/reload. No full matchup run follows merely
   from passing the offline checks.

The other accepted completion work still depends on real content/proof or
unapproved mission/promotion/economy decisions. No new Hold/Win rules, item
effects, placement defaults or counter conclusions were invented to avoid this
dependency. This is a bounded hold, not a claim that GeneralsAP is finished.

## Checkpoint Accuracy

The save-order note overstated a uniform CRLF convention: the original file
already had mixed CRLF and bare-LF lines (1,969 CRLF and 2,175 total LF). Its
all-CRLF diagnostic consequently reports false. No further formatting edit is
needed or performed. `offline-hold.json` records the current exact counts,
bare-LF comparison and source hashes, retaining earlier reports unchanged.
Only small source-hash/metadata checks ran for this hold; no tests were repeated.
