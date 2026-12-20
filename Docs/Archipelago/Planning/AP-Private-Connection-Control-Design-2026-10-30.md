# Private AP Connection Control: Minimal Design

October 30, 2026. Review proposal for the existing native menu and .NET bridge.
The conservative policy below was accepted for source implementation after the
initial review. This is not an enabled control path. No real credential, AP
connection, process launch, GUI, package, playtest file or system security setting
was changed. The Connect and Disconnect buttons remain disabled.

## Decision

Use **one bridge child for one explicit connection attempt**, owned by the game
process that starts it. Do not add a persistent service, command files, a local
TCP listener, automatic retries or a new account. Reconnect means the old child
has ended and a new attempt is explicitly started. In v1 the player enters the
password again; neither the game nor the bridge saves it for reconnect.

The existing console CLI remains separate and unchanged. In particular,
`--password` is not an acceptable menu-launch path because command-line
arguments are visible outside the child. The current console cancellation and
socket-abort path is the stop mechanism to reuse inside the child, not a
permission for the native menu to kill a process by name or PID.

## Private Attempt Contract

1. The menu accepts an endpoint, slot and optional masked password only after
   the native widgets are real editable controls. Validate length, encoding and
   endpoint form before any process exists. A current AP session fixes seed,
   slot, source hash, combat profile and private profile directory; a mismatch
   refuses the attempt. An unbound first connection follows the existing
   validated slot-data binding path, not a fabricated seed.
2. A dedicated native owner creates a unique bridge instance ID and starts the
   exact packaged bridge executable with an allowlist of inherited handles.
   Startup must pin the executable path and package identity, retain the
   original process handle and creation identity, and place that child in a
   private lifetime owner before it can run. If any ownership step fails, no
   connection attempt begins. Never discover an owner by process name, AP
   client UUID, status file, or PID alone.
3. Pass one length-bounded, versioned UTF-8 startup frame through a one-shot
   inherited private channel. The frame contains endpoint, slot, password,
   private profile/session identity and instance ID. It never contains a reset
   request. The parent closes its write end after one frame; the child rejects
   extra bytes and closes its read end after parsing. No credentials go in argv,
   shared JSON, status, logs or receipt files. Only an allowlisted handle
   number and a private-mode marker may appear in argv.
4. Use a separately inherited, one-way stop signal. Only the owner holding the
   original handle can request stop. The child maps the signal to the existing
   cancellation token and owned WebSocket abort, then settles pending I/O and
   exits. No general command interpreter is needed. The parent observes the
   actual child exit before showing Stopped. A bounded graceful-stop deadline
   may end with termination of **that owned child only**; it must never target
   unrelated bridge or game processes. A second Connect is refused while the
   first child is starting, running or stopping.
5. Startup acceptance and AP connection are distinct. A child acknowledgment
   says only that it parsed the private frame and bound the expected profile;
   it does not mean the server authenticated, item history synchronized or
   checks were acknowledged. Those states still come from the bridge's real
   network events. A failed startup or disconnect must not reset, rewrite or
   precollect progress.

## Identity, Status and Recovery

The current `Bridge-Status.json` schema 1 is strict and advisory. A supervised
attempt needs a **new versioned status contract** containing its instance ID,
while preserving the existing seed/slot/session/source/combat identity and
freshness checks. The menu may show Connected only when all of these match the
owned live child and the bridge reports transport, authentication and history
sync. Legacy schema-1 status can remain read-only monitoring; it must not
authorize or confirm a supervised attempt. A status write failure or stale
heartbeat shows Unknown/Disconnected, never Connected. Server-acknowledged
checks remain separate from locally saved or merely submitted checks.

Normal stop: request cancellation, await child exit, release only owned handles,
and retain the existing pending-check/receipt files. Reconnect: require a fresh
player action and fresh secret entry, create a new instance, validate the same
seed/policy/profile, then let the existing item-history and check-retransmission
paths reconcile. An authentication, seed, profile or policy rejection is a hard
stop, not an automatic retry. A transport loss also stops in v1; a later retry
policy needs separate approval and bounded rules.

If the game exits or crashes, its child owner closes and the child must not
continue as an orphan. On restart, never adopt a PID or trust a leftover status
file. Existing durable outbound checks and received-item sequence records remain
the recovery source. A bridge crash similarly leaves progress intact, expires
status, and requires a new explicit attempt. Stop completion means local process
settlement, not a server-acknowledged WebSocket close.

