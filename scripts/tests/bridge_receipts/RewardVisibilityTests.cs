using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestRewardVisibility(string output)
    {
        Directory.CreateDirectory(output);
        void Check(bool condition) { if (!condition) throw new Exception("Reward visibility assertion failed"); }
        JsonObject History(string seed = "seed") => new()
        {
            ["schemaVersion"] = 1, ["seedId"] = seed, ["slotName"] = "player", ["sessionNonce"] = "nonce",
            ["items"] = new JsonArray(new JsonObject { ["sequence"] = 0, ["itemName"] = "Shared Tanks", ["apItemId"] = 270100002 },
                new JsonObject { ["sequence"] = 1, ["itemName"] = "Nuke General Medal", ["apItemId"] = 12 }),
        };
        PublishRewardHistory(output, null);
        Check(!File.Exists(Path.Combine(output, "Received-Items.json")));
        PublishRewardHistory(output, History());
        string path = Path.Combine(output, "Received-Items.json");
        string events = Path.Combine(output, "Bridge-Events.jsonl");
        Check(JsonNode.Parse(File.ReadAllText(path))!["items"]!.AsArray().Count == 2);
        Check(File.ReadAllLines(events).Length == 2);
        PublishRewardHistory(output, History()); // Full-history replay/reconnect is not a new receipt.
        Check(File.ReadAllLines(events).Length == 2);
        JsonObject more = History();
        more["items"]!.AsArray().Add(new JsonObject { ["sequence"] = 2, ["itemName"] = "Shared Tanks", ["apItemId"] = 270100002 });
        PublishRewardHistory(output, more); // Two legitimate copies retain different AP sequences.
        Check(File.ReadAllLines(events).Length == 3);
        string before = File.ReadAllText(path);
        PublishRewardHistory(output, History());
        Check(File.ReadAllText(path) == before); // Incomplete history cannot erase earlier receipts.
        PublishRewardHistory(output, History("wrong-seed"));
        Check(File.ReadAllText(path) == before);
        File.WriteAllText(path, "corrupt preserved telemetry");
        PublishRewardHistory(output, more);
        Check(File.ReadAllText(path) == "corrupt preserved telemetry");
        File.WriteAllText(path, "{\"seedId\":\"seed\",\"slotName\":\"player\",\"sessionNonce\":\"nonce\",\"items\":[{}]}");
        string malformed = File.ReadAllText(path);
        PublishRewardHistory(output, more);
        Check(File.ReadAllText(path) == malformed);
        var state = new NetworkBridgeState(new BridgeArgs());
        Check(state.BuildRewardHistory() is null); // Unsynced history cannot advertise receipt ownership.
        state.SlotData = new JsonObject { ["seedId"] = "actual", ["slotName"] = "player", ["sessionNonce"] = "nonce" };
        state.ItemNameById[1] = "Nuke General Medal";
        state.ItemNameById[2] = "Shared Tanks";
        Check(state.ApplyReceivedItemsPacket(new JsonObject { ["index"] = 0,
            ["items"] = new JsonArray(new JsonArray(1, 270040201, 1, 1), new JsonArray(2, 270040202, 1, 1)) }));
        Check(state.BuildRewardHistory()!["items"]!.AsArray().Count == 2);
        Check(state.BuildRewardHistory()!["items"]![0]!["itemName"]!.GetValue<string>() == "Nuke General Medal");
        Console.WriteLine("PASS reward history, medals, deduplication, repeated copies, wrong seed and corrupt telemetry.");
    }
}
