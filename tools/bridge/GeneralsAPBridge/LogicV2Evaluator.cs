using System.Text.Json;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal sealed record ApHintInfo(
    int LocationId,
    string ItemName,
    string ReceivingPlayer,
    int Flags,
    bool Found);

internal sealed class LogicV2Evaluator
{
    private sealed class Catalog
    {
        public string[] GeneralKeys { get; init; } = [];
        public Dictionary<string, (string Faction, string General, string GeneralKey)> GeneralRoutes { get; init; } = new(StringComparer.Ordinal);
        public string[] MainMapKeys { get; init; } = [];
        public Dictionary<string, string> VictoryMedals { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, string> ItemBindings { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, Dictionary<string, int>> CashFloors { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, int> ComfortCashDelta { get; init; } = new(StringComparer.Ordinal);
        public HashSet<string> ProgressionUpgradeNames { get; init; } = new(StringComparer.Ordinal);
        public HashSet<string> EconomyCreditUpgradeNames { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, int> PlayerSideOilCounts { get; init; } = new(StringComparer.Ordinal);
        public int EcoCreditCap { get; set; } = 1000;
        public int EcoSupplyYieldPerCopy { get; set; } = 150;
        public int EcoSupplyYieldMax { get; set; } = 600;
        public int EcoSupplyReservePerCopy { get; set; } = 250;
        public int EcoSupplyReserveMax { get; set; } = 500;
        public int EcoCaptureBuilding { get; set; } = 400;
        public int EcoSupplyLines { get; set; } = 300;
        public int EcoWorkerShoes { get; set; } = 150;
        public Dictionary<string, Dictionary<string, HashSet<string>>> V4PlayerTargets { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, string[]> Keywords { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, int> BaseConfigToFp { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, List<(string[] Upgrades, int Fp)>> UpgradedByTpl { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<(string Tpl, string UpgKey), int> DefenderToFp { get; init; } = new();
        public Dictionary<(int Afp, int Dfp, int Tier), (int Code, double Ratio)> WinningCells { get; init; } = new();
        public Dictionary<int, List<(string Tpl, string[] Upgrades)>> FpToConfigs { get; init; } = new();
        public Dictionary<string, List<UnitRule>> UnitsByFaction { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, UnitRule> UnitsByLabel { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, FreeUpgradeRow> FreeUpgradesByNative { get; init; } = new(StringComparer.Ordinal);
        public List<FreeUpgradeRow> AllFreeUpgrades { get; init; } = [];
        public List<RosterUpgradeRow> RosterUpgrades { get; init; } = [];
        public List<RosterEffectRow> RosterEffects { get; init; } = [];
        public List<RosterCategoryRow> RosterCategories { get; init; } = [];
        public Dictionary<(string General, string Science), string> PromotionsByGenSci { get; init; } = new();
        public Dictionary<string, string> FriendlyCampNames { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, string> TemplateDisplayNames { get; init; } = new(StringComparer.Ordinal);
        public JsonObject MapGeometry { get; init; } = new();
        public HashSet<string> RosterCategoryKeys { get; init; } = new(StringComparer.Ordinal);
        public HashSet<string> AttachmentRoots { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, string> GlaSneakAttackItems { get; init; } = new(StringComparer.Ordinal);
    }

    private sealed class UnitRule
    {
        public string Faction { get; init; } = "";
        public string EngineLabel { get; init; } = "";
        public string DisplayName { get; init; } = "";
        public bool AlwaysUnlocked { get; init; }
        public HashSet<string> StartingItemIds { get; init; } = new(StringComparer.Ordinal);
        public HashSet<string> SourceUnlockGroupIds { get; init; } = new(StringComparer.Ordinal);
        public string[] AllRequiredItemIds { get; init; } = [];
        public List<(string GeneralKey, ReqNode Req)> Paths { get; init; } = [];
        public string AttachmentParent { get; init; } = "";
        public string IndividualKey { get; init; } = "";
        public string IndividualGeneralItem { get; init; } = "";
        public string IndividualSharedItem { get; init; } = "";
        public string[] GroupedPerGeneralItems { get; init; } = [];
    }

    private sealed class ReqNode
    {
        public string Kind { get; init; } = ""; // all | any | item | science | unresolved
        public string Value { get; init; } = "";
        public ReqNode[] Children { get; init; } = [];
    }

    private sealed class FreeUpgradeRow
    {
        public string Key { get; init; } = "";
        public string ItemName { get; init; } = "";
        public string NativeName { get; init; } = "";
        public string RequiredGroup { get; init; } = "";
        public HashSet<string> Generals { get; init; } = new(StringComparer.Ordinal);
        public Dictionary<string, HashSet<string>> Targets { get; init; } = new(StringComparer.Ordinal);
    }

    private sealed class RosterUpgradeRow
    {
        public int Id { get; init; }
        public string Key { get; init; } = "";
        public string Family { get; init; } = "";
        public string Scope { get; init; } = "";
        public int General { get; init; }
        public string Name { get; init; } = "";
        public int Copies { get; init; }
    }

    private sealed class RosterEffectRow
    {
        public int ItemId { get; init; }
        public string Scope { get; init; } = "";
        public int General { get; init; }
        public string Native { get; init; } = "";
        public int Level { get; init; }
        public bool IsObject { get; init; }
        public HashSet<string> Targets { get; init; } = new(StringComparer.Ordinal);
    }

    private sealed class RosterCategoryRow
    {
        public int General { get; init; }
        public string Category { get; init; } = "";
        public string Name { get; init; } = "";
    }

    internal sealed class ScopePolicy
    {
        public string Roster { get; init; } = "one_per_faction";
        public string Units { get; init; } = "grouped";
        public string Upgrades { get; init; } = "shared";
    }

    internal sealed class KitResult
    {
        public HashSet<int> Fps { get; } = [];
        public Dictionary<int, (string Tpl, string[] Upgrades)> FpBestSource { get; } = new();
        public HashSet<string> Templates { get; } = new(StringComparer.Ordinal);
        public bool HasLethalUnit;
        public bool HasAntiArmorHold;
        public bool HasAntiHeavyArmor;
        public bool HasAntiInfLight;
        public bool HasLightAA;
        public bool HasHeavyAA;
        public bool HasAntiArty;
        public bool HasBaseDetect;
        public bool HasMobileDetect;
        public bool HasBaseDefenses;
        public bool HasMobileProducer;
        public bool HasTechTier;
        public bool HasSecondaryIncome;
        public bool HasWaterCross;
        public bool HasWaterCrossCamp;
        public HashSet<string> BaseBreakerPillars { get; } = new(StringComparer.Ordinal);
    }

    internal sealed class MissionEval
    {
        public bool Legal;
        public string General = "";
        public string MapKey = "";
        public string Comfort = "standard";
        public int Cash;
        public int HoldEconomyCredit;
        public int WinEconomyCredit;
        public bool Opening;
        public bool Hold;
        public bool Win;
        public List<string> MissingOpening { get; } = [];
        public List<string> MissingHold { get; } = [];
        public List<string> MissingWin { get; } = [];
        public KitResult? KitHold;
        public KitResult? KitWin;
    }

    internal sealed class SlotPolicy
    {
        public string UnitUnlockMode = "grouped";
        public string PromotionMode = "earned";
        public string LogicComfort = "standard";
        public int InitialCash = -1;
        public int CashStep = 500;
        public int CashCap = 10000;
        public bool CashRewardsEnabled = true;
        public bool SupplyEconomyEnabled;
        public int SupplyYieldMaxCopies;
        public int SupplyReserveMaxCopies;
        public ScopePolicy? Scope;
        public int MedalsRequiredForBoss = 7;
        public string CampCheckGranularity = "per_unit";
        public bool PairSpecificCamps;
        public bool TechBuildingChecksEnabled;
        public bool PerGeneralVictoriesEnabled;
        public bool HasMissionEntry;
        public string EntryMode = "shared";
        public int StartingGeneral = -1;
        public string StartingOpponent = "";
        public int[] StartingGenerals = [];
        public List<(int General, string Opponent)> StartingPairs = [];
        public int[] EnabledGenerals = [0, 4, 6];
    }

    private static readonly Lazy<Catalog> LazyCatalog = new(LoadCatalog);
    private readonly Catalog _cat = LazyCatalog.Value;

    public static LogicV2Evaluator Shared { get; } = new();

    private static ReqNode ParseReq(JsonObject obj)
    {
        if (obj["all"] is JsonArray allArr)
            return new ReqNode { Kind = "all", Children = allArr.Select(n => ParseReq(n!.AsObject())).ToArray() };
        if (obj["any"] is JsonArray anyArr)
            return new ReqNode { Kind = "any", Children = anyArr.Select(n => ParseReq(n!.AsObject())).ToArray() };
        if (obj["item"] is JsonValue iv)
            return new ReqNode { Kind = "item", Value = iv.GetValue<string>() };
        if (obj["science"] is JsonValue sv)
            return new ReqNode { Kind = "science", Value = sv.GetValue<string>() };
        return new ReqNode { Kind = "unresolved" };
    }

    private static Catalog LoadCatalog()
    {
        JsonObject root = JsonNode.Parse(LogicV2CatalogData.LoadJson())!.AsObject();
        Catalog c = new()
        {
            GeneralKeys = root["generalKeys"]!.AsArray().Select(n => n!.GetValue<string>()).ToArray(),
            MainMapKeys = root["mainMapKeys"]!.AsArray().Select(n => n!.GetValue<string>()).ToArray(),
            MapGeometry = root["mapGeometry"]!.AsObject().DeepClone().AsObject(),
        };
        foreach (var (k, v) in root["generalRoutes"]!.AsObject())
        {
            var o = v!.AsObject();
            c.GeneralRoutes[k] = (o["faction"]!.GetValue<string>(), o["general"]!.GetValue<string>(), o["generalKey"]!.GetValue<string>());
        }
        foreach (var (k, v) in root["victoryMedals"]!.AsObject())
            c.VictoryMedals[k] = v!.GetValue<string>();
        foreach (var (k, v) in root["itemBindings"]!.AsObject())
            c.ItemBindings[k] = v!.GetValue<string>();
        foreach (var (k, v) in root["cashFloors"]!.AsObject())
        {
            Dictionary<string, int> d = new(StringComparer.Ordinal);
            foreach (var (sk, sv) in v!.AsObject()) d[sk] = sv!.GetValue<int>();
            c.CashFloors[k] = d;
        }
        foreach (var (k, v) in root["comfortCashDelta"]!.AsObject())
            c.ComfortCashDelta[k] = v!.GetValue<int>();
        foreach (var n in root["progressionUpgradeNames"]!.AsArray())
            c.ProgressionUpgradeNames.Add(n!.GetValue<string>());
        if (root["economyCreditUpgradeNames"] is JsonArray ecoNames)
            foreach (var n in ecoNames)
                c.EconomyCreditUpgradeNames.Add(n!.GetValue<string>());
        if (root["playerSideOilCounts"] is JsonObject oilObj)
            foreach (var (k, v) in oilObj)
                c.PlayerSideOilCounts[k] = v!.GetValue<int>();
        if (root["economyCredit"] is JsonObject ecoObj)
        {
            c.EcoCreditCap = ecoObj["cap"]?.GetValue<int>() ?? c.EcoCreditCap;
            c.EcoSupplyYieldPerCopy = ecoObj["supplyYieldPerCopy"]?.GetValue<int>() ?? c.EcoSupplyYieldPerCopy;
            c.EcoSupplyYieldMax = ecoObj["supplyYieldMax"]?.GetValue<int>() ?? c.EcoSupplyYieldMax;
            c.EcoSupplyReservePerCopy = ecoObj["supplyReservePerCopy"]?.GetValue<int>() ?? c.EcoSupplyReservePerCopy;
            c.EcoSupplyReserveMax = ecoObj["supplyReserveMax"]?.GetValue<int>() ?? c.EcoSupplyReserveMax;
            c.EcoCaptureBuilding = ecoObj["captureBuilding"]?.GetValue<int>() ?? c.EcoCaptureBuilding;
            c.EcoSupplyLines = ecoObj["supplyLines"]?.GetValue<int>() ?? c.EcoSupplyLines;
            c.EcoWorkerShoes = ecoObj["workerShoes"]?.GetValue<int>() ?? c.EcoWorkerShoes;
        }
        if (root["v4PlayerTargets"] is JsonObject v4pt)
        {
            foreach (var (nat, byGenNode) in v4pt)
            {
                Dictionary<string, HashSet<string>> byGen = new(StringComparer.Ordinal);
                foreach (var (gk, tplArr) in byGenNode!.AsObject())
                    byGen[gk] = tplArr!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal);
                c.V4PlayerTargets[nat] = byGen;
            }
        }
        if (root["glaSneakAttackItems"] is JsonObject gsa)
            foreach (var (k, v) in gsa)
                c.GlaSneakAttackItems[k] = v!.GetValue<string>();
        if (root["attachmentRoots"] is JsonArray aro)
            foreach (var n in aro)
                c.AttachmentRoots.Add(n!.GetValue<string>());
        foreach (var (k, v) in root["keywords"]!.AsObject())
            c.Keywords[k] = v!.AsArray().Select(n => n!.GetValue<string>()).ToArray();

        foreach (var n in root["configToFp"]!.AsArray())
        {
            var arr = n!.AsArray();
            string tpl = arr[0]!.GetValue<string>();
            string[] upgs = arr[1]!.AsArray().Select(u => u!.GetValue<string>()).ToArray();
            int fp = arr[2]!.GetValue<int>();
            if (upgs.Length == 0)
            {
                c.BaseConfigToFp[tpl] = fp;
            }
            else
            {
                if (!c.UpgradedByTpl.TryGetValue(tpl, out var list))
                    c.UpgradedByTpl[tpl] = list = [];
                list.Add((upgs, fp));
            }
            if (!c.FpToConfigs.TryGetValue(fp, out var cfgs))
                c.FpToConfigs[fp] = cfgs = [];
            cfgs.Add((tpl, upgs));
        }

        foreach (var n in root["defenderToFp"]!.AsArray())
        {
            var arr = n!.AsArray();
            string tpl = arr[0]!.GetValue<string>();
            string[] upgs = arr[1]!.AsArray().Select(u => u!.GetValue<string>()).OrderBy(x => x, StringComparer.Ordinal).ToArray();
            int fp = arr[2]!.GetValue<int>();
            c.DefenderToFp[(tpl, string.Join('|', upgs))] = fp;
        }

        var wc = root["winningCells"]!.AsArray();
        for (int i = 0; i + 4 < wc.Count; i += 5)
        {
            int afp = wc[i]!.GetValue<int>();
            int dfp = wc[i + 1]!.GetValue<int>();
            int tier = wc[i + 2]!.GetValue<int>();
            int code = wc[i + 3]!.GetValue<int>();
            double ratio = wc[i + 4]!.GetValue<int>() / 100.0;
            c.WinningCells[(afp, dfp, tier)] = (code, ratio);
        }

        foreach (var n in root["units"]!.AsArray())
        {
            var o = n!.AsObject();
            UnitRule u = new()
            {
                Faction = o["faction"]!.GetValue<string>(),
                EngineLabel = o["engineLabel"]!.GetValue<string>(),
                DisplayName = o["displayName"]!.GetValue<string>(),
                AlwaysUnlocked = o["alwaysUnlocked"]!.GetValue<bool>(),
                StartingItemIds = o["startingItemIds"]!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal),
                SourceUnlockGroupIds = o["sourceUnlockGroupIds"]!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal),
                AllRequiredItemIds = o["allRequiredItemIds"]!.AsArray().Select(x => x!.GetValue<string>()).ToArray(),
                Paths = o["paths"]!.AsArray().Select(p =>
                {
                    var po = p!.AsObject();
                    return (po["generalKey"]!.GetValue<string>(), ParseReq(po["requirements"]!.AsObject()));
                }).ToList(),
                AttachmentParent = o["attachmentParent"]!.GetValue<string>(),
                IndividualKey = o["individualKey"]!.GetValue<string>(),
                IndividualGeneralItem = o["individualGeneralItem"]!.GetValue<string>(),
                IndividualSharedItem = o["individualSharedItem"]!.GetValue<string>(),
                GroupedPerGeneralItems = o["groupedPerGeneralItems"]!.AsArray().Select(x => x!.GetValue<string>()).ToArray(),
            };
            if (!c.UnitsByFaction.TryGetValue(u.Faction, out var list))
                c.UnitsByFaction[u.Faction] = list = [];
            list.Add(u);
            c.UnitsByLabel[u.EngineLabel] = u;
        }

        foreach (var n in root["freeUpgrades"]!.AsArray())
        {
            var o = n!.AsObject();
            Dictionary<string, HashSet<string>> targets = new(StringComparer.Ordinal);
            foreach (var (gk, gv) in o["targets"]!.AsObject())
                targets[gk] = gv!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal);
            FreeUpgradeRow row = new()
            {
                Key = o["key"]!.GetValue<string>(),
                ItemName = o["itemName"]!.GetValue<string>(),
                NativeName = o["nativeName"]!.GetValue<string>(),
                RequiredGroup = o["requiredGroup"]?.GetValue<string>() ?? "",
                Generals = o["generals"]!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal),
                Targets = targets,
            };
            c.FreeUpgradesByNative[row.NativeName] = row;
            c.AllFreeUpgrades.Add(row);
        }

        foreach (var n in root["rosterUpgrades"]!.AsArray())
        {
            var o = n!.AsObject();
            c.RosterUpgrades.Add(new RosterUpgradeRow
            {
                Id = o["id"]!.GetValue<int>(),
                Key = o["key"]!.GetValue<string>(),
                Family = o["family"]!.GetValue<string>(),
                Scope = o["scope"]!.GetValue<string>(),
                General = o["general"]!.GetValue<int>(),
                Name = o["name"]!.GetValue<string>(),
                Copies = o["copies"]!.GetValue<int>(),
            });
        }
        foreach (var n in root["rosterEffects"]!.AsArray())
        {
            var o = n!.AsObject();
            c.RosterEffects.Add(new RosterEffectRow
            {
                ItemId = o["itemId"]!.GetValue<int>(),
                Scope = o["scope"]!.GetValue<string>(),
                General = o["general"]!.GetValue<int>(),
                Native = o["native"]!.GetValue<string>(),
                Level = o["level"]!.GetValue<int>(),
                IsObject = o["object"]!.GetValue<bool>(),
                Targets = o["targets"]!.AsArray().Select(x => x!.GetValue<string>()).ToHashSet(StringComparer.Ordinal),
            });
        }
        foreach (var n in root["rosterCategories"]!.AsArray())
        {
            var o = n!.AsObject();
            RosterCategoryRow row = new()
            {
                General = o["general"]!.GetValue<int>(),
                Category = o["category"]!.GetValue<string>(),
                Name = o["name"]!.GetValue<string>(),
            };
            c.RosterCategories.Add(row);
            c.RosterCategoryKeys.Add(row.Category);
        }
        foreach (var n in root["promotions"]!.AsArray())
        {
            var o = n!.AsObject();
            c.PromotionsByGenSci[(o["general"]!.GetValue<string>(), o["science"]!.GetValue<string>())] = o["itemName"]!.GetValue<string>();
        }
        foreach (var (k, v) in root["friendlyCampNames"]!.AsObject())
            c.FriendlyCampNames[k] = v!.GetValue<string>();
        foreach (var (k, v) in root["templateDisplayNames"]!.AsObject())
            c.TemplateDisplayNames[k] = v!.GetValue<string>();

        return c;
    }

    private static bool ContainsAny(string haystack, string[] needles)
    {
        foreach (string n in needles)
            if (haystack.Contains(n, StringComparison.Ordinal))
                return true;
        return false;
    }

    private static int TierIndex(string tier) => tier switch
    {
        "easy" => 0,
        "medium" => 1,
        "hard" => 2,
        _ => -1,
    };

    public int CashFloor(string mapKey, string stage, string comfort = "standard")
    {
        if (stage == "opening") return 3500;
        int b = _cat.CashFloors[mapKey][stage];
        int delta = _cat.ComfortCashDelta.GetValueOrDefault(comfort, 0);
        return Math.Max(3500, b + delta);
    }

    public int EffectiveCash(SlotPolicy policy, IReadOnlyDictionary<string, int> counts)
    {
        if (policy.InitialCash < 0) return 13000;
        int copies = counts.GetValueOrDefault("Progressive Starting Money", 0);
        if (!policy.CashRewardsEnabled || copies <= 0) return policy.InitialCash;
        int gain = Math.Min(copies * policy.CashStep, Math.Max(0, policy.CashCap));
        return policy.InitialCash + gain;
    }

    public int HoldEconomyCredit(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string mapKey, string genKey, string stage = "hold")
    {
        if (stage == "opening" || policy.InitialCash == -1) return 0;
        int genIndex = Array.IndexOf(_cat.GeneralKeys, genKey);
        string faction = _cat.GeneralRoutes.TryGetValue(genKey, out var rt) ? rt.Faction : "";
        int credit = 0;
        if (mapKey != "superweapon")
        {
            if (policy.SupplyEconomyEnabled && policy.SupplyYieldMaxCopies > 0)
            {
                int syCopies = Math.Min(counts.GetValueOrDefault("Progressive Supply Income", 0), policy.SupplyYieldMaxCopies);
                if (syCopies > 0)
                    credit += Math.Min(_cat.EcoSupplyYieldMax, syCopies * _cat.EcoSupplyYieldPerCopy);
            }
            if (_cat.PlayerSideOilCounts.GetValueOrDefault(mapKey, 0) >= 2
                && ScopedHas("Capture Building", policy.Scope, genIndex, counts))
            {
                credit += _cat.EcoCaptureBuilding;
            }
            if (faction == "USA" && ScopedHas("Supply Lines", policy.Scope, genIndex, counts))
                credit += _cat.EcoSupplyLines;
            else if (faction == "GLA" && ScopedHas("Worker Shoes", policy.Scope, genIndex, counts))
                credit += _cat.EcoWorkerShoes;
        }
        if ((stage == "win" || mapKey == "boss") && policy.SupplyEconomyEnabled && policy.SupplyReserveMaxCopies > 0)
        {
            int srCopies = Math.Min(counts.GetValueOrDefault("Progressive Supply Reserve", 0), policy.SupplyReserveMaxCopies);
            if (srCopies > 0)
                credit += Math.Min(_cat.EcoSupplyReserveMax, srCopies * _cat.EcoSupplyReservePerCopy);
        }
        return Math.Min(_cat.EcoCreditCap, credit);
    }

    public bool NativeGeneralCanEnter(string mapKey, string genKey) =>
        _cat.CashFloors.ContainsKey(mapKey) && _cat.GeneralRoutes.ContainsKey(genKey) && (mapKey == "boss" || mapKey != genKey);

    private bool RawHas(string keyOrItemName, IReadOnlyDictionary<string, int> counts)
    {
        string name = _cat.ItemBindings.TryGetValue(keyOrItemName, out string? mapped) ? mapped : keyOrItemName;
        return counts.GetValueOrDefault(name, 0) > 0;
    }

    private string? ScopedItemName(string key, ScopePolicy? scope, int genIndex)
    {
        if (scope is null) return key;
        if (scope.Upgrades == "per_general")
        {
            var shared = _cat.RosterUpgrades.FirstOrDefault(r => r.Scope == "shared" && r.Name == key);
            if (shared is not null)
            {
                var pg = _cat.RosterUpgrades.FirstOrDefault(r => r.Scope == "per_general" && r.General == genIndex && r.Family == shared.Family);
                return pg?.Name;
            }
        }
        if (scope.Units == "grouped_per_general")
        {
            string resolved = key;
            foreach (string catKey in _cat.RosterCategoryKeys)
            {
                if (catKey == key || (_cat.ItemBindings.TryGetValue(catKey, out string? bName) && bName == key))
                {
                    resolved = catKey;
                    break;
                }
            }
            if (_cat.RosterCategoryKeys.Contains(resolved))
            {
                var row = _cat.RosterCategories.FirstOrDefault(r => r.General == genIndex && r.Category == resolved);
                return row?.Name;
            }
        }
        return key;
    }

    private bool ScopedHas(string key, ScopePolicy? scope, int genIndex, IReadOnlyDictionary<string, int> counts)
    {
        string? name = ScopedItemName(key, scope, genIndex);
        return name is not null && RawHas(name, counts);
    }

    private bool ExprMet(ReqNode node, Func<string, bool> hasFn, Func<string, bool> sciFn, HashSet<string> starting) =>
        node.Kind switch
        {
            "all" => node.Children.All(ch => ExprMet(ch, hasFn, sciFn, starting)),
            "any" => node.Children.Any(ch => ExprMet(ch, hasFn, sciFn, starting)),
            "item" => starting.Contains(node.Value) || hasFn(node.Value),
            "science" => sciFn(node.Value),
            _ => false,
        };

    private bool UnitBuildable(UnitRule u, string routeFaction, string routeGenKey, Func<string, bool> hasFn, Func<string, bool> sciFn)
    {
        if (u.Faction != routeFaction) return false;
        if (!u.Paths.Any(p => p.GeneralKey == routeGenKey)) return false;
        foreach (string req in u.AllRequiredItemIds)
        {
            if (u.AlwaysUnlocked && u.SourceUnlockGroupIds.Contains(req)) continue;
            if (!u.StartingItemIds.Contains(req) && !hasFn(req)) return false;
        }
        return u.Paths.Any(p => p.GeneralKey == routeGenKey && ExprMet(p.Req, hasFn, sciFn, u.StartingItemIds));
    }

    private bool CanFieldUnit(UnitRule u, string unitMode, ScopePolicy? scope, int genIndex, string routeFaction, string routeGenKey,
        IReadOnlyDictionary<string, int> counts, Func<string, bool> sciFn)
    {
        bool scopedHas(string k) => ScopedHas(k, scope, genIndex, counts);
        if (unitMode == "grouped")
            return UnitBuildable(u, routeFaction, routeGenKey, scopedHas, sciFn);

        UnitRule? parent = null;
        if (u.AttachmentParent.Length > 0)
        {
            if (!_cat.UnitsByLabel.TryGetValue(u.AttachmentParent, out parent) || parent.EngineLabel != u.AttachmentParent)
                return false;
        }
        if (u.IndividualKey.Length == 0)
            return u.AlwaysUnlocked && UnitBuildable(u, routeFaction, routeGenKey, scopedHas, sciFn);

        string itemName;
        if (unitMode == "grouped_per_general")
        {
            if (u.GroupedPerGeneralItems.Length == 0)
            {
                if (u.SourceUnlockGroupIds.Count == 1 && u.SourceUnlockGroupIds.Contains("Upgrade_Radar"))
                    return UnitBuildable(u, routeFaction, routeGenKey, scopedHas, sciFn);
                return false;
            }
            if (!u.GroupedPerGeneralItems.All(scopedHas))
                return false;
            itemName = u.GroupedPerGeneralItems[0];
        }
        else if (unitMode == "individual_shared")
        {
            itemName = u.IndividualSharedItem;
        }
        else
        {
            itemName = u.IndividualGeneralItem;
        }

        if (itemName.Length == 0 || !scopedHas(itemName))
            return false;

        HashSet<string> ownGroups = new(u.SourceUnlockGroupIds, StringComparer.Ordinal);
        if (parent is not null)
            ownGroups.UnionWith(parent.SourceUnlockGroupIds);
        bool owned(string k) => ownGroups.Contains(k) || scopedHas(k);
        return (parent is null || UnitBuildable(parent, routeFaction, routeGenKey, owned, sciFn))
            && UnitBuildable(u, routeFaction, routeGenKey, owned, sciFn);
    }

    private bool OwnedRosterUpgrade(int genIndex, string nativeUpgrade, string upgradeScope, IReadOnlyDictionary<string, int> counts)
    {
        var eff = _cat.RosterEffects.FirstOrDefault(e => e.General == genIndex && e.Native == nativeUpgrade && e.Scope == upgradeScope);
        if (eff is null) return false;
        var urow = _cat.RosterUpgrades.FirstOrDefault(r => r.Id == eff.ItemId && r.Scope == upgradeScope);
        if (urow is null) return false;
        return counts.GetValueOrDefault(urow.Name, 0) >= eff.Level;
    }

    private bool CanFieldUpgrade(UnitRule u, string nativeUpgrade, SlotPolicy policy, int genIndex, string genKey,
        string routeFaction, string routeGenKey, IReadOnlyDictionary<string, int> counts, Func<string, bool> sciFn)
    {
        if (policy.Scope is { } scope)
        {
            if (_cat.FreeUpgradesByNative.TryGetValue(nativeUpgrade, out var grow) && grow.RequiredGroup.Length > 0)
            {
                if (!grow.Targets.TryGetValue(genKey, out var gt) || !gt.Contains(u.EngineLabel))
                    return false;
                if (!ScopedHas(grow.RequiredGroup, scope, genIndex, counts))
                    return false;
                return CanFieldUnit(u, policy.UnitUnlockMode, policy.Scope, genIndex, routeFaction, routeGenKey, counts, sciFn);
            }
            var eff = _cat.RosterEffects.FirstOrDefault(e => e.General == genIndex && e.Native == nativeUpgrade && e.Scope == scope.Upgrades);
            if (eff is null) return false;
            var urow = _cat.RosterUpgrades.FirstOrDefault(r => r.Id == eff.ItemId && r.Scope == scope.Upgrades);
            if (urow is null) return false;
            if (counts.GetValueOrDefault(urow.Name, 0) < eff.Level) return false;
            if (nativeUpgrade == "Upgrade_AmericaDroneArmor"
                && !OwnedRosterUpgrade(genIndex, "Upgrade_AmericaBattleDrone", scope.Upgrades, counts)
                && !OwnedRosterUpgrade(genIndex, "Upgrade_AmericaScoutDrone", scope.Upgrades, counts)
                && !OwnedRosterUpgrade(genIndex, "Upgrade_AmericaHellfireDrone", scope.Upgrades, counts))
                return false;
            if (eff.IsObject)
            {
                if (!eff.Targets.Contains(u.EngineLabel)) return false;
            }
            else
            {
                if (!_cat.V4PlayerTargets.TryGetValue(nativeUpgrade, out var byGen)
                    || !byGen.TryGetValue(genKey, out var tset)
                    || !tset.Contains(u.EngineLabel))
                    return false;
            }
            return CanFieldUnit(u, policy.UnitUnlockMode, policy.Scope, genIndex, routeFaction, routeGenKey, counts, sciFn);
        }
        else
        {
            if (!_cat.FreeUpgradesByNative.TryGetValue(nativeUpgrade, out var row)) return false;
            if (!row.Generals.Contains(genKey)) return false;
            if (!row.Targets.TryGetValue(genKey, out var tset) || !tset.Contains(u.EngineLabel)) return false;
            if (!RawHas(row.ItemName, counts)) return false;
            if (row.Key == "drone_armor" && !RawHas("Battle Drones", counts) && !RawHas("Scout Drones", counts)) return false;
            return CanFieldUnit(u, policy.UnitUnlockMode, policy.Scope, genIndex, routeFaction, routeGenKey, counts, sciFn);
        }
    }

    public KitResult BuildableKit(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string genKey, bool allowEarnedScience)
    {
        KitResult kit = new();
        int genIndex = Array.IndexOf(_cat.GeneralKeys, genKey);
        if (genIndex < 0 || !_cat.GeneralRoutes.TryGetValue(genKey, out var route))
            return kit;

        bool sciHas(string science)
        {
            if (policy.PromotionMode == "earned") return allowEarnedScience;
            if (policy.PromotionMode == "shuffled")
            {
                return _cat.PromotionsByGenSci.TryGetValue((genKey, science), out string? pItem)
                    && counts.GetValueOrDefault(pItem, 0) > 0;
            }
            return false; // shuffled_optional
        }

        HashSet<string> aaUnitTypes = new(StringComparer.Ordinal);
        bool hasDurableAntiArmor = false, hasHeavyAntiArmor = false, hasAntiInf = false;
        bool hasFastAA = false, hasAntiArty = false, hasMobileDetect = false;
        bool hasRocketInf = false, hasHumvee = false, hasBattleBus = false;
        bool hasHeli = false, hasPlanes = false, hasHacker = false;
        bool hasSiege = false, hasHeavyBody = false, hasStrikeAir = false;
        bool hasLethal = false;

        if (_cat.UnitsByFaction.TryGetValue(route.Faction, out var facUnits))
        {
            foreach (UnitRule u in facUnits)
            {
                if (_cat.AttachmentRoots.Contains(u.EngineLabel))
                    continue;
                if (!CanFieldUnit(u, policy.UnitUnlockMode, policy.Scope, genIndex, route.Faction, route.GeneralKey, counts, sciHas))
                    continue;
                string tpl = u.EngineLabel;
                kit.Templates.Add(tpl);
                if (tpl.Contains("Hacker", StringComparison.Ordinal))
                {
                    hasHacker = true;
                    continue;
                }

                bool hasBaseFp = _cat.BaseConfigToFp.TryGetValue(tpl, out int baseFp);
                if (hasBaseFp)
                {
                    kit.Fps.Add(baseFp);
                    kit.FpBestSource.TryAdd(baseFp, (tpl, []));
                }

                HashSet<string> unlockedUpgs = new(StringComparer.Ordinal);
                if (_cat.UpgradedByTpl.TryGetValue(tpl, out var upgCfgs))
                {
                    foreach (var (cfgUpgs, uFp) in upgCfgs)
                    {
                        if (cfgUpgs.All(nu => CanFieldUpgrade(u, nu, policy, genIndex, genKey, route.Faction, route.GeneralKey, counts, sciHas)))
                        {
                            kit.Fps.Add(uFp);
                            kit.FpBestSource[uFp] = (tpl, cfgUpgs);
                            foreach (string nu in cfgUpgs) unlockedUpgs.Add(nu);
                        }
                    }
                }

                if (!ContainsAny(tpl, _cat.Keywords["nonLethal"]) && hasBaseFp)
                    hasLethal = true;

                if (ContainsAny(tpl, _cat.Keywords["mobileDetector"]))
                    hasMobileDetect = true;
                if (route.Faction == "USA" && ContainsAny(tpl, _cat.Keywords["scoutDroneCarrier"])
                    && CanFieldUpgrade(u, "Upgrade_AmericaScoutDrone", policy, genIndex, genKey, route.Faction, route.GeneralKey, counts, sciHas))
                    hasMobileDetect = true;

                if ((tpl.Contains("TankOverlord", StringComparison.Ordinal) || tpl.Contains("TankEmperor", StringComparison.Ordinal)) && (
                    unlockedUpgs.Contains("Upgrade_ChinaOverlordGattlingCannon")
                    || CanFieldUpgrade(u, "Upgrade_ChinaOverlordGattlingCannon", policy, genIndex, genKey, route.Faction, route.GeneralKey, counts, sciHas)))
                {
                    hasMobileDetect = true;
                    hasFastAA = true;
                    aaUnitTypes.Add("OverlordGattling");
                }
                if (tpl.Contains("VehicleHelix", StringComparison.Ordinal) && (
                    unlockedUpgs.Contains("Upgrade_ChinaHelixGattlingCannon")
                    || CanFieldUpgrade(u, "Upgrade_ChinaHelixGattlingCannon", policy, genIndex, genKey, route.Faction, route.GeneralKey, counts, sciHas)))
                {
                    hasMobileDetect = true;
                    hasFastAA = true;
                    aaUnitTypes.Add("HelixGattling");
                }

                if (ContainsAny(tpl, _cat.Keywords["rocketInf"])) hasRocketInf = true;
                if (tpl.Contains("VehicleHumvee", StringComparison.Ordinal))
                {
                    hasHumvee = true;
                    if (unlockedUpgs.Contains("Upgrade_AmericaTOWMissile"))
                    {
                        hasDurableAntiArmor = true;
                        hasHeavyAntiArmor = true;
                        aaUnitTypes.Add("HumveeTOW");
                    }
                }
                if (tpl.Contains("VehicleBattleBus", StringComparison.Ordinal)) hasBattleBus = true;
                if (ContainsAny(tpl, _cat.Keywords["heli"])) hasHeli = true;
                if (ContainsAny(tpl, _cat.Keywords["plane"])) hasPlanes = true;

                if (ContainsAny(tpl, _cat.Keywords["durableAntiArmor"])) hasDurableAntiArmor = true;
                if (ContainsAny(tpl, _cat.Keywords["heavyAntiArmor"])) hasHeavyAntiArmor = true;
                if (tpl.Contains("TankScorpion", StringComparison.Ordinal) && unlockedUpgs.Contains("Upgrade_GLAScorpionRocket"))
                    hasHeavyAntiArmor = true;
                if (ContainsAny(tpl, _cat.Keywords["antiInfLight"])) hasAntiInf = true;
                if (tpl.Contains("InfantryRanger", StringComparison.Ordinal) && unlockedUpgs.Contains("Upgrade_AmericaRangerFlashBangGrenade"))
                    hasAntiInf = true;
                if (ContainsAny(tpl, _cat.Keywords["lightAA"]))
                {
                    int us = tpl.LastIndexOf('_');
                    aaUnitTypes.Add(us >= 0 ? tpl[(us + 1)..] : tpl);
                }
                if (ContainsAny(tpl, _cat.Keywords["fastHitscanAA"])) hasFastAA = true;
                if (ContainsAny(tpl, _cat.Keywords["antiArtyMobile"])) hasAntiArty = true;

                if (ContainsAny(tpl, _cat.Keywords["siege"])) hasSiege = true;
                if (ContainsAny(tpl, ["TankOverlord", "TankEmperor", "TankPaladin", "Lazr_AmericaTankCrusader", "TankMarauder", "VehicleBattleBus"]))
                    hasHeavyBody = true;
                if (tpl.Contains("InfantryAngryMob", StringComparison.Ordinal) && unlockedUpgs.Contains("Upgrade_GLAArmTheMob"))
                    hasHeavyBody = true;
                if (tpl.Contains("TankBattleMaster", StringComparison.Ordinal) &&
                    (unlockedUpgs.Contains("Upgrade_ChinaUraniumShells") || unlockedUpgs.Contains("Tank_Upgrade_ChinaTankAutoLoader")))
                    hasHeavyBody = true;
                if (ContainsAny(tpl, ["JetAurora", "JetStealthFighter", "AirF_AmericaJetRaptor", "VehicleHelix", "Nuke_ChinaJetMIG"]))
                    hasStrikeAir = true;
                if (tpl.Contains("VehicleComanche", StringComparison.Ordinal) &&
                    (unlockedUpgs.Contains("Upgrade_ComancheRocketPods") || tpl.Contains("AirF_", StringComparison.Ordinal)))
                    hasStrikeAir = true;
                if (tpl.Contains("JetMIG", StringComparison.Ordinal) && (
                    unlockedUpgs.Contains("Upgrade_ChinaBlackNapalm")
                    || CanFieldUpgrade(u, "Upgrade_ChinaBlackNapalm", policy, genIndex, genKey, route.Faction, route.GeneralKey, counts, sciHas)))
                    hasStrikeAir = true;
            }
        }

        bool hasBaseDef = ScopedHas("Shared_BaseDefenses", policy.Scope, genIndex, counts);
        bool hasWarFactory = ScopedHas("Shared_WarFactoriesArmsDealers", policy.Scope, genIndex, counts);
        bool hasAirfield = ScopedHas("Shared_AirFields", policy.Scope, genIndex, counts);
        bool hasIncomeBldg = ScopedHas("Shared_AltMoneyBuildings", policy.Scope, genIndex, counts);
        bool hasSuperweapon = ScopedHas("Shared_Superweapons", policy.Scope, genIndex, counts);
        bool hasRadarUpgrade = ScopedHas("Upgrade_Radar", policy.Scope, genIndex, counts);

        bool hasTech, hasSecondaryIncome;
        if (route.Faction == "China")
        {
            hasTech = hasBaseDef && hasWarFactory;
            hasSecondaryIncome = hasIncomeBldg && hasWarFactory && hasBaseDef && hasHacker;
        }
        else if (route.Faction == "USA")
        {
            hasTech = ScopedHas("Shared_StrategyBuildings", policy.Scope, genIndex, counts) && (hasWarFactory || hasAirfield);
            hasSecondaryIncome = hasIncomeBldg && hasTech;
        }
        else
        {
            hasTech = ScopedHas("Shared_StrategyBuildings", policy.Scope, genIndex, counts) && hasWarFactory;
            hasSecondaryIncome = hasIncomeBldg && hasTech;
        }

        kit.HasLethalUnit = hasLethal;
        kit.HasAntiArmorHold = hasDurableAntiArmor || (hasRocketInf && (hasBaseDef || hasHumvee || hasBattleBus)) || hasHeli;
        kit.HasAntiHeavyArmor = hasHeavyAntiArmor
            || (hasRocketInf && (hasBaseDef || hasHumvee || hasBattleBus))
            || (hasHeli && (route.Faction == "China" || hasStrikeAir))
            || (hasPlanes && hasStrikeAir);
        kit.HasAntiInfLight = hasAntiInf || hasBaseDef;
        kit.HasLightAA = aaUnitTypes.Count > 0 || hasBaseDef;
        kit.HasHeavyAA = (hasFastAA && (hasBaseDef || aaUnitTypes.Count >= 2))
            || (hasBaseDef && hasRocketInf && (hasHumvee || hasHeli || hasPlanes));
        kit.HasAntiArty = hasAntiArty;
        kit.HasBaseDetect = hasBaseDef || hasMobileDetect;
        kit.HasMobileDetect = hasMobileDetect;
        kit.HasBaseDefenses = hasBaseDef;
        kit.HasMobileProducer = route.Faction == "GLA" ? hasWarFactory : (hasWarFactory || hasAirfield);
        kit.HasTechTier = hasTech;
        kit.HasSecondaryIncome = hasSecondaryIncome;

        if (hasSiege) kit.BaseBreakerPillars.Add("siege");
        if (hasTech && hasHeavyBody) kit.BaseBreakerPillars.Add("heavy_tech");
        if (hasAirfield && hasStrikeAir) kit.BaseBreakerPillars.Add("strike_air");
        if (hasSuperweapon && hasTech) kit.BaseBreakerPillars.Add("superweapon");

        if (route.Faction is "USA" or "China")
        {
            kit.HasWaterCrossCamp = hasAirfield && (hasHeli || hasPlanes);
            kit.HasWaterCross = kit.HasWaterCrossCamp || (hasSuperweapon && hasTech);
        }
        else
        {
            bool hasGlaSneak = policy.PromotionMode == "shuffled_optional"
                ? (_cat.GlaSneakAttackItems.TryGetValue(genKey, out string? sneakItem) && RawHas(sneakItem, counts))
                : allowEarnedScience;
            kit.HasWaterCrossCamp = hasGlaSneak;
            kit.HasWaterCross = (hasSuperweapon && hasTech && hasMobileDetect && hasRadarUpgrade)
                || (hasGlaSneak && hasTech);
        }

        return kit;
    }

    public MissionEval ExplainMission(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string mapKey, string genKey, string? comfortOverride = null)
    {
        string comfort = comfortOverride is "standard" or "tight" or "comfortable" ? comfortOverride : policy.LogicComfort;
        MissionEval ev = new() { MapKey = mapKey, General = genKey, Comfort = comfort };
        if (!NativeGeneralCanEnter(mapKey, genKey))
        {
            ev.Legal = false;
            ev.MissingOpening.Add("illegal_matchup");
            return ev;
        }
        ev.Legal = true;
        int cash = EffectiveCash(policy, counts);
        int holdCredit = HoldEconomyCredit(policy, counts, mapKey, genKey, "hold");
        int winCredit = HoldEconomyCredit(policy, counts, mapKey, genKey, "win");
        int holdCash = cash + holdCredit;
        int winCash = cash + winCredit;
        ev.Cash = cash;
        ev.HoldEconomyCredit = holdCredit;
        ev.WinEconomyCredit = winCredit;
        KitResult kitHold = BuildableKit(policy, counts, genKey, allowEarnedScience: false);
        KitResult kitWin = BuildableKit(policy, counts, genKey, allowEarnedScience: true);
        ev.KitHold = kitHold;
        ev.KitWin = kitWin;

        int oCash = CashFloor(mapKey, "opening", comfort);
        if (cash < oCash) ev.MissingOpening.Add($"cash>={oCash}");
        if (!kitHold.HasLethalUnit) ev.MissingOpening.Add("lethal_unit");
        ev.Opening = ev.MissingOpening.Count == 0;

        if (!ev.Opening) ev.MissingHold.Add("opening");
        int hCash = CashFloor(mapKey, "hold", comfort);
        if (holdCash < hCash) ev.MissingHold.Add($"cash>={hCash}");

        switch (mapKey)
        {
            case "tank":
                if (!kitHold.HasAntiArmorHold) ev.MissingHold.Add("AntiArmor_Hold");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasLightAA) ev.MissingHold.Add("LightAA");
                if (!kitHold.HasMobileProducer) ev.MissingHold.Add("MobileProducer");
                break;
            case "air_force":
                if (!kitHold.HasHeavyAA) ev.MissingHold.Add("HeavyAA");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasBaseDetect) ev.MissingHold.Add("BaseDetect");
                break;
            case "laser":
                if (!kitHold.HasAntiArmorHold) ev.MissingHold.Add("AntiArmor_Hold");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasAntiArty) ev.MissingHold.Add("AntiArty");
                if (!kitHold.HasLightAA) ev.MissingHold.Add("LightAA");
                if (!kitHold.HasBaseDetect) ev.MissingHold.Add("BaseDetect");
                break;
            case "stealth":
            case "toxin":
                if (!kitHold.HasAntiArmorHold) ev.MissingHold.Add("AntiArmor_Hold");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasAntiArty) ev.MissingHold.Add("AntiArty");
                if (!kitHold.HasBaseDetect) ev.MissingHold.Add("BaseDetect");
                break;
            case "nuke":
                if (!kitHold.HasAntiHeavyArmor) ev.MissingHold.Add("AntiHeavyArmor");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasAntiArty) ev.MissingHold.Add("AntiArty");
                if (!kitHold.HasLightAA) ev.MissingHold.Add("LightAA");
                break;
            case "superweapon":
                if (!kitHold.HasHeavyAA) ev.MissingHold.Add("HeavyAA");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (comfort != "tight" && !kitHold.HasSecondaryIncome) ev.MissingHold.Add("SecondaryIncome");
                break;
            case "boss":
                if (!kitHold.HasAntiHeavyArmor) ev.MissingHold.Add("AntiHeavyArmor");
                if (!kitHold.HasAntiInfLight) ev.MissingHold.Add("AntiInf_Light");
                if (!kitHold.HasHeavyAA) ev.MissingHold.Add("HeavyAA");
                if (!kitHold.HasAntiArty) ev.MissingHold.Add("AntiArty");
                if (!kitHold.HasBaseDetect) ev.MissingHold.Add("BaseDetect");
                if (!kitHold.HasSecondaryIncome) ev.MissingHold.Add("SecondaryIncome");
                break;
        }
        string routeFaction = _cat.GeneralRoutes[genKey].Faction;
        bool needsBaseDef = mapKey != "nuke" && !(mapKey == "air_force" && routeFaction == "China");
        if (needsBaseDef && !kitHold.HasBaseDefenses)
            ev.MissingHold.Add("BaseDefenses");
        if (comfort == "comfortable" && mapKey == "nuke" && !kitHold.HasBaseDefenses)
            ev.MissingHold.Add("BaseDefenses(comfortable)");
        ev.Hold = ev.MissingHold.Count == 0;

        if (!ev.Hold) ev.MissingWin.Add("hold");
        int wCash = CashFloor(mapKey, "win", comfort);
        if (winCash < wCash) ev.MissingWin.Add($"cash>={wCash}");
        var pillars = kitWin.BaseBreakerPillars;
        if (mapKey != "boss" && pillars.Count == 0) ev.MissingWin.Add("BaseBreaker(>=1)");
        if (mapKey == "air_force" && !kitWin.HasAntiArmorHold) ev.MissingWin.Add("AntiArmor_Hold");
        if (mapKey is "stealth" or "toxin" && !kitWin.HasMobileDetect) ev.MissingWin.Add("MobileDetect");
        if (mapKey == "stealth" && comfort != "tight" && !kitWin.HasSecondaryIncome) ev.MissingWin.Add("SecondaryIncome");
        if (mapKey == "nuke")
        {
            if (!(kitWin.HasSecondaryIncome || pillars.Contains("strike_air") || pillars.Contains("superweapon")))
                ev.MissingWin.Add("SecondaryIncome|StrikeAir|Superweapon");
            if (comfort != "tight" && !kitWin.HasBaseDefenses) ev.MissingWin.Add("BaseDefenses");
        }
        if (mapKey == "superweapon")
        {
            if (!kitWin.HasWaterCross) ev.MissingWin.Add("WaterCross");
            if (!kitWin.HasSecondaryIncome) ev.MissingWin.Add("SecondaryIncome");
        }
        if (mapKey == "boss")
        {
            if (!kitWin.HasTechTier) ev.MissingWin.Add("TechTier");
            if (pillars.Count < 2) ev.MissingWin.Add("BaseBreaker(>=2_pillars)");
            if (!kitWin.HasMobileDetect) ev.MissingWin.Add("MobileDetect");
            if (!kitWin.HasSecondaryIncome) ev.MissingWin.Add("SecondaryIncome");
        }
        ev.Win = ev.MissingWin.Count == 0;
        return ev;
    }

    private int LookupDefenderFp(string template, IEnumerable<string> upgrades, IEnumerable<string>? weaponSetFlags = null)
    {
        if (weaponSetFlags is not null && weaponSetFlags.Any())
            return -1;
        string key = string.Join('|', upgrades.OrderBy(x => x, StringComparer.Ordinal));
        if (_cat.DefenderToFp.TryGetValue((template, key), out int fp)) return fp;
        return -1;
    }

    private (bool Answers, int BestCode, double BestRatio, int BestAfp) BestCounter(HashSet<int> fps, int dfp, int tierIdx, bool strictHard)
    {
        bool ok = false;
        int bestCode = 0;
        double bestRatio = 0.0;
        int bestAfp = -1;
        foreach (int afp in fps)
        {
            if (!_cat.WinningCells.TryGetValue((afp, dfp, tierIdx), out var cell)) continue;
            bool passes = cell.Code == 2 || (cell.Code == 1 && (!strictHard || cell.Ratio >= 1.45));
            if (passes) ok = true;
            if (cell.Code > bestCode || (cell.Code == bestCode && cell.Ratio > bestRatio))
            {
                bestCode = cell.Code;
                bestRatio = cell.Ratio;
                bestAfp = afp;
            }
        }
        return (ok, bestCode, bestRatio, bestAfp);
    }

    public sealed class CoalitionBossEval
    {
        public bool Legal { get; set; }
        public bool EntryAllowed { get; set; }
        public List<string> UnlockedGenerals { get; } = [];
        public string Comfort { get; set; } = "standard";
        public int Cash { get; set; }
        public int HoldEconomyCredit { get; set; }
        public int WinEconomyCredit { get; set; }
        public bool Opening { get; set; }
        public bool Hold { get; set; }
        public bool Win { get; set; }
        public List<string> Pillars { get; } = [];
        public List<string> MissingOpening { get; } = [];
        public List<string> MissingHold { get; } = [];
        public List<string> MissingWin { get; } = [];
        public Dictionary<string, List<string>> Attribution { get; } = new(StringComparer.Ordinal);
        public Dictionary<string, List<string>> PillarAttribution { get; } = new(StringComparer.Ordinal);
    }

    public CoalitionBossEval ExplainCoalitionBoss(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string? comfortOverride = null)
    {
        string comfort = comfortOverride is "standard" or "tight" or "comfortable" ? comfortOverride : policy.LogicComfort;
        CoalitionBossEval ev = new() { Comfort = comfort };

        List<string> unlockedGens = policy.EnabledGenerals
            .Select(i => _cat.GeneralKeys[i])
            .Where(g => NativeGeneralCanEnter("boss", g) && IsGeneralUnlocked(policy, counts, g))
            .Distinct(StringComparer.Ordinal)
            .OrderBy(g => g, StringComparer.Ordinal)
            .ToList();
        ev.UnlockedGenerals.AddRange(unlockedGens);
        ev.Legal = unlockedGens.Count > 0;

        int ownedMedals = _cat.VictoryMedals.Values.Count(m => counts.GetValueOrDefault(m, 0) > 0);
        ev.EntryAllowed = ev.Legal && ownedMedals >= policy.MedalsRequiredForBoss;

        int cash = EffectiveCash(policy, counts);
        int holdCredit = unlockedGens.Count == 0 ? 0 : unlockedGens.Max(g => HoldEconomyCredit(policy, counts, "boss", g, "hold"));
        int winCredit = unlockedGens.Count == 0 ? 0 : unlockedGens.Max(g => HoldEconomyCredit(policy, counts, "boss", g, "win"));
        int holdCash = cash + holdCredit;
        int winCash = cash + winCredit;
        ev.Cash = cash;
        ev.HoldEconomyCredit = holdCredit;
        ev.WinEconomyCredit = winCredit;

        string[] capKeys =
        [
            "lethalUnit", "antiHeavyArmor", "antiInfLight", "heavyAA", "antiArty",
            "baseDetect", "baseDefenses", "secondaryIncome",
            "techTier", "mobileDetect", "secondaryIncomeWin",
        ];
        foreach (string k in capKeys) ev.Attribution[k] = [];

        foreach (string g in unlockedGens)
        {
            KitResult kitH = BuildableKit(policy, counts, g, allowEarnedScience: false);
            KitResult kitW = BuildableKit(policy, counts, g, allowEarnedScience: true);

            if (kitH.HasLethalUnit) ev.Attribution["lethalUnit"].Add(g);
            if (kitH.HasAntiHeavyArmor) ev.Attribution["antiHeavyArmor"].Add(g);
            if (kitH.HasAntiInfLight) ev.Attribution["antiInfLight"].Add(g);
            if (kitH.HasHeavyAA) ev.Attribution["heavyAA"].Add(g);
            if (kitH.HasAntiArty) ev.Attribution["antiArty"].Add(g);
            if (kitH.HasBaseDetect) ev.Attribution["baseDetect"].Add(g);
            if (kitH.HasBaseDefenses) ev.Attribution["baseDefenses"].Add(g);
            if (kitH.HasSecondaryIncome) ev.Attribution["secondaryIncome"].Add(g);

            if (kitW.HasTechTier) ev.Attribution["techTier"].Add(g);
            if (kitW.HasMobileDetect) ev.Attribution["mobileDetect"].Add(g);
            if (kitW.HasSecondaryIncome) ev.Attribution["secondaryIncomeWin"].Add(g);

            foreach (string pillar in kitW.BaseBreakerPillars.OrderBy(p => p, StringComparer.Ordinal))
            {
                if (!ev.PillarAttribution.TryGetValue(pillar, out List<string>? plist))
                {
                    plist = [];
                    ev.PillarAttribution[pillar] = plist;
                }
                plist.Add(g);
            }
        }
        ev.Pillars.AddRange(ev.PillarAttribution.Keys.OrderBy(p => p, StringComparer.Ordinal));

        int oCash = CashFloor("boss", "opening", comfort);
        if (unlockedGens.Count == 0) ev.MissingOpening.Add("unlocked_general");
        if (cash < oCash) ev.MissingOpening.Add($"cash>={oCash}");
        if (ev.Attribution["lethalUnit"].Count == 0) ev.MissingOpening.Add("lethal_unit");
        ev.Opening = ev.MissingOpening.Count == 0;

        if (!ev.Opening) ev.MissingHold.Add("opening");
        int hCash = CashFloor("boss", "hold", comfort);
        if (holdCash < hCash) ev.MissingHold.Add($"cash>={hCash}");
        if (ev.Attribution["antiHeavyArmor"].Count == 0) ev.MissingHold.Add("AntiHeavyArmor");
        if (ev.Attribution["antiInfLight"].Count == 0) ev.MissingHold.Add("AntiInf_Light");
        if (ev.Attribution["heavyAA"].Count == 0) ev.MissingHold.Add("HeavyAA");
        if (ev.Attribution["antiArty"].Count == 0) ev.MissingHold.Add("AntiArty");
        if (ev.Attribution["baseDetect"].Count == 0) ev.MissingHold.Add("BaseDetect");
        if (ev.Attribution["secondaryIncome"].Count == 0) ev.MissingHold.Add("SecondaryIncome");
        if (ev.Attribution["baseDefenses"].Count == 0) ev.MissingHold.Add("BaseDefenses");
        ev.Hold = ev.MissingHold.Count == 0;

        if (!ev.Hold) ev.MissingWin.Add("hold");
        int wCash = CashFloor("boss", "win", comfort);
        if (winCash < wCash) ev.MissingWin.Add($"cash>={wCash}");
        if (ev.Attribution["techTier"].Count == 0) ev.MissingWin.Add("TechTier");
        if (ev.Pillars.Count < 2) ev.MissingWin.Add("BaseBreaker(>=2_pillars)");
        if (ev.Attribution["mobileDetect"].Count == 0) ev.MissingWin.Add("MobileDetect");
        if (ev.Attribution["secondaryIncomeWin"].Count == 0) ev.MissingWin.Add("SecondaryIncome");
        ev.Win = ev.MissingWin.Count == 0;
        return ev;
    }

    public bool IsGeneralUnlocked(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string genKey)
    {
        int idx = Array.IndexOf(_cat.GeneralKeys, genKey);
        if (idx < 0 || !policy.EnabledGenerals.Contains(idx)) return false;
        if (!policy.HasMissionEntry) return true;
        return counts.GetValueOrDefault($"Playable General: {genKey}", 0) > 0;
    }

    public bool CanGeneralEnterMap(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string mapKey, string genKey)
    {
        if (!NativeGeneralCanEnter(mapKey, genKey)) return false;
        if (!IsGeneralUnlocked(policy, counts, genKey)) return false;
        if (mapKey == "boss")
            return _cat.VictoryMedals.Values.Count(m => counts.GetValueOrDefault(m, 0) > 0) >= policy.MedalsRequiredForBoss;
        if (!policy.HasMissionEntry) return true;
        if (policy.EntryMode == "pair_specific")
            return counts.GetValueOrDefault($"Mission Entry: {genKey} vs {mapKey}", 0) > 0;
        return counts.GetValueOrDefault($"Mission Entry: {mapKey}", 0) > 0;
    }

    public bool TechBuildingAccessForGeneral(
        SlotPolicy policy,
        IReadOnlyDictionary<string, int> counts,
        string mapKey,
        string safetyTier,
        double y,
        bool islandRestricted,
        string genKey,
        out List<string> missing,
        string? comfortOverride = null)
    {
        missing = [];
        int genIndex = Array.IndexOf(_cat.GeneralKeys, genKey);
        if (genIndex < 0 || !NativeGeneralCanEnter(mapKey, genKey))
        {
            missing.Add("illegal_matchup");
            return false;
        }
        if (!IsGeneralUnlocked(policy, counts, genKey))
        {
            missing.Add($"Playable General: {genKey}");
            return false;
        }
        if (!CanGeneralEnterMap(policy, counts, mapKey, genKey))
        {
            missing.Add(mapKey == "boss" ? $"medals>={policy.MedalsRequiredForBoss}" : $"Mission Entry: {mapKey}");
            return false;
        }
        if (!ScopedHas("Capture Building", policy.Scope, genIndex, counts))
            missing.Add("Capture Building");

        string tier = safetyTier.Trim().ToLowerInvariant();
        if (tier is not ("opening" or "hold" or "win"))
        {
            missing.Add($"unknown_safety_tier:{safetyTier}");
            return false;
        }

        MissionEval ev = ExplainMission(policy, counts, mapKey, genKey, comfortOverride);
        string faction = _cat.GeneralRoutes[genKey].Faction;
        int effCash = EffectiveCash(policy, counts);
        if (tier == "opening" && !ev.Opening)
        {
            foreach (string m in ev.MissingOpening)
                missing.Add(FriendlyMissing(m, faction, policy, effCash));
        }
        else if (tier == "hold" && !ev.Hold)
        {
            foreach (string m in ev.MissingHold)
                missing.Add(FriendlyMissing(m, faction, policy, effCash + ev.HoldEconomyCredit));
        }
        else if (tier == "win" && !ev.Win)
        {
            foreach (string m in ev.MissingWin)
                missing.Add(FriendlyMissing(m, faction, policy, effCash + ev.WinEconomyCredit));
        }

        bool effIsland = islandRestricted || (mapKey == "superweapon" && y > 1340.0);
        if (effIsland)
        {
            KitResult kit = tier == "opening" ? ev.KitHold! : ev.KitWin!;
            if (!kit.HasWaterCrossCamp)
                missing.Add(faction == "GLA" ? "Sneak Attack (off-island)" : "Airfield + Aircraft (off-island)");
        }

        return missing.Count == 0;
    }

    public bool CampAccessForGeneral(SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string mapKey, string tier, double centerY,
        List<int> defenderFps, string genKey, string? comfortOverride = null)
    {
        if (!CanGeneralEnterMap(policy, counts, mapKey, genKey)) return false;
        if (defenderFps.Any(dfp => dfp < 0)) return false;
        int tIdx = TierIndex(tier);
        if (tIdx < 0) return false;
        MissionEval ev = ExplainMission(policy, counts, mapKey, genKey, comfortOverride);
        if (tier == "easy" && !ev.Opening) return false;
        if (tier == "medium" && !ev.Hold) return false;
        if (tier == "hard" && !ev.Win) return false;
        KitResult kit = tier == "easy" ? ev.KitHold! : ev.KitWin!;
        if (mapKey == "superweapon" && centerY > 1340.0 && !kit.HasWaterCrossCamp) return false;
        bool strict = tier == "hard";
        return defenderFps.All(dfp => BestCounter(kit.Fps, dfp, tIdx, strict).Answers);
    }

    private static void ApplySupplyEconomyPolicy(SlotPolicy policy, JsonObject? sep)
    {
        if (sep is null) return;
        int ver = sep["schemaVersion"]?.GetValue<int>() ?? 1;
        policy.SupplyEconomyEnabled = true;
        if (ver == 2)
        {
            int yStep = sep["yieldStepPercent"]?.GetValue<int>() ?? 0;
            int yCap = sep["yieldCapPercent"]?.GetValue<int>() ?? 0;
            int rStep = sep["reserveBoxes"]?.GetValue<int>() ?? 0;
            int rCap = sep["reserveCapBoxes"]?.GetValue<int>() ?? 0;
            policy.SupplyYieldMaxCopies = yStep > 0 ? (yCap + yStep - 1) / yStep : 0;
            policy.SupplyReserveMaxCopies = rStep > 0 ? (rCap + rStep - 1) / rStep : 0;
        }
        else
        {
            policy.SupplyYieldMaxCopies = sep["yieldCopies"]?.GetValue<int>() ?? 2;
            policy.SupplyReserveMaxCopies = sep["reserveCopies"]?.GetValue<int>() ?? 2;
        }
    }

    public static SlotPolicy ParseSlotPolicy(JsonObject slot)
    {
        SlotPolicy p = new();
        if (slot["logicComfort"] is JsonValue lcv && lcv.TryGetValue<string>(out string? lc) && lc is "standard" or "tight" or "comfortable")
            p.LogicComfort = lc;
        if (slot["promotionPolicy"] is JsonObject pp && pp["mode"] is JsonValue pm && pm.TryGetValue<string>(out string? pmode))
            p.PromotionMode = pmode;
        if (slot["unitUnlockPolicy"] is JsonObject up && up["mode"] is JsonValue um && um.TryGetValue<string>(out string? umode))
            p.UnitUnlockMode = umode;
        if (slot["startingMoneyPolicy"] is JsonObject mp)
        {
            p.InitialCash = mp["initialCash"]?.GetValue<int>() ?? -1;
            p.CashStep = mp["step"]?.GetValue<int>() ?? 500;
            p.CashCap = mp["cap"]?.GetValue<int>() ?? 10000;
            p.CashRewardsEnabled = mp["rewardsEnabled"]?.GetValue<bool>() ?? true;
        }
        ApplySupplyEconomyPolicy(p, slot["supplyEconomyPolicy"] as JsonObject);
        if (slot["rosterScopePolicy"] is JsonObject sp)
        {
            p.Scope = new ScopePolicy
            {
                Roster = sp["roster"]?.GetValue<string>() ?? "one_per_faction",
                Units = sp["units"]?.GetValue<string>() ?? p.UnitUnlockMode,
                Upgrades = sp["upgrades"]?.GetValue<string>() ?? "shared",
            };
            p.UnitUnlockMode = p.Scope.Units;
        }
        if (slot["starterGenerals"] is JsonArray sg)
            p.EnabledGenerals = sg.Select(n => n!.GetValue<int>()).ToArray();
        if (slot["medalsRequiredForBoss"] is JsonValue mrbV && mrbV.TryGetValue<int>(out int mrb))
            p.MedalsRequiredForBoss = Math.Clamp(mrb, 4, 7);
        if (slot["campCheckGranularity"] is JsonValue ccgV && ccgV.TryGetValue<string>(out string? ccg)
            && ccg is "per_unit" or "per_camp")
            p.CampCheckGranularity = ccg;
        if (slot["pairSpecificCamps"] is JsonValue pscV && pscV.TryGetValue<bool>(out bool psc))
            p.PairSpecificCamps = psc;
        if (slot["techBuildingChecksEnabled"] is JsonValue tbV && tbV.TryGetValue<bool>(out bool tbe))
            p.TechBuildingChecksEnabled = tbe;
        if (slot["perGeneralVictoriesEnabled"] is JsonValue pgvV && pgvV.TryGetValue<bool>(out bool pgve))
            p.PerGeneralVictoriesEnabled = pgve;
        if (slot["missionEntryPolicy"] is JsonObject ep)
        {
            p.HasMissionEntry = true;
            p.EntryMode = ep["mode"]?.GetValue<string>() ?? "shared";
            p.StartingGeneral = ep["startingGeneral"]?.GetValue<int>() ?? -1;
            p.StartingOpponent = ep["startingOpponent"]?.GetValue<string>() ?? "";
            if (ep["enabledGenerals"] is JsonArray eg)
                p.EnabledGenerals = eg.Select(n => n!.GetValue<int>()).ToArray();
            if (ep["startingGenerals"] is JsonArray stg && stg.Count > 0)
                p.StartingGenerals = stg.Select(n => n!.GetValue<int>()).ToArray();
            else if (p.StartingGeneral >= 0)
                p.StartingGenerals = [p.StartingGeneral];
            if (ep["startingPairs"] is JsonArray stp && stp.Count > 0)
            {
                foreach (var pn in stp)
                {
                    if (pn is JsonObject po)
                    {
                        int g = po["general"]?.GetValue<int>() ?? -1;
                        string opp = po["opponent"]?.GetValue<string>() ?? "";
                        if (g >= 0 && opp.Length > 0)
                            p.StartingPairs.Add((g, opp));
                    }
                }
            }
            else if (p.StartingGeneral >= 0 && p.StartingOpponent.Length > 0)
            {
                p.StartingPairs.Add((p.StartingGeneral, p.StartingOpponent));
            }
        }
        return p;
    }

    private string FriendlyMissing(string code, string faction, SlotPolicy policy, int currentCash)
    {
        if (code.StartsWith("cash>=", StringComparison.Ordinal) && int.TryParse(code[6..], out int floor))
        {
            int diff = Math.Max(0, floor - currentCash);
            int copies = policy.CashStep > 0 ? (diff + policy.CashStep - 1) / policy.CashStep : 0;
            return $"Cash ${floor:N0} (-${diff:N0}, +{copies})";
        }
        return code switch
        {
            "illegal_matchup" => "Mirror matchup (illegal in Challenge)",
            "lethal_unit" => "Any combat unit",
            "opening" => "Opening gate",
            "hold" => "Hold gate",
            "AntiArmor_Hold" => "Anti-Armor (Tanks / RPG+Defense / Heli)",
            "AntiHeavyArmor" => "Heavy Anti-Armor (Tanks / Rockets / Strike Air)",
            "AntiInf_Light" => "Anti-Infantry (MG Vehicle / Flame / Defenses)",
            "LightAA" => "Light Anti-Air (AA unit or Base Defenses)",
            "HeavyAA" => "Heavy Anti-Air (Hitscan AA + Base Defenses)",
            "AntiArty" => "Mobile Anti-Artillery",
            "BaseDetect" => "Base Stealth Detection (Defenses or Detector)",
            "MobileDetect" => faction switch
            {
                "USA" => "Mobile Detector (Scout Drones / Pathfinder / Sentry)",
                "China" => "Mobile Detector (Outpost / Crawler / Lotus / Overlord Gat / Helix Gat)",
                _ => "Mobile Detector (Radar Van)",
            },
            "BaseDefenses" => "Base Defenses",
            "MobileProducer" => faction == "GLA" ? "Arms Dealer" : "War Factory or Airfield",
            "BaseDefenses|AntiArmor_Hold" => "Base Defenses or Anti-Armor",
            "BaseDefenses(comfortable)" => "Base Defenses (comfortable preset)",
            "TechTier" => faction == "China"
                ? "Propaganda Center (Base Defenses + War Factory)"
                : faction == "USA" ? "Strategy Center (Strategy + WF/Airfield)" : "GLA Palace (Strategy + Arms Dealer)",
            "SecondaryIncome" => faction switch
            {
                "USA" => "Supply Drop Zone (Income + Strategy + WF/Airfield)",
                "China" => "Internet Center + Hacker (Income + Def + WF + Hacker)",
                _ => "Black Market (Income + Palace + Arms Dealer)",
            },
            "WaterCross" => faction switch
            {
                "USA" => "WaterCross (Airfield + Air, or Particle Cannon)",
                "China" => "WaterCross (Airfield + Helix/MiG, or Nuke)",
                _ => "WaterCross (SCUD Storm + Radar + Radar Van, or Sneak Attack + Palace)",
            },
            "SecondaryIncome|StrikeAir|Superweapon" => "Secondary Income, Strike Air, or Superweapon",
            "BaseBreaker(>=1)" => "BaseBreaker (Siege / Heavy+Tech / Strike Air / SW)",
            "BaseBreaker(>=2_pillars)" => "2+ BaseBreaker Pillars (Siege / Heavy / Air / SW)",
            _ => code,
        };
    }

    private string DisplayUnit(string template)
    {
        if (_cat.TemplateDisplayNames.TryGetValue(template, out string? name) && name.Length > 0)
            return name;
        if (_cat.UnitsByLabel.TryGetValue(template, out var u) && u.DisplayName.Length > 0)
            return u.DisplayName;
        return template;
    }

    public JsonObject BuildLogicMapState(
        JsonObject slotData,
        IReadOnlyDictionary<string, int> realItemCounts,
        ISet<int> localCompletedLocations,
        ISet<int> serverAckLocations,
        IReadOnlyDictionary<int, ApHintInfo> hints,
        int hintPoints,
        int hintCost,
        JsonObject? whatIfRequest = null)
    {
        SlotPolicy policy = ParseSlotPolicy(slotData);
        Dictionary<string, int> effectiveCounts = new(realItemCounts, StringComparer.Ordinal);

        int reqId = 0;
        bool whatIfActive = false;
        List<string> virtualAdd = [];
        List<string> virtualRemove = [];
        int cashDeltaCopies = 0;
        string? comfortOverride = null;

        if (whatIfRequest is not null)
        {
            reqId = whatIfRequest["requestId"]?.GetValue<int>() ?? 0;
            if (whatIfRequest["virtualAdd"] is JsonArray va)
            {
                foreach (var n in va)
                {
                    string s = n?.GetValue<string>() ?? "";
                    if (s.Length > 0)
                    {
                        virtualAdd.Add(s);
                        effectiveCounts[s] = effectiveCounts.GetValueOrDefault(s, 0) + 1;
                    }
                }
            }
            if (whatIfRequest["virtualRemove"] is JsonArray vr)
            {
                foreach (var n in vr)
                {
                    string s = n?.GetValue<string>() ?? "";
                    if (s.Length > 0)
                    {
                        virtualRemove.Add(s);
                        int cur = effectiveCounts.GetValueOrDefault(s, 0);
                        if (cur > 0) effectiveCounts[s] = cur - 1;
                    }
                }
            }
            cashDeltaCopies = whatIfRequest["cashDeltaCopies"]?.GetValue<int>() ?? 0;
            if (cashDeltaCopies != 0)
            {
                int cur = effectiveCounts.GetValueOrDefault("Progressive Starting Money", 0);
                effectiveCounts["Progressive Starting Money"] = Math.Max(0, cur + cashDeltaCopies);
            }
            if (whatIfRequest["comfortOverride"] is JsonValue cv && cv.TryGetValue<string>(out string? co)
                && co is "standard" or "tight" or "comfortable")
            {
                comfortOverride = co;
            }
            whatIfActive = virtualAdd.Count > 0 || virtualRemove.Count > 0 || cashDeltaCopies != 0 || comfortOverride is not null;
        }

        string[] enabledGenKeys = policy.EnabledGenerals
            .Where(i => i >= 0 && i < _cat.GeneralKeys.Length)
            .Select(i => _cat.GeneralKeys[i])
            .ToArray();
        string[] unlockedGenKeys = enabledGenKeys.Where(g => IsGeneralUnlocked(policy, effectiveCounts, g)).ToArray();
        string[] realUnlockedGenKeys = enabledGenKeys.Where(g => IsGeneralUnlocked(policy, realItemCounts, g)).ToArray();

        string activeComfort = comfortOverride ?? policy.LogicComfort;
        int effCash = EffectiveCash(policy, effectiveCounts);
        int realCash = EffectiveCash(policy, realItemCounts);
        int cashCopiesOwned = effectiveCounts.GetValueOrDefault("Progressive Starting Money", 0);
        int cashCopiesMax = policy.CashStep > 0 && policy.InitialCash >= 0 && policy.CashRewardsEnabled
            ? Math.Max(0, (policy.CashCap + policy.CashStep - 1) / policy.CashStep)
            : 0;
        int syCopiesOwned = effectiveCounts.GetValueOrDefault("Progressive Supply Income", 0);
        int srCopiesOwned = effectiveCounts.GetValueOrDefault("Progressive Supply Reserve", 0);

        List<string> medalsOwned = _cat.VictoryMedals
            .Where(kv => effectiveCounts.GetValueOrDefault(kv.Value, 0) > 0)
            .Select(kv => kv.Key)
            .OrderBy(x => x, StringComparer.Ordinal)
            .ToList();

        // Candidate single-item pool for What-If drawer + nearest-counter + Next Best Unlocks
        List<(string ItemName, string Category, string ShortLabel)> trackableItems = BuildTrackableItems(policy, enabledGenKeys);

        JsonObject mapsJson = new();
        JsonObject slotMaps = slotData["maps"]!.AsObject();
        int totalChecks = 0, totalCleared = 0, totalConfirmed = 0, totalInLogic = 0, totalYellow = 0, totalHinted = 0;
        int realInLogic = 0;
        List<string> holdsOpened = [];
        List<string> winsOpened = [];

        string[] mapOrder = ["air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"];
        foreach (string mk in mapOrder)
        {
            if (slotMaps[mk] is not JsonObject smap) continue;
            JsonObject? geom = _cat.MapGeometry[mk] as JsonObject;
            int worldW = geom?["worldWidth"]?.GetValue<int>() ?? 3000;
            int worldH = geom?["worldHeight"]?.GetValue<int>() ?? 3000;
            int waterBarrierY = geom?["waterBarrierY"] is JsonValue wv && wv.TryGetValue<int>(out int wy) ? wy : -1;

            JsonObject routesJson = new();
            string bestGen = "";
            int bestScore = -1;
            bool anyEntryAllowed = false;
            bool anyRealHold = false, anySimHold = false, anyRealWin = false, anySimWin = false, anySimWinHard = false;

            Dictionary<string, MissionEval> evalByGen = new(StringComparer.Ordinal);
            Dictionary<string, bool> winHardByGen = new(StringComparer.Ordinal);
            foreach (string gk in enabledGenKeys)
            {
                int gIdx = Array.IndexOf(_cat.GeneralKeys, gk);
                bool gUnlocked = IsGeneralUnlocked(policy, effectiveCounts, gk);
                bool gEntry = CanGeneralEnterMap(policy, effectiveCounts, mk, gk);
                bool hasCaptureForGen = gIdx >= 0 && ScopedHas("Capture Building", policy.Scope, gIdx, effectiveCounts);
                if (gEntry) anyEntryAllowed = true;
                MissionEval ev = ExplainMission(policy, effectiveCounts, mk, gk, activeComfort);
                evalByGen[gk] = ev;
                bool tightWin = ev.Legal && (activeComfort == "tight"
                    ? ev.Win
                    : (ev.Win || ExplainMission(policy, effectiveCounts, mk, gk, "tight").Win));
                bool winHard = gEntry && !ev.Win && (ev.Hold || tightWin);
                winHardByGen[gk] = winHard;
                if (gEntry && ev.Hold) anySimHold = true;
                if (gEntry && ev.Win) anySimWin = true;
                if (winHard) anySimWinHard = true;

                if (whatIfActive && CanGeneralEnterMap(policy, realItemCounts, mk, gk))
                {
                    MissionEval rev = ExplainMission(policy, realItemCounts, mk, gk);
                    if (rev.Hold) anyRealHold = true;
                    if (rev.Win) anyRealWin = true;
                }

                string faction = _cat.GeneralRoutes[gk].Faction;
                int score = (gEntry ? 256 : 0) + (gUnlocked ? 128 : 0)
                    + (ev.Win ? 64 : 0) + (ev.Hold ? 32 : 0) + (ev.Opening ? 16 : 0)
                    + (tightWin ? 4 : 0) + (ev.Legal ? 1 : 0);
                if (score > bestScore) { bestScore = score; bestGen = gk; }

                routesJson[gk] = new JsonObject
                {
                    ["legal"] = ev.Legal,
                    ["unlocked"] = gUnlocked,
                    ["entryAllowed"] = gEntry,
                    ["opening"] = ev.Opening,
                    ["hold"] = ev.Hold,
                    ["win"] = ev.Win,
                    ["winHard"] = winHard,
                    ["hasCaptureBuilding"] = hasCaptureForGen,
                    ["hasWaterCross"] = ev.KitWin?.HasWaterCross ?? false,
                    ["hasWaterCrossCamp"] = ev.KitWin?.HasWaterCrossCamp ?? false,
                    ["hasMobileProducer"] = ev.KitHold?.HasMobileProducer ?? false,
                    ["holdEconomyCredit"] = ev.HoldEconomyCredit,
                    ["winEconomyCredit"] = ev.WinEconomyCredit,
                    ["pillars"] = new JsonArray((ev.KitWin?.BaseBreakerPillars.OrderBy(x => x).Select(x => (JsonNode)x).ToArray()) ?? []),
                    ["cashFloors"] = new JsonObject
                    {
                        ["opening"] = CashFloor(mk, "opening", activeComfort),
                        ["hold"] = CashFloor(mk, "hold", activeComfort),
                        ["win"] = CashFloor(mk, "win", activeComfort),
                    },
                    ["missingOpening"] = new JsonArray(ev.MissingOpening.Select(m => (JsonNode)FriendlyMissing(m, faction, policy, effCash)).ToArray()),
                    ["missingHold"] = new JsonArray(ev.MissingHold.Select(m => (JsonNode)FriendlyMissing(m, faction, policy, effCash + ev.HoldEconomyCredit)).ToArray()),
                    ["missingWin"] = new JsonArray(ev.MissingWin.Select(m => (JsonNode)FriendlyMissing(m, faction, policy, effCash + ev.WinEconomyCredit)).ToArray()),
                };
            }

            CoalitionBossEval? coalBoss = null;
            JsonObject? coalitionRouteJson = null;
            if (mk == "boss")
            {
                coalBoss = ExplainCoalitionBoss(policy, effectiveCounts, activeComfort);
                CoalitionBossEval coalTight = ExplainCoalitionBoss(policy, effectiveCounts, "tight");
                bool coalTightWin = coalBoss.EntryAllowed && (activeComfort == "tight" ? coalBoss.Win : (coalBoss.Win || coalTight.Win));
                bool coalWinHard = coalBoss.EntryAllowed && !coalBoss.Win && (coalBoss.Hold || coalTightWin);
                anyEntryAllowed = coalBoss.EntryAllowed;
                anySimHold = coalBoss.EntryAllowed && coalBoss.Hold;
                anySimWin = coalBoss.EntryAllowed && coalBoss.Win;
                anySimWinHard = coalWinHard;
                if (whatIfActive)
                {
                    CoalitionBossEval coalReal = ExplainCoalitionBoss(policy, realItemCounts, activeComfort);
                    anyRealHold = coalReal.EntryAllowed && coalReal.Hold;
                    anyRealWin = coalReal.EntryAllowed && coalReal.Win;
                }
                JsonObject attrObj = new();
                foreach (var kv in coalBoss.Attribution)
                    attrObj[kv.Key] = new JsonArray(kv.Value.Select(g => (JsonNode)g).ToArray());
                JsonObject pillarAttrObj = new();
                foreach (var kv in coalBoss.PillarAttribution)
                    pillarAttrObj[kv.Key] = new JsonArray(kv.Value.Select(g => (JsonNode)g).ToArray());
                coalitionRouteJson = new JsonObject
                {
                    ["legal"] = coalBoss.Legal,
                    ["entryAllowed"] = coalBoss.EntryAllowed,
                    ["opening"] = coalBoss.Opening,
                    ["hold"] = coalBoss.Hold,
                    ["win"] = coalBoss.Win,
                    ["winHard"] = coalWinHard,
                    ["cash"] = coalBoss.Cash,
                    ["holdEconomyCredit"] = coalBoss.HoldEconomyCredit,
                    ["winEconomyCredit"] = coalBoss.WinEconomyCredit,
                    ["unlockedGenerals"] = new JsonArray(coalBoss.UnlockedGenerals.Select(g => (JsonNode)g).ToArray()),
                    ["pillars"] = new JsonArray(coalBoss.Pillars.Select(p => (JsonNode)p).ToArray()),
                    ["cashFloors"] = new JsonObject
                    {
                        ["opening"] = CashFloor("boss", "opening", activeComfort),
                        ["hold"] = CashFloor("boss", "hold", activeComfort),
                        ["win"] = CashFloor("boss", "win", activeComfort),
                    },
                    ["missingOpening"] = new JsonArray(coalBoss.MissingOpening.Select(m => (JsonNode)FriendlyMissing(m, "USA", policy, effCash)).ToArray()),
                    ["missingHold"] = new JsonArray(coalBoss.MissingHold.Select(m => (JsonNode)FriendlyMissing(m, "USA", policy, effCash + coalBoss.HoldEconomyCredit)).ToArray()),
                    ["missingWin"] = new JsonArray(coalBoss.MissingWin.Select(m => (JsonNode)FriendlyMissing(m, "USA", policy, effCash + coalBoss.WinEconomyCredit)).ToArray()),
                    ["attribution"] = attrObj,
                    ["pillarAttribution"] = pillarAttrObj,
                };
            }

            if (whatIfActive)
            {
                if (!anyRealHold && anySimHold) holdsOpened.Add(mk);
                if (!anyRealWin && anySimWin) winsOpened.Add(mk);
            }

            var victoryObj = smap["missionVictory"]!.AsObject();
            int vLocId = victoryObj["apLocationId"]!.GetValue<int>();
            string vRuntime = victoryObj["runtimeKey"]!.GetValue<string>();
            bool vConfirmed = serverAckLocations.Contains(vLocId);
            bool vSaved = vConfirmed || localCompletedLocations.Contains(vLocId);
            bool vIsLocation = mk != "boss";
            if (vIsLocation)
            {
                totalChecks++;
                if (vSaved) totalCleared++;
                if (vConfirmed) totalConfirmed++;
                if (!vSaved && anySimWin) totalInLogic++;
                else if (!vSaved && anySimWinHard) totalYellow++;
                if (!vSaved && whatIfActive && anyRealWin) realInLogic++;
            }
            hints.TryGetValue(vLocId, out ApHintInfo? vHint);
            if (vHint is not null && !vSaved && vIsLocation) totalHinted++;

            int mapTotal = vIsLocation ? 1 : 0;
            int mapCleared = (vIsLocation && vSaved) ? 1 : 0;
            int mapInLogic = (vIsLocation && !vSaved && anySimWin) ? 1 : 0;
            int mapYellow = (vIsLocation && !vSaved && !anySimWin && anySimWinHard) ? 1 : 0;
            int mapHinted = (vIsLocation && !vSaved && vHint is not null) ? 1 : 0;

            JsonArray campsArr = new();
            bool isPairMap = policy.PairSpecificCamps && mk != "boss";
            foreach (var cNode in smap["clusters"]!.AsArray())
            {
                var camp = cNode!.AsObject();
                string cKey = camp["clusterKey"]!.GetValue<string>();
                string cId = camp["clusterId"]?.GetValue<string>() ?? camp["label"]?.GetValue<string>() ?? cKey;
                string fallbackLabel = camp["label"]?.GetValue<string>() is { Length: > 0 } clbl ? clbl : cId;
                string displayName = _cat.FriendlyCampNames.GetValueOrDefault(cId, fallbackLabel);
                string tier = camp["tier"]!.GetValue<string>();
                int tIdx = TierIndex(tier);
                bool strict = tier == "hard";
                string checkMode = camp["checkMode"]?.GetValue<string>() ?? policy.CampCheckGranularity;
                bool isPerCamp = checkMode == "per_camp";
                string clearRuntimeKey = camp["clearRuntimeKey"]?.GetValue<string>() ?? "";
                int clearApLocationId = camp["clearApLocationId"]?.GetValue<int>() ?? 0;
                bool clearConf = !isPairMap && isPerCamp && clearApLocationId > 0 && serverAckLocations.Contains(clearApLocationId);
                bool clearDone = clearConf || (!isPairMap && isPerCamp && clearApLocationId > 0 && localCompletedLocations.Contains(clearApLocationId));
                ApHintInfo? clearHint = null;
                if (!isPairMap && isPerCamp && clearApLocationId > 0)
                    hints.TryGetValue(clearApLocationId, out clearHint);
                JsonObject? clearHintJson = clearHint is null ? null : new JsonObject
                {
                    ["itemName"] = clearHint.ItemName,
                    ["receivingPlayer"] = clearHint.ReceivingPlayer,
                    ["flags"] = clearHint.Flags,
                    ["found"] = clearHint.Found,
                };

                var center = camp["center"]!.AsObject();
                double cx = center["x"]!.GetValue<double>();
                double cy = center["y"]!.GetValue<double>();
                double rad = center["radius"]?.GetValue<double>() ?? 225;
                double defRad = camp["defendRadius"]?.GetValue<double>() ?? 375;
                double chaseRad = camp["maxChaseRadius"]?.GetValue<double>() ?? 500;
                bool offIsland = mk == "superweapon" && cy > 1340.0;

                var scaling = camp["tierScaling"] as JsonObject;
                double hpMult = scaling?["hpMult"]?.GetValue<double>() ?? 3.0;
                double dmgMult = scaling?["dmgMult"]?.GetValue<double>() ?? 1.0;
                int vetRank = scaling?["veterancyRank"]?.GetValue<int>() ?? 1;

                var unitsNode = camp["units"]!.AsArray();
                int uTotal = unitsNode.Count, uSaved = 0, uConfirmed = 0, uHinted = 0;
                int maxHintFlags = -1;
                List<int> defFps = [];
                List<(string Tpl, string[] Upgs, int Dfp)> uniqueDefs = [];
                HashSet<string> seenDef = new(StringComparer.Ordinal);
                Dictionary<string, (string Tpl, string DisplayName, string[] Upgs)> unitMetaByKey = new(StringComparer.Ordinal);
                JsonArray unitsOut = new();

                foreach (var uNode in unitsNode)
                {
                    var uo = uNode!.AsObject();
                    int locId = uo["apLocationId"]!.GetValue<int>();
                    string uKey = uo["unitKey"]!.GetValue<string>();
                    string rKey = uo["runtimeKey"]!.GetValue<string>();
                    string dTpl = uo["defenderTemplate"]!.GetValue<string>();
                    string[] dUpgs = (uo["upgrades"] as JsonArray)?.Select(x => x!.GetValue<string>()).OrderBy(x => x, StringComparer.Ordinal).ToArray() ?? [];
                    string[] dWFlags = (uo["weaponSetFlags"] as JsonArray)?.Select(x => x!.GetValue<string>()).OrderBy(x => x, StringComparer.Ordinal).ToArray() ?? [];
                    int dfp = LookupDefenderFp(dTpl, dUpgs, dWFlags);
                    defFps.Add(dfp);
                    string sig = dTpl + "|" + string.Join(',', dUpgs) + "|" + string.Join(',', dWFlags);
                    if (seenDef.Add(sig)) uniqueDefs.Add((dTpl, dUpgs, dfp));
                    string disp = DisplayUnit(dTpl);
                    unitMetaByKey[uKey] = (dTpl, disp, dUpgs);

                    bool activeSharedUnit = !isPairMap && !isPerCamp;
                    bool uConf = activeSharedUnit && serverAckLocations.Contains(locId);
                    bool uDone = uConf || (activeSharedUnit && localCompletedLocations.Contains(locId));
                    if (uConf) uConfirmed++;
                    if (uDone) uSaved++;

                    ApHintInfo? uh = null;
                    if (activeSharedUnit)
                        hints.TryGetValue(locId, out uh);
                    JsonObject? hintJson = null;
                    if (uh is not null)
                    {
                        if (!uDone)
                        {
                            uHinted++;
                            if ((uh.Flags & 1) != 0) maxHintFlags = 1;
                            else if (maxHintFlags != 1 && (uh.Flags & 4) != 0) maxHintFlags = 4;
                            else if (maxHintFlags < 0) maxHintFlags = uh.Flags;
                        }
                        hintJson = new JsonObject
                        {
                            ["itemName"] = uh.ItemName,
                            ["receivingPlayer"] = uh.ReceivingPlayer,
                            ["flags"] = uh.Flags,
                            ["found"] = uh.Found,
                        };
                    }

                    unitsOut.Add(new JsonObject
                    {
                        ["unitKey"] = uKey,
                        ["apLocationId"] = locId,
                        ["runtimeKey"] = rKey,
                        ["template"] = dTpl,
                        ["displayName"] = disp,
                        ["upgrades"] = new JsonArray(dUpgs.Select(x => (JsonNode)x).ToArray()),
                        ["status"] = uConf ? "confirmed" : uDone ? "saved" : "unchecked",
                        ["hint"] = hintJson,
                    });
                }

                // Evaluate per-general camp state
                JsonObject stateByGen = new();
                Dictionary<string, string> genLogicStates = new(StringComparer.Ordinal);
                string bestCampState = "red";
                string bestCampGen = bestGen;
                string bestReason = anyEntryAllowed ? "Missing legal general or counter" : (mk == "boss" ? $"Need {Math.Max(0, policy.MedalsRequiredForBoss - medalsOwned.Count)} more Victory Medals" : $"Missing Mission Entry: {mk}");
                int bestRank = -1;

                foreach (string gk in enabledGenKeys)
                {
                    (string st, string reason, int rank) = ClassifyCampForGeneral(
                        policy, effectiveCounts, mk, tier, cy, offIsland, defFps, gk, evalByGen[gk], activeComfort);
                    stateByGen[gk] = new JsonObject { ["state"] = st, ["reason"] = reason };
                    genLogicStates[gk] = st;
                    if (rank > bestRank)
                    {
                        bestRank = rank;
                        bestCampState = st;
                        bestCampGen = gk;
                        bestReason = reason;
                    }
                }

                JsonObject pairStatesOut = new();
                int campTotal = 0, campSaved = 0, campConfirmed = 0, campHinted = 0;

                if (isPairMap && camp["pairChecks"] is JsonObject pairChecks && pairChecks.Count > 0)
                {
                    foreach (var (gk, pcNode) in pairChecks)
                    {
                        if (pcNode is not JsonObject pcObj) continue;
                        string pClearRuntime = pcObj["clearRuntimeKey"]?.GetValue<string>() ?? "";
                        int pClearId = pcObj["clearApLocationId"]?.GetValue<int>() ?? 0;
                        bool pClearConf = isPerCamp && pClearId > 0 && serverAckLocations.Contains(pClearId);
                        bool pClearDone = pClearConf || (isPerCamp && pClearId > 0 && localCompletedLocations.Contains(pClearId));
                        ApHintInfo? pClearHint = null;
                        if (isPerCamp && pClearId > 0)
                            hints.TryGetValue(pClearId, out pClearHint);

                        int pTot = 0, pSav = 0, pConf = 0, pHnt = 0;
                        JsonArray pUnitsOut = new();
                        if (isPerCamp)
                        {
                            pTot = 1;
                            if (pClearConf) pConf = 1;
                            if (pClearDone) pSav = 1;
                            else if (pClearHint is not null)
                            {
                                pHnt = 1;
                                if ((pClearHint.Flags & 1) != 0) maxHintFlags = 1;
                                else if (maxHintFlags != 1 && (pClearHint.Flags & 4) != 0) maxHintFlags = 4;
                                else if (maxHintFlags < 0) maxHintFlags = pClearHint.Flags;
                            }
                        }
                        else if (pcObj["units"] is JsonArray pUnitsArr)
                        {
                            pTot = pUnitsArr.Count;
                            foreach (var puNode in pUnitsArr)
                            {
                                var puo = puNode!.AsObject();
                                string uk = puo["unitKey"]!.GetValue<string>();
                                int puId = puo["apLocationId"]!.GetValue<int>();
                                string puRuntime = puo["runtimeKey"]!.GetValue<string>();
                                bool puConf = serverAckLocations.Contains(puId);
                                bool puDone = puConf || localCompletedLocations.Contains(puId);
                                if (puConf) pConf++;
                                if (puDone) pSav++;

                                hints.TryGetValue(puId, out ApHintInfo? puh);
                                JsonObject? puHintJson = null;
                                if (puh is not null)
                                {
                                    if (!puDone)
                                    {
                                        pHnt++;
                                        if ((puh.Flags & 1) != 0) maxHintFlags = 1;
                                        else if (maxHintFlags != 1 && (puh.Flags & 4) != 0) maxHintFlags = 4;
                                        else if (maxHintFlags < 0) maxHintFlags = puh.Flags;
                                    }
                                    puHintJson = new JsonObject
                                    {
                                        ["itemName"] = puh.ItemName,
                                        ["receivingPlayer"] = puh.ReceivingPlayer,
                                        ["flags"] = puh.Flags,
                                        ["found"] = puh.Found,
                                    };
                                }

                                var meta = unitMetaByKey.GetValueOrDefault(uk, ("", uk, []));
                                pUnitsOut.Add(new JsonObject
                                {
                                    ["unitKey"] = uk,
                                    ["apLocationId"] = puId,
                                    ["runtimeKey"] = puRuntime,
                                    ["template"] = meta.Tpl,
                                    ["displayName"] = meta.DisplayName,
                                    ["upgrades"] = new JsonArray(meta.Upgs.Select(x => (JsonNode)x).ToArray()),
                                    ["status"] = puConf ? "confirmed" : puDone ? "saved" : "unchecked",
                                    ["hint"] = puHintJson,
                                });
                            }
                        }

                        string gLogic = genLogicStates.GetValueOrDefault(gk, "red");
                        string pState = pConf == pTot && pTot > 0 ? "cleared_confirmed"
                            : pSav == pTot && pTot > 0 ? "cleared_saved"
                            : gLogic;

                        pairStatesOut[gk] = new JsonObject
                        {
                            ["clearRuntimeKey"] = pClearRuntime,
                            ["clearApLocationId"] = pClearId,
                            ["clearStatus"] = pClearConf ? "confirmed" : pClearDone ? "saved" : "unchecked",
                            ["clearHint"] = pClearHint is null ? null : new JsonObject
                            {
                                ["itemName"] = pClearHint.ItemName,
                                ["receivingPlayer"] = pClearHint.ReceivingPlayer,
                                ["flags"] = pClearHint.Flags,
                                ["found"] = pClearHint.Found,
                            },
                            ["units"] = pUnitsOut,
                            ["state"] = pState,
                            ["savedCount"] = pSav,
                            ["confirmedCount"] = pConf,
                            ["totalCount"] = pTot,
                            ["hintedCount"] = pHnt,
                        };

                        campTotal += pTot;
                        campSaved += pSav;
                        campConfirmed += pConf;
                        campHinted += pHnt;

                        int pRem = pTot - pSav;
                        if (gLogic is "green_strong" or "green") { totalInLogic += pRem; mapInLogic += pRem; }
                        else if (gLogic == "yellow") { totalYellow += pRem; mapYellow += pRem; }
                        if (whatIfActive && realUnlockedGenKeys.Contains(gk) && CampAccessForGeneral(policy, realItemCounts, mk, tier, cy, defFps, gk))
                            realInLogic += pRem;
                    }
                }
                else if (isPerCamp)
                {
                    campTotal = 1;
                    campConfirmed = clearConf ? 1 : 0;
                    campSaved = clearDone ? 1 : 0;
                    campHinted = (!clearDone && clearHint is not null) ? 1 : 0;
                    if (!clearDone && clearHint is not null)
                        maxHintFlags = clearHint.Flags;

                    bool realInLogicCamp = whatIfActive && realUnlockedGenKeys.Any(gk =>
                        CampAccessForGeneral(policy, realItemCounts, mk, tier, cy, defFps, gk));
                    bool simInLogicCampSingle = bestCampState is "green_strong" or "green";
                    int cRem = campTotal - campSaved;
                    if (simInLogicCampSingle) { totalInLogic += cRem; mapInLogic += cRem; }
                    else if (bestCampState == "yellow") { totalYellow += cRem; mapYellow += cRem; }
                    if (whatIfActive && realInLogicCamp) realInLogic += cRem;
                }
                else
                {
                    campTotal = uTotal;
                    campSaved = uSaved;
                    campConfirmed = uConfirmed;
                    campHinted = uHinted;

                    bool realInLogicCamp = whatIfActive && realUnlockedGenKeys.Any(gk =>
                        CampAccessForGeneral(policy, realItemCounts, mk, tier, cy, defFps, gk));
                    bool simInLogicCampSingle = bestCampState is "green_strong" or "green";
                    int cRem = campTotal - campSaved;
                    if (simInLogicCampSingle) { totalInLogic += cRem; mapInLogic += cRem; }
                    else if (bestCampState == "yellow") { totalYellow += cRem; mapYellow += cRem; }
                    if (whatIfActive && realInLogicCamp) realInLogic += cRem;
                }

                bool simInLogicCamp = bestCampState is "green_strong" or "green";
                bool realInLogicAny = whatIfActive && realUnlockedGenKeys.Any(gk =>
                    CampAccessForGeneral(policy, realItemCounts, mk, tier, cy, defFps, gk));
                int uRem = campTotal - campSaved;
                totalChecks += campTotal; mapTotal += campTotal;
                totalCleared += campSaved; mapCleared += campSaved;
                totalConfirmed += campConfirmed;
                totalHinted += campHinted; mapHinted += campHinted;

                // Defender counter breakdown using bestCampGen's kit
                KitResult refKit = evalByGen.TryGetValue(bestCampGen, out var bEv) && bEv.KitWin is not null
                    ? (tier == "easy" ? bEv.KitHold! : bEv.KitWin!)
                    : new KitResult();

                JsonArray defsOut = new();
                foreach (var (dTpl, dUpgs, dfp) in uniqueDefs)
                {
                    int uCount = unitsNode.Count(n => n!["defenderTemplate"]!.GetValue<string>() == dTpl);
                    JsonObject? bestCounterJson = null;
                    if (dfp >= 0)
                    {
                        var bc = BestCounter(refKit.Fps, dfp, tIdx, strict);
                        if (bc.BestAfp >= 0 && refKit.FpBestSource.TryGetValue(bc.BestAfp, out var src))
                        {
                            bestCounterJson = new JsonObject
                            {
                                ["template"] = src.Tpl,
                                ["displayName"] = DisplayUnit(src.Tpl),
                                ["code"] = bc.BestCode,
                                ["ratio"] = Math.Round(bc.BestRatio, 2),
                                ["passes"] = bc.Answers,
                            };
                        }
                    }

                    JsonObject? nearestJson = null;
                    if ((bestCounterJson is null || !bestCounterJson["passes"]!.GetValue<bool>()) && dfp >= 0 && bestCampGen.Length > 0)
                    {
                        nearestJson = FindNearestCounter(policy, effectiveCounts, bestCampGen, tier, tIdx, strict, dfp, trackableItems);
                    }

                    defsOut.Add(new JsonObject
                    {
                        ["template"] = dTpl,
                        ["displayName"] = DisplayUnit(dTpl),
                        ["count"] = uCount,
                        ["upgrades"] = new JsonArray(dUpgs.Select(x => (JsonNode)x).ToArray()),
                        ["bestCounter"] = bestCounterJson,
                        ["nearestUnlock"] = nearestJson,
                    });
                }

                string displayState = campTotal > 0 && campConfirmed == campTotal ? "cleared_confirmed"
                    : campTotal > 0 && campSaved == campTotal ? "cleared_saved"
                    : bestCampState;

                campsArr.Add(new JsonObject
                {
                    ["clusterKey"] = cKey,
                    ["clusterId"] = cId,
                    ["displayName"] = displayName,
                    ["tier"] = tier,
                    ["checkMode"] = checkMode,
                    ["clearRuntimeKey"] = clearRuntimeKey,
                    ["clearApLocationId"] = clearApLocationId,
                    ["clearStatus"] = clearConf ? "confirmed" : clearDone ? "saved" : "unchecked",
                    ["clearHint"] = clearHintJson,
                    ["pairStates"] = pairStatesOut,
                    ["x"] = Math.Round(cx, 1),
                    ["y"] = Math.Round(cy, 1),
                    ["radius"] = rad,
                    ["defendRadius"] = defRad,
                    ["maxChaseRadius"] = chaseRad,
                    ["hpMult"] = hpMult,
                    ["dmgMult"] = dmgMult,
                    ["veterancyRank"] = vetRank,
                    ["offIsland"] = offIsland,
                    ["state"] = displayState,
                    ["logicState"] = bestCampState,
                    ["simFlipped"] = whatIfActive && (simInLogicCamp != realInLogicAny),
                    ["bestGeneral"] = bestCampGen,
                    ["reason"] = bestReason,
                    ["stateByGeneral"] = stateByGen,
                    ["total"] = campTotal,
                    ["saved"] = campSaved,
                    ["confirmed"] = campConfirmed,
                    ["remaining"] = uRem,
                    ["hinted"] = campHinted,
                    ["hintFlags"] = maxHintFlags,
                    ["defenders"] = defsOut,
                    ["units"] = unitsOut,
                });
            }

            JsonArray techBuildingsArr = new();
            if (smap["capturedBuildings"] is JsonArray capBuildings)
            {
                foreach (var tbNode in capBuildings)
                {
                    if (tbNode is not JsonObject tbo) continue;
                    string bKey = tbo["buildingKey"]?.GetValue<string>() ?? "";
                    string bRuntime = tbo["runtimeKey"]?.GetValue<string>() ?? "";
                    int bLocId = tbo["apLocationId"]?.GetValue<int>() ?? 0;
                    string bLabel = tbo["label"]?.GetValue<string>() ?? bKey;
                    string bTpl = tbo["template"]?.GetValue<string>() ?? "";
                    string bTier = tbo["safetyTier"]?.GetValue<string>() ?? "Opening";
                    var bPos = tbo["position"] as JsonObject;
                    double bx = bPos?["x"]?.GetValue<double>() ?? tbo["x"]?.GetValue<double>() ?? 0.0;
                    double by = bPos?["y"]?.GetValue<double>() ?? tbo["y"]?.GetValue<double>() ?? 0.0;
                    bool bIsland = (tbo["islandRestricted"]?.GetValue<bool>() ?? false) || (mk == "superweapon" && by > 1340.0);

                    bool bConf = bLocId > 0 && serverAckLocations.Contains(bLocId);
                    bool bSaved = bConf || (bLocId > 0 && localCompletedLocations.Contains(bLocId));
                    hints.TryGetValue(bLocId, out ApHintInfo? bHint);

                    bool bInLogic = false;
                    bool bHardLogic = false;
                    List<string> bestMissing = [];
                    int bestTbScore = -1;
                    string bTierLower = bTier.Trim().ToLowerInvariant();
                    JsonObject tbStateByGen = new();
                    foreach (string gk in enabledGenKeys)
                    {
                        MissionEval bev = evalByGen[gk];
                        bool gUnlocked = IsGeneralUnlocked(policy, effectiveCounts, gk);
                        bool gEntry = CanGeneralEnterMap(policy, effectiveCounts, mk, gk);
                        int gIdx = Array.IndexOf(_cat.GeneralKeys, gk);
                        bool hasCapture = gIdx >= 0 && ScopedHas("Capture Building", policy.Scope, gIdx, effectiveCounts);
                        bool hasWater = (bTierLower == "opening" ? bev.KitHold : bev.KitWin)?.HasWaterCrossCamp ?? false;
                        bool reachOk = !bIsland || hasWater;
                        bool ok = TechBuildingAccessForGeneral(policy, effectiveCounts, mk, bTier, by, bIsland, gk, out var miss, activeComfort);
                        bool hardOk = false;
                        bool tightOk = false;
                        if (!ok && bev.Legal && gUnlocked && gEntry && hasCapture && reachOk)
                        {
                            tightOk = activeComfort != "tight"
                                && TechBuildingAccessForGeneral(policy, effectiveCounts, mk, bTier, by, bIsland, gk, out _, "tight");
                            bool oneStageBehind = (bTierLower == "hold" && bev.Opening)
                                || (bTierLower == "win" && bev.Hold);
                            hardOk = tightOk || oneStageBehind;
                        }
                        string gkState = ok
                            ? (bTierLower == "opening" ? "green_strong" : "green")
                            : hardOk ? "yellow" : "red";
                        string gkReason = !bev.Legal
                            ? "Mirror matchup (illegal)"
                            : !gUnlocked
                                ? $"General locked ({gk})"
                                : !gEntry
                                    ? (mk == "boss"
                                        ? $"Need {policy.MedalsRequiredForBoss} Victory Medals"
                                        : policy.EntryMode == "pair_specific"
                                            ? $"Missing Mission Entry: {gk} vs {mk}"
                                            : $"Missing Mission Entry: {mk}")
                                    : ok
                                        ? $"In logic ({bTier}, Capture Building ready via {gk})"
                                        : hardOk
                                            ? (tightOk
                                                ? $"Tight comfort only ({gk})"
                                                : $"Capture ready; missing {(bTierLower == "win" ? "Win" : "Hold")} gate ({gk})")
                                            : miss.Count > 0 ? string.Join(", ", miss) : $"Locked ({gk})";
                        tbStateByGen[gk] = new JsonObject
                        {
                            ["state"] = gkState,
                            ["reason"] = gkReason,
                        };

                        int sc = (ok ? 100 : hardOk ? 70 : gEntry ? 40 : (bev.Legal && gUnlocked) ? 25 : bev.Legal ? 15 : 5) - miss.Count;
                        if (ok) bInLogic = true;
                        if (hardOk) bHardLogic = true;
                        if (sc > bestTbScore)
                        {
                            bestTbScore = sc;
                            bestMissing = miss;
                        }
                    }

                    bool bRealInLogic = whatIfActive && realUnlockedGenKeys.Any(gk =>
                        TechBuildingAccessForGeneral(policy, realItemCounts, mk, bTier, by, bIsland, gk, out _));

                    totalChecks++; mapTotal++;
                    if (bSaved) { totalCleared++; mapCleared++; }
                    if (bConf) totalConfirmed++;
                    if (!bSaved && bHint is not null) { totalHinted++; mapHinted++; }
                    if (!bSaved)
                    {
                        if (bInLogic) { totalInLogic++; mapInLogic++; }
                        else if (bHardLogic) { totalYellow++; mapYellow++; }
                    }
                    if (!bSaved && bRealInLogic) realInLogic++;

                    string bState = bSaved ? "captured" : bInLogic ? "in_logic" : bHardLogic ? "open" : "locked";
                    string bLogicState = bInLogic
                        ? (bTier.Equals("Opening", StringComparison.OrdinalIgnoreCase) ? "green_strong" : "green")
                        : bHardLogic ? "yellow" : "red";
                    string bReason = bSaved
                        ? (bConf ? "Captured (confirmed)" : "Captured (saved)")
                        : bInLogic
                            ? $"In logic ({bTier}, Capture Building ready)"
                            : bestMissing.Count > 0 ? string.Join(", ", bestMissing) : "Locked";

                    techBuildingsArr.Add(new JsonObject
                    {
                        ["buildingKey"] = bKey,
                        ["runtimeKey"] = bRuntime,
                        ["apLocationId"] = bLocId,
                        ["label"] = bLabel,
                        ["template"] = bTpl,
                        ["x"] = Math.Round(bx, 1),
                        ["y"] = Math.Round(by, 1),
                        ["safetyTier"] = bTier,
                        ["islandRestricted"] = bIsland,
                        ["state"] = bState,
                        ["status"] = bConf ? "confirmed" : bSaved ? "saved" : "unchecked",
                        ["logicState"] = bLogicState,
                        ["reason"] = bReason,
                        ["stateByGeneral"] = tbStateByGen,
                        ["missing"] = new JsonArray(bestMissing.Select(m => (JsonNode)m).ToArray()),
                        ["hint"] = bHint is null ? null : new JsonObject
                        {
                            ["itemName"] = bHint.ItemName,
                            ["receivingPlayer"] = bHint.ReceivingPlayer,
                            ["flags"] = bHint.Flags,
                            ["found"] = bHint.Found,
                        },
                    });
                }
            }

            JsonArray perGeneralVictoriesArr = new();
            if (smap["perGeneralVictories"] is JsonArray pgvArr && mk != "boss")
            {
                foreach (var pgvNode in pgvArr)
                {
                    if (pgvNode is not JsonObject pgvo) continue;
                    string pgk = pgvo["generalKey"]?.GetValue<string>() ?? "";
                    int pLocId = pgvo["apLocationId"]?.GetValue<int>() ?? 0;
                    string pRuntime = pgvo["runtimeKey"]?.GetValue<string>() ?? "";
                    if (pLocId <= 0 || pgk.Length == 0) continue;
                    bool pConf = serverAckLocations.Contains(pLocId);
                    bool pSav = pConf || localCompletedLocations.Contains(pLocId);
                    hints.TryGetValue(pLocId, out ApHintInfo? pHint);
                    bool pLegal = NativeGeneralCanEnter(mk, pgk);
                    bool pUnlocked = IsGeneralUnlocked(policy, effectiveCounts, pgk);
                    bool pEntry = CanGeneralEnterMap(policy, effectiveCounts, mk, pgk);
                    MissionEval? pEv = evalByGen.TryGetValue(pgk, out var cachedPgvEv)
                        ? cachedPgvEv
                        : (pLegal ? ExplainMission(policy, effectiveCounts, mk, pgk, activeComfort) : null);
                    bool pHold = pEntry && pEv is not null && pEv.Hold;
                    bool pWin = pEntry && pEv is not null && pEv.Win;
                    bool pTightWin = pEntry && !pWin && activeComfort != "tight"
                        && ExplainMission(policy, effectiveCounts, mk, pgk, "tight").Win;
                    bool pWinHard = pEntry && !pWin && (pHold || pTightWin);
                    bool pRealWin = whatIfActive && CanGeneralEnterMap(policy, realItemCounts, mk, pgk)
                        && ExplainMission(policy, realItemCounts, mk, pgk).Win;

                    totalChecks++; mapTotal++;
                    if (pSav) { totalCleared++; mapCleared++; }
                    if (pConf) totalConfirmed++;
                    if (!pSav && pHint is not null) { totalHinted++; mapHinted++; }
                    if (!pSav)
                    {
                        if (pWin) { totalInLogic++; mapInLogic++; }
                        else if (pWinHard) { totalYellow++; mapYellow++; }
                    }
                    if (!pSav && pRealWin) realInLogic++;

                    string pLogicState = pWin ? "green" : pWinHard ? "yellow" : "red";
                    string pState = pConf ? "cleared_confirmed" : pSav ? "cleared_saved" : pLogicState;
                    string pReason = pConf
                        ? "Victory confirmed"
                        : pSav
                            ? "Victory saved"
                            : pWin
                                ? $"In logic (Win ready via {pgk})"
                                : pWinHard
                                    ? (pTightWin && !pHold
                                        ? $"Tight comfort only ({pgk})"
                                        : $"Hold ready; missing Win gate ({pgk})")
                                    : !pLegal
                                        ? "Mirror matchup (illegal)"
                                        : !pUnlocked
                                            ? $"General locked ({pgk})"
                                            : !pEntry
                                                ? (policy.EntryMode == "pair_specific"
                                                    ? $"Missing Mission Entry: {pgk} vs {mk}"
                                                    : $"Missing Mission Entry: {mk}")
                                                : $"Entry open; missing Hold & Win gates ({pgk})";

                    perGeneralVictoriesArr.Add(new JsonObject
                    {
                        ["generalKey"] = pgk,
                        ["apLocationId"] = pLocId,
                        ["runtimeKey"] = pRuntime,
                        ["cleared"] = pSav,
                        ["confirmed"] = pConf,
                        ["status"] = pConf ? "confirmed" : pSav ? "saved" : "unchecked",
                        ["state"] = pState,
                        ["logicState"] = pLogicState,
                        ["entryAllowed"] = pEntry,
                        ["unlocked"] = pUnlocked,
                        ["hold"] = pHold,
                        ["win"] = pWin,
                        ["winHard"] = pWinHard,
                        ["reason"] = pReason,
                        ["hint"] = pHint is null ? null : new JsonObject
                        {
                            ["itemName"] = pHint.ItemName,
                            ["receivingPlayer"] = pHint.ReceivingPlayer,
                            ["flags"] = pHint.Flags,
                            ["found"] = pHint.Found,
                        },
                    });
                }
            }

            string entryReason = anyEntryAllowed
                ? "Entry open"
                : mk == "boss"
                    ? $"Need {Math.Max(0, policy.MedalsRequiredForBoss - medalsOwned.Count)} more Victory Medals ({medalsOwned.Count}/{policy.MedalsRequiredForBoss})"
                    : unlockedGenKeys.Length == 0
                        ? "No playable general unlocked"
                        : unlockedGenKeys.All(g => !NativeGeneralCanEnter(mk, g))
                            ? "Mirror matchup (need another general)"
                            : policy.EntryMode == "pair_specific"
                                ? $"Need pair entry ticket vs {mk}"
                                : $"Need Mission Entry: {mk}";

            mapsJson[mk] = new JsonObject
            {
                ["mapKey"] = mk,
                ["mapLeaf"] = geom?["mapLeaf"]?.GetValue<string>() ?? mk,
                ["label"] = geom?["label"]?.GetValue<string>() ?? mk,
                ["mappedImage"] = geom?["mappedImage"]?.GetValue<string>() ?? $"APMap_{mk}",
                ["worldWidth"] = worldW,
                ["worldHeight"] = worldH,
                ["playerStart"] = geom?["playerStart"]?.DeepClone() ?? new JsonArray(400, 400),
                ["enemyBase"] = geom?["enemyBase"]?.DeepClone() ?? new JsonArray(worldW - 400, worldH - 400),
                ["waterBarrierY"] = waterBarrierY,
                ["bridgeCount"] = geom?["bridgeCount"]?.GetValue<int>() ?? 0,
                ["entryAllowed"] = anyEntryAllowed,
                ["entryReason"] = entryReason,
                ["bestGeneral"] = bestGen,
                ["victoryLocationId"] = vLocId,
                ["victoryRuntimeKey"] = vRuntime,
                ["victoryStatus"] = vConfirmed ? "confirmed" : vSaved ? "saved" : "unchecked",
                ["victoryHint"] = vHint is null ? null : new JsonObject
                {
                    ["itemName"] = vHint.ItemName,
                    ["receivingPlayer"] = vHint.ReceivingPlayer,
                    ["flags"] = vHint.Flags,
                    ["found"] = vHint.Found,
                },
                ["counts"] = new JsonObject
                {
                    ["total"] = mapTotal,
                    ["cleared"] = mapCleared,
                    ["inLogic"] = mapInLogic,
                    ["yellow"] = mapYellow,
                    ["hinted"] = mapHinted,
                },
                ["routes"] = routesJson,
                ["coalitionRoute"] = coalitionRouteJson,
                ["camps"] = campsArr,
                ["techBuildings"] = techBuildingsArr,
                ["perGeneralVictories"] = perGeneralVictoriesArr,
            };
        }

        // Rank top 5 next best unlocks (fast single-pass over unowned trackable progression items)
        JsonArray nextBest = ComputeNextBestUnlocks(policy, slotMaps, effectiveCounts, localCompletedLocations, serverAckLocations, enabledGenKeys, activeComfort, trackableItems);

        // Emit trackable item inventory for the in-game Item Tracker & What-If drawer
        JsonArray itemsJson = new();
        foreach (var (itemName, category, shortLabel) in trackableItems)
        {
            int realOwned = realItemCounts.GetValueOrDefault(itemName, 0);
            int simOwned = effectiveCounts.GetValueOrDefault(itemName, 0);
            itemsJson.Add(new JsonObject
            {
                ["name"] = itemName,
                ["shortLabel"] = shortLabel,
                ["category"] = category,
                ["realCount"] = realOwned,
                ["simCount"] = simOwned,
            });
        }

        return new JsonObject
        {
            ["schemaVersion"] = 1,
            ["kind"] = "generalsap_logic_map_state",
            ["updatedAtUnixSeconds"] = DateTimeOffset.UtcNow.ToUnixTimeSeconds(),
            ["identity"] = new JsonObject
            {
                ["seedId"] = slotData["seedId"]?.GetValue<string>() ?? "",
                ["slotName"] = slotData["slotName"]?.GetValue<string>() ?? "",
                ["sessionNonce"] = slotData["sessionNonce"]?.GetValue<string>() ?? "",
                ["sourceHash"] = slotData["sourceHash"]?.GetValue<string>() ?? "",
                ["combatProfileHash"] = slotData["combatProfileHash"]?.GetValue<string>() ?? "",
                ["logicCatalogHash"] = LogicV2CatalogData.Hash,
            },
            ["session"] = new JsonObject
            {
                ["logicComfort"] = policy.LogicComfort,
                ["activeComfort"] = activeComfort,
                ["unitUnlockMode"] = policy.UnitUnlockMode,
                ["promotionMode"] = policy.PromotionMode,
                ["upgradeScope"] = policy.Scope?.Upgrades ?? "shared",
                ["entryMode"] = policy.HasMissionEntry ? policy.EntryMode : "legacy",
                ["campCheckGranularity"] = policy.CampCheckGranularity,
                ["pairSpecificCamps"] = policy.PairSpecificCamps,
                ["techBuildingChecksEnabled"] = policy.TechBuildingChecksEnabled,
                ["perGeneralVictoriesEnabled"] = policy.PerGeneralVictoriesEnabled,
                ["effectiveCash"] = effCash,
                ["realCash"] = realCash,
                ["cashStep"] = policy.CashStep,
                ["cashCopiesOwned"] = cashCopiesOwned,
                ["cashCopiesMax"] = cashCopiesMax,
                ["supplyEconomyEnabled"] = policy.SupplyEconomyEnabled,
                ["supplyYieldCopiesOwned"] = syCopiesOwned,
                ["supplyYieldCopiesMax"] = policy.SupplyYieldMaxCopies,
                ["supplyReserveCopiesOwned"] = srCopiesOwned,
                ["supplyReserveCopiesMax"] = policy.SupplyReserveMaxCopies,
                ["hintPoints"] = hintPoints,
                ["hintCost"] = hintCost,
                ["medalsOwned"] = new JsonArray(medalsOwned.Select(m => (JsonNode)m).ToArray()),
                ["medalsRequired"] = policy.MedalsRequiredForBoss,
                ["medalsRequiredForBoss"] = policy.MedalsRequiredForBoss,
                ["startingGenerals"] = new JsonArray(
                    (policy.HasMissionEntry && policy.StartingGenerals.Length > 0
                        ? policy.StartingGenerals.Where(i => i >= 0 && i < _cat.GeneralKeys.Length).Select(i => _cat.GeneralKeys[i])
                        : enabledGenKeys)
                    .Select(g => (JsonNode)g).ToArray()),
                ["startingPairs"] = new JsonArray(
                    policy.StartingPairs
                        .Where(p => p.General >= 0 && p.General < _cat.GeneralKeys.Length)
                        .Select(p => (JsonNode)new JsonObject
                        {
                            ["general"] = _cat.GeneralKeys[p.General],
                            ["opponent"] = p.Opponent,
                        }).ToArray()),
                ["enabledGenerals"] = new JsonArray(enabledGenKeys.Select(g => (JsonNode)g).ToArray()),
                ["unlockedGenerals"] = new JsonArray(unlockedGenKeys.Select(g => (JsonNode)g).ToArray()),
                ["totals"] = new JsonObject
                {
                    ["total"] = totalChecks,
                    ["cleared"] = totalCleared,
                    ["confirmed"] = totalConfirmed,
                    ["inLogic"] = totalInLogic,
                    ["yellow"] = totalYellow,
                    ["hinted"] = totalHinted,
                },
            },
            ["whatIf"] = new JsonObject
            {
                ["requestId"] = reqId,
                ["active"] = whatIfActive,
                ["virtualAdd"] = new JsonArray(virtualAdd.Select(x => (JsonNode)x).ToArray()),
                ["virtualRemove"] = new JsonArray(virtualRemove.Select(x => (JsonNode)x).ToArray()),
                ["cashDeltaCopies"] = cashDeltaCopies,
                ["comfortOverride"] = comfortOverride,
                ["checksDelta"] = whatIfActive ? (totalInLogic - realInLogic) : 0,
                ["holdsOpened"] = new JsonArray(holdsOpened.Select(x => (JsonNode)x).ToArray()),
                ["winsOpened"] = new JsonArray(winsOpened.Select(x => (JsonNode)x).ToArray()),
            },
            ["nextBestUnlocks"] = nextBest,
            ["items"] = itemsJson,
            ["maps"] = mapsJson,
        };
    }

    private (string State, string Reason, int Rank) ClassifyCampForGeneral(
        SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string mapKey, string tier, double centerY,
        bool offIsland, List<int> defFps, string genKey, MissionEval ev, string activeComfort)
    {
        if (!ev.Legal)
            return ("red", "Mirror matchup (illegal)", 0);
        if (!IsGeneralUnlocked(policy, counts, genKey))
            return ("red", $"General locked ({genKey})", 1);
        if (!CanGeneralEnterMap(policy, counts, mapKey, genKey))
            return ("red", mapKey == "boss" ? $"Need {policy.MedalsRequiredForBoss} Victory Medals" : $"Missing Mission Entry: {mapKey}", 2);

        KitResult kit = tier == "easy" ? ev.KitHold! : ev.KitWin!;
        if (!kit.HasLethalUnit)
            return ("red", "No lethal combat unit unlocked", 3);
        if (offIsland && !kit.HasWaterCrossCamp)
        {
            string fac = _cat.GeneralRoutes.TryGetValue(genKey, out var rtInfo) ? rtInfo.Faction : "";
            return ("red", fac == "GLA" ? "Off-island: needs Sneak Attack" : "Off-island: needs Airfield + Aircraft", 4);
        }

        int tIdx = TierIndex(tier);
        bool strict = tier == "hard";
        bool allValidFp = defFps.All(d => d >= 0);
        bool allAnswered = allValidFp && defFps.All(d => BestCounter(kit.Fps, d, tIdx, strict).Answers);
        bool allStrong = allAnswered && defFps.All(d => BestCounter(kit.Fps, d, tIdx, strict).BestCode == 2);
        bool gateOk = tier == "easy" ? ev.Opening : tier == "medium" ? ev.Hold : ev.Win;

        if (gateOk && allStrong)
            return ("green_strong", $"In logic (hard counter via {genKey})", 10);
        if (gateOk && allAnswered)
            return ("green", $"In logic (viable trade via {genKey})", 9);

        // Hard Logic (yellow) is reserved for checks genuinely close to logic:
        //  1) In-logic under 'tight' comfort, OR
        //  2) All counters ready and at most 1 stage gate behind (Open met for Medium, Hold met for Hard).
        // Missing a counter or lacking Hold on a Hard camp is Locked (red).
        if (activeComfort != "tight" && CampAccessForGeneral(policy, counts, mapKey, tier, centerY, defFps, genKey, "tight"))
            return ("yellow", $"Tight comfort only ({genKey})", 7);
        bool oneStageBehind = tier == "easy"
            || (tier == "medium" && ev.Opening)
            || (tier == "hard" && ev.Hold);
        if (allAnswered && !gateOk && oneStageBehind)
            return ("yellow", $"Counters ready; missing {(tier == "hard" ? "Win" : tier == "medium" ? "Hold" : "Open")} gate", 6);
        if (!allAnswered && gateOk)
            return ("red", $"Missing counter via {genKey}", 5);
        if (!allAnswered)
            return ("red", $"Missing {(tier == "hard" ? "Win gate & counter" : tier == "medium" ? "Hold gate & counter" : "Open gate & counter")} ({genKey})", 4);
        return ("red", $"Missing Hold & Win gates ({genKey})", 4);
    }

    private JsonObject? FindNearestCounter(
        SlotPolicy policy, IReadOnlyDictionary<string, int> counts, string genKey, string tier, int tIdx, bool strict,
        int dfp, List<(string ItemName, string Category, string ShortLabel)> trackable)
    {
        int bestCode = 0;
        double bestRatio = 0;
        string bestItem = "";
        string bestTpl = "";
        Dictionary<string, int> probe = new(counts, StringComparer.Ordinal);
        foreach (var (itemName, cat, _) in trackable)
        {
            if (cat is "entry" or "general" or "medal") continue;
            if (counts.GetValueOrDefault(itemName, 0) > 0) continue;
            probe[itemName] = 1;
            KitResult pk = BuildableKit(policy, probe, genKey, tier != "easy");
            probe.Remove(itemName);
            var bc = BestCounter(pk.Fps, dfp, tIdx, strict);
            if (bc.Answers && (bc.BestCode > bestCode || (bc.BestCode == bestCode && bc.BestRatio > bestRatio)))
            {
                bestCode = bc.BestCode;
                bestRatio = bc.BestRatio;
                bestItem = itemName;
                bestTpl = pk.FpBestSource.TryGetValue(bc.BestAfp, out var src) ? src.Tpl : "";
            }
        }
        if (bestItem.Length == 0) return null;
        return new JsonObject
        {
            ["item"] = bestItem,
            ["template"] = bestTpl,
            ["displayName"] = DisplayUnit(bestTpl),
            ["code"] = bestCode,
            ["ratio"] = Math.Round(bestRatio, 2),
        };
    }

    private JsonArray ComputeNextBestUnlocks(
        SlotPolicy policy, JsonObject slotMaps, IReadOnlyDictionary<string, int> baseCounts,
        ISet<int> localDone, ISet<int> ackDone, string[] enabledGenKeys, string comfort,
        List<(string ItemName, string Category, string ShortLabel)> trackable)
    {
        int CountInLogic(IReadOnlyDictionary<string, int> c, out HashSet<string> gates)
        {
            gates = new(StringComparer.Ordinal);
            int open = 0;
            foreach (var (mk, node) in slotMaps)
            {
                if (node is not JsonObject sm) continue;
                bool anyWin = false, anyHold = false;
                foreach (string gk in enabledGenKeys)
                {
                    if (!CanGeneralEnterMap(policy, c, mk, gk)) continue;
                    var ev = ExplainMission(policy, c, mk, gk, comfort);
                    if (ev.Hold) anyHold = true;
                    if (ev.Win) anyWin = true;
                }
                if (anyHold) gates.Add($"{mk}:hold");
                if (anyWin) gates.Add($"{mk}:win");
                int vId = sm["missionVictory"]!["apLocationId"]!.GetValue<int>();
                if (mk != "boss" && anyWin && !localDone.Contains(vId) && !ackDone.Contains(vId))
                    open++;
                bool isPairMap = policy.PairSpecificCamps && mk != "boss";
                foreach (var cn in sm["clusters"]!.AsArray())
                {
                    var co = cn!.AsObject();
                    string checkMode = co["checkMode"]?.GetValue<string>() ?? policy.CampCheckGranularity;
                    bool isPerCamp = checkMode == "per_camp";
                    var units = co["units"]!.AsArray();
                    List<int> dfps = [];
                    foreach (var un in units)
                    {
                        string dt = un!["defenderTemplate"]!.GetValue<string>();
                        string[] du = (un["upgrades"] as JsonArray)?.Select(x => x!.GetValue<string>()).ToArray() ?? [];
                        string[] dw = (un["weaponSetFlags"] as JsonArray)?.Select(x => x!.GetValue<string>()).ToArray() ?? [];
                        dfps.Add(LookupDefenderFp(dt, du, dw));
                    }
                    string t = co["tier"]!.GetValue<string>();
                    double cy = co["center"]!["y"]!.GetValue<double>();
                    if (isPairMap && co["pairChecks"] is JsonObject pcs)
                    {
                        foreach (var (gk, pcNode) in pcs)
                        {
                            if (pcNode is not JsonObject pcObj) continue;
                            int rem = 0;
                            if (isPerCamp)
                            {
                                int cid = pcObj["clearApLocationId"]?.GetValue<int>() ?? 0;
                                if (cid > 0 && !localDone.Contains(cid) && !ackDone.Contains(cid)) rem = 1;
                            }
                            else if (pcObj["units"] is JsonArray pUnits)
                            {
                                foreach (var pu in pUnits)
                                {
                                    int lid = pu!["apLocationId"]!.GetValue<int>();
                                    if (!localDone.Contains(lid) && !ackDone.Contains(lid)) rem++;
                                }
                            }
                            if (rem > 0 && CampAccessForGeneral(policy, c, mk, t, cy, dfps, gk, comfort))
                                open += rem;
                        }
                    }
                    else
                    {
                        int rem = 0;
                        if (isPerCamp)
                        {
                            int cid = co["clearApLocationId"]?.GetValue<int>() ?? 0;
                            if (cid > 0 && !localDone.Contains(cid) && !ackDone.Contains(cid)) rem = 1;
                        }
                        else
                        {
                            foreach (var un in units)
                            {
                                int lid = un!["apLocationId"]!.GetValue<int>();
                                if (!localDone.Contains(lid) && !ackDone.Contains(lid)) rem++;
                            }
                        }
                        if (rem > 0 && enabledGenKeys.Any(gk => CampAccessForGeneral(policy, c, mk, t, cy, dfps, gk, comfort)))
                            open += rem;
                    }
                }
                if (sm["capturedBuildings"] is JsonArray tbs)
                {
                    foreach (var tbNode in tbs)
                    {
                        if (tbNode is not JsonObject tbo) continue;
                        int bId = tbo["apLocationId"]?.GetValue<int>() ?? 0;
                        if (bId <= 0 || localDone.Contains(bId) || ackDone.Contains(bId)) continue;
                        string bTier = tbo["safetyTier"]?.GetValue<string>() ?? "Opening";
                        var bPos = tbo["position"] as JsonObject;
                        double by = bPos?["y"]?.GetValue<double>() ?? tbo["y"]?.GetValue<double>() ?? 0.0;
                        bool bIsl = tbo["islandRestricted"]?.GetValue<bool>() ?? false;
                        if (enabledGenKeys.Any(gk => TechBuildingAccessForGeneral(policy, c, mk, bTier, by, bIsl, gk, out _, comfort)))
                            open++;
                    }
                }
                if (sm["perGeneralVictories"] is JsonArray pgvs && mk != "boss")
                {
                    foreach (var pgvNode in pgvs)
                    {
                        if (pgvNode is not JsonObject pgvo) continue;
                        int pId = pgvo["apLocationId"]?.GetValue<int>() ?? 0;
                        string pgk = pgvo["generalKey"]?.GetValue<string>() ?? "";
                        if (pId <= 0 || pgk.Length == 0 || localDone.Contains(pId) || ackDone.Contains(pId)) continue;
                        if (CanGeneralEnterMap(policy, c, mk, pgk) && ExplainMission(policy, c, mk, pgk, comfort).Win)
                            open++;
                    }
                }
            }
            return open;
        }

        int baseOpen = CountInLogic(baseCounts, out var baseGates);
        List<(string Name, int Delta, List<string> NewGates)> scored = [];
        Dictionary<string, int> probe = new(baseCounts, StringComparer.Ordinal);
        foreach (var (itemName, cat, _) in trackable)
        {
            if (itemName is not ("Progressive Starting Money" or "Progressive Supply Income" or "Progressive Supply Reserve")
                && baseCounts.GetValueOrDefault(itemName, 0) > 0)
                continue;
            int prev = probe.GetValueOrDefault(itemName, 0);
            probe[itemName] = prev + 1;
            int nextOpen = CountInLogic(probe, out var nextGates);
            if (prev == 0) probe.Remove(itemName); else probe[itemName] = prev;
            int delta = nextOpen - baseOpen;
            var gained = nextGates.Except(baseGates, StringComparer.Ordinal).OrderBy(x => x).ToList();
            if (delta > 0 || gained.Count > 0)
                scored.Add((itemName, delta, gained));
        }

        JsonArray arr = new();
        foreach (var row in scored.OrderByDescending(s => s.Delta).ThenByDescending(s => s.NewGates.Count).ThenBy(s => s.Name, StringComparer.Ordinal).Take(6))
        {
            arr.Add(new JsonObject
            {
                ["itemName"] = row.Name,
                ["checksOpened"] = row.Delta,
                ["gatesOpened"] = new JsonArray(row.NewGates.Select(g => (JsonNode)g).ToArray()),
            });
        }
        return arr;
    }

    private List<(string ItemName, string Category, string ShortLabel)> BuildTrackableItems(SlotPolicy policy, string[] enabledGenKeys)
    {
        List<(string, string, string)> list = [];
        HashSet<string> seen = new(StringComparer.Ordinal);
        void Add(string name, string cat, string shortLbl)
        {
            if (name.Length > 0 && seen.Add(name))
                list.Add((name, cat, shortLbl));
        }

        // Core facilities first (ideal for quick What-If bar!)
        Add("Shared War Factories and Arms Dealers", "facility", "War Factory");
        Add("Shared Airfields", "facility", "Airfield");
        Add("Shared Strategy Buildings", "facility", "Strategy");
        Add("Shared Base Defenses", "facility", "Base Defenses");
        Add("Income Buildings", "facility", "Income Bldgs");
        Add("Superweapon Buildings", "facility", "Superweapons");
        Add("Upgrade Radar", "facility", "Radar");

        // Unit unlocks matching seed scope
        if (policy.UnitUnlockMode == "grouped")
        {
            Add("Shared Rocket Infantry", "unit", "Rocket Inf");
            Add("Shared Tanks", "unit", "Tanks");
            Add("Shared Machine Gun Vehicles", "unit", "MG Vehicles");
            Add("Shared Artillery", "unit", "Artillery");
            Add("Shared Helicopters", "unit", "Helicopters");
            Add("Shared Planes", "unit", "Planes");
            Add("Shared Infantry Vehicles", "unit", "Inf Vehicles");
            Add("Shared Miscellaneous Infantry", "unit", "Misc Inf");
            Add("Shared Miscellaneous Vehicles", "unit", "Misc Veh");
        }
        else if (policy.UnitUnlockMode == "grouped_per_general")
        {
            foreach (string gk in enabledGenKeys)
            {
                int gi = Array.IndexOf(_cat.GeneralKeys, gk);
                foreach (var r in _cat.RosterCategories.Where(x => x.General == gi))
                    Add(r.Name, "unit", r.Name.Replace(" (", "\n("));
            }
        }
        else
        {
            foreach (string gk in enabledGenKeys)
            {
                var rt = _cat.GeneralRoutes[gk];
                if (!_cat.UnitsByFaction.TryGetValue(rt.Faction, out var us)) continue;
                foreach (var u in us.Where(x => x.Paths.Any(p => p.GeneralKey == rt.GeneralKey)))
                {
                    string nm = policy.UnitUnlockMode == "individual_shared" ? u.IndividualSharedItem : u.IndividualGeneralItem;
                    if (nm.Length > 0) Add(nm, "unit", u.DisplayName);
                }
            }
        }

        // Key progression combat upgrades & economy-credit upgrades
        if (policy.Scope is { Upgrades: "per_general" })
        {
            foreach (string gk in enabledGenKeys)
            {
                int gi = Array.IndexOf(_cat.GeneralKeys, gk);
                foreach (var r in _cat.RosterUpgrades.Where(x => x.Scope == "per_general" && x.General == gi))
                    if (_cat.ProgressionUpgradeNames.Any(p => r.Name.StartsWith(p + " (", StringComparison.Ordinal))
                        || _cat.EconomyCreditUpgradeNames.Any(p => r.Name.StartsWith(p + " (", StringComparison.Ordinal)))
                        Add(r.Name, "upgrade", r.Name);
            }
        }
        else
        {
            foreach (var fu in _cat.AllFreeUpgrades)
                if ((_cat.ProgressionUpgradeNames.Contains(fu.ItemName) || _cat.EconomyCreditUpgradeNames.Contains(fu.ItemName))
                    && fu.Generals.Any(enabledGenKeys.Contains))
                    Add(fu.ItemName, "upgrade", fu.ItemName);
            HashSet<int> enabledGenIdx = enabledGenKeys
                .Select(g => Array.IndexOf(_cat.GeneralKeys, g))
                .Where(i => i >= 0)
                .ToHashSet();
            foreach (var r in _cat.RosterUpgrades.Where(x => x.Scope == "shared"))
            {
                if ((_cat.ProgressionUpgradeNames.Contains(r.Name) || _cat.EconomyCreditUpgradeNames.Contains(r.Name))
                    && _cat.RosterEffects.Any(e => e.Scope == "shared" && e.ItemId == r.Id && enabledGenIdx.Contains(e.General)))
                    Add(r.Name, "upgrade", r.Name);
            }
        }

        // Progression promotions (GLA Sneak Attack in shuffled_optional, or unit-unlock promotions in shuffled)
        if (policy.PromotionMode == "shuffled_optional")
        {
            foreach (string gk in enabledGenKeys)
                if (_cat.GlaSneakAttackItems.TryGetValue(gk, out string? sneakItem))
                    Add(sneakItem, "upgrade", sneakItem);
        }
        else if (policy.PromotionMode == "shuffled")
        {
            foreach (string gk in enabledGenKeys)
                foreach (var kv in _cat.PromotionsByGenSci.Where(x => x.Key.General == gk).OrderBy(x => x.Value, StringComparer.Ordinal))
                    Add(kv.Value, "upgrade", kv.Value);
        }

        // Playable generals & mission entries
        if (policy.HasMissionEntry)
        {
            foreach (string gk in enabledGenKeys)
                Add($"Playable General: {gk}", "general", $"Gen: {gk}");
            if (policy.EntryMode == "shared")
            {
                foreach (string mk in _cat.MainMapKeys)
                    Add($"Mission Entry: {mk}", "entry", $"Entry: {mk}");
            }
            else
            {
                foreach (string gk in enabledGenKeys)
                    foreach (string mk in _cat.MainMapKeys)
                        if (NativeGeneralCanEnter(mk, gk))
                            Add($"Mission Entry: {gk} vs {mk}", "entry", $"{gk} v {mk}");
            }
        }

        // Victory medals
        foreach (string mk in _cat.MainMapKeys)
            if (_cat.VictoryMedals.TryGetValue(mk, out string? medal))
                Add(medal, "medal", $"Medal: {mk}");

        // Starting money & supply economy
        if (policy.InitialCash >= 0 && policy.CashRewardsEnabled)
            Add("Progressive Starting Money", "economy", "+$500 Cash");
        if (policy.SupplyEconomyEnabled && policy.SupplyYieldMaxCopies > 0)
            Add("Progressive Supply Income", "economy", "Supply Income");
        if (policy.SupplyEconomyEnabled && policy.SupplyReserveMaxCopies > 0)
            Add("Progressive Supply Reserve", "economy", "Supply Reserve");

        return list;
    }

    // Batch differential parity test runner: compares C# evaluator against Python ap_logic_v2.py
    public static int RunBatchParity(string inputJsonPath)
    {
        JsonObject req = JsonNode.Parse(File.ReadAllText(inputJsonPath))!.AsObject();
        JsonArray cases = req["cases"]!.AsArray();
        JsonArray results = new();
        LogicV2Evaluator eval = Shared;

        foreach (var node in cases)
        {
            var c = node!.AsObject();
            SlotPolicy pol = new()
            {
                UnitUnlockMode = c["unitUnlockMode"]?.GetValue<string>() ?? "grouped",
                PromotionMode = c["promotionMode"]?.GetValue<string>() ?? "earned",
                LogicComfort = c["comfort"]?.GetValue<string>() ?? "standard",
                InitialCash = c["initialCash"]?.GetValue<int>() ?? -1,
                CashStep = c["cashStep"]?.GetValue<int>() ?? 500,
                CashCap = c["cashCap"]?.GetValue<int>() ?? 10000,
                CashRewardsEnabled = c["cashRewardsEnabled"]?.GetValue<bool>() ?? true,
                MedalsRequiredForBoss = Math.Clamp(c["medalsRequiredForBoss"]?.GetValue<int>() ?? 7, 4, 7),
                HasMissionEntry = c["hasMissionEntry"]?.GetValue<bool>() ?? false,
                EntryMode = c["entryMode"]?.GetValue<string>() ?? "shared",
                EnabledGenerals = c["enabledGenerals"]!.AsArray().Select(x => x!.GetValue<int>()).ToArray(),
            };
            ApplySupplyEconomyPolicy(pol, c["supplyEconomyPolicy"] as JsonObject);
            if (c["scope"] is JsonObject so)
            {
                pol.Scope = new ScopePolicy
                {
                    Roster = so["roster"]!.GetValue<string>(),
                    Units = so["units"]!.GetValue<string>(),
                    Upgrades = so["upgrades"]!.GetValue<string>(),
                };
            }
            Dictionary<string, int> counts = new(StringComparer.Ordinal);
            foreach (var (ik, iv) in c["items"]!.AsObject())
                counts[ik] = iv!.GetValue<int>();

            JsonObject missionsOut = new();
            foreach (var mn in c["missionQueries"]!.AsArray())
            {
                var mq = mn!.AsObject();
                string mk = mq["mapKey"]!.GetValue<string>();
                string gk = mq["general"]!.GetValue<string>();
                var ev = eval.ExplainMission(pol, counts, mk, gk);
                missionsOut[$"{mk}:{gk}"] = new JsonObject
                {
                    ["legal"] = ev.Legal,
                    ["opening"] = ev.Opening,
                    ["hold"] = ev.Hold,
                    ["win"] = ev.Win,
                    ["holdEconomyCredit"] = ev.HoldEconomyCredit,
                    ["winEconomyCredit"] = ev.WinEconomyCredit,
                    ["missingOpening"] = new JsonArray(ev.MissingOpening.Select(x => (JsonNode)x).ToArray()),
                    ["missingHold"] = new JsonArray(ev.MissingHold.Select(x => (JsonNode)x).ToArray()),
                    ["missingWin"] = new JsonArray(ev.MissingWin.Select(x => (JsonNode)x).ToArray()),
                };
            }
            JsonArray campsOut = new();
            foreach (var cn in c["campQueries"]!.AsArray())
            {
                var cq = cn!.AsObject();
                string mk = cq["mapKey"]!.GetValue<string>();
                string tier = cq["tier"]!.GetValue<string>();
                double cy = cq["y"]!.GetValue<double>();
                List<int> dfps = [];
                foreach (var un in cq["units"]!.AsArray())
                {
                    var uo = un!.AsObject();
                    IEnumerable<string>? wf = uo["weaponSetFlags"] is JsonArray wfa
                        ? wfa.Select(x => x!.GetValue<string>())
                        : null;
                    dfps.Add(eval.LookupDefenderFp(
                        uo["defenderTemplate"]!.GetValue<string>(),
                        uo["upgrades"]!.AsArray().Select(x => x!.GetValue<string>()),
                        wf));
                }
                string[] activeGens = cq["activeGenerals"]!.AsArray().Select(x => x!.GetValue<string>()).ToArray();
                bool ok = activeGens.Any(gk =>
                {
                    if (pol.HasMissionEntry && !eval.CanGeneralEnterMap(pol, counts, mk, gk)) return false;
                    if (!eval.NativeGeneralCanEnter(mk, gk)) return false;
                    if (dfps.Any(d => d < 0)) return false;
                    int ti = TierIndex(tier);
                    var ev = eval.ExplainMission(pol, counts, mk, gk);
                    if (tier == "easy" && !ev.Opening) return false;
                    if (tier == "medium" && !ev.Hold) return false;
                    if (tier == "hard" && !ev.Win) return false;
                    var kit = tier == "easy" ? ev.KitHold! : ev.KitWin!;
                    if (mk == "superweapon" && cy > 1340.0 && !kit.HasWaterCrossCamp) return false;
                    return dfps.All(d => eval.BestCounter(kit.Fps, d, ti, tier == "hard").Answers);
                });
                campsOut.Add(ok);
            }
            JsonArray techOut = new();
            if (c["techQueries"] is JsonArray tqArr)
            {
                foreach (var tn in tqArr)
                {
                    var tq = tn!.AsObject();
                    string mk = tq["mapKey"]!.GetValue<string>();
                    string tier = tq["safetyTier"]?.GetValue<string>() ?? "Opening";
                    double ty = tq["y"]?.GetValue<double>() ?? 0.0;
                    bool isl = tq["islandRestricted"]?.GetValue<bool>() ?? false;
                    string[] activeGens = tq["activeGenerals"]!.AsArray().Select(x => x!.GetValue<string>()).ToArray();
                    bool ok = activeGens.Any(gk => eval.TechBuildingAccessForGeneral(pol, counts, mk, tier, ty, isl, gk, out _));
                    techOut.Add(ok);
                }
            }
            JsonObject caseOut = new() { ["missions"] = missionsOut, ["camps"] = campsOut, ["techBuildings"] = techOut };
            if (c["coalitionBossQueries"] is JsonArray cbqArr)
            {
                JsonArray cbOut = new();
                foreach (var bn in cbqArr)
                {
                    var bq = bn!.AsObject();
                    string? comfortOv = bq["comfort"]?.GetValue<string>();
                    var bev = eval.ExplainCoalitionBoss(pol, counts, comfortOv);
                    JsonObject attrJson = new();
                    foreach (var kv in bev.Attribution)
                        attrJson[kv.Key] = new JsonArray(kv.Value.Select(g => (JsonNode)g).ToArray());
                    JsonObject pAttrJson = new();
                    foreach (var kv in bev.PillarAttribution)
                        pAttrJson[kv.Key] = new JsonArray(kv.Value.Select(g => (JsonNode)g).ToArray());
                    attrJson["pillars"] = pAttrJson;
                    cbOut.Add(new JsonObject
                    {
                        ["legal"] = bev.Legal,
                        ["entryAllowed"] = bev.EntryAllowed,
                        ["unlockedGenerals"] = new JsonArray(bev.UnlockedGenerals.Select(g => (JsonNode)g).ToArray()),
                        ["cash"] = bev.Cash,
                        ["holdEconomyCredit"] = bev.HoldEconomyCredit,
                        ["winEconomyCredit"] = bev.WinEconomyCredit,
                        ["opening"] = bev.Opening,
                        ["hold"] = bev.Hold,
                        ["win"] = bev.Win,
                        ["pillars"] = new JsonArray(bev.Pillars.Select(p => (JsonNode)p).ToArray()),
                        ["missingOpening"] = new JsonArray(bev.MissingOpening.Select(x => (JsonNode)x).ToArray()),
                        ["missingHold"] = new JsonArray(bev.MissingHold.Select(x => (JsonNode)x).ToArray()),
                        ["missingWin"] = new JsonArray(bev.MissingWin.Select(x => (JsonNode)x).ToArray()),
                        ["attribution"] = attrJson,
                    });
                }
                caseOut["coalitionBoss"] = cbOut;
            }
            results.Add(caseOut);
        }
        Console.WriteLine(new JsonObject { ["hash"] = LogicV2CatalogData.Hash, ["results"] = results }.ToJsonString());
        return 0;
    }
}
