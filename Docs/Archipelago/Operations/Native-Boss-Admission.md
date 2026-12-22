# Native Boss Admission

October 25, 2026. Current approved work sequence: connect the delivered seven
medals to native seed-bound progress and central Boss-map admission. Receiving
medals grants entry only. Natural Boss victory remains the independent goal;
Hold/Win, promotions, camp settings, authored logic and all results are unchanged.

## Scope And Preservation

The approved protected edits are limited to necessary native game code and an
additive source-lock record. Planned files are `ArchipelagoProgress.h`,
`ArchipelagoState.h`, `ArchipelagoState.cpp` and `GameLogic.cpp`. Preserve the
original 717-file manifest and receipts; record exact old/new hashes in a new
evidence directory. Do not replace a candidate executable or runtime files.

1. Validate optional `receivedVictoryMedals` in the existing parser before any
   mutation. Accept only distinct canonical main-mission keys; legacy omission
   grants nothing. Reuse seed/slot and verified slot-data admission.
2. Persist monotonic received-medal ownership within that same seed, retaining
   it across reconnect/reload. Explicit profile reset clears it. Mission wins
   and completed check IDs never grant medal ownership.
3. Require seven medals and a selected, verified Boss map for AP Boss startup.
   Enforce this before loading terrain/objects, including saved-map entry.
   Retain ordinary non-AP behavior and existing independent mission rules.
4. Test only the changed parser/state/startup paths with bounded audio-free
   console fixtures. Compile only affected production translation units against
   existing tooling/PCH into separate outputs. No full link, downloads, game,
   browser, server, UI control or deployment.

Offline checks cannot establish combined runtime acceptance. The older native
worker clean-exit qualification remains incomplete; do not relabel its receipts.

## Implemented And Checked

- `ArchipelagoProgress.h`: optional medal-array validation shared by inbound and
  version-5 save admission. Only the seven exact canonical keys are accepted;
  duplicates, unknown/Boss keys, wrong types and NUL-containing values fail
  before staged output changes. Legacy omission grants nothing.
- `ArchipelagoState.h/.cpp`: seed-bound medal ownership, monotonic bridge merge,
  save/load, unbound-progress detection and explicit-reset cleanup. Import still
  passes identity, selected starters and verified slot-data checks first. No
  completed check or mission grants medals. Nothing feeds native ownership back
  into the bridge as a new item source.
- `GameLogic.cpp`: central single-player map-start guard before terrain/objects,
  load screens or frame resets. Boss saves use their pristine map identity;
  refusal uses existing save-load error handling. New-game refusal clears the
  prepared game without a score screen and restores the existing shell. Other
  maps/modes and ordinary unbound retail play remain unchanged. Corrupt/unsaved
  AP progress cannot fall back to retail admission.

Boss admission requires the matching seed/slot, committed native progress,
verified selected Boss data and all seven received medals. It does not complete
Boss, grant Hold/Win, evaluate counters or alter any combat value. AP's independent
mission logic remains unresolved exactly where it was unresolved before.

Three focused tests pass, including **81 compiled parser/merge/admission
assertions**. The console fixture uses the actual parser and extracted native
medal merge, admission method and startup guard, with recording stubs for game
services. It checks malformed data, missing medals, same-seed replay/old bridge
omission, save/reload, cross-seed/slot rejection, selected-map/identity failures,
blocked progress, saved-map admission, refusal without a victory, and non-Boss,
skirmish and retail negative controls. Source checks verify real save/load/reset
wiring and admission order. The full ArchipelagoState runtime is not executed.

Only the affected Release `ArchipelagoState.cpp` and `GameLogic.cpp` translation
units were compiled, into new object files using the existing compiler, SDK,
compile database and PCH. State compiled without warnings. GameLogic retained
five pre-existing signed/unsigned warnings outside the new block. No PCH rebuild,
Ninja/CMake regeneration, library/product link or installed file was changed.
After the blocked-profile edge case was added, only State was recompiled; the
unchanged GameLogic object was reused. Final tests and both compile jobs exited
0 normally, with empty owned jobs and no forced cleanup. The old incomplete
qualification remains a separate historical result.

