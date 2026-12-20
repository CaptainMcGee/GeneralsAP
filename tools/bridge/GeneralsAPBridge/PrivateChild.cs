using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandleW(SafeFileHandle file, StringBuilder path, uint length, uint flags);

    internal static async Task<int> RunPrivateChildAsync(string[] options,
        Func<BridgeArgs, CancellationToken, Task<int>> session)
    {
        // No fallback into legacy argument parsing or network startup on error.
        // This dedicated entry emits fixed codes, never exception/input text.
        try
        {
            if (!OperatingSystem.IsWindows() || options.Length != 10
                || options[0] != "--private-mapping" || options[2] != "--private-stop"
                || options[4] != "--private-accepted" || options[6] != "--private-profile"
                || options[8] != "--private-instance" || !Guid.TryParseExact(options[9], "N", out _)) return 2;
            long HandleAt(int index)
            {
                if (!long.TryParse(options[index], NumberStyles.None, CultureInfo.InvariantCulture, out long value)
                    || value <= 0 || (IntPtr.Size == 4 && value > uint.MaxValue))
                    throw new InvalidDataException("Private handle rejected");
                return value;
            }
            long[] handles = [HandleAt(1), HandleAt(3), HandleAt(5), HandleAt(7)];
            if (handles.Distinct().Count() != handles.Length) return 2;
            using SafeFileHandle mapping = new(new IntPtr(handles[0]), true);
            using SafeWaitHandle stop = new(new IntPtr(handles[1]), true);
            using SafeWaitHandle accepted = new(new IntPtr(handles[2]), true);
            using SafeFileHandle directory = new(new IntPtr(handles[3]), true);
            StringBuilder resolved = new(32768);
            uint size = GetFinalPathNameByHandleW(directory, resolved, (uint)resolved.Capacity, 0);
            if (size == 0 || size >= resolved.Capacity) return 2;
            string profile = resolved.ToString();
            if (profile.StartsWith("\\\\?\\", StringComparison.Ordinal)) profile = profile[4..];
            return await PrivateConnectionChannel.RunWithStopAsync(stop, async token =>
            {
                using var admission = PrivateConnectionChannel.Admit(mapping, accepted, options[9], profile, token);
                return await RunPrivateAdmittedAsync(admission, token, session);
            }, default);
        }
        catch (OperationCanceledException) { return 0; }
        catch { return 2; }
    }
}
