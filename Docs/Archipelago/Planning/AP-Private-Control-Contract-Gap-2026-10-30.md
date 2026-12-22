# Private Connection Control: Exact Contract Gap

Source-only follow-up, October 30, 2026. No implementation change, test rerun,
connection, credential creation/read/transmission, game/GUI launch or deployment.

## Existing Interfaces Inspected

| Existing interface | What it actually supports | What it does not establish |
| --- | --- | --- |
| `BridgeArgs.Parse` in `tools/bridge/GeneralsAPBridge/Program.cs` | Console startup arguments for endpoint, slot, password, UUID and private data directory | Private menu-to-bridge handoff; `--password` is an argument, not an inherited private channel |
| `SendConnectAsync` in `ApNetworkBridge.cs` | Sends the configured credentials in the existing AP authentication packet | Authority for an in-game menu to create/configure a bridge process |
| `BridgeLifecycle.cs` | Scoped Ctrl+C/Ctrl+Break cancellation for that bridge console process | A command endpoint callable from the native menu, or an owned supervisor/reconnect policy |
| `BridgeClientId.txt` | Stable AP client UUID | Process identity, ownership, control nonce, permission to stop another instance or a secret credential |
| `Bridge-Status.json` | Read-only, identity-bound UI telemetry with liveness expiry | Authentication of a requester or permission to start, configure, disconnect or reset anything |
| `Bridge-Inbound.json` / `Bridge-Outbound.json` / `BridgeSession.json` and fixture-only `LocalBridgeSession.json` | Existing seed, grants, saved progress and check translation contracts | A safe control or password channel; these files must not be repurposed |
| `ArchipelagoShell.cpp` and `APConnect.wnd` | Native status display; Connect/Disconnect disabled; the four apparent Edit fields are static-text controls | Credential entry, private handoff, process ownership or actionable connect/disconnect handlers |
| Console smoke helpers and bounded owned-job worker | Isolated tests/builds and one-shot bridge checks with owned cleanup | A persistent player-facing service owner or a native menu control API |

The bridge source was inspected for standard-input/private-pipe control,
process supervision and reconnect/stop APIs. None is implemented in the current
bridge/menu path. The existing generic console-worker ownership checks do not
create a private credential or native menu protocol. The network smoke helper
starts a one-shot process with arguments; it is not a reusable secure menu service.

This does **not** mean Windows/.NET cannot support such an extension. It means
there is no existing agreed private configuration/control contract to implement
against. Adding a command file, unauthenticated pipe, password argument launcher
or PID-by-name kill would invent that missing contract, contrary to this scope.

## What Must Be Defined Before Enabling Controls

1. **Private startup handoff:** who owns the endpoint/slot/password configuration,
   how it reaches the bridge without public arguments or plaintext shared files,
   who may read it and when secrets are discarded. Existing credentials must not
   be migrated, read or transmitted merely to implement this channel.
2. **Exact process ownership:** which component starts the bridge; how it binds
   executable identity, private profile/session and one live process lifetime;
   how stale ownership is rejected. An AP UUID or PID alone is insufficient.
3. **Scoped commands and replies:** who may request stop/reconnect, how one
   request is authenticated and acknowledged, and how the UI distinguishes
   requested, accepted, stopping and stopped without confusing telemetry with
   command authorization. A stop must never target an unrelated bridge/game.
4. **Failure and data boundaries:** cancellation/exit deadlines, crash recovery,
   queued checks and receipt synchronization, explicit refusal of seed/policy
   replacement, and no automatic resets or silent credential persistence.
5. **Reconnect policy:** which transport failures permit retry and which
   authentication/seed/policy failures must stop; bounded attempts/backoff and
   a clear user stop that prevents a later automatic reconnect.
6. **Actual native input controls:** editable endpoint/slot fields and a masked,
   non-persistent password field bound to that approved API. Current static
   text must not masquerade as working inputs.

These are required properties, **not** an implemented or newly selected pipe,
socket, service, credential-store or launcher protocol. No such design was
silently chosen in this audit.

## Current Safe Stop Point

Keep the native read-only monitor/tracker and disabled controls. The real CLI
connect path and source-level console stop path remain as previously tested;
no automatic reconnect is claimed. The next implementation gate is an agreed
private handoff and process-owned command contract, not another Tank test or
another mock connection screen. Its eventual live-socket/native acceptance
still needs separate authorization.

A concrete minimal proposal is recorded in
[Private AP Connection Control](AP-Private-Connection-Control-Design-2026-10-30.md).
It is a review design, not a selected or enabled implementation.

No settings, credentials, authored logic, combat records, frozen package,
playtest files, source implementation or archives were changed. Existing
passing checks were not repeated because no behavior changed in this audit.
