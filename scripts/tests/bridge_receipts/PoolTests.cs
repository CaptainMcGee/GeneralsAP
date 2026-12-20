using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestPoolContracts(string fixture,string output){
        var slot=LoadObject(fixture,"actual AP export from synthetic test world");ValidateFoundrySlotData(slot);
        string mode=SharedUnits(slot)?"individual_shared":"individual_general";
        var pool=LoadObject(Path.Combine(Path.GetDirectoryName(fixture)!,"pool-"+mode+".json"),"actual AP item pool")["pool"]!.AsArray();
        var session=LoadOrCreateSession(Path.Combine(output,"pool-session.json"),slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};var items=new JsonArray();
        foreach(var value in pool){var item=value!.AsObject();int id=GetInt(item,"id",-1);string name=GetString(item,"name","");state.ItemNameById[id]=name;items.Add(new JsonArray(id,270000000,1,1));}
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        string before=session.ToJsonString();state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        if(before!=session.ToJsonString())throw new Exception("AP pool replay changed session");
        AtomicWriteJson(Path.Combine(output,"pool-session.json"),session);
        session=LoadOrCreateSession(Path.Combine(output,"pool-session.json"),slot,false);
        if(before!=session.ToJsonString())throw new Exception("AP pool session reload changed receipts");
        var inbound=BuildInbound(session,slot,fixture);
        if(inbound["completedChecks"]!.AsArray().Count!=0||inbound["completedLocations"]!.AsArray().Count!=0)throw new Exception("Items created checks");
        if(inbound["sessionOptions"]!["startingCashBonus"]!.GetValue<int>()!=0||inbound["sessionOptions"]!["productionMultiplier"]!.GetValue<double>()!=1)throw new Exception("Permanent rewards leaked legacy totals");
        if(inbound["receivedVictoryMedals"]!.AsArray().Count!=7)throw new Exception("Medal ownership was lost");
        AtomicWriteJson(Path.Combine(output,"pool-slot.json"),slot);AtomicWriteJson(Path.Combine(output,"pool-inbound.json"),inbound);
        Console.WriteLine($"Actual AP export and {pool.Count} pool items passed bridge identity, replay and neutral legacy totals.");
    }
}
