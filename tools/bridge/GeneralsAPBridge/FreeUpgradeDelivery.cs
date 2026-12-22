using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;
internal static partial class Program
{
    private static string MoneyPolicyId(JsonObject slot)
    {
        if (!slot.ContainsKey("startingMoneyPolicy")) return "";
        if (slot["startingMoneyPolicy"] is not JsonObject p
            || p["schemaVersion"] is not JsonValue v || !v.TryGetValue<int>(out int version) || version is not (1 or 2 or 3) || p.Count!=(version==1?4:6)
            || p["step"] is not JsonValue s || !s.TryGetValue<int>(out int step) || step < 250 || step > 1000
            || p["cap"] is not JsonValue c || !c.TryGetValue<int>(out int cap) || cap < 2000 || cap > (SupplyPolicyId(slot).StartsWith("supply-economy-v2:",StringComparison.Ordinal)?30000:SupplyPolicyId(slot).Length>0?12000:6000))
            throw new InvalidDataException("Invalid starting-money policy");
        string id = $"starting-money-v1:{step}:{cap}";
        if(version==3){
            if(!SupplyPolicyId(slot).StartsWith("supply-economy-v2:",StringComparison.Ordinal) || cap!=2000
                || p["openingCeiling"] is not JsonValue ceiling || !ceiling.TryGetValue<int>(out var maximum) || maximum!=15000
                || p["rewardsEnabled"] is not JsonValue flag || !flag.TryGetValue<bool>(out bool pays))
                throw new InvalidDataException("Invalid capped native starting cash");
            id=$"starting-money-v3:{step}:{cap}:15000:{(pays?1:0)}";
        }
        if(version==2){
            if(p["initialCash"] is not JsonValue cash || !cash.TryGetValue<int>(out int initial) || initial<1000 || initial>10000
                || p["rewardsEnabled"] is not JsonValue enabled || !enabled.TryGetValue<bool>(out bool rewards))
                throw new InvalidDataException("Invalid custom starting cash");
            id=$"starting-money-v2:{step}:{cap}:{initial}:{(rewards?1:0)}";
        }
        if (PolicyText(p,"id") != id) throw new InvalidDataException("Starting-money policy identity mismatch");
        return id;
    }
    private static bool MoneyRewardsEnabled(JsonObject slot) => MoneyPolicyId(slot).Length>0
        && (slot["startingMoneyPolicy"]!["schemaVersion"]!.GetValue<int>()==1 || slot["startingMoneyPolicy"]!["rewardsEnabled"]!.GetValue<bool>());

