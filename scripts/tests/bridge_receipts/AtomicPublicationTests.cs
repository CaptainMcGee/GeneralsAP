using System.Diagnostics;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void TestAtomicPublication(string output)
    {
        Directory.CreateDirectory(output);
        string target = Path.Combine(output, "native-read.json");
        JsonObject old = new() { ["generation"] = 1 };
        JsonObject next = new() { ["generation"] = 2 };
        AtomicWriteJson(target, old);
        string initial = File.ReadAllText(target);
        DateTime timestamp = File.GetLastWriteTimeUtc(target);
        using (var held = File.Open(target, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
        {
            AtomicWriteJson(target, old);
            if (File.GetLastWriteTimeUtc(target) != timestamp)
                throw new Exception("Unchanged payload was needlessly replaced");
        }

        var reader = File.Open(target, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        Task release = Task.Run(() => { Thread.Sleep(150); reader.Dispose(); });
        AtomicWriteJson(target, next);
        release.GetAwaiter().GetResult();
        if (JsonNode.Parse(File.ReadAllText(target))!["generation"]!.GetValue<int>() != 2)
            throw new Exception("Transient native reader prevented eventual publication");

        Stopwatch waited = Stopwatch.StartNew();
        using (var held = File.Open(target, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
        {
            try { AtomicWriteJson(target, old); throw new Exception("Expected bounded sharing failure"); }
            catch (IOException error)
            {
                if (!error.Message.Contains(target) || error.InnerException is not IOException inner
                    || (inner.HResult & 0xffff) != 32)
                    throw new Exception("Publication failure lost file/conflict diagnosis", error);
            }
            if (waited.Elapsed.TotalSeconds > 2.0)
                throw new Exception("Sharing retry exceeded its finite budget");
            if (JsonNode.Parse(File.ReadAllText(target))!["generation"]!.GetValue<int>() != 2)
                throw new Exception("Failed publication changed the last valid target");
        }

        File.SetAttributes(target, FileAttributes.ReadOnly);
        waited.Restart();
        try
        {
            try { AtomicWriteJson(target, old); throw new Exception("Expected read-only failure"); }
            catch (IOException error) when (error.InnerException is UnauthorizedAccessException)
            {
                if (waited.Elapsed.TotalMilliseconds > 500)
                    throw new Exception("Real access denial was retried", error);
            }
        }
        finally { File.SetAttributes(target, FileAttributes.Normal); }
        if (JsonNode.Parse(File.ReadAllText(target))!["generation"]!.GetValue<int>() != 2)
            throw new Exception("Real denial changed the target");
        foreach (string temp in Directory.GetFiles(output, "native-read.json.tmp.*"))
            _ = JsonNode.Parse(File.ReadAllText(temp)) ?? throw new Exception("Incomplete recovery payload");
        Console.WriteLine("Atomic JSON publication: unchanged bytes untouched; native-style short reader recovered; persistent sharing bounded; real denial not retried; previous valid JSON and complete recovery payload preserved.");
    }
}
