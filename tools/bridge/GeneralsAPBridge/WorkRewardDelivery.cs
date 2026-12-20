using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static string WorkPolicyId(JsonObject doc) {
        if(!doc.ContainsKey("workRewardPolicy"))return "";
        if(doc["workRewardPolicy"] is not JsonObject p || p.Count!=4 || p["schemaVersion"] is not JsonValue v
            || !v.TryGetValue<int>(out int version) || version!=1)throw new InvalidDataException("Invalid work reward policy");
        string ReadFamily(string key,int stepLow,int stepHigh,int capLow,int capHigh){
            if(p[key] is not JsonObject f || f.Count!=3 || f["enabled"] is not JsonValue e || !e.TryGetValue<bool>(out bool enabled)
                || f["step"] is not JsonValue s || !s.TryGetValue<int>(out int step) || step<stepLow || step>stepHigh
                || f["cap"] is not JsonValue c || !c.TryGetValue<int>(out int cap) || cap<capLow || cap>capHigh)
                throw new InvalidDataException("Invalid bounded work reward family");
            return $"{key}:{(enabled?1:0)}:{step}:{cap}";
        }
        string id="work-rewards-v1:"+ReadFamily("production",10,25,50,150)+":"+ReadFamily("repairs",5,10,25,50);
        if(GetString(p,"id","")!=id)throw new InvalidDataException("Work reward policy identity mismatch");
        return id;
    }
    private static bool WorkFamilyEnabled(JsonObject doc,string key) => WorkPolicyId(doc).Length>0 && doc["workRewardPolicy"]![key]!["enabled"]!.GetValue<bool>();
    private static void ValidateWorkReceipts(JsonArray receipts,JsonObject slot){
        foreach(var node in receipts){
            var r=AsObject(node,"work receipt");if(GetString(r,"kind","")!="grant_work")continue;
            string key=GetString(r,"groupId","");
            if(key is not ("production" or "repairs") || !WorkFamilyEnabled(slot,key)
                || GetInt(r,"apItemId",-1)!=(key=="production"?270100007:270100400))
                throw new InvalidDataException("Work receipt does not match policy/item");
        }
    }
}
