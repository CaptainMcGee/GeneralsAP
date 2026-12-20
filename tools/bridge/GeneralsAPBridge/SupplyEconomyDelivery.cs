using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static readonly string[] SupplyKeys = { "supply_yield", "supply_reserve" };
    private static readonly string[] SupplyNames = { "Progressive Supply Income", "Progressive Supply Reserve" };
    private static string SupplyPolicyId(JsonObject doc) {
        if (!doc.ContainsKey("supplyEconomyPolicy")) return "";
        if (doc["supplyEconomyPolicy"] is not JsonObject p || p.Count != 6)
            throw new InvalidDataException("Invalid supply economy policy");
        int Integer(string key) => p[key] is JsonValue v && v.TryGetValue<int>(out int n) ? n : throw new InvalidDataException("Supply policy requires integer "+key);
        if(Integer("schemaVersion")==2){
            int step=Integer("yieldStepPercent"),cap=Integer("yieldCapPercent"),boxes=Integer("reserveBoxes"),boxCap=Integer("reserveCapBoxes");
            if(step is not (5 or 10 or 15) || cap is not (0 or 5 or 10 or 15 or 20 or 25 or 30) || boxes<20 || boxes>80 || boxCap<0 || boxCap>160)
                throw new InvalidDataException("Invalid bounded supply economy policy");
            string id=$"supply-economy-v2:{step}:{cap}:{boxes}:{boxCap}";
            if(PolicyText(p,"id")!=id)throw new InvalidDataException("Supply economy policy identity mismatch");
            return id;
        }
        foreach (var field in new[] { ("schemaVersion",1), ("yieldStepPercent",10), ("yieldCopies",2), ("reserveBoxes",40), ("reserveCopies",2) })
            if (p[field.Item1] is not JsonValue v || !v.TryGetValue<int>(out int n) || n != field.Item2)
                throw new InvalidDataException("Invalid fixed supply economy policy");
        if (PolicyText(p,"id") != "supply-economy-v1") throw new InvalidDataException("Supply economy policy identity mismatch");
        return "supply-economy-v1";
    }
    private static bool SupplyFamilyEnabled(JsonObject slot,int index) => SupplyPolicyId(slot).Length>0 && (slot["supplyEconomyPolicy"]!["schemaVersion"]!.GetValue<int>()==1
        || slot["supplyEconomyPolicy"]![index==0?"yieldCapPercent":"reserveCapBoxes"]!.GetValue<int>()>0);
    private static void ValidateSupplyReceipts(JsonArray receipts, JsonObject slot) {
        string policy = SupplyPolicyId(slot);
        foreach (var node in receipts) {
            var r = AsObject(node,"supply receipt");
            string kind = GetString(r,"kind",""), key = GetString(r,"groupId","");
            int id = GetInt(r,"apItemId",-1), index = Array.IndexOf(SupplyKeys,key);
            if (kind != "grant_supply" && index < 0 && id is not (270100407 or 270100408)) continue;
            if (policy.Length == 0 || kind != "grant_supply" || index < 0 || id != 270100407 + index || !SupplyFamilyEnabled(slot,index))
                throw new InvalidDataException("Supply receipt does not match policy/item");
        }
    }
}
