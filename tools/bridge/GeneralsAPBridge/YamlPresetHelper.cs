using System.Text.Json;

namespace GeneralsAP.Bridge;

internal static class YamlPresetHelper
{
    private const string GameName = "Command & Conquer Generals: Zero Hour";

    internal sealed record PresetSpec(
        string Id,
        string DisplayName,
        string Description,
        string GeneralRoster,
        int CampsPerMission,
        string CampCheckGranularity,
        int MedalsRequiredForBoss,
        bool TechBuildingCaptureChecks,
        bool PairSpecificCamps,
        bool PerGeneralVictories,
        string MissionEntryMode,
        string LogicComfort,
        string UnitUnlockMode,
        string UpgradeUnlockMode,
        string GeneralPromotions,
        string InitialCash,
        int TrapPercent,
        string StartingMoneyCap = "world_default",
        int ExtraStartingBuilderCap = 2,
        int SecondaryIncomeBoostCap = 30,
        int CooldownReductionCap = 20,
        int SupplyYieldCap = 30,
        int SupplyReserveCap = 80);

    internal sealed record CapacityEstimate(
        int EstimatedLocations,
        int EstimatedCore,
        int EstimatedOptional,
        int EstimatedTraps,
        int EstimatedFiller,
        int Excess,
        bool PoolOverflowWarning,
        string Summary);

    internal static readonly PresetSpec[] Presets =
    [
        new(
            Id: "casual-3gen",
            DisplayName: "Casual 3-Gen",
            Description: "Relaxed 1-per-faction campaign with comfortable cash floors, 5 medals for Boss, and earned promotions.",
            GeneralRoster: "one_per_faction",
            CampsPerMission: 7,
            CampCheckGranularity: "per_unit",
            MedalsRequiredForBoss: 5,
            TechBuildingCaptureChecks: true,
            PairSpecificCamps: false,
            PerGeneralVictories: false,
            MissionEntryMode: "shared",
            LogicComfort: "comfortable",
            UnitUnlockMode: "grouped",
            UpgradeUnlockMode: "shared",
            GeneralPromotions: "earned",
            InitialCash: "7500",
            TrapPercent: 0),
        new(
            Id: "standard-7camp",
            DisplayName: "Standard 7-Camp",
            Description: "Recommended balanced experience: 1-per-faction, 7 camps/map (3E/2M/2H), all 7 medals, optional shuffled promotions.",
            GeneralRoster: "one_per_faction",
            CampsPerMission: 7,
            CampCheckGranularity: "auto",
            MedalsRequiredForBoss: 7,
            TechBuildingCaptureChecks: true,
            PairSpecificCamps: false,
            PerGeneralVictories: false,
            MissionEntryMode: "shared",
            LogicComfort: "standard",
            UnitUnlockMode: "grouped",
            UpgradeUnlockMode: "shared",
            GeneralPromotions: "shuffled_optional",
            InitialCash: "world_default",
            TrapPercent: 0),
        new(
            Id: "all9-pair-chaos",
            DisplayName: "All-9 Pair Chaos",
            Description: "All 9 generals unlocked via pair-specific entries & camp checks, per-general upgrades/units, per-general victories, and 5% traps.",
            GeneralRoster: "all_nine",
            CampsPerMission: 8,
            CampCheckGranularity: "per_camp",
            MedalsRequiredForBoss: 7,
            TechBuildingCaptureChecks: true,
            PairSpecificCamps: true,
            PerGeneralVictories: true,
            MissionEntryMode: "pair_specific",
            LogicComfort: "standard",
            UnitUnlockMode: "grouped_per_general",
            UpgradeUnlockMode: "per_general",
            GeneralPromotions: "shuffled_optional",
            InitialCash: "world_default",
            TrapPercent: 5),
        new(
            Id: "boss-rush",
            DisplayName: "Boss Rush",
            Description: "Fast-paced 6 camps/map with tight logic floors, $7,500 start, and only 4 medals required to enter Boss General.",
            GeneralRoster: "one_per_faction",
            CampsPerMission: 6,
            CampCheckGranularity: "per_unit",
            MedalsRequiredForBoss: 4,
            TechBuildingCaptureChecks: true,
            PairSpecificCamps: false,
            PerGeneralVictories: false,
            MissionEntryMode: "shared",
            LogicComfort: "tight",
            UnitUnlockMode: "grouped",
            UpgradeUnlockMode: "shared",
            GeneralPromotions: "earned",
            InitialCash: "7500",
            TrapPercent: 0),
    ];

