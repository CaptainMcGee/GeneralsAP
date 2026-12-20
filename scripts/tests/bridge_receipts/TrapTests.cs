using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestTrapContracts(string fixture,string output){
        var slot=LoadObject(fixture,"synthetic trap slot");
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())foreach(var camp in map.Value!["clusters"]!.AsArray())
            camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        slot["trapPolicy"]=LoadObject(Path.Combine(output,"trap-policy.json"),"Python trap policy");
        slot["logicModel"]="generalszh-foundry-sequential-traps-v1";ValidateFoundrySlotData(slot);
        string slotPath=Path.Combine(output,"trap-slot.json");AtomicWriteJson(slotPath,slot);
        string sessionPath=Path.Combine(output,"trap-session.json");var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};state.ItemNameById[270100405]=TrapNames[0];state.ItemNameById[270100406]=TrapNames[1];
        var packet=new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100405,270000000,1,4),new JsonArray(270100406,270000000,1,4),new JsonArray(270100405,270000000,1,4))};
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        if(session["receivedItems"]!.AsArray().Count!=3)throw new Exception("Trap receipts lost");
        AtomicWriteJson(sessionPath,session);var restored=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(restored,new(),new());
        if(restored["receivedItems"]!.AsArray().Count!=3)throw new Exception("Trap replay duplicated receipts");
        var inbound=BuildInbound(restored,slot,slotPath);
        if(inbound.ContainsKey("trapState"))throw new Exception("Bridge invented game timing");
        for(int i=0;i<3;i++)if(inbound["receivedItems"]![i]!["sequence"]!.GetValue<int>()!=i)throw new Exception("Trap sequence changed");
        AtomicWriteJson(Path.Combine(output,"trap-inbound.json"),inbound);
        void Refused(Action action){try{action();}catch(InvalidDataException){return;}throw new Exception("Invalid trap admitted");}
        foreach(string key in new[]{"seedId","slotName"}){var bad=restored.DeepClone().AsObject();bad[key]="wrong";Refused(()=>BuildInbound(bad,slot,slotPath));}
        var wrong=restored.DeepClone().AsObject();wrong["receivedItems"]![0]!["apItemId"]=270100406;Refused(()=>BuildInbound(wrong,slot,slotPath));
        foreach(string key in new[]{"delayMinMinutes","delayMaxMinutes","durationSeconds","productionSlowdownPercent"}){
            var bad=slot.DeepClone().AsObject();bad["trapPolicy"]![key]=999;Refused(()=>ValidateFoundrySlotData(bad));
        }
        var changed=slot.DeepClone().AsObject();changed["trapPolicy"]!["durationSeconds"]=45;
        changed["trapPolicy"]!["id"]="sequential-traps-v1:5:15:45:25:production_delay,radar_interference";Refused(()=>LoadOrCreateSession(sessionPath,changed,false));
        var legacy=slot.DeepClone().AsObject();legacy.Remove("trapPolicy");legacy["logicModel"]="generalszh-foundry-free-upgrades-v3";Refused(()=>LoadOrCreateSession(sessionPath,legacy,false));
        var badState=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};badState.ItemNameById[270100405]=TrapNames[1];
        badState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100405,270000000,1,4))});
        string before=restored.ToJsonString();Refused(()=>badState.ApplyToSession(restored,new(),new()));
        if(restored.ToJsonString()!=before)throw new Exception("Bad trap history mutated session");
        var noPolicy=new NetworkBridgeState(new BridgeArgs()){SlotData=legacy};noPolicy.ItemNameById[270100405]=TrapNames[0];
        noPolicy.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100405,270000000,1,4))});
        var legacySession=LoadOrCreateSession(Path.Combine(output,"not-written-legacy.json"),legacy,false);
        Refused(()=>noPolicy.ApplyToSession(legacySession,new(),new()));
        var productionOnly=slot.DeepClone().AsObject();
        productionOnly["trapPolicy"]!["types"]=new JsonArray("production_delay");
        productionOnly["trapPolicy"]!["delayMinMinutes"]=15;productionOnly["trapPolicy"]!["delayMaxMinutes"]=15;
        productionOnly["trapPolicy"]!["durationSeconds"]=45;productionOnly["trapPolicy"]!["productionSlowdownPercent"]=10;
        productionOnly["trapPolicy"]!["id"]="sequential-traps-v1:15:15:45:10:production_delay";ValidateFoundrySlotData(productionOnly);
        var oneState=new NetworkBridgeState(new BridgeArgs()){SlotData=productionOnly};oneState.ItemNameById[270100406]=TrapNames[1];
        oneState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100406,270000000,1,4))});
        var oneSession=LoadOrCreateSession(Path.Combine(output,"not-written-one-type.json"),productionOnly,false);
        Refused(()=>oneState.ApplyToSession(oneSession,new(),new()));
        var oldVersion=slot.DeepClone().AsObject();oldVersion["version"]=2;Refused(()=>ValidateFoundrySlotData(oldVersion));
        var oldCatalog=slot.DeepClone().AsObject();oldCatalog["upgradePolicy"]!["schemaVersion"]=2;Refused(()=>ValidateFoundrySlotData(oldCatalog));
        var duplicate=slot.DeepClone().AsObject();duplicate["trapPolicy"]!["types"]=new JsonArray("production_delay","production_delay");Refused(()=>ValidateFoundrySlotData(duplicate));
        var combo=slot.DeepClone().AsObject();combo["workRewardPolicy"]=LoadObject(Path.Combine(output,"work-policy.json"),"work policy");
        combo["unitSupportPolicy"]=LoadObject(Path.Combine(output,"support-policy.json"),"support policy");
        combo["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=1,["step"]=500,["cap"]=4000,["id"]="starting-money-v1:500:4000"};
        combo["unitUnlockPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]="individual_general",["catalogHash"]=IndividualCatalog.Hash,["id"]="individual-units-v1:individual_general:"+IndividualCatalog.Hash};
        var exact=IndividualCatalog.Entries.First(r=>r.General==3);
        var comboState=new NetworkBridgeState(new BridgeArgs()){SlotData=combo};var comboItems=new JsonArray();
        foreach(var (id,name) in new[]{(270100006,"Progressive Starting Money"),(270100007,"Progressive Production"),(exact.ItemId,exact.Name),(270100400,"Building Repairs"),
                                      (270100401,SupportNames[0]),(270100402,SupportNames[1]),(270100403,SupportNames[2]),(270100404,SupportNames[3]),
                                      (270100405,TrapNames[0]),(270100406,TrapNames[1])}){
            comboState.ItemNameById[id]=name;comboItems.Add(new JsonArray(id,270000000,1,1));
        }
        comboState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=comboItems});
        var comboSession=LoadOrCreateSession(Path.Combine(output,"not-written-combined.json"),combo,false);comboState.ApplyToSession(comboSession,new(),new());
        string comboPath=Path.Combine(output,"trap-combined-slot.json");AtomicWriteJson(comboPath,combo);
        AtomicWriteJson(Path.Combine(output,"trap-combined-inbound.json"),BuildInbound(comboSession,combo,comboPath));
        Console.WriteLine("Python/bridge trap policy, exact receipts, replay and identity controls passed.");
    }
}
