using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static class ReceiptTestEntry
{
    public static void Main(string[] args)
    {
        if(args.Length==3&&args[0]=="--supply-exported"){Program.TestExportedSupply(args[1],args[2]);return;}
        if(args.Length==3&&args[0]=="--supply-contracts"){Program.TestSupplyContracts(args[1],args[2]);return;}
        if(args.Length==3&&args[0]=="--compiled-entry-slot"){Program.TestCompiledEntrySlot(args[1],args[2]);return;}
        if(args.Length==2&&args[0]=="--mission-entries"){Program.TestMissionEntries(args[1]);return;}
        if(args.Length==2&&args[0]=="--roster-scopes"){Program.TestRosterScopes(args[1]);return;}
        if (args.Length == 2 && args[0] == "--reward-visibility")
        {
            Program.TestRewardVisibility(args[1]);
            return;
        }
        if (args.Length == 2 && args[0] == "--controlled-stop-contracts")
        {
            Program.TestControlledStopContracts(args[1]).GetAwaiter().GetResult();
            return;
        }
        if (args.Length == 2 && args[0] == "--atomic-publication-contracts")
        {
            Program.TestAtomicPublication(args[1]);
            return;
        }
        if(args.Length==3&&args[0]=="--shared-cash-contracts"){
            try{Program.TestSharedCashContracts(args[1],args[2]);}catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}return;
        }
        if(args.Length==3&&args[0]=="--pool-contracts"){
            try{Program.TestPoolContracts(args[1],args[2]);}catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}return;
        }
        if(args.Length==3&&args[0]=="--trap-contracts"){
            try{Program.TestTrapContracts(args[1],args[2]);}catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}return;
        }
        if(args.Length==3&&args[0]=="--support-contracts"){
            try{Program.TestSupportContracts(args[1],args[2]);}catch(Exception error){Console.Error.WriteLine(error);Environment.ExitCode=1;}return;
        }
        if(args.Length==3 && args[0]=="--work-contracts") {
            try { Program.TestWorkContracts(args[1],args[2]); }
            catch(Exception error) { Console.Error.WriteLine(error); Environment.ExitCode=1; }
            return;
        }
        if(args.Length==3 && args[0]=="--individual-contracts") {
            try { Program.TestIndividualContracts(args[1],args[2]); }
            catch(Exception error) { Console.Error.WriteLine(error); Environment.ExitCode=1; }
            return;
        }
        if(args.Length==3 && args[0]=="--money-contracts") {
            try { Program.TestMoneyContracts(args[1],args[2]); }
            catch(Exception error) { Console.Error.WriteLine(error); Environment.ExitCode=1; }
            return;
        }
        if (args.Length == 2 && args[0] == "--private-cli-guards")
        {
            Program.TestPrivateCliGuard(args[1]);
            return;
        }
        if (args.Length > 0 && args[0] == "--private-mapping")
        {
            Environment.ExitCode = Program.RunPrivateChildAsync(args, Program.TestPrivateInertSession).GetAwaiter().GetResult();
            return;
        }
        if (args.Length == 3 && args[0] == "--private-startup-contracts")
        {
            Program.TestPrivateStartup(args[1], args[2]);
            return;
        }
        if (args.Length == 1 && args[0] == "--private-channel-contracts")
        {
            PrivateChannelTests.Run();
            return;
        }
        if (args.Length == 1 && args[0] == "--private-profile-contracts")
        {
            PrivateProfileTests.Run();
            return;
        }
        if (args.Length == 1 && args[0] == "--private-frame-contracts")
        {
            PrivateFrameTests.Run();
            return;
        }
        if (args.Length == 2 && args[0] == "--connection-lifetime-contracts")
        {
            Program.TestConnectionLifetimeContracts(args[1]).GetAwaiter().GetResult();
            return;
        }
        if (args.Length == 3 && args[0] == "--shell-status-contracts")
        {
            Program.TestShellStatusContracts(args[1], args[2]);
            return;
        }
        if (args.Length == 3 && args[0] == "--tank-progress")
        {
            Program.TestTankProgress(args[1], args[2]);
            return;
        }
        if (args.Length == 2 && args[0] == "--optional-promotion-contracts")
        {
            Program.TestOptionalPromotionContracts(args[1]);
            return;
        }
        if (args.Length == 1 && args[0] == "--addon-choice-contracts")
        {
            Program.TestAddonChoiceContracts();
            return;
        }
        if (args.Length == 1 && args[0] == "--free-upgrade-catalog-contracts")
        {
            Program.TestFreeUpgradeCatalogContracts();
            return;
        }
        if (args.Length == 1 && args[0] == "--free-upgrade-contracts")
        {
            Program.TestFreeUpgradeContracts();
            return;
        }
        if (args.Length == 1 && args[0] == "--promotion-contracts")
        {
            Program.TestPromotionContracts();
            return;
        }
        if (args.Length == 1 && args[0] == "--medal-contracts")
        {
            Program.TestMedalContracts();
            return;
        }
        if (args.Length == 1 && args[0] == "--goal-contracts")
        {
            Program.TestGoalContracts();
            return;
        }
        Program.TestReceiptContracts();
        if (args.Length == 4 && args[0] == "--foundry" && args[2] == "--loadouts")
        {
            Program.TestFoundryReaderContracts(args[1]); Program.TestCampLoadouts(args[3]); return;
        }
        if (args.Length == 2 && args[0] == "--foundry") Program.TestFoundryReaderContracts(args[1]);
        else if (args.Length == 4 && args[0] == "--foundry-export" && args[2] == "--roots")
            Program.TestFoundryReaderContracts(args[1], int.Parse(args[3]));
        else if (args.Length == 1) Program.TestExportedWorldStarters(args[0]);
        else if (args.Length != 0) throw new ArgumentException("Expected at most one exported world slot-data path");
    }
}

