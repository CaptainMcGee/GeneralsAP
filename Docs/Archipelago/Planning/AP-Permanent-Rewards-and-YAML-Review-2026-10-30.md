# Permanent Rewards and YAML Review

## Approved Work Sequence

Matthew approved implementation of the plan on October 30, 2026. This section
supersedes conflicting proposals below. Work stays offline in the AP integration
worktree; no game/GUI/server/simulation, deployment or playtest replacement.

1. Protect both dirty worktrees and Foundry; implement versioned shared reward
   bounds, deterministic counts and rejection of unsupported delivery policies.
2. Repair opening-cash handling and implement immediate Starting Money increases
   with a wallet-bound saved watermark, then connect honest AP opening rules.
3. Add bounded production, building repairs, category discounts and Capture
   Training, plus grouped/shared-individual/per-general-individual unit modes.
4. Add sequential saved Production Delay/Radar Interference traps.
5. Run focused Python/bridge/compiled-native checks, prepare an isolated candidate
   only after the affected components pass, and verify preservation.

Normal mission cash remains the default. Starting Money also pays its capped
increase during the current mission. Individual mode is a YAML choice between
sharing established equivalent variants and separate selected-general items.
If meaningful capped rewards do not fill the selected locations, explain and
stop; never silently create tiny rewards, cash drops or extra traps. Supply
collection and vehicle servicing are excluded. Old seeds keep their identities
and semantics; no historical result becomes new combat or mission evidence.

Exact affected dirty sources are backed up under
`build/archipelago/ap-permanent-rewards-20261030-a/before/`. `baseline.json` records
both worktrees and the authoring Foundry submodule before implementation.

## Implementation Checkpoint One

Completed source work:

- Added the strict `RewardPolicy` and real AP option-class definitions for the
  approved ranges, defaults, disabled families and both individual-unit choices.
  The new option mixin is deliberately **not registered in the active world
  yet**: those settings must not appear functional before delivery is connected.
- Added exact pool accounting, capped useful copies, partial final increments,
  precollected benefits, bounded trap counts and readable shortage/excess errors.
  Supply Cache cannot be inserted into a new-policy pool. Precollected traps are
  explicitly unsupported in this first helper, rather than silently discarded;
  receipt delivery must settle their handling before enabling the final policy.
- Added opening-cash evaluation restricted to an explicitly qualified reference,
  source hash, mission, general and required items. The reference list is supplied
  by the qualified caller, not accepted from the opening's own claimed status.
  No production opening/Hold/Win evidence was added. This helper is not yet wired
  into the live world's access-rule installation or item classification.
- The actual `ArchipelagoState::update` now applies the legacy initial floor
  once, not every tick while the 90-second script-initialization window remains
  open. The existing script floor/window and legacy meaning remain identifiable.
  This is **not** the new additive opening or immediate-receipt delivery yet.
- Actual unit production records their paid price; cancellation refunds it.
  Production snapshot version 2 saves/loads the price. Version 1 retains the
  old current-price fallback. Corrupt prices below the legacy sentinel fail.
- Added a native wallet reconciliation helper for fixed openings, committed
  increases, spent money, older snapshots and seed/policy identity. It is not
  yet stored in `Player::xfer`, reconciled by the bridge or invoked in gameplay.
- The seed builder accepts an explicit future `reward_policy` argument but
  refuses to emit it while delivery is incomplete. Existing fixture/legacy
  exports remain on their existing contracts. Do not turn off this refusal
  without real bridge/native/persistence coverage.

Verification in `build/archipelago/ap-permanent-rewards-20261030-a/`:

- `policy-tests-final`: 30 Python tests passed (new policy, AP option parsing,
  pool/opening checks, existing camp/content and save-transition checks).
- `native-final`: native wallet arithmetic and the **actual** cancellation
  function passed; the real `ProductionUpdate.cpp` translation unit compiled.
- `queue-2`: the **actual** production writer/reader round-tripped version 2,
  read version 1 emitted by the preserved original function, and rejected
  malformed/truncated records. Fixture service types are inert, not an engine.
- `startup-1`: the **actual** update method passed earliest-frame, spent-wallet,
  expiry, richer-wallet and uninitialized controls; the real
  `ArchipelagoState.cpp` translation unit compiled.

Initial test failures are preserved, not overwritten: a fixture omitted the
engine TRUE/FALSE constants; the isolated engine compile lacked the ATL include
path; and a fixture caught an engine-style enum exception as an int. These were
fixture/setup defects, corrected before the succeeding targeted checks. Native
checks now report failed conditions through console returns rather than CRT
assert dialogs. All owned test jobs settled with closed handles.

No combined candidate was linked or packaged. No game, browser, GUI, AP server,
simulation or playtest replacement ran. Remaining work is the real saved-wallet
and receipt connection, mission-specific opening evidence, individual roster/ID
delivery, reward effects, trap persistence, world option registration and final
cross-language packaging. The historical review below is not a completion claim.

## Current Direction

### October 31: Fresh Corrected Tank Opening Package

Prepare one new private Air Force -> Tank case from corrected candidate `r31q/`
for Matthew's later $3,000 start, native supply income and same-process save/load
check. Reuse the unchanged current-profile camp proposal; do not regenerate
authored content or alter settings. Use only the existing offline packaging,
profile, file-bridge and native console checks. New outputs belong to
`build/archipelago/tank-opening-retry-20261031-a/`; the failed case, saves and
all previous receipts remain protected. No launch, permit, reservation, GUI,
server connection or playtest write is authorized. An unapplied later cash-item
proposal may remain in the standard package, but item delivery and its tests
are not part of this requested check.

Completed offline:

- New case **`tank-mission04-9ab1f62eaa4b`** is prepared in
  `tank-opening-retry-20261031-a/assembled/fresh-case/`. Candidate hash is
  `ca3ed781b576eb1cab836eabab4180d2c1543f84425d492cea7be91a72a57fe5`
  (`r31q/`), not the failed attempt's older executable. The case/profile and
  retail runtime copies are independent, not hardlinks to playtest or old saves.
- The exact policy is $3,000; initial item history is still only sequence-0
  Rocket Infantry, with no money, promotions, upgrades, production bonuses or
  completed checks. Air Force -> Tank remains `CHALLENGE_0 / Mission04` on its
  existing Normal mission path. The three camps, 22 root checks and frozen
  combat profile remain unchanged. Only this new fixture's session identity
  differs from the previous opening fixture.
- The private master-audio override and zero-volume settings validate without
  opening an audio device. The inert one-shot plan requests a normal visible
  window, has no hidden mode or automatic retry, and still has no launch
  authorization, reservation or attempt. No launcher or shortcut was created.
- **44 focused preparation tests passed.** The packaged production bridge ran
  in file-only, disconnected console mode; the native slot/receipt/wallet
  fixture passed using the actual prepared files. A $500 receipt and replay
  were exercised only in a separate verification copy, never in the prepared
  profile. Its original bytes remained unchanged. This does not test harvesting
  or the complete game save/restore path.
- `LATER-CHECK.md` limits the later foreground task to the displayed $3,000,
  the $800/$2,000 opening purchases, two ordinary supply deliveries and a save
  named `TankOpening_Corrected_A` followed by loading and further delivery.
  Stop on a wrong amount, missing base, unwanted audio, crash or unexplained
  money change. Cash-item delivery and camp fighting are not required here.

Receipts: `assembled/ready.json`, `assembly-worker/`, `preparation-tests/`,
`packet-check/verification.json`, and `preservation-report.json` under the new
directory. The source/candidate lock and protected baseline are rechecked; the
failed attempt and playtest are not output targets. Nothing was launched,
installed or qualified for progression logic. Actual starting cash, supply
income and full-game save/load remain explicitly unverified.

**Subsequent authorized foreground check: passed within this case's scope.**
Matthew later confirmed he could check, and the reviewed one-shot path launched
this exact private case visible, windowed and muted. He explicitly reported
`Visible and silent, $3,000` before purchases. The starting native/bridge files
were captured separately, then he was asked to build power and supply, observe
two deliveries, save/load near the base and confirm continued harvesting. His
report afterward was `It all seemed to work as expected`.

The native log independently records loading and completing `00000000.sav`
(lines 1774 and 2651 of the preserved `DebugLogFile.txt`). The private save is
2,331,467 bytes. The game then exited normally with code 0 after 215.891 seconds,
without timeout or forced descendant cleanup. No Generals process remained.
The exact consumed authority bytes were archived and released; no new attempt
or automatic retry is authorized. This case is now consumed, not unused.

The save, complete after-profile and game logs are preserved under
`live-20261031-a/after-profile/` and `after-game-logs/`; `starting-record/`
retains the baseline. `live-result.json` records human confirmation separately
from the native load/exit evidence, with hashes of the preserved copies.
`record_result.py` verified the current candidate/source lock, no money receipts,
no completed camp/location checks and the exact settled ownership record.
Prepared manifests and earlier failures were not rewritten as live successes.

This closes the scoped $3,000 opening, human-observed supply-income and
same-process save/load smoke check for Air Force -> Tank on Normal mission
difficulty. Delivery amounts and saved wallet values were not independently
traced. It does not qualify other routes, an income rate, mission survival,
Hold/Win, combat balance, received-cash catch-up or a natural AP server check.
No production evidence list, settings, authored logic or playtest files changed.
No additional game, browser, GUI or server was launched while recording this
result. The earlier preparation-time "unverified" flags remain historical.

### October 31: Opening Cash Script-Context Repair

The visible Tank attempt retained $13,000 despite the correct $3,000 policy
reaching native saved state. Its stopped profile and failure evidence remain
unchanged. Work now stays offline: preserve exact dirty source/evidence bytes,
reproduce the ordinary successful-script dispatch with the actual native
methods, repair the missing script context, and run focused opening/persistence
and caller compilation checks. No cash settings, mission qualifications,
combat behavior, playtest files or historical packages may change. No game or
GUI launches. Backup and verification outputs belong to the separate
`build/archipelago/tank-opening-fix-20261031-a/` directory.

**Cause and repair:** `ScriptEngine::executeScript` supplied the active script
name in its team and false-action paths, but omitted it in the ordinary
successful-action path used by opening scripts. The deliberately narrow cash
guard requires the reviewed mission/script/amount, so an empty name left the
native $13,000 assignment unchanged. The stopped native state had the correct
$3,000 policy and no money receipts; the policy was not the wrong amount and
no cash item explains the extra $10,000. `missionStartOptionsApplied` was not
proof that the wallet opening had been captured.

The runtime fix is two lines: set the active script name around the missing
dispatch, then clear it exactly like the other existing paths. Money settings,
wallet rules, mission scripts, combat settings and qualifications are unchanged.
There is no delayed reset, recurring cash floor or broader script whitelist.

Verification completed offline:

- Added an inert service fixture around the **actual** `executeScript`,
  `friend_executeAction`, money actions, AP opening/reconciliation methods and
  wallet writer/reader. The earlier fixture supplied the script name itself,
  which hid this missing integration step. Against the preserved original
  engine function, `reproduce-current/opening-test/stdout.log` shows
  `expected 3000, observed 13000`; the assertion fails. Against the repaired
  function, `native-final/` shows $3,000 and passes all 24 reviewed map/difficulty
  opening dispatches, ordinary/team/false paths, absent team instances, inactive
  scripts, difficulty/delay filtering, native default, no-AP, load, spending,
  later gifts, enemy player, wrong amount/policy, and called-script restoration.
