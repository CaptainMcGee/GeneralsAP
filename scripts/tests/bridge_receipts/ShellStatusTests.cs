using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestShellStatusContracts(string fixture, string output)
    {
        int checks = 0;
        void Check(bool value, string why) { ++checks; if (!value) throw new Exception(why); }
        var slot = LoadObject(fixture, "synthetic slot");
        ValidateFoundrySlotData(slot);
        int[] ids = BuildRuntimeKeyMap(slot).Values.OrderBy(id => id).ToArray();
        Check(ids.Length > 3, "Need several genuine mapped checks");
        var state = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
        state.SetServerLocationState(new JsonObject
        {
            ["checked_locations"] = ToJsonArray(ids.Take(2)),
            ["missing_locations"] = ToJsonArray(ids.Skip(2)),
        });
        Check(state.ServerAcknowledgedLocationIds.SetEquals(ids.Take(2)), "Only Connected packet acknowledgments");
        state.SubmittedLocationIds.Add(ids[2]);
        state.ServerCheckedLocationIds.Add(ids[2]);
        Check(!state.ServerAcknowledgedLocationIds.Contains(ids[2]), "Submission is not acknowledgment");
        var online = BuildBridgeStatus(slot, "connected", true, true, true,
            state.ServerAcknowledgedLocationIds.Concat(new[] { -1, int.MaxValue }), 1000);
        Check(ToIntSet(online["acknowledgedLocations"]).SetEquals(ids.Take(2)), "Filter unselected IDs");
        Check(GetString(online, "state", "") == "connected", "Actual complete state may be online");
        Check(online.Count == 14 && !online.ContainsKey("password") && !online.ContainsKey("host"), "No credentials or address");
        foreach (var flags in new[] { (false, true, true), (true, false, true), (true, true, false) })
        {
            var notReady = BuildBridgeStatus(slot, "connected", flags.Item1, flags.Item2, flags.Item3, [], 1000);
            Check(GetString(notReady, "state", "") != "connected", "Socket/auth/history are independently required");
        }
        var unbound = BuildBridgeStatus(null, "connected", true, true, true, ids, 1000);
        Check(GetString(unbound, "state", "") != "connected", "Missing slot cannot be online");
        Check(ToIntSet(BuildBridgeStatus(slot, "connecting", false, false, false, ids, 1000)["acknowledgedLocations"]).Count == 0,
            "Unauthenticated state must not carry confirmed checks");
        state.ApplyRoomUpdate(new JsonObject { ["checked_locations"] = ToJsonArray(new[] { ids[2] }) });
        Check(state.ServerAcknowledgedLocationIds.Contains(ids[2]), "RoomUpdate confirms a submitted check");
        state.SetServerLocationState(new JsonObject { ["checked_locations"] = new JsonArray(), ["missing_locations"] = ToJsonArray(ids) });
        Check(state.ServerAcknowledgedLocationIds.Count == 0, "New server snapshot replaces previous acknowledgment cache");
        Directory.CreateDirectory(output);
        void Save(string name, JsonObject value) => AtomicWriteJson(Path.Combine(output, name+".json"), value);
        Save("connected", online);
        Save("optimistic", online); // ids[2] was submitted above but never included in this snapshot.
        Save("syncing", BuildBridgeStatus(slot, "syncing", true, true, false, ids.Take(2), 1000));
        Save("connecting", BuildBridgeStatus(null, "connecting", false, false, false, [], 1000));
        Save("reconnecting", BuildBridgeStatus(null, "reconnecting", false, false, false, [], 1000));
        Save("error", BuildBridgeStatus(slot, "error", false, true, true, ids.Take(2), 1000));
        Save("disconnected", BuildBridgeStatus(slot, "disconnected", false, true, true, ids.Take(2), 1000));
        var expired = online.DeepClone().AsObject(); expired["updatedAtUnixSeconds"] = 969; Save("expired", expired);
        var wrongSeed = online.DeepClone().AsObject(); wrongSeed["seedId"] = "different-seed"; Save("wrong-seed", wrongSeed);
        var wrongNonce = online.DeepClone().AsObject(); wrongNonce["sessionNonce"] = "old-session"; Save("wrong-nonce", wrongNonce);
        Save("unknown-ack", BuildBridgeStatus(slot, "connected", true, true, true, [], 1000));
        var invalidAck = online.DeepClone().AsObject(); invalidAck["acknowledgedLocations"] = new JsonArray(int.MaxValue); Save("invalid-ack", invalidAck);
        var fakeOnline = online.DeepClone().AsObject(); fakeOnline["itemHistorySynced"] = false; Save("fake-online", fakeOnline);
        Save("identity", new JsonObject
        {
            ["seedId"] = slot["seedId"]!.DeepClone(), ["slotName"] = slot["slotName"]!.DeepClone(),
            ["sessionNonce"] = slot["sessionNonce"]!.DeepClone(), ["sourceHash"] = slot["sourceHash"]!.DeepClone(),
            ["combatProfileHash"] = slot["combatProfileHash"]!.DeepClone(), ["selectedLocations"] = ToJsonArray(ids),
        });
        // Actual file publication, no bridge loop or socket. Every path is isolated.
        var args = BridgeArgs.Parse(["--archipelago-dir", output]);
        state.Authenticated = true; state.ReceivedItemsSynced = true;
        PublishBridgeStatus(args, state, "connected", true);
        Check(GetString(LoadObject(Path.Combine(output, "Bridge-Status.json"), "status"), "state", "") == "connected", "Real atomic status writer");
        Console.WriteLine($"PASS {checks} network-free bridge status assertions");
    }
}
