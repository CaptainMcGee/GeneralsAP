using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    // Read-only UI telemetry, never a receipt, command, credential store or proof
    // of gameplay. Only actual server packets may populate acknowledged locations.
    private static JsonObject BuildBridgeStatus(JsonObject? slotData, string phase,
        bool transportOpen, bool authenticated, bool historySynced,
        IEnumerable<int> acknowledged, long now)
    {
        if (!new[] { "connecting", "syncing", "connected", "reconnecting", "disconnected", "error" }.Contains(phase))
            throw new ArgumentException("Unknown bridge status");
        if (phase == "error")
            transportOpen = false;
        if (phase == "connected" && (!transportOpen || !authenticated || !historySynced || slotData is null))
            phase = transportOpen ? "syncing" : "disconnected";
        HashSet<int> selected = [];
        if (slotData is not null)
        {
            try { selected = new(BuildRuntimeKeyMap(slotData).Values); }
            catch (Exception error) when (phase == "error" && error is InvalidDataException or InvalidOperationException or FormatException)
            {
                // Still publish error status even if incoming slot_data failed validation.
            }
        }
        return new JsonObject
        {
            ["schemaVersion"] = 1, ["kind"] = "generalsap_bridge_status",
            ["state"] = phase, ["updatedAtUnixSeconds"] = now,
            ["seedId"] = slotData is null ? "" : GetString(slotData, "seedId", ""),
            ["slotName"] = slotData is null ? "" : GetString(slotData, "slotName", ""),
            ["sessionNonce"] = slotData is null ? "" : GetString(slotData, "sessionNonce", ""),
            ["sourceHash"] = slotData is null ? "" : GetString(slotData, "sourceHash", ""),
            ["combatProfileHash"] = slotData is null ? "" : GetString(slotData, "combatProfileHash", ""),
            ["transportOpen"] = transportOpen, ["authenticated"] = authenticated,
            ["itemHistorySynced"] = historySynced,
            ["acknowledgedLocations"] = ToJsonArray(authenticated
                ? acknowledged.Where(selected.Contains).Distinct().OrderBy(id => id) : []),
            ["errorCode"] = phase == "error" ? "connection_failed" : "",
        };
    }

    private static void PublishBridgeStatus(BridgeArgs args, NetworkBridgeState? state,
        string phase, bool transportOpen, JsonObject? fileSlot = null)
    {
        try
        {
            JsonObject status = BuildBridgeStatus(state?.SlotData ?? fileSlot, phase, transportOpen,
                state?.Authenticated ?? false, state?.ReceivedItemsSynced ?? false,
                state?.ServerAcknowledgedLocationIds ?? [], DateTimeOffset.UtcNow.ToUnixTimeSeconds());
            if (args.PrivateIdentity is { } identity)
            {
                status["schemaVersion"] = 2;
                status["bridgeInstanceId"] = identity.InstanceId;
            }
            AtomicWriteJson(Path.Combine(args.ArchipelagoDir, "Bridge-Status.json"), status);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException
            or System.Text.Json.JsonException or InvalidOperationException or ArgumentException)
        {
            // A failed status write must not damage progress or alter receipt handling.
            // The UI expires a stale heartbeat instead of assuming connectivity.
        }
    }
}
