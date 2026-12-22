using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static JsonObject? RosterScope(JsonObject slot) {
        if(!slot.ContainsKey("rosterScopePolicy"))return null;
        if(slot["rosterScopePolicy"] is not JsonObject p||p.Count!=6||GetInt(p,"schemaVersion",-1)!=1
           ||PolicyText(p,"catalogHash")!=RosterCatalog.Hash||GetInt(p,"campsPerMission",-1)<6||GetInt(p,"campsPerMission",-1)>9
           ||PolicyText(p,"roster") is not ("one_per_faction" or "all_nine")
           ||PolicyText(p,"units") is not ("grouped" or "grouped_per_general" or "individual_shared" or "individual_general")
           ||PolicyText(p,"upgrades") is not ("shared" or "per_general"))throw new InvalidDataException("Unsupported roster scope");
        var selected=ReadSeedStarters(slot)??throw new InvalidDataException("Missing roster selection");
        if(PolicyText(p,"roster")=="all_nine" ? !selected.SetEquals(Enumerable.Range(0,9)) : selected.Count!=3||selected.Select(g=>g/3).Distinct().Count()!=3)
            throw new InvalidDataException("Roster selection mismatch");
        if(slot["upgradePolicy"] is not JsonObject u||u.Count!=4||GetInt(u,"schemaVersion",-1)!=4
           ||PolicyText(u,"delivery")!="free"||PolicyText(u,"catalogHash")!=RosterCatalog.Hash||PolicyText(u,"scope")!=PolicyText(p,"upgrades"))
            throw new InvalidDataException("Research scope mismatch");
        if(PolicyText(p,"units")=="grouped" ? slot.ContainsKey("unitUnlockPolicy") : slot["unitUnlockPolicy"] is not JsonObject units||PolicyText(units,"mode")!=PolicyText(p,"units"))
            throw new InvalidDataException("Unit scope mismatch");
        return p;
    }
    private static string ScopedUpgradeMode(JsonObject slot) => "free-v4-"+PolicyText(RosterScope(slot)??throw new InvalidDataException("Missing roster policy"),"upgrades");
    private static RosterCatalog.Research? ScopedResearch(JsonObject slot,string name,int itemId) {
        var p=RosterScope(slot);if(p is null)return null;
        bool scoped=PolicyText(p,"upgrades")=="per_general";
        var row=RosterCatalog.ResearchItems.SingleOrDefault(r=>r.ItemId==itemId&&r.Scoped==scoped);
        var selected=ReadSeedStarters(slot)!;
        if(row is null||row.Name!=name||(row.General>=0&&!selected.Contains(row.General)))
            throw new InvalidDataException("Research item outside scope/general");
        // Shared applicability comes from generated native effect routes, not spelling.
        if(!row.Generals.Any(selected.Contains))
            throw new InvalidDataException("Research has no selected general");
        return row;
    }
    private static void ValidateScopedResearchReceipts(JsonArray receipts,JsonObject slot) {
        var p=RosterScope(slot)!;bool scoped=PolicyText(p,"upgrades")=="per_general";var selected=ReadSeedStarters(slot)!;
        HashSet<string> seen=new(StringComparer.Ordinal);
        foreach(var node in receipts){var r=AsObject(node,"research receipt");if(GetString(r,"kind","")!="grant_upgrade")continue;
            string key=GetString(r,"groupId","");
            var row=RosterCatalog.ResearchItems.SingleOrDefault(x=>x.Scoped==scoped&&Enumerable.Range(1,x.Copies).Any(n=>key==x.Key+".level"+n));
            if(row is null||row.ItemId!=GetInt(r,"apItemId",-1)||!row.Generals.Any(selected.Contains)||!seen.Add(key)
               ||key.EndsWith(".level2",StringComparison.Ordinal)&&!seen.Contains(row.Key+".level1"))throw new InvalidDataException("Invalid scoped research level/identity");
        }
    }
}
