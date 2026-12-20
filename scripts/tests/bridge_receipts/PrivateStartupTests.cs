using System.Buffers.Binary;
using System.Text;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static async Task<int> TestPrivateInertSession(BridgeArgs args, CancellationToken stop)
    {
        if (args.Password != "SYNTHETIC-ONLY") throw new Exception("Synthetic handoff mismatch");
        PublishBridgeStatus(args, null, "connecting", false);
        await Task.Delay(Timeout.Infinite, stop);
        return 0;
    }
    internal static void TestPrivateStartup(string fixture, string output)
    {
        Directory.CreateDirectory(output);
        JsonObject slot = LoadObject(fixture, "synthetic slot");
        const string instance = "0123456789abcdef0123456789abcdef";
        JsonObject config = new()
        {
            ["schemaVersion"] = 1, ["kind"] = "generalsap_private_connection", ["instanceId"] = instance,
            ["endpoint"] = "ws://127.0.0.1:1/", ["slotName"] = slot["slotName"]!.DeepClone(),
            ["password"] = "SYNTHETIC-ONLY", ["profileDirectory"] = Path.GetFullPath(output),
            ["seedId"] = slot["seedId"]!.DeepClone(), ["sessionNonce"] = slot["sessionNonce"]!.DeepClone(),
            ["sourceHash"] = slot["sourceHash"]!.DeepClone(), ["combatProfileHash"] = slot["combatProfileHash"]!.DeepClone(),
        };
        byte[] json = Encoding.UTF8.GetBytes(config.ToJsonString());
        byte[] bytes = new byte[json.Length + 4]; BinaryPrimitives.WriteUInt32LittleEndian(bytes, (uint)json.Length);
        json.CopyTo(bytes, 4);
        using var frame = PrivateConnectionFrame.Parse(bytes, instance, Path.GetFullPath(output));
        BridgeArgs args = BridgeArgs.FromPrivate(frame);
        int checks = 0;
        ValidatePrivateSeed(args, slot); checks++;
        foreach (string key in new[] { "seedId", "slotName", "sessionNonce", "sourceHash", "combatProfileHash" })
        {
            JsonObject wrong = (JsonObject)slot.DeepClone(); wrong[key] = "wrong";
            try { ValidatePrivateSeed(args, wrong); throw new Exception("Wrong private seed accepted"); }
            catch (InvalidDataException) { checks++; }
        }
        string slotPath = Path.Combine(output, SlotDataFileName);
        File.WriteAllText(slotPath, slot.ToJsonString());
        ValidatePrivateExistingState(args); checks++;
        JsonObject saved = new()
        { ["seedId"] = slot["seedId"]!.DeepClone(), ["slotName"] = slot["slotName"]!.DeepClone(), ["sessionNonce"] = "wrong" };
        File.WriteAllText(GetSessionPath(args), saved.ToJsonString());
        byte[] before = File.ReadAllBytes(GetSessionPath(args));
        try { ValidatePrivateExistingState(args); throw new Exception("Wrong saved session accepted"); }
        catch (InvalidDataException) { checks++; }
        if (!before.SequenceEqual(File.ReadAllBytes(GetSessionPath(args)))) throw new Exception("Rejected state mutated");
        checks++;
        File.Delete(GetSessionPath(args));
        File.WriteAllText(Path.Combine(output, "PrivateBridgeProfile.v1"), "generalsap-private-profile-v1\n", new UTF8Encoding(false));
        using var admission = new PrivateConnectionChannel.Admission(frame, PrivateProfileLease.Acquire(output));
        BridgeArgs? observed = null;
        int value = RunPrivateAdmittedAsync(admission, default, (owned, token) =>
        {
            observed = owned;
            if (owned.Password != "SYNTHETIC-ONLY" || owned.ResetSession || !owned.IsNetworkMode)
                throw new Exception("Private startup changed configuration");
            PublishBridgeStatus(owned, null, "connecting", false);
            return Task.FromResult(17);
        }).GetAwaiter().GetResult();
        if (value != 17 || observed?.Password != null) throw new Exception("Credential lifetime/result incorrect");
        checks++;
        JsonObject status = LoadObject(Path.Combine(output, "Bridge-Status.json"), "synthetic status");
        if (GetInt(status, "schemaVersion", 0) != 2 || GetString(status, "bridgeInstanceId", "") != instance
            || status.ToJsonString().Contains("SYNTHETIC-ONLY")) throw new Exception("Private status binding leaked or lost");
        checks++;
        Console.WriteLine($"Private startup/seed/status checks passed: {checks}; injected session, no socket");
    }
}
