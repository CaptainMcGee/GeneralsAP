# Tank Camp Launcher: Offline Verification

October 25, 2026. Follow-up to
[the combined candidate preparation](Tank-Camp-Combined-Candidate-Preparation-2026-10-25.md).
This closes its pending PowerShell-wrapper check, not live game acceptance.
No game, browser, server, authorization, reservation or playtest replacement.

## Host Issue And Resolution

The earlier Codex command-host error reported an invalid signature in the
PowerShell 7 `System.Management.Automation.dll`. It did not reproduce when the
installed console hosts were started explicitly under the bounded console
worker: PowerShell 7.6.6 and Windows PowerShell 5.1.26100.9711 both returned their
versions with exit code zero. This does not establish the cause of the earlier
Codex-host failure or repair Codex's PowerShell hosting.

Use the explicit Windows PowerShell console path below for this packet. Its
parser and actual default wrapper invocation both passed. No system install,
PATH, execution policy, real launch authority or existing wrapper was changed.
No system-wide repair or new dependency is needed for this launch path.

Verified **check-only** command, run headlessly with bounded output/time and an
owned-job worker as in the saved receipt:

```text
C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoLogo -NoProfile -NonInteractive -File C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago\tank-combined-prep-20261025-a\player-case\Launch-Tank-Once.ps1
```

No `-Launch` was supplied to the real wrapper. Python bytecode writes were
disabled for this process, and PowerShell module-cache output was directed to
the new evidence folder. Neither setting changes launch permissions.

## Verified Path

The original wrapper checks the pinned Python and runner hashes, then passes
the exact private plan to `scripts/archipelago_tank_once.py`. The default path
validates that plan, the six-root Tank camp, candidate/runtime hashes, all
source locks, private mute files and unconsumed Rocket Infantry receipt. It
does not activate the profile or start a bridge/game/server.

The reviewed, still-disabled game path remains the same: the independent
`runtime/Game/generalszh.exe`, working directory `runtime/Game`, `-win`, the
external private `Profile/UserData`, `Maps\GC_TankGeneral\GC_TankGeneral.map`,
and `-apSmokeChallenge 0`. Air Force is the human side, Tank is the enemy,
`CHALLENGE_0` / `Mission04`. No settings, camp IDs, positions, stats or grants
were changed. The candidate hash remains
`66f23b98107dae1e7c879cd7de4cf8631dddad114998ec93340b3be4e6a0a54e`.

If a future request explicitly authorizes foreground work, the real launch
path still requires a fresh exact visible/muted one-shot native permit. The
guard precedes reservation and GUI creation. Maximum one launch, 600-second
bound, suspended creation before owned-job assignment, no retries, and cleanup
restricted to that job remain unchanged. This document grants no permission.

## Checks And Evidence

Evidence directory: `build/archipelago/tank-launcher-check-20261025-a/`.

- Original PowerShell wrapper parsed with zero errors; only the expected
  `Launch` switch and Python handoff were found. Actual default execution
  returned the expected offline-check success and no stderr.
- Five generated-wrapper checks passed: default arguments, explicit launch
  arguments, runner-hash refusal, Python-hash refusal and error propagation.
  Only a harmless argument-recording Python fixture received the launch switch.
  Paths with spaces and apostrophes were included. No game module was used by
  those fixtures.
- All 16 existing private-case/foreground-permission tests passed: session,
  receipt, extra-progress and source-drift rejection; pre-creation refusal;
  exact fresh/muted permission scope; one attempt; interruption; no automatic
  retry; and mock-only process/job cleanup. Real authority was replaced by a
  nonexistent synthetic location for refusal tests. Lifecycle APIs were mocked.
- An initial diagnostic action-name collision failed before PowerShell ran;
  it was corrected only in the new evidence helper. The original failed
  receipt is retained alongside the successful parser receipt.
- `verification.json` records final protected-file hashes and the exact host,
  command, candidate, plan and worker receipts. The final preservation worker
  has a separate completion/empty-job receipt. Original preparation files,
  settings, authored logic, historical results and playtest remain unchanged.

All work here is console-only and audio-free. Live graphics startup, actual
silence, mission access, camp behavior/placement, natural kill rewards and
save/reload are still untested by this follow-up.
