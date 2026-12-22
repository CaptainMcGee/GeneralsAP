using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestGoalContracts()
    {
        int checks = 0;
        void Check(bool condition, string message) { if (!condition) throw new Exception(message); checks++; }
        JsonObject Location(string key, int id) => new() { ["runtimeKey"] = key, ["apLocationId"] = id };
        JsonObject Fixture() => new()
        {
            ["version"] = 2, ["seedId"] = "goal-fixture", ["slotName"] = "Tester",
            ["maps"] = new JsonObject
            {
                ["boss"] = new JsonObject
                {
                    ["missionVictory"] = Location(BossVictoryRuntimeKey, 270000007),
                    ["clusters"] = new JsonArray(new JsonObject
                    {
                        ["units"] = new JsonArray(Location("cluster.boss.c00.u01", 270080001)),
                    }),
                },
                ["tank"] = new JsonObject { ["missionVictory"] = Location("mission.tank.victory", 270000003) },
            },
        };
        JsonObject Session() => new()
        {
            ["seedId"] = "goal-fixture", ["slotName"] = "Tester", ["sessionNonce"] = "new-nonce",
            ["completedChecks"] = new JsonArray(), ["completedLocations"] = new JsonArray(),
        };
        JsonObject Outbound(string key, string seed = "goal-fixture") => new()
        {
            ["stateVersion"] = 5, ["seedId"] = seed, ["slotName"] = "Tester", ["sessionNonce"] = "old-nonce",
            ["completedChecks"] = new JsonArray(key), ["completedLocations"] = new JsonArray(),
        };
        var slot = Fixture();
        string original = slot.ToJsonString();
        var mapping = BuildRuntimeKeyMap(slot);
        Check(mapping.Count == 3 && mapping[BossVictoryRuntimeKey] == 270000007, "Selected Boss identity changed");
        Check(BuildLocationIdToRuntimeKeyMap(mapping)[270000007] == BossVictoryRuntimeKey, "Reverse Boss identity changed");
        var session = Session();
        Check(BuildGoalStatusPacket(session, mapping, false) is null, "Fresh session claimed victory");
        Check(MergeOutbound(session, Outbound("cluster.boss.c00.u01"), mapping), "Camp kill not merged");
        Check(BuildGoalStatusPacket(session, mapping, false) is null, "Camp kill claimed total victory");
        Check(MergeOutbound(session, Outbound("mission.tank.victory"), mapping), "Main mission win not merged");
        Check(BuildGoalStatusPacket(session, mapping, false) is null, "Main mission win claimed total victory");
        Check(MergeOutbound(session, Outbound(BossVictoryRuntimeKey), mapping), "Natural Boss key not merged");
        var goal = BuildGoalStatusPacket(session, mapping, false);
        Check(goal is not null && GetString(goal, "cmd", "") == "StatusUpdate" && GetInt(goal, "status", 0) == 30,
            "Boss win did not create AP goal status");
        Check(BuildGoalStatusPacket(session, mapping, true) is null, "Goal repeated within one connection");
        string completed = session.ToJsonString();
        Check(!MergeOutbound(session, Outbound(BossVictoryRuntimeKey), mapping) && session.ToJsonString() == completed,
            "Replay changed completed progress");
        var restored = JsonNode.Parse(completed)!.AsObject();
        Check(BuildGoalStatusPacket(restored, mapping, false)?.ToJsonString() == goal!.ToJsonString(),
            "Reconnect lost retained goal status");
        var numericLegacy = Session(); numericLegacy["completedLocations"] = new JsonArray(270000007);
        Check(BuildGoalStatusPacket(numericLegacy, mapping, false) is not null, "Existing numeric progress compatibility changed");
        var medals = Session();
        JsonArray medalReceipts = new();
        foreach (string name in new[] { "Air Force General Medal", "Laser General Medal", "Superweapons General Medal",
                     "Tank General Medal", "Nuke General Medal", "Stealth General Medal", "Toxin General Medal" })
            medalReceipts.Add(new JsonObject { ["itemName"] = name });
        medals["receivedItems"] = medalReceipts;
        Check(BuildGoalStatusPacket(medals, mapping, false) is null, "Item receipt replaced natural Boss victory");
        var fresh = Session(); string before = fresh.ToJsonString();
        try { MergeOutbound(fresh, Outbound(BossVictoryRuntimeKey, "wrong-seed"), mapping); throw new Exception("Wrong seed accepted"); }
        catch (InvalidOperationException) { checks++; }
        Check(fresh.ToJsonString() == before, "Rejected seed changed session");
        foreach (var legacy in new[]
        {
            new JsonObject { ["completedChecks"] = new JsonArray(BossVictoryRuntimeKey) },
            new JsonObject { ["completedLocations"] = new JsonArray(270000007) },
        })
        {
            try { MergeOutbound(fresh, legacy, mapping); throw new Exception("Identityless Boss progress accepted"); }
            catch (InvalidOperationException) { checks++; }
            Check(fresh.ToJsonString() == before, "Identityless progress changed session");
        }
        var wrongSlot = Outbound(BossVictoryRuntimeKey);
        wrongSlot["slotName"] = "Other slot";
        try { MergeOutbound(fresh, wrongSlot, mapping); throw new Exception("Wrong slot accepted"); }
        catch (InvalidOperationException) { checks++; }
        Check(fresh.ToJsonString() == before, "Rejected slot changed session");
        var noBoss = new Dictionary<string, int> { ["mission.tank.victory"] = 270000003 };
        Check(BuildGoalStatusPacket(session, noBoss, false) is null, "Unselected Boss claimed goal");
        try { MergeOutbound(fresh, Outbound(BossVictoryRuntimeKey), noBoss); throw new Exception("Unknown Boss accepted"); }
        catch (InvalidOperationException) { checks++; }
        Check(fresh.ToJsonString() == before, "Rejected Boss changed session");
        Action<JsonObject>[] collisions =
        {
            s => s["maps"]!["boss"]!["clusters"]![0]!["units"]![0]!["apLocationId"] = 270000007,
            s => s["maps"]!["tank"]!["missionVictory"]!["apLocationId"] = 270000007,
            s => s["maps"]!["tank"]!["missionVictory"] = Location(BossVictoryRuntimeKey, 270000007),
            s => s["maps"]!["tank"]!["missionVictory"] = Location(BossVictoryRuntimeKey, 270000003),
        };
        foreach (var change in collisions)
        {
            var bad = Fixture(); change(bad); string badBefore = bad.ToJsonString();
            try { BuildRuntimeKeyMap(bad); throw new Exception("Ambiguous goal/check identity accepted"); }
            catch (InvalidOperationException) { checks++; }
            Check(bad.ToJsonString() == badBefore, "Rejected mapping changed slot data");
        }
        Check(slot.ToJsonString() == original, "Valid slot data changed");
        Console.WriteLine($"PASS {checks} network-free mission-to-goal contracts");
    }
}
