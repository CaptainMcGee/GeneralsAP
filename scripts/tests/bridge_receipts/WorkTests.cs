using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestWorkContracts(string fixture,string output){
        var slot=LoadObject(fixture,"synthetic work slot");
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())foreach(var camp in map.Value!["clusters"]!.AsArray())
            camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        slot["workRewardPolicy"]=LoadObject(Path.Combine(output,"work-policy.json"),"Python work policy");
        slot["logicModel"]="generalszh-foundry-work-rewards-v1";ValidateFoundrySlotData(slot);
        string slotPath=Path.Combine(output,"work-slot.json");AtomicWriteJson(slotPath,slot);
        string sessionPath=Path.Combine(output,"work-session.json");var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        state.ItemNameById[270100007]="Progressive Production";state.ItemNameById[270100400]="Building Repairs";
        var items=new JsonArray();for(int i=0;i<6;i++){items.Add(new JsonArray(270100007,270000000,1,1));items.Add(new JsonArray(270100400,270000000,1,1));}
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        if(session["receivedItems"]!.AsArray().Count!=12 || GetDouble(session["sessionOptions"]!.AsObject(),"productionMultiplier",0)!=1)
            throw new Exception("Work receipts were collapsed into legacy total");
        AtomicWriteJson(sessionPath,session);var restored=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(restored,new(),new());
        if(restored["receivedItems"]!.AsArray().Count!=12)throw new Exception("Work replay changed receipts");
        AtomicWriteJson(Path.Combine(output,"work-inbound.json"),BuildInbound(restored,slot,slotPath));
        void Refused(Action action){try{action();}catch(InvalidDataException){return;}throw new Exception("Invalid work state admitted");}
        foreach(string key in new[]{"seedId","slotName"}){var bad=restored.DeepClone().AsObject();bad[key]="wrong";Refused(()=>BuildInbound(bad,slot,slotPath));}
        var forged=restored.DeepClone().AsObject();forged["receivedItems"]![0]!["apItemId"]=270100006;Refused(()=>BuildInbound(forged,slot,slotPath));
        forged=restored.DeepClone().AsObject();forged["sessionOptions"]!["productionMultiplier"]=2;Refused(()=>BuildInbound(forged,slot,slotPath));
        foreach(string key in new[]{"step","cap"}){var bad=slot.DeepClone().AsObject();bad["workRewardPolicy"]!["production"]![key]=999;Refused(()=>ValidateFoundrySlotData(bad));}
        var disabled=slot.DeepClone().AsObject();disabled["workRewardPolicy"]!["repairs"]!["enabled"]=false;
        disabled["workRewardPolicy"]!["id"]="work-rewards-v1:production:1:25:100:repairs:0:10:50";
        Refused(()=>LoadOrCreateSession(sessionPath,disabled,false));
        var disabledSession=LoadOrCreateSession(Path.Combine(output,"not-written.json"),disabled,false);
        var disabledState=new NetworkBridgeState(new BridgeArgs()){SlotData=disabled};disabledState.ItemNameById[270100400]="Building Repairs";
        disabledState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100400,270000000,1,1))});
        string before=disabledSession.ToJsonString();Refused(()=>disabledState.ApplyToSession(disabledSession,new(),new()));
        if(disabledSession.ToJsonString()!=before)throw new Exception("Bad work history changed session");
        var legacy=slot.DeepClone().AsObject();legacy.Remove("workRewardPolicy");legacy["logicModel"]="generalszh-foundry-free-upgrades-v3";
        Refused(()=>LoadOrCreateSession(sessionPath,legacy,false));
        var combined=slot.DeepClone().AsObject();
        combined["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=1,["step"]=500,["cap"]=4000,["id"]="starting-money-v1:500:4000"};
        combined["unitUnlockPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]="individual_general",["catalogHash"]=IndividualCatalog.Hash,["id"]="individual-units-v1:individual_general:"+IndividualCatalog.Hash};
        var exact=IndividualCatalog.Entries.First(r=>r.General==3);
        var combinedState=new NetworkBridgeState(new BridgeArgs()){SlotData=combined};
        combinedState.ItemNameById[270100006]="Progressive Starting Money";combinedState.ItemNameById[270100007]="Progressive Production";
        combinedState.ItemNameById[270100400]="Building Repairs";combinedState.ItemNameById[exact.ItemId]=exact.Name;
        combinedState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(
            new JsonArray(270100006,270000000,1,1),new JsonArray(270100007,270000000,1,1),
            new JsonArray(exact.ItemId,270000000,1,1),new JsonArray(270100400,270000000,1,1))});
        var combinedSession=LoadOrCreateSession(Path.Combine(output,"not-created-combined.json"),combined,false);
        combinedState.ApplyToSession(combinedSession,new(),new());
        string combinedPath=Path.Combine(output,"combined-slot.json");AtomicWriteJson(combinedPath,combined);
        AtomicWriteJson(Path.Combine(output,"combined-inbound.json"),BuildInbound(combinedSession,combined,combinedPath));
        Console.WriteLine("Python/bridge work policy, original receipts, replay, disabled families and seed/policy controls passed.");
    }
}
