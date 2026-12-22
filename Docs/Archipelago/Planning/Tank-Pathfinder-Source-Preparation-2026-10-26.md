# Tank Pathfinder Offline Preparation

Follow-up: `Tank-Pathfinder-Event-Attribution-2026-10-26.md` adds source-level
scored-kill and mission-action observations. The limitations below describe this
earlier checkpoint; the follow-up does not establish a complete XP ledger,
normal completion, qualified mission evidence, or a clean native check.

This is source preparation, not a permit, a playable package, or earned-rank or
mission evidence. No game, browser, AP server, GUI, combined candidate, deployment,
or playtest installation was started or changed. The separately approved design
questions about acceptable rank grinding and Hold remain open.

## Fixture

`scripts/archipelago_prepare_tank_pathfinder_fixture.py` makes a new inert fixture
from the already prepared six-root Tank component. It validates that component,
preserves its combat profile and roots, and uses the established item registry for
exactly the six ordered group receipts in the one-run proposal. It includes earned
promotion and free-upgrade-v3 policies but grants no science, rank, points, upgrades,
money bonus, completed checks, mission wins, or medal. It validates Air Force's
Missile Defender, Humvee, Tomahawk, and exact Pathfinder build paths against the
real source facts. Pathfinder requires `SCIENCE_Pathfinder` independently. Removing
any one of the six receipts blocks a unit path requiring it in the focused tests.

The separate fixture and output hashes are under
`build/archipelago/tank-pathfinder-sourceprep-20261026-a/fixture/`. It does not
stage an executable or active user profile. Its observer configuration is a fixture,
not a permit. Old Tank launchers, packets, authored logic, settings and results were
not changed. The test unit paths establish AP source requirements, not actual
in-game production or a valid map location.

## Recorder

The source-level recorder is opt-in and only activates in the exact test seed,
slot, session, Tank map, Air Force local player, earned-promotion policy and
six-receipt context. It records actual player rank, XP, points, cash, Pathfinder
science eligibility and exact unit availability. It wraps the normal science
purchase with before/after observations, including purchases of other sciences,
without performing the purchase or changing the result itself. It includes the
actual unlocked-group snapshot, since native always-unlocked groups can coexist
with the six receipts. An active recorder stops on a state reset or mismatched
context. Output is exclusively created, flushed, and limited to 512 lines of
at most 2 KiB; old recordings are never replaced. It cannot write an acceptance
or normal-completion marker.

`scripts/archipelago_inspect_tank_pathfinder_observation.py` rejects mismatched
case IDs, malformed fields, duplicate JSON fields, bad sequences, missing required
groups, mismatched purchase pairs and truncated records. An interrupted pair is
reported as incomplete. Even a matching pair is explicitly **not qualified
evidence**. Both focused Python test files use synthetic rows and do not report
that a real promotion was observed.

## Verification and Remaining Gate

- Fixture tests: 3 passed. Observation reader and source-contract tests: 4 passed.
  The audited console worker closed cleanly for both. Receipts are alongside the
  fixture in `build/archipelago/tank-pathfinder-sourceprep-20261026-a/`.
- Native `/Zs` syntax checks of the changed `ArchipelagoState.cpp` and
  `GameLogicDispatch.cpp` returned compiler exit 0 with no compiler errors. Their
  workers are **incomplete**, not clean passes: the compiler's `vctip.exe` helper
  remained after its parent and the existing owned-job cleanup terminated it.
  A first syntax attempt also exposed a missing ATL include in the ad hoc
  environment; that failure is retained. No combined game was linked or built.
- Recorder I/O and lifecycle have not been exercised through a compiled component
  test or native game. Its current periodic state snapshots can miss intermediate
  XP gains and do not identify the source of kills. It does not yet establish a
  complete point ledger, starting assets, combat/camp events, or normal mission
  completion. It must not be used to prove an earned promotion or Hold/Win.
- The six-item receipt sequence is verified in the inert input, not yet observed
  through the actual current bridge/native runtime. Native session/slot/map,
  saved-state identity, actual load order, starting conditions and safe placement
  remain unverified. The earlier camp had path/guard warnings.
- Next offline work is a clean bounded native caller/component check and the
  missing kill/lifecycle/receipt observation and validation. Then a separately
  authorized isolated combined candidate, fresh profile and reviewed launch path
  are needed before any game check. Current background policy still refuses all
  game/GUI launches. A single exploratory attempt would not itself establish
  either a guaranteed earned-rank route or a mission rule.
