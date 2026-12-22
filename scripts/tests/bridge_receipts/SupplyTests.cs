using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static void TestSupplyV2(JsonObject baseSlot,string output){
        int checks=0;void Check(bool ok){checks++;if(!ok)throw new Exception("Supply v2 check "+checks);}
        void Refused(Action action){checks++;try{action();}catch(InvalidDataException){return;}throw new Exception("Supply v2 invalid input accepted "+checks);}
        JsonObject Policy(int step=5,int cap=30,int boxes=40,int reserve=80)=>new(){["schemaVersion"]=2,["id"]=$"supply-economy-v2:{step}:{cap}:{boxes}:{reserve}",["yieldStepPercent"]=step,["yieldCapPercent"]=cap,["reserveBoxes"]=boxes,["reserveCapBoxes"]=reserve};
        var slot=baseSlot.DeepClone().AsObject();slot["supplyEconomyPolicy"]=Policy();slot["logicModel"]="generalszh-foundry-supply-economy-v2";
        slot["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=2,["id"]="starting-money-v2:500:15000:5000:1",["step"]=500,["cap"]=15000,["initialCash"]=5000,["rewardsEnabled"]=true};ValidateFoundrySlotData(slot);checks++;
        foreach(int step in new[]{5,10,15})foreach(int cap in new[]{0,5,10,15,20,25,30})foreach(int boxes in new[]{20,40,80})foreach(int reserve in new[]{0,1,79,80,160}){
            var candidate=slot.DeepClone().AsObject();candidate["supplyEconomyPolicy"]=Policy(step,cap,boxes,reserve);ValidateFoundrySlotData(candidate);checks++;
        }
        foreach(var change in new (string,int)[]{("schemaVersion",3),("yieldStepPercent",0),("yieldStepPercent",6),("yieldStepPercent",20),("yieldCapPercent",1),("yieldCapPercent",35),("reserveBoxes",19),("reserveBoxes",81),("reserveCapBoxes",-1),("reserveCapBoxes",161)}){
            var bad=slot.DeepClone().AsObject();bad["supplyEconomyPolicy"]![change.Item1]=change.Item2;Refused(()=>ValidateFoundrySlotData(bad));
        }
        foreach(string field in new[]{"schemaVersion","yieldStepPercent","yieldCapPercent","reserveBoxes","reserveCapBoxes"})foreach(JsonNode value in new JsonNode[]{JsonValue.Create(true)!,JsonValue.Create("5")!}){
            var bad=slot.DeepClone().AsObject();bad["supplyEconomyPolicy"]![field]=value.DeepClone();Refused(()=>ValidateFoundrySlotData(bad));
        }
        string path=Path.Combine(output,"v2-session.json"),slotPath=Path.Combine(output,"v2-slot.json");AtomicWriteJson(slotPath,slot);
        var session=LoadOrCreateSession(path,slot,true);var items=new JsonArray();var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
        for(int i=0;i<2;i++){state.ItemNameById[270100407+i]=SupplyNames[i];for(int n=0;n<10;n++)items.Add(new JsonArray(270100407+i,1,1,1));}
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());Check(session["receivedItems"]!.AsArray().Count==20);
        AtomicWriteJson(path,session);session=LoadOrCreateSession(path,slot,false);var inbound=BuildInbound(session,slot,slotPath);Check(JsonNode.DeepEquals(slot["supplyEconomyPolicy"],inbound["supplyEconomyPolicy"]));
        foreach(var policy in new[]{Policy(10,30,40,80),Policy(5,25,40,80),Policy(5,30,41,80),Policy(5,30,40,81),baseSlot["supplyEconomyPolicy"]!.AsObject()}){
            var changed=slot.DeepClone().AsObject();changed["supplyEconomyPolicy"]=policy.DeepClone();Refused(()=>LoadOrCreateSession(path,changed,false));Refused(()=>BuildInbound(session,changed,slotPath));
        }
        for(int i=0;i<2;i++){
            var disabled=slot.DeepClone().AsObject();disabled["supplyEconomyPolicy"]=i==0?Policy(cap:0):Policy(reserve:0);ValidateFoundrySlotData(disabled);checks++;
            var receipt=new JsonArray(new JsonObject{["sequence"]=0,["kind"]="grant_supply",["groupId"]=SupplyKeys[i],["apItemId"]=270100407+i});Refused(()=>ValidateSupplyReceipts(receipt,disabled));
            var clean=LoadOrCreateSession(Path.Combine(output,"unwritten-v2.json"),disabled,true);string before=clean.ToJsonString();var badState=new NetworkBridgeState(new BridgeArgs()){SlotData=disabled};badState.ItemNameById[270100407+i]=SupplyNames[i];
            badState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270100407+i,1,1,1))});Refused(()=>badState.ApplyToSession(clean,new(),new()));Check(before==clean.ToJsonString());
        }
        var cash=slot["startingMoneyPolicy"]!.AsObject();cash["cap"]=30000;cash["id"]="starting-money-v2:500:30000:5000:1";ValidateFoundrySlotData(slot);checks++;
        cash["cap"]=30001;cash["id"]="starting-money-v2:500:30001:5000:1";Refused(()=>MoneyPolicyId(slot));
        var wrongModel=baseSlot.DeepClone().AsObject();wrongModel["logicModel"]="generalszh-foundry-supply-economy-v2";Refused(()=>ValidateFoundrySlotData(wrongModel));
        Console.WriteLine($"PASS: {checks} v2 bounds, partial-cap policies, disabled families, retained excess receipts, restore binding, model and 30k wallet-cap checks");
    }
    internal static void TestExportedSupply(string fixture,string output){
        var slot=LoadObject(fixture,"actual Python supply export");string original=slot.ToJsonString();
        ValidateFoundrySlotData(slot);var mapping=BuildRuntimeKeyMap(slot);
        if(GetString(slot,"combatProfileHash","")!=CompiledFoundryProfile.Hash || mapping.Keys.Count(k=>k.StartsWith("cluster."))!=24)throw new Exception("Actual profile/24 roots mismatch");
        string path=Path.Combine(output,"actual-export-session.json");var session=LoadOrCreateSession(path,slot,true);
        var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};var items=new JsonArray();
        var policy=slot["supplyEconomyPolicy"]!.AsObject();bool v2=GetInt(policy,"schemaVersion",0)==2;
        for(int i=0;i<2;i++){
            int step=GetInt(policy,i==0?"yieldStepPercent":"reserveBoxes",1),cap=GetInt(policy,i==0?"yieldCapPercent":"reserveCapBoxes",0);
            int copies=v2?(cap+step-1)/step:2;state.ItemNameById[270100407+i]=SupplyNames[i];for(int n=0;n<copies;n++)items.Add(new JsonArray(270100407+i,1,1,1));
        }
        var money=slot["startingMoneyPolicy"]!.AsObject();int cashCopies=v2?(GetInt(money,"cap",0)+GetInt(money,"step",1)-1)/GetInt(money,"step",1):24;
        state.ItemNameById[270100006]="Progressive Starting Money";for(int n=0;n<cashCopies;n++)items.Add(new JsonArray(270100006,1,1,1));
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        AtomicWriteJson(path,session);session=LoadOrCreateSession(path,slot,false);string before=session.ToJsonString();
        state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        var reconnect=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};reconnect.ApplyToSession(session,new(),new());
        if(before!=session.ToJsonString() || session["receivedItems"]!.AsArray().Count!=items.Count)throw new Exception("Actual export replay/read/reconnect changed receipts");
        var inbound=BuildInbound(session,slot,fixture);
        foreach(string field in new[]{"supplyEconomyPolicy","startingMoneyPolicy","missionEntryPolicy"})if(!JsonNode.DeepEquals(slot[field],inbound[field]))throw new Exception("Actual export field lost: "+field);
        if(slot.ToJsonString()!=original || ToStringSet(session["completedChecks"]).Count!=0 || GetInt(inbound["sessionOptions"]!.AsObject(),"startingCashBonus",-1)!=0)throw new Exception("Actual export source/check/wallet contamination");
        AtomicWriteJson(Path.Combine(output,"actual-export-inbound.json"),inbound);
        var bad=slot.DeepClone().AsObject();bad["combatProfileHash"]="wrong";try{ValidateFoundrySlotData(bad);throw new Exception("Wrong profile admitted");}catch(InvalidDataException){}
        Console.WriteLine($"PASS: untouched Python export: {mapping.Count} locations, 24 Tank roots, chosen profile {CompiledFoundryProfile.Hash}, exact entry/cash/supply policies, {items.Count} synthetic AP receipts retained, read/replay/reconnect, no completed checks; wrong-profile control refused");
    }
    internal static void TestSupplyContracts(string fixture,string output){
        int checks=0;
        void Check(bool ok){checks++;if(!ok)throw new Exception("Supply check "+checks);}
        void Refused(Action action){checks++;try{action();}catch(InvalidDataException){return;}throw new Exception("Supply invalid input accepted "+checks);}
        var slot=LoadObject(fixture,"synthetic supply fixture");
        if(slot["rosterScopePolicy"] is JsonObject roster){roster["catalogHash"]=RosterCatalog.Hash;slot["upgradePolicy"]!["catalogHash"]=RosterCatalog.Hash;}
        slot["combatProfile"]=JsonNode.Parse(CompiledFoundryProfile.Json);slot["combatProfileHash"]=CompiledFoundryProfile.Hash;
        foreach(var map in slot["maps"]!.AsObject())foreach(var camp in map.Value!["clusters"]!.AsArray())
            camp!["tierScaling"]=slot["combatProfile"]!["scaling"]!["gameDifficulty"]!["medium"]![camp["tier"]!.GetValue<string>()]!.DeepClone();
        var legacySlot=slot.DeepClone().AsObject();legacySlot.Remove("supplyEconomyPolicy");
        if(legacySlot["startingMoneyPolicy"] is JsonObject cash && GetInt(cash,"cap",0)>6000){
            cash["cap"]=6000;int step=GetInt(cash,"step",500);
            cash["id"]=GetInt(cash,"schemaVersion",0)==1?$"starting-money-v1:{step}:6000":$"starting-money-v2:{step}:6000:{GetInt(cash,"initialCash",0)}:{(cash["rewardsEnabled"]!.GetValue<bool>()?1:0)}";
        }
        string oldModel=FoundryModel(legacySlot);legacySlot["logicModel"]=oldModel;
        slot["supplyEconomyPolicy"]=new JsonObject{["schemaVersion"]=1,["id"]="supply-economy-v1",["yieldStepPercent"]=10,["yieldCopies"]=2,["reserveBoxes"]=40,["reserveCopies"]=2};
        foreach(string field in new[]{"workRewardPolicy","unitSupportPolicy"})if(!slot.ContainsKey(field))throw new InvalidDataException("Supply test needs current permanent-reward fixture: "+field);
        slot["logicModel"]="generalszh-foundry-supply-economy-v1";ValidateFoundrySlotData(slot);checks++;
        var policy=slot["supplyEconomyPolicy"]!.AsObject();
        foreach(string field in new[]{"workRewardPolicy","unitSupportPolicy"}){var bad=slot.DeepClone().AsObject();bad.Remove(field);Refused(()=>ValidateFoundrySlotData(bad));}
        foreach(var pair in policy){var bad=slot.DeepClone().AsObject();bad["supplyEconomyPolicy"]![pair.Key]=null;Refused(()=>ValidateFoundrySlotData(bad));}
        var extra=slot.DeepClone().AsObject();extra["supplyEconomyPolicy"]!["extra"]=0;Refused(()=>ValidateFoundrySlotData(extra));
        foreach(JsonNode n in new JsonNode[]{JsonValue.Create(true)!,JsonValue.Create("10")!,JsonValue.Create(11)!}){var bad=slot.DeepClone().AsObject();bad["supplyEconomyPolicy"]!["yieldStepPercent"]=n.DeepClone();Refused(()=>ValidateFoundrySlotData(bad));}
        var richer=slot.DeepClone().AsObject();
        richer["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=2,["id"]="starting-money-v2:500:8500:5000:1",["step"]=500,["cap"]=8500,["initialCash"]=5000,["rewardsEnabled"]=true};
        Check(MoneyPolicyId(richer)=="starting-money-v2:500:8500:5000:1");
        ValidateFoundrySlotData(richer);checks++;
        richer["startingMoneyPolicy"]!["cap"]=12000;richer["startingMoneyPolicy"]!["id"]="starting-money-v2:500:12000:5000:1";ValidateFoundrySlotData(richer);checks++;
        richer.Remove("supplyEconomyPolicy");Refused(()=>MoneyPolicyId(richer));
        richer["supplyEconomyPolicy"]=policy.DeepClone();richer["startingMoneyPolicy"]!["cap"]=12001;Refused(()=>MoneyPolicyId(richer));
        string path=Path.Combine(output,"supply-session.json"), slotPath=Path.Combine(output,"supply-slot.json");
        AtomicWriteJson(slotPath,slot);var session=LoadOrCreateSession(path,slot,false);
        NetworkBridgeState State(JsonObject s){var state=new NetworkBridgeState(new BridgeArgs()){SlotData=s};for(int i=0;i<2;i++)state.ItemNameById[270100407+i]=SupplyNames[i];return state;}
        var state=State(slot);var items=new JsonArray();for(int n=0;n<4;n++)for(int i=0;i<2;i++)items.Add(new JsonArray(270100407+i,270000000,1,1));
        var walletSlot=slot.DeepClone().AsObject();walletSlot["startingMoneyPolicy"]=new JsonObject{["schemaVersion"]=2,["id"]="starting-money-v2:500:8500:5000:1",["step"]=500,["cap"]=8500,["initialCash"]=5000,["rewardsEnabled"]=true};
        ValidateFoundrySlotData(walletSlot);
        var walletSession=LoadOrCreateSession(Path.Combine(output,"unwritten-wallet.json"),walletSlot,false);var walletState=State(walletSlot);walletState.ItemNameById[270100006]="Progressive Starting Money";
        var moneyItems=new JsonArray();for(int i=0;i<24;i++)moneyItems.Add(new JsonArray(270100006,270000000,1,1));
        walletState.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=moneyItems});walletState.ApplyToSession(walletSession,new(),new());
        var walletInbound=BuildInbound(walletSession,walletSlot,slotPath);Check(walletInbound["receivedItems"]!.AsArray().Count==24);Check(walletInbound["sessionOptions"]!["startingCashBonus"]!.GetValue<int>()==0);
        var packet=new JsonObject{["index"]=0,["items"]=items};state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
        Check(session["receivedItems"]!.AsArray().Count==8); // Original excess receipts retained, native owns saturation.
        ValidateSupplyReceipts(session["receivedItems"]!.AsArray(),slot);
        AtomicWriteJson(path,session);session=LoadOrCreateSession(path,slot,false);
        string before=session.ToJsonString();state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());Check(before==session.ToJsonString());
        State(slot).ApplyToSession(session,new(),new());Check(before==session.ToJsonString());
        var inbound=BuildInbound(session,slot,slotPath);Check(JsonNode.DeepEquals(inbound["supplyEconomyPolicy"],policy));Check(inbound["receivedItems"]!.AsArray().Count==8);
        foreach(string field in new[]{"apItemId","kind","groupId"}){var bad=session.DeepClone().AsObject();bad["receivedItems"]![0]![field]=field=="apItemId"?JsonValue.Create(270100408):JsonValue.Create("bad");Refused(()=>BuildInbound(bad,slot,slotPath));AtomicWriteJson(path,bad);Refused(()=>LoadOrCreateSession(path,slot,false));}
        AtomicWriteJson(path,session);
        foreach(string field in new[]{"seedId","slotName"}){var bad=session.DeepClone().AsObject();bad[field]="wrong";Refused(()=>BuildInbound(bad,slot,slotPath));}
        var absent=legacySlot;ValidateFoundrySlotData(absent);
        Refused(()=>LoadOrCreateSession(path,absent,false));Refused(()=>BuildInbound(session,absent,slotPath));
        foreach(var s in new[]{slot,absent}){var badState=State(s);badState.ItemNameById[270100407]="Progressive Supply Reserve";badState.ApplyReceivedItemsPacket(packet);var clean=LoadOrCreateSession(Path.Combine(output,"unwritten.json"),s,false);before=clean.ToJsonString();Refused(()=>badState.ApplyToSession(clean,new(),new()));Check(before==clean.ToJsonString());}
        var legacy=LoadOrCreateSession(Path.Combine(output,"unwritten-legacy.json"),absent,false);ApplySeedStarters(legacy,absent);Check(!legacy.ContainsKey("supplyEconomyPolicy"));Check(!BuildInbound(legacy,absent,slotPath).ContainsKey("supplyEconomyPolicy"));
        Console.WriteLine($"PASS: {checks} supply policy, item binding, original receipts, session/read/inbound, replay/reconnect, atomic rejection and legacy compatibility checks");
        TestSupplyV2(slot,output);
    }
}
