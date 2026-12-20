using System.Net.WebSockets;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    private static async Task<int> RunNetworkConsoleAsync(BridgeArgs args)
    {
        using CancellationTokenSource stop = new();
        if (args.RunSeconds is { } seconds) stop.CancelAfter(TimeSpan.FromSeconds(seconds));
        Task control = WatchBridgeStopFileAsync(args.StopFile, stop);
        ConsoleCancelEventHandler cancel = (_, request) =>
        {
            request.Cancel = true;
            try { stop.Cancel(); }
            catch (ObjectDisposedException) { /* A final key event may race handler removal. */ }
        };
        Console.CancelKeyPress += cancel;
        try { return await RunNetworkBridgeAsync(args, stop.Token); }
        finally
        {
            Console.CancelKeyPress -= cancel;
            stop.Cancel();
            await control;
        }
    }

    private static async Task WatchBridgeStopFileAsync(string? path, CancellationTokenSource stop)
    {
        if (path is null) return;
        try
        {
            while (!stop.IsCancellationRequested)
            {
                if (File.Exists(path)) { stop.Cancel(); return; }
                await Task.Delay(100, stop.Token);
            }
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
    }

    // Test the actual lifetime/status ordering without opening a socket. The
    // production delegate below is still the existing AP network session.
    private static async Task<int> RunBridgeLifetimeAsync(Func<CancellationToken, Task<int>> session,
        Action<string> publish, CancellationToken stop)
    {
        publish("connecting");
        try
        {
            stop.ThrowIfCancellationRequested();
            int result = await session(stop);
            publish("disconnected");
            return result;
        }
        catch (Exception error) when (stop.IsCancellationRequested
            && error is (OperationCanceledException or WebSocketException or ObjectDisposedException))
        {
            publish("disconnected");
            return 0;
        }
        catch
        {
            publish("error");
            throw;
        }
    }

    private static async Task DrainNetworkReceiveAsync(Task<string?> receive)
    {
        try { await receive; }
        catch (Exception error) when (error is OperationCanceledException or WebSocketException or ObjectDisposedException)
        {
            // The owning session has aborted/disposed its socket. Observe that
            // terminal receive before reporting the session stopped.
        }
    }
}
