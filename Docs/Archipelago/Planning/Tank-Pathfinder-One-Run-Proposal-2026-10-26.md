# One Tank Mission and Pathfinder Check

October 26, 2026. **Proposal only. Not executable yet, not authorization, and
not a qualified AP rule.** No game, build, GUI, audio, server or deployment was
started. This narrows `Tank-Mission-Evidence-Case-2026-10-26.md` to one bounded
attempt and identifies the exact missing preparation.

## Case and Starting State

- **Mission:** Air Force player versus Tank General; `CHALLENGE_0`, `Mission04`,
  `Maps\GC_TankGeneral\GC_TankGeneral.map`, normal game difficulty. The tested
  map's SHA-256 is `a70ac3b0ed16442b6783784bb4dc0ca4fcd05a194ca208ba4463ca2c174f836c`;
  compare the full actual hash in the prior source inspection before any run.
  Use game speed 1x for this exploratory mission, not Combat Lab settings.
- **AP setup:** a fresh, explicitly test-only version-3 slot/session, no AP
  server or generated-world claim. Start generals `[0, 3, 6]` (Air Force,
  Tank, Stealth), play **Air Force only**, earned promotions, free-upgrade
  policy v3. No completed checks, locations, medals or Victory event; receipts
  start unconsumed. There are no cash or production items, upgrade items,
  pre-granted promotions or powers. Preserve native starting permissions.
- **Six exact test-only group receipts**, in this order and each once:
  `Shared_RocketInfantry` (270100001), `Shared_InfantryVehicles` (270100012),
  `Shared_WarFactoriesArmsDealers` (270100009), `Shared_Artillery` (270100004),
  `Shared_StrategyBuildings` (270100010), and `Shared_MiscInfantry` (270100013).
  The first five permit the proposed Missile Defender, Humvee and Tomahawk route;
  the sixth permits Pathfinder only after its separate earned promotion. A
  permission is not a free building or a spawned army.
- **Unmodified settings:** `startingCashBonus = 0`, `productionMultiplier = 1.0`,
  normal zoom, no forced power, no Combat Lab orders, no modified combat values.
  Use ordinary starting money, buildings, collection and production. The saved
  source template names an Air Force Command Center and one Dozer, but actual
  starting assets, bank, rank, XP, points and loaded INI values **must be read
  from this exact run**. In particular, `StartMoney = 0` is not a proven bank.
- **Camp:** reuse the already proposed six-root Medium Tank component only if
  its exact current source/profile and placement are revalidated: four
  `Tank_ChinaInfantryTankHunter` and two `Tank_ChinaTankBattleMaster`, root keys
  `cluster.tank.c00.u01` through `u06`, center `(1370.599839791881,
  731.4448688937007)`, spawn radius 225, defend 375, chase 500. This placement
  is not approved; the last real attempt reported guard/path warnings. Stop on
  those warnings or wrong ownership/position instead of silently moving the camp.
  A clean component result still does not approve a final camp placement.

## What to Observe

The human player must control this foreground game under the current policy;
no autonomous desktop input is authorized. Restrict the proposed Hold/Win
candidate to naturally built Missile Defenders, Humvees and Tomahawks plus any
unavoidable native starting assets. Do not build or use Pathfinder or use any
General's Powers for the candidate route. Do not grant extra units or funds to
force success. Capture actual starting assets, resource availability and any
unexpected native units rather than declaring them nonexistent in advance.

1. Verify exact mission/general, settings, receipt sequence, player and enemy
   ownership, starting economy, local rank/XP/points/sciences and legal build
   buttons. Record actual values; if the new observer cannot establish them,
   stop without guessing.
2. Observe normal enemy attacks, defensive losses, available resources and
   whether the base and production continue operating. Within the single
   600-second process limit, record all attacks that occur, with game frames and
   time. There is **no approved Hold duration**: even a successful observation
   is exploratory and does not automatically qualify Hold.
3. Before using Pathfinder, record where each XP gain came from, target owner,
   target identity, victim status and accumulated XP. Record rank and all earned
   and spent General's Points/sciences. At genuinely reached rank 3, while the
   Pathfinder unit item is owned and the actual button becomes eligible, buy
   `SCIENCE_Pathfinder` once through the normal promotion control. Capture the
   native cost and point/science state immediately before and after. Observe the
   Pathfinder build button, but do not deploy one in the candidate Win attempt.
   If rank, eligible purchase or safe funds are not reached in the time limit,
   record an incomplete result, not failure or a guessed guarantee.
4. Continue naturally and observe whether all enemy build facilities are
   destroyed and the map's normal victory sequence triggers. Record whether
   camps were avoided, partially attacked or cleared, and whether a camp blocked
   the only route. A Hard camp depending on this Win cannot be assumed necessary
   to obtain this same Win. A normal defeat, timeout or no engagement remains a
   recorded outcome, not a synthesized success.

