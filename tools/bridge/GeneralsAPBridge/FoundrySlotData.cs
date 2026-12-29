using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private static string PromotionMode(JsonObject slot)
    {
        if (!slot.ContainsKey("promotionPolicy")) return "earned";
        if (slot["promotionPolicy"] is not JsonObject policy || policy.Count != 2
            || policy["schemaVersion"] is not JsonValue version || !version.TryGetValue<int>(out int n)
            || policy["mode"] is not JsonValue value || !value.TryGetValue<string>(out string? mode)
            || !(n == 1 && (mode is "earned" or "shuffled") || n == 2 && mode == "shuffled_optional"))
            throw new InvalidDataException("Unsupported promotion policy");
        return mode;
    }

    private static void ValidatePromotionReceipts(JsonArray receipts, JsonObject slot)
    {
        string mode = PromotionMode(slot);
        HashSet<string> seen = new(StringComparer.Ordinal);
        foreach (JsonNode? node in receipts)
        {
            var receipt = AsObject(node, "receipt");
            if (GetString(receipt, "kind", "") != "grant_promotion") continue;
            string key = GetString(receipt, "groupId", "");
            if (mode == "shuffled_optional")
            {
                var family = OptionalPromotionByItemName.Values.SingleOrDefault(r => r.Keys.Contains(key));
                int level = family is null ? -1 : Array.IndexOf(family.Keys, key);
                if (family is null || GetInt(receipt, "apItemId", -1) != family.ItemId
                    || ReadSeedStarters(slot) is not { } selected || !selected.Contains(family.General)
                    || !seen.Add(key) || level > 0 && !seen.Contains(family.Keys[level - 1]))
                    throw new InvalidDataException("Optional promotion receipt has wrong identity, order or general");
                continue;
            }
            var row = PromotionByItemName.Values.SingleOrDefault(candidate => candidate.Key == key);
            if (mode != "shuffled" || row is null || GetInt(receipt, "apItemId", -1) != row.ItemId
                || ReadSeedStarters(slot) is not { } starters || !starters.Contains(row.General))
                throw new InvalidDataException("Promotion receipt is not supported by this seed/general");
        }
    }

    private static bool IsSupportedCampLoadout(string name, string[] upgrades, string[] flags)
    {
        string core = name;
        foreach (string prefix in new[] { "AirF_", "Lazr_", "SupW_", "Tank_", "Nuke_", "Infa_", "Demo_", "Slth_", "Chem_", "Toxin_", "CombatLab_" })
            if (name.StartsWith(prefix, StringComparison.Ordinal)) { core = name[prefix.Length..]; break; }
        foreach (string upgrade in upgrades)
        {
            bool allowed = upgrade switch
            {
                "Upgrade_AmericaCountermeasures" => core == "AmericaVehicleComanche",
                "Upgrade_AmericaBattleDrone" => core is "AmericaTankCrusader" or "AmericaTankPaladin",
                "Tank_Upgrade_ChinaTankAutoLoader" => name == "Tank_ChinaTankBattleMaster",
                "Upgrade_ChinaBlackNapalm" => core is "ChinaTankDragon" or "ChinaVehicleInfernoCannon",
                "Upgrade_GLAScorpionRocket" => core == "GLATankScorpion",
                "Upgrade_GLAToxinShells" or "Upgrade_GLAAnthraxBeta" => core is "GLATankScorpion" or "GLATankMarauder",
                "Upgrade_GLABuggyAmmo" => core == "GLAVehicleRocketBuggy",
                "Upgrade_GLAArmTheMob" => core == "GLAInfantryAngryMobNexus",
                "Upgrade_ChinaOverlordGattlingCannon" => core is "ChinaTankOverlord" or "ChinaTankEmperor",
                "Upgrade_ChinaOverlordPropagandaTower" => core == "ChinaTankOverlord",
                _ => false
            };
            if (!allowed) return false;
        }
        if (upgrades.Contains("Upgrade_GLAToxinShells") != upgrades.Contains("Upgrade_GLAAnthraxBeta")
            || upgrades.Contains("Upgrade_ChinaOverlordGattlingCannon") && upgrades.Contains("Upgrade_ChinaOverlordPropagandaTower")) return false;
        if (flags.Length == 0) return true;
        return flags.Length == 1 && (flags[0] == "CRATEUPGRADE_ONE" && core == "GLAVehicleTechnical"
            || flags[0] == "CRATEUPGRADE_TWO" && core is "GLAVehicleTechnical" or "GLATankMarauder");
    }

    private static void ValidateFoundrySlotData(JsonObject slot)
    {
        _ = SupplyPolicyId(slot);
        var entryPolicy = MissionEntryPolicy(slot);
        int version = 0;
        if (slot["version"] is not null && (slot["version"] is not JsonValue versionValue || !versionValue.TryGetValue<int>(out version)))
            throw new InvalidDataException("slot-data version must be an integer");
        bool foundryFields = slot.ContainsKey("missionEntryPolicy") || slot.ContainsKey("supplyEconomyPolicy") || slot.ContainsKey("trapPolicy") || slot.ContainsKey("unitSupportPolicy") || slot.ContainsKey("workRewardPolicy") || slot.ContainsKey("unitUnlockPolicy") || slot.ContainsKey("startingMoneyPolicy") || slot.ContainsKey("combatProfile") || slot.ContainsKey("combatProfileHash") || slot.ContainsKey("promotionPolicy") || slot.ContainsKey("upgradePolicy")
            || slot.ContainsKey("rosterScopePolicy") || slot.ContainsKey("reinforcementPolicy")
            || slot.ContainsKey("expandedRewardsPolicy") || slot.ContainsKey("fillerPolicy")
            || slot.ContainsKey("medalsRequiredForBoss") || slot.ContainsKey("campCheckGranularity")
            || slot.ContainsKey("pairSpecificCamps") || slot.ContainsKey("techBuildingChecksEnabled")
            || slot.ContainsKey("perGeneralVictoriesEnabled")
            || GetString(slot, "logicModel", "") is "generalszh-foundry-v1" or "generalszh-foundry-v2-expanded-v1";
        if ((version is 0 or 2) && !foundryFields) return; // Existing fixtures, never a Foundry fallback.
        if (version != 3) throw new InvalidDataException("Unsupported slot-data version");
        _ = PromotionMode(slot);
        string expandedPolicyId = ExpandedPolicyId(slot);
        string fillerPolicyId = FillerPolicyId(slot);
        static void Require(bool ok, string message)
        {
            if (!ok) throw new InvalidDataException("Foundry v3: " + message);
        }
        static string Text(JsonNode? value) => value is JsonValue v && v.TryGetValue<string>(out var s) ? s : "";
        static double Number(JsonNode? value)
        {
            if (value is null || value.GetValueKind() != JsonValueKind.Number
                || !double.TryParse(value.ToJsonString(), NumberStyles.Float, CultureInfo.InvariantCulture, out double n)
                || !double.IsFinite(n)) throw new InvalidDataException("Foundry v3: invalid number");
            return n;
        }
        static JsonArray Array(JsonNode? value) => value as JsonArray ?? throw new InvalidDataException("Foundry v3: missing array");
        static string[] Strings(JsonNode? value, int low = 0, int high = 64)
        {
            string[] items = Array(value).Select(Text).ToArray();
            Require(items.Length >= low && items.Length <= high && items.All(s => s.Length > 0)
                    && items.Distinct(StringComparer.Ordinal).Count() == items.Length, "invalid string list");
            return items;
        }

        int medalsRequiredForBoss = 7;
        if (slot.ContainsKey("medalsRequiredForBoss"))
        {
            Require(slot["medalsRequiredForBoss"] is JsonValue mrbV && mrbV.TryGetValue<int>(out medalsRequiredForBoss)
                && medalsRequiredForBoss is >= 4 and <= 7, "invalid medalsRequiredForBoss");
        }
        string campCheckGranularity = "per_unit";
        if (slot.ContainsKey("campCheckGranularity"))
        {
            campCheckGranularity = Text(slot["campCheckGranularity"]);
            Require(campCheckGranularity is "per_unit" or "per_camp", "invalid campCheckGranularity");
        }
        bool pairSpecificCamps = false;
        if (slot.ContainsKey("pairSpecificCamps"))
        {
            Require(slot["pairSpecificCamps"] is JsonValue pscV && pscV.TryGetValue<bool>(out pairSpecificCamps), "invalid pairSpecificCamps");
        }
        bool techBuildingChecksEnabled = false;
        if (slot.ContainsKey("techBuildingChecksEnabled"))
        {
            Require(slot["techBuildingChecksEnabled"] is JsonValue tbceV && tbceV.TryGetValue<bool>(out techBuildingChecksEnabled), "invalid techBuildingChecksEnabled");
        }
        bool perGeneralVictoriesEnabled = false;
        if (slot.ContainsKey("perGeneralVictoriesEnabled"))
        {
            Require(slot["perGeneralVictoriesEnabled"] is JsonValue pgveV && pgveV.TryGetValue<bool>(out perGeneralVictoriesEnabled), "invalid perGeneralVictoriesEnabled");
        }
        if (slot.ContainsKey("warnings"))
        {
            foreach (JsonNode? wNode in Array(slot["warnings"]))
                Require(Text(wNode).Length > 0, "invalid warning entry");
        }

        string expectedModel = FoundryModel(slot);
        bool hasV2Expanded = expandedPolicyId.Length > 0 || fillerPolicyId.Length > 0
            || pairSpecificCamps || techBuildingChecksEnabled || perGeneralVictoriesEnabled
            || campCheckGranularity == "per_camp" || medalsRequiredForBoss != 7;
        if (hasV2Expanded)
            expectedModel = "generalszh-foundry-v2-expanded-v1";

        string source = Text(slot["sourceHash"]);
        Require(Text(slot["logicModel"]) == expectedModel, "model/delivery policy mismatch");
        Require(source.Length == 64 && source.All(c => "0123456789abcdef".Contains(c)), "invalid source hash");
        Require(Text(slot["combatProfileHash"]) == CompiledFoundryProfile.Hash, "unknown combat profile");
        JsonNode expectedProfile = JsonNode.Parse(CompiledFoundryProfile.Json)!;
        Require(JsonNode.DeepEquals(slot["combatProfile"], expectedProfile), "combat profile contents differ");
        foreach (string name in new[] { "seedId", "slotName", "sessionNonce" })
            Require(Text(slot[name]).Length > 0, "missing " + name);
        var starters = ReadSeedStarters(slot);
        if (entryPolicy is not null)
            Require(starters is not null && starters.SetEquals(ToIntSet(entryPolicy["enabledGenerals"])), "entry roster differs from eligible generals");
        else
            Require(RosterScope(slot) is not null || starters is not null && starters.Count == 3 && starters.Select(id => id / 3).Distinct().Count() == 3,
                    "one resolved starting general per faction required");
        string[] mapNames = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss" };
        var maps = RequiredObject(slot, "maps", "Foundry");
        Require(maps.Count == 8, "exactly eight maps required");
        HashSet<string> keys = new(StringComparer.Ordinal);
        HashSet<int> ids = new();
        HashSet<string> tags = new(new[] { "anti_air", "anti_rifle_infantry", "anti_rocket_infantry", "anti_tank", "anti_light_vehicle", "anti_elite" });
        for (int mapIndex = 0; mapIndex < mapNames.Length; mapIndex++)
        {
            string mapName = mapNames[mapIndex];
            var map = RequiredObject(maps, mapName, "Foundry maps");
            Require(Number(map["mapSlot"]) == mapIndex, "map slot mismatch");
            var victory = RequiredObject(map, "missionVictory", mapName);
            string vRuntimeKey = Text(victory["runtimeKey"]);
            int vApId = 270000000 + mapIndex;
            Require(vRuntimeKey == $"mission.{mapName}.victory" && Number(victory["apLocationId"]) == vApId, "mission identity mismatch");
            keys.Add(vRuntimeKey);
            ids.Add(vApId);

            Require(Array(map["supplyPileThresholds"]).Count == 0, "future location families are not enabled");
            var capturedBuildings = Array(map["capturedBuildings"]);
            if (!techBuildingChecksEnabled)
            {
                Require(capturedBuildings.Count == 0, "future location families are not enabled");
            }
            else
            {
                Require(capturedBuildings.Count > 0 || mapIndex == 7, "techBuildingChecksEnabled requires capturedBuildings");
                HashSet<string> bKeys = new(StringComparer.Ordinal);
                foreach (var cbNode in capturedBuildings)
                {
                    var cb = AsObject(cbNode, "capturedBuilding");
                    string bk = Text(cb["buildingKey"]);
                    Require(bk.Length == 4 && bk[0] == 'b' && bk[1..].All(char.IsAsciiDigit) && bKeys.Add(bk), "invalid or duplicate captured building key");
                    int bi = int.Parse(bk[1..], CultureInfo.InvariantCulture);
                    int bid = 270090000 + mapIndex * 500 + bi;
                    string brk = $"capture.{mapName}.{bk}";
                    Require(bi is >= 1 and <= 499 && Number(cb["apLocationId"]) == bid && Text(cb["runtimeKey"]) == brk, "captured building identity mismatch");
                    Require(Text(cb["label"]).Trim().Length > 0 && Text(cb["template"]).Trim().Length > 0, "captured building missing label/template");
                    string safetyTier = Text(cb["safetyTier"]).Trim().ToLowerInvariant();
                    Require(safetyTier is "opening" or "hold" or "win", "invalid captured building safetyTier");
                    var pos = RequiredObject(cb, "position", "capturedBuilding");
                    Require(Number(pos["x"]) >= 0 && Number(pos["y"]) >= 0, "captured building missing valid position");
                    Require(keys.Add(brk) && ids.Add(bid), "duplicate captured building identity");
                }
            }

            if (map.ContainsKey("perGeneralVictories"))
            {
                var pgvArr = Array(map["perGeneralVictories"]);
                if (!perGeneralVictoriesEnabled || mapIndex == 7)
                {
                    Require(pgvArr.Count == 0, "unexpected perGeneralVictories entries");
                }
                else
                {
                    Require(pgvArr.Count > 0, "perGeneralVictoriesEnabled requires entries on main maps");
                    HashSet<int> pgvGens = new();
                    foreach (var pgvNode in pgvArr)
                    {
                        var pgv = AsObject(pgvNode, "perGeneralVictory");
                        Require(pgv["general"] is JsonValue gv && gv.TryGetValue<int>(out int gi) && gi is >= 0 and <= 8, "invalid perGeneralVictory general");
                        int gIndex = (int)Number(pgv["general"]);
                        string gk = EntryGenerals[gIndex];
                        Require(starters is not null && starters.Contains(gIndex) && gk != mapName && pgvGens.Add(gIndex), "illegal or duplicate perGeneralVictory general");
                        Require(Text(pgv["generalKey"]) == gk, "perGeneralVictory generalKey mismatch");
                        int pid = 270001000 + mapIndex * 10 + gIndex;
                        string prk = $"mission.{mapName}.g{gk}.victory";
                        Require(Number(pgv["apLocationId"]) == pid && Text(pgv["runtimeKey"]) == prk
                            && keys.Add(prk) && ids.Add(pid), "perGeneralVictory identity mismatch");
                    }
                }
            }
            else if (perGeneralVictoriesEnabled && mapIndex != 7)
            {
                Require(false, "missing perGeneralVictories array");
            }

            var camps = Array(map["clusters"]);
            if (RosterScope(slot) is JsonObject scope)
            {
                int expectedCamps = GetInt(scope, "campsPerMission", -1);
                Require(camps.Count == expectedCamps || (mapIndex == 7 && camps.Count == 0), "camp count differs from policy");
            }
            Require(camps.Count <= 100, "too many camps");
            bool isPairMap = pairSpecificCamps && mapIndex != 7;
            HashSet<string> campKeys = new(StringComparer.Ordinal);
            foreach (var item in camps)
            {
                var camp = AsObject(item, "camp");
                string key = Text(camp["clusterKey"]);
                Require(key.Length == 3 && key[0] == 'c' && key[1..].All(char.IsAsciiDigit) && campKeys.Add(key), "invalid/duplicate camp key");
                int ci = int.Parse(key[1..], CultureInfo.InvariantCulture);
                string clusterCheckMode = campCheckGranularity;
                if (camp.ContainsKey("checkMode"))
                {
                    string cm = Text(camp["checkMode"]);
                    Require(cm is "per_unit" or "per_camp" && cm == campCheckGranularity, "cluster checkMode mismatch");
                    clusterCheckMode = cm;
                }
                bool isPerCamp = clusterCheckMode == "per_camp";
                if (!isPairMap && isPerCamp)
                {
                    int cid = 270010000 + mapIndex * 10000 + ci * 100;
                    string crk = $"cluster.{mapName}.{key}.clear";
                    Require(Text(camp["clearRuntimeKey"]) == crk && Number(camp["clearApLocationId"]) == cid
                        && keys.Add(crk) && ids.Add(cid), "per_camp clear identity mismatch");
                }
                string tier = Text(camp["tier"]);
                Require(tier is "easy" or "medium" or "hard", "unknown tier");
                JsonNode expected = expectedProfile["scaling"]!["gameDifficulty"]!["medium"]![tier]!;
                Require(JsonNode.DeepEquals(camp["tierScaling"], expected), "scaling differs from frozen tier");
                string[] required = Strings(camp["requiredWeaknesses"], tier == "hard" ? 2 : 1, tier == "easy" ? 1 : 2);
                Require(required.All(tags.Contains), "unknown combat weakness");
                Require(Text(camp["primaryRequirement"]) == required[0] && Text(camp["clusterClass"]) == required[0], "primary weakness differs");
                Require(Text(camp["requiredMissionGate"]) == (tier == "easy" ? "none" : tier == "medium" ? "hold" : "win"), "wrong mission gate");
                var center = RequiredObject(camp, "center", "camp");
                Require(Number(center["x"]) >= 0 && Number(center["y"]) >= 0 && Number(center["radius"]) > 0
                    && Number(camp["defendRadius"]) > 0 && Number(camp["maxChaseRadius"]) >= Number(camp["defendRadius"]), "invalid position/leash");
                var units = Array(camp["units"]);
                Require(units.Count is >= 1 and <= 99, "invalid explicit root count");
                HashSet<string> roots = new(StringComparer.Ordinal);
                HashSet<string> unitKeysInCamp = new(StringComparer.Ordinal);
                foreach (var unitNode in units)
                {
                    var unit = AsObject(unitNode, "unit");
                    string uk = Text(unit["unitKey"]);
                    Require(uk.Length == 3 && uk[0] == 'u' && uk[1..].All(char.IsAsciiDigit) && unitKeysInCamp.Add(uk), "invalid or duplicate unit key");
                    int ui = int.Parse(uk[1..], CultureInfo.InvariantCulture);
                    int id = 270010000 + mapIndex * 10000 + ci * 100 + ui;
                    string runtime = $"cluster.{mapName}.{key}.{uk}";
                    Require(ui > 0 && Text(unit["runtimeKey"]) == runtime && Number(unit["apLocationId"]) == id, "root identity mismatch");
                    if (!isPairMap && !isPerCamp)
                        Require(keys.Add(runtime) && ids.Add(id), "root identity duplicate");
                    Require(Text(unit["defenderTemplate"]).Length > 0 && Text(unit["rootId"]).Length > 0
                        && roots.Add(Text(unit["rootId"])) && !unit.ContainsKey("count"), "invalid explicit root");
                    Require(IsSupportedCampLoadout(Text(unit["defenderTemplate"]), Strings(unit["upgrades"]), Strings(unit["weaponSetFlags"])), "unsupported native loadout");
                }
                if (isPairMap)
                {
                    var pairChecks = RequiredObject(camp, "pairChecks", "camp");
                    Require(pairChecks.Count > 0, "pairSpecificCamps requires non-empty pairChecks on main maps");
                    foreach (var (gk, pcNode) in pairChecks)
                    {
                        var pcObj = AsObject(pcNode, "pairCheck");
                        int gi = System.Array.IndexOf(EntryGenerals, gk);
                        Require(gi >= 0 && starters is not null && starters.Contains(gi) && gk != mapName, "invalid pairChecks general");
                        Require(Number(pcObj["general"]) == gi && Text(pcObj["generalKey"]) == gk, "pairChecks general metadata mismatch");
                        if (isPerCamp)
                        {
                            int pid = 270200000 + gi * 100000 + mapIndex * 10000 + ci * 100;
                            string prk = $"cluster.{mapName}.g{gk}.{key}.clear";
                            Require(Text(pcObj["clearRuntimeKey"]) == prk && Number(pcObj["clearApLocationId"]) == pid
                                && keys.Add(prk) && ids.Add(pid), "pairChecks per_camp identity mismatch");
                        }
                        else
                        {
                            var pcUnits = Array(pcObj["units"]);
                            Require(pcUnits.Count == units.Count, "pairChecks per_unit array size mismatch");
                            for (int uIdx = 0; uIdx < pcUnits.Count; uIdx++)
                            {
                                var pu = AsObject(pcUnits[uIdx], "pairCheck unit");
                                string uk = Text(AsObject(units[uIdx], "unit")["unitKey"]);
                                int ui = int.Parse(uk[1..], CultureInfo.InvariantCulture);
                                int pid = 270200000 + gi * 100000 + mapIndex * 10000 + ci * 100 + ui;
                                string prk = $"cluster.{mapName}.g{gk}.{key}.{uk}";
                                Require(Text(pu["unitKey"]) == uk && Text(pu["runtimeKey"]) == prk
                                    && Number(pu["apLocationId"]) == pid && keys.Add(prk) && ids.Add(pid), "pairChecks per_unit identity mismatch");
                            }
                        }
                    }
                }
                else if (camp.ContainsKey("pairChecks"))
                {
                    Require(camp["pairChecks"] is JsonObject emptyPc && emptyPc.Count == 0, "unexpected pairChecks on shared/boss map");
                }
            }
        }
    }
}
