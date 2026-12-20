using System.Diagnostics;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;
internal static partial class Program
{
    internal static async Task TestControlledStopContracts(string output)
    {
        Directory.CreateDirectory(output);
        int count=0;
        void Check(bool value, string why) { count++; if (!value) throw new Exception(why); }
        foreach (string bad in new[] { "0", "-1", "NaN", "Infinity", "3601", "invalid" })
        {
            try { BridgeArgs.Parse(["--connect","localhost:1","--run-seconds",bad]); throw new Exception("Bad limit accepted"); }
            catch (ArgumentException) { count++; }
        }
        foreach (string[] bad in new[] { new[]{"--stop-file","stop"}, new[]{"--run-seconds","1"} })
        {
            try { BridgeArgs.Parse(bad); throw new Exception("File mode accepted network control"); }
            catch (ArgumentException) { count++; }
        }
        string stop=Path.Combine(output,"stop.request");
        File.WriteAllText(stop,"Already stopped; never connect");
        string session=Path.Combine(output,"BridgeSession.json");
        const string pending="{\"syntheticOnly\":true,\"pending\":[\"retain\"]}";
        File.WriteAllText(session,pending);
        var args=BridgeArgs.Parse(["--connect","ws://127.0.0.1:1","--slot-name","SyntheticOnly",
            "--archipelago-dir",output,"--stop-file",stop,"--run-seconds","1"]);
        Check(await RunNetworkConsoleAsync(args)==0,"Preexisting stop must avoid a socket and exit cleanly");
        Check(File.ReadAllText(session)==pending,"Stopping preserves pending progress");
        Check(!File.Exists(Path.Combine(output,"BridgeClientId.txt")),"No authentication side effects");
        Check(GetString(LoadObject(Path.Combine(output,"Bridge-Status.json"),"status"),"state","")=="disconnected",
            "Controlled exit reports disconnected");
        string later=Path.Combine(output,"later.stop");
        using var cancel=new CancellationTokenSource(TimeSpan.FromSeconds(2));
        Task watch=WatchBridgeStopFileAsync(later,cancel);
        Check(!cancel.IsCancellationRequested,"Watcher must not stop before the file exists");
        File.WriteAllText(later,"Requested");
        await watch.WaitAsync(TimeSpan.FromSeconds(1));
        Check(cancel.IsCancellationRequested,"Stop request reaches cancellation");
        Console.WriteLine($"PASS {count} controlled network lifetime contracts; no server or game launched.");
    }
}
