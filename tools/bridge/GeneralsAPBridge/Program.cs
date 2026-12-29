using System.Security.Cryptography;
using System.Globalization;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization.Metadata;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private const string VersionText = "GeneralsAPBridge 0.2.0";
    private const string SlotDataFileName = "Seed-Slot-Data.json";
    private const string GameName = "Command & Conquer Generals: Zero Hour";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        WriteIndented = true,
        TypeInfoResolver = new DefaultJsonTypeInfoResolver(),
    };

    public static int Main(string[] args)
    {
        if (args.Length > 0 && args[0].StartsWith("--private-", StringComparison.Ordinal))
            return RunPrivateChildAsync(args, RunNetworkBridgeAsync).GetAwaiter().GetResult();
        try
        {
            if (args.Length > 0 && args[0] == "--prepare-player-clone")
            {
                if (args.Length != 2)
                    throw new ArgumentException("Usage: --prepare-player-clone <absolute clone root>");
                PlayerCloneSetup.Prepare(args[1]);
                return 0;
            }
            if (args.Length > 0 && args[0] == "--check-setup")
            {
                if (args.Length > 2)
                    throw new ArgumentException("Usage: --check-setup [absolute clone root]");
                return PlayerCloneSetup.CheckSetup(args.Length == 2 ? args[1] : null);
            }
            if (args.Length > 0 && args[0] == "--list-presets")
            {
                bool asJson = args.Skip(1).Any(a => a == "--json");
                return YamlPresetHelper.RunListPresets(asJson);
            }
            if (args.Length > 0 && args[0] == "--generate-yaml")
            {
                if (args.Length < 2)
                    throw new ArgumentException("Usage: --generate-yaml <preset> [--player <name>] [--out <path>]");
                string presetId = args[1];
                string playerName = "GeneralsPlayer";
                string? outPath = null;
                for (int i = 2; i < args.Length; i++)
                {
                    if (args[i] == "--player" && i + 1 < args.Length) playerName = args[++i];
                    else if (args[i] == "--out" && i + 1 < args.Length) outPath = args[++i];
                    else throw new ArgumentException($"Unknown --generate-yaml argument: {args[i]}");
                }
                return YamlPresetHelper.RunGenerateYaml(presetId, playerName, outPath);
            }
            if (args.Length > 0 && args[0] == "--check-yaml")
            {
                if (args.Length != 2)
                    throw new ArgumentException("Usage: --check-yaml <path to yaml>");
                return YamlPresetHelper.RunCheckYaml(args[1]);
            }
            if (args.Length > 0 && args[0] == "--eval-logic-batch")
            {
                if (args.Length != 2)
                    throw new ArgumentException("Usage: --eval-logic-batch <input json path>");
                return LogicV2Evaluator.RunBatchParity(args[1]);
            }
            if (args.Length > 0 && args[0] == "--generate-logic-map")
            {
                return RunGenerateLogicMapCli(args);
            }
            BridgeArgs parsed = BridgeArgs.Parse(args);
            if (parsed.ShowHelp)
            {
                Console.WriteLine(BridgeArgs.HelpText);
                return 0;
            }
            if (parsed.ShowVersion)
            {
                Console.WriteLine(VersionText);
                return 0;
            }

            RejectPrivateProfileForCli(parsed);
            if (parsed.EnableWebUi && !parsed.IsNetworkMode && !parsed.Once)
            {
                return WebUi.CompanionWebServer
                    .RunCliAsync(parsed.ArchipelagoDir, parsed.WebHost, parsed.WebPort, parsed.WebToken)
                    .GetAwaiter().GetResult();
            }
            if (parsed.IsNetworkMode)
            {
                if (!parsed.EnableWebUi)
                    return RunNetworkConsoleAsync(parsed).GetAwaiter().GetResult();

                return RunNetworkWithWebUiAsync(parsed).GetAwaiter().GetResult();
            }

            if (parsed.Once)
            {
                BridgeCycleResult result = RunCycle(parsed);
                Console.WriteLine($"[GeneralsAPBridge] Ready: completedChecks={result.CompletedChecks} completedLocations={result.CompletedLocations} merged={result.Merged}");
                return 0;
            }

            Console.WriteLine($"[GeneralsAPBridge] Monitoring {parsed.ArchipelagoDir}");
            bool fileReadyLogged = false;
            while (true)
            {
                BridgeCycleResult result = RunCycle(parsed, isInitialReady: !fileReadyLogged);
                if (!fileReadyLogged)
                {
                    Console.WriteLine($"[GeneralsAPBridge] Ready: completedChecks={result.CompletedChecks} completedLocations={result.CompletedLocations} merged={result.Merged}");
                    fileReadyLogged = true;
                }
                else if (result.Merged)
                {
                    Console.WriteLine($"[GeneralsAPBridge] Merged outbound: completedChecks={result.CompletedChecks} completedLocations={result.CompletedLocations}");
                }
                Thread.Sleep(TimeSpan.FromSeconds(Math.Clamp(parsed.PollIntervalSeconds, 0.1, 15.0)));
                parsed.ResetSession = false;
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"ERROR: {ex.Message}");
            return 1;
        }
    }

    private static async Task<int> RunNetworkWithWebUiAsync(BridgeArgs parsed)
    {
        await using var webServer = new WebUi.CompanionWebServer(
            parsed.ArchipelagoDir, parsed.WebHost, parsed.WebPort, parsed.WebToken);
        using var webCts = new CancellationTokenSource();
        webServer.Start(webCts.Token);
        Console.WriteLine($"[GeneralsAPBridge] Companion Web UI listening on http://{(parsed.WebHost is "0.0.0.0" or "*" or "+" ? "127.0.0.1" : parsed.WebHost)}:{parsed.WebPort}/ (bind={parsed.WebHost}, auth={(string.IsNullOrWhiteSpace(parsed.WebToken) ? "off" : "token")})");
        if (!webServer.IsLoopback && string.IsNullOrWhiteSpace(parsed.WebToken))
        {
            Console.Error.WriteLine($"[SECURITY WARNING] Companion Web UI is bound to non-loopback '{parsed.WebHost}' without --web-token.");
        }
        try
        {
            return await RunNetworkConsoleAsync(parsed);
        }
        finally
        {
            webCts.Cancel();
        }
    }

    private static BridgeCycleResult RunCycle(BridgeArgs args, bool isInitialReady = true)
    {
        RejectPrivateProfileForCli(args);
        Directory.CreateDirectory(args.ArchipelagoDir);

        string slotDataPath = Path.Combine(args.ArchipelagoDir, SlotDataFileName);
        string sourcePath = string.IsNullOrWhiteSpace(args.SlotDataSource)
            ? Path.GetFullPath(slotDataPath)
            : Path.GetFullPath(args.SlotDataSource);
        if (!File.Exists(sourcePath))
            throw new FileNotFoundException($"Slot data missing: {sourcePath}; pass --slot-data for file-bridge mode");
        bool publishSlot = !string.Equals(Path.GetFullPath(slotDataPath), sourcePath, StringComparison.OrdinalIgnoreCase);
        byte[] slotBytes = ReadAllBytesShared(sourcePath);
        JsonObject slotData;
        using (var reader = new StreamReader(new MemoryStream(slotBytes)))
            slotData = AsObject(JsonNode.Parse(reader.ReadToEnd()), "slot data");
        Dictionary<string, int> runtimeKeyToLocationId = BuildRuntimeKeyMap(slotData);

        string sessionPath = GetSessionPath(args);
        JsonObject session = LoadOrCreateSession(sessionPath, slotData, args.ResetSession, slotDataPath);
        bool sessionChanged = args.ResetSession || !File.Exists(sessionPath);
        sessionChanged |= ApplySeedStarters(session, slotData);
        string sessionNonce = GetString(slotData, "sessionNonce", "");
        if (GetString(session, "sessionNonce", "") != sessionNonce)
        {
            session["sessionNonce"] = sessionNonce;
            sessionChanged = true;
        }

        string outboundPath = Path.Combine(args.ArchipelagoDir, "Bridge-Outbound.json");
        if (File.Exists(outboundPath))
        {
            try
            {
                JsonObject outbound = LoadObject(outboundPath, "outbound bridge state");
                sessionChanged |= MergeOutbound(session, outbound, runtimeKeyToLocationId);
            }
            catch (Exception ex) when (!args.Once && ex is IOException or JsonException)
            {
                // Transient mid-write read collision from game engine; retry next poll.
            }
        }

        JsonObject inbound = BuildInbound(session, slotData, slotDataPath, slotBytes);
        if (publishSlot)
            AtomicWriteBytes(slotDataPath, slotBytes);
        if (sessionChanged)
        {
            AtomicWriteJson(sessionPath, session);
        }

        AtomicWriteJson(Path.Combine(args.ArchipelagoDir, "Bridge-Inbound.json"), inbound);
        if (sessionChanged || isInitialReady)
            AppendEvent(args.ArchipelagoDir, sessionChanged ? "cycle_merged" : "cycle_ready", inbound);
        PublishBridgeStatus(args, null, "disconnected", false, slotData);
        PublishLogicMapStateSafe(
            args.ArchipelagoDir,
            slotData,
            ExtractItemCountsFromFileSession(session, slotData),
            ToIntSet(session["completedLocations"]),
            new HashSet<int>(),
            new Dictionary<int, ApHintInfo>(),
            0,
            0);

        return new BridgeCycleResult(
            CountArray(session, "completedChecks"),
            CountArray(session, "completedLocations"),
            sessionChanged
        );
    }

    private static string GetSessionPath(BridgeArgs args)
    {
        if (!string.IsNullOrWhiteSpace(args.SessionPath))
        {
            return args.SessionPath;
        }
        string fileName = args.IsNetworkMode ? "BridgeSession.json" : "LocalBridgeSession.json";
        return Path.Combine(args.ArchipelagoDir, fileName);
    }

    private static JsonObject LoadOrCreateSession(string sessionPath, JsonObject slotData, bool resetSession,
        string? publishedSlotPath = null)
    {
        _ = SupplyPolicyId(slotData);
        bool existingSession = !resetSession && File.Exists(sessionPath);
        JsonObject session = resetSession || !File.Exists(sessionPath)
            ? new JsonObject()
            : LoadObject(sessionPath, "local bridge session");

        string seedId = GetString(slotData, "seedId", "unknown-seed");
        string slotName = GetString(slotData, "slotName", "Unknown Slot");
        string sessionNonce = GetString(slotData, "sessionNonce", "");

        if (existingSession)
        {
            RequireSessionFieldMatches(session, "seedId", seedId, sessionPath);
            RequireSessionFieldMatches(session, "slotName", slotName, sessionPath);
            if (publishedSlotPath is not null && File.Exists(publishedSlotPath))
            {
                JsonObject published = LoadObject(publishedSlotPath, "published slot data");
                foreach (string field in new[] { "version", "logicModel", "seedId", "slotName", "sourceHash", "combatProfileHash", "maps" })
                {
                    if (!JsonNode.DeepEquals(published[field], slotData[field]))
                        throw new InvalidDataException($"Existing bridge slot contract changed ({field}); published state retained");
                }
            }
        }
        var entryPolicy=MissionEntryPolicy(slotData);
        if(existingSession && !JsonNode.DeepEquals(session["missionEntryPolicy"],entryPolicy)) throw new InvalidDataException("Mission entry policy cannot change within a session");
        if(entryPolicy is not null)session["missionEntryPolicy"]=entryPolicy.DeepClone();
        string promotionMode = PromotionMode(slotData);
        string upgradeMode = UpgradeDelivery(slotData);
        string moneyId = MoneyPolicyId(slotData);
        string unitId = UnitPolicyId(slotData);
        string reinforcementId=ReinforcementPolicyId(slotData);
        if(existingSession&&ReinforcementPolicyId(session)!=reinforcementId)
            throw new InvalidDataException("Reinforcement policy cannot change within a session");
        if(reinforcementId.Length>0)session["reinforcementPolicy"]=slotData["reinforcementPolicy"]!.DeepClone();
        string supplyId = SupplyPolicyId(slotData);
        if(existingSession && SupplyPolicyId(session)!=supplyId)throw new InvalidDataException("Supply policy cannot change within a session");
        ValidateSupplyReceipts(CloneArray(session["receivedItems"]), slotData);
        if(supplyId.Length>0)session["supplyEconomyPolicy"]=slotData["supplyEconomyPolicy"]!.DeepClone();
        string workId = WorkPolicyId(slotData);
        string supportId=SupportPolicyId(slotData);
        string trapId=TrapPolicyId(slotData);
        string expandedId = ExpandedPolicyId(slotData);
        string fillerId = FillerPolicyId(slotData);
        if(existingSession&&TrapPolicyId(session)!=trapId)throw new InvalidDataException("Trap policy cannot change within a session");
        if(trapId.Length>0)session["trapPolicy"]=slotData["trapPolicy"]!.DeepClone();
        if(existingSession&&SupportPolicyId(session)!=supportId)throw new InvalidDataException("Discount/capture policy cannot change within a session");
        if(supportId.Length>0)session["unitSupportPolicy"]=slotData["unitSupportPolicy"]!.DeepClone();
        if(existingSession && WorkPolicyId(session)!=workId)throw new InvalidDataException("Work policy cannot change within a session");
        if(workId.Length>0)session["workRewardPolicy"]=slotData["workRewardPolicy"]!.DeepClone();
        if (existingSession && ExpandedPolicyId(session) != expandedId)
            throw new InvalidDataException("Expanded rewards policy cannot change within a session");
        ValidateExpandedReceipts(CloneArray(session["receivedItems"]), slotData);
        if (expandedId.Length > 0) session["expandedRewardsPolicy"] = slotData["expandedRewardsPolicy"]!.DeepClone();
        if (existingSession && FillerPolicyId(session) != fillerId)
            throw new InvalidDataException("Filler policy cannot change within a session");
        ValidateFillerReceipts(CloneArray(session["receivedItems"]), slotData);
        if (fillerId.Length > 0) session["fillerPolicy"] = slotData["fillerPolicy"]!.DeepClone();
        if(existingSession && UnitPolicyId(session)!=unitId)
            throw new InvalidDataException("Individual-unit policy cannot change within a session");
        if(unitId.Length>0) session["unitUnlockPolicy"]=slotData["unitUnlockPolicy"]!.DeepClone();
        if (existingSession && MoneyPolicyId(session) != moneyId)
            throw new InvalidDataException("Starting-money policy cannot change within a session");
        if (moneyId.Length > 0) session["startingMoneyPolicy"] = slotData["startingMoneyPolicy"]!.DeepClone();
        if (existingSession && GetString(session, "upgradeMode", "legacy") != upgradeMode)
            throw new InvalidOperationException("Existing session upgrade delivery differs from seed data");
        session["upgradeMode"] = upgradeMode;
        if (existingSession && GetString(session, "promotionMode", "earned") != promotionMode)
            throw new InvalidOperationException("Promotion policy changed for an existing seed profile; session preserved");
        SetDefault(session, "promotionMode", promotionMode);

        SetDefault(session, "sessionVersion", 1);
        SetDefault(session, "seedId", seedId);
        SetDefault(session, "slotName", slotName);
        SetDefault(session, "sessionNonce", sessionNonce);
        SetDefault(session, "unlockedUnits", new JsonArray());
        SetDefault(session, "unlockedBuildings", new JsonArray());
        SetDefault(session, "unlockedGroupIds", new JsonArray());
        SetDefault(session, "unlockedGenerals", new JsonArray());
        SetDefault(session, "startingGenerals", new JsonArray());
        SetDefault(session, "completedLocations", new JsonArray());
        SetDefault(session, "completedChecks", new JsonArray());
        SetDefault(session, "capturedBuildingState", new JsonArray());
        SetDefault(session, "supplyPileState", new JsonArray());
        SetDefault(session, "receivedItems", new JsonArray());
        SetDefault(session, "lastAppliedReceivedItemSequence", -1);
        SetDefault(session, "sessionOptions", new JsonObject
        {
            ["startingCashBonus"] = 0,
            ["productionMultiplier"] = 1.0,
            ["disableZoomLimit"] = false,
            ["starterGenerals"] = new JsonArray(),
        });
        SetDefault(session, "notes", new JsonArray());

        return session;
    }

    private static void RequireSessionFieldMatches(JsonObject session, string key, string expected, string sessionPath)
    {
        string actual = GetString(session, key, "");
        if (!string.Equals(actual, expected, StringComparison.Ordinal))
        {
            throw new InvalidOperationException(
                $"bridge session belongs to a different seed/slot ({key} mismatch) at {sessionPath}; pass --reset-session to start a new AP seed profile"
            );
        }
    }

    private static SortedSet<int>? ReadSeedStarters(JsonObject slotData)
    {
        if (!slotData.ContainsKey("starterGenerals")) return null; // Legacy fixture, not an implied selection.
        if (slotData["starterGenerals"] is not JsonArray values || values.Count == 0)
            throw new InvalidDataException("starterGenerals must be a non-empty array of runtime IDs");
        SortedSet<int> result = new();
        foreach (JsonNode? value in values)
        {
            if (value is not JsonValue scalar || !scalar.TryGetValue<int>(out int id) || id < 0 || id > 8 || !result.Add(id))
                throw new InvalidDataException("starterGenerals must contain distinct runtime IDs 0..8");
        }
        return result;
    }

    private static bool ApplySeedStarters(JsonObject session, JsonObject slotData)
    {
        if(MissionEntryPolicy(slotData) is not null)return ApplyEntryStarters(session,slotData);
        SortedSet<int>? selected = ReadSeedStarters(slotData);
        if (selected is null)
        {
            if (session.ContainsKey("seedStarterGenerals"))
                throw new InvalidOperationException("Seed starter selection disappeared; session was preserved");
            return false;
        }
        foreach (string field in new[] { "seedStarterGenerals", "startingGenerals" })
        {
            SortedSet<int> existing = ToIntSet(session[field]);
            if ((session.ContainsKey("seedStarterGenerals") || existing.Count > 0) && !existing.SetEquals(selected))
                throw new InvalidOperationException($"Seed starter selection conflicts with {field}; session was preserved");
        }
        if (!ToIntSet(session["unlockedGenerals"]).IsSubsetOf(selected))
            throw new InvalidOperationException("Session contains generals outside seed selection; session was preserved");
        if (session["sessionOptions"] is not null and not JsonObject)
            throw new InvalidDataException("Session options must be an object; session was preserved");
        JsonObject options = session["sessionOptions"] as JsonObject ?? new JsonObject
        {
            ["startingCashBonus"] = 0, ["productionMultiplier"] = 1.0, ["disableZoomLimit"] = false,
        };
        SortedSet<int> optionStarters = ToIntSet(options["starterGenerals"]);
        if (optionStarters.Count > 0 && !optionStarters.SetEquals(selected))
            throw new InvalidOperationException("Session starter options conflict with seed; session was preserved");
        bool changed = !session.ContainsKey("seedStarterGenerals") || !ToIntSet(session["unlockedGenerals"]).SetEquals(selected)
            || !optionStarters.SetEquals(selected);
        session["seedStarterGenerals"] = ToJsonArray(selected);
        session["startingGenerals"] = ToJsonArray(selected);
        session["unlockedGenerals"] = ToJsonArray(selected);
        options["starterGenerals"] = ToJsonArray(selected);
        if (session["sessionOptions"] is null) session["sessionOptions"] = options;
        return changed;
    }

    private static bool MergeOutbound(JsonObject session, JsonObject outbound, Dictionary<string, int> runtimeKeyToLocationId)
    {
        SortedSet<string> outboundChecks = ToStringSet(outbound["completedChecks"]);
        SortedSet<int> outboundLocations = ToIntSet(outbound["completedLocations"]);
        if (outboundChecks.Count == 0 && outboundLocations.Count == 0)
            return false;

        // Native snapshots carry stable identity. A reconnect nonce is not seed ownership.
        foreach (string field in new[] { "seedId", "slotName" })
        {
            string expected = GetString(session, field, "");
            if (string.IsNullOrEmpty(expected) || GetString(outbound, field, "") != expected)
                throw new InvalidOperationException($"Native outbound {field} missing or mismatched; progress was not merged.");
        }
        SortedSet<string> completedChecks = ToStringSet(session["completedChecks"]);
        SortedSet<int> completedLocations = ToIntSet(session["completedLocations"]);
        HashSet<int> selectedLocationIds = new(runtimeKeyToLocationId.Values);
        int beforeChecks = completedChecks.Count;
        int beforeLocations = completedLocations.Count;

        foreach (string runtimeKey in outboundChecks)
        {
            if (!runtimeKeyToLocationId.TryGetValue(runtimeKey, out int locationId))
            {
                throw new InvalidOperationException($"unknown runtime check key: {runtimeKey}");
            }
            completedChecks.Add(runtimeKey);
            completedLocations.Add(locationId);
        }

        foreach (int locationId in outboundLocations)
        {
            if (!selectedLocationIds.Contains(locationId))
            {
                throw new InvalidOperationException($"unknown AP location id: {locationId}");
            }
            completedLocations.Add(locationId);
        }

        session["completedChecks"] = ToJsonArray(completedChecks);
        session["completedLocations"] = ToJsonArray(completedLocations);
        return completedChecks.Count != beforeChecks || completedLocations.Count != beforeLocations;
    }

    private static JsonObject BuildInbound(JsonObject session, JsonObject slotData, string slotDataPath,
        byte[]? slotDataBytes = null)
    {
        ValidateFoundrySlotData(slotData);
        string promotionMode = PromotionMode(slotData);
        string upgradeMode = UpgradeDelivery(slotData);
        if (GetString(session, "upgradeMode", "legacy") != upgradeMode)
            throw new InvalidDataException("Session upgrade delivery differs from seed data");
        if (GetString(session, "promotionMode", "earned") != promotionMode)
            throw new InvalidDataException("Session promotion policy differs from seed data");
        JsonArray receipts = CloneArray(session["receivedItems"]);
        string moneyPolicy = MoneyPolicyId(slotData);
        string unitPolicy = UnitPolicyId(slotData);
        string reinforcementPolicy=ReinforcementPolicyId(slotData);
        if(ReinforcementPolicyId(session)!=reinforcementPolicy)throw new InvalidDataException("Reinforcement session policy mismatch");
        if(reinforcementPolicy.Length>0&&(GetString(session,"seedId","")!=GetString(slotData,"seedId","")||GetString(session,"slotName","")!=GetString(slotData,"slotName","")))
            throw new InvalidDataException("Reinforcement session identity mismatch");
        string supplyPolicy=SupplyPolicyId(slotData);
        if(SupplyPolicyId(session)!=supplyPolicy)throw new InvalidDataException("Supply session policy mismatch");
        if(supplyPolicy.Length>0&&(GetString(session,"seedId","")!=GetString(slotData,"seedId","")||GetString(session,"slotName","")!=GetString(slotData,"slotName","")))
            throw new InvalidDataException("Supply session identity mismatch");
        string workPolicy = WorkPolicyId(slotData);
        string supportPolicy=SupportPolicyId(slotData);
        string trapPolicy=TrapPolicyId(slotData);
        string expandedPolicy = ExpandedPolicyId(slotData);
        string fillerPolicy = FillerPolicyId(slotData);
        if(TrapPolicyId(session)!=trapPolicy)throw new InvalidDataException("Trap session policy mismatch");
        if(trapPolicy.Length>0&&(GetString(session,"seedId","")!=GetString(slotData,"seedId","")||GetString(session,"slotName","")!=GetString(slotData,"slotName","")))
            throw new InvalidDataException("Trap session identity mismatch");
        if (ExpandedPolicyId(session) != expandedPolicy) throw new InvalidDataException("Expanded rewards session policy mismatch");
        if (expandedPolicy.Length > 0 && (GetString(session, "seedId", "") != GetString(slotData, "seedId", "") || GetString(session, "slotName", "") != GetString(slotData, "slotName", "")))
            throw new InvalidDataException("Expanded rewards session identity mismatch");
        if (FillerPolicyId(session) != fillerPolicy) throw new InvalidDataException("Filler session policy mismatch");
        if (fillerPolicy.Length > 0 && (GetString(session, "seedId", "") != GetString(slotData, "seedId", "") || GetString(session, "slotName", "") != GetString(slotData, "slotName", "")))
            throw new InvalidDataException("Filler session identity mismatch");
        if(SupportPolicyId(session)!=supportPolicy)throw new InvalidDataException("Discount/capture session policy mismatch");
        if(supportPolicy.Length>0&&(GetString(session,"seedId","")!=GetString(slotData,"seedId","")||GetString(session,"slotName","")!=GetString(slotData,"slotName","")))
            throw new InvalidDataException("Discount/capture session identity mismatch");
        if(WorkPolicyId(session)!=workPolicy)throw new InvalidDataException("Work session policy mismatch");
        if(workPolicy.Length>0 && (GetString(session,"seedId","")!=GetString(slotData,"seedId","")
            || GetString(session,"slotName","")!=GetString(slotData,"slotName","")
            || session["sessionOptions"] is not JsonObject workOptions || GetDouble(workOptions,"productionMultiplier",0)!=1))
            throw new InvalidDataException("Work session identity or legacy production total mismatch");
        if(UnitPolicyId(session)!=unitPolicy) throw new InvalidDataException("Individual-unit session policy mismatch");
        if(unitPolicy.Length>0 && (GetString(session,"seedId","")!=GetString(slotData,"seedId","")
            || GetString(session,"slotName","")!=GetString(slotData,"slotName","")))
            throw new InvalidDataException("Individual-unit session identity mismatch");
        if (MoneyPolicyId(session) != moneyPolicy) throw new InvalidDataException("Session money policy mismatch");
        if(moneyPolicy.Length>0 && (GetString(session,"seedId","")!=GetString(slotData,"seedId","")
            || GetString(session,"slotName","")!=GetString(slotData,"slotName","")
            || session["sessionOptions"] is not JsonObject moneyOptions || GetInt(moneyOptions,"startingCashBonus",-1)!=0))
            throw new InvalidDataException("Money session identity or legacy cash total mismatch");
        foreach (var item in receipts.OfType<JsonObject>().Where(r => GetString(r,"kind","") == "grant_money"))
            if (!MoneyRewardsEnabled(slotData) || GetInt(item,"apItemId",-1) != 270100006
                || GetString(item,"groupId","") != "starting_money")
                throw new InvalidDataException("Money receipt does not match seed policy/item");
        if(MissionEntryPolicy(slotData) is not null) {
            if(!JsonNode.DeepEquals(session["missionEntryPolicy"],slotData["missionEntryPolicy"]))throw new InvalidDataException("Entry session policy mismatch");
            var owned=EntryOwnership(slotData,receipts);
            if(!ToIntSet(session["unlockedGenerals"]).SetEquals(owned.Generals)||!ToStringSet(session["receivedMissionEntries"]).SetEquals(owned.Entries))throw new InvalidDataException("Entry ownership differs from receipt history");
        }
        ValidatePromotionReceipts(receipts, slotData);
        ValidateUpgradeReceipts(receipts, slotData);
        ValidateUnitReceipts(receipts, slotData);
        ValidateReinforcementReceipts(receipts,slotData);
        ValidateWorkReceipts(receipts, slotData);
        ValidateSupportReceipts(receipts, slotData);
        ValidateSupplyReceipts(receipts, slotData);
        ValidateTrapReceipts(receipts, slotData);
        ValidateExpandedReceipts(receipts, slotData);
        ValidateFillerReceipts(receipts, slotData);
        JsonArray ownedMedals = ReadVictoryMedals(session);
        JsonObject inbound = new()
        {
            ["bridgeVersion"] = 1,
            ["sessionVersion"] = GetInt(session, "sessionVersion", 1),
            ["seedId"] = GetString(session, "seedId", GetString(slotData, "seedId", "unknown-seed")),
            ["slotName"] = GetString(session, "slotName", GetString(slotData, "slotName", "Unknown Slot")),
            ["sessionNonce"] = GetString(session, "sessionNonce", GetString(slotData, "sessionNonce", "")),
            ["unlockedUnits"] = CloneArray(session["unlockedUnits"]),
            ["unlockedBuildings"] = CloneArray(session["unlockedBuildings"]),
            ["unlockedGroupIds"] = CloneArray(session["unlockedGroupIds"]),
            ["unlockedGenerals"] = CloneArray(session["unlockedGenerals"]),
            ["startingGenerals"] = CloneArray(session["startingGenerals"]),
            ["completedLocations"] = CloneArray(session["completedLocations"]),
            ["completedChecks"] = CloneArray(session["completedChecks"]),
            ["capturedBuildingState"] = CloneArray(session["capturedBuildingState"]),
            ["supplyPileState"] = CloneArray(session["supplyPileState"]),
            ["receivedItems"] = receipts,
            ["promotionMode"] = promotionMode,
            ["upgradeMode"] = upgradeMode,
            ["receivedVictoryMedals"] = ownedMedals,
            ["sessionOptions"] = session["sessionOptions"]?.DeepClone(),
            ["slotDataVersion"] = GetInt(slotData, "version", 0),
            ["slotDataPath"] = SlotDataFileName,
            ["slotDataHash"] = slotDataBytes is null ? FileSha256(slotDataPath)
                : "sha256:" + Convert.ToHexString(SHA256.HashData(slotDataBytes)).ToLowerInvariant(),
        };
        if(MissionEntryPolicy(slotData) is not null) { inbound["missionEntryPolicy"]=slotData["missionEntryPolicy"]!.DeepClone(); inbound["receivedMissionEntries"]=CloneArray(session["receivedMissionEntries"]); }
        if (ReadSeedStarters(slotData) is { } starters)
            inbound["seedStarterGenerals"] = MissionEntryPolicy(slotData) is null?ToJsonArray(starters):CloneArray(session["seedStarterGenerals"]);
        if (moneyPolicy.Length > 0) inbound["startingMoneyPolicy"] = slotData["startingMoneyPolicy"]!.DeepClone();
        if (unitPolicy.Length > 0) inbound["unitUnlockPolicy"] = slotData["unitUnlockPolicy"]!.DeepClone();
        if(reinforcementPolicy.Length>0)inbound["reinforcementPolicy"]=slotData["reinforcementPolicy"]!.DeepClone();
        if(supplyPolicy.Length>0)inbound["supplyEconomyPolicy"]=slotData["supplyEconomyPolicy"]!.DeepClone();
        if (workPolicy.Length > 0) inbound["workRewardPolicy"] = slotData["workRewardPolicy"]!.DeepClone();
        if(supportPolicy.Length>0)inbound["unitSupportPolicy"]=slotData["unitSupportPolicy"]!.DeepClone();
        if(trapPolicy.Length>0)inbound["trapPolicy"]=slotData["trapPolicy"]!.DeepClone();
        if (expandedPolicy.Length > 0) inbound["expandedRewardsPolicy"] = slotData["expandedRewardsPolicy"]!.DeepClone();
        if (fillerPolicy.Length > 0) inbound["fillerPolicy"] = slotData["fillerPolicy"]!.DeepClone();
        return inbound;
    }

    private static JsonArray ReadVictoryMedals(JsonObject session)
    {
        if (!session.ContainsKey("receivedVictoryMedals")) return new JsonArray(); // Older sessions remain compatible.
        if (session["receivedVictoryMedals"] is not JsonArray values)
            throw new InvalidDataException("receivedVictoryMedals must be an array of main mission map keys");
        SortedSet<string> medals = new(StringComparer.Ordinal);
        foreach (JsonNode? value in values)
        {
            if (value is not JsonValue scalar || !scalar.TryGetValue<string>(out string? key)
                || string.IsNullOrEmpty(key) || !VictoryMedalMapByItemName.ContainsValue(key) || !medals.Add(key))
                throw new InvalidDataException("receivedVictoryMedals contains an invalid or duplicate map key");
        }
        return ToJsonArray(medals);
    }

    private static Dictionary<string, int> BuildRuntimeKeyMap(JsonObject slotData)
    {
        ValidateFoundrySlotData(slotData);
        Dictionary<string, int> mapping = new(StringComparer.Ordinal);
        bool pairSpecificCamps = slotData["pairSpecificCamps"] is JsonValue psc && psc.TryGetValue<bool>(out bool pscVal) && pscVal;
        string defaultGranularity = GetString(slotData, "campCheckGranularity", "per_unit");
        JsonObject maps = RequiredObject(slotData, "maps", "slot data");
        foreach (KeyValuePair<string, JsonNode?> entry in maps)
        {
            JsonObject map = AsObject(entry.Value, $"map {entry.Key}");
            AddLocation(mapping, RequiredObject(map, "missionVictory", entry.Key), $"{entry.Key}.missionVictory");

            foreach (JsonNode? pgvNode in AsArray(map["perGeneralVictories"]))
            {
                AddLocation(mapping, AsObject(pgvNode, $"{entry.Key}.perGeneralVictory"), $"{entry.Key}.perGeneralVictory");
            }

            bool isPairMap = pairSpecificCamps && entry.Key != "boss";
            foreach (JsonNode? clusterNode in AsArray(map["clusters"]))
            {
                JsonObject cluster = AsObject(clusterNode, $"{entry.Key}.cluster");
                string granularity = GetString(cluster, "checkMode", defaultGranularity);
                bool isPerCamp = granularity == "per_camp";
                if (isPairMap)
                {
                    JsonObject pairChecks = RequiredObject(cluster, "pairChecks", $"{entry.Key}.cluster");
                    foreach ((string gk, JsonNode? pcNode) in pairChecks)
                    {
                        JsonObject pcObj = AsObject(pcNode, $"{entry.Key}.cluster.pairChecks.{gk}");
                        if (isPerCamp)
                        {
                            AddClearLocation(mapping, pcObj, $"{entry.Key}.cluster.pairChecks.{gk}");
                        }
                        else
                        {
                            foreach (JsonNode? pUnitNode in AsArray(pcObj["units"]))
                            {
                                AddLocation(mapping, AsObject(pUnitNode, $"{entry.Key}.cluster.pairChecks.{gk}.unit"), $"{entry.Key}.cluster.pairChecks.{gk}.unit");
                            }
                        }
                    }
                }
                else if (isPerCamp || (cluster.ContainsKey("clearRuntimeKey") && cluster.ContainsKey("clearApLocationId")))
                {
                    AddClearLocation(mapping, cluster, $"{entry.Key}.cluster");
                }
                else
                {
                    foreach (JsonNode? unitNode in AsArray(cluster["units"]))
                    {
                        AddLocation(mapping, AsObject(unitNode, $"{entry.Key}.cluster.unit"), $"{entry.Key}.cluster.unit");
                    }
                }
            }

            foreach (JsonNode? capturedNode in AsArray(map["capturedBuildings"]))
            {
                AddLocation(mapping, AsObject(capturedNode, $"{entry.Key}.capturedBuilding"), $"{entry.Key}.capturedBuilding");
            }

            foreach (JsonNode? supplyNode in AsArray(map["supplyPileThresholds"]))
            {
                AddLocation(mapping, AsObject(supplyNode, $"{entry.Key}.supplyPileThreshold"), $"{entry.Key}.supplyPileThreshold");
            }
        }

        return mapping;
    }

    private static void AddClearLocation(Dictionary<string, int> mapping, JsonObject container, string context)
    {
        string runtimeKey = GetString(container, "clearRuntimeKey", "");
        int apLocationId = GetInt(container, "clearApLocationId", 0);
        if (string.IsNullOrWhiteSpace(runtimeKey) || apLocationId <= 0)
            throw new InvalidOperationException($"{context} missing clearRuntimeKey/clearApLocationId");
        if (mapping.ContainsKey(runtimeKey))
            throw new InvalidOperationException($"{context} duplicate runtimeKey: {runtimeKey}");
        if (mapping.Values.Contains(apLocationId))
            throw new InvalidOperationException($"{context} duplicate AP location ID: {apLocationId}");
        mapping.Add(runtimeKey, apLocationId);
    }

    private static Dictionary<int, string> BuildLocationIdToRuntimeKeyMap(Dictionary<string, int> runtimeKeyToLocationId)
    {
        Dictionary<int, string> mapping = new();
        foreach ((string runtimeKey, int locationId) in runtimeKeyToLocationId)
        {
            mapping[locationId] = runtimeKey;
        }
        return mapping;
    }

    private static void AddLocation(Dictionary<string, int> mapping, JsonObject location, string context)
    {
        string runtimeKey = GetString(location, "runtimeKey", "");
        int apLocationId = GetInt(location, "apLocationId", 0);
        if (string.IsNullOrWhiteSpace(runtimeKey) || apLocationId <= 0)
        {
            throw new InvalidOperationException($"{context} missing runtimeKey/apLocationId");
        }
        if (mapping.ContainsKey(runtimeKey))
        {
            throw new InvalidOperationException($"{context} duplicate runtimeKey: {runtimeKey}");
        }
        if (mapping.Values.Contains(apLocationId))
        {
            throw new InvalidOperationException($"{context} duplicate AP location ID: {apLocationId}");
        }
        mapping.Add(runtimeKey, apLocationId);
    }

    private static byte[] ReadAllBytesShared(string path)
    {
        var wait = System.Diagnostics.Stopwatch.StartNew();
        while (true)
        {
            try
            {
                using FileStream stream = new(path, FileMode.Open, FileAccess.Read,
                    FileShare.ReadWrite | FileShare.Delete);
                using MemoryStream ms = new();
                stream.CopyTo(ms);
                return ms.ToArray();
            }
            catch (IOException error) when (OperatingSystem.IsWindows()
                && (error.HResult & 0xffff) is 32 or 33
                && wait.ElapsedMilliseconds < 250)
            {
                Thread.Sleep(15);
            }
        }
    }

    private static string ReadAllTextShared(string path) =>
        System.Text.Encoding.UTF8.GetString(ReadAllBytesShared(path));

    private static JsonObject LoadObject(string path, string label)
    {
        JsonNode? node = JsonNode.Parse(ReadAllTextShared(path));
        if (node is not JsonObject obj)
        {
            throw new InvalidOperationException($"{label} is not a JSON object: {path}");
        }
        return obj;
    }

    private static JsonObject RequiredObject(JsonObject obj, string key, string context)
    {
        return AsObject(obj[key], $"{context}.{key}");
    }

    private static JsonObject AsObject(JsonNode? node, string context)
    {
        if (node is JsonObject obj)
        {
            return obj;
        }
        throw new InvalidOperationException($"{context} is not a JSON object");
    }

    private static JsonArray AsArray(JsonNode? node)
    {
        return node as JsonArray ?? new JsonArray();
    }

    private static JsonArray CloneArray(JsonNode? node)
    {
        return node is JsonArray array ? (JsonArray)array.DeepClone() : new JsonArray();
    }

    private static string GetString(JsonObject obj, string key, string fallback)
    {
        return obj[key]?.GetValue<string>() ?? fallback;
    }

    private static int GetInt(JsonObject obj, string key, int fallback)
    {
        JsonNode? node = obj[key];
        if (node is null)
        {
            return fallback;
        }
        if (node is JsonValue value && value.GetValueKind() == JsonValueKind.Number && value.TryGetValue(out int number))
        {
            return number;
        }
        if (int.TryParse(node.ToString(), out int parsed))
        {
            return parsed;
        }
        return fallback;
    }

    private static double GetDouble(JsonObject obj, string key, double fallback)
    {
        JsonNode? node = obj[key];
        if (node is null)
        {
            return fallback;
        }
        if (node is JsonValue value && value.GetValueKind() == JsonValueKind.Number && value.TryGetValue(out double number))
        {
            return number;
        }
        if (double.TryParse(node.ToString(), NumberStyles.Float, CultureInfo.InvariantCulture, out double parsed))
        {
            return parsed;
        }
        return fallback;
    }

    private static void SetDefault(JsonObject obj, string key, JsonNode value)
    {
        if (obj[key] is null)
        {
            obj[key] = value;
        }
    }

    private static void SetDefault(JsonObject obj, string key, string value)
    {
        if (obj[key] is null)
        {
            obj[key] = value;
        }
    }

    private static void SetDefault(JsonObject obj, string key, int value)
    {
        if (obj[key] is null)
        {
            obj[key] = value;
        }
    }

    private static SortedSet<string> ToStringSet(JsonNode? node)
    {
        SortedSet<string> values = new(StringComparer.Ordinal);
        if (node is not JsonArray array)
        {
            return values;
        }
        foreach (JsonNode? item in array)
        {
            string value = item?.ToString().Trim() ?? "";
            if (value.Length > 0)
            {
                values.Add(value);
            }
        }
        return values;
    }

    private static SortedSet<int> ToIntSet(JsonNode? node)
    {
        SortedSet<int> values = new();
        if (node is not JsonArray array)
        {
            return values;
        }
        foreach (JsonNode? item in array)
        {
            if (item is null)
            {
                continue;
            }
            if (item is JsonValue value && value.GetValueKind() == JsonValueKind.Number && value.TryGetValue(out int number))
            {
                values.Add(number);
            }
            else if (int.TryParse(item.ToString(), out int parsed))
            {
                values.Add(parsed);
            }
        }
        return values;
    }

    private static JsonArray ToJsonArray(IEnumerable<string> values)
    {
        JsonArray array = new();
        foreach (string value in values)
        {
            array.Add(value);
        }
        return array;
    }

    private static JsonArray ToJsonArray(IEnumerable<int> values)
    {
        JsonArray array = new();
        foreach (int value in values)
        {
            array.Add(value);
        }
        return array;
    }

    private static int CountArray(JsonObject obj, string key)
    {
        return obj[key] is JsonArray array ? array.Count : 0;
    }

    private static byte[] SerializeJson(JsonObject payload) =>
        System.Text.Encoding.UTF8.GetBytes(payload.ToJsonString(JsonOptions) + Environment.NewLine);

    private static void AtomicWriteJson(string path, JsonObject payload) =>
        AtomicWriteBytes(path, SerializeJson(payload));

    private static void AtomicWriteBytes(string path, byte[] bytes)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        // Slot data and inbound state often stay identical across polling cycles.
        // Leave their bytes and timestamps alone rather than colliding with the
        // native ifstream on every poll.
        if (File.Exists(path))
        {
            try
            {
                if (ReadAllBytesShared(path).AsSpan().SequenceEqual(bytes)) return;
            }
            catch (IOException)
            {
                // Pre-read raced with native reader/writer; proceed with atomic replacement.
            }
        }
        string tempPath = path + ".tmp." + Guid.NewGuid().ToString("N");
        using (FileStream fs = new(tempPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
        {
            fs.Write(bytes);
            fs.Flush(flushToDisk: true);
        }
        var wait = System.Diagnostics.Stopwatch.StartNew();
        try
        {
            while (true)
            {
                try
                {
                    // Move(overwrite) reports access denied when a Windows native
                    // reader omits delete sharing. Replace identifies the same
                    // condition as ERROR_SHARING_VIOLATION, so real access denials
                    // can remain fatal without a blanket unauthorized retry.
                    if (File.Exists(path)) File.Replace(tempPath, path, null);
                    else File.Move(tempPath, path);
                    return;
                }
                catch (IOException error) when (OperatingSystem.IsWindows()
                    && (error.HResult & 0xffff) is 32 or 33 or 183 or 1175 or 1176
                    && wait.ElapsedMilliseconds < 1000)
                {
                    Thread.Sleep(25);
                }
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            // Retain both the previous valid target and this complete, unique
            // candidate for recovery. Never truncate or delete the live file.
            throw new IOException($"Atomic JSON publication failed for '{path}' "
                + $"(0x{error.HResult:X8}); previous file retained. Candidate: '{tempPath}'.", error);
        }
    }

    private static void PublishRewardHistory(string folder, JsonObject? history)
    {
        if (history is null) return;
        try
        {
            string path = Path.Combine(folder, "Received-Items.json");
            JsonObject? previous = File.Exists(path) ? LoadObject(path, "received item history") : null;
            if (previous is not null && new[] { "seedId", "slotName" }
                .Any(key => previous[key]?.ToJsonString() != history[key]?.ToJsonString()))
                throw new InvalidDataException("Reward history belongs to another session; retained unchanged.");
            if (previous?.ToJsonString() == history.ToJsonString()) return;
            HashSet<int> seen = [];
            JsonArray current = (JsonArray)history["items"]!;
            if (previous is not null)
            {
                if (previous["items"] is not JsonArray old)
                    throw new InvalidDataException("Reward history has no item list; retained unchanged.");
                foreach (JsonNode? node in old)
                {
                    if (node is not JsonObject row || row["sequence"] is not JsonValue sequence
                        || !sequence.TryGetValue<int>(out int index) || !seen.Add(index))
                        throw new InvalidDataException("Reward history has an invalid receipt; retained unchanged.");
                    if (!current.OfType<JsonObject>().Any(item => item["sequence"]?.ToJsonString() == row["sequence"]?.ToJsonString()
                        && item["apItemId"]?.ToJsonString() == row["apItemId"]?.ToJsonString()
                        && item["itemName"]?.ToJsonString() == row["itemName"]?.ToJsonString()))
                        throw new InvalidDataException("Reward history would lose or replace a receipt; retained unchanged.");
                }
            }
            // Telemetry follows receipt publication. Never change receipts or their cursor here.
            AtomicWriteJson(path, history);
            foreach (JsonObject item in ((JsonArray)history["items"]!).OfType<JsonObject>())
            {
                if (seen.Contains(item["sequence"]!.GetValue<int>())) continue;
                JsonObject notice = (JsonObject)item.DeepClone();
                notice["timestampUtc"] = DateTimeOffset.UtcNow.ToString("O");
                notice["event"] = "item_received";
                notice["seedId"] = history["seedId"]?.DeepClone();
                notice["slotName"] = history["slotName"]?.DeepClone();
                File.AppendAllText(Path.Combine(folder, "Bridge-Events.jsonl"), notice.ToJsonString() + Environment.NewLine);
                Console.WriteLine("Received: " + item["itemName"]!.GetValue<string>());
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException
            or InvalidDataException or System.Text.Json.JsonException or InvalidOperationException or FormatException)
        {
            Console.Error.WriteLine("Could not update received-item history: " + error.Message);
        }
    }

    private static void AppendEvent(string archipelagoDir, string eventName, JsonObject inbound)
    {
        try
        {
            string path = Path.Combine(archipelagoDir, "Bridge-Events.jsonl");
            JsonObject payload = new()
            {
                ["timestampUtc"] = DateTimeOffset.UtcNow.ToString("O"),
                ["event"] = eventName,
                ["seedId"] = inbound["seedId"]?.GetValue<string>(),
                ["slotName"] = inbound["slotName"]?.GetValue<string>(),
            };
            File.AppendAllText(path, payload.ToJsonString() + Environment.NewLine);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            // Non-fatal telemetry log: never abort gameplay sync if log file is briefly locked.
        }
    }

    private static string FileSha256(string path)
    {
        byte[] digest = SHA256.HashData(ReadAllBytesShared(path));
        return "sha256:" + Convert.ToHexString(digest).ToLowerInvariant();
    }
}

internal sealed class BridgeCycleResult(int completedChecks, int completedLocations, bool merged, int submittedLocations = 0)
{
    public int CompletedChecks { get; } = completedChecks;
    public int CompletedLocations { get; } = completedLocations;
    public bool Merged { get; } = merged;
    public int SubmittedLocations { get; } = submittedLocations;
}

internal sealed class BridgeArgs
{
    public string ArchipelagoDir { get; private set; } = Path.GetFullPath(Path.Combine(Environment.CurrentDirectory, "UserData", "Archipelago"));
    public string? SessionPath { get; private set; }
    public string? SlotDataSource { get; private set; }
    public string? ConnectAddress { get; private set; }
    public string? SlotName { get; private set; }
    public string? Password { get; private set; }
    public string? ClientUuid { get; private set; }
    internal PrivateConnectionFrame? PrivateIdentity { get; private set; }
    internal static BridgeArgs FromPrivate(PrivateConnectionFrame frame) => new()
    {
        ArchipelagoDir = frame.ProfileDirectory, ConnectAddress = frame.Endpoint,
        SlotName = frame.SlotName, Password = frame.Password, PrivateIdentity = frame,
    };
    internal void ForgetPrivatePassword() { if (PrivateIdentity != null) Password = null; }
    public bool IsNetworkMode => !string.IsNullOrWhiteSpace(ConnectAddress);
    public bool ResetSession { get; set; }
    public bool Once { get; private set; }
    public bool ShowHelp { get; private set; }
    public bool ShowVersion { get; private set; }
    public double PollIntervalSeconds { get; private set; } = 0.5;
    public string? StopFile { get; private set; }
    public double? RunSeconds { get; private set; }
    public bool EnableWebUi { get; private set; }
    public int WebPort { get; private set; } = WebUi.CompanionWebServer.DefaultPort;
    public string WebHost { get; private set; } = WebUi.CompanionWebServer.DefaultHost;
    public string? WebToken { get; private set; }

    public const string HelpText =
        "GeneralsAPBridge\n" +
        "  --prepare-player-clone <absolute clone root>  Prepare the local menu and locale string tables\n" +
        "  --check-setup [absolute clone root]           Verify .NET 8 x64, VC++ x86, and Zero Hour 1.04 clone\n" +
        "  --list-presets [--json]                       List curated GeneralsAP YAML presets with pool estimates\n" +
        "  --generate-yaml <preset> [--player <name>] [--out <path>]  Generate a curated AP 0.6.7 YAML\n" +
        "  --check-yaml <path>                           Check a GeneralsAP YAML for poolOverflowWarning\n" +
        "  --archipelago-dir <path>  UserData/Archipelago directory\n" +
        "  --slot-data <path>        Seed-Slot-Data.json received from AP/generator\n" +
        "  --connect <host:port>     Connect to Archipelago server and use live slot_data\n" +
        "  --slot-name <name>        Archipelago slot name for --connect\n" +
        "  --password <password>     Optional Archipelago room password\n" +
        "  --uuid <uuid>             Optional stable client UUID\n" +
        "  --session <path>          Optional LocalBridgeSession.json path\n" +
        "  --reset-session           Reset local bridge session before cycle\n" +
        "  --once                    Run one bridge cycle and exit\n" +
        "  --poll-interval <sec>     Loop sleep interval\n" +
        "  --stop-file <path>        Gracefully stop network mode when this file exists\n" +
        "  --run-seconds <sec>       Finite network lifetime (0 < seconds <= 3600)\n" +
        "  --web-ui [port]           Start embedded companion web dashboard (default port 18765)\n" +
        "  --web-host <bind>         Bind host for --web-ui (default 127.0.0.1; 0.0.0.0 for LAN)\n" +
        "  --web-token <token>       Optional auth token required for --web-ui API/WS\n" +
        "  --version                 Print version\n";

    public static BridgeArgs Parse(string[] args)
    {
        BridgeArgs parsed = new();
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            switch (arg)
            {
                case "--help":
                case "-h":
                    parsed.ShowHelp = true;
                    break;
                case "--version":
                    parsed.ShowVersion = true;
                    break;
                case "--once":
                    parsed.Once = true;
                    break;
                case "--reset-session":
                    parsed.ResetSession = true;
                    break;
                case "--archipelago-dir":
                    parsed.ArchipelagoDir = Path.GetFullPath(RequireValue(args, ref i, arg));
                    break;
                case "--session":
                    parsed.SessionPath = Path.GetFullPath(RequireValue(args, ref i, arg));
                    break;
                case "--slot-data":
                    parsed.SlotDataSource = Path.GetFullPath(RequireValue(args, ref i, arg));
                    break;
                case "--connect":
                case "--server":
                    parsed.ConnectAddress = RequireValue(args, ref i, arg);
                    break;
                case "--slot-name":
                case "--slot":
                    parsed.SlotName = RequireValue(args, ref i, arg);
                    break;
                case "--password":
                    parsed.Password = RequireValue(args, ref i, arg);
                    break;
                case "--uuid":
                    parsed.ClientUuid = RequireValue(args, ref i, arg);
                    break;
                case "--stop-file":
                    parsed.StopFile = Path.GetFullPath(RequireValue(args, ref i, arg));
                    break;
                case "--run-seconds":
                    if (!double.TryParse(RequireValue(args, ref i, arg),
                        System.Globalization.NumberStyles.Float,
                        System.Globalization.CultureInfo.InvariantCulture, out double limit)
                        || !double.IsFinite(limit) || limit <= 0 || limit > 3600)
                        throw new ArgumentException("--run-seconds must be finite and between 0 and 3600");
                    parsed.RunSeconds = limit;
                    break;
                case "--web-ui":
                    parsed.EnableWebUi = true;
                    if (i + 1 < args.Length && !args[i + 1].StartsWith('-'))
                    {
                        if (!int.TryParse(args[i + 1], NumberStyles.Integer, CultureInfo.InvariantCulture, out int webPort)
                            || webPort < 1 || webPort > 65535)
                        {
                            throw new ArgumentException("--web-ui port must be an integer between 1 and 65535");
                        }
                        parsed.WebPort = webPort;
                        i++;
                    }
                    break;
                case "--web-host":
                    parsed.WebHost = RequireValue(args, ref i, arg);
                    break;
                case "--web-token":
                    parsed.WebToken = RequireValue(args, ref i, arg);
                    break;
                case "--poll-interval":
                    if (!double.TryParse(RequireValue(args, ref i, arg),
                        NumberStyles.Float, CultureInfo.InvariantCulture, out double seconds)
                        || !double.IsFinite(seconds) || seconds < 0.1 || seconds > 15.0)
                    {
                        throw new ArgumentException("--poll-interval must be finite seconds between 0.1 and 15.0");
                    }
                    parsed.PollIntervalSeconds = seconds;
                    break;
                default:
                    throw new ArgumentException($"unknown argument: {arg}");
            }
        }
        if ((parsed.StopFile is not null || parsed.RunSeconds is not null) && !parsed.IsNetworkMode)
            throw new ArgumentException("Controlled stop options require --connect");
        return parsed;
    }

    private static string RequireValue(string[] args, ref int index, string option)
    {
        if (index + 1 >= args.Length)
        {
            throw new ArgumentException($"{option} requires a value");
        }
        index++;
        return args[index];
    }
}
