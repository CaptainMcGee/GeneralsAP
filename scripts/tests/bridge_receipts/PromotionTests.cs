using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestPromotionContracts()
    {
        int checks = 0;
        void Check(bool ok, string message) { if (!ok) throw new Exception(message); checks++; }
        void Refused(Action action, string message)
        {
            try { action(); throw new Exception(message); }
            catch (InvalidDataException) { checks++; }
        }
        JsonObject Slot(string mode = "shuffled") => new()
        {
            ["version"] = 3, ["starterGenerals"] = new JsonArray(0, 4, 6),
            ["promotionPolicy"] = new JsonObject { ["schemaVersion"] = 1, ["mode"] = mode },
        };
        JsonObject Packet(int index, params int[] ids) => new()
        {
            ["index"] = index,
            ["items"] = new JsonArray(ids.Select(id => (JsonNode)new JsonArray(id, 270000000, 1, 1)).ToArray()),
        };
        NetworkBridgeState State(JsonObject slot)
        {
            var state = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
            foreach (var row in PromotionByItemName) state.ItemNameById[row.Value.ItemId] = row.Key;
            state.ItemNameById[270100004] = "Shared Artillery";
            return state;
        }
        JsonArray Receipts(NetworkBridgeState source)
        {
            var session = new JsonObject();
            source.ApplyToSession(session, new HashSet<int>(), new Dictionary<int, string>());
            return session["receivedItems"]!.AsArray();
        }
        var slot = Slot(); var state = State(slot);
        Check(state.ApplyReceivedItemsPacket(Packet(0, 270100004, 270100203)), "Promotion history rejected");
        var receipts = Receipts(state);
        Check(receipts.Count == 2, "Ordinary item or promotion disappeared");
        Check(GetString(receipts[0]!.AsObject(), "kind", "") == "unlock_group", "Unit unlock became a promotion");
        Check(GetString(receipts[1]!.AsObject(), "kind", "") == "grant_promotion"
            && GetString(receipts[1]!.AsObject(), "groupId", "") == "infantry:SCIENCE_NukeLauncher"
            && GetInt(receipts[1]!.AsObject(), "sequence", -1) == 1, "Exact route/science/sequence was changed");
        ValidatePromotionReceipts(receipts, slot); checks++;
        Check(state.ApplyReceivedItemsPacket(Packet(0, 270100004, 270100203)), "Replay refused");
        Check(Receipts(state).ToJsonString() == receipts.ToJsonString(), "Replay duplicated or changed grants");
        var reconnect = State(slot);
        Check(reconnect.ApplyReceivedItemsPacket(Packet(0, 270100004, 270100203)), "Reconnect history rejected");
        Check(Receipts(reconnect).ToJsonString() == receipts.ToJsonString(), "Reconnect changed permission identity");
        var earned = State(Slot("earned")); earned.ApplyReceivedItemsPacket(Packet(0, 270100203));
        Refused(() => Receipts(earned), "Earned seed accepted shuffled science");
        var wrong = State(slot); wrong.ApplyReceivedItemsPacket(Packet(0, 270100206));
        Refused(() => Receipts(wrong), "Wrong-general science accepted");
        var forgedId = State(slot); forgedId.ItemNameById[7] = "Nuke Cannon (Infantry) Promotion";
        forgedId.ApplyReceivedItemsPacket(Packet(0, 7));
        Refused(() => Receipts(forgedId), "Wrong item ID became a permission");
        Check(PromotionMode(new JsonObject()) == "earned", "Legacy seed acquired shuffled behavior");
        foreach (var invalid in new JsonObject[] {
            new() { ["promotionPolicy"] = true },
            new() { ["promotionPolicy"] = new JsonObject { ["schemaVersion"] = true, ["mode"] = "shuffled" } },
            new() { ["promotionPolicy"] = new JsonObject { ["schemaVersion"] = 1, ["mode"] = "free" } },
            new() { ["promotionPolicy"] = new JsonObject { ["schemaVersion"] = 1, ["mode"] = "shuffled", ["ignoreRank"] = true } },
        }) Refused(() => PromotionMode(invalid), "Malformed promotion policy admitted");
        var unknown = new JsonArray(new JsonObject { ["kind"] = "grant_promotion", ["groupId"] = "infantry:SCIENCE_Unknown" });
        Refused(() => ValidatePromotionReceipts(unknown, slot), "Unknown science admitted");
        Refused(() => ValidatePromotionReceipts(receipts, Slot("earned")), "Mode mismatch admitted");
        Check(PromotionByItemName.Count == 10 && PromotionByItemName.Values.Select(r => r.ItemId).Distinct().Count() == 10,
            "Registry IDs duplicated");
        var optionsSession = new JsonObject();
        state.ApplyToSession(optionsSession, new HashSet<int>(), new Dictionary<int, string>());
        Check(optionsSession["sessionOptions"]!["startingCashBonus"]!.GetValue<int>() == 0
            && optionsSession["sessionOptions"]!["productionMultiplier"]!.GetValue<double>() == 1,
            "Promotion granted economy effects");
        string? fixture = Environment.GetEnvironmentVariable("GENERALSAP_PROMOTION_SLOT_FIXTURE");
        if (fixture is not null)
        {
            var fullSlot = LoadObject(fixture, "synthetic promotion slot");
            ValidateFoundrySlotData(fullSlot); checks++;
            string savedPath = Path.Combine(AppContext.BaseDirectory, "promotion-session.fixture.json");
            Check(!File.Exists(savedPath), "Test session must be new");
            var saved = LoadOrCreateSession(savedPath, fullSlot, false);
            var producer = State(fullSlot);
            producer.ApplyReceivedItemsPacket(Packet(0, 270100004, 270100203));
            producer.ApplyToSession(saved, new HashSet<int>(), new Dictionary<int, string>());
            AtomicWriteJson(savedPath, saved);
            string original = File.ReadAllText(savedPath);
            var resumed = LoadOrCreateSession(savedPath, fullSlot, false);
            var waiting = State(fullSlot); // No complete history yet: retain durable receipt data.
            waiting.ApplyToSession(resumed, new HashSet<int>(), new Dictionary<int, string>());
            Check(resumed["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Reconnect before history erased a promotion");
            var inbound = BuildInbound(resumed, fullSlot, fixture);
            Check(GetString(inbound, "promotionMode", "") == "shuffled" && CountArray(inbound, "receivedItems") == 2,
                "Actual inbound omitted policy or receipt");
            string inboundPath = Path.Combine(AppContext.BaseDirectory, "promotion-inbound.fixture.json");
            Check(!File.Exists(inboundPath), "Inbound fixture must be new");
            AtomicWriteJson(inboundPath, inbound);
            var replacement = fullSlot.DeepClone().AsObject();
            replacement["promotionPolicy"]!["mode"] = "earned";
            try { LoadOrCreateSession(savedPath, replacement, false); throw new Exception("Existing promotion policy replaced"); }
            catch (InvalidOperationException) { checks++; }
            Check(File.ReadAllText(savedPath) == original, "Rejected policy replacement modified saved session");
            waiting.ApplyReceivedItemsPacket(Packet(0, 270100004, 270100203));
            waiting.ApplyToSession(resumed, new HashSet<int>(), new Dictionary<int, string>());
            Check(resumed["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Full replay altered exact permissions");
            Console.WriteLine("Actual bridge inbound fixture: " + inboundPath);
        }
        Console.WriteLine($"PASS {checks} network-free separate promotion contracts");
    }
}