- Existing failed-commit, replay and old-save controls still pass. The real
  `ArchipelagoState.cpp`, `ScriptActions.cpp` and `ScriptEngine.cpp` callers all
  compile. `qualification/` passes native admission, persistence and passive
  recorder writer/reader checks. These are bounded console programs with inert
  services, not a game engine or audio initialization.
- **156 Python regression tests passed** in `python-regression-current/`,
  including actual retail-map source inspection, reward rules, bridge/file
  preparation and preservation controls. Initial fixture type and Python module
  search-path failures remain in their separate receipts; they were corrected,
  not erased or treated as gameplay failures.
- A separate current candidate linked in `build/archipelago/r31q/`, with its
  production bridge and verified source lock. Native SHA-256:
  `ca3ed781b576eb1cab836eabab4180d2c1543f84425d492cea7be91a72a57fe5`.
  It was not installed, packaged into a runtime, or launched. Old candidate
  `r31p/` and the consumed failed private case remain unchanged; do not reuse
  that case or imply it contains the correction.

`baseline.json`, exact `before/` backups and `preservation-report.json` record
the protected inputs, expected source changes and unchanged authoring worktree
and submodules. No game/GUI, permit, server, simulation, playtest replacement,
cash item delivery or historical-result rewrite occurred. Reduced starting
cash, supply income and actual full-game save/load still need a later fresh,
explicitly authorized foreground check. No opening or Hold/Win qualification
was added by these synthetic tests.

### October 31: Fresh Tank Economy Case (Current Work)

Prepare exactly one unused Air Force -> Tank case offline: $3,000 initial cash
in its fixture only, $800 power and $2,000 supply costs, then native income and
save/load. Stage one later $500 Starting Money receipt as an unapplied receipt
patch, never a replacement live session. Keep the initial Rocket Infantry-only
grant, zero progress, 22 existing proposed roots and the current frozen combat
profile. Existing settings and authored files stay unchanged. No qualification
is granted by preparing or synthetically validating this fixture.

Use fresh outputs `build/archipelago/tank-opening-20261031-a/` and a short separate
candidate directory. The old linked candidate pins AP Python rules from before
the money checks; do not rewrite its lock or claim it matches current packaging.
Requalify and rebuild with existing isolated helpers. Regenerate only private
proposal/fixture files against the current profile; the older Tank component
contains historical Medium scaling and must not restore it. Reuse the existing
map/editor console survey and private-case assembly. No launch permission,
reservation, smoke flag, GUI, server, playtest write or automated gameplay.

Completed offline:

- Added the explicit `content` / `assemble` preparation command in
  `scripts/archipelago_prepare_tank_opening_check.py`; its default only describes
  the offline boundary. It composes existing preparation, survey, exporter,
  packaging, compiler and private-profile helpers rather than another runner.
- The separate current candidate is `build/archipelago/r31p/`, linked with its
  matched bridge and current source lock. Native SHA-256:
  `13762999895228f8cc247f5b5027dcab33e4a5a0eee8148e20d36f1e5209f87d`.
  Neither this nor the earlier candidates were installed or launched.
- The usable packet is `tank-opening-20261031-a/assembled-current/ready.json`;
  case `tank-mission04-6b1fa5fddd50`. Its `fresh-case/` contains an independent
  private runtime and unused muted profile. Air Force -> Tank remains
  `CHALLENGE_0 / Mission04`. Only the test fixture selects $3,000. The starting
  item history remains one Rocket Infantry unlock, with zero checks, money
  items, promotions or production bonuses. No existing seed/settings were edited.
- All 22 proposed roots and their identities/requirements are retained. The
  older six-root component's historical Medium scaling is replaced only in the
  new private derived fixture by the current frozen profile: Easy 2x HP/0.8x
  damage, Medium 3.5x/1.5x, Hard 5x/2x; starting ranks and no camp leveling stay
  unchanged. No old component or authored source was rewritten.
- `Staged/StartingMoney.receipt-proposal.json` binds a later sequence-1 $500
  item to this seed/slot/nonce and the existing receipt prefix. It is unapplied,
  has no session/progress replacement fields, and has no automatic application
  command. Live delivery must preserve the then-current session and progress.
- A real bridge cycle exposed a stale four-file assumption in private preflight:
  the current bridge also emits `Bridge-Status.json`. The initial `assembled/`
  setup and `assembly-worker/` failure are preserved and must not be used. No
  game ran. Preflight now accepts only an optional exact schema-1, disconnected,
  seed/source/profile-bound status with no connection, acknowledgments, errors
  or extra fields. Legacy packets without status remain supported. This did not
  remove or reinterpret the status report, reset progress or relax unknown-file
  checks. A fresh candidate/case was built after the checker change; the failed
  setup's files and candidate `r31o/` were not overwritten.
- **156 Python tests passed.** Current compiled native admission/progress/
  recorder checks also passed. The actual packaged bridge processed the starting
  and later-item files in a separate verification copy; replay kept its session,
  inbound and slot bytes stable. `native_tank_opening.cpp` accepted these exact
  files, checked $3,000 substitution, one $500 item, commit failure, replay,
  spending and wrong-seed rejection. The actual native wallet writer/reader
  passed round-trip and corrupt/partial-input rejection. These are inert console
  tests, not construction, supply income or full game-save acceptance.

Receipts: `regression-final/`, `nq-current/`, `packet-check-current/`,
`wallet-current/`, `assembly-current-worker/`, candidate `r31p/candidate.json`,
and `preservation-report.json`. `LIVE-CHECK.md` contains the brief foreground
procedure. In particular, reloading a post-item save must not repay the item;
loading a pre-item save may legitimately pay its missing $500 once to catch up
with AP ownership. Neither event is supply income.

**Stop point:** the unused profile remains byte-identical after all verification.
No launch reservation, permission, browser, GUI, game, server or simulation was
started. Playtest, settings, authored logic and historical results stay intact.
Supply delivery, initial enemy pressure, actual display/silence, complete base
restore and combined-game money/save behavior still need the separately
authorized foreground check. No opening or Hold/Win qualification was added.

#### Authorized Foreground Attempt: Starting Cash Failed

Matthew explicitly requested this one visible, windowed, muted launch on October
31 after preparation. The exact launch path, native/bridge identities, mute
files, desktop state, memory and absence of conflicting games/reservations were
reviewed. The existing case-bound native launcher and external single-use
authority were used unchanged; no generic background launch was enabled.

Case `tank-mission04-6b1fa5fddd50` started from its private runtime, PID 31076.
Matthew reported **$13,000, not $3,000**, and supplied a confirming screenshot.
The attempt was stopped immediately through its owned launcher/job. No automatic
retry, later money receipt, income test or save/load test followed. No Generals
process remained, and the exact owned central grant was archived/released.

Evidence is in `tank-opening-20261031-a/live-20261031-a/`: original private
profile copy, stopped after-profile, screenshot, issued grant, process/stop
receipts and `failure.json`. The prepared `ready.json` remains a historical
offline-preparation record; the reserved/attempt markers and live failure now
take precedence. This case is used and must never be reset for another launch.

The slot, real bridge inbound **and native saved AP state** all contain the
correct version-2 money policy, initialCash 3000, step 500, cap 4000. The saved
AP state has zero money receipt sequences and `missionStartOptionsApplied=true`.
That marker is not evidence that the native wallet was correctly initialized.
The configuration reached the process, but the normal mission amount remained.
The failure is therefore in real startup cash handling/order/context, not a
missing exported policy. Its precise cause is not yet established.

Before any new foreground attempt, investigate the actual mission initialization
and script-money path offline using these preserved files. Do not replace this
with a recurring wallet clamp, give debug money, retune costs, or infer income or
Hold/Win proof. Existing settings, authored logic, old results and playtest were
not changed. The screenshot proves a visible/windowed scene; silence was not
separately confirmed by Matthew. No production opening was qualified.

### October 31: Mission-Opening Source Checks (Earlier Checkpoint)

Continue offline from the economy-cost audit. Compare all eight editor mission
maps with retail, check exact player starts and all nine generals' campaign
routes, validate the 24 difficulty-specific cash scripts, and inspect real supply
definitions plus scripts that change them. Reuse existing map/script readers and
console geometry helpers. Survey terrain without rendering or native execution.
No position, cost, combat setting, authored rule or result may be changed.

Backups and new receipts: `build/archipelago/mission-openings-20261031-a/`.
Retain source facts separately from live qualification. Do not populate the
trusted opening or Hold/Win lists from these checks. Explicitly flag unavailable
campaign routes and any unknown script/geometry behavior instead of assuming all
72 mission/general pairs are legal or safe. Finish with a bounded regression and
a preservation check, then list the exact remaining live checks. No launches.

Completed:

- Added `scripts/archipelago_audit_mission_openings.py`. It reuses the existing
  archive, map, script, economy and campaign readers; writes only a new report;
  and stops on changed inputs, map mismatches, ambiguous entries, unknown cash
  conditions or new campaign/persona overrides. The native cash whitelist must
  match exactly. Disabled, dead and script-exported supply objects do not count
  as initial resource candidates. Resource names alone are not enough.
- All eight editor maps equal the decompressed retail mission bytes. Each has
  one `Player_1_Start` and source-defined nearby supply candidates. All 24 cash
  assignments are active, one-shot, unconditional on their matching **game**
  difficulty: $16,000 / $13,000 / $10,000. This is not camp-tier scaling. Supply
  stock adjustments and other local-money actions remain separate script facts;
  neither their stock nor possible future earnings are credited to the wallet.
- The nine native general campaigns contain **65** of the 72 possible map/general
  entries. The seven absent entries are each named mission's own general:
  Air Force, Laser, Superweapon, Tank, Nuke, Toxin and Stealth. Infantry and
  Demolition have entries for all eight maps, and all nine have Boss entries.
  The existing `findAPChallengeMission` refuses missing/self-match entries.
  Do not schedule these seven as live opening tests, invent their mission IDs,
  or qualify a later AP opening for them. No campaign or AP access rule changed.
- The Laser map has no `ThePlayer` placeholder. `GameLogic.cpp` explicitly
  supports this with its neutral/civilian-exempt relationship fallback and Laser
  uses `<Local Player>` for its cash actions. The first checker incorrectly
  required that placeholder everywhere; `focused-1/` retains that failure. The
  checker was corrected to describe the actual source path, not change gameplay.
  Actual Laser hostility/ownership still needs live confirmation.
- Added `scripts/archipelago_survey_mission_openings.mjs`. It reuses the editor's
  CPU-only WASM map reader/height sampler and existing water, cliff and sampled
  connectivity helpers; no renderer is created. All starting-building bounding
  discs have zero sampled out-of-bounds, wet, cliff or unknown-cliff warnings.
  The closest supply on every map has a terrain-only ground connection. Two
  further Boss candidates and one further Toxin candidate are disconnected by
  this terrain-only model; that does not prove inaccessibility to aircraft or
  native units. No supply/power building position is selected or approved.