Evidence: `build/archipelago/native-boss-admission-20261025-a/`. The first fixture
compile failed because its stub redeclared Windows' TRUE/FALSE macros; only the
fixture was corrected. The first starting snapshot found the preceding review's
waypoint-documentation clarification in `OFFLINE-WORKFLOW.md`, which occurred
after that review's hash receipt. Its exact prior/current hashes are recorded
as a pre-existing documentation-only difference, not reverted or hidden. Every
other original input matched at this slice's start. Final preservation is against
that explicit starting state, with only the two authorized protected native source
changes. The two changed native headers are added to the new lock. Original
manifests, receipts, objects, executables, runtime files and results stay intact.

## Next Source Obligation And Runtime Limits

The initial AP mission-selection shell read labelled fixture data and did not
launch missions. The follow-up below connects its existing dropdown to verified
selected seed data and `canEnterChallengeMap`, without local retail medals or a
second file reader. The chosen-general follow-up below also connects the source
launch handoff. Neither follow-up is in a linked or live-qualified candidate.
The central map-load guard enforces admission for existing single-player starts.

A separate combined candidate link and later explicitly authorized runtime check
must establish real refusal/entry, save loading, medal reconnect and natural Boss
win reporting. No linked candidate from before this slice contains these changes.
Concrete Hold/Win and native-promotion availability rules remain independent
unfinished work; medals do not substitute for them.

## Mission Selector Follow-Up Scope

The next approved source slice replaces the existing Mission Intel dropdown's
fixture mission rows with the native state's verified selected maps and admission
API. Keep the existing controls and window layout unchanged. Hold/Win remain
unresolved, not inferred from admission or medals. Wire the existing dropdown's
selection notification and refresh it when native admission/identity changes.
No fixture fallback or second inbound-file reader is allowed.

`ArchipelagoShell.cpp` is not in the current 719-file lock. The necessary native
query changes are limited to the already approved `ArchipelagoState.h/.cpp`;
record those exact updates and add the selector source to a new additive lock.
No other protected source or UI asset is in scope. In particular the existing
Launch button stays disabled: this shell lacks a real selected player-general /
Challenge campaign setup. Do not guess a route, create a new selector, grant
Hold/Win or copy the old debug launcher to enable it. Stop at that source
dependency after the real dropdown/query connection is tested and compiled.

## Mission Selector Checkpoint

Implemented in the AP integration worktree only:

- `ArchipelagoState.h/.cpp`: `getMissionSelectionSlotData()` exposes only an
  explicit verified slot reference matching the admitted seed/slot and committed,
  non-rejected native progress. No retail, stale-profile or fixture fallback.
  The prior Boss admission method and combat settings are unchanged.
- `ArchipelagoShell.cpp`: Mission Intel has a separate native-state data view.
  Its existing dropdown reads only the selected canonical maps, with real camp
  IDs and actual recorded mission completion. Boss availability calls the existing
  admission API; receiving medals does not mark the mission completed. The
  existing combo notification now changes selection. Refresh preserves stable
  mission/camp selection within one seed, resets it for another identity, and
  clears all rows if native qualification is lost. Unchanged frames do not rebuild
  widgets or camp rows. The other review-shell panels are still fixture-backed;
  this does not claim they have production networking/tracker data.
- Hold/Win display remains **NOT SET**, and camp answers **NOT CHECKED**. Neither
  is inferred from entry permission. The old fixture pixel markers are hidden:
  the seed has no verified world-to-preview transform. No WND, layout, texture,
  fixture file, gameplay requirement or new UI control was added or changed.

