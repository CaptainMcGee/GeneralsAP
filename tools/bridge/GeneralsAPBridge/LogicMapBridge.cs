using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private const string LogicMapStateFileName = "Logic-Map-State.json";
    private const string LogicMapRequestsFileName = "Logic-Map-Requests.json";
    private const string LogicMapHintLedgerFileName = "Logic-Map-Hint-Ledger.json";

    private static readonly string[] LogicMapGeneralKeys =
    [
        "air_force", "laser", "superweapon",
        "tank", "infantry", "nuke",
        "toxin", "demolition", "stealth",
    ];

    private static readonly Dictionary<string, string> LastLogicMapFingerprintByDir = new(StringComparer.OrdinalIgnoreCase);

    private static readonly Dictionary<string, string> ItemNameByRuntimeGroup =
        RuntimeGroupByItemName.ToDictionary(kv => kv.Value, kv => kv.Key, StringComparer.Ordinal);

    private static readonly Dictionary<string, string> MedalItemByMapKey =
        VictoryMedalMapByItemName.ToDictionary(kv => kv.Value, kv => kv.Key, StringComparer.Ordinal);

    private static int RunGenerateLogicMapCli(string[] args)
    {
        if (args.Length is < 3 or > 4)
        {
            throw new ArgumentException("Usage: --generate-logic-map <slot_data_path> <archipelago_dir> [overlay_json_path]");
        }

        string slotDataPath = Path.GetFullPath(args[1]);
        string archipelagoDir = Path.GetFullPath(args[2]);
        Directory.CreateDirectory(archipelagoDir);

        JsonObject slotData = LoadObject(slotDataPath, "slot data");
        Dictionary<string, int> itemCounts = new(StringComparer.Ordinal);
        HashSet<int> localCompleted = [];
        HashSet<int> serverAck = [];
        Dictionary<int, ApHintInfo> hints = new();
        int hintPoints = 0;
        int hintCost = 0;
        JsonObject? whatIf = null;

        // Seed canonical starter general / mission entry when missionEntryPolicy is active
        SeedPrecollectedStartersFromSlotData(slotData, itemCounts);

        if (args.Length == 4 && File.Exists(args[3]))
        {
            JsonObject overlay = LoadObject(Path.GetFullPath(args[3]), "logic map overlay");
            if (overlay["replaceStarters"]?.GetValue<bool>() == true)
                itemCounts.Clear();
            if (overlay["items"] is JsonObject itemsObj)
            {
                foreach ((string name, JsonNode? val) in itemsObj)
                {
                    if (val is JsonValue jv && jv.TryGetValue<int>(out int cnt) && cnt > 0)
                        itemCounts[name] = cnt;
                }
            }
            foreach (int locId in ToIntSet(overlay["completedLocations"]))
                localCompleted.Add(locId);
            foreach (int locId in ToIntSet(overlay["acknowledgedLocations"]))
            {
                serverAck.Add(locId);
                localCompleted.Add(locId);
            }
            hintPoints = GetInt(overlay, "hintPoints", 0);
            hintCost = GetInt(overlay, "hintCost", 0);
            if (overlay["hints"] is JsonArray hintsArr)
            {
                foreach (JsonNode? hn in hintsArr)
                {
                    if (hn is not JsonObject ho) continue;
                    int locId = GetInt(ho, "locationId", -1);
                    if (locId <= 0) continue;
                    hints[locId] = new ApHintInfo(
                        locId,
                        GetString(ho, "itemName", $"Item #{locId}"),
                        GetString(ho, "receivingPlayer", GetString(slotData, "slotName", "Player")),
                        GetInt(ho, "flags", 0),
                        ho["found"]?.GetValue<bool>() == true);
                }
            }
            whatIf = overlay["whatIf"] as JsonObject;
        }

        if (whatIf is null)
            whatIf = TryReadWhatIfRequest(archipelagoDir, out _);

        JsonObject stateJson = LogicV2Evaluator.Shared.BuildLogicMapState(
            slotData, itemCounts, localCompleted, serverAck, hints, hintPoints, hintCost, whatIf);
        string outPath = Path.Combine(archipelagoDir, LogicMapStateFileName);
        AtomicWriteJson(outPath, stateJson);

        JsonObject totals = stateJson["session"]!["totals"]!.AsObject();
        Console.WriteLine(
            $"[GeneralsAPBridge] Logic-Map-State written: {outPath} " +
            $"(total={totals["total"]}, cleared={totals["cleared"]}, inLogic={totals["inLogic"]}, yellow={totals["yellow"]}, hinted={totals["hinted"]})");
        return 0;
    }

    private static void SeedPrecollectedStartersFromSlotData(JsonObject slotData, Dictionary<string, int> counts)
    {
        if (slotData["missionEntryPolicy"] is not JsonObject mep)
            return;

        string mode = GetString(mep, "mode", "shared");
        if (GetInt(mep, "schemaVersion", 1) >= 2 && mep["startingPairs"] is JsonArray pairs && pairs.Count > 0)
        {
            foreach (JsonNode? pNode in pairs)
            {
                if (pNode is not JsonObject po) continue;
                int pg = GetInt(po, "general", -1);
                string pgKey = pg >= 0 && pg < LogicMapGeneralKeys.Length ? LogicMapGeneralKeys[pg] : "";
                string opp = GetString(po, "opponent", "");
                if (pgKey.Length > 0)
                {
                    string genItem = $"Playable General: {pgKey}";
                    if (counts.GetValueOrDefault(genItem, 0) == 0)
                        counts[genItem] = 1;
                }
                if (opp.Length > 0)
                {
                    string entryItem = mode == "pair_specific" && pgKey.Length > 0
                        ? $"Mission Entry: {pgKey} vs {opp}"
                        : $"Mission Entry: {opp}";
                    if (counts.GetValueOrDefault(entryItem, 0) == 0)
                        counts[entryItem] = 1;
                }
            }
            return;
        }

        int startGen = GetInt(mep, "startingGeneral", -1);
        string startGenKey = startGen >= 0 && startGen < LogicMapGeneralKeys.Length
            ? LogicMapGeneralKeys[startGen]
            : GetString(mep, "startingGeneralKey", "");
        if (startGenKey.Length > 0)
        {
            string genItem = $"Playable General: {startGenKey}";
            if (counts.GetValueOrDefault(genItem, 0) == 0)
                counts[genItem] = 1;
        }

        string startMap = GetString(mep, "startingOpponent", "");
        if (startMap.Length == 0)
            startMap = GetString(mep, "startingMission", "");
        if (startMap.Length == 0)
            startMap = GetString(mep, "startingMap", "");
        if (startMap.Length > 0)
        {
            string entryItem = mode == "pair_specific" && startGenKey.Length > 0
                ? $"Mission Entry: {startGenKey} vs {startMap}"
                : $"Mission Entry: {startMap}";
            if (counts.GetValueOrDefault(entryItem, 0) == 0)
                counts[entryItem] = 1;
        }
    }

    private static Dictionary<string, int> ExtractItemCountsFromFileSession(JsonObject session, JsonObject slotData)
    {
        Dictionary<string, int> counts = new(StringComparer.Ordinal);
        if (session["receivedItems"] is JsonArray receipts)
        {
            foreach (JsonNode? rn in receipts)
            {
                if (rn is not JsonObject r) continue;
                string itemName = GetString(r, "itemName", "");
                if (itemName.Length == 0)
                {
                    string kind = GetString(r, "kind", "");
                    string groupId = GetString(r, "groupId", "");
                    int apItemId = GetInt(r, "apItemId", -1);
                    if (kind == "grant_money" || apItemId == 270100006)
                        itemName = "Progressive Starting Money";
                    else if (kind == "unlock_group" && ItemNameByRuntimeGroup.TryGetValue(groupId, out string? mapped))
                        itemName = mapped;
                    else if (kind == "grant_work" && groupId == "production")
                        itemName = "Progressive Production";
                    else if (kind == "unlock_unit")
                    {
                        var cat = RosterCatalog.Categories.FirstOrDefault(x => x.ItemId == apItemId);
                        if (cat is not null) itemName = cat.Name;
                        else
                        {
                            var su = SharedCatalog.Entries.FirstOrDefault(x => x.ItemId == apItemId);
                            if (su is not null) itemName = su.Name;
                            else
                            {
                                var iu = IndividualCatalog.Entries.FirstOrDefault(x => x.ItemId == apItemId);
                                if (iu is not null) itemName = iu.Name;
                            }
                        }
                    }
                    else if (kind == "grant_upgrade")
                    {
                        var ri = RosterCatalog.ResearchItems.FirstOrDefault(x => x.ItemId == apItemId);
                        if (ri is not null) itemName = ri.Name;
                    }
                    else if (kind == "grant_supply")
                    {
                        int si = Array.IndexOf(SupplyKeys, groupId);
                        if (si >= 0) itemName = SupplyNames[si];
                    }
                    else if (kind == "grant_expanded")
                    {
                        int ei = Array.IndexOf(ExpandedKeys, groupId);
                        if (ei >= 0) itemName = ExpandedNames[ei];
                    }
                    else if (kind == "grant_filler")
                    {
                        int fi = Array.IndexOf(FillerKeys, groupId);
                        if (fi >= 0) itemName = FillerNames[fi];
                    }
                }
                if (itemName.Length > 0)
                    counts[itemName] = counts.GetValueOrDefault(itemName, 0) + 1;
            }
        }

        if (session["receivedVictoryMedals"] is JsonArray medals)
        {
            foreach (JsonNode? mn in medals)
            {
                string mk = mn?.GetValue<string>() ?? "";
                if (MedalItemByMapKey.TryGetValue(mk, out string? medalItem))
                    counts[medalItem] = Math.Max(1, counts.GetValueOrDefault(medalItem, 0));
            }
        }

        // Preserve starting general / mission entry for fresh local file-bridge sessions
        SeedPrecollectedStartersFromSlotData(slotData, counts);
        return counts;
    }

    private static JsonObject? TryReadWhatIfRequest(string archipelagoDir, out string rawWhatIf)
    {
        rawWhatIf = "";
        string reqPath = Path.Combine(archipelagoDir, LogicMapRequestsFileName);
        if (!File.Exists(reqPath))
            return null;
        try
        {
            string text = File.ReadAllText(reqPath);
            if (JsonNode.Parse(text) is not JsonObject root)
                return null;
            if (root["whatIf"] is JsonObject wi)
            {
                rawWhatIf = wi.ToJsonString();
                return wi;
            }
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            // Reader may race an in-progress native write; keep last clean state.
        }
        return null;
    }

    private static void PublishLogicMapStateSafe(
        string archipelagoDir,
        JsonObject? slotData,
        IReadOnlyDictionary<string, int> realItemCounts,
        ISet<int> localCompletedLocations,
        ISet<int> serverAckLocations,
        IReadOnlyDictionary<int, ApHintInfo> hints,
        int hintPoints,
        int hintCost)
    {
        if (slotData is null || slotData["maps"] is not JsonObject)
            return;
        try
        {
            string statePath = Path.Combine(archipelagoDir, LogicMapStateFileName);
            JsonObject? whatIf = TryReadWhatIfRequest(archipelagoDir, out string rawWhatIf);
            string fp = ComputeLogicMapFingerprint(
                slotData, realItemCounts, localCompletedLocations, serverAckLocations,
                hints, hintPoints, hintCost, rawWhatIf);

            if (File.Exists(statePath)
                && LastLogicMapFingerprintByDir.TryGetValue(archipelagoDir, out string? prevFp)
                && string.Equals(prevFp, fp, StringComparison.Ordinal))
            {
                return;
            }

            JsonObject stateJson = LogicV2Evaluator.Shared.BuildLogicMapState(
                slotData, realItemCounts, localCompletedLocations, serverAckLocations,
                hints, hintPoints, hintCost, whatIf);
            AtomicWriteJson(statePath, stateJson);
            LastLogicMapFingerprintByDir[archipelagoDir] = fp;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException
            or InvalidDataException or InvalidOperationException or ArgumentException or KeyNotFoundException)
        {
            // Read-only UI telemetry must never break gameplay receipt sync.
        }
    }

    private static string ComputeLogicMapFingerprint(
        JsonObject slotData,
        IReadOnlyDictionary<string, int> items,
        ISet<int> localDone,
        ISet<int> ackDone,
        IReadOnlyDictionary<int, ApHintInfo> hints,
        int hintPoints,
        int hintCost,
        string rawWhatIf)
    {
        StringBuilder sb = new(512);
        sb.Append(GetString(slotData, "seedId", "")).Append('|');
        sb.Append(GetString(slotData, "slotName", "")).Append('|');
        sb.Append(GetString(slotData, "sessionNonce", "")).Append('|');
        sb.Append(GetString(slotData, "sourceHash", "")).Append('|');
        sb.Append(GetInt(slotData, "medalsRequiredForBoss", 7)).Append('|');
        sb.Append(GetString(slotData, "campCheckGranularity", "per_unit")).Append('|');
        sb.Append(slotData["pairSpecificCamps"]?.GetValue<bool>() == true ? '1' : '0').Append('|');
        sb.Append(slotData["techBuildingChecksEnabled"]?.GetValue<bool>() == true ? '1' : '0').Append('|');
        sb.Append(slotData["perGeneralVictoriesEnabled"]?.GetValue<bool>() == true ? '1' : '0').Append('|');
        sb.Append(hintPoints).Append('|').Append(hintCost).Append('|');
        foreach (var kv in items.OrderBy(k => k.Key, StringComparer.Ordinal))
            if (kv.Value > 0) sb.Append(kv.Key).Append('=').Append(kv.Value).Append(';');
        sb.Append('|');
        foreach (int id in localDone.OrderBy(x => x))
            sb.Append(id).Append(',');
        sb.Append('|');
        foreach (int id in ackDone.OrderBy(x => x))
            sb.Append(id).Append(',');
        sb.Append('|');
        foreach (var kv in hints.OrderBy(k => k.Key))
        {
            var h = kv.Value;
            sb.Append(h.LocationId).Append(':').Append(h.ItemName).Append(':')
              .Append(h.ReceivingPlayer).Append(':').Append(h.Flags).Append(':').Append(h.Found ? '1' : '0').Append(';');
        }
        sb.Append('|').Append(rawWhatIf);
        byte[] hash = SHA256.HashData(Encoding.UTF8.GetBytes(sb.ToString()));
        return Convert.ToHexString(hash);
    }

    private static List<int> DrainPendingHintRequests(
        string archipelagoDir,
        int hintPoints,
        int hintCost,
        ISet<int> knownLocationIds,
        ISet<int> checkedLocationIds,
        IReadOnlyDictionary<int, ApHintInfo> existingHints)
    {
        List<int> toRequest = [];
        string reqPath = Path.Combine(archipelagoDir, LogicMapRequestsFileName);
        if (!File.Exists(reqPath))
            return toRequest;

        try
        {
            if (JsonNode.Parse(File.ReadAllText(reqPath)) is not JsonObject root
                || root["hintQueue"] is not JsonArray queue
                || queue.Count == 0)
            {
                return toRequest;
            }

            string ledgerPath = Path.Combine(archipelagoDir, LogicMapHintLedgerFileName);
            SortedSet<string> processedNonces = new(StringComparer.Ordinal);
            if (File.Exists(ledgerPath)
                && JsonNode.Parse(File.ReadAllText(ledgerPath)) is JsonObject ledgerObj)
            {
                processedNonces = ToStringSet(ledgerObj["processedNonces"]);
            }

            bool ledgerChanged = false;
            int remainingPoints = hintPoints;
            foreach (JsonNode? entry in queue)
            {
                if (entry is not JsonObject ho) continue;
                string nonce = GetString(ho, "nonce", "");
                int locId = GetInt(ho, "locationId", -1);
                if (nonce.Length == 0 || locId <= 0) continue;
                if (processedNonces.Contains(nonce)) continue;

                // Mark already-checked, unknown, or already-hinted requests done without spending points
                if (!knownLocationIds.Contains(locId)
                    || checkedLocationIds.Contains(locId)
                    || existingHints.ContainsKey(locId)
                    || toRequest.Contains(locId))
                {
                    processedNonces.Add(nonce);
                    ledgerChanged = true;
                    continue;
                }

                // Respect AP hint point budget when hintCost > 0
                if (hintCost > 0 && remainingPoints < hintCost)
                    continue;

                toRequest.Add(locId);
                processedNonces.Add(nonce);
                ledgerChanged = true;
                if (hintCost > 0)
                    remainingPoints -= hintCost;
            }

            if (ledgerChanged)
            {
                JsonObject updated = new()
                {
                    ["schemaVersion"] = 1,
                    ["processedNonces"] = ToJsonArray(processedNonces),
                };
                AtomicWriteJson(ledgerPath, updated);
            }
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            // Never crash network sync over a transient hint request file read.
        }

        return toRequest;
    }

    private static DateTime GetLogicMapRequestsWriteTimeUtc(string archipelagoDir)
    {
        string reqPath = Path.Combine(archipelagoDir, LogicMapRequestsFileName);
        return File.Exists(reqPath) ? File.GetLastWriteTimeUtc(reqPath) : DateTime.MinValue;
    }
}
