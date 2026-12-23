using System.Net.WebSockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private const int ClientGoalStatus = 30;
    private const int FullRemoteItemsHandling = 0b111;
    private const int FallbackStartingMoneyPerItem = 2000;
    private const double FallbackProductionMultiplierStep = 0.25;
    private const double FallbackProductionMultiplierCap = 4.0;
    private const int MaxWebSocketMessageBytes = 32 * 1024 * 1024;
    private const string BossVictoryRuntimeKey = "mission.boss.victory";
    private const string ReceiptSyncBarrierKey = "generalsap_receipt_sync_barrier";

    private static readonly Dictionary<string, string> VictoryMedalMapByItemName = new(StringComparer.Ordinal)
    {
        ["Air Force General Medal"] = "air_force",
        ["Laser General Medal"] = "laser",
        ["Superweapons General Medal"] = "superweapon",
        ["Tank General Medal"] = "tank",
        ["Nuke General Medal"] = "nuke",
        ["Stealth General Medal"] = "stealth",
        ["Toxin General Medal"] = "toxin",
    };

    private static readonly Dictionary<string, long> VictoryMedalItemIdByName = new(StringComparer.Ordinal)
    {
        ["Air Force General Medal"] = 270100100,
        ["Laser General Medal"] = 270100101,
        ["Superweapons General Medal"] = 270100102,
        ["Tank General Medal"] = 270100103,
        ["Nuke General Medal"] = 270100104,
        ["Stealth General Medal"] = 270100105,
        ["Toxin General Medal"] = 270100106,
    };

    private static readonly Dictionary<string, string> RuntimeGroupByItemName = new(StringComparer.Ordinal)
    {
        ["Shared Rocket Infantry"] = "Shared_RocketInfantry",
        ["Shared Tanks"] = "Shared_Tanks",
        ["Shared Machine Gun Vehicles"] = "Shared_MachineGunVehicles",
        ["Shared Artillery"] = "Shared_Artillery",
        ["Upgrade Radar"] = "Upgrade_Radar",
        ["Shared War Factories and Arms Dealers"] = "Shared_WarFactoriesArmsDealers",
        ["Shared Strategy Buildings"] = "Shared_StrategyBuildings",
        ["Shared Base Defenses"] = "Shared_BaseDefenses",
        ["Shared Infantry Vehicles"] = "Shared_InfantryVehicles",
        ["Shared Miscellaneous Infantry"] = "Shared_MiscInfantry",
        ["Shared Miscellaneous Vehicles"] = "Shared_MiscVehicles",
        ["Shared Helicopters"] = "Shared_ComanchesHelixes",
        ["Shared Airfields"] = "Shared_AirFields",
        ["Shared Planes"] = "Shared_PlaneTypeAircraft",
        ["Vehicle Upgrades"] = "Upgrade_Vehicles",
        ["Income Buildings"] = "Shared_AltMoneyBuildings",
        ["Superweapon Buildings"] = "Shared_Superweapons",
    };

    private static readonly Dictionary<string, long> RuntimeGroupItemIdByName = new(StringComparer.Ordinal)
    {
        ["Shared Rocket Infantry"] = 270100001,
        ["Shared Tanks"] = 270100002,
        ["Shared Machine Gun Vehicles"] = 270100003,
        ["Shared Artillery"] = 270100004,
        ["Upgrade Radar"] = 270100005,
        ["Shared War Factories and Arms Dealers"] = 270100009,
        ["Shared Strategy Buildings"] = 270100010,
        ["Shared Base Defenses"] = 270100011,
        ["Shared Infantry Vehicles"] = 270100012,
        ["Shared Miscellaneous Infantry"] = 270100013,
        ["Shared Miscellaneous Vehicles"] = 270100014,
        ["Shared Helicopters"] = 270100015,
        ["Shared Airfields"] = 270100016,
        ["Shared Planes"] = 270100017,
        ["Vehicle Upgrades"] = 270100018,
        ["Income Buildings"] = 270100019,
        ["Superweapon Buildings"] = 270100020,
    };

    private sealed class FatalBridgeProtocolException(string message) : InvalidOperationException(message);

    private static async Task<int> RunNetworkBridgeAsync(BridgeArgs args, CancellationToken stop = default)
    {
        RejectPrivateProfileForCli(args);
        if (string.IsNullOrWhiteSpace(args.SlotName))
        {
            throw new ArgumentException("--slot-name is required with --connect");
        }

        Directory.CreateDirectory(args.ArchipelagoDir);
        Uri serverUri = NormalizeServerUri(args.ConnectAddress!);
        NetworkBridgeState state = new(args);

        return await RunBridgeLifetimeAsync(token => RunNetworkWithReconnectAsync(args, state, serverUri, token),
            phase => PublishBridgeStatus(args, state, phase, false), stop);
    }

    private static async Task<int> RunNetworkWithReconnectAsync(BridgeArgs args, NetworkBridgeState state, Uri serverUri,
        CancellationToken stop)
    {
        int[] backoffSeconds = [1, 2, 4, 8, 15, 30];
        int attempt = 0;
        while (true)
        {
            stop.ThrowIfCancellationRequested();
            try
            {
                return await RunNetworkSessionAsync(args, state, serverUri, stop);
            }
            catch (Exception error) when (!args.Once && !stop.IsCancellationRequested
                && error is WebSocketException or IOException or TimeoutException or InvalidOperationException
                && error is not FatalBridgeProtocolException)
            {
                if (state.Authenticated)
                    attempt = 0;
                int delaySec = backoffSeconds[Math.Min(attempt, backoffSeconds.Length - 1)];
                attempt++;
                state.ResetTransientConnectionState();
                PublishBridgeStatus(args, state, "reconnecting", false);
                Console.Error.WriteLine($"[GeneralsAPBridge] Connection lost ({error.Message}); reconnecting in {delaySec}s...");
                await Task.Delay(TimeSpan.FromSeconds(delaySec), stop);
                PublishBridgeStatus(args, state, "connecting", false);
            }
        }
    }

    private static async Task<int> RunNetworkSessionAsync(BridgeArgs args, NetworkBridgeState state, Uri serverUri,
        CancellationToken stop)
    {
        using ClientWebSocket socket = new();
        await socket.ConnectAsync(serverUri, stop);
        Console.WriteLine($"[GeneralsAPBridge] Connected socket: {serverUri}");

        return await RunNetworkLoopAsync(socket, args, state, stop);
    }

    private static async Task CloseSocketGracefullyAsync(ClientWebSocket socket)
    {
        if (socket.State is WebSocketState.Open or WebSocketState.CloseReceived)
        {
            try
            {
                using CancellationTokenSource closeCts = new(TimeSpan.FromSeconds(1));
                await socket.CloseOutputAsync(WebSocketCloseStatus.NormalClosure, "shutdown", closeCts.Token);
            }
            catch
            {
                // Fall back to socket.Abort() in caller's finally block.
            }
        }
    }

    private static async Task<int> RunNetworkLoopAsync(ClientWebSocket socket, BridgeArgs args,
        NetworkBridgeState state, CancellationToken stop)
    {
        DateTime handshakeDeadlineUtc = DateTime.UtcNow.AddSeconds(30);
        using CancellationTokenSource socketCts = new();
        Task<string?> receiveTask = ReceiveTextMessageAsync(socket, socketCts.Token);
        try
        {
            while (socket.State == WebSocketState.Open)
            {
                bool ready = state.Authenticated && state.SlotData is not null;
                TimeSpan pollDelay = ready
                    ? TimeSpan.FromSeconds(Math.Clamp(args.PollIntervalSeconds, 0.1, 0.25))
                    : TimeSpan.FromSeconds(5);

                Task completed;
                try
                {
                    completed = await Task.WhenAny(receiveTask, Task.Delay(pollDelay, stop));
                }
                catch (OperationCanceledException) when (stop.IsCancellationRequested)
                {
                    break;
                }
                if (stop.IsCancellationRequested)
                    break;

                if (completed != receiveTask)
                {
                    if (!ready)
                    {
                        if (DateTime.UtcNow > handshakeDeadlineUtc)
                            throw new TimeoutException("Timed out before Archipelago authentication completed.");
                        continue;
                    }

                    DateTime reqWriteUtc = GetLogicMapRequestsWriteTimeUtc(args.ArchipelagoDir);
                    bool fullPollDue = DateTime.UtcNow >= state.NextFullPollUtc;
                    bool logicReqChanged = reqWriteUtc != state.LastLogicMapRequestWriteUtc;
                    if (!args.Once && !fullPollDue)
                    {
                        if (logicReqChanged && state.ReceivedItemsSynced && state.SlotData is not null)
                        {
                            state.LastLogicMapRequestWriteUtc = reqWriteUtc;
                            await HandleLogicMapFastTickAsync(socket, args, state);
                        }
                        continue;
                    }
                    state.LastLogicMapRequestWriteUtc = reqWriteUtc;
                    state.NextFullPollUtc = DateTime.UtcNow.AddSeconds(Math.Clamp(args.PollIntervalSeconds, 0.1, 15.0));

                    if (args.Once)
                    {
                        DateTime receivedItemsDeadlineUtc = state.AuthenticatedAtUtc?.AddSeconds(30) ?? handshakeDeadlineUtc;
                        if (state.ReceivedItemsSynced)
                        {
                            BridgeCycleResult onceResult = await RunNetworkCycleAsync(socket, args, state);
                            Console.WriteLine($"[GeneralsAPBridge] Ready: completedChecks={onceResult.CompletedChecks} completedLocations={onceResult.CompletedLocations} submitted={onceResult.SubmittedLocations}");
                            int pendingAcks = state.SubmittedLocationIds.Except(state.ServerAcknowledgedLocationIds).Count();
                            if (onceResult.SubmittedLocations > 0 || pendingAcks > 0 || state.GoalSent)
                                receiveTask = await DrainOnceRepliesAsync(socket, args, state, receiveTask, socketCts.Token, onceResult.SubmittedLocations + pendingAcks, state.GoalSent);
                            await CloseSocketGracefullyAsync(socket);
                            return 0;
                        }
                        if (DateTime.UtcNow > receivedItemsDeadlineUtc)
                            throw new TimeoutException("Timed out waiting for complete Archipelago item history.");
                        continue;
                    }

                    BridgeCycleResult pollResult = await RunNetworkCycleAsync(socket, args, state);
                    if (!state.InitialReadyLogged || pollResult.Merged || pollResult.SubmittedLocations > 0)
                    {
                        state.InitialReadyLogged = true;
                        Console.WriteLine($"[GeneralsAPBridge] Ready: completedChecks={pollResult.CompletedChecks} completedLocations={pollResult.CompletedLocations} submitted={pollResult.SubmittedLocations}");
                    }
                    continue;
                }

                string? message = await receiveTask;
                if (message is null) break;
                receiveTask = ReceiveTextMessageAsync(socket, socketCts.Token);

                foreach (JsonObject packet in ParsePacketArray(message))
                    await ProcessNetworkPacketAsync(socket, args, state, packet);

                if (state.Authenticated && state.SlotData is not null)
                {
                    BridgeCycleResult packetResult = await RunNetworkCycleAsync(socket, args, state);
                    if (args.Once && state.ReceivedItemsSynced)
                    {
                        Console.WriteLine($"[GeneralsAPBridge] Ready: completedChecks={packetResult.CompletedChecks} completedLocations={packetResult.CompletedLocations} submitted={packetResult.SubmittedLocations}");
                        int pendingAcks = state.SubmittedLocationIds.Except(state.ServerAcknowledgedLocationIds).Count();
                        if (packetResult.SubmittedLocations > 0 || pendingAcks > 0 || state.GoalSent)
                            receiveTask = await DrainOnceRepliesAsync(socket, args, state, receiveTask, socketCts.Token, packetResult.SubmittedLocations + pendingAcks, state.GoalSent);
                        await CloseSocketGracefullyAsync(socket);
                        return 0;
                    }
                    if (!state.InitialReadyLogged || packetResult.Merged || packetResult.SubmittedLocations > 0)
                    {
                        state.InitialReadyLogged = true;
                        Console.WriteLine($"[GeneralsAPBridge] Cycle: completedChecks={packetResult.CompletedChecks} completedLocations={packetResult.CompletedLocations} submitted={packetResult.SubmittedLocations}");
                    }
                }
            }

            if (stop.IsCancellationRequested)
            {
                if (socket.State == WebSocketState.Open && state.Authenticated && state.SlotData is not null)
                {
                    try
                    {
                        BridgeCycleResult finalFlush = await RunNetworkCycleAsync(socket, args, state);
                        if (finalFlush.SubmittedLocations > 0 || state.GoalSent)
                            await Task.Delay(500, CancellationToken.None);
                    }
                    catch
                    {
                        // Best-effort final flush before shutdown.
                    }
                    await CloseSocketGracefullyAsync(socket);
                }
                stop.ThrowIfCancellationRequested();
            }
            throw new WebSocketException("Archipelago socket closed.");
        }
        finally
        {
            socketCts.Cancel();
            socket.Abort();
            await DrainNetworkReceiveAsync(receiveTask);
        }
    }

    private static async Task<Task<string?>> DrainOnceRepliesAsync(
        ClientWebSocket socket,
        BridgeArgs args,
        NetworkBridgeState state,
        Task<string?> receiveTask,
        CancellationToken receiveToken,
        int submittedCount,
        bool goalSent)
    {
        DateTime hardDeadlineUtc = DateTime.UtcNow.AddSeconds(2.0);
        TimeSpan quietSettle = TimeSpan.FromMilliseconds(150);
        TimeSpan goalInitialWait = TimeSpan.FromMilliseconds(300);
        bool receivedAnyPacket = false;

        while (socket.State == WebSocketState.Open)
        {
            bool allSubmittedAcked = state.SubmittedLocationIds.IsSubsetOf(state.ServerAcknowledgedLocationIds);
            TimeSpan remaining = hardDeadlineUtc - DateTime.UtcNow;
            if (remaining <= TimeSpan.Zero)
                break;

            TimeSpan wait;
            if (submittedCount > 0 && !allSubmittedAcked)
                wait = remaining;
            else if (submittedCount == 0 && goalSent && !receivedAnyPacket)
                wait = remaining < goalInitialWait ? remaining : goalInitialWait;
            else
                wait = remaining < quietSettle ? remaining : quietSettle;

            Task completed = await Task.WhenAny(receiveTask, Task.Delay(wait, CancellationToken.None));
            if (completed != receiveTask)
                break;

            string? message = await receiveTask;
            if (message is null)
                break;

            receiveTask = ReceiveTextMessageAsync(socket, receiveToken);
            foreach (JsonObject packet in ParsePacketArray(message))
                await ProcessNetworkPacketAsync(socket, args, state, packet);
            receivedAnyPacket = true;
        }

        if (receivedAnyPacket && state.Authenticated && state.SlotData is not null)
            await RunNetworkCycleAsync(socket, args, state);

        return receiveTask;
    }

    private static async Task ProcessNetworkPacketAsync(ClientWebSocket socket, BridgeArgs args, NetworkBridgeState state, JsonObject packet)
    {
        string cmd = GetString(packet, "cmd", "");
        switch (cmd)
        {
            case "RoomInfo":
                state.ApplyRoomInfo(packet);
                if (!state.DataPackageRequested)
                {
                    await SendPacketsAsync(socket, new JsonObject
                    {
                        ["cmd"] = "GetDataPackage",
                        ["games"] = new JsonArray(GameName),
                    });
                    state.DataPackageRequested = true;
                }
                break;

            case "DataPackage":
                state.LoadDataPackage(packet);
                if (!state.ConnectSent)
                {
                    await SendConnectAsync(socket, args);
                    state.ConnectSent = true;
                }
                break;

            case "Connected":
                JsonObject connectedSlotData = RequiredObject(packet, "slot_data", "Connected");
                ValidateFoundrySlotData(connectedSlotData);
                ValidatePrivateSeed(args, connectedSlotData);
                state.Authenticated = true;
                state.AuthenticatedAtUtc = DateTime.UtcNow;
                state.Team = GetInt(packet, "team", 0);
                state.Slot = GetInt(packet, "slot", 0);
                state.SetServerLocationState(packet);
                state.ApplyConnectedHintsMeta(packet);
                state.SlotData = connectedSlotData;
                Console.WriteLine($"[GeneralsAPBridge] Authenticated slot={state.Slot} team={state.Team}");
                // AP 0.6.7 omits empty histories, even on Sync. Its ordered Get reply
                // confirms Sync was processed without treating silence as success.
                state.EmptyReceiptSyncPending = true;
                string hintsKey = state.HintsStorageKey;
                await SendPacketsAsync(socket,
                    new JsonObject { ["cmd"] = "Sync" },
                    new JsonObject { ["cmd"] = "Get", ["keys"] = new JsonArray(ReceiptSyncBarrierKey, hintsKey) },
                    new JsonObject { ["cmd"] = "SetNotify", ["keys"] = new JsonArray(hintsKey) });
                break;

            case "ReceivedItems":
                if (!state.ApplyReceivedItemsPacket(packet))
                {
                    await SendPacketsAsync(socket, new JsonObject { ["cmd"] = "Sync" });
                }
                break;

            case "RoomUpdate":
                state.ApplyRoomUpdate(packet);
                break;

            case "Retrieved":
                state.ApplyReceiptSyncBarrier(packet);
                state.ApplyHintsFromRetrieved(packet);
                break;

            case "ConnectionRefused":
                throw new FatalBridgeProtocolException("Connection refused: " + string.Join(", ", ToStringSet(packet["errors"])));

            case "InvalidPacket":
                throw new FatalBridgeProtocolException("Invalid packet from server: " + GetString(packet, "text", "(no text)"));

            case "SetReply":
                state.ApplyHintsFromSetReply(packet);
                break;

            case "Print":
            case "PrintJSON":
                break;

            default:
                if (!string.IsNullOrWhiteSpace(cmd))
                {
                    Console.WriteLine($"[GeneralsAPBridge] Ignored server packet: {cmd}");
                }
                break;
        }
    }

    private static async Task SendConnectAsync(ClientWebSocket socket, BridgeArgs args)
    {
        string uuid = GetOrCreateClientUuid(args);
        await SendPacketsAsync(socket, new JsonObject
        {
            ["cmd"] = "Connect",
            ["password"] = args.Password,
            ["game"] = GameName,
            ["name"] = args.SlotName,
            ["uuid"] = uuid,
            ["version"] = new JsonObject
            {
                ["major"] = 0,
                ["minor"] = 6,
                ["build"] = 7,
                ["class"] = "Version",
            },
            ["items_handling"] = FullRemoteItemsHandling,
            ["tags"] = new JsonArray("GeneralsAPBridge"),
            ["slot_data"] = true,
        });
    }

    private static async Task<BridgeCycleResult> RunNetworkCycleAsync(ClientWebSocket socket, BridgeArgs args, NetworkBridgeState state)
    {
        RejectPrivateProfileForCli(args);
        JsonObject slotData = state.SlotData ?? throw new InvalidOperationException("network slot data missing");
        ValidatePrivateSeed(args, slotData);
        string slotDataPath = Path.Combine(args.ArchipelagoDir, SlotDataFileName);
        Dictionary<string, int> runtimeKeyToLocationId = BuildRuntimeKeyMap(slotData);
        Dictionary<int, string> locationIdToRuntimeKey = BuildLocationIdToRuntimeKeyMap(runtimeKeyToLocationId);
        HashSet<int> selectedLocationIds = new(runtimeKeyToLocationId.Values);
        int bossVictoryLocationId = runtimeKeyToLocationId.GetValueOrDefault(BossVictoryRuntimeKey, -1);

        string sessionPath = GetSessionPath(args);
        JsonObject session = LoadOrCreateSession(sessionPath, slotData, args.ResetSession, slotDataPath);
        bool changed = args.ResetSession || !File.Exists(sessionPath);

        changed |= state.ApplyToSession(session, selectedLocationIds, locationIdToRuntimeKey);

        string outboundPath = Path.Combine(args.ArchipelagoDir, "Bridge-Outbound.json");
        if (File.Exists(outboundPath))
        {
            try
            {
                JsonObject outbound = LoadObject(outboundPath, "outbound bridge state");
                changed |= MergeOutbound(session, outbound, runtimeKeyToLocationId);
            }
            catch (Exception ex) when (!args.Once && ex is IOException or JsonException)
            {
                // Transient mid-write read collision from game engine; retry next poll.
            }
        }

        byte[] slotBytes = SerializeJson(slotData);
        JsonObject inbound = BuildInbound(session, slotData, slotDataPath, slotBytes);
        AtomicWriteBytes(slotDataPath, slotBytes);
        if (changed)
        {
            AtomicWriteJson(sessionPath, session);
        }
        AtomicWriteJson(Path.Combine(args.ArchipelagoDir, "Bridge-Inbound.json"), inbound);
        args.ResetSession = false;
        PublishRewardHistory(args.ArchipelagoDir, state.BuildRewardHistory());
        if (changed || !state.InitialReadyEventLogged)
        {
            state.InitialReadyEventLogged = true;
            AppendEvent(args.ArchipelagoDir, changed ? "network_cycle_merged" : "network_cycle_ready", inbound);
        }

        List<int> toSubmit = ToIntSet(session["completedLocations"])
            .Where(selectedLocationIds.Contains)
            .Where(locationId => state.ServerKnownLocationIds.Contains(locationId))
            .Where(locationId => !state.ServerCheckedLocationIds.Contains(locationId))
            .Where(locationId => !state.SubmittedLocationIds.Contains(locationId))
            .Where(locationId => locationId != bossVictoryLocationId)
            .OrderBy(locationId => locationId)
            .ToList();

        if (toSubmit.Count > 0)
        {
            await SendPacketsAsync(socket, new JsonObject
            {
                ["cmd"] = "LocationChecks",
                ["locations"] = ToJsonArray(toSubmit),
            });
            state.SubmittedLocationIds.UnionWith(toSubmit);
        }

        JsonObject? goalStatus = BuildGoalStatusPacket(session, runtimeKeyToLocationId, state.GoalSent);
        if (goalStatus is not null)
        {
            await SendPacketsAsync(socket, goalStatus);
            state.GoalSent = true;
        }

        PublishBridgeStatus(args, state, state.ReceivedItemsSynced ? "connected" : "syncing",
            socket.State == WebSocketState.Open);

        if (state.ReceivedItemsSynced)
        {
            await SendPendingHintRequestsAsync(socket, args, state);
            SortedSet<int> localDone = ToIntSet(session["completedLocations"]);
            state.LastLocalCompletedLocations = new HashSet<int>(localDone);
            PublishLogicMapStateSafe(
                args.ArchipelagoDir,
                slotData,
                state.GetReceivedItemCounts(),
                localDone,
                state.ServerAcknowledgedLocationIds,
                state.HintsByLocationId,
                state.HintPoints,
                state.ComputeHintCost());
            state.LastLogicMapRequestWriteUtc = GetLogicMapRequestsWriteTimeUtc(args.ArchipelagoDir);
        }

        return new BridgeCycleResult(
            CountArray(session, "completedChecks"),
            CountArray(session, "completedLocations"),
            changed,
            toSubmit.Count
        );
    }

    private static async Task HandleLogicMapFastTickAsync(ClientWebSocket socket, BridgeArgs args, NetworkBridgeState state)
    {
        if (state.SlotData is null || !state.ReceivedItemsSynced)
            return;
        await SendPendingHintRequestsAsync(socket, args, state);
        PublishLogicMapStateSafe(
            args.ArchipelagoDir,
            state.SlotData,
            state.GetReceivedItemCounts(),
            state.LastLocalCompletedLocations,
            state.ServerAcknowledgedLocationIds,
            state.HintsByLocationId,
            state.HintPoints,
            state.ComputeHintCost());
    }

    private static async Task SendPendingHintRequestsAsync(ClientWebSocket socket, BridgeArgs args, NetworkBridgeState state)
    {
        if (socket.State != WebSocketState.Open || !state.Authenticated || !state.ReceivedItemsSynced)
            return;
        List<int> hintLocs = DrainPendingHintRequests(
            args.ArchipelagoDir,
            state.HintPoints,
            state.ComputeHintCost(),
            state.ServerKnownLocationIds,
            state.ServerCheckedLocationIds,
            state.HintsByLocationId);
        if (hintLocs.Count > 0)
        {
            await SendPacketsAsync(socket, new JsonObject
            {
                ["cmd"] = "CreateHints",
                ["locations"] = ToJsonArray(hintLocs),
            });
            Console.WriteLine($"[GeneralsAPBridge] Requested AP hints for {hintLocs.Count} location(s): {string.Join(", ", hintLocs)}");
        }
    }

    private static JsonObject? BuildGoalStatusPacket(JsonObject session, Dictionary<string, int> runtimeKeyToLocationId, bool goalSent)
    {
        int bossVictoryLocationId = runtimeKeyToLocationId.GetValueOrDefault(BossVictoryRuntimeKey, -1);
        if (goalSent || bossVictoryLocationId <= 0 || !ToIntSet(session["completedLocations"]).Contains(bossVictoryLocationId))
            return null;
        return new JsonObject { ["cmd"] = "StatusUpdate", ["status"] = ClientGoalStatus };
    }

    private static Uri NormalizeServerUri(string address)
    {
        string value = address.Trim();
        if (value.StartsWith("archipelago://", StringComparison.OrdinalIgnoreCase))
        {
            value = "ws://" + value["archipelago://".Length..];
        }
        else if (!value.Contains("://", StringComparison.Ordinal))
        {
            string hostPart = value.StartsWith('[')
                ? value[..(value.IndexOf(']') + 1)]
                : value.Split(':', 2)[0];
            bool isLoopback = hostPart.Equals("localhost", StringComparison.OrdinalIgnoreCase)
                || hostPart.Equals("127.0.0.1", StringComparison.Ordinal)
                || hostPart.Equals("[::1]", StringComparison.Ordinal)
                || hostPart.Equals("::1", StringComparison.Ordinal);
            value = (isLoopback ? "ws://" : "wss://") + value;
        }
        Uri uri = new(value, UriKind.Absolute);
        if (uri.Scheme is not ("ws" or "wss") || string.IsNullOrWhiteSpace(uri.Host))
        {
            throw new ArgumentException("--connect must use ws://, wss://, archipelago://, or host:port");
        }
        return uri;
    }

    private static async Task SendPacketsAsync(ClientWebSocket socket, params JsonObject[] packets)
    {
        JsonArray array = new();
        foreach (JsonObject packet in packets)
        {
            array.Add(packet.DeepClone());
        }
        byte[] bytes = Encoding.UTF8.GetBytes(array.ToJsonString());
        await socket.SendAsync(bytes, WebSocketMessageType.Text, true, CancellationToken.None);
    }

    private static async Task<string?> ReceiveTextMessageAsync(ClientWebSocket socket, CancellationToken stop = default)
    {
        using MemoryStream stream = new();
        byte[] buffer = new byte[8192];

        while (true)
        {
            WebSocketReceiveResult result = await socket.ReceiveAsync(buffer, stop);

            if (result.MessageType == WebSocketMessageType.Close)
            {
                return null;
            }
            if (result.MessageType != WebSocketMessageType.Text)
            {
                continue;
            }

            stream.Write(buffer, 0, result.Count);
            if (stream.Length > MaxWebSocketMessageBytes)
            {
                throw new InvalidDataException($"Server WebSocket frame exceeded {MaxWebSocketMessageBytes} bytes.");
            }
            if (result.EndOfMessage)
            {
                return Encoding.UTF8.GetString(stream.ToArray());
            }
        }
    }

    private static IEnumerable<JsonObject> ParsePacketArray(string message)
    {
        JsonNode? root = JsonNode.Parse(message);
        if (root is not JsonArray packets)
        {
            throw new InvalidOperationException("server message was not a packet array");
        }
        foreach (JsonNode? packet in packets)
        {
            yield return AsObject(packet, "server packet");
        }
    }

    private static string GetOrCreateClientUuid(BridgeArgs args)
    {
        if (!string.IsNullOrWhiteSpace(args.ClientUuid))
        {
            return args.ClientUuid;
        }

        string path = Path.Combine(args.ArchipelagoDir, "BridgeClientId.txt");
        if (File.Exists(path))
        {
            string existing = File.ReadAllText(path).Trim();
            if (!string.IsNullOrWhiteSpace(existing))
            {
                return existing;
            }
        }

        string created = Guid.NewGuid().ToString("N");
        Directory.CreateDirectory(args.ArchipelagoDir);
        File.WriteAllText(path, created + Environment.NewLine);
        return created;
    }

    private sealed class NetworkBridgeState
    {
        private readonly List<NetworkItemRecord> _receivedItems = [];
        private bool _receivedItemsPacketSeen;

        public NetworkBridgeState(BridgeArgs args)
        {
            SlotName = args.SlotName ?? "";
        }

        public string SlotName { get; }
        public bool DataPackageRequested { get; set; }
        public bool ConnectSent { get; set; }
        public bool Authenticated { get; set; }
        public DateTime? AuthenticatedAtUtc { get; set; }
        public bool GoalSent { get; set; }
        public bool ReceivedItemsSynced { get; set; }
        public bool EmptyReceiptSyncPending { get; set; }
        public int Team { get; set; }
        public int Slot { get; set; }
        public JsonObject? SlotData { get; set; }
        public Dictionary<long, string> ItemNameById { get; } = new();
        public HashSet<int> ServerKnownLocationIds { get; } = new();
        public HashSet<int> ServerCheckedLocationIds { get; } = new();
        public HashSet<int> ServerAcknowledgedLocationIds { get; } = new();
        public HashSet<int> SubmittedLocationIds { get; } = new();
        public Dictionary<int, ApHintInfo> HintsByLocationId { get; } = new();
        public Dictionary<int, string> PlayerNameBySlot { get; } = new();
        public Dictionary<string, Dictionary<long, string>> ItemNamesByGame { get; } = new(StringComparer.Ordinal);
        public Dictionary<int, string> GameBySlot { get; } = new();
        public int HintCostPercent { get; set; }
        public int HintPoints { get; set; }
        public bool InitialReadyLogged { get; set; }
        public bool InitialReadyEventLogged { get; set; }
        public DateTime NextFullPollUtc { get; set; } = DateTime.MinValue;
        public DateTime LastLogicMapRequestWriteUtc { get; set; } = DateTime.MinValue;
        public HashSet<int> LastLocalCompletedLocations { get; set; } = [];
        public string HintsStorageKey => $"_read_hints_{Team}_{Slot}";

        public void ResetTransientConnectionState()
        {
            DataPackageRequested = false;
            ConnectSent = false;
            Authenticated = false;
            AuthenticatedAtUtc = null;
            ReceivedItemsSynced = false;
            EmptyReceiptSyncPending = false;
            _receivedItemsPacketSeen = false;
            SubmittedLocationIds.Clear();
        }

        public int ComputeHintCost()
        {
            if (HintCostPercent <= 0) return 0;
            int totalLocs = ServerKnownLocationIds.Count;
            if (totalLocs <= 0) return 0;
            return Math.Max(1, (totalLocs * HintCostPercent) / 100);
        }

        public Dictionary<string, int> GetReceivedItemCounts() => CountReceivedItemNames();

        public void ApplyRoomInfo(JsonObject packet)
        {
            if (packet["hint_cost"] is JsonValue hv && hv.TryGetValue<int>(out int pct))
                HintCostPercent = Math.Max(0, pct);
        }

        public void ApplyConnectedHintsMeta(JsonObject packet)
        {
            if (packet["hint_points"] is JsonValue hp && hp.TryGetValue<int>(out int pts))
                HintPoints = Math.Max(0, pts);
            PlayerNameBySlot.Clear();
            if (packet["players"] is JsonArray players)
            {
                foreach (JsonNode? pn in players)
                {
                    if (pn is not JsonObject po) continue;
                    int team = GetInt(po, "team", Team);
                    if (team != Team) continue;
                    int slot = GetInt(po, "slot", -1);
                    string alias = GetString(po, "alias", GetString(po, "name", $"Player {slot}"));
                    if (slot > 0) PlayerNameBySlot[slot] = alias;
                }
            }
            GameBySlot.Clear();
            if (packet["slot_info"] is JsonObject slotInfo)
            {
                foreach ((string k, JsonNode? sn) in slotInfo)
                {
                    if (int.TryParse(k, out int sid) && sn is JsonObject so)
                        GameBySlot[sid] = GetString(so, "game", "");
                }
            }
        }

        public void ApplyHintsFromRetrieved(JsonObject packet)
        {
            if (packet["keys"] is JsonObject keys && keys[HintsStorageKey] is JsonArray arr)
                ParseHintsArray(arr);
        }

        public void ApplyHintsFromSetReply(JsonObject packet)
        {
            if (GetString(packet, "key", "") == HintsStorageKey && packet["value"] is JsonArray arr)
                ParseHintsArray(arr);
        }

        private void ParseHintsArray(JsonArray arr)
        {
            HintsByLocationId.Clear();
            foreach (JsonNode? hn in arr)
            {
                if (hn is not JsonObject ho) continue;
                int finding = GetInt(ho, "finding_player", -1);
                if (finding != Slot) continue;
                int receiving = GetInt(ho, "receiving_player", -1);
                if (!TryGetLong(ho["location"], out long locLong) || locLong <= 0 || locLong > int.MaxValue) continue;
                int locId = (int)locLong;
                TryGetLong(ho["item"], out long itemId);
                int flags = GetInt(ho, "item_flags", 0);
                bool found = ho["found"]?.GetValue<bool>() == true;

                string recvName = PlayerNameBySlot.GetValueOrDefault(receiving, receiving == Slot ? SlotName : $"Slot {receiving}");
                string itemName = $"Item #{itemId}";
                if (receiving == Slot && ItemNameById.TryGetValue(itemId, out string? ownName))
                    itemName = ownName;
                else if (GameBySlot.TryGetValue(receiving, out string? rGame)
                    && ItemNamesByGame.TryGetValue(rGame, out var rMap)
                    && rMap.TryGetValue(itemId, out string? otherName))
                    itemName = otherName;
                else if (ItemNameById.TryGetValue(itemId, out string? fallbackName) && receiving == Slot)
                    itemName = fallbackName;

                HintsByLocationId[locId] = new ApHintInfo(locId, itemName, recvName, flags, found);
            }
        }

        public void LoadDataPackage(JsonObject packet)
        {
            JsonObject data = RequiredObject(packet, "data", "DataPackage");
            JsonObject games = RequiredObject(data, "games", "DataPackage.data");
            foreach ((string gameKey, JsonNode? gNode) in games)
            {
                if (gNode is not JsonObject gObj || gObj["item_name_to_id"] is not JsonObject gItems)
                    continue;
                Dictionary<long, string> map = new();
                foreach ((string iName, JsonNode? iVal) in gItems)
                    if (TryGetLong(iVal, out long iid)) map[iid] = iName;
                ItemNamesByGame[gameKey] = map;
            }
            if (games[GameName] is not JsonObject game)
            {
                throw new InvalidDataException($"DataPackage missing required game entry: {GameName}");
            }
            JsonObject itemNameToId = RequiredObject(game, "item_name_to_id", GameName);
            ItemNameById.Clear();
            foreach ((string itemName, JsonNode? value) in itemNameToId)
            {
                if (TryGetLong(value, out long itemId))
                {
                    ItemNameById[itemId] = itemName;
                }
            }
            if (ItemNameById.Count == 0)
            {
                throw new InvalidDataException($"DataPackage item_name_to_id for {GameName} is empty.");
            }
        }

        public void SetServerLocationState(JsonObject packet)
        {
            ServerCheckedLocationIds.Clear();
            ServerAcknowledgedLocationIds.Clear();
            ServerKnownLocationIds.Clear();
            foreach (int locationId in ToIntSet(packet["checked_locations"]))
            {
                ServerCheckedLocationIds.Add(locationId);
                ServerAcknowledgedLocationIds.Add(locationId);
                ServerKnownLocationIds.Add(locationId);
            }
            foreach (int locationId in ToIntSet(packet["missing_locations"]))
            {
                ServerKnownLocationIds.Add(locationId);
            }
        }

        public void ApplyRoomUpdate(JsonObject packet)
        {
            if (packet["hint_points"] is JsonValue hp && hp.TryGetValue<int>(out int pts))
                HintPoints = Math.Max(0, pts);
            if (packet["hint_cost"] is JsonValue hc && hc.TryGetValue<int>(out int pct))
                HintCostPercent = Math.Max(0, pct);
            foreach (int locationId in ToIntSet(packet["checked_locations"]))
            {
                ServerCheckedLocationIds.Add(locationId);
                ServerAcknowledgedLocationIds.Add(locationId);
            }
        }

        public void ApplyReceiptSyncBarrier(JsonObject packet)
        {
            if (!EmptyReceiptSyncPending || packet["keys"] is not JsonObject keys
                || !keys.ContainsKey(ReceiptSyncBarrierKey))
            {
                return;
            }
            EmptyReceiptSyncPending = false;
            if (!_receivedItemsPacketSeen)
            {
                ReceivedItemsSynced = true;
            }
        }

        public bool ApplyReceivedItemsPacket(JsonObject packet)
        {
            _receivedItemsPacketSeen = true;
            int startIndex = GetInt(packet, "index", -1);
            if (startIndex < 0 || (startIndex != 0 && (!ReceivedItemsSynced || startIndex != _receivedItems.Count)))
            {
                ReceivedItemsSynced = false;
                return false;
            }

            JsonArray items = packet["items"] as JsonArray
                ?? throw new InvalidDataException("ReceivedItems.items must be an array.");
            List<NetworkItemRecord> parsedItems = [];
            for (int offset = 0; offset < items.Count; offset++)
            {
                (JsonNode? item, JsonNode? location, JsonNode? sourcePlayer, JsonNode? itemFlags) = items[offset] switch
                {
                    JsonArray array when array.Count >= 4 => (array[0], array[1], array[2], array[3]),
                    JsonObject obj => (obj["item"], obj["location"], obj["player"], obj["flags"]),
                    _ => throw new InvalidDataException("Malformed ReceivedItems entry; receipt history was not changed."),
                };
                if (!TryGetLong(item, out long itemId)
                    || !TryGetLong(location, out long locationId)
                    || !TryGetLong(sourcePlayer, out long player)
                    || !TryGetLong(itemFlags, out long flags))
                {
                    throw new InvalidDataException("Malformed ReceivedItems fields; receipt history was not changed.");
                }
                parsedItems.Add(new NetworkItemRecord(
                    startIndex + offset,
                    itemId,
                    locationId,
                    player,
                    flags
                ));
            }
            if (startIndex == 0)
            {
                if (_receivedItems.Count > 0)
                {
                    if (parsedItems.Count < _receivedItems.Count)
                        throw new InvalidDataException($"ReceivedItems(index=0) shrank history from {_receivedItems.Count} to {parsedItems.Count}; existing receipts retained.");
                    for (int i = 0; i < _receivedItems.Count; i++)
                    {
                        var prev = _receivedItems[i];
                        var next = parsedItems[i];
                        if (prev.Sequence != next.Sequence || prev.ItemId != next.ItemId
                            || prev.SourceLocationId != next.SourceLocationId || prev.SourcePlayer != next.SourcePlayer)
                            throw new InvalidDataException($"ReceivedItems(index=0) altered previously received item at sequence {i}; existing receipts retained.");
                    }
                }
                _receivedItems.Clear();
            }
            _receivedItems.AddRange(parsedItems);
            ReceivedItemsSynced = true;
            return true;
        }

        public bool ApplyToSession(JsonObject session, HashSet<int> selectedLocationIds, Dictionary<int, string> locationIdToRuntimeKey)
        {
            if(SupplyPolicyId(session)!=SupplyPolicyId(SlotData!))throw new InvalidDataException("Supply session policy mismatch");
            if (ExpandedPolicyId(session) != ExpandedPolicyId(SlotData!)) throw new InvalidDataException("Expanded rewards session policy mismatch");
            if (FillerPolicyId(session) != FillerPolicyId(SlotData!)) throw new InvalidDataException("Filler session policy mismatch");
            ValidateSupplyReceipts(CloneArray(session["receivedItems"]),SlotData!);
            ValidateExpandedReceipts(CloneArray(session["receivedItems"]), SlotData!);
            ValidateFillerReceipts(CloneArray(session["receivedItems"]), SlotData!);
            bool optionalMode = PromotionMode(SlotData!) == "shuffled_optional";
            bool strictHistory = MissionEntryPolicy(SlotData!) is not null || optionalMode || ReinforcementPolicyId(SlotData!).Length>0 || UnitPolicyId(SlotData!).Length>0 || WorkPolicyId(SlotData!).Length>0 || SupportPolicyId(SlotData!).Length>0 || SupplyPolicyId(SlotData!).Length>0 || ExpandedPolicyId(SlotData!).Length > 0 || FillerPolicyId(SlotData!).Length > 0;
            strictHistory |= _receivedItems.Any(item => item.ItemId is 270100407 or 270100408 or >= 270100409 and <= 270100413 || ItemNameById.TryGetValue(item.ItemId,out var name) && (SupplyNames.Contains(name) || ExpandedNames.Contains(name) || FillerNames.Contains(name)));
            if (ReceivedItemsSynced)
            {
                var unknownItem = _receivedItems.FirstOrDefault(item => !ItemNameById.ContainsKey(item.ItemId));
                if (unknownItem is not null)
                    throw new InvalidDataException($"Received unknown AP item ID {unknownItem.ItemId} missing from DataPackage for {GameName}.");
            }
            bool optionalHistoryReady = ReceivedItemsSynced && _receivedItems.All(item => ItemNameById.ContainsKey(item.ItemId));
            // Reject a bad optional history before changing any caller-owned session fields.
            JsonArray? optionalRuntimeItems = strictHistory && optionalHistoryReady ? BuildRuntimeReceivedItems() : null;
            bool changed = ApplySeedStarters(session, SlotData!);

            changed |= SetString(session, "seedId", GetString(SlotData!, "seedId", "unknown-seed"));
            changed |= SetString(session, "slotName", GetString(SlotData!, "slotName", SlotName));
            changed |= SetString(session, "sessionNonce", GetString(SlotData!, "sessionNonce", ""));

            SortedSet<int> completedLocations = ToIntSet(session["completedLocations"]);
            SortedSet<string> completedChecks = ToStringSet(session["completedChecks"]);
            int beforeLocationCount = completedLocations.Count;
            int beforeCheckCount = completedChecks.Count;
            foreach (int locationId in ServerCheckedLocationIds)
            {
                if (!selectedLocationIds.Contains(locationId))
                {
                    continue;
                }
                completedLocations.Add(locationId);
                if (locationIdToRuntimeKey.TryGetValue(locationId, out string? runtimeKey))
                {
                    completedChecks.Add(runtimeKey);
                }
            }
            if (completedLocations.Count != beforeLocationCount)
            {
                session["completedLocations"] = ToJsonArray(completedLocations);
                changed = true;
            }
            if (completedChecks.Count != beforeCheckCount)
            {
                session["completedChecks"] = ToJsonArray(completedChecks);
                changed = true;
            }

            // Reconnect/gap recovery must not erase grants before the server's full history arrives.
            if (!ReceivedItemsSynced || strictHistory && !optionalHistoryReady)
            {
                return changed;
            }
            JsonArray runtimeItems = optionalRuntimeItems ?? BuildRuntimeReceivedItems();
            if ((session["receivedItems"]?.ToJsonString() ?? "") != runtimeItems.ToJsonString())
            {
                session["receivedItems"] = runtimeItems;
                changed = true;
            }

            // Item ownership is not a mission win. Keep this separate from the
            // native unlock receipt stream until its medal consumer is connected.
            if (_receivedItems.All(item => ItemNameById.ContainsKey(item.ItemId)))
            {
                SortedSet<string> medals = new(StringComparer.Ordinal);
                foreach (NetworkItemRecord item in _receivedItems)
                    if (VictoryMedalMapByItemName.TryGetValue(ItemNameById[item.ItemId], out string? mapKey))
                        medals.Add(mapKey);
                JsonArray ownedMedals = ToJsonArray(medals);
                if ((session["receivedVictoryMedals"]?.ToJsonString() ?? "") != ownedMedals.ToJsonString())
                {
                    session["receivedVictoryMedals"] = ownedMedals;
                    changed = true;
                }
            }

            if(MissionEntryPolicy(SlotData!) is not null)changed |= ApplyEntryOwnership(session,SlotData!);
            JsonObject options = BuildSessionOptionsFromItems();
            if ((session["sessionOptions"]?.ToJsonString() ?? "") != options.ToJsonString())
            {
                session["sessionOptions"] = options;
                changed = true;
            }

            return changed;
        }

        public JsonObject? BuildRewardHistory()
        {
            if (!ReceivedItemsSynced || SlotData is null
                || _receivedItems.Any(item => !ItemNameById.ContainsKey(item.ItemId))) return null;
            return new JsonObject
            {
                ["schemaVersion"] = 1, ["kind"] = "generalsap_received_item_history",
                ["seedId"] = SlotData["seedId"]?.DeepClone(),
                ["slotName"] = SlotData["slotName"]?.DeepClone(),
                ["sessionNonce"] = SlotData["sessionNonce"]?.DeepClone(),
                ["meaning"] = "Items received from AP. Building and general requirements still apply; this is not proof of in-game application.",
                ["items"] = new JsonArray(_receivedItems.Select(item => (JsonNode)new JsonObject
                {
                    ["sequence"] = item.Sequence, ["itemName"] = ItemNameById[item.ItemId],
                    ["apItemId"] = item.ItemId, ["sourceLocationId"] = item.SourceLocationId,
                    ["sourcePlayer"] = item.SourcePlayer,
                }).ToArray()),
            };
        }

        private JsonArray BuildRuntimeReceivedItems()
        {
            JsonArray result = new();
            Dictionary<int, int> optionalCounts = new();
            Dictionary<int,int> researchCounts=new();
            Dictionary<int,int> reinforcementCounts=new();
            foreach (NetworkItemRecord item in _receivedItems)
            {
                if (!ItemNameById.TryGetValue(item.ItemId, out string? itemName))
                {
                    continue;
                }
                var entry=EntryItem(SlotData!,item.ItemId,itemName);
                if(entry is not null){result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]=entry.Value.Kind,["groupId"]=entry.Value.Key,["apItemId"]=item.ItemId,["itemName"]=itemName});continue;}
                var exactUnit=IndividualCatalog.Entries.SingleOrDefault(r=>r.ItemId==item.ItemId);
                var reinforcement=ReinforcementCatalog.Entries.SingleOrDefault(r=>r.ItemId==item.ItemId);
                if(reinforcement is not null){
                    if(reinforcement.Name!=itemName||ReinforcementLimit(SlotData!,reinforcement.Key)==0)
                        throw new InvalidDataException("Reinforcement not offered by this seed");
                    int n=reinforcementCounts.GetValueOrDefault(reinforcement.ItemId)+1;reinforcementCounts[reinforcement.ItemId]=n;
                    if(n<=ReinforcementLimit(SlotData!,reinforcement.Key))result.Add(new JsonObject{
                        ["sequence"]=item.Sequence,["kind"]="grant_reinforcement",["groupId"]=reinforcement.Key,
                        ["apItemId"]=item.ItemId,["itemName"]=itemName,["sourceLocationId"]=item.SourceLocationId,
                        ["sourcePlayer"]=item.SourcePlayer,["flags"]=item.Flags});
                    continue;
                }
                var category=RosterCatalog.Categories.SingleOrDefault(r=>r.ItemId==item.ItemId);
                if(category is not null){
                    if(category.Name!=itemName||!UnitReceiptValid(SlotData!,category.Key,category.ItemId))throw new InvalidDataException("Category item outside policy/general");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="unlock_unit",["groupId"]=category.Key,["apItemId"]=item.ItemId,["itemName"]=itemName});continue;
                }
                if(RosterScope(SlotData!) is not null&&RosterCatalog.ResearchItems.Any(r=>r.ItemId==item.ItemId)){
                    var research=ScopedResearch(SlotData!,itemName,(int)item.ItemId)!;
                    int count=researchCounts.GetValueOrDefault(research.ItemId)+1;researchCounts[research.ItemId]=count;
                    if(count<=research.Copies)result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="grant_upgrade",["groupId"]=research.Key+".level"+count,["apItemId"]=item.ItemId,["itemName"]=itemName});continue;
                }
                if(RosterScope(SlotData!) is null&&RosterCatalog.ResearchItems.Any(r=>r.ItemId==item.ItemId)&&!FreeUpgradeByItemName.ContainsKey(itemName))
                    throw new InvalidDataException("New research item without an admitted roster policy");
                var sharedUnit=SharedCatalog.Entries.SingleOrDefault(r=>r.ItemId==item.ItemId);
                if(sharedUnit is not null || itemName.StartsWith("Shared Unit: ",StringComparison.Ordinal)) {
                    if(sharedUnit is null || sharedUnit.Name!=itemName || !UnitReceiptValid(SlotData!,sharedUnit.Key,sharedUnit.ItemId))
                        throw new InvalidDataException("Shared unit has wrong item name, policy or general");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="unlock_unit",["groupId"]=sharedUnit.Key,["apItemId"]=item.ItemId,["itemName"]=itemName});continue;
                }
                int expandedIndex = item.ItemId is >= 270100409 and <= 270100411 ? (int)(item.ItemId - 270100409) : Array.IndexOf(ExpandedNames, itemName);
                if (expandedIndex >= 0)
                {
                    if (item.ItemId != 270100409 + expandedIndex || itemName != ExpandedNames[expandedIndex] || !ExpandedEnabled(SlotData!, expandedIndex))
                        throw new InvalidDataException("Expanded reward item has wrong identity or disabled policy");
                    result.Add(new JsonObject
                    {
                        ["sequence"] = item.Sequence,
                        ["kind"] = "grant_expanded",
                        ["groupId"] = ExpandedKeys[expandedIndex],
                        ["apItemId"] = item.ItemId,
                        ["itemName"] = itemName,
                        ["sourceLocationId"] = item.SourceLocationId,
                        ["sourcePlayer"] = item.SourcePlayer,
                        ["flags"] = item.Flags,
                    });
                    continue;
                }
                int fillerIndex = item.ItemId is 270100412 or 270100413 ? (int)(item.ItemId - 270100412) : Array.IndexOf(FillerNames, itemName);
                if (fillerIndex >= 0)
                {
                    if (item.ItemId != 270100412 + fillerIndex || itemName != FillerNames[fillerIndex] || !FillerEnabled(SlotData!))
                        throw new InvalidDataException("Filler item has wrong identity or missing policy");
                    result.Add(new JsonObject
                    {
                        ["sequence"] = item.Sequence,
                        ["kind"] = "grant_filler",
                        ["groupId"] = FillerKeys[fillerIndex],
                        ["apItemId"] = item.ItemId,
                        ["itemName"] = itemName,
                        ["sourceLocationId"] = item.SourceLocationId,
                        ["sourcePlayer"] = item.SourcePlayer,
                        ["flags"] = item.Flags,
                    });
                    continue;
                }
                int supplyIndex=item.ItemId is 270100407 or 270100408 ? (int)(item.ItemId-270100407) : Array.IndexOf(SupplyNames,itemName);
                if(supplyIndex>=0){
                    if(item.ItemId!=270100407+supplyIndex || itemName!=SupplyNames[supplyIndex] || !SupplyFamilyEnabled(SlotData!,supplyIndex))
                        throw new InvalidDataException("Supply item has wrong identity or missing policy");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="grant_supply",["groupId"]=SupplyKeys[supplyIndex],["apItemId"]=item.ItemId,["itemName"]=itemName});continue;
                }
                int trapIndex=item.ItemId>=270100405&&item.ItemId<=270100406?(int)(item.ItemId-270100405):Array.IndexOf(TrapNames,itemName);
                if(trapIndex>=0){
                    if(item.ItemId!=270100405+trapIndex||itemName!=TrapNames[trapIndex]||!TrapEnabled(SlotData!,trapIndex))
                        throw new InvalidDataException("Trap item has wrong identity or disabled policy");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="queue_trap",["groupId"]=TrapKeys[trapIndex],["apItemId"]=item.ItemId});continue;
                }
                int supportIndex=item.ItemId>=270100401&&item.ItemId<=270100404?(int)(item.ItemId-270100401):Array.IndexOf(SupportNames,itemName);
                if(supportIndex>=0){
                    if(item.ItemId!=270100401+supportIndex||itemName!=SupportNames[supportIndex]||!SupportEnabled(SlotData!,supportIndex))
                        throw new InvalidDataException("Discount/capture item has wrong identity or disabled policy");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="grant_support",["groupId"]=SupportKeys[supportIndex],["apItemId"]=item.ItemId,["itemName"]=itemName});continue;
                }
                if(WorkPolicyId(SlotData!).Length>0 && (item.ItemId is 270100007 or 270100400 || itemName=="Building Repairs" || itemName=="Progressive Production")){
                    string key=item.ItemId==270100007?"production":"repairs";
                    if(item.ItemId!=(key=="production"?270100007:270100400)
                        || itemName!=(key=="production"?"Progressive Production":"Building Repairs") || !WorkFamilyEnabled(SlotData!,key))
                        throw new InvalidDataException("Work item has wrong identity or disabled family");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="grant_work",["groupId"]=key,["apItemId"]=item.ItemId,["itemName"]=itemName});
                    continue;
                }
                if(itemName=="Building Repairs" || item.ItemId==270100400)throw new InvalidDataException("Repairs item without work policy");
                if(exactUnit is not null || itemName.StartsWith("Unit: ",StringComparison.Ordinal)) {
                    if(exactUnit is null || exactUnit.Name!=itemName || !UnitReceiptValid(SlotData!,exactUnit.Key,exactUnit.ItemId))
                        throw new InvalidDataException("Individual unit has wrong item name, policy or general");
                    result.Add(new JsonObject{["sequence"]=item.Sequence,["kind"]="unlock_unit",
                        ["groupId"]=exactUnit.Key,["apItemId"]=item.ItemId,["itemName"]=itemName});
                    continue;
                }
                if (item.ItemId == 270100006 || itemName == "Progressive Starting Money")
                {
                    if (item.ItemId != 270100006 || itemName != "Progressive Starting Money")
                        throw new InvalidDataException("Wrong Starting Money item ID or name");
                    if (MoneyPolicyId(SlotData!).Length > 0)
                    {
                        if (!MoneyRewardsEnabled(SlotData!)) throw new InvalidDataException("Starting Money rewards disabled for seed");
                        result.Add(new JsonObject { ["sequence"] = item.Sequence, ["kind"] = "grant_money",
                            ["groupId"] = "starting_money", ["apItemId"] = item.ItemId, ["itemName"] = itemName });
                    }
                    continue;
                }
                if (item.ItemId == 270100007 || itemName == "Progressive Production")
                {
                    if (item.ItemId != 270100007 || itemName != "Progressive Production")
                        throw new InvalidDataException("Wrong Progressive Production item ID or name");
                    continue; // Legacy mode handled via BuildSessionOptionsFromItems.
                }
                if (item.ItemId == 270100008 || itemName == "Supply Cache")
                {
                    if (item.ItemId != 270100008 || itemName != "Supply Cache")
                        throw new InvalidDataException("Wrong Supply Cache item ID or name");
                    bool permanentSeed = MoneyPolicyId(SlotData!).Length > 0 || SupplyPolicyId(SlotData!).Length > 0
                        || WorkPolicyId(SlotData!).Length > 0 || SupportPolicyId(SlotData!).Length > 0
                        || TrapPolicyId(SlotData!).Length > 0 || RosterScope(SlotData!) is not null
                        || ExpandedPolicyId(SlotData!).Length > 0 || FillerPolicyId(SlotData!).Length > 0;
                    if (permanentSeed)
                        throw new InvalidDataException("Retired Supply Cache cannot be delivered on a permanent-reward seed");
                    continue;
                }
                if (VictoryMedalMapByItemName.ContainsKey(itemName) || VictoryMedalItemIdByName.Values.Contains(item.ItemId))
                {
                    if (!VictoryMedalItemIdByName.TryGetValue(itemName, out long medalId) || medalId != item.ItemId)
                        throw new InvalidDataException("Victory Medal item ID or name mismatch");
                    continue; // Tracked in receivedVictoryMedals.
                }
                if (!RuntimeGroupByItemName.TryGetValue(itemName, out string? groupId))
                {
                    if (PromotionMode(SlotData!) == "shuffled_optional"
                        && OptionalPromotionByItemName.TryGetValue(itemName, out var optional))
                    {
                        if (item.ItemId != optional.ItemId || ReadSeedStarters(SlotData!) is not { } selected
                            || !selected.Contains(optional.General))
                            throw new InvalidDataException("Optional promotion has wrong item identity or general");
                        int count = optionalCounts.GetValueOrDefault(optional.ItemId) + 1;
                        optionalCounts[optional.ItemId] = count;
                        if (count > optional.Keys.Length) continue;
                        result.Add(new JsonObject
                        {
                            ["sequence"] = item.Sequence, ["kind"] = "grant_promotion", ["groupId"] = optional.Keys[count - 1],
                            ["itemName"] = itemName, ["apItemId"] = item.ItemId,
                            ["sourceLocationId"] = item.SourceLocationId, ["sourcePlayer"] = item.SourcePlayer, ["flags"] = item.Flags,
                        });
                    }
                    else if (FreeUpgradeByItemName.TryGetValue(itemName, out var freeUpgrade))
                    {
                        if (UpgradeCatalog(SlotData!) < freeUpgrade.CatalogVersion || item.ItemId != freeUpgrade.ItemId
                            || ReadSeedStarters(SlotData!) is not { } selected || !selected.Intersect(freeUpgrade.Generals).Any())
                            throw new InvalidDataException("Free upgrade item does not match selected seed/general");
                        result.Add(new JsonObject
                        {
                            ["sequence"] = item.Sequence, ["kind"] = "grant_upgrade", ["groupId"] = freeUpgrade.Key,
                            ["itemName"] = itemName, ["apItemId"] = item.ItemId,
                            ["sourceLocationId"] = item.SourceLocationId, ["sourcePlayer"] = item.SourcePlayer, ["flags"] = item.Flags,
                        });
                    }
                    else if (PromotionByItemName.TryGetValue(itemName, out var promotion))
                    {
                        if (PromotionMode(SlotData!) != "shuffled" || item.ItemId != promotion.ItemId
                            || ReadSeedStarters(SlotData!) is not { } starters || !starters.Contains(promotion.General))
                            throw new InvalidDataException("Promotion item does not match the selected seed policy/general");
                        result.Add(new JsonObject
                        {
                            ["sequence"] = item.Sequence,
                            ["kind"] = "grant_promotion",
                            ["groupId"] = promotion.Key,
                            ["itemName"] = itemName,
                            ["apItemId"] = item.ItemId,
                            ["sourceLocationId"] = item.SourceLocationId,
                            ["sourcePlayer"] = item.SourcePlayer,
                            ["flags"] = item.Flags,
                        });
                    }
                    else if (OptionalPromotionByItemName.ContainsKey(itemName))
                        throw new InvalidDataException("Optional power item arrived in a different promotion mode");
                    else
                        throw new InvalidDataException($"Unrecognized AP item '{itemName}' (id={item.ItemId}) cannot be delivered");
                    continue;
                }
                if (!RuntimeGroupItemIdByName.TryGetValue(itemName, out long expectedGroupItemId) || item.ItemId != expectedGroupItemId)
                {
                    throw new InvalidDataException($"Runtime group item '{itemName}' has wrong AP item ID {item.ItemId}");
                }
                result.Add(new JsonObject
                {
                    ["sequence"] = item.Sequence,
                    ["kind"] = "unlock_group",
                    ["groupId"] = groupId,
                    ["itemName"] = itemName,
                    ["apItemId"] = item.ItemId,
                    ["sourceLocationId"] = item.SourceLocationId,
                    ["sourcePlayer"] = item.SourcePlayer,
                    ["flags"] = item.Flags,
                });
            }
            return result;
        }

        private JsonObject BuildSessionOptionsFromItems()
        {
            Dictionary<string, int> counts = CountReceivedItemNames();
            int startingMoneyItems = counts.GetValueOrDefault("Progressive Starting Money");
            int productionItems = counts.GetValueOrDefault("Progressive Production");
            JsonObject economyEffects = SlotData?["economyItemEffects"] as JsonObject ?? new JsonObject();
            int startingMoneyPerItem = GetEconomyItemInt(economyEffects, "Progressive Starting Money", "amountPerItem", FallbackStartingMoneyPerItem);
            double productionStep = GetEconomyItemDouble(economyEffects, "Progressive Production", "multiplierStep", FallbackProductionMultiplierStep);
            double productionCap = GetEconomyItemDouble(economyEffects, "Progressive Production", "maxMultiplier", FallbackProductionMultiplierCap);
            return new JsonObject
            {
                ["startingCashBonus"] = MoneyPolicyId(SlotData!).Length > 0 ? 0 : startingMoneyItems * startingMoneyPerItem,
                ["productionMultiplier"] = WorkPolicyId(SlotData!).Length>0?1.0:Math.Min(productionCap, 1.0 + productionItems * productionStep),
                ["disableZoomLimit"] = false,
                ["starterGenerals"] = MissionEntryPolicy(SlotData!) is {} entryPolicy ? ToJsonArray(EntryStartingStarters(entryPolicy).Generals) : ReadSeedStarters(SlotData!) is { } starters ? ToJsonArray(starters) : new JsonArray(),
            };
        }

        private static int GetEconomyItemInt(JsonObject effects, string itemName, string field, int fallback)
        {
            if (effects[itemName] is JsonObject itemEffect)
            {
                return GetInt(itemEffect, field, fallback);
            }
            return fallback;
        }

        private static double GetEconomyItemDouble(JsonObject effects, string itemName, string field, double fallback)
        {
            if (effects[itemName] is JsonObject itemEffect)
            {
                return GetDouble(itemEffect, field, fallback);
            }
            return fallback;
        }

        private Dictionary<string, int> CountReceivedItemNames()
        {
            Dictionary<string, int> counts = new(StringComparer.Ordinal);
            foreach (NetworkItemRecord item in _receivedItems)
            {
                if (!ItemNameById.TryGetValue(item.ItemId, out string? itemName))
                {
                    continue;
                }
                counts[itemName] = counts.GetValueOrDefault(itemName) + 1;
            }
            return counts;
        }

        private static bool SetString(JsonObject obj, string key, string value)
        {
            if (GetString(obj, key, "") == value)
            {
                return false;
            }
            obj[key] = value;
            return true;
        }
    }

    private sealed record NetworkItemRecord(int Sequence, long ItemId, long SourceLocationId, long SourcePlayer, long Flags);

    private static bool TryGetLong(JsonNode? node, out long value)
    {
        value = 0;
        if (node is null)
        {
            return false;
        }
        if (node is JsonValue jsonValue && jsonValue.GetValueKind() == JsonValueKind.Number && jsonValue.TryGetValue(out long number))
        {
            value = number;
            return true;
        }
        return long.TryParse(node.ToString(), out value);
    }
}