Two focused tests pass, including **37 compiled assertions** using the actual
new native query, selector projection, stable selection functions and combo
notification statements with inert recording services. They cover verified versus
missing/rejected/unsaved/wrong-seed/wrong-slot profiles, fixture isolation, selected
maps and canonical names, stable IDs across reorder, source/session changes,
medal admission versus actual completion, unresolved Hold/Win, and guarded combo
notifications. The unchanged 81-assertion medal suite was not rerun.

Only the affected Release State and Shell translation units compiled into new
objects, using the existing compiler/SDK/database/PCH. Both passed with no compiler
warnings. Build and test workers exited 0 normally with empty owned jobs, closed
handles and no forced cleanup. No combined link, PCH/asset rebuild, download,
game/browser/server/native GUI launch, UI control or deployment occurred. The
older incomplete worker qualification remains incomplete.

Evidence and exact additive source hashes:
`build/archipelago/native-mission-selector-20261025-a/`. State header/source are
the only changed entries in the preceding 719-file lock; the selector source was
not protected and is added as entry 720. All other 717 locked entries, including
both copies of the Mission Intel WND and the original runtimes/results, remain
unchanged. Original manifests/receipts and prior object files are retained.

### Exact Remaining Launch Dependency

At the selector-only checkpoint, Launch remained intentionally disabled. The AP shell contained no selected usable
player-general / Challenge campaign setup or new-game action. The existing
retail `ChallengeMenu.cpp::setGeneralCampaign` sets the player template, campaign
and Challenge slot, but also selects the retail campaign's first mission; it is
not a safe AP launch implementation by itself. A default or stale
`TheChallengeGenerals` template is not proof that the player chose that general
for this AP mission.

The next concrete source task is a bounded handoff between this selected mission
key and the existing Challenge general-selection/setup path. It must retain the
player's real chosen, unlocked general, resolve that campaign's exact selected
mission, validate admission again, and only then queue the ordinary new-game
message. Do not select the first unlocked general, enter a self-match absent from
the campaign, add an alternative file authority, or make missing Hold/Win true.
This checkpoint does not implement that separate launch action or redesign the
selector. Later combined linking and authorized live acceptance remain required.

## Chosen-General Handoff Scope

The next approved source slice carries the AP-selected mission into the existing
Challenge picker and resolves it against the general the player actually clicks.
The necessary existing protected files are State header/source and Shell, already
within this native admission scope. ChallengeMenu and CampaignManager header/
source are not in the 720-file lock; no other protected source or asset is needed.
Do not edit the protected window layouts, MainMenu or the central Boss guard.

Use a volatile seed/slot/source-hash-bound request, never a saved item or mission
completion. The actual picker must revalidate qualification, unlocked general,
template, exact Challenge campaign mission and admission before configuration
and again before queuing the ordinary new-game message. Missing or ambiguous
missions fail; no first-mission or first-general fallback. Back cancels the request.
Preserve the current campaign difficulty when entering the existing picker rather
than reading an uninitialized Challenge difficulty or assigning a new setting.
Only enable the existing Mission Intel Launch control once this complete source
handoff is present and its live preconditions pass. No game/UI is executed here.

## Chosen-General Source Checkpoint

The existing Mission Intel Launch action now stages a volatile request and opens
the existing Challenge general picker. It does not choose a general or queue a
game. The request binds the selected map key to the admitted seed, slot and exact
slot-data hash. Missing/rejected/unsaved data, lost Boss admission, source changes
or a different seed/slot invalidate it, without turning AP intent into retail
fallback. It is never serialized, rewarded or treated as Hold/Win. Back/Escape,
explicit progress reset and a successfully queued start clear the request.

The general must actually be clicked in the existing picker. The AP path checks
its existing native unlock, persona/template and exact Challenge campaign. A
read-only campaign lookup and unique map match replace the retail first-mission
choice; missing/self-match, duplicate, invalid-template or locked-general routes
do not launch. It configures the chosen template and slot only after those checks.
After the normal shell clear, it rechecks the request, exact current mission,
chosen general, player slot and both map targets before queuing the ordinary
single-player start message. AP clearing does not show a score screen. Repeated
Play without a new choice cannot queue a duplicate. The old non-AP route remains
separate. The existing current campaign difficulty is carried into the picker,
not guessed from an uninitialized singleton or replaced by a new default.

