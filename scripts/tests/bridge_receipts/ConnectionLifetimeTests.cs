using System.Net.WebSockets;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static async Task TestConnectionLifetimeContracts(string output)
    {
        int assertions = 0;
        void Check(bool value, string why) { ++assertions; if (!value) throw new Exception(why); }
        var phases = new List<string>();
        using (CancellationTokenSource stopped = new())
        {
            stopped.Cancel();
            bool sessionCalled = false;
            int result = await RunBridgeLifetimeAsync(_ => { sessionCalled = true; return Task.FromResult(99); },
                phases.Add, stopped.Token);
            Check(result == 0 && !sessionCalled, "Already stopped cannot start transport");
            Check(phases.SequenceEqual(new[] { "connecting", "disconnected" }), "Pre-stop is not a connection error");
        }
        phases.Clear();
        using (CancellationTokenSource stopped = new())
        {
            var started = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            bool released = false, abortObserved = false;
            async Task<int> Session(CancellationToken token)
            {
                using var lease = token.Register(() => abortObserved = true);
                try { started.SetResult(); await Task.Delay(Timeout.InfiniteTimeSpan, token); return 1; }
                finally { released = true; }
            }
            Task<int> lifetime = RunBridgeLifetimeAsync(Session, phase =>
            {
                if (phase == "disconnected") Check(released, "Do not publish stopped before owned session settles");
                phases.Add(phase);
            }, stopped.Token);
            await started.Task.WaitAsync(TimeSpan.FromSeconds(2));
            Check(!lifetime.IsCompleted, "Active session remains active until stop");
            stopped.Cancel();
            Check(await lifetime.WaitAsync(TimeSpan.FromSeconds(2)) == 0, "Stop interrupts pending work");
            Check(abortObserved && released, "Cancellation reaches owned session and cleanup");
            Check(phases.SequenceEqual(new[] { "connecting", "disconnected" }), "Stopped is not falsely online or reconnecting");
        }
        phases.Clear();
        int calls = 0;
        try
        {
            await RunBridgeLifetimeAsync(_ => { ++calls; throw new InvalidDataException("synthetic failure"); },
                phases.Add, CancellationToken.None);
            throw new Exception("Expected unchanged failure");
        }
        catch (InvalidDataException) { Check(true, "Real error propagates"); }
        Check(calls == 1 && phases.SequenceEqual(new[] { "connecting", "error" }), "No hidden retry or false successful stop");
        foreach (Exception failure in new Exception[] { new OperationCanceledException(), new WebSocketException(), new ObjectDisposedException("synthetic") })
        {
            phases.Clear();
            try
            {
                await RunBridgeLifetimeAsync(_ => throw failure, phases.Add, CancellationToken.None);
                throw new Exception("Expected unrequested transport error");
            }
            catch (Exception observed) when (ReferenceEquals(observed, failure))
            { Check(phases.Last() == "error", "Unrequested transport failure is not a successful stop"); }
        }
        foreach (Exception failure in new Exception[] { new OperationCanceledException(), new WebSocketException(), new ObjectDisposedException("synthetic") })
        {
            using CancellationTokenSource stopped = new();
            phases.Clear();
            int result = await RunBridgeLifetimeAsync(_ => { stopped.Cancel(); throw failure; }, phases.Add, stopped.Token);
            Check(result == 0 && phases.Last() == "disconnected", "Expected stop-induced transport error");
        }
        foreach (Exception failure in new Exception[] { new IOException("synthetic persistence failure"), new InvalidDataException("synthetic malformed state") })
        {
            using CancellationTokenSource stopped = new();
            phases.Clear();
            try
            {
                await RunBridgeLifetimeAsync(_ => { stopped.Cancel(); throw failure; }, phases.Add, stopped.Token);
                throw new Exception("Expected persistence/state error");
            }
            catch (Exception observed) when (ReferenceEquals(observed, failure))
            { Check(phases.Last() == "error", "Stop must not conceal persistence/state failure"); }
        }
        phases.Clear();
        Check(await RunBridgeLifetimeAsync(_ => Task.FromResult(7), phases.Add, CancellationToken.None) == 7,
            "Ordinary result remains unchanged");
        Check(phases.SequenceEqual(new[] { "connecting", "disconnected" }), "Ordinary once completion is disconnected");

        var pending = new TaskCompletionSource<string?>(TaskCreationOptions.RunContinuationsAsynchronously);
        Task drain = DrainNetworkReceiveAsync(pending.Task);
        Check(!drain.IsCompleted, "Receive drain actually waits");
        pending.SetException(new WebSocketException());
        await drain.WaitAsync(TimeSpan.FromSeconds(2));
        Check(drain.IsCompletedSuccessfully, "Expected aborted receive observed");
        try
        {
            await DrainNetworkReceiveAsync(Task.FromException<string?>(new IOException("synthetic")));
            throw new Exception("Unexpected error concealed");
        }
        catch (IOException) { Check(true, "Unexpected receive failure remains visible"); }

        // Exercise the real wrapper with an already canceled token. The lifetime
        // precheck prevents socket creation/ConnectAsync: no real traffic occurs.
        Directory.CreateDirectory(output);
        string session = Path.Combine(output, "LocalBridgeSession.json");
        string outbound = Path.Combine(output, "Bridge-Outbound.json");
        const string saved = "{\"syntheticOnly\":true,\"pendingChecks\":[\"keep\"]}";
        File.WriteAllText(session, saved); File.WriteAllText(outbound, saved);
        var args = BridgeArgs.Parse(["--connect", "ws://127.0.0.1:1", "--slot-name", "SyntheticOnly",
            "--archipelago-dir", output, "--reset-session", "--once"]);
        using CancellationTokenSource beforeConnect = new();
        beforeConnect.Cancel();
        Check(await RunNetworkBridgeAsync(args, beforeConnect.Token) == 0, "Real wrapper cancels before transport");
        Check(File.ReadAllText(session) == saved && File.ReadAllText(outbound) == saved, "Pending progress is not reset on stop");
        var status = LoadObject(Path.Combine(output, "Bridge-Status.json"), "status");
        Check(GetString(status, "state", "") == "disconnected", "Terminal status is truthful");
        Check(!File.Exists(Path.Combine(output, "BridgeClientId.txt")), "No authentication/UUID side effects");
        Console.WriteLine($"PASS {assertions} network-free bridge lifetime assertions");
    }
}
