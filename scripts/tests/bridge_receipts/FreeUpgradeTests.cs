using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program
{
    internal static void TestFreeUpgradeContracts()
    {
        int checks=0;
        void Check(bool ok,string message) { if(!ok) throw new Exception(message); checks++; }
        void Refuse(Action run) { try { run(); } catch(InvalidDataException) { checks++; return; } throw new Exception("Invalid free upgrade admitted"); }
        string fixture=Environment.GetEnvironmentVariable("GENERALSAP_FREE_UPGRADE_SLOT") ?? throw new Exception("Explicit synthetic fixture required");
        var slot=LoadObject(fixture,"synthetic free-upgrade slot");
        ValidateFoundrySlotData(slot); checks++;
        JsonObject Packet(params int[] ids)=>new() { ["index"]=0,["items"]=new JsonArray(ids.Select(id=>(JsonNode)new JsonArray(id,270000000,1,1)).ToArray()) };
        NetworkBridgeState State(JsonObject s)
        {
            var result=new NetworkBridgeState(new BridgeArgs()) {SlotData=s};
            foreach(var r in FreeUpgradeByItemName) result.ItemNameById[r.Value.ItemId]=r.Key;
            return result;
        }
        string sessionPath=Path.Combine(AppContext.BaseDirectory,"free-upgrade-session.fixture.json");
        Check(!File.Exists(sessionPath),"Private output occupied");
        var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=State(slot);
        Check(state.ApplyReceivedItemsPacket(Packet(270100300,270100301,270100302,270100303)),"Free item packet refused");
        state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
        var receipts=session["receivedItems"]!.AsArray();
        Check(receipts.Count==4,"Lost a free upgrade receipt");
        Check(receipts.All(n=>GetString(n!.AsObject(),"kind","")=="grant_upgrade"),"Upgrade became building unlock");
        Check(ToStringSet(session["unlockedBuildings"]).Count==0 && ToStringSet(session["unlockedGroupIds"]).Count==0,"Upgrade granted buildings/groups");
        Check(GetInt(session["sessionOptions"]!.AsObject(),"startingCashBonus",-1)==0,"Upgrade granted cash");
        ValidateUpgradeReceipts(receipts,slot); checks++;
        string original=receipts.ToJsonString();
        state.ApplyReceivedItemsPacket(Packet(270100300,270100301,270100302,270100303));
        state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
        Check(session["receivedItems"]!.ToJsonString()==original,"Replay duplicated grants");
        AtomicWriteJson(sessionPath,session);
        var resumed=LoadOrCreateSession(sessionPath,slot,false);
        var waiting=State(slot);
        waiting.ApplyToSession(resumed,new HashSet<int>(),new Dictionary<int,string>());
        Check(resumed["receivedItems"]!.ToJsonString()==original,"Waiting for AP history erased upgrade receipts");
        var inbound=BuildInbound(resumed,slot,fixture);
        Check(GetString(inbound,"upgradeMode","")==UpgradeDelivery(slot),"Inbound lost free policy");
        string inboundPath=Path.Combine(AppContext.BaseDirectory,"free-upgrade-inbound.fixture.json");
        Check(!File.Exists(inboundPath),"Inbound output occupied"); AtomicWriteJson(inboundPath,inbound);
        var bad=slot.DeepClone().AsObject();
        bad["upgradePolicy"]!["delivery"]="purchase";
        Refuse(()=>ValidateFoundrySlotData(bad));
        var forged=receipts.DeepClone().AsArray(); forged[0]!["apItemId"]=270100303;
        Refuse(()=>ValidateUpgradeReceipts(forged,slot));
        var wrong=slot.DeepClone().AsObject(); wrong["starterGenerals"]=new JsonArray(1,4,6);
        Refuse(()=>ValidateUpgradeReceipts(receipts,wrong));
        var legacy=slot.DeepClone().AsObject(); legacy.Remove("upgradePolicy"); legacy["logicModel"]="generalszh-foundry-v1";
        ValidateFoundrySlotData(legacy); checks++;
        Refuse(()=>ValidateUpgradeReceipts(receipts,legacy));
        string saved=File.ReadAllText(sessionPath);
        try { LoadOrCreateSession(sessionPath,legacy,false); throw new Exception("Existing free profile switched silently"); }
        catch(InvalidOperationException) { checks++; }
        Check(File.ReadAllText(sessionPath)==saved,"Rejected policy changed durable session");
        var staleModel=slot.DeepClone().AsObject(); staleModel["logicModel"]="generalszh-foundry-v1";
        Refuse(()=>ValidateFoundrySlotData(staleModel));
        Check(FreeUpgradeByItemName.Values.Count(r=>r.CatalogVersion==1)==4
            && FreeUpgradeByItemName.Values.Select(r=>r.ItemId).Distinct().Count()==FreeUpgradeByItemName.Count,"Unstable free-upgrade IDs");
        Console.WriteLine($"PASS {checks} network-free free-upgrade checks; actual inbound: {inboundPath}");
    }
}
