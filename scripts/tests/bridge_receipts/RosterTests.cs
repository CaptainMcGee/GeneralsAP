using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    internal static void TestRosterScopes(string directory) {
        int checks=0;void Check(bool yes,string message){if(!yes)throw new Exception(message);checks++;}
        void Refuse(Action run){try{run();}catch(InvalidDataException){checks++;return;}catch(InvalidOperationException){checks++;return;}throw new Exception("Invalid scoped data admitted");}
        foreach(string file in Directory.GetFiles(directory,"slot-*.json")){
            var slot=LoadObject(file,"synthetic roster contract");ValidateFoundrySlotData(slot);checks++;
            var p=RosterScope(slot)!;bool scoped=PolicyText(p,"upgrades")=="per_general";var selected=ReadSeedStarters(slot)!;
            var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};
            var selectedResearch=RosterCatalog.ResearchItems.Where(r=>r.Scoped==scoped&&r.Generals.Any(selected.Contains)).ToArray();
            List<int> ids=new();foreach(var r in selectedResearch){state.ItemNameById[r.ItemId]=r.Name;for(int n=0;n<r.Copies;n++)ids.Add(r.ItemId);}
            if(PolicyText(p,"units")=="grouped_per_general")foreach(var r in RosterCatalog.Categories.Where(r=>selected.Contains(r.General))){state.ItemNameById[r.ItemId]=r.Name;ids.Add(r.ItemId);}
            JsonObject packet=new(){["index"]=0,["items"]=new JsonArray(ids.Select(id=>(JsonNode)new JsonArray(id,270000000,1,1)).ToArray())};
            string sessionPath=Path.Combine(directory,Path.GetFileNameWithoutExtension(file)+".session.json");
            Check(!File.Exists(sessionPath),"Test output occupied");var session=LoadOrCreateSession(sessionPath,slot,false);
            state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
            var receipts=session["receivedItems"]!.AsArray();ValidateUpgradeReceipts(receipts,slot);ValidateUnitReceipts(receipts,slot);
            Check(receipts.Count==ids.Count,"Lost scoped or progressive receipts");
            string recorded=receipts.ToJsonString();state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new HashSet<int>(),new Dictionary<int,string>());
            Check(session["receivedItems"]!.ToJsonString()==recorded,"Replayed receipt added a level");
            AtomicWriteJson(sessionPath,session);var resumed=LoadOrCreateSession(sessionPath,slot,false);
            Check(resumed["receivedItems"]!.ToJsonString()==recorded,"Reload lost research/category history");
            var inbound=BuildInbound(resumed,slot,file);
            AtomicWriteJson(Path.ChangeExtension(file,"inbound.json"),inbound);
            var stale=slot.DeepClone().AsObject();stale["rosterScopePolicy"]!["catalogHash"]=new string('0',64);Refuse(()=>ValidateFoundrySlotData(stale));
            var roster=slot.DeepClone().AsObject();roster["starterGenerals"]=new JsonArray(0,0,3);Refuse(()=>ValidateFoundrySlotData(roster));
            var changed=slot.DeepClone().AsObject();changed["rosterScopePolicy"]!["upgrades"]=scoped?"shared":"per_general";
            changed["upgradePolicy"]!["scope"]=scoped?"shared":"per_general";
            Refuse(()=>LoadOrCreateSession(sessionPath,changed,false));
            var bad=receipts.DeepClone().AsArray();bad[0]!["apItemId"]=-1;Refuse(()=>ValidateUpgradeReceipts(bad,slot));
            var order=receipts.DeepClone().AsArray();var two=order.FirstOrDefault(n=>GetString(n!.AsObject(),"groupId","").EndsWith(".level2",StringComparison.Ordinal));
            if(two is not null){var r=two.DeepClone();Refuse(()=>ValidateUpgradeReceipts(new JsonArray(r),slot));}
            var extra=slot.DeepClone().AsObject();extra["logicModel"]="generalszh-foundry-v1";Refuse(()=>ValidateFoundrySlotData(extra));
        }
        Check(checks>100,"Scope matrix did not execute");Console.WriteLine($"PASS {checks} offline roster/receipt checks; no network or game");
    }
}
