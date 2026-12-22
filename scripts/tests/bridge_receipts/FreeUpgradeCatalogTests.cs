using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program
{
    internal static void TestFreeUpgradeCatalogContracts()
    {
        int checks=0;
        void Check(bool ok,string message) { if(!ok) throw new Exception(message); checks++; }
        void Refuse(Action run) { try { run(); } catch(InvalidDataException) { checks++; return; } throw new Exception("Invalid catalog admitted"); }
        string fixture=Environment.GetEnvironmentVariable("GENERALSAP_FREE_UPGRADE_SLOT") ?? throw new Exception("Explicit synthetic fixture required");
        var slot=LoadObject(fixture,"catalog v2 fixture");
        ValidateFoundrySlotData(slot); checks++;
        Check(UpgradeDelivery(slot)=="free-v2","Lost explicit catalog version");
        var selected=ReadSeedStarters(slot)!;
        var rows=FreeUpgradeByItemName.Where(r=>r.Value.CatalogVersion<=UpgradeCatalog(slot) && r.Value.Generals.Intersect(selected).Any()).ToArray();
        var state=new NetworkBridgeState(new BridgeArgs()) {SlotData=slot};
        foreach(var r in FreeUpgradeByItemName) state.ItemNameById[r.Value.ItemId]=r.Key;
        var packets=new JsonArray(new JsonArray(-1,270000000,1,1));
        foreach(var r in rows) packets.Add(new JsonArray(r.Value.ItemId,270000000,1,1));
        Check(state.ApplyReceivedItemsPacket(new JsonObject { ["index"]=0,["items"]=packets }),"Actual AP packet rejected");
        string sessionPath=Path.Combine(AppContext.BaseDirectory,"catalog-session.fixture.json");
        Check(!File.Exists(sessionPath),"Output already occupied");
        var session=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
        var receipts=session["receivedItems"]!.AsArray();
        Check(receipts.Count==rows.Length,"Lost applicable catalog grants");
        for(int i=0;i<rows.Length;i++) {
            var r=receipts[i]!.AsObject();
            Check(GetString(r,"kind","")=="grant_upgrade" && GetString(r,"groupId","")==rows[i].Value.Key
                && GetInt(r,"apItemId",-1)==rows[i].Value.ItemId && GetInt(r,"sequence",-1)==i+1,"Receipt identity/sequence changed");
        }
        Check(ToStringSet(session["unlockedBuildings"]).Count==0 && ToStringSet(session["unlockedGroupIds"]).Count==0,"Grant unlocked buildings/groups");
        ValidateUpgradeReceipts(receipts,slot); checks++;
        AtomicWriteJson(sessionPath,session);
        string saved=File.ReadAllText(sessionPath);
        var resumed=LoadOrCreateSession(sessionPath,slot,false);
        Check(resumed["receivedItems"]!.ToJsonString()==receipts.ToJsonString(),"Reload lost entitlements");
        var inbound=BuildInbound(resumed,slot,fixture);
        Check(GetString(inbound,"upgradeMode","")=="free-v2","Native handoff downgraded catalog");
        AtomicWriteJson(Path.Combine(AppContext.BaseDirectory,"catalog-inbound.fixture.json"),inbound);
        var old=slot.DeepClone().AsObject();old["upgradePolicy"]!["schemaVersion"]=1;old["logicModel"]="generalszh-foundry-free-upgrades-v1";
        ValidateFoundrySlotData(old);checks++;
        Refuse(()=>ValidateUpgradeReceipts(receipts,old));
        var oldFour=receipts.Where(n=>GetInt(n!.AsObject(),"apItemId",0)<270100304).Select(n=>n!.DeepClone()).ToArray();
        ValidateUpgradeReceipts(new JsonArray(oldFour),old);checks++;
        try { LoadOrCreateSession(sessionPath,old,false); throw new Exception("Existing profile switched catalog"); }
        catch(InvalidOperationException) {checks++;}
        Check(File.ReadAllText(sessionPath)==saved,"Rejected switch changed saved session");
        var bad=slot.DeepClone().AsObject();bad["logicModel"]="generalszh-foundry-free-upgrades-v1";
        Refuse(()=>ValidateFoundrySlotData(bad));
        bad=slot.DeepClone().AsObject();bad["upgradePolicy"]!["schemaVersion"]=3;
        Refuse(()=>ValidateFoundrySlotData(bad));
        var forged=receipts.DeepClone().AsArray();forged[0]!["apItemId"]=-1;
        Refuse(()=>ValidateUpgradeReceipts(forged,slot));
        var wrong=slot.DeepClone().AsObject();wrong["starterGenerals"]=new JsonArray(0,4,8);
        Refuse(()=>ValidateUpgradeReceipts(receipts,wrong));
        Check(FreeUpgradeByItemName.Values.Count(r=>r.CatalogVersion<=2)==26
            && FreeUpgradeByItemName.Values.Select(r=>r.ItemId).Distinct().Count()==FreeUpgradeByItemName.Count,"Catalog identity collision");
        Console.WriteLine($"PASS {checks} expanded-catalog bridge checks; {rows.Length} actual typed receipts; no network/game");
    }
}
