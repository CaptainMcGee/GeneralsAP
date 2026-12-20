namespace GeneralsAP.Bridge;
internal static partial class Program
{
    internal static void TestPrivateCliGuard(string output)
    {
        Directory.CreateDirectory(output);
        string progress = Path.Combine(output, "BridgeSession.json");
        File.WriteAllText(progress, "SYNTHETIC-PRESERVE");
        int checks = 0;
        foreach (string marker in new[] { "PrivateBridgeProfile.v1", "Bridge-Launch.json", "Bridge-Owner.lock" })
        {
            string file = Path.Combine(output, marker); File.WriteAllText(file, "synthetic marker");
            var before = Directory.GetFiles(output).ToDictionary(path => Path.GetFileName(path)!, File.ReadAllBytes);
            BridgeArgs args = BridgeArgs.Parse(["--archipelago-dir", output, "--connect", "127.0.0.1:1", "--slot-name", "Synthetic"]);
            try { RunCycle(args); throw new Exception("CLI cycle entered private profile"); }
            catch (InvalidDataException) { checks++; }
            using var canceled = new CancellationTokenSource(); canceled.Cancel();
            try { RunNetworkBridgeAsync(args, canceled.Token).GetAwaiter().GetResult(); throw new Exception("CLI network entered private profile"); }
            catch (InvalidDataException) { checks++; }
            if (Main(["--archipelago-dir", output, "--once"]) != 1) throw new Exception("CLI Main admitted private profile");
            checks++;
            var after = Directory.GetFiles(output).ToDictionary(path => Path.GetFileName(path)!, File.ReadAllBytes);
            if (!before.Keys.Order().SequenceEqual(after.Keys.Order()) || before.Any(p => !p.Value.SequenceEqual(after[p.Key])))
                throw new Exception("Refused CLI changed private files");
            checks++; File.Delete(file);
        }
        File.WriteAllText(Path.Combine(output, "PrivateBridgeProfile.v1"), "synthetic marker");
        string outside = Path.Combine(output, "unmarked-cli");
        BridgeArgs redirected = BridgeArgs.Parse(["--archipelago-dir", outside, "--session", progress, "--reset-session"]);
        byte[] original = File.ReadAllBytes(progress);
        try { RunCycle(redirected); throw new Exception("Redirected CLI session bypassed private ownership"); }
        catch (InvalidDataException) { checks++; }
        if (!File.ReadAllBytes(progress).SequenceEqual(original) || Directory.Exists(outside))
            throw new Exception("Redirected refusal changed files");
        checks++;
        Console.WriteLine($"Actual CLI private-profile guards passed: {checks}; pre-canceled transport, unchanged synthetic files");
    }
}