## Ownership Boundary and Limits

The private profile permits one cooperating writer to session, receipt and
status files. The supervised path must take an exclusive profile ownership
claim before writing and fail closed when an already participating current
bridge owns it. A historical binary that ignores this claim cannot be made
safe by adding a lock file alone. Initial release must therefore use an
isolated private profile and refuse a detected unmanaged writer; it must not
kill, adopt or overwrite one. Cross-version concurrency needs an explicit
compatibility policy before claiming general one-writer safety.

This design reduces accidental exposure through command lines, logs and shared
files, and prevents a menu Stop from targeting an unrelated process. It is not
protection against an administrator, debugger, compromised game process,
process-memory inspection or crash dumps. The existing .NET password string
cannot be promised zeroized; the concrete guarantee is no deliberate disk or
argv persistence and no retention by the menu after handoff.

## Implementation Order and Acceptance

1. Accepted: one-attempt/no-stored-password policy and isolated-profile
   compatibility boundary. Keep controls disabled until integration is verified.
2. Add the private-mode frame parser and versioned status model with network-
   free tests. Keep legacy CLI and schema 1 behavior unchanged. Tests must
   reject malformed/oversized frames, wrong session, duplicate frames and
   stale/wrong-instance status; secrets must not appear in status or logs.
3. Add exact native process ownership and private handle handoff. Test launch
   failure, partial startup, double Connect, owner exit, stop deadline, stale
   process identity and unrelated-process negative controls using inert child
   fixtures. Do not connect to AP or launch the game for these tests.
4. Wire real editable/masked menu fields only after ownership tests pass.
   Verify that disabled/legacy paths still cannot start, stop or reset a bridge.
5. Separately authorize a private foreground/game and real AP-server acceptance
   check. Source and fixture tests alone cannot establish live connection,
   reconnection, or save/reload behavior.

## Existing Safe Portion

`BridgeLifecycle.cs` already handles local console cancellation and scoped
socket cleanup, and its focused network-free checks passed in the prior work.
`BridgeStatus.cs` already publishes non-secret, session-bound advisory status.
The menu already displays read-only status and keeps Connect/Disconnect
disabled. Reuse these pieces; none supplies the missing private handoff or
owned native supervisor. This design does not change their behavior today.

## Current Implementation Checkpoint

`PrivateConnectionFrame.cs` adds the bounded, length-prefixed in-memory parser.
It rejects unknown/duplicate/missing fields, reset requests, malformed payloads,
wrong instance/profile, credentials in the endpoint, and partial session
identities. Its printable description and rejection errors omit input values.
Disposal releases its password reference, without claiming memory zeroization.
`PrivateFrameTests.cs` covers synthetic accepted and rejected frames through the
existing receipt-test entry point (`--private-frame-contracts`).

These new tests are **written, not executed or compiled**: FURI owns the heavy
test window. There is no call from production `Main`, no inherited-handle
reader, native process owner, profile writer lock or new status writer yet.
The parser validates the frame's internal session shape, not server admission;
the later network integration must compare the complete expected identity
before existing receipt/session writers run. Canonical path string comparison
is not protection against reparse-point aliases; native profile admission must
resolve and bind the actual directory before process startup.

Next: compile/run only the new frame tests when the build window is available;
then implement the inherited-channel adapter and exact native child owner with
inert child fixtures. Do not enable menu controls or infer an end-to-end safe
connection from this checkpoint. Frozen candidates remain unchanged.

### Private Channel and Owner Source Continuation

After acceptance, `PrivateConnectionChannel.cs` adds a dormant inherited-pipe
reader with a five-second deadline, exact EOF framing, cancellation, bounded
allocation and buffer clearing. It avoids assuming synchronous anonymous-pipe
reads can be canceled: only available bytes are read by the single reader.
The private stop-event adapter converts an inherited owned handle to the
existing token-based cancellation path; it never opens an event by name.

`APPrivateBridgeOwner.h` adds dormant Windows child preparation: a retained
read-only executable handle plus SHA-256 comparison, explicit executable path,
inherited-handle allowlist, hidden suspended child, private kill-on-close job,
retained original process handle and scoped stop/termination methods. It never
enumerates or adopts a process. It intentionally has **no resume API** yet.
Requested anonymous-pipe capacity is not proof that a synchronous startup write
cannot block; that approach was rejected during source review before activation.

