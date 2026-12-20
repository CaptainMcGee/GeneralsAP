# Tank Opening Automatic Checks

## Scope

This change adds one console-only check command and a passive recorder for a
future explicitly approved private Tank check. It does not authorize or launch
the game, a browser, a server, a GUI, or audio. Hidden Generals is not headless.
The current launch refusal remains in place. Combat settings, AP rules, authored
content, earlier evidence, saves, and playtest files are not inputs to overwrite.

The active checkout is `codex/ap-framework-main-integration`. The authoring
checkout remains a protected source. Starting hashes and repository inventories
are in `build/archipelago/tank-check-automation-20261031-a/baseline.json`.

## Combined Offline Command

Read-only description:

```powershell
python -B scripts/archipelago_check_tank_opening.py
```

Explicit console checks, using the existing private compiler:

```powershell
python -B scripts/archipelago_check_tank_opening.py check `
  --out build/archipelago/NEW-CHECK-DIRECTORY `
  --toolchain build/archipelago/tank-slice-resume-20261026-a/private-msvc
```

The command runs a fixed set of Python contract tests, the actual native
opening-money/wallet paths, and the passive recorder's native tests and affected
caller compilations. Each step has a time/output limit and uses the existing
owned-process console worker. It stops on failure, preserves the failed receipt,
and rejects a changed source tree during the check. It cannot accept arbitrary
commands or launch options. A new output directory is required every time.

This is not full game-save, harvesting, AP-server, rendering, or balance proof.

## Passive Record

The recorder observes actual starting-money assignment, actual supply deposits,
and the normal save/load boundaries. It does not issue orders, purchase units,
save/load the game, grant items, or modify money, statistics, or targeting.

It is disabled unless a future fresh private profile explicitly supplies
`TankOpeningObservation.json`. Binding includes the case, run, seed, slot,
session, source hash, and combat-profile hash. The supported check is the
Air Force player in Tank Mission04 with the private $3,000 opening. Ordinary
games and other missions cannot become this test implicitly.

`scripts/archipelago_prepare_opening_observation.py` can inspect or write a
configuration proposal to a new output directory outside the sealed case and
runtime. It validates the existing case plan and bindings, but does not install
the configuration. Existing private-profile allowlists still reject the new
file. A matched candidate and separately reviewed fresh-package support are
required before it can be used. Old cases must not be edited to enable it.

```powershell
python -B scripts/archipelago_prepare_opening_observation.py propose `
  --plan PATH/plan.json --out build/archipelago/NEW-PROPOSAL-DIRECTORY
```

This proposal explicitly says it is not installed or launchable. The command
does not prove that the selected candidate includes the recorder.

Output is bounded to 256 records, 16 KiB per record, and 128 owned objects per
snapshot. Snapshots contain money, object IDs/templates, unlocked groups, and
the received-item cursor. There is no routine video or frame-by-frame trace.
Output files are exclusive-create; an old result is never replaced. A final
status file records a clean close or failure. Saturation, interrupted output,
scope changes, or failed loading cannot become accepted evidence.

## Read the Result

```powershell
python -B scripts/archipelago_report_tank_opening.py `
  --recording PATH/TankOpeningObservation.ndjson `
  --status PATH/TankOpeningObservation.status.json `
  --attempt PATH/attempt.json `
  --out PATH/NEW-report.json
```

The report requires the matching normal-exit attempt receipt. It checks one
recognized $3,000 opening assignment, at least two positive supply deliveries,
an exact saved/restored snapshot, and another delivery after the last restore.
Save order, object identities, permissions, receipt cursor, and logical frame
are checked; corrupted or incomplete input produces `Needs review`.

Positive deposits establish that harvesting occurred, not that every income
multiplier or all possible supply routes are balanced. Changing receipts during
save/load needs review rather than a guessed pass. There is no purchase
classification or visual/audio judgment. No report grants AP qualifications.

## Delivery Status

The combined command passed at
`build/archipelago/tank-check-automation-20261031-a/combined/result.json`:

- 138 Python tests, including 31 report tests and 19 command/proposal tests.
- Actual opening-money, script dispatch, initialization, wallet and reconciliation
  paths exercised with inert services, including 24 map/difficulty dispatch
  cases. This tests code paths, not live mission openings.
- 68 real bounded file-writer assertions and 63 assertions against the actual
  observation function with inert game services.
- Actual native callers compiled: ArchipelagoState, ScriptActions, ScriptEngine,
  SupplyCenterDockUpdate, and GameState. Some are compiled by both focused steps.
- Source hashes were unchanged throughout the combined check. Each step exited
  successfully without a game, GUI, server, or audio runtime.

The completion preservation check passed over all 17,888 starting file hashes:
six reviewed implementation/fixture files changed, their exact dirty starting
bytes match the preserved backups, and no other pinned file changed or went
missing. All four repository HEADs stayed unchanged. The receipt is
`build/archipelago/tank-check-automation-20261031-a/preservation.json`. This covers
the protected authoring/submodule sources, settings, authored data, existing
results, and pinned playtest/package files. New check outputs are separate.

The ordinary Python AP dependency emitted its existing optional `_speedups`
warning and used its pure Python implementation; the tests passed.

Review tightened missing-load failure handling, unsupported mission-save
handling, pre-opt-in failures, duplicate-key rejection, restored frame checks,
and the requirement to see supply collection resume after loading. Initial
failed fixture output remains under
`build/archipelago/opening-recorder-20261031-a/native-a`; corrected native checks
and the final combined receipts remain separate. No historical evidence was
rewritten to make the new checks pass.

No new candidate has been linked. No old or fresh runtime has been armed with
this recorder. Remaining offline work is a separate matched candidate build
and reviewed opt-in support in fresh-package preparation/profile allowlists.
After that, using it in-game still requires fresh foreground authorization and
launch-path review. A later observed run must confirm the hook timing, real
save/load snapshots, and continued harvesting. Offline success does not replace
that acceptance or qualify additional AP progression rules.
