using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program
{
    private static readonly string[] EntryGenerals = { "air_force", "laser", "superweapon", "tank", "infantry", "nuke", "toxin", "demolition", "stealth" };
    private static readonly string[] EntryOpponents = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin" };
    private static JsonObject? MissionEntryPolicy(JsonObject doc)
    {
        if (!doc.ContainsKey("missionEntryPolicy")) return null;
        if (doc["missionEntryPolicy"] is not JsonObject p
            || p["schemaVersion"] is not JsonValue svNode || !svNode.TryGetValue<int>(out int schemaVersion)
            || schemaVersion is not (1 or 2)
            || p.Count != (schemaVersion == 1 ? 5 : 7)
            || PolicyText(p,"mode") is not ("shared" or "pair_specific")
            || p["enabledGenerals"] is not JsonArray enabled || enabled.Count==0)
            throw new InvalidDataException("Unsupported mission entry policy");
        SortedSet<int> selected=new();
        foreach(var node in enabled)
            if(node is not JsonValue v || !v.TryGetValue<int>(out int g) || g<0 || g>8 || !selected.Add(g))
                throw new InvalidDataException("Invalid entry roster");
        if (p["startingGeneral"] is not JsonValue sgNode || !sgNode.TryGetValue<int>(out int starter))
            throw new InvalidDataException("Invalid mission entry startingGeneral");
        string opponent=PolicyText(p,"startingOpponent");
        if(!selected.Contains(starter) || !EntryOpponents.Contains(opponent) || EntryGenerals[starter]==opponent
            || doc.ContainsKey("starterGenerals") && !(ReadSeedStarters(doc)?.SetEquals(selected)??false))
            throw new InvalidDataException("Invalid mission entry starting pair/roster");
        if (schemaVersion == 2)
        {
            if (p["startingGenerals"] is not JsonArray sgArr || sgArr.Count == 0
                || p["startingPairs"] is not JsonArray spArr || spArr.Count == 0)
                throw new InvalidDataException("Invalid mission entry policy v2 starting pairs");
            List<int> declaredGens = [];
            SortedSet<int> declaredGenSet = new();
            foreach (var node in sgArr)
            {
                if (node is not JsonValue gv || !gv.TryGetValue<int>(out int g) || !selected.Contains(g) || !declaredGenSet.Add(g))
                    throw new InvalidDataException("Invalid v2 startingGenerals");
                declaredGens.Add(g);
            }
            if (!declaredGens.SequenceEqual(declaredGenSet))
                throw new InvalidDataException("v2 startingGenerals must be sorted and unique");
            SortedSet<int> pairGens = new();
            HashSet<(int, string)> seenPairs = new();
            int firstGen = -1;
            string firstOpp = "";
            for (int i = 0; i < spArr.Count; i++)
            {
                if (spArr[i] is not JsonObject po || po.Count != 2
                    || po["general"] is not JsonValue pgNode || !pgNode.TryGetValue<int>(out int pg))
                    throw new InvalidDataException("Invalid v2 starting pair entry");
                string popp = PolicyText(po, "opponent");
                if (!selected.Contains(pg) || !EntryOpponents.Contains(popp) || EntryGenerals[pg] == popp
                    || !seenPairs.Add((pg, popp)))
                    throw new InvalidDataException("Illegal or duplicate v2 starting pair");
                if (i == 0) { firstGen = pg; firstOpp = popp; }
                pairGens.Add(pg);
            }
            if (firstGen != starter || firstOpp != opponent || !pairGens.SetEquals(declaredGenSet))
                throw new InvalidDataException("v2 starting pair metadata mismatch");
        }
        return p;
    }
    private static (SortedSet<int> Generals, SortedSet<string> Entries) EntryStartingStarters(JsonObject p)
    {
        string mode = PolicyText(p, "mode");
        SortedSet<int> generals = new();
        SortedSet<string> entries = new(StringComparer.Ordinal);
        if (GetInt(p, "schemaVersion", 1) >= 2 && p["startingPairs"] is JsonArray pairs)
        {
            foreach (var node in pairs)
            {
                var po = AsObject(node, "startingPair");
                int g = GetInt(po, "general", -1);
                string opp = PolicyText(po, "opponent");
                generals.Add(g);
                entries.Add(mode == "shared" ? opp : EntryGenerals[g] + ":" + opp);
            }
            return (generals, entries);
        }
        int starter = GetInt(p, "startingGeneral", -1);
        string opponent = PolicyText(p, "startingOpponent");
        generals.Add(starter);
        entries.Add(mode == "shared" ? opponent : EntryGenerals[starter] + ":" + opponent);
        return (generals, entries);
    }
    private static (string Kind,string Key)? EntryItem(JsonObject slot,long id,string name)
    {
        bool reserved=id>=270190000 && id<270190300;
        bool named=name.StartsWith("Playable General: ",StringComparison.Ordinal)||name.StartsWith("Mission Entry: ",StringComparison.Ordinal);
        if(!reserved&&!named)return null;
        var p=MissionEntryPolicy(slot)??throw new InvalidDataException("Entry item without entry policy");
        var enabled=ToIntSet(p["enabledGenerals"]);
        foreach(int g in enabled) {
            if(id==270190000+g && name=="Playable General: "+EntryGenerals[g])return ("unlock_general",EntryGenerals[g]);
            for(int m=0;m<EntryOpponents.Length;m++) {
                string map=EntryOpponents[m]; if(map==EntryGenerals[g])continue;
                if(PolicyText(p,"mode")=="shared" && id==270190100+m && name=="Mission Entry: "+map)return ("unlock_entry",map);
                if(PolicyText(p,"mode")=="pair_specific" && id==270190200+g*8+m && name=="Mission Entry: "+EntryGenerals[g]+" vs "+map)
                    return ("unlock_entry",EntryGenerals[g]+":"+map);
            }
        }
        throw new InvalidDataException("Entry item identity/mode/roster mismatch");
    }
    private static (SortedSet<int> Generals,SortedSet<string> Entries) EntryOwnership(JsonObject slot,JsonArray receipts)
    {
        var p=MissionEntryPolicy(slot)!;
        var (generals, entries) = EntryStartingStarters(p);
        HashSet<int> sequences=new();
        foreach(var node in receipts) {
            var r=AsObject(node,"entry receipt");string kind=GetString(r,"kind","");
            int itemId=GetInt(r,"apItemId",-1);
            if(kind is not ("unlock_general" or "unlock_entry")) {
                if(itemId>=270190000 && itemId<270190300)throw new InvalidDataException("Entry item has wrong receipt kind");
                continue;
            }
            var item=EntryItem(slot,GetInt(r,"apItemId",-1),GetString(r,"itemName",""));
            int sequence=GetInt(r,"sequence",-1);
            if(item is null || item.Value.Kind!=kind || item.Value.Key!=GetString(r,"groupId","") || sequence<0 || !sequences.Add(sequence))
                throw new InvalidDataException("Invalid entry receipt");
            if(kind=="unlock_general")generals.Add(Array.IndexOf(EntryGenerals,item.Value.Key));else entries.Add(item.Value.Key);
        }
        return (generals,entries);
    }
    private static bool ApplyEntryOwnership(JsonObject session,JsonObject slot)
    {
        var owned=EntryOwnership(slot,CloneArray(session["receivedItems"]));
        bool changed=!ToIntSet(session["unlockedGenerals"]).SetEquals(owned.Generals)||!ToStringSet(session["receivedMissionEntries"]).SetEquals(owned.Entries);
        session["unlockedGenerals"]=ToJsonArray(owned.Generals);session["receivedMissionEntries"]=ToJsonArray(owned.Entries);
        return changed;
    }
    private static bool ApplyEntryStarters(JsonObject session,JsonObject slot)
    {
        var p=MissionEntryPolicy(slot)!;var (starter, _) = EntryStartingStarters(p);
        foreach(string field in new[]{"seedStarterGenerals","startingGenerals"})
            if(session.ContainsKey(field)&&ToIntSet(session[field]).Count>0&&!ToIntSet(session[field]).SetEquals(starter))throw new InvalidDataException("Entry starter changed");
        session["seedStarterGenerals"]=ToJsonArray(starter);session["startingGenerals"]=ToJsonArray(starter);
        var options=session["sessionOptions"] as JsonObject??throw new InvalidDataException("Invalid entry session options");options["starterGenerals"]=ToJsonArray(starter);
        return ApplyEntryOwnership(session,slot);
    }
}
