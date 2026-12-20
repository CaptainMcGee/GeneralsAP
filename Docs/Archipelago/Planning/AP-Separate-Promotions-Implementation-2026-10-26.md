# Separate General's Promotions

Current offline work sequence, October 26, 2026. Continue in
`codex/ap-framework-main-integration`; preserve the authoring worktree, saved
logic, frozen combat settings, historical evidence and playtest installation.

1. Pin and back up directly affected dirty source before edits.
2. Add one explicit per-general promotion registry with stable, separate AP
   items. Preserve existing item IDs. Ordinary base-faction entries and legacy
   Toxin aliases must not create extra promotions.
3. Add earned/shuffled YAML handling and connect actual AP ownership to the
   existing exact-unit/native-build-path checks. Earned remains the native
   default; missing earned rank/point proof must remain unavailable to logic.
4. Carry the seed's promotion policy through the bridge/native admission path.
   Store received permissions durably, replay them safely, apply only to the
   local matching general and preserve ordinary enemies/retail play. Shuffled
   permission does not grant the unit, buildings, XP or General's Points.
5. Test the affected Python/bridge/native source contracts with bounded,
   genuinely headless, audio-free helpers. Do not launch the game/browser/server,
   rebuild the combined executable, install, deploy or overwrite old results.

Defender upgrades are not player research grants. Upgraded-attacker evidence
must remain held until its exact research/acquisition rules are supported; do
not enable those results as part of adding separate sciences. Independent
Hold/Win and missing combat proof/placements are still separate content gates.

The earned path needs a noncircular proof that the required native rank and
points are available, including competing promotion costs. It is not permitted
to manufacture that proof by precollecting sciences, treating medals as wins,
or making every science callback true. Record any remaining limit explicitly.

## Implemented Source Path

The registry reserves ten independent per-general items at `270100200..209`.
Only referenced verified build paths for the three selected generals add items
to the pool. Base-faction Paladin/Hijacker records do not add named-general
permissions, and the preserved Toxin/Chem aliases do not duplicate items.
`general_promotions` defaults to earned and never changes existing settings.
The shuffled choice supplies a real AP ownership callback to the exact-unit
camp rules; unit, building and technology requirements remain required too.

The actual bridge emits typed, allowlisted `grant_promotion` receipts with the
original AP sequence. Native source persists a separate permission set and mode
in its version-5 snapshot before applying science to the matching local general.
It reconciles after loading a map/native save, respects live validity/grantability
and mission hide/disable restrictions, and does not charge points or add rank/XP.
Native script grants and point purchases cannot bypass an unreceived managed
permission. Ordinary players/enemies, earned mode, replay and menu paths remain
outside that restriction. Saved permissions are checked against admitted seed
starter selection, not merely a stale saved list.

Shuffled version-3 exports use `generalszh-foundry-promotions-v1`. Earned/legacy
exports keep `generalszh-foundry-v1`. This separate model gate is required so old
bridge/native builds reject the new semantics. It changes no frozen combat
profile, authored source hash, scaling, camp/check identity or historical evidence.

## Verification And Corrections

Receipts: `build/archipelago/ap-promotions-20261026-a/`.

- Final Python pass: **42 tests, no failures or skips**, including real AP
  CollectionState/Location rules, registered-world package/export hooks, selected
  general and every required building, separate promotion ownership, unknown
  policies, pool size/ID preservation, exact registry generation, and unchanged
  independent mission blockers. No full solvable-seed generation is claimed.
- Final actual bridge build: **zero warnings/errors**. **29 promotion checks**
  pass, including typed/scoped receipts, wrong IDs/generals, malformed policy,
  unsynced reconnect, replacement refusal with saved bytes unchanged, and actual
  inbound production. Existing receipt/reconnect checks plus **36 medal** and
  **28 mission-to-goal** checks pass as well. No socket/server was opened.
- Three actual x86 engine callers (`ArchipelagoState.cpp`,
  `ArchipelagoSlotData.cpp`, `Player.cpp`) compiled successfully with fresh
  headers. The separate audio-free console fixture passed **35 checks** using
  extracted production promotion methods and the real progress parser/receipt
  helper, including the bridge's actual inbound file. Engine objects/player
  notifications after admitted insertion are stubbed; these are not game tests.
- **Native verification limit:** the later distinct-model compatibility gate in
  `FoundrySlotValidation.h` was added after those caller compiles. Python and the
  final bridge pass exercise that new contract, but the final native parser
  compile is still pending. Do not claim the earlier object or fixture proves
  that later header change. No combined game was linked or installed.
- Astra reviewed the science API, native rank/point data and implementation.
  It caught a cache-recovery issue and script-grant dedup issue. Corrected-mode
  inbound now revalidates after failure, including restoration of previously
  accepted bytes. Internal science dedup uses raw membership, and rejects an
  unowned AP-managed science before notifying scripts or appending it.
- Initial bridge test build included old generated `obj` sources after output
  relocation. The project now excludes its historical `bin/obj` source files;
  old outputs were retained. The first native fixture conflicted with Windows'
  TRUE/FALSE macros; only that fixture was corrected/recompiled. A CRLF-sensitive
  preparation attempt and no-plan refusal are retained, not hidden or counted
  as passes. Successful production objects were not rerun to make receipts green.
- The first narrow source backup omitted `foundry_package.py`; its two exact
  substitutions were reconstructed into a separate original backup with that
  fact recorded. All other extended source/doc backups preceded their edits.
  Final preservation and owned-job closure are recorded separately; no legacy
  evidence, consumed launch case or playtest file was rewritten.

## Remaining Limits

Earned mode deliberately remains unavailable to AP science requirements until
it can prove mission-specific independent XP/rank and **combined** point costs.
Native defaults give one starting point; that cannot simultaneously pay for
Marauder and SCUD permissions. Scripts may change rank, caps and availability.
No earned rule or mandatory XP source was invented to bypass this dependency.

Upgraded-attacker research/salvage/micro results remain rejected by the evidence
compiler. Defender loadout support is not player research ownership or proof that
research cost fits a tested army budget. Those require exact supported research/
acquisition requirements and compatible evidence before admission.

The next native operation is narrowly compile-only: compile
`ArchipelagoSlotData.cpp` against the final compatibility header into a new object
directory, with the preserved tool/SDK/source pins. Do not rerun the successful
Python/managed checks unchanged. Any later native reader execution, combined
candidate link, or visible game qualification is a separate bounded operation;
the game/browser/server and playtest installation have not been used here.

## Final Parser Compile Closed

The later bounded follow-up successfully compiled `ArchipelagoSlotData.cpp`
against the final compatibility header. This supersedes only the pending-parser
compile statements above; original receipts/checkpoints remain historical and
unchanged. Compiler and owned worker both exited 0 with no forced cleanup, and
146 pinned inputs stayed unchanged. No passed suites were rerun. See
`AP-Promotion-Parser-Compile-2026-10-26.md` and
`build/archipelago/ap-promotions-parser-20261026-a/checkpoint.json` for exact
source/object hashes and closure. Earned availability, upgraded-attacker
research/evidence, mission/content completion and live qualification remain held.

Implementation and verification results will be appended after the checks.