- **113 Python and 10 Node tests passed.** Actual AP hooks/packages and existing
  cash, promotion, pool and mission guards remain covered. New negative controls
  reject changed maps/source bytes, ambiguous campaigns, unexpected cash resets,
  false branches, delays, disabled groups, fake resources and invalid geometry.
  Actual output assertions cover all eight surveys, 65 campaign entries and
  continued zero opening qualification. AP's existing pure-Python LocationStore
  fallback warning remains nonfatal. Console jobs closed; cleanup is unchanged.

Current receipts in the fresh directory: `source-audit-current.json`,
`terrain-survey-current.json`, `regression-current/`,
`geometry-regression-final/`, and `preservation-report.json`. Earlier draft and
failed receipts are preserved; the `*-current.json` pair pins the completed
checker. No production opening or Hold/Win evidence was added. The AP code,
combat settings, authored files, old results, candidate and playtest were not
changed. No native build, deployment or launch was needed for read-only checks.

#### What Still Needs A Live Check

Start with **one fresh Tank mission as Air Force**, not a full matchup run or 65
playthroughs. Only after fresh foreground authorization and launch-path review:

1. Verify the real Command Center/builder spawn, legal power/supply construction,
   native free collector, successful docking and actual income. Terrain-only
   connectivity ignores objects, bridges, camp boundaries and scripted changes.
2. For any reduced-money opening proposed for AP logic, verify the actual owned
   kit and cash threshold under initial enemy pressure. Do not grant every item,
   fund it with debug cash, or assume a future supply payment before it arrives.
   Repeat only for additional routes/settings that are intended to be qualified.
3. Verify real Starting Money receipts, spent funds and save/load together, with
   no duplicate opening/top-up payment and no lost ownership. Offline wallet and
   AP-state tests already pass, but are not combined-game acceptance.
4. When qualifying Laser routes, confirm the native no-placeholder relationships
   and `<Local Player>` money binding in the actual mission.

Successful economy opening tests alone do not establish Hold/Win, camp counters,
seven-medal admission or natural Boss victory. Those remain separate. Until the
needed mission-opening evidence is qualified, reduced-money generation stays
blocked even where its static economy is affordable.

### October 31: Safe Starting Money (Earlier Checkpoint)

Implement source-checked minimum costs for the nine playable generals' ordinary
starting bases: the existing Command Center and builder, power where required,
and the first supply building with its native free collector. Do not charge for
that collector twice, use the Combat Lab's cheapest-equivalent prices, assume a
future income payment, or let production/discount rewards replace missing cash.
These costs are affordability checks, not evidence of safe supply access, mission
survival, Hold/Win, or a camp counter. Independently qualified mission openings
remain required for reduced starting cash. Keep the native-money default intact.

First back up exact affected dirty sources and pin relevant sources in both
worktrees and Foundry. New receipts go only to
`build/archipelago/opening-money-20261031-a/`. Add route-specific shortfall/capped
reward diagnostics, connect the floors to qualified opening validation, and test
boundary amounts, disabled rewards, rounding, wrong routes and missing evidence.
No game, GUI, browser, server, simulations, playtest writes or settings changes.
The earlier linked candidate remains historical; changed AP Python sources will
need a fresh source lock before a later package can claim to match them.

Completed offline:

- Added `economy_openings.py`: ordinary economy costs are Air Force $2,800,
  Laser $2,700, Superweapon $2,900, Tank/Infantry $2,500, Nuke $2,700 and each
  GLA general $1,500. These retain the initial Command Center and builder, pay
  actual route-specific power/supply prices, and do not buy a second collector.
  Air Force's free collector really is `AFG_AmericaVehicleChinook`, distinct
  from the ordinary purchase label. Its retail definition and harvester flag
  were checked, not guessed from the name.
- Added the read-only `scripts/archipelago_audit_opening_money.py --game-root
  <retail-root>` command. It checks pinned retail archives and effective loose
  objects, exact starting kits, initial builder menus, prerequisites, costs,
  baseline AP permissions, power and the one-shot free-collector definitions.
  Missing, layered, changed or unsupported facts stop the audit. The receipt
  pins relevant integration/native source separately from retail definitions.
- Qualified opening records now fail if their stated cash requirement is below
  the general's ordinary economy cost. Existing mission/general/source/reference
  checks remain. Reports expose the starting amount, shortfall, extra Starting
  Money copies needed, capped reachability and missing mission-opening proof for
  every selected route and map. Production and unit discounts never fill cash.
- Example: starting Tank at $1,000 needs three default $500 Starting Money
  copies just to afford its $2,500 economy. This does not grant a counter or
  factory, promise safe income, or establish Hold/Win. Disabled/capped money
  cannot manufacture an affordable route.
- All **107 tests passed** in `regression-final`, including nine focused money
  tests, actual AP CollectionState rules, actual world hooks and packaged import,
  existing pool accounting, source reproduction, promotion and mission guards.
  Threshold loops cover all nine generals and multiple step/cap boundaries.
  Audited console jobs closed their owned processes with no overflow or timeout.
  AP emitted only its existing pure-Python LocationStore fallback warning.

