using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestSupportContracts(string fixture,string output){
        var slot=LoadObject(fixture,"synthetic support slot");
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())foreach(var camp in map.Value!["clusters"]!.AsArray())
            camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        slot["unitSupportPolicy"]=LoadObject(Path.Combine(output,"support-policy.json"),"Python discount/capture policy");
        slot["logicModel"]="generalszh-foundry-unit-support-v1";ValidateFoundrySlotData(slot);
        string slotPath=Path.Combine(output,"support-slot.json");AtomicWriteJson(slotPath,slot);
        string sessionPath=Path.Combine(output,"support-session.json");var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};var items=new JsonArray();
        for(int n=0;n<5;n++)for(int i=0;i<4;i++){state.ItemNameById[270100401+i]=SupportNames[i];items.Add(new JsonArray(270100401+i,270000000,1,1));}
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        if(session["receivedItems"]!.AsArray().Count!=20)throw new Exception("Discount/capture receipts lost");
        AtomicWriteJson(sessionPath,session);var restored=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(restored,new(),new());
        if(restored["receivedItems"]!.AsArray().Count!=20)throw new Exception("Support replay duplicated receipts");
        AtomicWriteJson(Path.Combine(output,"support-inbound.json"),BuildInbound(restored,slot,slotPath));
        void Refused(Action action){try{action();}catch(InvalidDataException){return;}throw new Exception("Invalid support state admitted");}
        foreach(string key in new[]{"seedId","slotName"}){var bad=restored.DeepClone().AsObject();bad[key]="wrong";Refused(()=>BuildInbound(bad,slot,slotPath));}
        for(int i=0;i<4;i++){
            var bad=restored.DeepClone().AsObject();bad["receivedItems"]![i]!["apItemId"]=270100007;Refused(()=>BuildInbound(bad,slot,slotPath));
            var malformed=slot.DeepClone().AsObject();malformed["unitSupportPolicy"]![SupportKeys[i]]!["cap"]=999;Refused(()=>ValidateFoundrySlotData(malformed));
        }
        var changed=slot.DeepClone().AsObject();changed["unitSupportPolicy"]!["capture"]!["cap"]=25;
        changed["unitSupportPolicy"]!["id"]="unit-support-v1:infantry_discount:1:5:10:vehicle_discount:1:5:10:aircraft_discount:1:5:10:capture:1:5:25";
        Refused(()=>LoadOrCreateSession(sessionPath,changed,false));
        var legacy=slot.DeepClone().AsObject();legacy.Remove("unitSupportPolicy");legacy["logicModel"]="generalszh-foundry-free-upgrades-v3";
        Refused(()=>LoadOrCreateSession(sessionPath,legacy,false));
        var badState=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};badState.ItemNameById[270100401]="Vehicle Discount";
        badState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100401,270000000,1,1))});
        string before=restored.ToJsonString();Refused(()=>badState.ApplyToSession(restored,new(),new()));
        if(restored.ToJsonString()!=before)throw new Exception("Bad support history mutated session");
        var disabled=slot.DeepClone().AsObject();disabled["unitSupportPolicy"]!["vehicle_discount"]!["enabled"]=false;
        disabled["unitSupportPolicy"]!["id"]=GetString(slot["unitSupportPolicy"]!.AsObject(),"id","").Replace(":vehicle_discount:1:",":vehicle_discount:0:");
        var disabledSession=LoadOrCreateSession(Path.Combine(output,"not-written-disabled.json"),disabled,false);
        var disabledState=new NetworkBridgeState(new BridgeArgs()){SlotData=disabled};disabledState.ItemNameById[270100402]="Vehicle Discount";
        disabledState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100402,270000000,1,1))});
        before=disabledSession.ToJsonString();Refused(()=>disabledState.ApplyToSession(disabledSession,new(),new()));
        if(disabledSession.ToJsonString()!=before)throw new Exception("Disabled support family mutated session");
        var combined=slot.DeepClone().AsObject();combined["workRewardPolicy"]=LoadObject(Path.Combine(output,"work-policy.json"),"Python work policy");
        combined["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=1,["step"]=500,["cap"]=4000,["id"]="starting-money-v1:500:4000"};
        combined["unitUnlockPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]="individual_general",["catalogHash"]=IndividualCatalog.Hash,["id"]="individual-units-v1:individual_general:"+IndividualCatalog.Hash};
        var exact=IndividualCatalog.Entries.First(r=>r.General==3);var comboState=new NetworkBridgeState(new BridgeArgs()){SlotData=combined};
        comboState.ItemNameById[270100006]="Progressive Starting Money";comboState.ItemNameById[270100007]="Progressive Production";comboState.ItemNameById[270100400]="Building Repairs";comboState.ItemNameById[exact.ItemId]=exact.Name;
        var comboItems=new JsonArray(new JsonArray(270100006,270000000,1,1),new JsonArray(270100007,270000000,1,1),new JsonArray(exact.ItemId,270000000,1,1),new JsonArray(270100400,270000000,1,1));
        for(int i=0;i<4;i++){comboState.ItemNameById[270100401+i]=SupportNames[i];comboItems.Add(new JsonArray(270100401+i,270000000,1,1));}
        comboState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=comboItems});
        var comboSession=LoadOrCreateSession(Path.Combine(output,"not-written-combined.json"),combined,false);comboState.ApplyToSession(comboSession,new(),new());
        string comboPath=Path.Combine(output,"combined-slot.json");AtomicWriteJson(comboPath,combined);AtomicWriteJson(Path.Combine(output,"combined-inbound.json"),BuildInbound(comboSession,combined,comboPath));
        Console.WriteLine("Python/bridge discount/capture policy, exact receipts, replay and identity controls passed.");
    }
}
