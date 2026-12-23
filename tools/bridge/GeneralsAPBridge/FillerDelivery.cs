using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private static readonly string[] FillerKeys = { "cash_crate", "xp_crate" };
    private static readonly string[] FillerNames = { "Supply Drop Cash Crate", "General Experience Crate" };

    private static string FillerPolicyId(JsonObject doc)
    {
        if (!doc.ContainsKey("fillerPolicy")) return "";
        if (doc["fillerPolicy"] is not JsonObject p || p.Count != 7
            || p["schemaVersion"] is not JsonValue v || !v.TryGetValue<int>(out int version) || version != 1
            || PolicyText(p, "logicModel") != "persistent_repeatable_filler"
            || p["cashCrateAmount"] is not JsonValue cv || !cv.TryGetValue<int>(out int cashAmt) || cashAmt < 1 || cashAmt > 10000
            || p["xpCrateAmount"] is not JsonValue xv || !xv.TryGetValue<int>(out int xpAmt) || xpAmt < 1 || xpAmt > 10000)
        {
            throw new InvalidDataException("Invalid filler policy");
        }

        static bool ValidCrate(JsonNode? node, int expectedId, string expectedName, int expectedAmt)
        {
            if (node is not JsonObject crate || crate.Count != 3) return false;
            if (crate["apItemId"] is not JsonValue iv || !iv.TryGetValue<int>(out int id) || id != expectedId) return false;
            if (crate["itemName"] is not JsonValue nv || !nv.TryGetValue<string>(out string? name) || name != expectedName) return false;
            if (crate["amount"] is not JsonValue av || !av.TryGetValue<int>(out int amt) || amt != expectedAmt) return false;
            return true;
        }

        if (!ValidCrate(p["cashCrate"], 270100412, FillerNames[0], cashAmt)
            || !ValidCrate(p["xpCrate"], 270100413, FillerNames[1], xpAmt))
        {
            throw new InvalidDataException("Invalid filler crate specification");
        }

        string id = $"filler-policy-v1:cash:{cashAmt}:xp:{xpAmt}";
        if (PolicyText(p, "id") != id)
            throw new InvalidDataException("Filler policy identity mismatch");
        return id;
    }

    private static bool FillerEnabled(JsonObject doc) => FillerPolicyId(doc).Length > 0;

    private static void ValidateFillerReceipts(JsonArray receipts, JsonObject slot)
    {
        string policy = FillerPolicyId(slot);
        HashSet<int> sequences = new();
        foreach (JsonNode? node in receipts)
        {
            var r = AsObject(node, "filler reward receipt");
            string kind = GetString(r, "kind", "");
            string key = GetString(r, "groupId", "");
            int id = GetInt(r, "apItemId", -1);
            int index = Array.IndexOf(FillerKeys, key);
            if (kind != "grant_filler" && index < 0 && id is not (270100412 or 270100413))
                continue;
            int sequence = GetInt(r, "sequence", -1);
            if (policy.Length == 0 || kind != "grant_filler" || index < 0 || id != 270100412 + index
                || sequence < 0 || !sequences.Add(sequence))
            {
                throw new InvalidDataException("Filler reward receipt does not match policy/item");
            }
        }
    }
}