    public static PresetSpec? FindPreset(string id)
    {
        return Presets.FirstOrDefault(p => p.Id.Equals(id, StringComparison.OrdinalIgnoreCase));
    }

    public static CapacityEstimate EstimateCapacity(Dictionary<string, string> opts)
    {
        string roster = Get(opts, "general_roster", "one_per_faction");
        int numGens = roster == "all_nine" ? 9 : 3;
        int campsPerMap = ParseInt(Get(opts, "camps_per_mission", "7"), 7);
        if (campsPerMap is < 6 or > 9) campsPerMap = 7;

        bool pairCamps = ParseBool(Get(opts, "pair_specific_camps", "false"));
        bool techChecks = ParseBool(Get(opts, "tech_building_capture_checks", "true"));
        bool perGenVic = ParseBool(Get(opts, "per_general_victories", "false"));
        string rawGran = Get(opts, "camp_check_granularity", "auto");
        string gran = rawGran == "auto" ? (pairCamps ? "per_camp" : "per_unit") : rawGran;
        string unitMode = Get(opts, "unit_unlock_mode", "grouped");
        string upgMode = Get(opts, "upgrade_unlock_mode", "shared");
        string entryMode = Get(opts, "mission_entry_mode", "shared");
        string promoMode = Get(opts, "general_promotions", "earned");
        string rawCash = Get(opts, "initial_cash", "world_default");
        int initCash = rawCash switch
        {
            "world_default" => 5000,
            "native" => -1,
            _ => ParseInt(rawCash, 5000),
        };
        int trapPct = Math.Clamp(ParseInt(Get(opts, "trap_percent", "0"), 0), 0, 10);

        // Empirical v3 82-camp pool location estimates (7 main maps, 0-camp / 0-tech Boss, 37 tech buildings).
        // Per-unit average across v3 camps is ~6.85 units/camp (~339 at 7 camps/map, ~292 at 6, ~388 at 8, ~436 at 9).
        int mainMaps = 7;
        int avgUnitsPerCamp7 = 339; // 384 total - 8 vic - 37 tech = 339
        int estCampChecks;
        if (gran == "per_camp")
        {
            int perMapPairs = pairCamps ? (numGens == 9 ? 8 : 2) : 1; // mirror matchups illegal on main maps
            // Exact non-mirror pairing count: for 3 gens (one per faction), 3*7 - 3 = 18; for 9 gens, 9*7 - 7 = 56
            int totalPairMaps = pairCamps ? (numGens * mainMaps - Math.Min(numGens, mainMaps)) : mainMaps;
            estCampChecks = totalPairMaps * campsPerMap;
        }
        else
        {
            int unitsForCount = campsPerMap switch
            {
                6 => 292,
                7 => avgUnitsPerCamp7,
                8 => 388,
                _ => 436,
            };
            int totalPairFactor = pairCamps ? (numGens == 9 ? 8 : 3) : 1;
            estCampChecks = unitsForCount * totalPairFactor;
        }

        int victoryChecks = 8;
        int techLocs = techChecks ? 37 : 0;
        int pgvChecks = perGenVic ? (numGens * mainMaps - Math.Min(numGens, mainMaps)) : 0;
        int totalLocs = victoryChecks + techLocs + pgvChecks + estCampChecks;

        // Core progression estimate mirroring ap_logic_v2._pool_components_v2.
        int coreEntries = entryMode == "pair_specific"
            ? (numGens * mainMaps - Math.Min(numGens, mainMaps) + (numGens - 1))
            : (entryMode == "shared" ? (mainMaps + (numGens - 1)) : 0);
        int coreUnits = unitMode switch
        {
            "grouped" => 19,
            "grouped_per_general" => numGens == 9 ? 110 : 42,
            "individual_shared" => 40,
            "individual_general" => numGens == 9 ? 160 : 58,
            _ => 19,
        };
        int cashNeededCopies = initCash < 0 ? 0 : Math.Max(0, (8500 - initCash + 499) / 500);
        int medals = 7;
        int estCore = medals + coreEntries + coreUnits + cashNeededCopies;

        // Optional / useful estimate.
        int optUpgrades = upgMode == "per_general" ? (numGens == 9 ? 165 : 55) : 34;
        int optPromos = promoMode == "shuffled_optional" ? (numGens == 9 ? 66 : 24) : (promoMode == "shuffled" ? (numGens == 9 ? 66 : 24) : 0);
        int optEconomy = 6 + 2 + 4 + 4 + 3 + 3 + 4; // yield, reserve, prod, discounts, capture, expanded
        int estOptional = optUpgrades + optPromos + optEconomy;

        int slotsLeft = Math.Max(0, totalLocs - estCore);
        int desiredTraps = trapPct > 0 ? (slotsLeft * trapPct) / 100 : 0;
        int totalRequested = estCore + estOptional + desiredTraps;
        bool overflow = totalRequested > totalLocs;
        int excess = Math.Max(0, totalRequested - totalLocs);
        int filler = Math.Max(0, totalLocs - totalRequested);

        string summary = overflow
            ? $"poolOverflowWarning: estimated {estCore} core + {estOptional} optional + {desiredTraps} traps = {totalRequested} exceeds ~{totalLocs} locations by {excess}. Switch camp_check_granularity to per_unit, increase camps_per_mission, or reduce scope/traps."
            : $"OK: ~{totalLocs} locations ({estCore} core + {estOptional} optional + {desiredTraps} traps + ~{filler} filler crates).";

        return new CapacityEstimate(totalLocs, estCore, estOptional, desiredTraps, filler, excess, overflow, summary);
    }

