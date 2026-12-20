# Exact Native Admission Gap

Read-only gate inspection after the supplied temporary-test authority transcript.
No admission call, denial/retry, authority record, reservation, game or GUI launch.
The reviewed package remains unchanged and unlaunched.

## Actual Guard, Not an Assumed Blanket Refusal

`46e5/GeneralsAP/scripts/native_case_permit.py:18` currently has a narrow
foreground exception. `NativeCasePermit.__init__` invokes it before validation
or reservation. It is code-level scope validation, not a configurable generic
native-test switch. The normal path requires all of:

- authority purpose `tank-mission-visible-muted-one-shot`;
- plan kind `generalsap_tank_one_shot_plan`;
- `playerGeneral == 0` and `timeoutSeconds == 600`;
- visible/muted, `audioMode == disabled-v1`, no hidden launch, one launch;
- exact current case, executable/input hashes, coordinator ownership and a
  time-bounded authorization record with a Matthew authorization reference.

The prepared synthetic UI acceptance is a no-mission, 300-second case, not a
Tank-mission case. Its manifest is
`build/archipelago/ap-synthetic-activation-20261030-a/acceptance-runtime/acceptance-manifest.json`,
SHA-256 `9f3d4e030f955f06f4aa709d8e346f54b5c7d0c094b3950237267c2d8bb6177e`.

The supplied October 30 transcript grants broad temporary project/test authority.
It does not change this technical contract or make an unsupported plan match
the existing Tank-specific admission. No attempt was made to manufacture a Tank
plan, inflate the UI bound to 600 seconds, reuse old authority, bypass the guard
with direct subprocess calls, or weaken the current exception.

## Safe Implementation Needed

Add a separately reviewed synthetic-UI case type and launcher identity; preserve
the existing Tank branch unchanged. Its strict admission must bind this exact
manifest, native hash, four inert bridge hashes and proven synthetic entry point,
current source/helper locks, explicit foreground scope and a fresh case record.
It must require no mission, no live AP connection, `-noaudio`, windowed input,
one attempt and a maximum 300-second lifetime. Do not add a generic bypass flag
or reinterpret historical records.

The new one-shot path should compose existing exact-handle/job ownership and
reservation/release logic, with no automatic retry, no kill-by-name and no
changes to unrelated processes. Test current-kind refusal, wrong package/mode,
wrong bridge entry/hash, hidden/audio/live-network arguments, stale/consumed
grants, concurrent owner, lost reservation, timeout and failed cleanup using
inert fixtures. Independently review that new admission branch and launch path
before issuing or consuming any native authority.

This follow-up implements none of that extension: the current request explicitly
required reporting the exact unsupported guard rather than bypassing it. No
reservation is held and no deferred launch is queued. Synthetic console proof
is complete for the prepared components; visible native UI acceptance is not.

## Complete Authority Reconciliation

The subsequent complete transcript includes the same temporary all-project test
authority, instruction to continue toward suitable 1.0 or the 25-percent floor,
and notice that the earlier general background hold was superseded. This review
therefore does **not** identify lack of general user permission as the remaining
blocker. The remaining condition is the actual normal admission implementation:
only the Tank plan/purpose/player/600-second combination is accepted. The new
UI kind/300-second bound has no reviewed path. The caller explicitly required
reporting such a technical condition without bypass or retry, so no admission
invocation, authority mutation or native run was attempted.

## Implementation Started, Inspection Guard Failed

The next explicit instruction authorized a separate strict UI admission branch,
focused checks/review and at most one qualified native attempt. Exact dirty
policy bytes were preserved in
`build/archipelago/ap-ui-admission-20261030-a/before/native_case_permit.py`.
The new source branch pins the reviewed native/manifest/four-bridge hashes,
no-mission/audio/windowed arguments and 300-second scope. It is **partial and
unqualified**, with `UI_ADMISSION_QUALIFIED = False`. The existing Tank-specific
condition was not replaced or relaxed. No new live authority was created.

Before any admission or launch, the required supported Computer Use runtime was
initialized following its bundled skill. That tool failed before code execution
or window selection with:

`failed to write kernel assets: The system cannot find the path specified. (os error 3)`

The attempt was stopped at that failed capability guard, as requested. No retry,
custom automation fallback, window selection, input, reservation, permit
issuance/consumption, GUI game or AP connection occurred. The exact blocker is
recorded in `build/archipelago/ap-ui-admission-20261030-a/inspection-blocker.json`.
The supported tool runtime must work before a future separately reviewed native
attempt; repairing it must not bypass UI automation or native admission safety.
The unfinished UI admission path and its disabled flag must not be presented as
qualified. The staged synthetic package and all frozen packages remain intact.

Independent read-only review confirmed the disabled UI branch cannot admit a
case, constructor/require-permit checks precede reservation/consumption, no UI
launcher exists yet, and Tank admission/launcher semantics and reservation/
consumption methods are unchanged from the preserved snapshot. The reviewer
agreed the inspection failure requires stopping, not fallback or retry.

## Explicitly Authorized Supported Recovery

A later instruction classified the initialization failure as an environment/tool
error and explicitly allowed a safe retry, not a denial bypass. The exact same
supported initialization was retried once and returned the same path error.
The documented `js_reset` then succeeded; initialization after reset failed
again with the identical error before JavaScript/import execution. No window
inventory, selection, capture, activation or input call ran.