Changed native files:

- `ArchipelagoState.h/.cpp`: volatile request API and explicit-reset cleanup.
- `ArchipelagoShell.cpp`: existing Launch enablement and picker handoff; no
  direct new-game queue or gameplay requirements in the selector.
- `ChallengeMenu.cpp`: retain AP intent, real chosen-general validation,
  exact mission configuration, post-reset checks, queue consumption and Back.
- `CampaignManager.h/.cpp`: read-only exact campaign lookup, ambiguity rejected.

Only State header/source and Shell were in the existing 720-file lock. The other
three files were checked before editing and are not additional protected scope.
The additive lock updates those three approved entries and adds the three new
native source entries, for 723 files. MainMenu, the central Boss guard, old bridge
sources, all window/assets/runtime files, settings, authored logic and results
remain unchanged. Original manifests, objects and receipts are preserved.

### Focused Evidence And Limits

Five new/changed console checks pass: three handoff tests (including **55 compiled
assertions**), the separately added reset-lifecycle contract, and the modified
selector Launch-source contract. The fixture compiles actual request, campaign
lookup, general resolution/configuration/revalidation, picker-entry, Play and Back
statements against inert recording services. It covers stale source/seed/slot,
rejected/unsaved profiles, missing/locked/unknown choices, no self-match fallback,
ambiguous campaigns/missions, actual slot/map mismatch, invalidation during reset,
duplicate Play, cancellation, difficulty retention and a retail negative control.
The previous 37 and 81 compiled assertion suites were not repeated unchanged.

Only the four directly affected Release translation units (State, Shell,
ChallengeMenu, CampaignManager) compiled, into new objects using the existing
compiler/SDK/database/PCH. All four passed without warnings; no PCH, assets,
product/library link or installed runtime was rebuilt. Source review confirms the
existing immediate Shell shutdown retains ChallengeGameInfo, as the retail queue
path requires. The actual engine lifecycle and UI are not executed by the fixture.

The test root and compile root both exited **0**, but their owned jobs retained
an unidentified descendant. The worker removed only its owned processes, reached
zero active processes and closed its handles, marking both receipts **incomplete**.
There was no timeout, assertion failure or compile failure. No cause is guessed;
no unchanged checks were retried and no cleanup rule or grace period was weakened.
The two pure-source contract workers exited cleanly. Native clean-run qualification
remains incomplete and must not be inferred from the passing assertions/objects.

Evidence: `build/archipelago/native-general-handoff-20261025-a/`. No game, browser,
native GUI, server, desktop control, deployment, download, model override or agent
was used. The combined executable remains unlinked and unqualified.

Next gates are exact owned-descendant observation for qualification, a separately
authorized combined candidate link, and later live acceptance of the handoff and
natural Boss victory. At that checkpoint post-mission navigation was still pending;
the following ScoreScreen source slice now routes AP Continue back to the existing
selector. Separate Hold/Win and
promotion availability rules remain unresolved; this source connection does not
make them true or complete the AP program.

## AP ScoreScreen Return Scope

The next approved source slice routes the existing AP Challenge ScoreScreen
Continue control back to Mission Intel instead of advancing/starting a retail
mission. ScoreScreen.cpp is not protected in the 723-file lock. The sole protected
edit is a read-only AP-context query in the already approved State header; no
additional protected file or asset is needed. A bound but unverified/rejected AP
session must remain AP navigation, with the selector itself still fail-closed.

