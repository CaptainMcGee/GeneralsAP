using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
    private static readonly string[] TrapKeys={"production_delay","radar_interference"};
    private static readonly string[] TrapNames={"Production Delay Trap","Radar Interference Trap"};
    private static string TrapPolicyId(JsonObject doc){
        if(!doc.ContainsKey("trapPolicy"))return "";
        if(doc["trapPolicy"] is not JsonObject p||p.Count!=7||GetInt(p,"schemaVersion",-1)!=1
            ||p["types"] is not JsonArray types||types.Count is <1 or >2)
            throw new InvalidDataException("Invalid sequential trap policy");
        int lo=GetInt(p,"delayMinMinutes",-1),hi=GetInt(p,"delayMaxMinutes",-1),duration=GetInt(p,"durationSeconds",-1),slow=GetInt(p,"productionSlowdownPercent",-1);
        if(lo<5||hi>15||lo>hi||duration<15||duration>45||slow<10||slow>25)throw new InvalidDataException("Invalid trap limits");
        var keys=new SortedSet<string>(StringComparer.Ordinal);
        foreach(var node in types){
            if(node is not JsonValue v||!v.TryGetValue<string>(out string? key)||!TrapKeys.Contains(key)||!keys.Add(key))throw new InvalidDataException("Invalid trap types");
        }
        string id=$"sequential-traps-v1:{lo}:{hi}:{duration}:{slow}:"+string.Join(',',keys);
        if(GetString(p,"id","")!=id)throw new InvalidDataException("Trap policy identity mismatch");return id;
    }
    private static bool TrapEnabled(JsonObject doc,int i)=>TrapPolicyId(doc).Length>0&&doc["trapPolicy"]!["types"]!.AsArray().Any(n=>n!.GetValue<string>()==TrapKeys[i]);
    private static void ValidateTrapReceipts(JsonArray receipts,JsonObject slot){
        foreach(var node in receipts){var r=AsObject(node,"trap receipt");if(GetString(r,"kind","")!="queue_trap")continue;
            int i=Array.IndexOf(TrapKeys,GetString(r,"groupId",""));
            if(i<0||!TrapEnabled(slot,i)||GetInt(r,"apItemId",-1)!=270100405+i)throw new InvalidDataException("Trap receipt does not match policy/item");
        }
    }
}