// Compile the actual bridge sources into this managed, network-free contract test.
internal static partial class Program
{
    internal static void TestCampLoadouts(string path)
    {
        var rows = JsonNode.Parse(File.ReadAllText(path))!.AsArray();
        foreach (var row in rows)
        {
            string[] upgrades = row!["upgrades"]!.AsArray().Select(v => v!.GetValue<string>()).ToArray();
            string[] flags = row["flags"]!.AsArray().Select(v => v!.GetValue<string>()).ToArray();
            if (IsSupportedCampLoadout(row["template"]!.GetValue<string>(), upgrades, flags) != row["expected"]!.GetValue<bool>())
                throw new Exception("Bridge/native loadout disagreement: " + row.ToJsonString());
        }
        Console.WriteLine($"PASS: {rows.Count} shared Python/bridge loadout cases");
    }

    internal static void TestFoundryReaderContracts(string path, int expectedRoots = 6)
    {
        var slot = JsonNode.Parse(File.ReadAllText(path))!.AsObject();
        ValidateFoundrySlotData(slot);
        var mapping = BuildRuntimeKeyMap(slot);
        if (mapping.Count != 8 + expectedRoots)
            throw new Exception("V3 root expansion/runtime mapping changed");
        int roots = 0;
        foreach (var map in slot["maps"]!.AsObject())
            foreach (var camp in map.Value!["clusters"]!.AsArray())
                foreach (var unit in camp!["units"]!.AsArray())
                {
                    if (mapping[unit!["runtimeKey"]!.GetValue<string>()] != unit["apLocationId"]!.GetValue<int>())
                        throw new Exception("Registered root identity changed in bridge mapping");
                    roots++;
                }
        if (roots != expectedRoots) throw new Exception("Unexpected registered root count");
        Action<JsonObject>[] invalid = {
            s => s["version"] = 4,
            s => s["version"] = 2,
            s => s["version"] = "3",
            s => s.Remove("version"),
            s => s["combatProfileHash"] = "wrong",
            s => s["combatProfile"]!["gameDifficulty"] = "hard",
            s => s["maps"]!["air_force"]!["clusters"]![0]!["tierScaling"]!["hpMult"] = 3,
            s => s["maps"]!["air_force"]!["clusters"]![0]!["maxChaseRadius"] = 1,
            s => s["maps"]!["air_force"]!["clusters"]![0]!["units"]![0]!["apLocationId"] = 99,
            s => s["maps"]!["air_force"]!["clusters"]![0]!["units"]![0]!["upgrades"] = "wrong",
            s => s["maps"]!["air_force"]!["clusters"]![0]!["units"]![0]!["upgrades"] = new JsonArray("Upgrade_Unknown"),
            s => s["maps"]!["air_force"]!["clusters"]![0]!["units"]![0]!["weaponSetFlags"] = new JsonArray("CRATEUPGRADE_TWO"),
        };
        foreach (var change in invalid)
        {
            var bad = slot.DeepClone().AsObject(); change(bad);
            bool rejected = false;
            try { BuildRuntimeKeyMap(bad); } catch (InvalidDataException) { rejected = true; }
            if (!rejected) throw new Exception("Invalid V3 content admitted");
        }
        string folder = Path.Combine(AppContext.BaseDirectory, "foundry-" + Guid.NewGuid().ToString("N"));
        var args = BridgeArgs.Parse(new[] { "--archipelago-dir", folder, "--slot-data", Path.GetFullPath(path), "--once" });
        RunCycle(args);
        string inboundPath = Path.Combine(folder, "Bridge-Inbound.json");
        var inbound = JsonNode.Parse(File.ReadAllText(inboundPath))!.AsObject();
        if (GetInt(inbound, "slotDataVersion", 0) != 3 || GetString(inbound, "seedId", "") != slot["seedId"]!.GetValue<string>()
            || GetString(inbound, "slotDataHash", "") != FileSha256(Path.Combine(folder, SlotDataFileName)))
            throw new Exception("V3 bridge/native handoff lost version, session binding or byte hash");
        string before = File.ReadAllText(Path.Combine(folder, SlotDataFileName));
        string badPath = Path.Combine(folder, "invalid-source.json");
        var changed = slot.DeepClone().AsObject(); changed["combatProfileHash"] = "wrong";
        File.WriteAllText(badPath, changed.ToJsonString());
        bool refused = false;
        try { RunCycle(BridgeArgs.Parse(new[] { "--archipelago-dir", folder, "--slot-data", badPath, "--once" })); }
        catch (InvalidDataException) { refused = true; }
        if (!refused || File.ReadAllText(Path.Combine(folder, SlotDataFileName)) != before)
            throw new Exception("Rejected content overwrote the accepted seed file");
        Console.WriteLine($"PASS: actual v3 file bridge cycle, {roots} camp roots, profile/loadout/identity rejection and preserved accepted file");
    }

