# Bridge Stop Lifecycle

October 30, 2026. Source-only continuation of
[Player Connection and Check Status](AP-Player-Status-2026-10-30.md).
No game, GUI, browser, deployment or real network traffic.

## Supported Control Found

The bridge is an existing console application with a real `--connect` path.
It had no `Console.CancelKeyPress` handler; connect, receive and polling waits
used non-cancelable operations. No native menu command API, credential handoff,
supervisor, named-pipe control or automatic reconnect loop exists.

The installed .NET 8.0.33 reference documentation confirms that Ctrl+C/Ctrl+Break
raise `Console.CancelKeyPress`, its Cancel flag prevents immediate default
termination, and `ClientWebSocket.Abort` cancels pending I/O. Those local SDK
contracts support an orderly **local console stop** without inventing menu IPC.
No online research or external connection was needed.

## Implemented

- The network-mode console entry registers one scoped stop handler and removes
  it in `finally`. Repeated/final stop events cannot turn a disposed stop source
  into an unhandled exception. File-bridge mode is unchanged.
- Cancellation reaches connection setup, receive and polling. A cancellation
  registration aborts the owned socket, including a pending send. The network
  loop aborts and observes its final receive task before returning.
- Connecting -> Disconnected is published only after the owned session settles.
  Expected stop-induced cancellation/socket/disposal errors are normal stops;
  unrelated transport failures, malformed state and persistence errors remain
  Error and propagate. No hidden retries or successful reconnect claims.
- Normal results and explicit one-shot completion remain intact. The receive
  memory stream is disposed on success, failure and cancellation.
- No item history, seed binding, credentials, received grants, completed checks,
  acknowledgment semantics or reset policy was changed. Stopping before connect
  cannot apply even an explicitly supplied reset flag.

This aborts the transport locally; it is not a claim of a peer-acknowledged
WebSocket close handshake. Hard kills and console-window closure are not proven
by Ctrl+C handling. Existing stale-status expiry remains the UI safeguard when
no terminal status can be written.

## Focused Verification

Evidence: `build/archipelago/ap-bridge-stop-20261030-a/`.

- 26 network-free assertions on the actual lifetime code: pre-cancel without
  invoking transport, cancel during pending work, cleanup-before-disconnected,
  normal return preservation, no automatic retry, requested versus unrequested
  transport exceptions, persistence/state errors during cancellation, pending
  receive draining and unexpected receive failure visibility.
- The real network wrapper was also invoked with an already-canceled token.
  Its precheck prevented socket creation/connection/authentication. Synthetic
  pending session/outbound bytes stayed unchanged, no client UUID was created,
  and the actual atomic status writer produced Disconnected.
- Two source wiring checks confirm the scoped console handler, cancellation and
  receive cleanup wiring, and continued disabled native menu controls. No actual
  console signal, keyboard input or socket shutdown was exercised.
- Actual bridge sources built into a separate console test assembly with zero
  warnings/errors using an empty local dependency feed. Only the changed-path
  test entry ran; no broad bridge/native/Tank suite was repeated.
- Exact dirty pre-edit source bytes and focused diffs are preserved. All workers
  exited zero with closed handles, empty jobs and no forced cleanup. 260 pinned
  settings/evidence files and 340 frozen-package non-retail-archive file hashes
  matched. Native status UI sources stayed byte-identical to their prior check.

No settings, credentials, authored logic, historical results, frozen package,
playtest installation or archives were altered. This implementation is newer
than the frozen Tank package; that package was not replaced or repinned.

## Genuine Next Gate

The subsequent [private control contract audit](AP-Private-Control-Contract-Gap-2026-10-30.md)
confirms no existing credential-private menu handoff or process-owned command
interface is available to reuse. It records exact missing properties; no new
protocol or launcher was invented.

Native Connect/Disconnect remain disabled. The read-only status file cannot be
repurposed as a command or password channel. Menu control still needs an agreed
credential-private configuration handoff, exact process ownership and a scoped
stop request, followed by real editable/masked controls and separately authorized
native acceptance. A bounded reconnect policy must distinguish transport loss
from authentication, seed or policy rejection before automatic retry is added.

The new console stop path still needs a separately authorized real-socket/console
check. No runtime acceptance is implied by these synthetic checks. Current
mission-evidence, save/load and remaining progression gates are unchanged.
