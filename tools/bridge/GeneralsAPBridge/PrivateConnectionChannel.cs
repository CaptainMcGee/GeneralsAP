using System.Buffers.Binary;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace GeneralsAP.Bridge;

// Dormant: no production Main dispatch until ownership/admission qualification.
internal static class PrivateConnectionChannel
{
    internal sealed class Admission : IDisposable
    {
        internal PrivateConnectionFrame Frame { get; }
        private readonly PrivateProfileLease lease;
        internal Admission(PrivateConnectionFrame frame, PrivateProfileLease profile)
        { Frame = frame; lease = profile; }
        public void Dispose() { Frame.Dispose(); lease.Dispose(); }
    }

    // Acknowledgment is intentionally after parsing AND exclusive profile
    // admission. It says nothing about a server, receipts or accepted seed data.
    internal static Admission Admit(SafeFileHandle mapping, SafeWaitHandle accepted,
        string instance, string profile, CancellationToken stop)
    {
        using EventWaitHandle acknowledgment = new(false, EventResetMode.ManualReset);
        acknowledgment.SafeWaitHandle = accepted;
        PrivateConnectionFrame frame = Read(mapping, instance, profile, stop);
        PrivateProfileLease? lease = null;
        try
        {
            lease = PrivateProfileLease.Acquire(frame.ProfileDirectory);
            stop.ThrowIfCancellationRequested();
            if (!acknowledgment.Set()) throw new InvalidDataException("Private admission acknowledgment failed");
            return new Admission(frame, lease);
        }
        catch { frame.Dispose(); lease?.Dispose(); throw; }
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr MapViewOfFile(SafeFileHandle mapping, uint access,
        uint high, uint low, UIntPtr bytes);
    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool UnmapViewOfFile(IntPtr address);

    internal static PrivateConnectionFrame Read(SafeFileHandle mapping, string instance,
        string profile, CancellationToken stop)
    {
        if (!OperatingSystem.IsWindows() || mapping.IsInvalid || mapping.IsClosed)
            throw new InvalidDataException("Private connection channel rejected");
        byte[] bytes = new byte[PrivateConnectionFrame.MaximumPayloadBytes + 4];
        IntPtr view = IntPtr.Zero;
        try
        {
            stop.ThrowIfCancellationRequested();
            view = MapViewOfFile(mapping, 4 /* FILE_MAP_READ */, 0, 0, (UIntPtr)bytes.Length);
            if (view == IntPtr.Zero) throw new InvalidDataException("Private connection channel rejected");
            Marshal.Copy(view, bytes, 0, bytes.Length);
            uint length = BinaryPrimitives.ReadUInt32LittleEndian(bytes);
            if (length > PrivateConnectionFrame.MaximumPayloadBytes)
                throw new InvalidDataException("Private connection channel rejected");
            int end = (int)length + 4;
            for (int i = end; i < bytes.Length; i++)
                if (bytes[i] != 0) throw new InvalidDataException("Private connection channel rejected");
            stop.ThrowIfCancellationRequested();
            return PrivateConnectionFrame.Parse(bytes.AsSpan(0, end), instance, profile);
        }
        finally
        {
            if (view != IntPtr.Zero) UnmapViewOfFile(view);
            mapping.Dispose();
            System.Security.Cryptography.CryptographicOperations.ZeroMemory(bytes);
        }
    }

    internal static async Task<int> RunWithStopAsync(SafeWaitHandle stopHandle,
        Func<CancellationToken, Task<int>> attempt, CancellationToken shutdown)
    {
        if (!OperatingSystem.IsWindows() || stopHandle.IsInvalid || stopHandle.IsClosed)
            throw new InvalidDataException("Private stop channel rejected");
        using EventWaitHandle signal = new(false, EventResetMode.ManualReset);
        signal.SafeWaitHandle = stopHandle;
        using CancellationTokenSource stop = CancellationTokenSource.CreateLinkedTokenSource(shutdown);
        RegisteredWaitHandle registration = ThreadPool.RegisterWaitForSingleObject(signal,
            (_, _) => { try { stop.Cancel(); } catch (ObjectDisposedException) { } },
            null, Timeout.Infinite, true);
        try
        {
            if (signal.WaitOne(0)) stop.Cancel();
            stop.Token.ThrowIfCancellationRequested();
            return await attempt(stop.Token);
        }
        finally { registration.Unregister(null); }
    }
}
