# First AP Save: Directory Preparation

October 26, 2026. Small approved reliability follow-up independent of the Tank
guard live check. Source work and three bounded source checks only. No compiler,
combined build, game, browser, server, installation or real player-save writes.

## Confirmed Ordering Gap

The previous Tank log recorded `Save not committed: cannot create exclusive
temporary save` during first receipt import, followed by successful saves.
`ArchipelagoState::init` selected the save path, imported receipts, and only
then created `saveDir`. Receipt import can call `saveToFile` immediately, so
the first transactional write could precede creation of its parent directory.

Moved the existing guarded `createDirectory(saveDir)` block before bridge-path
initialization, `loadFromFile` and receipt import. It is still guarded by a
non-null filesystem and nonempty save directory. No directory is deleted or
replaced. No new reset, item effect, progression rule or fallback is introduced.
If directory creation is denied, the existing transactional save-failure
protections still apply; this does not make a failed write count as committed.

`loadFromFile` still precedes receipt import. Every other method, including
the atomic save writer, destination-identity checks, replay cursor and reset
handling, is byte-equivalent after normalizing line endings. The existing
source's CRLF convention was retained.

## Evidence And Limits

New evidence: `build/archipelago/ap-save-init-order-20261026-a/`.
The exact dirty source before this change is `ArchipelagoState.before.cpp`.
`source.diff` shows only the moved block and its short comment.

Three source-wiring checks passed with no skips. They check directory creation
before the earliest persistence opportunity, reject the real preserved old
ordering, retain the initialized/no-filesystem/empty-directory guards, and
verify that other methods were not changed. Both bounded Python workers
completed with closed handles, empty owned jobs and no forced termination.
The 112 directly relevant source/data/candidate/previous-evidence files matched
apart from the intended source edit. No old results were rewritten.

The first report's `sourceNewlinesPreserved` field compared line **counts**,
not line-ending style, and reports false because the edit adds one comment
line. That original report is retained. `checkpoint.json` records the actual
CRLF/LF counts and the corrected style check rather than relabeling it.

These are source checks, not compiled-caller, disk-failure injection or live
first-receipt proof. The affected native caller still needs compilation, followed
by a separate candidate build when the recorded compiler-helper qualification
and external PowerShell drift are resolved. No toolchain workaround, system-file
change or cleanup-policy relaxation was made here.

The next game check still requires a new locked case and fresh authorization.
Keep the used Tank case and all guard-fix receipts intact. The current executable
contains neither the guard correction nor this initialization-order correction.
Do not start the full matchup run or substitute missing Hold/Win, promotion,
placement or counter proof with a development fixture.