    internal static void TestExportedWorldStarters(string slotPath)
    {
        var slot = JsonNode.Parse(File.ReadAllText(slotPath))!.AsObject();
        _ = ReadSeedStarters(slot) ?? throw new Exception("Production world exported no starter selection");
        var state = new NetworkBridgeState(new BridgeArgs()) { SlotData = slot };
        state.ItemNameById[270100009] = "Shared War Factories and Arms Dealers";
        if (!state.ApplyReceivedItemsPacket(new JsonObject
        {
            ["index"] = 0,
            ["items"] = new JsonArray(new JsonArray(270100009, 270000003, 1, 1)),
        })) throw new Exception("Export handoff test facility receipt refused");
        var session = new JsonObject();
        state.ApplyToSession(session, new HashSet<int>(), new Dictionary<int, string>());
        var inbound = BuildInbound(session, slot, Path.GetFullPath(slotPath));
        string expected = slot["starterGenerals"]!.ToJsonString();
        foreach (string field in new[] { "startingGenerals", "unlockedGenerals", "seedStarterGenerals" })
            if (inbound[field]!.ToJsonString() != expected)
                throw new Exception($"Exported world selection drifted at inbound {field}");
        if (inbound["sessionOptions"]!["starterGenerals"]!.ToJsonString() != expected)
            throw new Exception("Exported world selection drifted in runtime options");
        File.WriteAllText(Path.Combine(AppContext.BaseDirectory, "ExportedWorldInbound.json"), inbound.ToJsonString());
        Console.WriteLine($"PASS: registered world export -> bridge -> native inbound starters {expected}");
    }

