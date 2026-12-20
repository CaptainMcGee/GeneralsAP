using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program
{
    internal static void TestAddonChoiceContracts()
    {
        int checks=0;
        void Check(bool yes,string text){if(!yes)throw new Exception(text);checks++;}
        void Refuse(Action action){try{action();}catch(InvalidDataException){checks++;return;}throw new Exception("Unsupported addon contract admitted");}
        string path=Environment.GetEnvironmentVariable("GENERALSAP_FREE_UPGRADE_SLOT") ?? throw new Exception("Explicit synthetic fixture required");
        var slot=LoadObject(path,"addon fixture");ValidateFoundrySlotData(slot);checks++;
        Check(UpgradeDelivery(slot)=="free-v3","Lost addon choice policy version");
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        state.ItemNameById[270100005]="Upgrade Radar";
        foreach(var r in FreeUpgradeByItemName)state.ItemNameById[r.Value.ItemId]=r.Key;
        var packet=new JsonObject{["index"]=0,["items"]=new JsonArray(
            new JsonArray(270100005,270000000,1,1),new JsonArray(270100326,270000000,1,1),
            new JsonArray(270100327,270000000,1,1),new JsonArray(270100328,270000000,1,1),new JsonArray(270100329,270000000,1,1))};
        Check(state.ApplyReceivedItemsPacket(packet),"AP history refused");
        string sessionPath=Path.Combine(AppContext.BaseDirectory,"addon-session.fixture.json");
        Check(!File.Exists(sessionPath),"Existing output must not be overwritten");
        var session=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
        var rows=session["receivedItems"]!.AsArray();Check(rows.Count==5,"Duplicated/missing native receipts");
        Check(GetString(rows[0]!.AsObject(),"kind","")=="unlock_group" && GetString(rows[0]!.AsObject(),"groupId","")=="Upgrade_Radar"
            && GetInt(rows[0]!.AsObject(),"apItemId",-1)==270100005,"Existing Radar mapping changed");
        string[] keys={"scout_drones","overlord_bunker","overlord_gattling","overlord_tower"};
        for(int i=1;i<5;i++)Check(GetString(rows[i]!.AsObject(),"kind","")=="grant_upgrade"
            && GetString(rows[i]!.AsObject(),"groupId","")==keys[i-1] && GetInt(rows[i]!.AsObject(),"sequence",-1)==i
            && GetInt(rows[i]!.AsObject(),"apItemId",-1)==270100325+i,"Addon identity/sequence changed");
        ValidateUpgradeReceipts(rows,slot);checks++;
        Check(ToStringSet(session["unlockedBuildings"]).Count==0 && ToStringSet(session["unlockedUnits"]).Count==0,
            "Bridge spawned or directly granted collateral buildings/units");
        Check(GetInt(session["sessionOptions"]!.AsObject(),"startingCashBonus",-1)==0,"Addon granted money");
        AtomicWriteJson(sessionPath,session);string saved=File.ReadAllText(sessionPath);
        var resumed=LoadOrCreateSession(sessionPath,slot,false);
        Check(resumed["receivedItems"]!.ToJsonString()==rows.ToJsonString(),"Reload lost addon receipts");
        var inbound=BuildInbound(resumed,slot,path);
        Check(GetString(inbound,"upgradeMode","")=="free-v3","Native handoff changed policy");
        AtomicWriteJson(Path.Combine(AppContext.BaseDirectory,"addon-inbound.fixture.json"),inbound);
        var old=slot.DeepClone().AsObject();old["upgradePolicy"]!["schemaVersion"]=2;old["logicModel"]="generalszh-foundry-free-upgrades-v2";
        ValidateFoundrySlotData(old);checks++;
        Refuse(()=>ValidateUpgradeReceipts(rows,old));
        try{LoadOrCreateSession(sessionPath,old,false);throw new Exception("Seed session silently downgraded");}catch(InvalidOperationException){checks++;}
        Check(File.ReadAllText(sessionPath)==saved,"Rejected policy replacement changed session");
        var forged=rows.DeepClone().AsArray();forged[1]!["apItemId"]=270100005;
        Refuse(()=>ValidateUpgradeReceipts(forged,slot));
        forged=new JsonArray(new JsonObject{["kind"]="grant_upgrade",["groupId"]="radar_scan",["apItemId"]=270100005});
        Refuse(()=>ValidateUpgradeReceipts(forged,slot));
        var wrong=slot.DeepClone().AsObject();wrong["starterGenerals"]=new JsonArray(1,3,8);
        Refuse(()=>ValidateUpgradeReceipts(rows,wrong)); // Tank cannot acquire Nuke's Bunker/Tower.
        Check(FreeUpgradeByItemName.Count==30 && !FreeUpgradeByItemName.ContainsKey("Upgrade Radar"),"Created duplicate Radar item");
        Console.WriteLine($"PASS {checks} addon/Radar bridge checks; five actual receipts, no extra Radar sequence or network/game");
    }
}
