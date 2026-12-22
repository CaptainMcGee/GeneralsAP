using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestSharedCashContracts(string fixture,string output){
        TestPoolContracts(fixture,output);
        var slot=LoadObject(fixture,"actual AP shared/custom export");
        var session=LoadObject(Path.Combine(output,"pool-session.json"),"shared session");
        string before=session.ToJsonString();
        void Refused(Action action){try{action();}catch(InvalidDataException){return;}throw new Exception("Invalid shared/cash state admitted");}
        if(!SharedUnits(slot)||GetInt(slot["startingMoneyPolicy"]!.AsObject(),"initialCash",-1)!=2500)
            throw new Exception("Actual AP shared/custom fields missing");
        foreach(string field in new[]{"initialCash","rewardsEnabled","step","cap","schemaVersion","id"}){
            var bad=slot.DeepClone().AsObject();bad["startingMoneyPolicy"]![field]=false;
            Refused(()=>ValidateFoundrySlotData(bad));
        }
        foreach(string field in new[]{"catalogHash","mode","schemaVersion","id"}){
            var bad=slot.DeepClone().AsObject();bad["unitUnlockPolicy"]![field]="bad";
            Refused(()=>ValidateFoundrySlotData(bad));
        }
        var replacement=slot.DeepClone().AsObject();replacement["startingMoneyPolicy"]!["initialCash"]=3000;
        replacement["startingMoneyPolicy"]!["id"]="starting-money-v2:500:4000:3000:1";
        Refused(()=>LoadOrCreateSession(Path.Combine(output,"pool-session.json"),replacement,false));
        var exactPolicy=slot.DeepClone().AsObject();
        exactPolicy["unitUnlockPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]="individual_general",["catalogHash"]=IndividualCatalog.Hash,
            ["id"]="individual-units-v1:individual_general:"+IndividualCatalog.Hash};
        Refused(()=>LoadOrCreateSession(Path.Combine(output,"pool-session.json"),exactPolicy,false));
        var wrong=session.DeepClone().AsObject();wrong["seedId"]="wrong";Refused(()=>BuildInbound(wrong,slot,fixture));
        foreach(var row in SharedCatalog.Entries){
            foreach(string key in row.Members){
                var member=IndividualCatalog.Entries.Single(r=>r.Key==key);
                var own=slot.DeepClone().AsObject();var generals=new[]{0,3,6};generals[member.General/3]=member.General;
                own["starterGenerals"]=ToJsonArray(generals);
                var saved=LoadOrCreateSession(Path.Combine(output,"not-written.json"),own,false);
                var state=new NetworkBridgeState(new BridgeArgs()){SlotData=own};state.ItemNameById[row.ItemId]=row.Name;
                state.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(row.ItemId,270000000,1,1))});
                state.ApplyToSession(saved,new(),new());var inbound=BuildInbound(saved,own,fixture);
                if(GetString(inbound["receivedItems"]![0]!.AsObject(),"groupId","")!=row.Key)throw new Exception("Shared member mapping lost");
                // Exact-mode receipts must not be reinterpreted as shared items.
                saved["receivedItems"]![0]!["groupId"]=member.Key;saved["receivedItems"]![0]!["apItemId"]=member.ItemId;
                Refused(()=>BuildInbound(saved,own,fixture));
            }
        }
        foreach(bool enabled in new[]{false,true})foreach(int amount in new[]{1000,2500,10000}){
            var own=slot.DeepClone().AsObject();var money=own["startingMoneyPolicy"]!.AsObject();
            money["initialCash"]=amount;money["rewardsEnabled"]=enabled;money["id"]=$"starting-money-v2:500:4000:{amount}:{(enabled?1:0)}";
            ValidateFoundrySlotData(own);
            var saved=LoadOrCreateSession(Path.Combine(output,"not-written-money.json"),own,false);
            var state=new NetworkBridgeState(new BridgeArgs()){SlotData=own};state.ItemNameById[270100006]="Progressive Starting Money";
            state.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100006,270000000,1,1))});
            string prior=saved.ToJsonString();
            if(enabled){state.ApplyToSession(saved,new(),new());BuildInbound(saved,own,fixture);}
            else{Refused(()=>state.ApplyToSession(saved,new(),new()));if(prior!=saved.ToJsonString())throw new Exception("Disabled money changed session");}
        }
        if(before!=LoadObject(Path.Combine(output,"pool-session.json"),"preserved session").ToJsonString())throw new Exception("Negative checks changed saved session");
        var unitsOnly=slot.DeepClone().AsObject();
        foreach(string field in new[]{"startingMoneyPolicy","workRewardPolicy","unitSupportPolicy","trapPolicy"})unitsOnly.Remove(field);
        ValidateFoundrySlotData(unitsOnly);
        string unitDir=Path.Combine(output,"shared-owned");Directory.CreateDirectory(unitDir);
        string unitSlotPath=Path.Combine(unitDir,"individual-slot.json");AtomicWriteJson(unitSlotPath,unitsOnly);
        var unitSession=LoadOrCreateSession(Path.Combine(unitDir,"individual-session.json"),unitsOnly,false);
        var unitState=new NetworkBridgeState(new BridgeArgs()){SlotData=unitsOnly};var unitItems=new JsonArray();
        foreach(var row in SharedCatalog.Entries.Where(r=>IndividualCatalog.Entries.Any(e=>e.General==3&&r.Members.Contains(e.Key))).Take(3)){
            unitState.ItemNameById[row.ItemId]=row.Name;unitItems.Add(new JsonArray(row.ItemId,270000000,1,1));
        }
        unitState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=unitItems});unitState.ApplyToSession(unitSession,new(),new());
        AtomicWriteJson(Path.Combine(unitDir,"individual-session.json"),unitSession);
        AtomicWriteJson(Path.Combine(unitDir,"individual-inbound.json"),BuildInbound(unitSession,unitsOnly,unitSlotPath));
        Console.WriteLine($"All {SharedCatalog.Entries.Length} shared items/all exact members, custom cash bounds, disabled rewards, replacement and legacy negative controls passed.");
    }
}
