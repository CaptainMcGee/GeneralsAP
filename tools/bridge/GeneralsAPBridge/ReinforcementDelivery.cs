using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static string ReinforcementPolicyId(JsonObject doc) {
        if(!doc.ContainsKey("reinforcementPolicy"))return "";
        if(doc["reinforcementPolicy"] is not JsonObject p||p.Count!=4||GetInt(p,"schemaVersion",-1)!=1
            ||PolicyText(p,"catalogHash")!=ReinforcementCatalog.Hash||p["counts"] is not JsonArray counts
            ||counts.Count!=ReinforcementCatalog.Entries.Length)throw new InvalidDataException("Unsupported reinforcement policy");
        string suffix="";int total=0;
        for(int i=0;i<counts.Count;i++){
            if(counts[i] is not JsonValue v||!v.TryGetValue<int>(out int n)||n<0||n>ReinforcementCatalog.Entries[i].Copies)
                throw new InvalidDataException("Invalid reinforcement limit");
            suffix+=n.ToString(System.Globalization.CultureInfo.InvariantCulture);total+=n;
        }
        string id="reinforcements-v1:"+ReinforcementCatalog.Hash+":"+suffix;
        if(total==0||PolicyText(p,"id")!=id)throw new InvalidDataException("Reinforcement identity mismatch");
        return id;
    }
    private static int ReinforcementLimit(JsonObject doc,string key){
        if(ReinforcementPolicyId(doc).Length==0)return 0;
        int i=Array.FindIndex(ReinforcementCatalog.Entries,r=>r.Key==key);
        return i<0?0:doc["reinforcementPolicy"]!["counts"]![i]!.GetValue<int>();
    }
    private static void ValidateReinforcementSelection(JsonObject slot){
        if(ReinforcementPolicyId(slot).Length==0)return;
        var selected=ReadSeedStarters(slot)??throw new InvalidDataException("Reinforcements need selected generals");
        foreach(var r in ReinforcementCatalog.Entries)
            if(ReinforcementLimit(slot,r.Key)>0&&!selected.Contains(r.General))throw new InvalidDataException("Wrong-general reinforcement policy");
    }
    private static void ValidateReinforcementReceipts(JsonArray receipts,JsonObject slot){
        ValidateReinforcementSelection(slot);Dictionary<string,int> copies=new();HashSet<int> sequences=new();
        foreach(var node in receipts){
            var receipt=AsObject(node,"reinforcement receipt");int sequence=GetInt(receipt,"sequence",-1);
            if(sequence<0||!sequences.Add(sequence))throw new InvalidDataException("Invalid or duplicate receipt sequence");
            if(GetString(receipt,"kind","")!="grant_reinforcement")continue;
            string key=GetString(receipt,"groupId","");
            var row=ReinforcementCatalog.Entries.SingleOrDefault(r=>r.Key==key);
            copies[key]=copies.GetValueOrDefault(key)+1;
            if(row is null||GetInt(receipt,"apItemId",-1)!=row.ItemId||copies[key]>ReinforcementLimit(slot,key))
                throw new InvalidDataException("Reinforcement outside seed or copy limit");
        }
    }
}
