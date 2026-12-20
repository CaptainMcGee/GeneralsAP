using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestIndividualContracts(string fixture,string output) {
        var slot=LoadObject(fixture,"synthetic individual slot");
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);
        slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())
            foreach(var camp in map.Value!["clusters"]!.AsArray())
                camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        slot["unitUnlockPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]="individual_general",
            ["catalogHash"]=IndividualCatalog.Hash,["id"]="individual-units-v1:individual_general:"+IndividualCatalog.Hash};
        slot["logicModel"]="generalszh-foundry-individual-units-v1";
        ValidateFoundrySlotData(slot);
        string slotPath=Path.Combine(output,"individual-slot.json");AtomicWriteJson(slotPath,slot);
        string sessionPath=Path.Combine(output,"individual-session.json");
        var session=LoadOrCreateSession(sessionPath,slot,false);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        var rows=IndividualCatalog.Entries.Where(r=>r.General==3).Take(3).ToArray();
        if(rows.Length!=3)throw new Exception("Missing Tank catalog");
        var items=new JsonArray();foreach(var row in rows){state.ItemNameById[row.ItemId]=row.Name;items.Add(new JsonArray(row.ItemId,270000000,1,1));}
        var packet=new JsonObject{["index"]=0,["items"]=items};
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        if(session["receivedItems"]!.AsArray().Count!=3)throw new Exception("Exact units not delivered");
        AtomicWriteJson(sessionPath,session);
        var restored=LoadOrCreateSession(sessionPath,slot,false);
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(restored,new(),new());
        if(restored["receivedItems"]!.AsArray().Count!=3)throw new Exception("Receipt replay changed count");
        AtomicWriteJson(Path.Combine(output,"individual-inbound.json"),BuildInbound(restored,slot,slotPath));
        void Refused(Action action){try{action();}catch(InvalidDataException){return;}throw new Exception("Invalid individual state admitted");}
        foreach(string key in new[]{"seedId","slotName"}){
            var bad=restored.DeepClone().AsObject();bad[key]="wrong";Refused(()=>BuildInbound(bad,slot,slotPath));
        }
        var forged=restored.DeepClone().AsObject();forged["receivedItems"]![0]!["apItemId"]=270100002;
        Refused(()=>BuildInbound(forged,slot,slotPath));
        var wrong=IndividualCatalog.Entries.First(r=>r.General==4);
        forged=restored.DeepClone().AsObject();forged["receivedItems"]![0]!["apItemId"]=wrong.ItemId;forged["receivedItems"]![0]!["groupId"]=wrong.Key;
        Refused(()=>BuildInbound(forged,slot,slotPath));
        foreach(string key in new[]{"mode","id","catalogHash"}){
            var bad=slot.DeepClone().AsObject();bad["unitUnlockPolicy"]![key]="wrong";
            Refused(()=>LoadOrCreateSession(sessionPath,bad,false));
        }
        var legacy=slot.DeepClone().AsObject();legacy.Remove("unitUnlockPolicy");legacy["logicModel"]="generalszh-foundry-free-upgrades-v3";
        Refused(()=>LoadOrCreateSession(sessionPath,legacy,false));
        // Exercise every row under an appropriate selected-general seed, including
        // planes/support units that the combat-only roster intentionally excludes.
        foreach(var row in IndividualCatalog.Entries){
            var ownSlot=slot.DeepClone().AsObject();var generals=new[]{0,3,6};generals[row.General/3]=row.General;
            ownSlot["starterGenerals"]=ToJsonArray(generals);
            var ownSession=LoadOrCreateSession(Path.Combine(output,"never-created.json"),ownSlot,false);
            var ownState=new NetworkBridgeState(new BridgeArgs()){SlotData=ownSlot};ownState.ItemNameById[row.ItemId]=row.Name;
            ownState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(row.ItemId,270000000,1,1))});
            ownState.ApplyToSession(ownSession,new(),new());
            var inbound=BuildInbound(ownSession,ownSlot,slotPath);
            if(GetString(inbound["receivedItems"]![0]!.AsObject(),"groupId","")!=row.Key)throw new Exception("Wrong exact unit key");
            ownState.ItemNameById[row.ItemId]="Shared Tanks";
            string before=ownSession.ToJsonString();
            Refused(()=>ownState.ApplyToSession(ownSession,new(),new()));
            if(ownSession.ToJsonString()!=before)throw new Exception("Bad item mutated session before validation");
        }
        Console.WriteLine($"All {IndividualCatalog.Entries.Length} exact unit receipts, session replay and negative identities passed.");
    }
}