This continuation is **not end-to-end implemented or verified**. Remaining:
bounded parent writer and startup acknowledgment; actual canonical directory
and executable/reparse-point admission; profile ownership claim; full expected
session comparison before writers; instance-bound status v2; private child
entry dispatch; and native menu wiring after qualification. Both source helpers
are uncalled by production entry points. There is no usable new launch command.
The new C# adapter is included in the existing test project for the next isolated
build, but no build, fixture child or live process was run while Solver owns the
heavy-test window. Windows declarations/toolchain compatibility remain untested.

Controls remain disabled, legacy CLI behavior is unchanged, and no candidate
was rebuilt or repinned. This source checkpoint must not be deployed as a
working private connection feature.

### Current Follow-up: Bounded Memory Handoff

This section supersedes the prior pipe/suspended-child checkpoint. Source review
rejected a synchronous pipe writer because requested pipe capacity cannot prove
bounded delivery. The private channel now uses an unnamed 16,388-byte pagefile-
backed mapping. The parent writes before starting the child; the inherited child
handle permits read-only mapping. No pipe read/write needs to finish before the
child can proceed. Handle numbers and instance identity, not configuration, are
the only private-mode arguments. Pagefile backing is not a promise that an OS
never pages or dumps memory; the guarantee remains no deliberate credential file,
argv value or log record. Caller-owned input buffers must also be cleared by the
eventual native configuration builder.

Native `prepare` now validates the frame length, pins executable bytes, compares
its resolved path, retains the exact process handle and assigns the suspended
child to its private job. `begin` resumes once and waits at most five seconds
for acceptance or process exit. Timeout/failure terminates only the owned job;
the parent mapping is cleared and unmapped on either outcome and destruction.
Repeated preparation refuses without terminating an existing attempt. This is
a worker operation, never a proposed blocking menu callback.

The child mapping reader copies only the fixed maximum, validates the prefix
and zero trailer, closes its view/handle, and clears its byte buffer. `Admit`
signals the private acceptance event only after parsing and `PrivateProfileLease`
succeeds. The lease requires the exact preprovisioned ASCII marker
`PrivateBridgeProfile.v1` with `generalsap-private-profile-v1` plus newline. It
does not create that marker. It holds ancestor directories against rename/delete,
rejects reparse aliases, opens marker/lock without following reparse points,
and holds an empty `Bridge-Owner.lock` exclusively. Disposal/crash releases
ownership; no credentials or process IDs are written there. This remains a
cooperative current-version lock, not protection from an old binary ignoring it.

`--private-profile-contracts` adds synthetic tests for invalid/missing markers,
relative paths, concurrent ownership, release/reacquisition, unchanged marker
bytes and an empty lock. The tests are written but not compiled or run while
Atlas holds the native window. Mapping/event and inert-child lifecycle tests,
including forced owner exit, timeout, wrong instance, reparse admission and
secret clearing, remain required. The new source is not yet qualified.

Still not implemented: production private-mode dispatch, trusted native profile
provisioning/context, expected session comparison before receipt writers,
instance-bound status v2, the menu worker and real masked fields. Therefore
menu actions remain disabled and no production entry calls these helpers.
No credentials, game, fixture child, GUI or connection was launched, and frozen
packages were not changed. Do not treat this checkpoint as a usable connection.

### Focused Synthetic Verification Completed

The preceding no-build statements describe earlier checkpoints. After Atlas
yielded, resource inspection found about 18 GB physical memory available and no
active compiler/MSBuild/dotnet/game process in the targeted names. Audited,
bounded console workers then produced separate outputs under
`build/archipelago/ap-private-verify-20261030-a/`; no frozen candidate was reused
as an output. Existing installed compiler tools stayed unchanged.

- Managed test build: zero warnings/errors. All 43 frame checks and eight
  profile checks passed through the actual new classes.
- Mapping/admission build: zero warnings/errors. Seven checks passed on actual
  unnamed Windows mappings/events: reject/never acknowledge an unmarked profile,
  acquire and retain the exclusive lease before acknowledgment, recover on
  disposal, refuse cancellation, and never invoke work after a pre-signaled stop.
  Configuration was synthetic and no network delegate ran.
- Native owner compiled with the existing qualified private MSVC/SDK. An inert
  console child exercised the real owner header, executable hash rejection,
  inherited read-only mapping (writable mapping refused), acknowledgment,
  duplicate preparation/begin refusal, and exact owned stop. Extended checks
  passed a five-second admission timeout with owned-child termination and a
  child exit before acknowledgment. This fixture did not execute any game or
  managed network code.
