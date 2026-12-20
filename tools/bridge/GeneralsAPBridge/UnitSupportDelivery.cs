using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static readonly string[] SupportKeys={"infantry_discount","vehicle_discount","aircraft_discount","capture"};
    private static readonly string[] SupportNames={"Infantry Discount","Vehicle Discount","Aircraft Discount","Capture Training"};
    private static string SupportPolicyId(JsonObject doc){
        if(!doc.ContainsKey("unitSupportPolicy"))return "";
        if(doc["unitSupportPolicy"] is not JsonObject p||p.Count!=6||p["schemaVersion"] is not JsonValue v||!v.TryGetValue<int>(out int n)||n!=1)
            throw new InvalidDataException("Invalid unit support policy");
        string id="unit-support-v1";
        for(int i=0;i<4;i++){
            if(p[SupportKeys[i]] is not JsonObject f||f.Count!=3||f["enabled"] is not JsonValue e||!e.TryGetValue<bool>(out bool enabled)
                ||f["step"] is not JsonValue s||!s.TryGetValue<int>(out int step)||step<(i==3?5:2)||step>(i==3?10:5)
                ||f["cap"] is not JsonValue c||!c.TryGetValue<int>(out int cap)||cap<(i==3?20:5)||cap>(i==3?25:10))
                throw new InvalidDataException("Invalid bounded unit discount/capture family");
            id+=$":{SupportKeys[i]}:{(enabled?1:0)}:{step}:{cap}";
        }
        if(GetString(p,"id","")!=id)throw new InvalidDataException("Unit support policy identity mismatch");return id;
    }
    private static bool SupportEnabled(JsonObject doc,int i)=>SupportPolicyId(doc).Length>0&&doc["unitSupportPolicy"]![SupportKeys[i]]!["enabled"]!.GetValue<bool>();
    private static void ValidateSupportReceipts(JsonArray receipts,JsonObject slot){
        foreach(var node in receipts){var r=AsObject(node,"support receipt");if(GetString(r,"kind","")!="grant_support")continue;
            int i=Array.IndexOf(SupportKeys,GetString(r,"groupId",""));
            if(i<0||!SupportEnabled(slot,i)||GetInt(r,"apItemId",-1)!=270100401+i)throw new InvalidDataException("Support receipt does not match policy/item");
        }
    }
}
