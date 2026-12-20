using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestMoneyContracts(string fixture,string output) {
        var slot=LoadObject(fixture,"synthetic money slot");
        // Transport-only fixture uses the reader's own compiled profile, not a
        // claim that historical combat evidence qualifies today's tuning.
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);
        slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())
            foreach(var camp in map.Value!["clusters"]!.AsArray())
                camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        slot["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=1,["step"]=500,["cap"]=4000,["id"]="starting-money-v1:500:4000"};
        slot["logicModel"]="generalszh-foundry-money-v1";
        ValidateFoundrySlotData(slot);
        string slotPath=Path.Combine(output,"money-slot.json"); AtomicWriteJson(slotPath,slot);
        string sessionPath=Path.Combine(output,"money-session.json");
        var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        state.ItemNameById[270100006]="Progressive Starting Money";
        var packet=new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100006,270000000,1,1),new JsonArray(270100006,270000001,1,1))};
        state.ApplyReceivedItemsPacket(packet); state.ApplyToSession(session,new(),new());
        if(session["receivedItems"]!.AsArray().Count!=2 || GetInt(session["sessionOptions"]!.AsObject(),"startingCashBonus",-1)!=0) throw new Exception("Money transport/floor conflict");
        AtomicWriteJson(sessionPath,session);
        var restored=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyReceivedItemsPacket(packet); state.ApplyToSession(restored,new(),new());
        if(restored["receivedItems"]!.AsArray().Count!=2) throw new Exception("Money replay duplicated receipts");
        AtomicWriteJson(Path.Combine(output,"money-inbound.json"),BuildInbound(restored,slot,slotPath));
        foreach(string key in new[]{"seedId","slotName"}) {
            var badSession=restored.DeepClone().AsObject();badSession[key]="wrong";
            bool rejected=false;try{BuildInbound(badSession,slot,slotPath);}catch(InvalidDataException){rejected=true;}
            if(!rejected)throw new Exception("Money identity mismatch admitted");
        }
        var forged=restored.DeepClone().AsObject();forged["receivedItems"]![0]!["apItemId"]=270100007;
        bool invalidItem=false;try{BuildInbound(forged,slot,slotPath);}catch(InvalidDataException){invalidItem=true;}
        if(!invalidItem)throw new Exception("Forged money item admitted");
        var changed=slot.DeepClone().AsObject();changed["startingMoneyPolicy"]!["step"]=750;changed["startingMoneyPolicy"]!["id"]="starting-money-v1:750:4000";
        bool refused=false;try{LoadOrCreateSession(sessionPath,changed,false);}catch(InvalidDataException){refused=true;}
        if(!refused)throw new Exception("Policy replacement admitted");
        Console.WriteLine("Money transport, exact sequences, session reload/replay and policy replacement checks passed.");
    }
}