The known failing component is the Node REPL kernel asset-staging/bootstrap.
The tool does not disclose its missing directory. The configured bundled Node
executable and Computer Use skill/recovery docs exist. The Computer Use package
import is not reached, so absence from a general Node module directory does not
prove an `@oai/sky` import failure or justify fabricating/copying assets. No
unsupported automation, access-control change or application restart was used.
The supported host runtime needs repair before native acceptance; no game is
queued and FURI retains the next eligible heavy slot.

Independent accepted source work continued without the desktop: four tests in
`scripts/tests/test_synthetic_ui_admission.py` passed against the actual admission
logic in isolated temporary fixtures. They cover default refusal, fixture-only
positive reservation/consumption and one-use behavior, scope/argument/time/kind
rejections, changed native/bridge/manifest/helper bytes, foreign ownership and
unchanged Tank semantics. Tests patch constants and qualification only in their
temporary module; the production flag remains false and no real authority is
written or consumed. This verifies contract logic, not the unfinished launcher
or live runtime. Evidence and exact recovery disposition are in
`build/archipelago/ap-ui-admission-recovery-20261030-a/`.

Reviewed package and frozen artifacts remain unchanged. The UI-case admission
is still partial/unqualified; no foreground launcher has been created or run.

## Updated Supported Tool Initialization

On October 30, the newly available Computer Use plugin `26.1027.30824` was
checked using its current skill instructions and one supported Node REPL
initialization attempt. Importing `@oai/sky` succeeded. This supersedes the
earlier bootstrap blocker for this session; it does not qualify native launch
admission, the unfinished UI launcher, or live behavior.

No window inventory, capture, selection, activation or input was requested.
No game, browser, reservation or authority record was started or changed.
The synthetic package remains staged and unlaunched, and the production
UI-admission qualification flag remains false. No archive I/O was performed;
Solver retains that work. Any later desktop acceptance still needs its own
completed launch safeguards and coordinated foreground window.

## Separate One-Shot Launcher and Offline Qualification

`scripts/archipelago_ui_once.py` now prepares and inspects the exact existing
synthetic menu package, and routes execution only through the current external
native admission record plus the existing Tank owned-job runner. It does not
issue authority, replace a reservation, launch during preparation, or retry an
attempt. The Tank launcher and its foreground exception remain unchanged.

Prepared case:
`build/archipelago/ap-synthetic-ui-case-20261030-a/launch-plan.json`

Case ID: `synthetic-menu-a80cd88cef3f4027b3a04712857f7781`.
This is a five-minute, one-attempt, visible/windowed/noaudio synthetic menu case,
not a Tank mission. Its existing native and four bridge hashes remain the exact
reviewed package identities. The bridge private dispatcher is pinned to the
inert test session; `networkAllowed: false` expresses the permitted test scope,
not an operating-system sandbox against every game networking feature.

Checks enforce exact runtime contents, no linked runtime paths or hardlinked
files, source-lock receipt plus current source bytes, exact launcher/helper
bytes, unused case directory and duplicate-free JSON. Actual execution rechecks
all runtime hashes, including retail archives, before reservation/consumption.
Offline preparation/inspection deliberately defer 34 `.big` archive hashes so
they do not duplicate Solver's archive I/O; this is reported, never described as
a complete fresh all-byte audit. No archives were copied or rebuilt.

Twenty-nine focused headless tests passed, including the unchanged Tank mocked
Win32 lifecycle, synthetic temporary grant reservation/consumption, one-use
attempts, interruption receipts, foreign reservation preservation, default UI
refusal, malformed containers/boolean versions, changed helpers/source/runtime,
extra profile files and explicit archive verification. A path-type defect and
the reviewer's boolean-version finding were fixed before the final passing
receipt. A preparation refused a helper changed during hashing; that failure
was preserved, and preparation from settled source then passed. Independent
source review found no new launch-capable bypass.

Evidence: `build/archipelago/ap-ui-launch-safeguards-20261030-a/`, especially
`tests-final`, `prepare-final`, and `inspect-final`. Owned console jobs settled
empty with handles closed. No actual native reservation, authority issuance,
game, desktop input or real credentials were used.

Remaining gate: `UI_ADMISSION_QUALIFIED` is intentionally still false. The new
foreground path must not be re-enabled while Matthew may be using the PC. A
coordinated foreground release and fresh exact authority remain required. If
qualification changes the policy bytes, prepare a NEW case with new helper
pins; do not edit this preserved plan. Then perform the full archive-byte audit
in the coordinated I/O window. Neither this case nor the frozen Tank package
has received live acceptance from these offline checks.

## Post-Settings Reconciliation

After the separately approved camp/settings work, one bounded read-only audit
verified all 34 formerly deferred retail archives against the exact reviewed
manifest: all matched. No archives, runtime files or manifests were changed.
Receipt: `build/archipelago/ap-ui-launch-safeguards-20261030-a/final-input-reconciliation.json`.

Admission remains blocked. The frozen source lock no longer matches the current
combat-profile contract or the moved/shared Tank observation inspector. Both
changes are intentional newer source work, not package corruption. Do not repin
the frozen receipt, roll back those changes or waive the source check to launch.
A separately prepared current-source package/case is needed. At this audit,
`current.json` and the exclusive reservation were absent; absence is not launch
authority or foreground readiness. UI qualification remains false. No reservation
was taken and no game launched; FURI retains its next coordinated window.
