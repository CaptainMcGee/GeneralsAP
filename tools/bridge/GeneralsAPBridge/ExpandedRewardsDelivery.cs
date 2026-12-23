using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private static readonly string[] ExpandedKeys =
    {
        "extra_starting_builder",
        "secondary_income_boost",
        "cooldown_reduction",
    };

    private static readonly string[] ExpandedNames =
    {
        "Extra Starting Dozer / Worker",
        "Secondary Income Boost",
        "Superweapon & General Power Cooldown Reduction",
    };

    private static readonly int[] ExpandedSteps = { 1, 10, 5 };
    private static readonly int[] ExpandedMaxCaps = { 2, 30, 20 };

    private static string ExpandedPolicyId(JsonObject doc)
    {
        if (!doc.ContainsKey("expandedRewardsPolicy")) return "";
        if (doc["expandedRewardsPolicy"] is not JsonObject p || p.Count != 6
            || p["schemaVersion"] is not JsonValue v || !v.TryGetValue<int>(out int version) || version != 1
            || PolicyText(p, "logicModel") != "useful_only_non_required")
        {
            throw new InvalidDataException("Invalid expanded rewards policy");
        }

        string id = "expanded-rewards-v1";
        for (int i = 0; i < ExpandedKeys.Length; i++)
        {
            string key = ExpandedKeys[i];
            if (p[key] is not JsonObject f || f.Count != 4
                || f["apItemId"] is not JsonValue iv || !iv.TryGetValue<int>(out int apId) || apId != 270100409 + i
                || f["enabled"] is not JsonValue ev || !ev.TryGetValue<bool>(out bool enabled)
                || f["step"] is not JsonValue sv || !sv.TryGetValue<int>(out int step) || step != ExpandedSteps[i]
                || f["cap"] is not JsonValue cv || !cv.TryGetValue<int>(out int cap) || cap < 0 || cap > ExpandedMaxCaps[i]
                || cap % step != 0 || enabled != (cap > 0))
            {
                throw new InvalidDataException($"Invalid expanded reward family: {key}");
            }
            id += $":{key}:{(enabled ? 1 : 0)}:{step}:{cap}";
        }

        if (PolicyText(p, "id") != id)
            throw new InvalidDataException("Expanded rewards policy identity mismatch");
        return id;
    }

    private static bool ExpandedEnabled(JsonObject doc, int index) =>
        ExpandedPolicyId(doc).Length > 0 && doc["expandedRewardsPolicy"]![ExpandedKeys[index]]!["enabled"]!.GetValue<bool>();

    private static void ValidateExpandedReceipts(JsonArray receipts, JsonObject slot)
    {
        string policy = ExpandedPolicyId(slot);
        HashSet<int> sequences = new();
        foreach (JsonNode? node in receipts)
        {
            var r = AsObject(node, "expanded reward receipt");
            string kind = GetString(r, "kind", "");
            string key = GetString(r, "groupId", "");
            int id = GetInt(r, "apItemId", -1);
            int index = Array.IndexOf(ExpandedKeys, key);
            if (kind != "grant_expanded" && index < 0 && id is not (270100409 or 270100410 or 270100411))
                continue;
            int sequence = GetInt(r, "sequence", -1);
            if (policy.Length == 0 || kind != "grant_expanded" || index < 0 || id != 270100409 + index
                || !ExpandedEnabled(slot, index) || sequence < 0 || !sequences.Add(sequence))
            {
                throw new InvalidDataException("Expanded reward receipt does not match policy/item");
            }
        }
    }
}