- Every outer worker exited zero, reported zero GUI launches, closed its handles
  and reached an empty job without forced outer cleanup. The intentional child
  timeout termination belongs to the actual tested private owner, not to a
  worker killing unrelated processes.

This is component verification, not end-to-end native-to-managed startup. Menu
actions remain disabled. Still required before activation: complete native
configuration/profile provisioning, trusted expected session admission before
receipt writers, actual private child dispatch, instance-bound status v2,
native-to-managed inert startup/stop/crash tests, then the menu worker/fields.
No real credentials, AP connection, game, GUI or package changes occurred.

### Managed Startup, Seed Guard and Status Integration

Source now includes `PrivateStartup.cs`: an admitted profile creates bridge
arguments in memory, checks existing slot/session identity before invoking the
session delegate, and clears the argument's password reference on exit.
No password argument serialization is used. The existing actual Connected
packet handler validates the private seed before marking authentication, and
the actual network-cycle writer validates again before writing slot/session/
inbound data. These guards are no-ops for legacy CLI mode. A private mismatch
cannot silently reset or rebind the profile. Source/profile hashes live in the
saved slot contract; seed/slot/nonce also match the existing BridgeSession fields.

The real status publisher emits schema 2 plus `bridgeInstanceId` only for private
arguments. The actual native parser accepts it only with the exact expected
instance, preserves all previous session/freshness checks, rejects schema 1 for
supervised mode, and retains schema-1-only behavior for legacy monitoring.
Current native menu callers have no owner instance, so private status cannot
accidentally appear as legacy Connected. Controls remain disabled.

Evidence: `build/archipelago/ap-private-integration-20261030-a/`.
With no targeted compiler process present and about 17 GB physical RAM free,
bounded isolated managed and small native console builds passed. Eleven new
startup/seed/status assertions used an injected session with synthetic values;
fourteen dependency-affected legacy status assertions passed. The native parser
then consumed the actual managed output and passed matching/wrong-instance and
legacy/supervised negative controls. Managed build: zero warnings/errors. Outer
workers exited zero, closed handles and reached empty jobs without forced cleanup.
No real network delegate or game ran, and no frozen candidate was modified.

Still missing before end-to-end activation: trusted native profile context and
provisioning; private child argument/handle dispatch into the admitted startup;
native-to-managed inert lifecycle test; owner-bound native menu worker; real
editable/masked controls; and remaining crash/forced-close tests. The session
delegate seam is exercised with an inert function, not an AP server. This is
meaningful data-path integration, not a completed player connection feature.

### Native-to-Managed Child Dispatch Verified

`PrivateChild.cs` now handles the exact inherited handle argument layout without
falling through legacy parsing. Native ownership also passes an inherited open
directory handle, not only the configuration's path string. The child resolves
that handle and uses it as the expected profile for frame admission, then holds
the existing directory-chain and exclusive-writer lease. Private failures return
fixed exit codes without printing input/exception values. Production `Main`
dispatches private-prefixed arguments through this path; malformed private input
never becomes ordinary CLI startup. No native menu calls it yet.

The test apphost uses the same actual child dispatcher with an explicitly inert
session delegate. It checks the synthetic password, publishes version-2 advisory
Connecting, and waits for cancellation; no WebSocket method is invoked.
`native_managed_private_startup.cpp` uses the actual owner header to start that
managed apphost, clears its caller-side frame, waits for acceptance/status and
requests stop through the inherited event. The private child exits and the owner
observes settlement. The native profile handle is included only in the explicit
inheritance allowlist; its process/job handles are not exposed as controls.

Evidence: `build/archipelago/ap-private-child-20261030-a/`. Managed apphost and
small native console fixture compiled and the end-to-end inert test passed.
Resource guard showed no targeted active compiler and about 17 GB free RAM before
the bounded build. Worker exited zero, with closed handles and empty job, no
forced outer cleanup and no GUI. The actual managed status had the expected
instance, remained unauthenticated, omitted the synthetic password, and no
BridgeSession or client UUID was created. The only saved configuration frame is
an explicitly named synthetic test artifact, never a production credential path.