    public static Dictionary<string, string> PresetToOptions(PresetSpec p) => new(StringComparer.Ordinal)
    {
        ["content_mode"] = "combat_lab_v2",
        ["reward_mode"] = "permanent",
        ["general_roster"] = p.GeneralRoster,
        ["camps_per_mission"] = p.CampsPerMission.ToString(),
        ["camp_check_granularity"] = p.CampCheckGranularity,
        ["medals_required_for_boss"] = p.MedalsRequiredForBoss.ToString(),
        ["tech_building_capture_checks"] = p.TechBuildingCaptureChecks ? "true" : "false",
        ["pair_specific_camps"] = p.PairSpecificCamps ? "true" : "false",
        ["per_general_victories"] = p.PerGeneralVictories ? "true" : "false",
        ["mission_entry_mode"] = p.MissionEntryMode,
        ["logic_comfort"] = p.LogicComfort,
        ["unit_unlock_mode"] = p.UnitUnlockMode,
        ["upgrade_unlock_mode"] = p.UpgradeUnlockMode,
        ["general_promotions"] = p.GeneralPromotions,
        ["initial_cash"] = p.InitialCash,
        ["starting_money_cap"] = p.StartingMoneyCap,
        ["supply_yield_cap"] = p.SupplyYieldCap.ToString(),
        ["supply_reserve_cap"] = p.SupplyReserveCap.ToString(),
        ["extra_starting_builder_cap"] = p.ExtraStartingBuilderCap.ToString(),
        ["secondary_income_boost_cap"] = p.SecondaryIncomeBoostCap.ToString(),
        ["cooldown_reduction_cap"] = p.CooldownReductionCap.ToString(),
        ["trap_percent"] = p.TrapPercent.ToString(),
    };

    public static string RenderYaml(PresetSpec p, string playerName)
    {
        var opts = PresetToOptions(p);
        var lines = new List<string>
        {
            $"# GeneralsAP Curated Preset: {p.DisplayName} ({p.Id})",
            $"# {p.Description}",
            $"name: {playerName}",
            $"game: \"{GameName}\"",
            $"{GameName}:",
        };
        foreach (var (k, v) in opts)
            lines.Add($"  {k}: {v}");
        return string.Join("\n", lines) + "\n";
    }

