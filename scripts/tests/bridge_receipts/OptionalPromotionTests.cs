using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestOptionalPromotionContracts(string fixture)
    {
        int checks = 0;
        void Check(bool value, string why) { if (!value) throw new Exception(why); ++checks; }
        void Refused(Action action)
        {
            try { action(); } catch (InvalidDataException) { ++checks; return; }
            throw new Exception("Invalid optional promotion was admitted");
        }
        var slot = LoadObject(fixture, "optional promotion fixture");
        ValidateFoundrySlotData(slot); ++checks;
        Check(PromotionMode(slot) == "shuffled_optional" && FoundryModel(slot) == "generalszh-foundry-optional-promotions-v1", "Wrong optional model");
        Check(PromotionByItemName.Count == 10 && OptionalPromotionByItemName.Count == 78, "Legacy or complete registry changed");
        foreach (var family in OptionalPromotionByItemName)
        {
            var localSlot = slot.DeepClone().AsObject();
            int general = family.Value.General;
            int[] starters = { general / 3 == 0 ? general : 0, general / 3 == 1 ? general : 3, general / 3 == 2 ? general : 6 };
            localSlot["starterGenerals"] = new JsonArray(starters.Select(v => (JsonNode)JsonValue.Create(v)!).ToArray());
            var state = new NetworkBridgeState(new BridgeArgs()) { SlotData = localSlot };
            state.ItemNameById[family.Value.ItemId] = family.Key;
            var packet = new JsonObject { ["index"] = 0, ["items"] = new JsonArray(
                Enumerable.Range(0, family.Value.Keys.Length + 1).Select(_ => (JsonNode)new JsonArray(family.Value.ItemId, 270000000, 1, 2)).ToArray()) };
            Check(state.ApplyReceivedItemsPacket(packet), "Optional history refused");
            JsonObject Session()
            {
                var result = new JsonObject();
                state.ApplyToSession(result, new HashSet<int>(), new Dictionary<int, string>());
                return result;
            }
            var session = Session(); var receipts = session["receivedItems"]!.AsArray();
            Check(receipts.Count == family.Value.Keys.Length, "Progressive count or excess-copy cap wrong");
            for (int i = 0; i < receipts.Count; ++i)
                Check(receipts[i]!["groupId"]!.GetValue<string>() == family.Value.Keys[i]
                    && receipts[i]!["sequence"]!.GetValue<int>() == i, "Science level or AP index changed");
            ValidatePromotionReceipts(receipts, localSlot); ++checks;
            string original = receipts.ToJsonString();
            Check(state.ApplyReceivedItemsPacket(packet) && Session()["receivedItems"]!.ToJsonString() == original, "Replay raised power levels");
            if (receipts.Count > 1)
            {
                var missing = receipts.DeepClone().AsArray(); missing.RemoveAt(0);
                Refused(() => ValidatePromotionReceipts(missing, localSlot));
            }
            var wrongId = receipts.DeepClone().AsArray(); wrongId[0]!["apItemId"] = 1;
            Refused(() => ValidatePromotionReceipts(wrongId, localSlot));
            var duplicate = receipts.DeepClone().AsArray(); duplicate.Add(receipts[0]!.DeepClone());
            Refused(() => ValidatePromotionReceipts(duplicate, localSlot));
            localSlot["promotionPolicy"] = new JsonObject { ["schemaVersion"] = 1, ["mode"] = "earned" };
            Refused(() => ValidatePromotionReceipts(receipts, localSlot));
        }
        string sessionFile = Path.Combine(AppContext.BaseDirectory, "optional-session.fixture.json");
        Check(!File.Exists(sessionFile), "New disposable session required");
        var saved = LoadOrCreateSession(sessionFile, slot, false);
        var selectedPower = OptionalPromotionByItemName.First(r => r.Value.General == 0 && r.Value.Keys.Length == 3);
        var producer = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
        producer.ItemNameById[selectedPower.Value.ItemId] = selectedPower.Key;
        producer.ItemNameById[270100001] = "Shared Rocket Infantry";
        var history = new JsonObject { ["index"] = 0, ["items"] = new JsonArray(
            new JsonArray(selectedPower.Value.ItemId, 270000000, 1, 2), new JsonArray(270100001, 270000000, 1, 1),
            new JsonArray(selectedPower.Value.ItemId, 270000000, 1, 2)) };
        Check(producer.ApplyReceivedItemsPacket(history), "Mixed item history refused");
        producer.ApplyToSession(saved, new HashSet<int>(), new Dictionary<int, string>());
        AtomicWriteJson(sessionFile, saved);
        string bytes = File.ReadAllText(sessionFile);
        var resumed = LoadOrCreateSession(sessionFile, slot, false);
        var inbound = BuildInbound(resumed, slot, fixture);
        Check(inbound["receivedItems"]!.AsArray().Select(n => n!["sequence"]!.GetValue<int>()).SequenceEqual(new[] { 0, 1, 2 }), "Sparse/native indices changed");
        Check(inbound["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Reload lost permissions");
        var pending = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
        pending.ApplyToSession(resumed, new HashSet<int>(), new Dictionary<int, string>());
        Check(resumed["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Unsynced reconnect erased history");
        pending.ItemNameById[selectedPower.Value.ItemId] = selectedPower.Key;
        Check(pending.ApplyReceivedItemsPacket(history), "Delayed-name history refused");
        pending.ApplyToSession(resumed, new HashSet<int>(), new Dictionary<int, string>());
        Check(resumed["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Delayed names erased receipt history");
        pending.ItemNameById[270100001] = "Shared Rocket Infantry";
        pending.ApplyToSession(resumed, new HashSet<int>(), new Dictionary<int, string>());
        Check(resumed["receivedItems"]!.ToJsonString() == saved["receivedItems"]!.ToJsonString(), "Full reconnect changed permissions");
        var forged = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
        forged.ItemNameById[123] = selectedPower.Key;
        forged.ApplyReceivedItemsPacket(new JsonObject { ["index"] = 0, ["items"] = new JsonArray(new JsonArray(123, 270000000, 1, 2)) });
        var untouched = new JsonObject { ["marker"] = "preserve" }; string untouchedBytes = untouched.ToJsonString();
        Refused(() => forged.ApplyToSession(untouched, new HashSet<int>(), new Dictionary<int, string>()));
        Check(untouched.ToJsonString() == untouchedBytes, "Rejected item mutated caller-owned session");
        var replacement = slot.DeepClone().AsObject();
        replacement["promotionPolicy"] = new JsonObject { ["schemaVersion"] = 1, ["mode"] = "earned" };
        replacement["logicModel"] = "generalszh-foundry-free-upgrades-v3";
        try { LoadOrCreateSession(sessionFile, replacement, false); throw new Exception("Policy replacement admitted"); }
        catch (InvalidOperationException) { ++checks; }
        Check(File.ReadAllText(sessionFile) == bytes, "Rejected replacement rewrote session");
        AtomicWriteJson(Path.Combine(AppContext.BaseDirectory, "optional-inbound.fixture.json"), inbound);
        Console.WriteLine($"PASS {checks} actual bridge optional promotion/replay/persistence assertions");
    }
}