Capture AP Challenge context at ScoreScreen init before engine reset. Preserve
the existing natural-victory reporting statements and win/loss presentation.
For AP only, suppress retail next-mission advancement/autosave/end-campaign
effects; reuse the existing Back label. Continue returns to the existing selector
without selecting a mission/general, queuing a game, granting a check, or making
Hold/Win true. Guard duplicate presses. Keep retail/replay/skirmish paths intact.
Compile/check only this changed caller and the new inline query, with no link,
game/UI/server launch, deployment or repetition of the 55/37/81 assertion suites.

## AP ScoreScreen Source Checkpoint

Implemented without additional protected scope:

- `ArchipelagoState.h`: read-only `hasAPSessionContext()` distinguishes AP
  navigation intent from verified admission. A seed/slot identity or explicit
  slot reference remains AP context even if verification is unavailable. It
  grants no permission, item, check or mission requirement.
- `ScoreScreen.cpp`: captures genuine single-player Challenge/AP context before
  the engine reset; replay/simulation/skirmish and ordinary campaigns retain
  their prior paths. Existing win/loss portraits and sounds remain in place.
  AP wins do not advance the retail mission, save its next mission, or trigger
  retail end-campaign honors/movies. Both AP win and loss use the existing Back
  label and return to `Menus/APMissionIntel.wnd`, with no automatic replay,
  general/mission choice, CD-start callback or new-game message.
- Return clears only a volatile picker request and pending ScoreScreen setup.
  It leaves native mission/selected-general/seed/progress identity unchanged and
  latches duplicate presses before destroying the old screen. Loss of AP state
  after capture still returns to the fail-closed selector, never retail fallback.

The entire existing natural-victory reporting block and
`startNextCampaignGame()` retain their exact pre-edit source hashes. Hold/Win,
the seven-medal admission predicate, Boss goal reporting, save format, combat
settings and authored data are unchanged. No UI/window/text asset was edited;
`GUI:Back` already exists in the shipped project window sources.

Two new focused checks pass, including **32 compiled assertions**. The console
fixture uses the actual inline AP-context query, init capture, complete
`finishSinglePlayerInit`, Continue body and AP return helper. Other game/window/
audio services are inert counters only. It asserts actual campaign advances,
autosaves, honors, presentation calls, labels, navigation, duplicate suppression,
seed/general preservation and absence of rewards/start requests for AP wins,
losses and final/Boss completion, plus bound-but-unavailable/missing state and
retail victory/retry/end-campaign, regular campaign, replay and skirmish controls.
The older 55/37/81 compiled suites were not repeated. The fixture emitted one
pre-existing retail `sprintf` deprecation warning; production compilation did not.

Only the affected Release ScoreScreen translation unit compiled, without warnings,
into a new object with the unchanged existing PCH/compiler/SDK/database. The new
State query is inline and changes no class data layout, so no unrelated object,
PCH, library/product link, asset build or installed runtime was rebuilt.

Test and compile roots exited 0, but both workers required owned-descendant
cleanup and remain **incomplete**. All owned processes were removed and handles
closed. No timeout/assertion/compile failure occurred, no cause was guessed and
no cleanup rule, allowance or receipt was changed. No unchanged retry was run.
This is a source/console checkpoint, not clean native qualification or live
acceptance. Original incomplete qualification receipts remain intact.

Evidence and exact before/after hashes:
`build/archipelago/native-score-return-20261025-a/`. Of the preceding 723 locked
files, only the approved State header changed; the other 722 remain identical.
ScoreScreen was unprotected and is added to the new 724-file lock. Old manifests,
objects, runtime files, results, settings and authored logic remain preserved.
No game, native GUI, browser, AP server, desktop automation or deployment occurred.

The source mission-selection loop now reaches the ordinary game queue and returns
to AP selection after a mission. It is still unlinked and unqualified at runtime.
The next engineering gate is exact owned-descendant observation, then separately
authorized combined linking and real handoff/camp/reward/save-reconnect acceptance.
Concrete Hold/Win and promotion availability rules, complete item effects/content
and bounded counter collection remain separate unfinished work. This routing does
not make missing progression requirements true.
