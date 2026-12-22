using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace GeneralsAP.Bridge;

// Does not provision profiles, migrate sessions or write secrets. Admission
// requires an explicitly provisioned isolated profile, never a retail fallback.
internal sealed class PrivateProfileLease : IDisposable
{
    private readonly List<IDisposable> owned = [];
    private PrivateProfileLease() { }
    public void Dispose()
    {
        for (int i = owned.Count - 1; i >= 0; i--) owned[i].Dispose();
        owned.Clear();
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFileW(string path, uint access, uint share,
        IntPtr security, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandleW(SafeFileHandle file, StringBuilder path,
        uint length, uint flags);
    [StructLayout(LayoutKind.Sequential)]
    private struct AttributeTag { public uint Attributes; public uint ReparseTag; }
    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandleEx(SafeFileHandle file, int kind,
        out AttributeTag info, uint size);

    private FileStream OpenPlainFile(string path, bool writer)
    {
        SafeFileHandle handle = CreateFileW(path, writer ? 0xC0000000u : 0x80000000u,
            writer ? 0u : 1u, IntPtr.Zero, writer ? 4u : 3u, 0x00200000, IntPtr.Zero);
        owned.Add(handle);
        if (handle.IsInvalid || !GetFileInformationByHandleEx(handle, 9, out AttributeTag info, 8)
            || (info.Attributes & 0x400) != 0) throw Rejected();
        return new FileStream(handle, writer ? FileAccess.ReadWrite : FileAccess.Read);
    }

    internal static PrivateProfileLease Acquire(string path)
    {
        PrivateProfileLease lease = new();
        try
        {
            if (!OperatingSystem.IsWindows() || !Path.IsPathFullyQualified(path)) throw Rejected();
            string canonical = Path.TrimEndingDirectorySeparator(Path.GetFullPath(path));
            if (canonical.Length < 3 || canonical[1] != ':' || canonical[2] != '\\') throw Rejected();
            // Hold every directory against rename/deletion. Reject junctions and
            // symlinks rather than comparing an aliased path string alone.
            for (DirectoryInfo? node = new(canonical); node != null; node = node.Parent)
            {
                SafeFileHandle handle = CreateFileW(node.FullName, 0, 3 /* read/write, no delete */,
                    IntPtr.Zero, 3 /* OPEN_EXISTING */, 0x02200000 /* backup + open reparse */, IntPtr.Zero);
                lease.owned.Add(handle);
                if (handle.IsInvalid || (node.Attributes & FileAttributes.ReparsePoint) != 0) throw Rejected();
                StringBuilder final = new(32768);
                uint size = GetFinalPathNameByHandleW(handle, final, (uint)final.Capacity, 0);
                string resolved = final.ToString();
                if (resolved.StartsWith("\\\\?\\", StringComparison.Ordinal)) resolved = resolved[4..];
                if (size == 0 || size >= final.Capacity || !string.Equals(
                    Path.TrimEndingDirectorySeparator(resolved), Path.TrimEndingDirectorySeparator(node.FullName),
                    StringComparison.OrdinalIgnoreCase)) throw Rejected();
            }
            string markerPath = Path.Combine(canonical, "PrivateBridgeProfile.v1");
            FileStream marker = lease.OpenPlainFile(markerPath, false);
            lease.owned.Add(marker);
            const string expectedMarker = "generalsap-private-profile-v1\n";
            if (marker.Length != expectedMarker.Length) throw Rejected();
            byte[] markerBytes = new byte[expectedMarker.Length]; marker.ReadExactly(markerBytes);
            if (Encoding.ASCII.GetString(markerBytes) != expectedMarker) throw Rejected();
            // Cooperative current-version writers only. Historical binaries do
            // not honor this lock and must never be directed at this profile.
            string lockPath = Path.Combine(canonical, "Bridge-Owner.lock");
            FileStream writer = lease.OpenPlainFile(lockPath, true);
            lease.owned.Add(writer);
            return lease;
        }
        catch
        {
            lease.Dispose();
            throw Rejected();
        }
    }

    private static InvalidDataException Rejected() => new("Private profile admission rejected");
}