    internal static void TestReceiptContracts()
    {
        static void Check(bool condition, string message)
        {
            if (!condition) throw new Exception(message);
        }

        static JsonObject Packet(int index, params long[] ids) => new()
        {
            ["index"] = index,
            ["items"] = new JsonArray(ids.Select(id => (JsonNode)new JsonArray(id, 270000003, 1, 1)).ToArray()),
        };

        static NetworkBridgeState State()
        {
            NetworkBridgeState state = new(new BridgeArgs())
            {
                SlotData = new JsonObject { ["seedId"] = "receipt-seed", ["slotName"] = "Tester", ["sessionNonce"] = "receipt-seed:1" },
            };
            state.ItemNameById[1] = "Shared Tanks";
            state.ItemNameById[2] = "Shared Rocket Infantry";
            state.ItemNameById[3] = "Progressive Starting Money";
            state.ItemNameById[4] = "Progressive Production";
            return state;
        }

        static void Apply(NetworkBridgeState state, JsonObject session) =>
            state.ApplyToSession(session, new HashSet<int> { 270000003 }, new Dictionary<int, string> { [270000003] = "mission.tank.victory" });

        var extras = State();
        string[] extraNames = { "Shared Infantry Vehicles", "Shared Miscellaneous Infantry", "Shared Miscellaneous Vehicles",
            "Shared Helicopters", "Shared Airfields", "Shared Planes", "Vehicle Upgrades",
            "Income Buildings", "Superweapon Buildings" };
        string[] extraGroups = { "Shared_InfantryVehicles", "Shared_MiscInfantry", "Shared_MiscVehicles",
            "Shared_ComanchesHelixes", "Shared_AirFields", "Shared_PlaneTypeAircraft", "Upgrade_Vehicles",
            "Shared_AltMoneyBuildings", "Shared_Superweapons" };
        long[] extraIds = Enumerable.Range(12, 9).Select(i => 270100000L + i).ToArray();
        for (int i = 0; i < extraNames.Length; i++) extras.ItemNameById[extraIds[i]] = extraNames[i];
        Check(extras.ApplyReceivedItemsPacket(Packet(0, extraIds)), "Foundry group receipts refused");
        var extraSession = new JsonObject();
        Apply(extras, extraSession);
        Check(extraSession["receivedItems"]!.AsArray().Select(item => item!["groupId"]!.GetValue<string>())
            .SequenceEqual(extraGroups), "Foundry group receipts lost exact runtime unlock names");
        Check(GetInt(extraSession["sessionOptions"]!.AsObject(), "startingCashBonus", -1) == 0,
            "Unit unlock groups granted money");
        string extraBefore = extraSession.ToJsonString();
        Check(extras.ApplyReceivedItemsPacket(Packet(0, extraIds)), "Replayed Foundry receipt history refused");
        Apply(extras, extraSession);
        Check(extraSession.ToJsonString() == extraBefore, "Replayed Foundry unlocks changed delivery");

        var facilities = State();
        facilities.ItemNameById[270100009] = "Shared War Factories and Arms Dealers";
        facilities.ItemNameById[270100010] = "Shared Strategy Buildings";
        facilities.ItemNameById[270100011] = "Shared Base Defenses";
        Check(facilities.ApplyReceivedItemsPacket(Packet(0, 270100009, 270100010, 270100011)), "Facility receipts refused");
        var facilitySession = new JsonObject();
        Apply(facilities, facilitySession);
        var facilityGroups = facilitySession["receivedItems"]!.AsArray()
            .Select(item => item!["groupId"]!.GetValue<string>()).ToArray();
        Check(facilityGroups.SequenceEqual(new[] { "Shared_WarFactoriesArmsDealers", "Shared_StrategyBuildings", "Shared_BaseDefenses" }),
            "Facility items did not unlock actual runtime groups");
        string facilityBefore = facilitySession.ToJsonString();
        Check(facilities.ApplyReceivedItemsPacket(Packet(0, 270100009, 270100010, 270100011)), "Facility replay refused");
        Apply(facilities, facilitySession);
        Check(facilitySession.ToJsonString() == facilityBefore, "Facility replay changed grants");

        var selectedState = State();
        selectedState.SlotData!["starterGenerals"] = new JsonArray(6);
        var selectedSession = new JsonObject();
        Apply(selectedState, selectedSession);
        foreach (string field in new[] { "startingGenerals", "unlockedGenerals", "seedStarterGenerals" })
            Check(selectedSession[field]!.ToJsonString() == "[6]", $"Seed selection missing from {field}");
        Check(selectedSession["sessionOptions"]!["starterGenerals"]!.ToJsonString() == "[6]", "Pre-sync options lost seed starters");
        Check(selectedState.ApplyReceivedItemsPacket(Packet(0, 1, 3)), "Selected seed history refused");
        Apply(selectedState, selectedSession);
        Check(selectedSession["sessionOptions"]!["starterGenerals"]!.ToJsonString() == "[6]", "Receipt-derived options erased seed starters");
        string selectedBefore = selectedSession.ToJsonString();
        Apply(selectedState, selectedSession);
        Check(selectedSession.ToJsonString() == selectedBefore, "Seed starter reconnect changed grants");
        selectedState.SlotData["starterGenerals"] = new JsonArray(7);
        try { Apply(selectedState, selectedSession); throw new Exception("Changed seed selection accepted"); }
        catch (InvalidOperationException) { }
        Check(selectedSession.ToJsonString() == selectedBefore, "Conflicting selection partially mutated session");
        selectedState.SlotData.Remove("starterGenerals");
        try { Apply(selectedState, selectedSession); throw new Exception("Bound selection silently downgraded to fixture mode"); }
        catch (InvalidOperationException) { }
        selectedState.SlotData["starterGenerals"] = new JsonArray(6);
        var malformedOptions = (JsonObject)selectedSession.DeepClone();
        malformedOptions["sessionOptions"] = true;
        string malformedBefore = malformedOptions.ToJsonString();
        try { Apply(selectedState, malformedOptions); throw new Exception("Malformed starter options accepted"); }
        catch (InvalidDataException) { }
        Check(malformedOptions.ToJsonString() == malformedBefore, "Invalid options partially mutated starter binding");
        string restartPath = Path.Combine(AppContext.BaseDirectory, "StarterRestartSession.json");
        File.WriteAllText(restartPath, selectedBefore);
        JsonObject restartedSession = LoadOrCreateSession(restartPath, selectedState.SlotData, false);
        var restartedState = State();
        restartedState.SlotData!["starterGenerals"] = new JsonArray(6);
        string restartedBefore = restartedSession.ToJsonString();
        Apply(restartedState, restartedSession);
        Check(restartedSession.ToJsonString() == restartedBefore, "Restart changed explicit starters before history sync");
        Check(restartedState.ApplyReceivedItemsPacket(Packet(0, 1, 3)), "Restart history refused");
        Apply(restartedState, restartedSession);
        Check(restartedSession.ToJsonString() == restartedBefore, "Restart replay changed persisted selection or receipts");
        foreach (JsonNode? invalid in new JsonNode?[] { null, new JsonArray(), new JsonArray(9), new JsonArray(6, 6), new JsonArray(true), new JsonArray("6") })
        {
            var invalidSlot = new JsonObject { ["starterGenerals"] = invalid };
            try { ReadSeedStarters(invalidSlot); throw new Exception("Invalid seed starter field accepted"); }
            catch (InvalidDataException) { }
        }
        // Keep generated producer bytes for the separate native parser check.
        string selectedSlotPath = Path.Combine(AppContext.BaseDirectory, "StarterSlotData.json");
        File.WriteAllText(selectedSlotPath, selectedState.SlotData.ToJsonString());
        JsonObject selectedInbound = BuildInbound(selectedSession, selectedState.SlotData, selectedSlotPath);
        Check(selectedInbound["seedStarterGenerals"]!.ToJsonString() == "[6]", "Inbound lost immutable starter selection");
        Check(selectedInbound["sessionOptions"]!["starterGenerals"]!.ToJsonString() == "[6]", "Inbound starter options drifted");
        File.WriteAllText(Path.Combine(AppContext.BaseDirectory, "StarterInbound.json"), selectedInbound.ToJsonString());

        var nativeSession = new JsonObject { ["seedId"] = "seed-a", ["slotName"] = "Tester", ["sessionNonce"] = "reconnect-new" };
        var nativeOutbound = new JsonObject
        {
            ["stateVersion"] = 5, ["seedId"] = "seed-b", ["slotName"] = "Tester", ["sessionNonce"] = "reconnect-old",
            ["completedChecks"] = new JsonArray("mission.tank.victory"),
        };
        var locationMap = new Dictionary<string, int> { ["mission.tank.victory"] = 270000003 };
        string nativeBefore = nativeSession.ToJsonString();
        try { MergeOutbound(nativeSession, nativeOutbound, locationMap); throw new Exception("Cross-seed native checks accepted"); }
        catch (InvalidOperationException) { }
        Check(nativeSession.ToJsonString() == nativeBefore, "Rejected native identity changed session");
        nativeOutbound.Remove("seedId");
        try { MergeOutbound(nativeSession, nativeOutbound, locationMap); throw new Exception("Legacy native checks accepted without identity"); }
        catch (InvalidOperationException) { }
        nativeOutbound["seedId"] = "seed-a";
        Check(MergeOutbound(nativeSession, nativeOutbound, locationMap), "Same-seed changed nonce rejected");
        Check(!MergeOutbound(nativeSession, nativeOutbound, locationMap), "Native checks replayed twice");

        var barrier = new JsonObject { ["keys"] = new JsonObject { [ReceiptSyncBarrierKey] = null } };
        var empty = State();
        empty.ApplyReceiptSyncBarrier(barrier);
        Check(!empty.ReceivedItemsSynced, "Unrequested barrier accepted");
        empty.EmptyReceiptSyncPending = true;
        empty.ApplyReceiptSyncBarrier(new JsonObject { ["keys"] = new JsonObject { ["unrelated"] = null } });
        Check(!empty.ReceivedItemsSynced, "Unrelated Get reply accepted");
        empty.ApplyReceiptSyncBarrier(barrier);
        Check(empty.ReceivedItemsSynced, "Ordered Sync acknowledgment did not confirm empty history");
        Check(empty.ApplyReceivedItemsPacket(Packet(0, 1)), "First item after empty sync rejected");
        var gapped = State();
        gapped.EmptyReceiptSyncPending = true;
        Check(!gapped.ApplyReceivedItemsPacket(Packet(2, 1)), "Initial gap accepted");
        gapped.ApplyReceiptSyncBarrier(barrier);
        Check(!gapped.ReceivedItemsSynced, "Barrier must not certify a gapped history");

        var state = State();
        var session = new JsonObject();
        Check(state.ApplyReceivedItemsPacket(Packet(0, 1)), "Initial receipt rejected");
        Apply(state, session);
        string beforeGap = session.ToJsonString();
        Check(!state.ApplyReceivedItemsPacket(Packet(2, 2)), "Gap must request Sync");
        Check(!state.ReceivedItemsSynced, "Gap marked synchronized");
        Apply(state, session);
        Check(session.ToJsonString() == beforeGap, "Gapped item escaped to runtime");
        Check(!state.ApplyReceivedItemsPacket(Packet(1, 3)), "Only full history should end resync");
        Check(state.ApplyReceivedItemsPacket(Packet(0, 1, 3, 2, 4)), "Full resync rejected");
        Apply(state, session);
        var received = session["receivedItems"]!.AsArray();
        Check(received.Count == 2 && received[0]!["sequence"]!.GetValue<int>() == 0
            && received[1]!["sequence"]!.GetValue<int>() == 2, "AP indices must survive filtered economy receipts");
        Check(session["sessionOptions"]!["startingCashBonus"]!.GetValue<int>() == 2000, "Cash grant wrong");
        Check(session["sessionOptions"]!["productionMultiplier"]!.GetValue<double>() == 1.25, "Production grant wrong");
        string synchronized = session.ToJsonString();
        var namedItems = Packet(0, 1, 3, 2, 4);
        namedItems["items"] = new JsonArray(new long[] { 1, 3, 2, 4 }.Select(id => (JsonNode)new JsonObject
        {
            ["class"] = "NetworkItem", ["item"] = id, ["location"] = 270000003, ["player"] = 1, ["flags"] = 1,
        }).ToArray());
        Check(state.ApplyReceivedItemsPacket(namedItems), "AP named NetworkItem history rejected");
        Apply(state, session);
        Check(session.ToJsonString() == synchronized, "Named NetworkItems differ from tuple receipts");
        Check(state.ApplyReceivedItemsPacket(Packet(0, 1, 3, 2, 4)), "Replay rejected");
        Apply(state, session);
        Check(session.ToJsonString() == synchronized, "Replay double-granted items");
        Check(!state.ApplyReceivedItemsPacket(Packet(2, 2, 4)), "Overlapping delta must request Sync");
        Apply(state, session);
        Check(session.ToJsonString() == synchronized, "Duplicate delta changed grants");

        state = State();
        Apply(state, session);
        Check(session.ToJsonString() == synchronized, "Reconnect erased persisted grants before history arrived");
        Check(!state.ApplyReceivedItemsPacket(Packet(4, 3)), "Reconnect delta accepted without history");
        Apply(state, session);
        Check(session.ToJsonString() == synchronized, "Reconnect gap changed grants");
        Check(state.ApplyReceivedItemsPacket(Packet(0, 1, 3, 2, 4)), "Reconnect full history rejected");
        Check(state.ApplyReceivedItemsPacket(Packet(4, 3)), "Contiguous delta rejected");
        Apply(state, session);
        Check(session["sessionOptions"]!["startingCashBonus"]!.GetValue<int>() == 4000, "New cash copy not counted once");

        string beforeMalformed = session.ToJsonString();
        var malformed = Packet(0, 1);
        malformed["items"]!.AsArray().Add(new JsonArray(2));
        try
        {
            state.ApplyReceivedItemsPacket(malformed);
            throw new Exception("Malformed receipt accepted");
        }
        catch (InvalidDataException) { }
        Apply(state, session);
        Check(session.ToJsonString() == beforeMalformed, "Malformed history partially replaced grants");

        state.ApplyRoomUpdate(new JsonObject { ["checked_locations"] = new JsonArray(270000003, 270000003) });
        Apply(state, session);
        Check(session["completedChecks"]!.AsArray().Count == 1, "Duplicate completed check");
        Check(session["completedLocations"]!.AsArray().Count == 1, "Duplicate completed location");
        string afterCheck = session.ToJsonString();
        Apply(State(), session);
        Check(session.ToJsonString() == afterCheck, "Reconnect lost completion or identity");
        Console.WriteLine("PASS: actual bridge seed starter binding/serialization/conflict refusal, facility and seven Foundry group receipts, empty-history acknowledgment, gaps, overlap, replay, reconnect, progressive grants, atomic rejection, duplicate checks");
    }
}
