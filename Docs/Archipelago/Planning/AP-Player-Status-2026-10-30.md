# Player Connection and Check Status

October 30, 2026. Source integration in `codex/ap-framework-main-integration`.
No game, GUI, browser, network session, deployment or archive operation.

## Implemented in the Existing Native Screens

The Hub, Connection and Check Tracker no longer load their live display from
`APShellReviewFixture.json`. Mission Intel and mission selection are unchanged.
The retained review fixture parser is not a fallback for these screens.

- Connection state comes from a new read-only `Bridge-Status.json` written by
  the actual bridge lifecycle and successful network cycles. A socket alone is
  not Connected: transport, authentication, complete item history and slot data
  must all be present. Normal one-shot termination publishes Disconnected;
  connection failure publishes Error. File-bridge mode never claims an AP
  network connection.
- The menu reads only the active private user-data directory. Missing,
  malformed, oversized, stale or wrong-session status cannot show Connected or
  supply confirmations. Seed, slot, nonce, source and combat-profile identities
  must match the verified native slot data. An unbound startup/error report
  cannot carry progress or claim Connected.
- A heartbeat older than 30 seconds becomes Disconnected / Bridge not
  responding. A future timestamp is not accepted. This is UI liveness telemetry,
  not proof that a process cannot die between heartbeats, and never affects AP
  access, combat or rewards.
- The tracker enumerates selected mission checks and spawned roots from native
  slot data. Saved check state comes from the existing native progress query.
  No Mob members, passengers or drones become new rows or locations.
- `[Saved]` and `[Confirmed]` are distinct. Confirmations come only from actual
  server `Connected`/`RoomUpdate` checked-location packets. The bridge's existing
  optimistic submitted-check set is deliberately not reused as acknowledgment.
  Receipt/replay/submission behavior itself is unchanged.
- Counts show `--` when no verified session is available. Session changes clear
  old rows. Native unit display names and familiar general names are used rather
  than presenting internal engine labels as the main unit text.
- Visible screens refresh at most once per second unless explicitly populated;
  progress and connection changes refresh without fabricating a connected state.

The UI handles Connecting, Syncing, Connected, Reconnecting, Disconnected and
Error. **The current bridge has no automatic reconnect loop.** Recognizing the
Reconnecting state is not a claim that retry is implemented; current failures
terminate with Error and an external restart begins Connecting.

## Exact Control Boundary

Follow-up: [Bridge Stop Lifecycle](AP-Bridge-Stop-Lifecycle-2026-10-30.md) adds a
tested source-level console cancellation path. It does not enable menu controls,
automatic reconnect or credential handoff, and has not had a live-socket check.

The existing native Connection panel is not an editable settings form. Its
Connect/Disconnect buttons remain disabled. The repository has no safe menu
contract for starting/stopping the external bridge, owning its lifetime,
supplying credentials privately or changing the configured endpoint. No process
launcher, command file, password store, automatic retry or fake button success
was introduced to hide that gap. The screen says connection is managed by the
external bridge; it never claims a password was stored.

Credentials, server addresses, tokens and raw exception messages are not emitted
in the status document. Only a fixed error code is exposed. A telemetry write
failure cannot mutate progress or change receipt handling; an old status expires.
No existing credential or connection setting was read or rewritten by these tests.

## Status Contract

Schema version 1, kind `generalsap_bridge_status`:

- State and Unix-second publication time.
- Seed ID, slot name, session nonce, source hash and combat-profile hash.
- Explicit transport/authentication/item-history readiness booleans.
- Selected server-acknowledged numeric location IDs, never sent-only IDs.
- Fixed empty/`connection_failed` error code, no free-form secret-bearing text.

The native parser validates the complete field set, types, time, session and
selected IDs using the existing strict JSON parser. It has a 1 MiB input bound.
This document is advisory UI telemetry, never an item receipt, completion
command, mission evidence file or authorization to unlock anything.

## Focused Verification

Evidence directory: `build/archipelago/ap-player-status-20261030-a/`.

- 14 network-free assertions on actual bridge code: readiness components,
  unbound state, selected acknowledgment filtering, submission versus actual
  acknowledgment, server snapshot replacement, privacy and atomic file output.
- 47 native console assertions using those actual C#-produced synthetic JSON
  files and the extracted real UI projection. Includes all states, heartbeat
  expiry, future time, wrong seed/nonce, incomplete online claims, invalid IDs,
  interrupted/oversized input, saved progress without a bridge, no mutation of
  native progress and clearing rows after unload.
- Three changed-path source wiring tests: no review fallback, periodic native
  refresh, correct private user-data path, bounded input, disabled unsupported
  controls, no credential claim and no submission-as-acknowledgment shortcut.
- Actual bridge sources compiled with zero warnings/errors in an isolated test
  assembly, using a local empty dependency feed. Tests invoked only the explicit
  network-free entry, never the bridge network loop.
- The changed real `ArchipelagoShell.cpp` Release caller compiled with the
  existing read-only PCH and qualified private compiler. No full game linked.
  After improving human-readable unit names, only dependent native/wiring checks
  were rerun in new output folders; the earlier receipts remain intact.
- All owned workers exited zero with closed handles, empty jobs and no forced
  cleanup. Exact dirty pre-edit source bytes and focused diffs are preserved.
- 260 pinned settings/evidence files and the frozen Tank package's non-retail-
  archive file hashes matched. Exact package-file count and source/build hashes
  are in `verification.json`. Multi-GB retail archives were not rescanned or
  written. No settings, authored logic, historical results or playtest changes.

## Remaining Acceptance

No rendered layout, focus, real-server behavior or combined-game acceptance was
performed. This implementation is newer than the frozen Tank package; that
package, its matched bridge, source locks and private profile were not replaced
or repinned. A separately authorized later candidate must contain both sides
before testing this interface in game. Keep the existing save/load gate distinct.

The player still needs a safe connection-control/credential handoff contract to
connect from the menu. Whole-mission logic, qualified counter collection, Supply
Cache delivery and release installation remain separate unfinished work.
