using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static string PolicyText(JsonObject doc,string key) => doc[key] is JsonValue value
        && value.TryGetValue<string>(out string? text) ? text??"" : "";
    private static string UnitPolicyId(JsonObject doc) {
        if(!doc.ContainsKey("unitUnlockPolicy")) return "";
        if(doc["unitUnlockPolicy"] is JsonObject categories&&PolicyText(categories,"mode")=="grouped_per_general"){
            string expected="category-units-v1:"+RosterCatalog.Hash;
            if(categories.Count!=4||GetInt(categories,"schemaVersion",-1)!=3||PolicyText(categories,"catalogHash")!=RosterCatalog.Hash||PolicyText(categories,"id")!=expected)
                throw new InvalidDataException("Invalid general-category policy");
            return expected;
        }
        bool shared=doc["unitUnlockPolicy"] is JsonObject candidate && PolicyText(candidate,"mode")=="individual_shared";
        string hash=shared?SharedCatalog.Hash:IndividualCatalog.Hash;
        string id=shared?"individual-units-v2:individual_shared:"+hash:"individual-units-v1:individual_general:"+hash;
        if(doc["unitUnlockPolicy"] is not JsonObject p || p.Count!=4
            || p["schemaVersion"] is not JsonValue v || !v.TryGetValue<int>(out int n) || n!=(shared?2:1)
            || PolicyText(p,"mode")!=(shared?"individual_shared":"individual_general") || PolicyText(p,"catalogHash")!=hash
            || PolicyText(p,"id")!=id) throw new InvalidDataException("Unsupported individual-unit policy/catalog");
        return id;
    }
    private static bool SharedUnits(JsonObject doc) => UnitPolicyId(doc).StartsWith("individual-units-v2:",StringComparison.Ordinal);
    private static bool UnitReceiptValid(JsonObject slot,string key,int itemId) {
        if(UnitPolicyId(slot).Length==0 || ReadSeedStarters(slot) is not {} selected)return false;
        if(UnitPolicyId(slot).StartsWith("category-units-v1:",StringComparison.Ordinal))return RosterCatalog.Categories.Any(r=>r.Key==key&&r.ItemId==itemId&&selected.Contains(r.General));
        if(SharedUnits(slot)) {
            var row=SharedCatalog.Entries.SingleOrDefault(r=>r.Key==key && r.ItemId==itemId);
            return row is not null && IndividualCatalog.Entries.Any(r=>row.Members.Contains(r.Key)&&selected.Contains(r.General));
        }
        return IndividualCatalog.Entries.Any(r=>r.Key==key && r.ItemId==itemId && selected.Contains(r.General));
    }
    private static void ValidateUnitReceipts(JsonArray receipts,JsonObject slot) {
        foreach(var node in receipts) {
            var receipt=AsObject(node,"unit receipt");
            if(GetString(receipt,"kind","")!="unlock_unit") continue;
            if(!UnitReceiptValid(slot,GetString(receipt,"groupId",""),GetInt(receipt,"apItemId",-1)))
                throw new InvalidDataException("Individual unit does not match seed/general/item");
        }
    }
}