Remaining activation work is **not** a missing handoff primitive now: it is
trusted provisioning of the exact active private UserData/Archipelago directory,
matching packaged bridge metadata, the menu worker and editable/masked widgets,
and the remaining wrong-handle/forced-owner-exit lifecycle negatives. Creating a
new arbitrary subdirectory would disconnect the bridge from the engine's current
UserData path; do not do that or mark a retail profile private automatically.
Provisioning must be part of an explicit new private preparation path, without
modifying frozen candidates. The native menu remains read-only/disabled pending
that integration and verification. No game, GUI, live AP connection, real
credential, frozen package, playtest file or combat setting was changed.

### New-Output Profile Provisioning and Package Metadata

`scripts/archipelago_prepare_private_bridge.py` defaults to read-only inspection.
Explicit `--prepare NEW_DIRECTORY` creates a separate bridge-only package and
empty `UserData/Archipelago` profile; it never converts an existing profile or
copies saves, sessions, checks, settings or credentials. It refuses existing,
linked or source-nested outputs. It copies exactly the apphost, assembly, deps
and runtimeconfig artifacts, verifies copied bytes, rechecks source hashes and
writes paired identical package/launch metadata plus the private-profile marker.
This is not a complete game package and must not be substituted for one.

The metadata records exact artifact hashes and a fixed relative profile path;
it contains no machine paths or credentials. It is local package provenance,
not a signature/authenticity guarantee. Its input must still be an explicitly
reviewed bridge build. Arbitrary external assemblies or probing policy are not
admitted merely because a hash can be calculated.

`APPrivateBridgePackage.h` strictly parses the paired metadata with fixed paths,
exact field/file sets, bounded input and lowercase hash/identity lengths. Native
`Owner::pinDependency` can retain read handles denying writes/deletes to the
assembly and runtime metadata, not just the apphost. This matters because a
pinned apphost alone does not pin the managed code it executes. These native
additions are source-only pending focused compilation and corruption checks;
the existing end-to-end fixture predates them and is not claimed as their proof.

The lightweight Python package test passed inside the audited bounded worker:
source bytes unchanged, exact copied artifacts, identical metadata/marker,
no progress/credential copying, refusal of existing/nested output, and refusal
before output creation when a required artifact is missing. Evidence is under
`build/archipelago/ap-private-provision-20261030-a/`. Synthetic input bytes only;
no real candidate was packaged. Native metadata test source is prepared but not
run while FURI owns the heavy window.

Activation remains blocked on actual native metadata/path admission that pins
all artifacts before startup, controlled attachment to the engine's active
private UserData, and the menu worker/input wiring. The buttons remain disabled;
static labels were deliberately not converted into misleading active inputs.
No frozen candidate or playtest installation was modified.

### Native Package Checks and Background Worker Verified

`APPrivateBridgeWorker.h` now supplies the application-lifetime background
worker intended for the native menu. It has no window pointers or GUI callbacks.
It owns the process owner exclusively on its thread, pins declared dependencies,
prepares/admits once, clears the task frame, publishes only coarse lifecycle
phases, refuses overlapping starts, and handles a user stop with a bounded grace
period followed by termination of its own job only. Ready means private
admission, never server authentication. Leaving a screen must not destroy this
application-lifetime worker; owner shutdown requests stop and joins it.

The new native metadata and worker code compiled in small isolated console
fixtures while FURI was running: targeted compiler inspection was idle and about
17 GB physical RAM was available. No whole-engine build or game ran. Metadata
tests passed matching paired bytes, exact artifact/path requirements, duplicate
field rejection and size/mismatched-pair rejection. The worker passed actual
inert-child asynchronous admission, duplicate refusal and owned stop.

A stricter second dependency check passed: an ordinary synthetic file was
writable before startup, write-open was refused while the worker retained its
pin, and its bytes remained unchanged. This avoids claiming the operating
system's independent protection of a running EXE as proof of our dependency
lock. Both original and strengthened receipts are retained under
`build/archipelago/ap-private-worker-20261030-a/`. Workers exited zero, with
closed handles/empty jobs and no forced outer cleanup or GUI launch.

Still required to wire actual menu callbacks: bounded loading of paired metadata
from the exact active UserData profile, construction of a validated worker task
with all three managed dependency pins, real entry-field/masked password widget
setup, and compile/fixture verification of those actual callbacks. Existing
static fields and disabled buttons were not changed prematurely. The worker is
implemented and tested, but not yet instantiated by the native shell. No real
AP connection, credentials, game, settings or frozen-package changes occurred.

