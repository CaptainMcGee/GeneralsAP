using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestTankProgress(string slotPath, string nativeDirectory)
    {
        int assertions=0;
        void Check(bool value,string why){if(!value)throw new Exception(why);assertions++;}
        var slot=JsonNode.Parse(File.ReadAllText(slotPath))!.AsObject();
        ValidateFoundrySlotData(slot);
        var map=BuildRuntimeKeyMap(slot);var reverse=BuildLocationIdToRuntimeKeyMap(map);
        var rootIds=slot["maps"]!["tank"]!["clusters"]!.AsArray()
            .SelectMany(c=>c!["units"]!.AsArray()).Select(u=>u!["apLocationId"]!.GetValue<int>()).ToHashSet();
        Check(rootIds.Count==22&&map.Count==30,"22 roots plus original eight mission slots changed");
        string path=Path.Combine(AppContext.BaseDirectory,"tank-progress-session.json");
        Check(!File.Exists(path),"Disposable output must be new");
        var session=LoadOrCreateSession(path,slot,false);
        var roots=JsonNode.Parse(File.ReadAllText(Path.Combine(nativeDirectory,"Bridge-After-Roots.json")))!.AsObject();
        var mission=JsonNode.Parse(File.ReadAllText(Path.Combine(nativeDirectory,"Bridge-After-Mission.json")))!.AsObject();
        Check(MergeOutbound(session,roots,map),"Actual native root output did not merge");
        Check(session["completedChecks"]!.AsArray().Count==22,"Native root keys were lost");
        Check(session["completedLocations"]!.AsArray().Select(n=>n!.GetValue<int>()).ToHashSet().SetEquals(rootIds),"Actual root location IDs changed");
        Check(BuildGoalStatusPacket(session,map,false) is null,"Camp kills created Boss goal");
        AtomicWriteJson(path,session);
        var resumed=LoadOrCreateSession(path,slot,false);string committed=File.ReadAllText(path);
        Check(!MergeOutbound(resumed,roots,map),"Bridge interruption replay duplicated root progress");
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        foreach(int id in rootIds.Take(11))state.ServerCheckedLocationIds.Add(id);
        state.ApplyToSession(resumed,map.Values.ToHashSet(),reverse);
        Check(resumed["completedLocations"]!.AsArray().Select(n=>n!.GetValue<int>()).ToHashSet().SetEquals(rootIds),"Partial acknowledgment erased pending checks");
        foreach(int id in rootIds)state.ServerCheckedLocationIds.Add(id);
        state.ApplyToSession(resumed,map.Values.ToHashSet(),reverse);
        Check(resumed["completedLocations"]!.AsArray().Count==22,"Acknowledgment duplicated checks");
        Check(MergeOutbound(resumed,mission,map),"Synthetic Tank victory did not merge");
        Check(resumed["completedChecks"]!.AsArray().Count==23&&resumed["completedLocations"]!.AsArray().Count==23,"Tank victory count changed");
        Check(BuildGoalStatusPacket(resumed,map,false) is null,"Tank victory created Boss goal");
        Check(resumed["receivedItems"]!.AsArray().Count==0,"Completion directly created medal or item receipt");
        var bad=roots.DeepClone().AsObject();bad["seedId"]="wrong-seed";string before=resumed.ToJsonString();
        try{MergeOutbound(resumed,bad,map);throw new Exception("Wrong seed accepted");}catch(InvalidOperationException){assertions++;}
        Check(resumed.ToJsonString()==before&&File.ReadAllText(path)==committed,"Rejected seed mutated saved/caller progress");
        AtomicWriteJson(path,resumed);
        var reloaded=LoadOrCreateSession(path,slot,false);
        Check(!MergeOutbound(reloaded,mission,map),"Reload duplicated victory");
        state.ServerCheckedLocationIds.Add(map["mission.tank.victory"]);
        state.ApplyToSession(reloaded,map.Values.ToHashSet(),reverse);
        var inbound=BuildInbound(reloaded,slot,slotPath);
        Check(inbound["completedChecks"]!.AsArray().Count==23,"Acknowledged native handoff lost checks");
        AtomicWriteJson(Path.Combine(AppContext.BaseDirectory,"Tank-Progress-Ack.json"),inbound);
        Console.WriteLine($"PASS {assertions} connected native-output/bridge/disk/reconnect/ack assertions; no server");
    }
}
