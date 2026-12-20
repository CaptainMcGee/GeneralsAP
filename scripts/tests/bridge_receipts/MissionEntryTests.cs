using System.Text.Json.Nodes;
namespace GeneralsAP.Bridge;
internal static partial class Program {
 internal static void TestCompiledEntrySlot(string source,string directory) {
  Directory.CreateDirectory(directory);var slot=LoadObject(source,"compiled offline slot");ValidateFoundrySlotData(slot);
  var policy=MissionEntryPolicy(slot)??throw new Exception("Entry policy missing");
  var args=BridgeArgs.Parse(new[]{"--archipelago-dir",Path.GetFullPath(directory),"--slot-data",Path.GetFullPath(source),"--once"});
  RunCycle(args);string path=GetSessionPath(args);var session=LoadOrCreateSession(path,slot,false);
  int g=ToIntSet(policy["enabledGenerals"]).First(n=>n!=GetInt(policy,"startingGeneral",-1));
  int m=Array.FindIndex(EntryOpponents,map=>map!=EntryGenerals[g]&&map!=PolicyText(policy,"startingOpponent"));
  bool shared=PolicyText(policy,"mode")=="shared";int id=shared?270190100+m:270190200+g*8+m;
  string name=shared?"Mission Entry: "+EntryOpponents[m]:"Mission Entry: "+EntryGenerals[g]+" vs "+EntryOpponents[m];
  var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};state.ItemNameById[270190000+g]="Playable General: "+EntryGenerals[g];state.ItemNameById[id]=name;
  state.ApplyReceivedItemsPacket(new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270190000+g,1,1,1),new JsonArray(id,2,1,1))});state.ApplyToSession(session,new(),new());AtomicWriteJson(path,session);
  RunCycle(args);var inbound=LoadObject(Path.Combine(directory,"Bridge-Inbound.json"),"inbound");
  if(ToIntSet(inbound["unlockedGenerals"]).Count!=2||ToStringSet(inbound["receivedMissionEntries"]).Count!=2||ToIntSet(inbound["completedLocations"]).Count!=0||ToStringSet(inbound["completedChecks"]).Count!=0)throw new Exception("Compiled entry transport lost ownership or awarded checks");
  string before=inbound.ToJsonString();RunCycle(args);if(LoadObject(Path.Combine(directory,"Bridge-Inbound.json"),"inbound").ToJsonString()!=before)throw new Exception("Replay changed inbound");
  Console.WriteLine("PASS compiled slot validation + initial file cycle + two legitimate component receipts + file reload/replay; no checks, network or game; model="+PolicyText(slot,"logicModel"));
 }
 internal static void TestMissionEntries(string directory) {
  int checks=0;void Check(bool ok){if(!ok)throw new Exception("Entry assertion failed at "+checks);checks++;}
  void Refuse(Action action){try{action();}catch(InvalidDataException){checks++;return;}throw new Exception("Invalid entry accepted");}
  foreach(string mode in new[]{"shared","pair_specific"}) {
   var slot=new JsonObject{["version"]=2,["seedId"]="entry-test",["slotName"]="offline",["sessionNonce"]="first",["starterGenerals"]=new JsonArray(0,6),["missionEntryPolicy"]=new JsonObject{["schemaVersion"]=1,["mode"]=mode,["startingGeneral"]=0,["startingOpponent"]="tank",["enabledGenerals"]=new JsonArray(0,6)}};
   string path=Path.Combine(directory,mode+".json"),source=Path.Combine(directory,mode+".slot.json");AtomicWriteJson(source,slot);
   var session=LoadOrCreateSession(path,slot,true);ApplySeedStarters(session,slot);
   Check(ToIntSet(session["unlockedGenerals"]).SetEquals(new[]{0}));Check(ToStringSet(session["receivedMissionEntries"]).Count==1);
   int entryId=mode=="shared"?270190104:270190200+6*8+4;
   string entryName=mode=="shared"?"Mission Entry: nuke":"Mission Entry: toxin vs nuke";
   var state=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};state.ItemNameById[270190006]="Playable General: toxin";state.ItemNameById[entryId]=entryName;
   var packet=new JsonObject{["index"]=0,["items"]=new JsonArray(new JsonArray(270190006,1,1,1),new JsonArray(entryId,2,1,1))};
   state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());
   Check(ToIntSet(session["unlockedGenerals"]).SetEquals(new[]{0,6}));Check(ToStringSet(session["receivedMissionEntries"]).Count==2);
   Check(ToStringSet(session["completedChecks"]).Count==0);Check(ToIntSet(session["completedLocations"]).Count==0);
   string before=session.ToJsonString();state.ApplyReceivedItemsPacket(packet);state.ApplyToSession(session,new(),new());Check(before==session.ToJsonString());
   AtomicWriteJson(path,session);slot["sessionNonce"]="reconnected";var resumed=LoadOrCreateSession(path,slot,false);ApplySeedStarters(resumed,slot);Check(ToIntSet(resumed["unlockedGenerals"]).SetEquals(new[]{0,6}));
   var inbound=BuildInbound(resumed,slot,source);Check(inbound["seedStarterGenerals"]!.ToJsonString()=="[0]");Check(inbound["receivedMissionEntries"]!.AsArray().Count==2);
   var tampered=resumed.DeepClone().AsObject();tampered["unlockedGenerals"]=new JsonArray(0,1,6);Refuse(()=>BuildInbound(tampered,slot,source));
   Refuse(()=>EntryItem(slot,270190006,"Playable General: laser"));Refuse(()=>EntryItem(slot,270190107,"Mission Entry: boss"));
   var bad=slot.DeepClone().AsObject();bad["missionEntryPolicy"]!["startingOpponent"]="air_force";Refuse(()=>MissionEntryPolicy(bad));
   bad=slot.DeepClone().AsObject();bad["missionEntryPolicy"]!["mode"]="unknown";Refuse(()=>MissionEntryPolicy(bad));
   bad=slot.DeepClone().AsObject();bad.Remove("missionEntryPolicy");Refuse(()=>LoadOrCreateSession(path,bad,false));
   var reconnect=new NetworkBridgeState(new BridgeArgs()){SlotData=slot};string ownership=resumed["unlockedGenerals"]!.ToJsonString();reconnect.ApplyToSession(resumed,new(),new());Check(resumed["unlockedGenerals"]!.ToJsonString()==ownership);
  }
  var legacy=new JsonObject{["starterGenerals"]=new JsonArray(0,3,6)};var legacySession=new JsonObject{["sessionOptions"]=new JsonObject()};ApplySeedStarters(legacySession,legacy);Check(ToIntSet(legacySession["unlockedGenerals"]).SetEquals(new[]{0,3,6}));
  Console.WriteLine($"PASS {checks} managed mission-entry checks; file/replay/identity, no network or game");
 }
}
