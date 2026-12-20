using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program
{
    private static readonly string[] EntryGenerals = { "air_force", "laser", "superweapon", "tank", "infantry", "nuke", "toxin", "demolition", "stealth" };
    private static readonly string[] EntryOpponents = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin" };
    private static JsonObject? MissionEntryPolicy(JsonObject doc)
    {
        if (!doc.ContainsKey("missionEntryPolicy")) return null;
        if (doc["missionEntryPolicy"] is not JsonObject p || p.Count != 5
            || GetInt(p,"schemaVersion",-1)!=1 || PolicyText(p,"mode") is not ("shared" or "pair_specific")
            || p["enabledGenerals"] is not JsonArray enabled || enabled.Count==0)
            throw new InvalidDataException("Unsupported mission entry policy");
        SortedSet<int> selected=new();
        foreach(var node in enabled)
            if(node is not JsonValue v || !v.TryGetValue<int>(out int g) || g<0 || g>8 || !selected.Add(g))
                throw new InvalidDataException("Invalid entry roster");
        int starter=GetInt(p,"startingGeneral",-1); string opponent=PolicyText(p,"startingOpponent");
        if(!selected.Contains(starter) || !EntryOpponents.Contains(opponent) || EntryGenerals[starter]==opponent
            || doc.ContainsKey("starterGenerals") && !(ReadSeedStarters(doc)?.SetEquals(selected)??false))
            throw new InvalidDataException("Invalid mission entry starting pair/roster");
        return p;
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
        var p=MissionEntryPolicy(slot)!; int starter=GetInt(p,"startingGeneral",-1);
        SortedSet<int> generals=new(){starter};SortedSet<string> entries=new(StringComparer.Ordinal){PolicyText(p,"mode")=="shared"?PolicyText(p,"startingOpponent"):EntryGenerals[starter]+":"+PolicyText(p,"startingOpponent")};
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
        var p=MissionEntryPolicy(slot)!;var starter=new SortedSet<int>{GetInt(p,"startingGeneral",-1)};
        foreach(string field in new[]{"seedStarterGenerals","startingGenerals"})
            if(session.ContainsKey(field)&&ToIntSet(session[field]).Count>0&&!ToIntSet(session[field]).SetEquals(starter))throw new InvalidDataException("Entry starter changed");
        session["seedStarterGenerals"]=ToJsonArray(starter);session["startingGenerals"]=ToJsonArray(starter);
        var options=session["sessionOptions"] as JsonObject??throw new InvalidDataException("Invalid entry session options");options["starterGenerals"]=ToJsonArray(starter);
        return ApplyEntryOwnership(session,slot);
    }
}