### Actual Menu Wiring Written Behind Verification Gate

`APPrivateBridgeMenu.h` loads only paired bounded metadata at the active profile's
fixed `UserData/Archipelago` location and sibling Bridge directory. It creates a
fresh cryptographic instance ID, a versioned bounded UTF-8 frame, and the worker
task with exactly the three managed dependency pins plus apphost hash. It does
not create/convert a profile or choose an alternate directory. It clears its
temporary password/frame strings after encoding and never logs configuration.

The actual `ArchipelagoShell.cpp` now owns the application-lifetime worker,
reads bounded text entries, validates the port, obtains the profile from
`TheGlobalData->getPath_UserData()`, carries current seed/source/combat identity,
clears password input after handoff and on screen shutdown, and routes guarded
Connect/Disconnect events into worker start/stop. Status parsing uses the owned
instance. Leaving the screen does not terminate the bridge or keep a password.
Static-text setter calls on entry widgets were removed; refresh does not erase
edits once per second.

The real `APConnect.wnd` now declares ENTRYFIELD widgets with limits and a
SECRETTEXT password field, using the actual engine parser's TEXTENTRYDATA order.
All fields and actions remain disabled by `ACTIONS_VERIFIED = false`; this gate
must not be removed just to obtain a passing result. The current source is not
a released or live-accepted connection feature.

Two lightweight layout/source checks passed in the bounded console worker:
actual entry types/limits/password masking, guarded callbacks, private-instance
binding, password clearing and screen-lifetime ownership. These are **not**
execution proof of the callbacks or rendering. The native projection fixture was
updated with the real new instance dependency. Dirty pre-edit callback/layout
bytes are preserved under `build/archipelago/ap-menu-wiring-20261030-a/before/`.

Remaining before enabling: compile/test the menu adapter with actual prepared
synthetic metadata; compile the changed engine caller; exercise the actual
callback path with inert UI/transport dependencies; confirm layout parsing; and
rerun dependency-affected status checks. Solver owns the next heavy slot, so
the engine caller build is deferred rather than competing. No game, GUI, live
connection, real credential, frozen candidate or playtest mutation occurred.

### Actual Caller Compilation and Input-Handler Tests Passed

Fresh guards found about 18 GB available RAM, no active native compiler, and
one modest resident dotnet process. The bounded single-caller compile used the
existing qualified private compiler and read-only PCH, with a new object output;
it completed in the small console check without a whole-game build or link.
The PCH hash remained unchanged. The actual changed `ArchipelagoShell.cpp`
compiled, all 47 dependency-affected status/projection assertions passed, and
three status wiring checks passed. Evidence:
`build/archipelago/ap-menu-compile-20261030-a/`.

The actual `clearPrivatePassword`, `initializePrivateEntries` and
`requestPrivateConnection` bodies were extracted into an inert UI fixture.
Only the verification gate was replaced with a fixture-local boolean; the
production gate stayed false. UI data, GlobalData and worker were explicit
inert dependencies, so this test cannot launch a bridge or connect. Real menu
adapter code loaded a separately prepared synthetic metadata package.

These executed checks passed: disabled gate performs no credential reads or
start; initialization clears/disables fields; valid input produces correct
endpoint/slot/password in the versioned frame with three dependency pins; the
password widget clears; invalid port never reaches the worker; a duplicate
request preserves the existing instance identity; and an unprovisioned active
profile never reaches the worker. First compilation hit a fixture-only `FALSE`
name collision with Windows headers; the fixture was corrected and rerun into
new output, preserving the failed receipt. No production failure was hidden.
Evidence: `build/archipelago/ap-menu-callbacks-20261030-a/`.

All final workers settled with closed handles/empty jobs and no forced outer
cleanup. The production gate remains false: still required is one combined
callback-to-real-worker-to-managed-inert-child lifecycle test plus remaining
malformed-input/ownership negatives and headless layout-parser qualification.
The input-handler test uses an inert worker, while the earlier real-worker and
native-to-managed tests exercise those components separately; do not conflate
them into combined-path proof. No live AP connection, game, GUI, real credential,
frozen-package or playtest mutation occurred.

### Combined Callback / Worker / Managed Child Passed