Receipts: `economy-source-audit.json`, `synthetic-readiness.json`,
`cash-examples.json`, `regression-final/`, and `preservation-report.json` in the
fresh output directory above. Synthetic examples are explicitly not generation
content. The first two outer regression invocations stopped before worker launch
(PowerShell quoting, then the worker's required absolute output path); no test or
game ran in those attempts. Existing runner/cleanup rules were not changed.

**Still unresolved:** actual supply placement/access, successful initial object
spawns, safe income under mission pressure and independent Hold/Win. No production
opening was qualified, and custom-money generation remains blocked without that
evidence, even if the static cost is affordable. Native money retains its prior
contract rather than acquiring a new proof claim. No native or bridge semantics
changed, no new candidate was built, and nothing was installed or launched.

### October 31: Combined Offline Candidate (Earlier Checkpoint)

Continue the approved offline work by qualifying the combined sources and linking
one fresh candidate plus matching bridge. Preserve all settings, authored data,
results, old packages and playtest. No game/GUI/browser, startup, audio or server
launch. Linking is not gameplay acceptance or permission to generate an incomplete
real seed. Custom cash still needs independent economic-opening proof.

Fresh outputs and exact affected-source backups:
`build/archipelago/ap-permanent-rewards-20261031-a/`. Snapshot both dirty worktrees
and authoring Foundry first. Reuse existing console workers and build entry points.

Build audit found that `cmake/lzhl.cmake` uses the direct population form of
FetchContent: the installed CMake 3.31 documentation explicitly says this form
ignores the fully-disconnected options. The existing script supplied a local
source override, but this module did not consume it. Fix local-source selection
and fail before download when offline inputs are missing. Do not infer whether
any historical build actually used the network from this source finding.

Also extend source qualification to the combined headers and AP overlay so old
small-test receipts cannot qualify changed reward rules. Run bounded console
regressions, refresh the actual inert native admission/save/recorder checks, then
build into a fresh isolated directory. Stop on missing dependencies, qualification
failure, unexpected writes or a failed build; preserve failed receipts.

Completed: the separate combined game candidate and production bridge linked.
The successful candidate is in the deliberately short `build/archipelago/r31c/`
directory, with checks and failed attempts retained in the dated milestone.
Neither executable was installed or launched. No runtime/profile package was
activated and no production AP seed was admitted.

Verification and material findings:

- `build-tests-final`: 16 tests passed, including actual CMake local/missing
  dependency selection without compiler or download execution, PowerShell
  parsing without running the build script, changed reward-header/AP-rule/IDL
  rejection, log saturation rejection and private compiler preservation.
- Fixed both download fallbacks for explicit offline builds. LZHL now uses the
  supplied local source, validates its files and refuses a missing override.
  Missing installed ZLIB stops instead of falling back to a Git download.
  Normal non-offline fallback behavior is unchanged. Frozen dependencies and
  installed tools were not edited or downloaded.
- Native qualification now hashes the combined engine headers, AP overlay,
  templates, build resources and configuration sources. Its source hashes are
  rechecked after the console tests. Build output now goes through the existing
  owned worker with a 16 MiB bound per stream rather than unbounded redirected
  build logs. Incomplete logs fail qualification; cleanup rules are unchanged.
  Bytecode suppression is process-local and avoids new source-tree caches.
- `managed` passed 735 promotion/replay/persistence assertions and existing
  legacy receipt, medal and goal checks. `native-repaired` passed 2,145 actual
  extracted native admission/reconciliation, persistence and passive writer
  assertions. Synthetic writer output remains explicitly unqualified evidence.
- `reward-connection` passed the actual AP synthetic 83-item export through the
  managed bridge and native reader, including all 96 shared items and every
  exact member, disabled money families, policy changes, saved ownership and
  interrupted writes. This fixture is not substituted for real camp content.
- The first full build (`candidate/`) exposed a real Windows include-order bug:
  the SDK `max` macro expanded `std::max` in `APSequentialTraps.h`. Parenthesized
  calls fix compilation without changing arithmetic, durations or scheduling.
  `windows-macro-final` deliberately includes the real Windows macros first and
  verifies countdown clamping and no same-frame handoff to the next trap.
- The second build (`candidate-repaired/`) hit a compiler-generated output path
  of exactly 260 characters. The same source's object existed at a 251-character
  path in the first attempt. A new short output path resolved this without any
  Windows setting, registry, source relocation or retry of unchanged arguments.
  Keep later candidate paths short as well. Both failed attempts remain saved.
- `candidate-short-worker` completed all 1,082 native build steps, linked the
  production bridge with zero managed warnings/errors, rechecked the source
  lock and closed naturally with no remaining owned processes or GUI launches.
  Native upstream compiler warnings remain in the bounded log; a successful
  link is not a claim of warning-free upstream code or gameplay acceptance.

Candidate hashes: native `337d300f5b83b86aa8498b8d6d10780603d1744f10cb7b23ee6344be2e29bb1b`;
bridge DLL `57519779f0831ef04767a37cf9354b20fe4222dbbae0aded7d7d8220bc065a8a`.
`r31c/candidate.json` and `r31c/source-lock.json` bind the exact files and sources.
The source lock includes the Python world, but this is not yet a runnable AP
content package or proof of full seed generation.

Preservation baseline: `baseline-source.json` contains 10,896 relevant source
hashes and branch/submodule status. A whole-tree/media scan did not finish
promptly and only that owned read-only scan was stopped. The bounded source
snapshot excludes retail movies, ignored historical binaries and result files;
affected pre-edit hashes were reconstructed from exact backups taken first.
Its first attempt incorrectly assumed the authoring tree had the integration
build helper; that failure is retained and the corrected source scan completed.
All new outputs are in the dated milestone or `r31c`, never historical result,
authored-data, settings, active profile or playtest paths. Final source rehash and
candidate verification are recorded beside the milestone receipts.

Final `preservation-report.json` verified nine intended existing-source/test/doc
changes with matching pre-edit backups. No settings/authored Data, authoring or
Foundry source changed; all three recorded branch heads are unchanged. The final
status comparison found no unexpected new source files. Candidate/bridge hashes
and the linked source lock match. All qualification and build jobs settled with
closed owners, empty owned jobs, no forced cleanup and no GUI launches. Whitespace
checks passed. Historical packages, runtime profiles and results were not replaced.

Remaining work has not been relaxed: safe custom-cash opening proof, independent
mission Hold/Win, real counter/content completion and exact pool balance. A later
gameplay check requires fresh explicit foreground authorization. No one needs to
operate Foundry to deliver or review this build.

### Shared Units and Custom Starting Cash (Current Work)

October 30 continuation: qualify shared purchase permissions conservatively from
the pinned retail definitions, then connect custom opening cash through the
existing Python, bridge, native policy and saved wallet. Keep exact general
prerequisites and separate promotions. Uncertain variants keep separate items;
combat-only similarity is not permission equivalence. Custom cash applies once
to a source-reviewed mission opening, never to ordinary gifts or restored saves.
Unsupported mission openings and unproved economic access remain blockers.

Exact dirty source backups and a three-repository hash baseline are in
`build/archipelago/ap-permanent-rewards-20261030-a/shared-cash-20261030-a/`.
No settings, authored data, evidence, old packages or playtest files are output
targets. All checks are bounded, audio-free console checks; no gameplay proof
or full generation is implied.

Completed this connection offline. Earlier checkpoint statements that these two
delivery paths refuse are historical, superseded by this section. Defaults and
selected settings are unchanged: use explicit permanent reward mode to select
the new options. Native starting money remains the default.

- Shared mode now has 96 purchase permissions covering the existing 117 exact
  entries. Twenty matching sets share items; the rest remain separate. The
  pinned retail comparison includes full object definitions, resolved native
  command buttons, intrinsic faction sciences and production starting rank.
  Only route/price/time prerequisites are ignored for sharing, and they remain
  enforced separately. Unknown inherited/layered definitions stay separate.
  This does not qualify or merge any combat evidence. Original exact IDs,
  Foundry IDs, engine labels and attachment reservations are unchanged.
- Added a separate persistent shared ID registry, generated Python/C#/native
  catalogs and immutable schema-2 shared delivery. Ownership is selected-general
  aware, and every native member still uses its own build tree and separate
  promotion. Existing sessions cannot swap modes or mix keys from both modes.
- Connected custom 1000..10000 opening cash, including when Starting Money
  rewards are disabled. The reviewed initial local-player setter is replaced
  once; ordinary gifts, enemy money, unknown scripts and loaded saves are not
  rebased. Post-commit reward increments retain the saved paid watermark and do
  not refill spent money. All 24 opening actions across the eight challenge maps
  were checked against the actual map script chunks. The inspector now accepts
  the engine's valid final Parameter::PERCENT enum (51), needed by the Nuke map.
- AP preflight names missing custom-cash opening proof explicitly for each map.
  No starting-money floor, mission alternative, promotion availability or combat
  qualification was invented. Unproved low-cash configurations remain blocked
  even if a transport-only candidate can carry their settings correctly.

Verification receipts in `shared-cash-20261030-a/`:

- `python-complete`: 128 tests passed, including real AP directory/.apworld
  imports, selected-route rules, pool counts, source reproduction, stable/reserved
  IDs, rank separation, custom cash with disabled rewards, eight explicit opening
  gaps, existing-mode rejection, and existing mission/counter/upgrade safeguards.
- `transport-4` and `final-shared`: an actual AP export from explicitly synthetic
  content, with 83 pool items, passed the real managed bridge and native shared
  slot/receipt parsers. All 96 shared items and every exact member were exercised
  under their proper general, with malformed data, wrong identities, disabled
  cash receipts, replay and valid-but-changed policy negative controls.
- Real extracted native purchase/ownership functions passed every exact member.
  The actual saved-progress writer/reader passed shared ownership, interruption,
  failed replacement, replay, retry and corrupt-file checks. `final-shared`
  reuses the matched compiled console fixtures rather than recompiling unchanged
  code. Their inputs and outputs remain separate from the earlier receipts.
- `general-compat`, `money-compat`, and `opening-final`: old per-general and old
  money policies still pass bridge/native receipt and save checks. The actual
  mission arm, SET/GIVE dispatch, wallet serialization and reconciliation paths
  passed fresh starts, spending, receipt-write failure, reload, wrong seed/policy,
  blocked persistence and transitions. Real `ArchipelagoState.cpp`,
  `ArchipelagoSlotData.cpp`, `ProductionUpdate.cpp` and `ScriptActions.cpp` callers
  compiled in isolation. No game executable was linked or packaged.

Failed receipts are retained. An early unit test expected an AP item for the
already-free Toxin Rebel; it was corrected to test the stronger Toxin RPG variant.
Three prior tests still asserted the former deliberate delivery refusals and
were updated for the now-versioned contracts. A bridge test omitted its saved
session file; that fixture was fixed. A malformed policy exposed a real typed
string-read exception, now rejected cleanly without modifying a session.

Preservation: `preservation-first.json` found 36 intended existing-source/test/doc
changes, all backed up before editing, and no authoring/Foundry/settings changes.
The baseline covers tracked and nonignored source files, not a claim to have
rehashed every ignored historical result. Every test output used a fresh
milestone directory; historical evidence, settings, authored exports, retail
archives and playtest were never output targets. New shared registry/audit files
are generated contracts, not alterations to the existing unit registry.

Still separate work: qualify safe custom-cash openings and independent Hold/Win
routes; complete real content/counter coverage and exact pool balance; link a
new combined candidate when separately scoped; and obtain explicitly authorized
gameplay acceptance. No game, GUI/browser, server, simulation or audio ran here.

### Wallet Save Connection Followup

#### Current AP Pool and Access Connection

Continue offline October 30 after the attachment/trap milestone, in the existing
integration worktree. Backups and fresh receipts: `pool-20261030-a/`. Preserve
settings, authoring/Foundry, authored data, combat evidence, packages and playtest.
No game, GUI/browser, AP server, native gameplay or simulation launch.

Connect an explicitly selected permanent-reward path to actual AP item creation,
pool accounting, selected-general access rules and candidate seed export. Keep
the existing mode/default identifiable. Register existing approved item IDs,
not new filler or locations. Enforce useful caps and starting-inventory counts;
refuse pool shortages/excess, unsupported shared equivalence, unsupported custom
cash delivery and unqualified economic requirements. Optional rewards cannot
replace a missing combat answer or a separate native promotion. Keep mission
Hold/Win and seven-medal Boss admission independent. Route-aware unit ownership
must be used for both camps and mission alternatives; full generation still
requires the actual content and independently qualified mission/opening rules.
Synthetic packages exercise components only and never enter qualification lists.

Implemented the actual world connection. `reward_mode: existing` remains the
default and retains the old fixture/pool behavior. Explicit `reward_mode:
permanent` uses the approved RewardOptions, bounded counts and selected generals.
All 117 genuine unit IDs and reward/trap IDs are now registered without changing
old names/IDs or reusing attachment reservations. Buildings, technology, native
upgrades and separately earned/shuffled promotions remain distinct. Grouped mode
keeps grouped permissions; individual-general mode installs exact unit access in
both camp and mission rules. Cosmetic aliases with identical build trees remain
valid; conflicting build trees stop. Shared-individual mode still refuses until
full-ability equivalence is established. Custom initial cash still refuses:
native custom-opening delivery is not implemented, and no safe floor was guessed.

`reward_pool.py` composes seven medals, genuine native prerequisite groups,
selected individual units when enabled, applicable free upgrades and the chosen
promotion policy, then bounded lasting rewards and optional traps. It accounts
for starting inventory, rejects wrong-route/excess/disabled copies and requires
an exact location count. It never adds Supply Cache, drops required items,
increases caps or creates locations. `start_inventory_from_pool` is explicitly
unsupported in this path because AP replaces removed items with filler; the
new mode has no unbounded filler. Existing-mode behavior remains unchanged.
Reward configuration and pool inventory are frozen across generation hooks.

`reward_openings.py` connects explicit money/production requirements to access
and progression classification. Its production opening list and trusted
references remain **empty**. Only a trusted current-source opening can require
these rewards; otherwise they are useful, not a substitute for missing counters.
Optional promotions never become required merely because items are present.
Native starting cash preserves the existing assumption, not a claim that an
opening was measured. No economy number was copied from combat-lab army budgets.
Hold/Win proof and seven-medal Boss admission remain independent; all unproved
mission routes continue to block normal production generation.

Candidate seed export now composes the previously verified money, unit, work,
support and trap contracts, requiring free-upgrade catalog 3. It selects the
strongest existing component model, rather than inventing a model the readers
cannot consume. The blanket component-export refusal is superseded; this is
not removal of the world's production-generation/content/mission gates.

**Material integration finding:** current AP data already contains the approved
Easy 2x HP / 0.8x damage, Medium 3.5x HP / 1.5x damage, Hard 5x HP / 2x damage
profile `58f79b0ba61b48175011330445748c1ddb97ed55b457971d80d9e0cef2c14712`.
Generated native/C# reader sources still contained the older `b1ec...` profile.
Earlier synthetic transport tests replaced the profile in their fixture, hiding
the mismatch. The new direct AP-export test correctly refused it. Regenerated
only those two derived reader sources from the existing protected profile;
canonical Data JSON was checked byte-identical and was not copied or edited.
Historical evidence/packages were not regenerated or relabelled. Old-profile
bundles are explicitly reported incompatible, not silently updated. The new
parity test checks the full parsed profile in both readers, not just a hash.

Verification under `pool-20261030-a/`:

- `python-qualified`: 130 affected tests passed. These include actual AP
  CollectionState ownership, route/general separation, missing buildings,
  technology and separate promotions, independent mission gates, economic
  classification, caps/counts, alias handling and current-profile parity.
- Actual AP world hooks and directory/`.apworld` resource loading passed in
  grouped, individual-general and individual-general-with-traps cases. Missing
  mission proofs still refused normal `generate_early`; subsequent component
  hook tests were explicitly synthetic, not successful production generation.
- `transport-2`: an actual AP-exported synthetic 83-item pool passed through the
  real managed packet/session/export handlers and compiled native shared slot/
  receipt parser, without replacing its combat profile. Duplicate delivery did
  not change ownership, money/production legacy totals stayed neutral, and
  received items created no completed checks. No AP server or engine services.
- `native-slot`: the actual native slot-reader caller compiled against the
  corrected generated profile. No game executable was linked, installed or run.

Preserved initial failed receipts: a test still expected unit IDs to be absent
from the world's registered item dictionary; synthetic fixtures omitted their
own unlock-category metadata/imported the option class from the wrong module;
and six older checks assumed a 65-item catalog or purchase-only research before
the accepted free-upgrade implementation. Updated these assertions/fixtures to
test stable IDs, current permissions and explicitly synthetic historical menu
diagnostics. No real upgrade/counter admission was relaxed to pass them. The
direct transport profile failure remains preserved as `transport-1`.

Extended the existing `archipelago_check_foundry_readiness.py` console tool with
explicit `--reward-policy` and `--promotions` inspection. It reports unsupported
policies, count mismatches and old profiles without repairing the input. On the
preserved Tank proposal (`real-readiness`), it finds three camps / 22 roots / zero
qualified counters; all 16 Hold/Win routes are unproved. That small test slice
has 29 fillable AP locations (22 roots plus seven mission victories), versus 73
items under the inspected approved-default grouped policy: 44 too many. It also
has the older profile. Exit 2 is the expected blocked-readiness result. This is
not a recommendation to add 44 dummy checks, delete upgrades or alter balance;
the full-world camp/mission content is not complete. The inspection policy is a
new local report input, not a changed YAML/preset or an enabled real seed.

Remaining qualification is real current-profile counter evidence, complete camp
placements and independent Hold/Win/Boss routes; custom cash and shared individual
items remain unsupported. A later separately authorized candidate build and
foreground gameplay pass are still required. No Foundry operation is needed.

Final preservation reconciliation records exactly 25 intended existing-source
changes, each with a starting-byte backup. No authoring/Foundry or Data file
differs from the starting hashes; the persistent item registry and protected
combat profile remain byte-identical. New modules, tests, inspection inputs and
receipts are additive. Prior results and packages were never write targets;
playtest was untouched. All console jobs ended with closed owners and empty
owned jobs. The preservation command's exit 1 enumerates intentional source
edits; the real-content readiness command's exit 2 correctly reports blockers.
No game, GUI, browser, audio device, AP server or simulation was launched.
This checkpoint supersedes older statements below that RewardOptions is not
registered or that every permanent-policy component export is forbidden; it
does not supersede missing-evidence, mission or production-generation gates.

#### Current Attachment Correction and Sequential Traps

Continue offline on October 30 after the discounts/capture milestone. Exact dirty
backups and fresh receipts are under `traps-20261030-a/`; preserve authored sources,
combat settings, prior results and playtest. No game/GUI/server or simulation.
Remove the four verified mounted Overlord objects from individual item output,
keep their IDs reserved and use the parent tank permission for configured
loadouts without removing any authored upgrade requirements. Rebuild generated
Python/C#/native catalogs together; do not reinterpret previous catalog hashes.

Traps use immutable seed-bound policy and original receipt identities. Only the
head of the queue counts down; each saved 5-15 active-game-minute delay starts
after the previous effect finishes. Each effect lasts the configured 15-45
active seconds. No wall-clock catchup, overlapping effects or replay rerolls.
External committed AP progress is authoritative across older game saves and
mission changes. Checkpoint active time once per logical second and immediately
commit receipts/transitions before applying effects. A forced close can extend
the current delay/effect by less than one second, not erase or reroll it.
Radar interference is a separate player-only restriction, never enableRadar.
Production Delay skips a bounded fraction of work ticks without canceling paid
queues, refunding money or moving completion backwards. New full seed output
remains blocked pending remaining pool/opening/shared-unit work and live checks.

The attachment correction is implemented in all three generated catalogs. There
are now **117** individual unit items; all 121 registry IDs remain reserved with
no renumbering or reuse. The current catalog hash is
`a2e7df8875f1a326e672263a35e96f2fd589726c314a29f165e169e73ea7ff82`.
The four mounted-object labels resolve to Nuke Overlord or Tank Emperor only for
their purchase permission. `can_field` also requires explicit parent purchase
build facts and evaluates both parent and configured-loadout requirements. An
attachment with no parent build tree remains unavailable, not automatically
usable. This preserves buildings, technology, separate promotions and upgrades.
Existing experimental policies with the prior catalog hash are not migrated or
relabelled. Their files remain preserved and require an explicitly fresh policy.
The earlier 121-entry blocker below is historical and superseded by this fix.

Sequential traps are connected as a separate internal v3 component model,
`generalszh-foundry-sequential-traps-v1`, with `trapPolicy` schema 1. No active
world option or new complete seed output was enabled. Python derives the policy
from the approved RewardPolicy; disabling traps emits no trap policy. Original
AP receipts 270100405/406 become `queue_trap`, with exact names and kinds, not
mutable totals. The bridge does not invent or overwrite game timing. Policy
replacement, wrong player/seed, unsupported versions/types and forged item names
or IDs are rejected. The default trap percentage remains zero.

AP progress version 10 saves the entire ordered receipt history, chosen delays,
remaining waits, active durations and finished entries. The native writer
refuses deletion or rollback of committed trap history; readers stage and
validate before replacing live state. Disabled policies cannot carry trap state.
Delay selection is a repeatable seed/slot/original-sequence hash with bounded
seconds, independent of combat RNG. No receipt replay can reroll it. External AP
progress is never loaded from an older game snapshot, so loading an older game
does not resurrect a finished trap. A restart or mission/save transition may
discard fewer than 30 uncommitted active frames; time is checkpointed in whole
logical seconds, not counted while loading, paused, in menus or offline.

Production Delay defaults to 25% less work during its 30-second effect (approved
bounds 10%-25% slowdown, 15-45 seconds). Its evenly spaced skipped work ticks
cover unit/research queues and the existing common Dozer/Worker construction
path. It does not change native prices, progress denominators, paid-order
refunds, permanent Production ownership, repairs, object health limits or combat
stats. Radar Interference only adds a local player's temporary `hasRadar` query
restriction. It never changes radar counts or the mission's disabled flag;
expiry exposes the current native radar state rather than forcing radar on.
Unbound retail games, wrong generals and ordinary enemy/camp players remain
outside both effects. Effects are gated on clean committed matching policy.

Current offline verification:

- `python-qualified`: all 69 Python tests passed for affected reward/catalog/
  content rules, including the tightened parent-build requirements and retained
  technology, facility, promotion and loadout requirements.
- `individual-regression`: actual managed receipts covered every one of the
  117 catalog entries, replay, wrong item/general identities and persisted
  sessions. Actual native permission and save/reload/pending-write tests passed.
- `transport-combined`: the actual Python policy -> managed packet/session ->
  native receipt/save connection passed. All 100 native trap receipt/save/replay/
  timing/effect assertions passed, including combined money, individual units,
  production, repairs, all four support families and traps in one saved profile.
  Duplicate/replayed or conflicting receipt IDs, malformed/truncated saves,
  interrupted writes, failed file replacement, policy replacement, history
  rollback/deletion and wrong general were refused while preserving progress.
  Python/native delay vectors include UTF-8 and original sparse/large sequences.
  Single-type/max-delay policies and all allowed slowdown percentages were
  checked. Actual queue work, construction work and radar query functions were
  exercised with inert types; the native import caller compiled, but was not
  executed as a live game service.
  The real AP state, slot reader, Player, ProductionUpdate and DozerAIUpdate
  callers compiled. No game executable was linked or launched.
- `support-regression`: the existing discount/capture bridge/native checks,
  combined money/unit/production/repair ownership, actual capture snapshots and
  all eight affected callers still passed after the new trap connections.
- `legacy-startup`, `queue-regression` and `refund-regression`: actual older opening behavior,
  version-1/2 queue snapshot writer/reader checks still passed. No paid-price or
  cancellation implementation was changed by this milestone; actual cancellation
  still refunds the recorded paid price with its preserved legacy fallback.

The first backup reconstruction for the Dozer caller was refused because its
line endings did not match the starting hash. The corrected archival copy
matches that exact starting hash. Both receipts remain preserved. No retail
archive extraction, runtime deployment, GUI, browser, game, server or simulation
was used. Final verification and preservation reconciliation follow below.

Final preservation check (`preservation-worker` / `preservation-differences.json`)
finds exactly 27 intended existing-file changes, all in the integration worktree
and all with exact starting-byte backups. No baseline authoring/Foundry or Data
file changed; the persistent item-ID registry is byte-identical. New trap
helpers/tests and fresh receipts are additive. The verification exit 1 lists
intended source edits, not a failed authored-data check. Its snapshot contains
three absent-path sentinels from passing the older snapshot as a pins mapping;
those do not replace the independently recorded source-file hashes and none
changed. This source rehash is not a claim that every ignored binary or historic
result was rehashed. Prior packages/results were never output targets; all
runtime packaging and playtest paths remained untouched. All bounded workers
settled with closed owners, empty owned jobs and zero admitted GUI launches.

This completes the scoped attachment correction and offline sequential-trap
connection, not a finished playable reward mode. Remaining work is full-ability
shared-unit equivalence, honest pool/access-rule integration and qualified
mission openings, followed by a separately prepared combined candidate. Native
trap timing across real save/reload, mission transitions and production/radar
behavior still needs a later explicitly authorized foreground check. No such
launch is authorized by this milestone.

#### Current Discounts and Capture Milestone

Continue offline after production/repairs. Use the already approved discount
default of 5% per copy, 10% cap per category (bounds 2%-5%, cap 5%-10%); ordinary
Capture Training defaults to 5% time reduction per copy, 20% cap (bounds 5%-10%,
cap 20%-25%). Preserve native prices first, discount only new local army-unit
purchases, and retain recorded paid-price refunds. Exclude buildings, builders,
collectors and money hackers. Apply Capture Training only at the start of the
ordinary infantry capture preparation; preserve native interruptions, target
rules, animations, ownership and in-progress saves. No ability/upgrade is granted.
Backups are under `support-20261030-a/before/`. No GUI/game/server/simulation or
deployment; the full reward mode remains disabled.

This milestone is now connected offline. `unit_support_rewards.py` derives the
four families from the same approved `RewardPolicy`, retaining item IDs
270100401/402/403/404. `unitSupportPolicy` schema 1 carries the exact enabled
flags, steps, caps and canonical identity. Its distinct version-3 component model
is `generalszh-foundry-unit-support-v1`, with free-upgrade catalog 3. The bridge
emits `grant_support` with original sequence, exact family and item ID. Session
identity, disabled families, forged names/IDs, malformed bounds and policy
replacement are rejected before ownership changes. Existing money, individual
unit and work policies can coexist; no complete playable mode was enabled.

AP progress version 9 saves four independent receipt sets and the immutable
policy beside the shared cursor. Duplicate/cross-family receipt IDs, cursor
overflow, unknown families and unsupported policy changes are refused. Actual
writer/reload/replay/failure tests preserve committed bytes and pending state;
the reader also refuses a changed bound support policy without erasing live
ownership and can recover by rereading the unchanged correct file. No new
permission bypasses a unit, building, science, technology or capture upgrade.

Pricing review separated purchase quotes from native valuation. The original
`ThingTemplate::calcCostToBuild` body is unchanged, verified against its exact
pre-milestone source, so bounties/score/value queries are not discounted.
`calcPurchaseCostToBuild` applies one category discount after native general,
category and handicap modifiers. It rounds upward to stay within the advertised
cap, prioritizes Aircraft over Vehicle for aircraft with both flags, and leaves
structures, Dozers, harvesters, money hackers, unknown categories and nonlocal
players unchanged. The actual affordability, build-assistant, tooltip and queue
payment paths use that same quote. The queue still saves/refunds its paid price;
native passenger/quantity rules and the legacy unrecorded-price fallback remain.
No template values, upgrade prices or enemy/camp purchase costs were modified.

Capture Training only selects a shorter timer at the beginning of
`SPECIAL_INFANTRY_CAPTURE_BUILDING`. Packing, range, target ownership, booby-trap,
upgrade and command-interruption rules remain native. Laser Lock, Black Lotus,
hackers and other effects are unchanged. Animation completion and capture FX use
the chosen duration. Receiving/replaying an item during an attempt does not
reapply it or reset progress. The original native effect-dispatch function and
update body (apart from the bounded ownership guard) are verified unchanged.

SpecialAbility snapshot version 2 saves the chosen capture duration and original
player index. Version 1 retains its native remaining timer and invents no AP
history. Malformed/truncated state, wrong ability and invalid player indices
are rejected. An ownership change aborts the shortened attempt before the last
preparation tick can trigger its effect. Native cleanup and persistent reset
clear the extra capture fields. No automatic capture or power cooldown reset
was introduced. Save compatibility here is isolated module proof, not a new
claim of whole-game save/load acceptance.

Verification under `support-20261030-a/`:

- `python-audit-final`: 64 affected Python tests passed, including caps, disabled
  families, receipt identity, purchase-path wiring and conservative integer
  rounding. Full new-mode output remains explicitly refused.
- `delivery-qualified` passed actual Python -> bridge packet/session/inbound
  handling. `category-qualified` is the latest native check, covering actual
  60 actual price/affordability, capture eligibility, AP save/reload/replay, failed write
  and replacement, policy replacement/recovery, category independence and
  combined money/unit/production/repair/discount/capture receipts.
- Actual capture preparation, continuation, animation timing, ownership guard,
  cleanup, old/new snapshot writers/readers and corrupt-input controls passed
  against inert audio/draw services. No audio devices or rendering were created.
- Eight actual affected callers compiled: AP state and slot reader, template
  pricing, SpecialAbilityUpdate, ProductionUpdate, Player, BuildAssistant and
  ControlBarPopupDescription. No engine executable was linked.
- `retail-categories-qualified` verified the 18 supported builder/collector/
  money-hacker purchase templates against pinned INIZH.big and PatchINI.big
  plus present loose object overrides. Their real native flags exclude them;
  sample infantry/vehicle/aircraft flags also match the category selector.
- The later `retail-menu-qualified` check also follows the producer's initial
  and upgrade menus to actual UNIT_BUILD buttons. It finds 123 army purchase
  labels among the source-verified supported-general rows: 38 Infantry, 67
  Vehicle and 18 Aircraft. This includes starter units, not just shuffled items.
  A menu witness proves a purchase exists, not that its upgrade or production
  prerequisites are currently satisfied. Parser controls cover uppercase END,
  comments, partial file overrides and initial versus upgraded menus.
- `work-purchase-regression`, `refund-regression`, `queue-regression` and
  `legacy-bridge` passed production/repair, recorded-price refunds, actual queue
  snapshots (including the older format) and grouped/reconnect compatibility.

Failed receipts are retained: capture snapshot rejection needed the engine's
`SC_INVALID_DATA` declaration from GameState, and the read-only category audit
initially assumed every source row named a general and guessed a 20-unit minimum.
It now skips base-faction rows and checks the exact 18 relevant route templates.
The initial general cost-hook approach was superseded by purchase-only quotes
before qualification, to prevent unrelated valuation effects.

The broader source audit found a separate **individual-unit catalog blocker**.
The existing 121-entry generated catalog includes four attachment labels with no
factory UNIT_BUILD witness: `Nuke_ChinaTankOverlordBattleBunker`,
`Nuke_ChinaTankOverlordGattlingCannon`,
`Nuke_ChinaTankOverlordPropagandaTower` and
`Tank_ChinaTankOverlordGattlingCannon`. Their verified build facts describe
configured loadout prerequisites, not standalone factory purchases. The earlier
claim that all 121 entries are exact purchased roots is superseded. Before that
mode is activated, the generator must distinguish purchased roots from their
configured attachments and preserve reserved IDs for removed entries. Do not
alter the authored source, combat identities or historical results to repair it.
This milestone records the gap; it does not silently regenerate the catalog.

Intermediate menu audit receipts are retained, including the initially misleading
Demolition findings. The audit originally treated uppercase END as case-sensitive
and the last CommandSetUpgrade field as the initial producer menu. The corrected
read-only check includes both initial and declared upgrade menus; all five
Demolition infantry rows have purchase witnesses. Those earlier audit reports
must not be used to remove Demolition units from a real item pool.

Final baseline rehash (`preservation-final` and
`preservation-differences-final.json`) finds exactly the same 28 intended
pre-existing integration-source changes as the earlier reconciliation, with no
additional changed baseline paths. No authoring-worktree/Foundry, authored Data,
protected combat settings or result path differs. The verification command's
exit 1 reports those intended source edits, not an unexpected preservation
failure. New helpers/tests and bounded receipts are additive files. Every new
console worker completed with closed owners and an empty owned job; no GUI
launch, audio-device initialization or game process was admitted.

Remaining approved work is sequential traps, full-ability shared-unit equivalence,
the purchase-root catalog correction, active pool/access-rule integration with
honest count failures, broader qualified openings and final combined packaging.
Historical unfinished-discount/capture
notes below are superseded by this checkpoint. Combat settings, authored source,
results and playtest remain unchanged. Nothing was launched in the game, GUI,
browser or server, and these results are not live gameplay acceptance.

#### Current Bounded Production and Repairs Milestone

After exact individual-unit delivery, continue the approved production/repair
dependency offline. Backups for this milestone are in `work-20261030-a/before/`
inside the existing isolated evidence directory. Connect explicit bounded policy,
original item receipt identities, committed saved ownership and player-only
native effects. Preserve old production semantics, native low-power/factory
effects, builders' normal healing rules and paid queue refunds. Both Dozer and
Worker repair through the existing common repair state; do not modify shared
healing templates or service vehicles. Full new-mode output stays disabled.
No game, GUI, browser, server, deployment or simulation is authorized.

This milestone is now connected offline. `work_rewards.py` derives the component
policy directly from the approved `RewardPolicy`: Production adds 10%-25% per
copy up to 50%-150% bonus (default +25%, +100% cap); Building Repairs adds 5%-10%
per copy up to 25%-50% bonus (default +10%, +50% cap). These are additive AP
bonuses, not caps on the game's final native factory/general effects. The item
identities remain Production 270100007 and Building Repairs 270100400.

`workRewardPolicy` schema 1 contains both bounded families and canonical identity.
The internal version-3 model is `generalszh-foundry-work-rewards-v1`, requiring
the current free-upgrade catalog; money and exact-unit component policies can
coexist. Old readers reject that model. It is not an active YAML/content mode.
The bridge emits `grant_work` with original sequence, exact item ID and family;
it never substitutes a mutable legacy production total. A new-policy inbound
must keep that legacy total at 1. Disabled families, wrong IDs, changed policy,
wrong seed/player and malformed bounds are refused before session mutation.

AP progress snapshot version 8 stores the policy and separate production/repair
receipt sets with the existing cursor. Receipt IDs cannot collide between work
families or with money, exceed the saved cursor, or appear under a disabled
family. Actual import defers nested writes and commits ownership/cursor together.
Effects derive from unique committed receipts on demand, without repeatedly
multiplying cached stats. Dirty, blocked, wrong-seed or wrong-general contexts
return normal speed. Existing version-5/6/7 semantics and bound-policy replacement
protections remain identifiable; no automatic session migration was added.

Production uses the existing local-player unit/building/research timing paths,
retaining native general, low-power and multiple-factory effects. Free AP research
still completes through its existing free-upgrade path. Existing queued units
continue to use native elapsed frames against the current total duration; a new
Production reward can immediately advance displayed completion. No queue frame,
price, refund or saved paid-cost format was reset. Future temporary slowdowns
need their own progress-preservation check because increasing that native total
can otherwise move displayed percentage backwards; no trap behavior was added.

Building Repairs multiplies only the normal health amount immediately before
the existing sole-benefactor healing attempt in the common Dozer repair task.
Worker's Dozer interface uses that same state with its own native rate. It requires
the local builder and target to have the same owner and the target to be a normal
structure; bridges, bridge towers, landmarks, GLA holes, camp roots and vehicles
are excluded. No max-health, regeneration, construction, repair drones, service
vehicles, ordinary enemy healing or worker supply-gathering rule changed.

Verification in `work-20261030-a/`:

- `transport-final` passed actual Python policy -> managed packet/session/inbound
  -> native slot/receipt parsing -> actual AP writer/reader. Its 163 native
  assertions include caps, partial final benefits, replay, failed writes and
  replacement, successful retry, corrupted reload, old version-5 production,
  policy replacement refusal and combined money/unit/production/repair ownership.
- Extracted actual unit/building and research timing methods passed checks for
  local versus enemy scope, native general timing, low power, factory count,
  minimum timing and free upgrades. Actual repair math passed at separate
  synthetic Dozer/Worker rates, including camp/enemy/vehicle/hole/bridge controls.
- Real `ArchipelagoState.cpp`, `ArchipelagoSlotData.cpp`, `DozerAIUpdate.cpp`,
  `WorkerAIUpdate.cpp`, `ThingTemplate.cpp` and `Upgrade.cpp` compiled using the
  qualified console tool path. No engine executable was linked.
- `python-2`: 58 affected Python checks passed. `individual-regression` passed
  the full 121-row exact-unit bridge/native/save checks. `money-regression` passed
  money delivery again. `refund-regression` passed native wallet/refund checks
  and compiled the real production caller; paid-price cancellation is unchanged.
  `legacy-bridge` passed existing grouped receipt, reconnect and conflict checks.

All failed receipts remain: an early source-wiring test looked for Worker's
Dozer interface in the implementation rather than its header, and a fixture
encountered the Windows `min` macro. Both were corrected in the test helpers,
without changing system headers, combat behavior or qualification policy. The
overflowed first Python failure log remains marked incomplete, not accepted.

Full permanent-reward output is still refused. Remaining approved work includes
discounts, capture timing, sequential trap persistence, full-ability shared-unit
equivalence, honest active pool/access-rule integration and broader opening
evidence. No Hold/Win proof or combat result was added. These checks are inert
offline connections, not in-game timing, save/load or balance acceptance.

`work-20261030-a/source-differences.json` found only the 22 intended existing
integration source/test/doc changes against the original snapshot. No authoring,
Foundry, combat-settings or existing source-data difference appeared. Historical
results and packages were not rewritten; every check used a fresh directory.
All accepted console jobs closed with zero remaining owned members and no GUI
launches. The preservation helper's exit code 1 reports expected source edits.

#### Exact Individual-Unit Delivery Connected Offline

The next delegated milestone after Tank money qualification implements exact
per-general unit permissions, without enabling new reward output or replacing
existing grouped items. Current dirty bytes for affected files were backed up
under `individual-20261030-a/before/` inside the existing isolated output folder.

`archipelago_generate_individual_units.py` reads saved verified build facts and
freezes 121 non-baseline, buildable unit permissions across the nine supported
generals. It excludes unavailable/beta/attachment entries and keeps existing
baseline units baseline. Verified catalog aliases pointing to the same actual
purchase object share that exact permission and retain every source unit ID.
Persistent IDs occupy 270110000-270110120 in
`Data/Archipelago/contracts/individual_units_registry.json`; removed IDs stay
reserved and labels/order cannot allocate replacements for existing keys.
The generated Python, bridge and native catalogs share hash
`708715eeb4abeb545e83f587f25036cfce6557bfd75f780b78ec772f09defad2`.
The source hash and exclusions are in `individual-20261030-a/catalog/report.json`.

The existing Combat Lab resolutions explicitly exclude abilities and purchased
upgrades and explicitly do not authorize AP item aliases. They therefore cannot
qualify full shared individual-unit permissions. **Shared individual mode remains
blocked**, not guessed from stripped names or reused combat families. Both modes
remain in the approved work plan; only exact per-general delivery is qualified
by this checkpoint.

The component contract is `unitUnlockPolicy` version 1 with exact mode, catalog
hash and immutable identity; its distinct version-3 model is
`generalszh-foundry-individual-units-v1`, requiring free-upgrade catalog 3. It may
carry the independently validated money policy. Unsupported modes, old models,
unknown catalogs and policy replacement are rejected. The actual bridge emits
`unlock_unit` with original AP sequence, exact registered item ID and exact key.
It validates the full known history before mutating the session. Wrong names,
generals, seed/player and replay are covered; no category grants are synthesized.

AP progress snapshot version 7 saves the policy and `receivedUnitItems` beside
the existing receipt cursor; version 5/6 remain identifiable legacy/money saves.
Actual native import adds unit entitlements under deferred persistence. They are
unusable while progress is dirty or blocked. Native permission checks require
the exact committed unit and selected native `Faction...` player template;
existing grouped units cannot bypass this branch. A narrow guard in the actual
unit queue rejects a missing individual permission before reserving exits,
queuing work or withdrawing money. Ordinary enemies, baseline units, grouped
sessions and unbound retail games retain their existing paths. No stats,
buildings, technology, upgrade or promotion are granted by a unit item.

The Python route helper replaces only the unit's reviewed category permission,
retaining its native producer tree, facilities, technology and science checks.
It is not yet installed into active production access rules or the default item
pool. Full permanent-reward output and active YAML registration remain disabled.

Verification under `individual-20261030-a/`:

- `python-purchase`: 54 affected Python checks passed, including stable IDs,
  deterministic cross-language catalogs, exact aliases, selected generals,
  missing facilities and separate science requirements.
- `transport-final`: actual managed packet/session/inbound handling passed all
  121 registered unit rows. Native slot-policy/receipt parsing, atomic file
  write/replace failures, old-policy refusal, corrupt data and replay passed.
- `actual-save`: 11 assertions ran the **actual** AP state writer and reader,
  using the existing connected progress fixture: unit/policy/cursor round-trip,
  replay, failed write with pending state retained, successful retry, and corrupt
  reload without ownership loss. The actual permission and purchase-guard methods
  passed controls for all 121 entries and independent native faction mappings.
  Real `ArchipelagoState.cpp`, `ArchipelagoSlotData.cpp` and `ProductionUpdate.cpp`
  compiled. No game executable was linked or launched.
- `legacy-bridge` passed existing grouped receipt/reconnect checks;
  `money-regression` passed the actual bridge/native money path again.

Failed early checks are retained: duplicate catalog aliases were initially
rejected rather than resolved; a bridge negative control exposed a missing
individual seed/player comparison, which is now enforced; an inert fixture
redeclared Windows TRUE/FALSE macros. The native player-template convention was
also checked against the existing promotion/upgrade registries, not inferred
from faction-side names.

Remaining work is full-ability shared-unit equivalence, active item-pool/access
rule integration with honest count failures, remaining permanent effects and
traps, broader mission-opening qualification and final combined packaging.
There was no game, GUI, browser, server, simulation, playtest replacement or
change to combat settings, authored logic or historical results.

`individual-20261030-a/source-differences.json` reconciled the original protected
snapshot. Its 21 changed existing files are the intended integration sources,
test helpers and this note; no authoring-worktree, Foundry, settings or existing
source-data difference appeared. New catalog files and isolated evidence are
additions. All owned console jobs closed with no remaining job members. The
preservation helper's exit code 1 denotes those expected source edits.

#### Fresh Tank Opening Connected Offline

The fresh-mission money gate described below is now connected for the Tank
challenge only. `opening-source-proof` inspected the actual bundled Tank map
(`a70ac3b0ed16442b6783784bb4dc0ca4fcd05a194ca208ba4463ca2c174f836c`). Its
one-shot Player Bonuses scripts set native cash to $16,000/$13,000/$10,000 for
Easy/Normal/Hard mission difficulty. These are not camp tiers.

The existing initialization path arms a fresh observation before player setup
and initial scripts. The actual `doSetMoney` action identifies the local Tank
challenge opening by its reviewed script name and amount. It initializes the
saved wallet marker with zero credited bonus and leaves native cash unchanged.
Give-money actions, unknown missions, saved-game loads and mismatched identities
cannot initialize that marker. Payment remains in the normal post-commit
reconciliation path: failed AP writes cannot pay, and later retry pays only the
missing committed increase. Spending is not refilled. A fresh player resets its
marker; loading an older save reconciles only against that save's recorded
credited amount. Legacy saves without a marker retain their cash without a
guessed payment history.

`opening-qualified` passed compiled checks of the actual arm, script-action,
reconciliation and wallet snapshot functions, including failed-commit blocking,
replay, spending, older saves and fresh mission transitions. The real
`ArchipelagoState.cpp` and `ScriptActions.cpp` callers compiled. `opening-transport`
passed actual bridge packet handling, native receipt parsing and atomic progress
writer/reader checks using the fresh-opening observer. `opening-python` passed
30 affected Python tests. `opening-context` passed additional missing-mission,
non-challenge, save-loading, wrong-seed and wrong-policy controls; rejected
observations leave the fresh opening available. Its actual native callers also
compiled. One invocation was rejected before starting because its evidence
directory was relative; the corrected absolute-directory invocation passed.
All are inert, headless checks,
not gameplay or whole-game save/load acceptance.

Other missions and custom lower initial-cash openings remain unqualified. This
component does not add an income-opening proof or enable full permanent-reward
seed output. Individual-unit delivery, remaining lasting effects, traps, world
option registration and combined packaging remain later work. No game, GUI,
server, simulation or playtest replacement ran. Earlier unfinished-money notes
below describe historical checkpoints, not the current transport/opening state.

`opening-source-differences.json` reconciled the original snapshot: only the 18
intended existing integration source/test/doc files differed (the earlier 17
plus `ScriptActions.cpp`). Authoring and Foundry files, combat settings and source
data in that snapshot remained unchanged. Historical result directories were not
rewritten; all new checks used separate output directories. The preservation
helper's exit code 1 reports the expected source differences, not a failed test.

#### Money Transport Connected Offline

Final receipt: `transport-qualification` passed after catalog compatibility
hardening; `transport-legacy-bridge` passed the existing actual bridge receipt,
reconnect, empty-history and starter/group checks. `transport-slot-current`
compiled the current native reader. Preservation reconciliation found only the
17 intentionally edited existing integration source/test/doc files; authoring,
Foundry, combat settings and source data matched the initial snapshot. New files
and isolated test artifacts are additions, not historical result replacements.

The later implementation supersedes the earlier unfinished-transport notes in
this section. The actual bridge now emits `grant_money` records with original
AP sequence, `starting_money` key and item ID 270100006. It never turns the
legacy aggregated starting-cash field into payment evidence. The bounded
`startingMoneyPolicy` contains schema version, step, cap and canonical identity
`starting-money-v1:<step>:<cap>`; its component logic model is
`generalszh-foundry-money-v1`, requiring the current free-upgrade catalog.
This internal transport milestone is not an enabled YAML mode or a production
seed export. Full permanent-reward output still refuses incomplete delivery.

Bridge session creation/resume and outbound serialization reject changed policy,
wrong seed/player and forged money item identity. Native slot admission matches
the explicit model/policy. Native receipt parsing rejects money without policy
and nonzero legacy cash totals under that policy. Entitlements use unique receipt
sequence IDs, not a mutable bridge-provided amount. AP progress snapshot version
6 stores policy and receipt IDs with the existing receipt cursor; version 5 is
still the identifiable legacy format. The real atomic progress writer rejects
bound-policy replacement and receipts beyond the saved cursor.

`loadBridgeInbound` adds the validated entitlement IDs while deferring nested
saves, calls the existing actual `saveToFile`, and only then attempts wallet
reconciliation. The normal update also retries reconciliation only while progress
is clean, seed/slot/policy match verified slot data, and the local selected player
passes the existing native ownership context. A dirty/failed progress commit
cannot pay. Credits are capped from persisted IDs and reconciled against the
wallet-bound marker; ordinary legacy sessions do not enter this path.

`transport-negative` passed the actual C# packet/session/inbound path followed
by the native receipt parser, actual atomic AP progress writer/reader, and
actual Player marker writer/reader. Checks cover receipt replay, session reload,
old-wallet reconciliation, wrong seed/player/policy/item, failed write, failed
replacement and saved-policy mutation. `transport-state` compiled the actual
ArchipelagoState caller; `transport-slot-2` compiled the actual native slot reader.
`transport-python` passed 30 affected Python checks. Failed earlier fixture runs
remain preserved. Synthetic transport fixtures use the reader's compiled profile
and matching tier projection; they are not current combat qualification and do
not change the approved profile, settings or historical results.

Remaining money gate: a verified fresh-mission initialization point must set the
new marker and opening exactly once before payments can reach a normal fresh
player. Tests explicitly prepare that marker; the runtime refuses to guess a
payment history for an uninitialized/legacy wallet. Production mission opening
proof, broader rewards/individual units/traps, combined candidate linking and
gameplay acceptance also remain unfinished. No game, GUI, server, credentials,
simulation, deployment or playtest replacement was used.

The next bounded check, `wallet-commit`, adds and verifies the transaction
boundary: validate and stage the increase, call the entitlement/cursor commit,
then publish only the non-throwing cash and credited-marker changes. Failed
commit callbacks preserve the wallet and marker; wrong identity never calls the
writer. A committed marker round-trips through the actual Player writer/reader,
and replay after that restore pays nothing. The real Player caller compiled.
The callback failure in this check is injected, not an actual disk-error test.

Tracing the production receipt path confirms that its current kinds are only
groups, promotions and upgrades; Starting Money is still a legacy aggregated
session floor. **The bridge-to-wallet milestone is not complete.** Do not connect
the new transaction helper to that unaudited aggregate as if it were a committed
new-policy cash receipt. The remaining adapter must validate the immutable new
policy and exact cash-item receipts, save their entitlement/cursor through the
actual AP progress writer, and reconcile only after that writer succeeds. New
seed output remains disabled until this path and injected real-writer failures
are tested end to end. No old session was migrated or paid by these checks.

The scheduler coordination notification did not replace the approved product
work. The next money/save connection is now implemented offline: Player snapshot
version 9 stores the seed, slot, reward-policy identity, already-credited bonus
and opening-applied marker immediately beside the wallet. Fresh player setup
resets the marker. Older player snapshots load with an uninitialized marker,
not a guessed payment history. Malformed or partial marker reads are staged
and rejected before publishing marker state.

`wallet-1` contains a passing compiled check of the actual new wallet writer and
reader, older-wallet reconciliation arithmetic, duplicate reconciliation and
partial/corrupt-state rejection. The real `Player.cpp` translation unit compiled.
This is not a whole-game save/load test or a completed bridge payment feature.
The strict funds helper now validates identity/credited-state consistency before
making arithmetic changes. All checks remained console-only with settled jobs.

Remaining contract gates are unchanged: bind immutable reward policy in actual
seed/bridge/native ingestion; persist entitlement changes before applying wallet
increases; choose the verified fresh-mission cash initialization point; reconcile
only the bound local player after restore; implement individual-unit registries
and exact receipts; connect permanent effects and saved trap timing; register
the options only after those consumers work. Qualified mission openings remain
empty. New-policy seed output still refuses incomplete delivery. No candidate
was linked/installed and no game, GUI, network or simulation was launched.

Matthew wants lasting AP rewards instead of one-time Supply Caches. Supply
collection bonuses are excluded. Starting money, production, building repairs
and traps should have bounded YAML options. Lower starting money must affect
access logic when it prevents a supported opening or mission route.

Traps remain the exception to lasting rewards: queue them in received order,
with one randomized 5-15 minute active-game-time delay at a time. The next
delay starts after the preceding trap triggers. Pauses, menus and loading do
not advance it. Saved progress must preserve the queue and chosen delays.

This is a design/source review, not an implementation or balance approval.
The numeric limits below are proposals. Existing settings, combat profiles,
authored requirements, results, packages and playtest remain unchanged.
The historical $1,000 Supply Cache catalog value and ID are not repurposed.
For new seeds, its replacement is the intended direction, not connected code.

## Starting Money and Access

Use a small number of verified openings for each supported general and mission,
not a simulation of the player's economy. An opening records the free starting
units/buildings, necessary purchases before income can begin, a usable supply
route, and any immediate defensive needs. Do not charge again for a supplied
builder or require the entire eventual army to be affordable before earning
anything. Exact general prices and legal building/unit prerequisites matter.

Separate these questions:

- Can this general establish a working base with the configured starting cash?
- Can that base reasonably fund and produce the tested counter force?
- Can it Hold or Win this particular mission?

Easy camp access still needs the correct available counter, not Hold or Win.
Economic feasibility is not a weakness tag. Medium retains Hold and Hard retains
Win; neither gets a generic money substitute for a missing counter. Combat-test
army budgets are not mission starting-cash requirements.

Proposed new-seed semantics: configured mission starting cash plus the permanent
bonus from received Starting Money items, applied once at a fresh mission start.
Preserve the existing native start as the default until the actual per-mission
initialization and opening are checked. Do not silently migrate the legacy floor
semantics or assume one safe minimum works for all generals and missions.

For example only, if a verified opening needs $4,000 before income can start,
a $2,500 start and +$500 items need three copies. This is not a measured Tank
threshold. If a cheaper supported opening exists, use that alternative. Income
and purchases after the opening are separate from this immediate-cash test.

When access depends on Starting Money or Production items, those items must be
progression in that configuration, present in sufficient quantities, and tested
with the actual effective values. Optional repairs/discounts cannot be assumed.
The player may wait for an item in another AP game; the entire multiworld still
needs a valid path forward. Never precollect money or weaken a requirement just
to force generation through. Low settings without a supported opening remain
unsupported until that opening is established.

## Proposed Option Limits

Every reward family can be disabled. Per-copy strength and total benefit are
separate settings; derive useful copy counts from them instead of allowing an
unbounded count. Bonuses add to their own total rather than multiplying per copy.

| Reward | Suggested Default | Proposed Allowed Range |
| --- | --- | --- |
| Starting Money | +$500 per copy, +$4,000 total | $250-$1,000 per copy; $2,000-$6,000 total bonus |
| Production | +25% speed per copy, 2x final speed | +10%-25% per copy; 1.5x-2.5x final speed |
| Building Repairs | +10% speed per copy, 1.5x final speed | +5%-10% per copy; 1.25x-1.5x final speed |
| Traps | Disabled by default | 0%-10% of non-required reward slots; never replace required items |
| Trap delay | 5-15 active game minutes | Each endpoint stays within 5-15; minimum <= maximum |
| Temporary trap duration | 30 active game seconds | 15-45 seconds; one active effect at a time |

The starting base amount needs route-aware bounds, not an arbitrary new default.
The bonus cap is additional cash, not the player's bank limit. The legacy 4x
production ceiling stays identifiable for old seeds; adopting the proposed lower
new-seed ceiling would be a deliberate change, not a correction to old evidence.

These limits are conservative design candidates, not proof that all combinations
are balanced. Test strongest combined settings and weakest supported openings.
Include native faction bonuses, multiple factories and power shortages in actual
production timing. Never grant free power, builders or income to pass the test.
A final partial bonus must be advertised if the cap is not a whole multiple of
the step; no extra copies after the cap. Starting inventory counts toward it.

## Best Additional Candidates

1. **Unit discounts by category.** Infantry, vehicles and aircraft can each have
   a lasting discount. Proposed +2%-5% reduction per copy, maximum 10% total for
   a category. The same budget then buys about 11% more at the maximum, not an
   enormous extra army. Apply after native general prices, once per purchased
   root; passengers and addons do not create extra discounts. Keep unlocks and
   buildings separate. This changes affordability, not a unit's combat identity.
2. **Capture Training.** Reduce ordinary infantry capture time, proposed 5%-10%
   per copy with a 20%-25% total reduction. Capture Building and an appropriate
   infantry unit remain required. It makes contested oil/tech opportunities more
   practical without granting buildings or income. Do not affect Laser Lock,
   Black Lotus hacking or all special abilities through a shared timer.
3. **Faster vehicle servicing.** A later candidate: improve repairs at the
   player's existing repair facilities, at most 25% faster initially. No healing
   everywhere, no free facility, no changes to Battle Drone, Junk Repair or
   Propaganda healing. Verify each faction's real service method first; the
   common dock module alone does not prove Arms Dealer parity.

Existing native upgrade items (for example Flashbangs, Scorpion Rockets,
Countermeasures and Buggy Ammo) and the already-planned individual-unit mode
remain higher-value expansion work than dozens of tiny generic stat bonuses.
The active unlock options are still grouped; individual-unit YAML is currently
documented intent, not a finished implementation. Native upgrade ownership does
not qualify an upgraded combat counter without its own supporting evidence.

Avoid another construction-speed item: current Production already includes it.
Avoid global health, damage, range and starting-veterancy rewards in this slice;
they would change the combat configurations being measured. Avoid passive cash
ticks, improved supply gathering and kill bounties as a replacement for supply
collection; those would reintroduce the economy growth just excluded. Do not add
power or cooldown bonuses merely to fill slots without general-specific analysis.

For first trap effects, prefer brief production slowdown and radar interference
over army destruction, stolen unlocks or power outages that disable Laser Tanks.
Both are candidates, not implemented effects. Production must continue slowly,
not cancel paid queues. Radar restoration must respect other reasons radar is
unavailable. No claim that temporary effects cannot cause a tactical defeat.

## Implementation Findings

- `vendor/archipelago/overlay/worlds/generalszh/options.py` currently exposes
  content, unlock preset, promotion and starter choices, not economy ranges.
  Editing `options_schema.yaml` alone would not implement these options.
- `content_framework.py` defines $2,000 Starting Money copies and +25% Production
  with a 4x cap. `items.py` supplies one copy of each in its base pool and fills
  spare locations with Supply Cache. Planned copy totals are not active counts.
- `ApNetworkBridge.cs::BuildSessionOptionsFromItems` sends count times cash value
  and capped production speed. `ArchipelagoState.cpp` uses that cash as a target,
  not an additive reward. Its update loop can top the wallet back up while
  `m_pendingMissionStartOptions` remains active for the 90-second startup window.
  This is a source-visible risk of refunding early spending, not live proof.
  Fix it before relying on starting-budget logic. New handling needs one captured
  opening baseline, one application, and explicit script/load/receipt ordering;
  receipts during a mission should change future starts, not refill the wallet.
- `ThingTemplate::calcTimeToBuild` applies AP Production before native power and
  multiple-factory adjustments. `UpgradeTemplate::calcTimeToBuild` also uses it.
  A 2x AP setting is not a promise of 2x final throughput under every condition.
- Builder healing uses `getRepairHealthPerSecond` through both Dozer and Worker
  paths. Apply a player-only multiplier to valid owned structures, without
  touching max HP, GLA holes, bridges, combat healing or ordinary enemy repairs.
- `ThingTemplate::calcCostToBuild` already combines general and category costs.
  `ProductionUpdate::cancelUnitCreate` refunds a newly calculated current price,
  not a recorded paid amount. Mid-queue discounts therefore need paid-price
  preservation and save/load tests before shipping; do not mutate global templates.
- Capture preparation is in `SpecialAbilityUpdate` and shares machinery with
  combat abilities. Scope any modifier to the exact ordinary-capture effect and
  retain interruption, ownership, animation progress and save behavior.
- `Player::disableRadar/enableRadar` use shared state; a trap must not clear a
  mission's or another system's radar restriction when it expires.
- No AP trap queue or new repair/capture/discount delivery was found in the
  inspected active paths. Add explicit versioned policy and seed binding across
  Python, bridge and native state; old readers must reject unfamiliar semantics.
  Reconciliation must derive lasting effects from owned items, not repeatedly
  multiply current values. No effect may leak to camps or ordinary enemies.
- Hold/Win qualified alternatives remain empty. They must not start accepting
  arbitrary economy thresholds because the YAML now exposes them.

## Pool and Persistence Requirements

Bounded permanent rewards cannot blindly replace every old Supply Cache. Count
real selected locations, existing unit/building/upgrade/promotion rewards,
required money/production copies and remaining useful copies before generating.
Do not add dead copies, erase checks, change stable IDs, increase caps or enable
traps automatically to fill a gap. Report an unsupported pool plainly. Finish
meaningful already-planned unit granularity before inventing scores of tiny buffs.

Trap receipts need original AP sequence identities and a saved chosen delay.
Separate accepted receipt history from mission-local elapsed time and effects.
Loading an earlier game save must not silently erase a trap, reroll its delay,
duplicate it or restore a stale effect. Specify and test older-save/restart
reconciliation before delivery; an external consumed flag alone is insufficient.
Checkpoint active logical time without counting menus, paused frames or time
spent offline. Temporary effects expire without canceling paid work, permanently
revoking permissions or damaging mission completion flags.

## Next Small Implementation

First fix and test fixed starting cash and expose the existing money/production
settings through actual AP options, with shared bounds and effective-value logic.
Test low cash with/without a legal income opening; required copies missing;
precollected and replayed receipts; script cash initialization; spending during
startup; mid-mission receipt; save/load/restart; and wrong player/seed. Then add
bounded building repair effects. Implement discounts/capture only after their
scope is selected. Trap persistence is a separate bounded step, not an add-on to
the former disposable-cash payout proposal.

No game, GUI, native executable, server or simulation ran during this review.
No gameplay implementation or new balance defaults were applied.

## References

- [Archipelago item classifications and access rules](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20api.md): any item used by access logic must be progression.
- [Archipelago options](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/options%20api.md): real option classes and the world options dataclass implement YAML choices and bounded ranges.
- Local current bridge/native sources named above, not the historical option inventory, establish the implementation findings.