    private static string UpgradeDelivery(JsonObject slot)
    {
        if (!slot.ContainsKey("upgradePolicy")) return "legacy";
        if(slot["upgradePolicy"] is JsonObject candidate&&GetInt(candidate,"schemaVersion",-1)==4)return ScopedUpgradeMode(slot);
        if (slot["upgradePolicy"] is not JsonObject p || p.Count != 2
            || p["schemaVersion"] is not JsonValue v || !v.TryGetValue<int>(out int n) || n is not (1 or 2 or 3)
            || p["delivery"] is not JsonValue d || !d.TryGetValue<string>(out string? mode) || mode != "free")
            throw new InvalidDataException("Unsupported upgrade delivery policy");
        return n == 1 ? "free" : "free-v"+n;
    }
    private static int UpgradeCatalog(JsonObject slot) => UpgradeDelivery(slot) switch { "free-v4-shared" or "free-v4-per_general"=>4,"free-v3" => 3, "free-v2" => 2, "free" => 1, _ => 0 };
    private static string FoundryModel(JsonObject slot, bool supplyWrapped = false)
    {
        if(!supplyWrapped && SupplyPolicyId(slot).Length>0){
            if(WorkPolicyId(slot).Length==0 || SupportPolicyId(slot).Length==0)throw new InvalidDataException("Supply economy requires work and unit support policies");
            _=FoundryModel(slot,true);return SupplyPolicyId(slot).StartsWith("supply-economy-v2:",StringComparison.Ordinal)?"generalszh-foundry-supply-economy-v2":"generalszh-foundry-supply-economy-v1";
        }
        if(MissionEntryPolicy(slot) is not null){var without=slot.DeepClone().AsObject();without.Remove("missionEntryPolicy");_=FoundryModel(without,supplyWrapped);return "generalszh-foundry-mission-entry-v1";}
        if(ReinforcementPolicyId(slot).Length>0){
            if(UpgradeCatalog(slot) is not (3 or 4))throw new InvalidDataException("Reinforcements require current upgrade catalog");
            var without=slot.DeepClone().AsObject();without.Remove("reinforcementPolicy");
            _=FoundryModel(without,supplyWrapped);ValidateReinforcementSelection(slot);
            return "generalszh-foundry-starting-reinforcements-v1";
        }
        if(RosterScope(slot) is not null){_=UnitPolicyId(slot);_=MoneyPolicyId(slot);_=WorkPolicyId(slot);_=SupportPolicyId(slot);_=TrapPolicyId(slot);return "generalszh-foundry-roster-scope-v1";}
        string units=UnitPolicyId(slot),money=MoneyPolicyId(slot);
        if(units.StartsWith("category-units-v1:",StringComparison.Ordinal))throw new InvalidDataException("Categories require an explicit roster contract");
        if(units.StartsWith("individual-units-v2:",StringComparison.Ordinal) || money.StartsWith("starting-money-v2:",StringComparison.Ordinal)){
            if(UpgradeCatalog(slot)!=3)throw new InvalidDataException("Shared units/custom cash require current upgrade catalog");
            _=TrapPolicyId(slot);_=SupportPolicyId(slot);_=WorkPolicyId(slot);
            return "generalszh-foundry-shared-cash-v1";
        }
        if(TrapPolicyId(slot).Length>0){
            if(UpgradeCatalog(slot)!=3)throw new InvalidDataException("Traps require current upgrade catalog");
            _=SupportPolicyId(slot);_=WorkPolicyId(slot);_=UnitPolicyId(slot);_=MoneyPolicyId(slot);
            return "generalszh-foundry-sequential-traps-v1";
        }
        if(SupportPolicyId(slot).Length>0){
            if(UpgradeCatalog(slot)!=3)throw new InvalidDataException("Unit support requires current upgrade catalog");
            _ = WorkPolicyId(slot);_ = UnitPolicyId(slot);_ = MoneyPolicyId(slot);
            return "generalszh-foundry-unit-support-v1";
        }
        if(WorkPolicyId(slot).Length>0){
            if(UpgradeCatalog(slot)!=3)throw new InvalidDataException("Work rewards require current upgrade catalog");
            _ = UnitPolicyId(slot);_ = MoneyPolicyId(slot);
            return "generalszh-foundry-work-rewards-v1";
        }
        if(UnitPolicyId(slot).Length>0){
            if(UpgradeCatalog(slot)!=3) throw new InvalidDataException("Individual units require current upgrade catalog");
            _ = MoneyPolicyId(slot);
            return "generalszh-foundry-individual-units-v1";
        }
        if (MoneyPolicyId(slot).Length > 0) {
            if(UpgradeCatalog(slot)!=3) throw new InvalidDataException("Money delivery requires the current upgrade catalog");
            return "generalszh-foundry-money-v1";
        }
        if (PromotionMode(slot) == "shuffled_optional")
            return UpgradeCatalog(slot) == 3 ? "generalszh-foundry-optional-promotions-v1"
                : throw new InvalidDataException("Optional promotions require the current free-upgrade catalog");
        return UpgradeCatalog(slot) is int v && v > 0
            ? (PromotionMode(slot) == "shuffled" ? "generalszh-foundry-free-upgrades-promotions-v" : "generalszh-foundry-free-upgrades-v") + v
            : (PromotionMode(slot) == "shuffled" ? "generalszh-foundry-promotions-v1" : "generalszh-foundry-v1");
    }

    private static void ValidateUpgradeReceipts(JsonArray receipts, JsonObject slot)
    {
        if(RosterScope(slot) is not null){ValidateScopedResearchReceipts(receipts,slot);return;}
        foreach (var node in receipts)
        {
            var receipt = AsObject(node, "upgrade receipt");
            if (GetString(receipt,"kind","") != "grant_upgrade") continue;
            string key = GetString(receipt,"groupId","");
            var entry = FreeUpgradeByItemName.Values.SingleOrDefault(r => r.Key == key);
            if (entry is null || UpgradeCatalog(slot) < entry.CatalogVersion
                || GetInt(receipt,"apItemId",-1) != entry.ItemId
                || ReadSeedStarters(slot) is not { } starters || !starters.Intersect(entry.Generals).Any())
                throw new InvalidDataException("Free upgrade receipt does not match this seed/general/item");
        }
    }
}