`requestPrivateDisconnect` is now a separate actual helper used by the real
button callback; semantics are unchanged. The combined test extracts actual
initialize/connect/disconnect/password-clear bodies, uses the real menu adapter,
real worker and owner, and launches the managed test apphost through the actual
private dispatcher. Only widget storage and the verification gate are fixture
dependencies. The managed apphost's test entry supplies the explicit inert
session delegate: it verifies a synthetic password, writes Connecting and waits
for cancellation; no network delegate executes.

Evidence: `build/archipelago/ap-menu-combined-20261030-a/`. Fresh guard showed no
active targeted compiler and about 17 GB free physical RAM. The bounded small
managed/native builds and combined check passed, with closed handles/empty job
and no forced outer cleanup. Production `ACTIONS_VERIFIED` remained false.

Actual assertions passed for disabled-gate no-read/no-start, initialized fields,
cleared password widget, profile admission, current-instance Connecting status
without the password, held exclusive profile lease, duplicate-owner refusal,
Disconnect password clearing, observed child settlement, lease and dependency
release. The test then changed only its newly copied synthetic-package DLL:
the next attempt failed its hash pin, cleared input and rejected old-instance
status. No session/client UUID was created. The intentionally corrupted NEW
test package remains preserved as failure-path evidence, not a deployable build.

This closes the previously missing combined-path test, but does not qualify the
real widget renderer or execute the engine layout parser. Masking is established
by actual WND SECRETTEXT declarations plus bounded widget stubs, not screenshots
or a live GUI claim. The small disconnect-helper refactor also needs the next
isolated actual-caller compile; the earlier caller object remains historical.
Before enabling, finish those dependency-affected checks and review private
package installation/profile admission and ambient managed-loader overrides.
Do not equate a pinned apphost/assembly with a proof against arbitrary injected
runtime environment or a malicious same-user debugger. No real credentials,
connection, game, GUI, frozen package or playtest files were used or changed.

### Final Focused Review and Offline Gate Checks

An independent read-only reviewer found three concrete gaps before activation:
ambient managed-loader overrides, file-derived Connected/acknowledgments after
the owned child ended, and ordinary CLI writers bypassing private-profile
ownership (including a redirected `--session` target). All were corrected:

- Native ownership refuses the principal .NET runtime-root, startup-hook,
  additional-dependency/shared-store, roll-forward and profiler override
  variables before process preparation. No user/machine security setting or
  parent environment is changed. This is fail-closed admission, not a hermetic
  loader or protection from a compromised same-user parent/debugger.
- Private status passes through `requireOwnedState` before acknowledgments
  are consumed. Only Ready worker state retains file-derived state/acks;
  starting/stopping/exited paths cannot stay Connected from a leftover file.
- Actual Main, file-cycle, network-wrapper and pre-write cycle paths reject
  ordinary CLI access to marked private profiles. Both the primary directory
  and actual session-file directory are checked, so `--session` plus reset
  cannot redirect a normal CLI writer into the owned private session.

Evidence: `build/archipelago/ap-private-final-20261030-a/`. Fourteen actual CLI
guard assertions passed, including unchanged synthetic files and redirected
session refusal before output creation. Network checks were pre-canceled, so
even a broken guard could not open a socket. Loader-override refusal and
owned-liveness projection checks passed in a native console fixture.

The actual engine `scanBool`, `scanShort`, `parseTextEntryData` bodies and actual
EntryData declaration parsed all four TEXTENTRYDATA payloads from the real WND
file. Bounds, password-secret flag, numeric port and ASCII settings passed.
This qualifies the changed field parser, **not** full window allocation,
rendering, keyboard focus or visible masking. The refreshed actual
ArchipelagoShell.cpp compiled after the final fixes with its PCH unchanged.
Managed build had zero warnings/errors; bounded workers exited zero with closed
handles/empty jobs and no forced cleanup. No game, GUI or AP server ran.

The independent reviewer reread the fixes and reported no additional concrete
source blocker in the focused review. `ACTIONS_VERIFIED` deliberately remains
false. Offline implementation and focused synthetic verification are complete
for this milestone; native input/rendering and real AP connection/reconnect
acceptance remain separately authorized runtime work. Do not reclassify those
as proven or mutate a frozen candidate to enable this newer code.

The next native check is now specified in
[Bounded Native Connection Input Acceptance](AP-Native-Connection-Acceptance-2026-10-30.md).
Its preparation helper writes only an unapproved plan; no matching native
acceptance runtime or activation mechanism has been built, and no reservation
or launch is authorized. FURI retains the heavy slot.
