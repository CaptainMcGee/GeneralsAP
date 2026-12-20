using System.Buffers.Binary;
using System.IO.MemoryMappedFiles;
using System.Text;
using System.Text.Json.Nodes;
using Microsoft.Win32.SafeHandles;

namespace GeneralsAP.Bridge;

internal static class PrivateChannelTests
{
    internal static void Run()
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
        const string instance = "0123456789abcdef0123456789abcdef";
        string directory = Path.Combine(Path.GetTempPath(), "GeneralsAP-channel-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        string marker = Path.Combine(directory, "PrivateBridgeProfile.v1");
        using var accepted = new EventWaitHandle(false, EventResetMode.ManualReset);
        using var mapping = MemoryMappedFile.CreateNew(null, 16388);
        JsonObject data = new()
        {
            ["schemaVersion"] = 1, ["kind"] = "generalsap_private_connection", ["instanceId"] = instance,
            ["endpoint"] = "ws://127.0.0.1:1/", ["slotName"] = "Synthetic", ["password"] = "synthetic-only",
            ["profileDirectory"] = directory, ["seedId"] = "", ["sessionNonce"] = "", ["sourceHash"] = "", ["combatProfileHash"] = "",
        };
        byte[] json = Encoding.UTF8.GetBytes(data.ToJsonString());
        byte[] frame = new byte[16388]; BinaryPrimitives.WriteUInt32LittleEndian(frame, (uint)json.Length);
        json.CopyTo(frame, 4);
        using (var view = mapping.CreateViewAccessor()) view.WriteArray(0, frame, 0, frame.Length);
        SafeFileHandle Input() => new(mapping.SafeMemoryMappedFileHandle.DangerousGetHandle(), false);
        SafeWaitHandle Ack() => new(accepted.SafeWaitHandle.DangerousGetHandle(), false);
        int checks = 0;
        try
        {
            try
            {
                using var invalid = PrivateConnectionChannel.Admit(Input(), Ack(), instance, directory, default);
                throw new Exception("Unmarked profile accepted");
            }
            catch (InvalidDataException) { checks++; }
            if (accepted.WaitOne(0)) throw new Exception("Rejected profile acknowledged");
            checks++;
            File.WriteAllText(marker, "generalsap-private-profile-v1\n", new UTF8Encoding(false));
            using (var admitted = PrivateConnectionChannel.Admit(Input(), Ack(), instance, directory, default))
            {
                if (!accepted.WaitOne(0) || admitted.Frame.Password != "synthetic-only") throw new Exception("Admission lost");
                checks++;
                try { using var duplicate = PrivateProfileLease.Acquire(directory); throw new Exception("Lease lost"); }
                catch (InvalidDataException) { checks++; }
            }
            accepted.Reset();
            using var canceled = new CancellationTokenSource(); canceled.Cancel();
            try { using var invalid = PrivateConnectionChannel.Admit(Input(), Ack(), instance, directory, canceled.Token); }
            catch (OperationCanceledException) { checks++; }
            if (accepted.WaitOne(0)) throw new Exception("Canceled attempt acknowledged");
            using var stop = new EventWaitHandle(true, EventResetMode.ManualReset);
            bool invoked = false;
            try
            {
                PrivateConnectionChannel.RunWithStopAsync(new SafeWaitHandle(stop.SafeWaitHandle.DangerousGetHandle(), false),
                    _ => { invoked = true; return Task.FromResult(0); }, default).GetAwaiter().GetResult();
            }
            catch (OperationCanceledException) { checks++; }
            if (invoked) throw new Exception("Stopped attempt invoked work");
            checks++;
            Console.WriteLine($"Private mapping/admission checks passed: {checks}; no socket or process launched");
        }
        finally
        {
            System.Security.Cryptography.CryptographicOperations.ZeroMemory(frame);
            System.Security.Cryptography.CryptographicOperations.ZeroMemory(json);
            File.Delete(marker); File.Delete(Path.Combine(directory, "Bridge-Owner.lock"));
            Directory.Delete(directory, false);
        }
    }
}
