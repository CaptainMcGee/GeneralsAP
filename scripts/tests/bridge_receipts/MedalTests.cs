using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestMedalContracts()
    {
        int checks = 0;
        void Check(bool value, string message) { if (!value) throw new Exception(message); checks++; }
        JsonObject Packet(int index, params long[] ids) => new()
        {
            ["index"] = index,
            ["items"] = new JsonArray(ids.Select(id => (JsonNode)new JsonArray(id, 270000003, 1, 1)).ToArray()),
        };
        NetworkBridgeState State()
        {
            var state = new NetworkBridgeState(new BridgeArgs())
            {
                SlotData = new JsonObject { ["version"] = 2, ["seedId"] = "medal-fixture", ["slotName"] = "Tester", ["sessionNonce"] = "new" },
            };
            string[] names = { "Air Force General Medal", "Laser General Medal", "Superweapons General Medal", "Tank General Medal",
                               "Nuke General Medal", "Stealth General Medal", "Toxin General Medal" };
            for (int i = 0; i < names.Length; i++) state.ItemNameById[270100100L + i] = names[i];
            state.ItemNameById[270100001] = "Shared Rocket Infantry";
            return state;
        }
        void Apply(NetworkBridgeState state, JsonObject session) =>
            state.ApplyToSession(session, new HashSet<int>(), new Dictionary<int, string>());
        var state = State(); var session = new JsonObject { ["receivedVictoryMedals"] = new JsonArray("tank") };
        Apply(state, session);
        Check(ReadVictoryMedals(session).ToJsonString() == "[\"tank\"]", "Unsynced history erased saved medals");
        Check(!state.ApplyReceivedItemsPacket(Packet(2, 270100100)), "Receipt gap accepted");
        Apply(state, session);
        Check(ReadVictoryMedals(session).ToJsonString() == "[\"tank\"]", "Gap recovery erased saved medals");
        var delayed = State(); delayed.ItemNameById.Remove(270100100);
        var delayedSession = new JsonObject { ["receivedVictoryMedals"] = new JsonArray("tank") };
        Check(delayed.ApplyReceivedItemsPacket(Packet(0, 270100100)), "History before DataPackage refused");
        Apply(delayed, delayedSession);
        Check(ReadVictoryMedals(delayedSession).ToJsonString() == "[\"tank\"]", "Delayed item names erased saved medals");
        delayed.ItemNameById[270100100] = "Air Force General Medal";
        Apply(delayed, delayedSession);
        Check(ReadVictoryMedals(delayedSession).ToJsonString() == "[\"air_force\"]", "DataPackage arrival did not resolve ownership");
        long[] all = Enumerable.Range(0, 7).Select(i => 270100100L + i).ToArray();
        Check(state.ApplyReceivedItemsPacket(Packet(0, all)), "Full medal history refused");
        Apply(state, session);
        string[] keys = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin" };
        Check(ToStringSet(session["receivedVictoryMedals"]).SetEquals(keys), "Seven canonical medal identities differ");
        Check(CountArray(session, "receivedItems") == 0, "Medals became native unlock-group receipts");
        Check(CountArray(session, "completedChecks") == 0 && CountArray(session, "completedLocations") == 0, "Medals completed missions");
        Check(BuildGoalStatusPacket(session, new Dictionary<string, int> { [BossVictoryRuntimeKey] = 270000007 }, false) is null,
            "Seven medals completed Boss victory");
        string once = session.ToJsonString();
        Check(state.ApplyReceivedItemsPacket(Packet(0, all)), "Medal replay refused");
        Apply(state, session);
        Check(session.ToJsonString() == once, "Replay changed persisted medal state");
        var resumed = State(); var restored = JsonNode.Parse(once)!.AsObject();
        Apply(resumed, restored);
        Check(ReadVictoryMedals(restored).ToJsonString() == ReadVictoryMedals(session).ToJsonString(), "Reconnect before history lost medals");
        Check(resumed.ApplyReceivedItemsPacket(Packet(0, all)), "Reconnect history refused");
        Apply(resumed, restored);
        Check(restored.ToJsonString() == once, "Reconnect replay changed saved ownership");
        Check(state.ApplyReceivedItemsPacket(Packet(7, 270100103, 270100001)), "Mixed incremental history refused");
        Apply(state, session);
        Check(CountArray(session, "receivedVictoryMedals") == 7, "Duplicate medal duplicated ownership");
        Check(CountArray(session, "receivedItems") == 1
            && GetInt(session["receivedItems"]![0]!.AsObject(), "sequence", -1) == 8
            && GetString(session["receivedItems"]![0]!.AsObject(), "groupId", "") == "Shared_RocketInfantry",
            "Medals changed ordinary item receipt identity/sequence");
        Check(ReadVictoryMedals(new JsonObject()).Count == 0, "Legacy session invented medals");
        foreach (JsonNode? bad in new JsonNode?[] { null, JsonValue.Create(true), new JsonArray("boss"), new JsonArray("tank", "tank"),
                     new JsonArray(3), new JsonArray("Tank"), new JsonArray("unknown") })
        {
            var broken = new JsonObject { ["receivedVictoryMedals"] = bad };
            string before = broken.ToJsonString();
            try { ReadVictoryMedals(broken); throw new Exception("Malformed medal state accepted"); }
            catch (InvalidDataException) { checks++; }
            Check(broken.ToJsonString() == before, "Rejected medal state mutated session");
        }
        var slot = state.SlotData!;
        string slotPath = Path.Combine(AppContext.BaseDirectory, "medal-slot-fixture.json");
        using (var stream = new FileStream(slotPath, FileMode.CreateNew))
        using (var writer = new StreamWriter(stream)) writer.Write(slot.ToJsonString());
        JsonObject inbound = BuildInbound(session, slot, slotPath);
        Check(inbound["receivedVictoryMedals"]!.ToJsonString() == ReadVictoryMedals(session).ToJsonString(), "Inbound dropped medal ownership");
        inbound["receivedVictoryMedals"]!.AsArray().Clear();
        Check(CountArray(session, "receivedVictoryMedals") == 7, "Inbound aliases persisted medal collection");
        Console.WriteLine($"PASS {checks} network-free medal delivery contracts");
    }
}
