namespace GeneralsAP.Bridge;

internal static class PrivateProfileTests
{
    internal static void Run()
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
        string directory = Path.Combine(Path.GetTempPath(), "GeneralsAP-private-fixture-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        int checks = 0;
        void Reject(string path)
        {
            try { using var unexpected = PrivateProfileLease.Acquire(path); }
            catch (InvalidDataException error)
            {
                if (error.Message != "Private profile admission rejected") throw;
                checks++; return;
            }
            throw new Exception("Unadmitted or concurrently owned profile accepted");
        }
        try
        {
            Reject("relative-profile");
            Reject(directory);
            string marker = Path.Combine(directory, "PrivateBridgeProfile.v1");
            File.WriteAllText(marker, "invalid"); Reject(directory);
            File.WriteAllText(marker, "generalsap-private-profile-v1\n", new System.Text.UTF8Encoding(false));
            byte[] before = File.ReadAllBytes(marker);
            using (var first = PrivateProfileLease.Acquire(directory))
            {
                Reject(directory);
                try
                {
                    using FileStream other = new(Path.Combine(directory, "Bridge-Owner.lock"),
                        FileMode.Open, FileAccess.ReadWrite, FileShare.ReadWrite);
                    throw new Exception("Exclusive profile lock bypassed");
                }
                catch (IOException) { checks++; }
            }
            using (var recovered = PrivateProfileLease.Acquire(directory)) { checks++; }
            if (!File.ReadAllBytes(marker).SequenceEqual(before)) throw new Exception("Marker changed");
            if (new FileInfo(Path.Combine(directory, "Bridge-Owner.lock")).Length != 0)
                throw new Exception("Owner lock persisted content");
            checks += 2;
            Console.WriteLine($"Private profile checks passed: {checks}; synthetic files only");
        }
        finally
        {
            // Only the exact new fixture directory is ours. No recursive cleanup.
            foreach (string name in new[] { "PrivateBridgeProfile.v1", "Bridge-Owner.lock" })
                File.Delete(Path.Combine(directory, name));
            Directory.Delete(directory, false);
        }
    }
}
