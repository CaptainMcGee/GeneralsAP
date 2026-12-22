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
        _ = MissionEntryPolicy(slot);
        int version = 0;
        if (slot["version"] is not null && (slot["version"] is not JsonValue versionValue || !versionValue.TryGetValue<int>(out version)))
            throw new InvalidDataException("slot-data version must be an integer");
        bool foundryFields = slot.ContainsKey("missionEntryPolicy") || slot.ContainsKey("supplyEconomyPolicy") || slot.ContainsKey("trapPolicy") || slot.ContainsKey("unitSupportPolicy") || slot.ContainsKey("workRewardPolicy") || slot.ContainsKey("unitUnlockPolicy") || slot.ContainsKey("startingMoneyPolicy") || slot.ContainsKey("combatProfile") || slot.ContainsKey("combatProfileHash") || slot.ContainsKey("promotionPolicy") || slot.ContainsKey("upgradePolicy")
            || slot.ContainsKey("rosterScopePolicy") || slot.ContainsKey("reinforcementPolicy") || GetString(slot, "logicModel", "") == "generalszh-foundry-v1";
        if ((version is 0 or 2) && !foundryFields) return; // Existing fixtures, never a Foundry fallback.
        if (version != 3) throw new InvalidDataException("Unsupported slot-data version");
        _ = PromotionMode(slot);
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
        string source = Text(slot["sourceHash"]);
        Require(Text(slot["logicModel"]) == FoundryModel(slot), "model/delivery policy mismatch");
        Require(source.Length == 64 && source.All(c => "0123456789abcdef".Contains(c)), "invalid source hash");
        Require(Text(slot["combatProfileHash"]) == CompiledFoundryProfile.Hash, "unknown combat profile");
        JsonNode expectedProfile = JsonNode.Parse(CompiledFoundryProfile.Json)!;
        Require(JsonNode.DeepEquals(slot["combatProfile"], expectedProfile), "combat profile contents differ");
        foreach (string name in new[] { "seedId", "slotName", "sessionNonce" })
            Require(Text(slot[name]).Length > 0, "missing " + name);
        var starters = ReadSeedStarters(slot);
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
            Require(Text(victory["runtimeKey"]) == $"mission.{mapName}.victory" && Number(victory["apLocationId"]) == 270000000 + mapIndex, "mission identity mismatch");
            foreach (string name in new[] { "capturedBuildings", "supplyPileThresholds" })
                Require(Array(map[name]).Count == 0, "future location families are not enabled");
            var camps = Array(map["clusters"]);
            if(RosterScope(slot) is JsonObject scope)Require(camps.Count==GetInt(scope,"campsPerMission",-1),"camp count differs from policy");
            Require(camps.Count <= 100, "too many camps");
            HashSet<string> campKeys = new(StringComparer.Ordinal);
            foreach (var item in camps)
            {
                var camp = AsObject(item, "camp");
                string key = Text(camp["clusterKey"]);
                Require(key.Length == 3 && key[0] == 'c' && key[1..].All(char.IsAsciiDigit) && campKeys.Add(key), "invalid/duplicate camp key");
                int ci = int.Parse(key[1..], CultureInfo.InvariantCulture);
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
                foreach (var unitNode in units)
                {
                    var unit = AsObject(unitNode, "unit");
                    string uk = Text(unit["unitKey"]);
                    Require(uk.Length == 3 && uk[0] == 'u' && uk[1..].All(char.IsAsciiDigit), "invalid unit key");
                    int ui = int.Parse(uk[1..], CultureInfo.InvariantCulture);
                    int id = 270010000 + mapIndex * 10000 + ci * 100 + ui;
                    string runtime = $"cluster.{mapName}.{key}.{uk}";
                    Require(ui > 0 && Text(unit["runtimeKey"]) == runtime && Number(unit["apLocationId"]) == id
                        && keys.Add(runtime) && ids.Add(id), "root identity mismatch or duplicate");
                    Require(Text(unit["defenderTemplate"]).Length > 0 && Text(unit["rootId"]).Length > 0
                        && roots.Add(Text(unit["rootId"])) && !unit.ContainsKey("count"), "invalid explicit root");
                    Require(IsSupportedCampLoadout(Text(unit["defenderTemplate"]), Strings(unit["upgrades"]), Strings(unit["weaponSetFlags"])), "unsupported native loadout");
                }
            }
        }
    }
}
