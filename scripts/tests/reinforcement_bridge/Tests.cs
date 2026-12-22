using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static class ReinforcementTestEntry {
    public static void Main(string[] args){if(args.Length!=1)throw new Exception("Explicit fixture directory required");Program.TestReinforcements(args[0]);}
}
internal static partial class Program {
    internal static void TestReinforcements(string directory){
        int checks=0;void Check(bool yes,string message){if(!yes)throw new Exception(message);checks++;}
        void Refuse(Action action){try{action();}catch(InvalidDataException){checks++;return;}catch(InvalidOperationException){checks++;return;}throw new Exception("Invalid reinforcement accepted");}
        foreach(string path in Directory.GetFiles(directory,"slot-*.json")){
            var slot=LoadObject(path,"synthetic reinforcement slot");ValidateFoundrySlotData(slot);checks++;
            var selected=ReadSeedStarters(slot)!;
            var network=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
            List<int> ids=new();
            foreach(var row in ReinforcementCatalog.Entries){
                network.ItemNameById[row.ItemId]=row.Name;
                for(int n=0;n<ReinforcementLimit(slot,row.Key);n++)ids.Add(row.ItemId);
            }
            string sessionPath=Path.ChangeExtension(path,"session.json");
            var session=LoadOrCreateSession(sessionPath,slot,false);
            var packet=new JsonObject{["index"]=0,["items"]=new JsonArray(ids.Select(id=>(JsonNode)new JsonArray(id,270000000,1,1)).ToArray())};
            network.ApplyReceivedItemsPacket(packet);network.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
            var receipts=session["receivedItems"]!.AsArray();Check(receipts.Count==ids.Count,"Missing reinforcements");
            foreach(var receipt in receipts.OfType<JsonObject>()){
                var row=ReinforcementCatalog.Entries.Single(r=>r.Key==GetString(receipt,"groupId",""));
                Check(GetString(receipt,"itemName","")==row.Name,"Missing human reward name");
                Check(GetInt(receipt,"sourcePlayer",-1)==1&&GetInt(receipt,"sourceLocationId",-1)==270000000,"Lost AP reward origin");
            }
            ValidateReinforcementReceipts(receipts,slot);checks++;
            string before=receipts.ToJsonString();
            network.ApplyReceivedItemsPacket(packet);network.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
            Check(before==session["receivedItems"]!.ToJsonString(),"Replay added starting troops");
            AtomicWriteJson(sessionPath,session);session=LoadOrCreateSession(sessionPath,slot,false);
            Check(before==session["receivedItems"]!.ToJsonString(),"Reload changed ownership");
            var inbound=BuildInbound(session,slot,path);AtomicWriteJson(Path.ChangeExtension(path,"inbound.json"),inbound);
            Check(JsonNode.DeepEquals(slot["reinforcementPolicy"],inbound["reinforcementPolicy"]),"Policy lost on native path");
            var bad=slot.DeepClone().AsObject();bad["logicModel"]="generalszh-foundry-roster-scope-v1";Refuse(()=>ValidateFoundrySlotData(bad));
            bad=slot.DeepClone().AsObject();bad["reinforcementPolicy"]!["catalogHash"]=new string('0',64);Refuse(()=>ValidateFoundrySlotData(bad));
            bad=slot.DeepClone().AsObject();bad.Remove("reinforcementPolicy");Refuse(()=>LoadOrCreateSession(sessionPath,bad,false));
            var altered=receipts.DeepClone().AsArray();altered[0]!["apItemId"]=-1;Refuse(()=>ValidateReinforcementReceipts(altered,slot));
            altered=receipts.DeepClone().AsArray();altered.Add(receipts[0]!.DeepClone());Refuse(()=>ValidateReinforcementReceipts(altered,slot));
            var excess=receipts.DeepClone().AsArray();var extra=receipts[0]!.DeepClone().AsObject();extra["sequence"]=10000;excess.Add(extra);Refuse(()=>ValidateReinforcementReceipts(excess,slot));
            if(selected.Count==3){var foreign=ReinforcementCatalog.Entries.First(r=>!selected.Contains(r.General));
                var wrong=new JsonArray(new JsonObject{["sequence"]=0,["kind"]="grant_reinforcement",["groupId"]=foreign.Key,["apItemId"]=foreign.ItemId});Refuse(()=>ValidateReinforcementReceipts(wrong,slot));}
        }
        Check(checks>100,"Missing option matrix");Console.WriteLine($"PASS {checks} actual offline bridge reinforcement checks; no network or game");
    }
}