    public static Dictionary<string, string> ParseYamlOptions(string yamlText)
    {
        var result = new Dictionary<string, string>(StringComparer.Ordinal);
        bool inGameSection = false;
        int gameIndent = -1;
        foreach (string rawLine in yamlText.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
        {
            string trimmed = rawLine.Trim();
            if (trimmed.Length == 0 || trimmed.StartsWith('#')) continue;
            int hashIdx = rawLine.IndexOf('#');
            string clean = hashIdx >= 0 ? rawLine[..hashIdx] : rawLine;
            int indent = clean.TakeWhile(c => c == ' ').Count();
            string content = clean.Trim();
            if (content.Equals($"{GameName}:", StringComparison.Ordinal)
                || content.Equals($"\"{GameName}\":", StringComparison.Ordinal)
                || content.Equals($"'{GameName}':", StringComparison.Ordinal))
            {
                inGameSection = true;
                gameIndent = indent;
                continue;
            }
            int colon = content.IndexOf(':');
            if (colon <= 0) continue;
            string key = content[..colon].Trim().Trim('"', '\'');
            string val = content[(colon + 1)..].Trim().Trim('"', '\'');
            if (inGameSection)
            {
                if (indent <= gameIndent)
                {
                    inGameSection = false;
                    continue;
                }
                if (val.Length > 0)
                    result[key] = val;
            }
        }
        return result;
    }

    public static int RunListPresets(bool asJson)
    {
        if (asJson)
        {
            var payload = Presets.Select(p =>
            {
                var est = EstimateCapacity(PresetToOptions(p));
                return new
                {
                    id = p.Id,
                    displayName = p.DisplayName,
                    description = p.Description,
                    options = PresetToOptions(p),
                    estimate = new
                    {
                        estimatedLocations = est.EstimatedLocations,
                        estimatedCore = est.EstimatedCore,
                        estimatedOptional = est.EstimatedOptional,
                        estimatedTraps = est.EstimatedTraps,
                        estimatedFiller = est.EstimatedFiller,
                        excess = est.Excess,
                        poolOverflowWarning = est.PoolOverflowWarning,
                        summary = est.Summary,
                    },
                };
            });
            Console.WriteLine(JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        Console.WriteLine("=== GeneralsAP Curated YAML Presets ===");
        foreach (var p in Presets)
        {
            var est = EstimateCapacity(PresetToOptions(p));
            Console.WriteLine($"- {p.Id} ({p.DisplayName})");
            Console.WriteLine($"    {p.Description}");
            Console.WriteLine($"    {est.Summary}");
        }
        return 0;
    }

    public static int RunGenerateYaml(string presetId, string playerName, string? outPath)
    {
        var preset = FindPreset(presetId);
        if (preset is null)
            throw new ArgumentException($"Unknown preset '{presetId}'. Valid presets: {string.Join(", ", Presets.Select(p => p.Id))}");
        var est = EstimateCapacity(PresetToOptions(preset));
        string yaml = RenderYaml(preset, string.IsNullOrWhiteSpace(playerName) ? "GeneralsPlayer" : playerName.Trim());
        if (!string.IsNullOrWhiteSpace(outPath))
        {
            string full = Path.GetFullPath(outPath);
            string? dir = Path.GetDirectoryName(full);
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            File.WriteAllText(full, yaml, new System.Text.UTF8Encoding(false));
            Console.WriteLine($"Wrote preset '{preset.Id}' to {full}");
            Console.WriteLine(est.Summary);
        }
        else
        {
            Console.Error.WriteLine(est.Summary);
            Console.Write(yaml);
        }
        return est.PoolOverflowWarning ? 2 : 0;
    }

    public static int RunCheckYaml(string yamlPath)
    {
        if (!File.Exists(yamlPath))
            throw new FileNotFoundException($"YAML file not found: {yamlPath}");
        var opts = ParseYamlOptions(File.ReadAllText(yamlPath));
        if (opts.Count == 0)
            throw new InvalidDataException($"No '{GameName}' options section found in {yamlPath}");
        var est = EstimateCapacity(opts);
        Console.WriteLine(est.Summary);
        return est.PoolOverflowWarning ? 2 : 0;
    }

    private static string Get(Dictionary<string, string> d, string k, string fallback) =>
        d.TryGetValue(k, out string? v) && !string.IsNullOrWhiteSpace(v) ? v : fallback;

    private static int ParseInt(string v, int fallback) =>
        int.TryParse(v, out int n) ? n : fallback;

    private static bool ParseBool(string v) =>
        v.Equals("true", StringComparison.OrdinalIgnoreCase)
        || v.Equals("1", StringComparison.Ordinal)
        || v.Equals("yes", StringComparison.OrdinalIgnoreCase);
}