The point ledger must show every native point gain/spend, not a separate virtual
budget for each unit or stage. This case tests one Pathfinder purchase only; it
does **not** prove that two separate promotions are simultaneously affordable.
The loose source's rank-3/1,500 XP and one-point cost are leads to compare with
the loaded game, not values to inject. No reward, rank, XP, points, science,
mission result or camp clear may be simulated by directly writing player state.

## Proposed One-Shot Path and Limits

The existing reviewed launch shape is shown for planning only, with a **new**
private case directory. These files do not yet exist and the command must not be
run until its build, fixture, recorder, admission, and path have been reviewed:

```text
Working directory: C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago\tank-mission-xp-20261026-a\runtime\Game
Executable:        <working directory>\generalszh.exe
Arguments:         -win -userDataDir C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago\tank-mission-xp-20261026-a\player-case\Profile\UserData\ -file Maps\GC_TankGeneral\GC_TankGeneral.map -apSmokeChallenge 0
```

The old source forces normal difficulty for this Challenge path. A new candidate
must establish that its Release build includes the guarded `-file` and
`-apSmokeChallenge` parser before these arguments are accepted. The existing
`-noaudio` flag is compiled only under `RTS_DEBUG`; it is **not** added based on
an assumption. Windowed mode is requested by `-win`, not a guarantee of focus
behavior. The visible game will take focus; do not launch while Matthew is using
another app or without his explicit fresh foreground request.

Prepare only private mute files: all five saved volume values zero and the
existing private `AudioOn`, `MusicOn`, `SoundsOn`, `Sounds3DOn` and `SpeechOn`
switches `No`. Hash both files and verify their loaded precedence in the new
candidate before any launch. Their source checks do **not** prove silence or
absence of audio-device initialization. Stop on audible output or any unexpected
focus/mouse capture; no hidden launch, system-wide mute, device changes or
desktop automation. Actual silence and focus behavior remain unverified.

One attempt only; **600 seconds from owned process creation**, including load
time. Start suspended, place only that process in its own job, then resume. On
deadline, request a normal user exit if it fits the existing limit; otherwise
terminate only that owned job using the existing bounded cleanup and mark the
run incomplete. Never kill by image name, touch other jobs/processes, extend the
deadline automatically, retry, restart, or reuse the consumed case/permit. If
safe ownership cannot be proven, do not launch. A fresh exact-case authorization
and reviewed foreground launch path are required; current background refusal
must remain intact until that separately authorized review.

Use one new private profile, no existing player save or system profile; no
save/load or restart within this one attempt. Preserve the private profile,
partial/complete records and failed receipts after exit. Never restore/reset
unrelated files. If a crash, force-close, disk/full-record limit or lost
observation occurs, retain partial files and mark them incomplete; never invent
a normal-completion marker. Rehash the original authored logic, combat settings,
historical results and playtest before/after. No AP-server acknowledgement or
full seed completion is claimed by the private file bridge alone.

The new observer should be read-only and bounded to **512 records of at most
2 KiB each**, plus a completion/health status in the private case. Record
mission-ready state, point/XP/rank changes, kill attribution, actual science
purchases, mission/camp events and 30-second base/economy snapshots. Flush each
record; stop and mark incomplete before overwriting or exceeding the limit. No
routine video, hidden desktop capture or movement/targeting commands. The
512-record ceiling is a recording safety limit, not a gameplay rule.

## Exact Prerequisites Not Yet Met

1. The only linked combined executable is the October 25 candidate
   `66f23b98107dae1e7c879cd7de4cf8631dddad114998ec93340b3be4e6a0a54e`;
   it predates the current guard, promotion and upgrade changes. A new isolated
   combined candidate and source/hash lock must be built separately; no such
   build is authorized by this proposal. Check disk space first: the previous
   private runtime copied approximately 2.87 GB, and the build helper required
   at least 4 GiB free.
2. The existing Tank packet and `archipelago_tank_once.py` accept **only one**
   Rocket Infantry receipt and an older profile. They cannot safely run the six
   receipt/promotion-policy case above. A fresh purpose-specific fixture, bridge
   verification, exact-item/zero-extra checks, version-3 policy and mute checks
   must be prepared and tested offline. Do not edit or reactivate the old packet.
3. The donor `NativePromotionObservation` is a **base-USA Paladin** observer;
   the integration candidate has no equivalent Pathfinder/rank/XP recorder.
   A bounded Air Force/Pathfinder observer and validator need source work,
   component tests and a new candidate before this evidence can be collected.
   Observing a rank-3 Pathfinder purchase once still cannot prove joint
   affordability of multiple promotions.
4. Starting rank/points, actual mission funds, loaded INI/override order, native
   XP availability, case duration sufficiency, and whether this exact camp is
   reachable are not established. The tested map script identifies the objective,
   not a guaranteed buildable army or safe route. The 600-second bound may end
   first; an incomplete attempt is not permission to repeat it automatically.

Only after those preparations and a fresh human approval may a visible, muted,
single attempt be considered. There is no qualified headless Generals runner.
Even a successful one-run observation is not sufficient to unblock a mission
rule, earned-XP guarantee, or the full matchup run without an evidence and
repeatability standard appropriate to the actual game.
