using System.Runtime.InteropServices;
using System.Text.Json;
using Microsoft.Win32;

namespace GeneralsAP.Bridge;

internal static class PlayerCloneSetup
{
    internal const string MainMenu = "Window/Menus/MainMenu.wnd";
    private const int AssetLimit = 16 * 1024 * 1024;
    private static readonly string[] Pages =
        ["ArchipelagoHub.wnd", "APConnect.wnd", "APMissionIntel.wnd", "APCheckTracker.wnd"];

    public static void Prepare(string input)
    {
        if (!Path.IsPathFullyQualified(input) || input.StartsWith(@"\\", StringComparison.Ordinal))
            throw new ArgumentException("Use the absolute path to a local Zero Hour clone.");
        string root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(input));
        if (root.StartsWith(@"\\", StringComparison.Ordinal) || Path.GetPathRoot(root) == root || !Directory.Exists(root))
            throw new ArgumentException("The existing clone must be below the drive root.");
        EnsurePlainPath(root);
        WarnIfUnderProgramFiles(root);
        foreach (string page in Pages)
        {
            string pagePath = Path.Combine(root, "Window", "Menus", page);
            if (!EnsurePlainPath(pagePath) || !File.Exists(pagePath))
                throw new FileNotFoundException(
                    $"Required clone file is missing: {pagePath}. Copy the contents of payload\\Game\\ into your Zero Hour clone folder first.");
            ReadFile(pagePath);
        }
        string data = Path.Combine(root, "Data", "Archipelago");
        string fixture = Path.Combine(data, "APShellReviewFixture.json");
        if (EnsurePlainPath(fixture))
            throw new IOException("The clone contains the maintainer's AP shell review fixture.");
        if (EnsurePlainPath(Path.Combine(root, "Data", "Generals.str")))
            throw new IOException("Existing Data/Generals.str takes priority over the locale CSF files and was preserved.");

        string setup = Path.Combine(data, "Setup");
        using JsonDocument recipe = JsonDocument.Parse(ReadFile(Path.Combine(setup, "main_menu_patch_recipe.json")));
        using JsonDocument strings = JsonDocument.Parse(ReadFile(Path.Combine(setup, "ap_shell_strings.json")));
        string stockWindow = Path.Combine(root, "WindowZH.big");
        if (!EnsurePlainPath(stockWindow) || !File.Exists(stockWindow))
        {
            bool hasBaseGenerals = EnsurePlainPath(Path.Combine(root, "Window.big")) && File.Exists(Path.Combine(root, "Window.big"));
            string detail = hasBaseGenerals
                ? "This folder appears to contain base Generals (Window.big) rather than Zero Hour (WindowZH.big)."
                : "WindowZH.big was not found in this folder.";
            throw new FileNotFoundException(
                $"{detail} Copy a complete retail Command & Conquer: Generals - Zero Hour (1.04-compatible) installation into '{root}' first.");
        }
        Dictionary<string, CloneBigMember> windows = CloneBigMember.Index(stockWindow);
        if (!windows.TryGetValue(MainMenu, out CloneBigMember? menu))
            throw new InvalidDataException("WindowZH.big does not contain Window/Menus/MainMenu.wnd.");
        byte[] stockMenu = menu.Read();
        Dictionary<string, byte[]> outputs = new(StringComparer.OrdinalIgnoreCase)
        {
            [Path.Combine(root, MainMenu.Replace('/', Path.DirectorySeparatorChar))] =
                PlayerCloneMenu.Compose(stockMenu, recipe.RootElement),
        };

        // The native archive tree uses a case-insensitive filename set and
        // appends duplicate assets in that order. EnglishZH.big, for example,
        // takes priority over the alternate table in W3DEnglishZH.big.
        Dictionary<string, CloneBigMember> stockStrings = new(StringComparer.OrdinalIgnoreCase);
        EnumerationOptions listOptions = new()
        {
            RecurseSubdirectories = true, AttributesToSkip = 0,
            IgnoreInaccessible = false, MaxRecursionDepth = 32,
        };
        foreach (string archive in Directory.EnumerateFiles(root, "*.big", listOptions).Order(StringComparer.OrdinalIgnoreCase))
        {
            EnsurePlainPath(archive);
            string relative = Path.GetRelativePath(root, archive).Replace('\\', '/');
            if (relative.Equals("Data/INI/INIZH.big", StringComparison.OrdinalIgnoreCase))
                continue; // Matches Zero Hour's duplicate-INI exception.
            var members = string.Equals(archive, stockWindow, StringComparison.OrdinalIgnoreCase)
                ? windows : CloneBigMember.Index(archive);
            if (members.ContainsKey("Data/Generals.str"))
                throw new IOException($"Archived Data/Generals.str in {relative} takes priority over the locale CSF files.");
            if (StringComparer.OrdinalIgnoreCase.Compare(archive, stockWindow) < 0
                && members.TryGetValue(MainMenu, out CloneBigMember? earlier)
                && !earlier.Read().AsSpan().SequenceEqual(stockMenu))
                throw new IOException($"An earlier archive overrides the stock MainMenu: {relative}");
            foreach ((string name, CloneBigMember entry) in members)
            {
                string[] parts = name.Split('/');
                if (parts.Length != 3 || !parts[0].Equals("Data", StringComparison.OrdinalIgnoreCase)
                    || !parts[2].Equals("Generals.csf", StringComparison.OrdinalIgnoreCase))
                    continue;
                string locale = parts[1];
                if (locale.Length is < 1 or > 32 || !char.IsAsciiLetter(locale[0])
                    || locale.Any(c => !char.IsAsciiLetterOrDigit(c) && c is not ('_' or '-')))
                    throw new InvalidDataException("Unsafe locale directory in the base archives.");
                stockStrings.TryAdd(locale, entry);
            }
        }
        if (stockStrings.Count == 0)
            throw new InvalidDataException("No stock Data/<language>/Generals.csf was found in the clone archives.");
        foreach ((string locale, CloneBigMember source) in stockStrings)
            outputs.Add(Path.Combine(root, "Data", locale, "Generals.csf"), PlayerCloneStrings.Merge(source.Read(), strings.RootElement));

        int matches = 0;
        foreach ((string path, byte[] expected) in outputs)
        {
            if (!EnsurePlainPath(path))
                continue;
            if (!ReadFile(path).AsSpan().SequenceEqual(expected))
                throw new IOException($"Existing clone file differs and was preserved: {Path.GetRelativePath(root, path)}");
            matches++;
        }
        if (matches == outputs.Count)
        {
            Console.WriteLine($"Clone already prepared ({stockStrings.Count} locale string tables).");
            return;
        }
        if (matches != 0)
            throw new IOException("Only part of the clone matches the prepared files. Existing files were preserved.");
        Publish(root, outputs);
        Console.WriteLine($"Prepared the local menu and {stockStrings.Count} locale string tables.");
    }

    private static void WarnIfUnderProgramFiles(string root)
    {
        string[] protectedRoots =
        [
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
        ];
        foreach (string pf in protectedRoots)
        {
            if (string.IsNullOrWhiteSpace(pf)) continue;
            string normPf = Path.TrimEndingDirectorySeparator(Path.GetFullPath(pf));
            if (root.Equals(normPf, StringComparison.OrdinalIgnoreCase)
                || root.StartsWith(normPf + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            {
                Console.Error.WriteLine(
                    $"WARNING: '{root}' is inside Program Files. Clone Zero Hour to a writable folder such as C:\\Games\\GeneralsAP to avoid Windows permission/UAC issues.");
                break;
            }
        }
    }

    public static int CheckSetup(string? cloneRoot)
    {
        int failures = 0;
        Console.WriteLine("=== GeneralsAP First-Run Setup Check ===");

        // 1. .NET 8 Runtime (x64)
        bool dotnetOk = Environment.Version.Major >= 8 && RuntimeInformation.ProcessArchitecture == Architecture.X64;
        if (dotnetOk)
        {
            Console.WriteLine($"[PASS] .NET Runtime: {Environment.Version} ({RuntimeInformation.ProcessArchitecture})");
        }
        else
        {
            Console.WriteLine($"[FAIL] .NET Runtime: {Environment.Version} ({RuntimeInformation.ProcessArchitecture}). Install Microsoft .NET 8 Desktop/Runtime (x64): https://dotnet.microsoft.com/en-us/download/dotnet/8.0");
            failures++;
        }

        // 2. Visual C++ 2015-2022 Redistributable (x86) — required by 32-bit generalszh.exe
        if (OperatingSystem.IsWindows())
        {
            string sysRoot = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            string vcDir = Environment.Is64BitOperatingSystem
                ? Path.Combine(sysRoot, "SysWOW64")
                : Path.Combine(sysRoot, "System32");
            bool vcRuntime = File.Exists(Path.Combine(vcDir, "vcruntime140.dll"));
            bool msvcp = File.Exists(Path.Combine(vcDir, "msvcp140.dll"));
            bool regInstalled = false;
            try
            {
                using RegistryKey? key = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x86")
                    ?? Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x86");
                if (key?.GetValue("Installed") is int inst && inst == 1)
                    regInstalled = true;
            }
            catch
            {
                // Registry read may be restricted; DLL checks remain authoritative.
            }
            if (vcRuntime && msvcp)
            {
                Console.WriteLine($"[PASS] Visual C++ 2015-2022 Redistributable (x86): found in {vcDir}{(regInstalled ? " (registered)" : "")}");
            }
            else
            {
                Console.WriteLine($"[FAIL] Visual C++ 2015-2022 Redistributable (x86) missing in {vcDir}. Required for 32-bit generalszh.exe even on 64-bit Windows: https://aka.ms/vs/17/release/vc_redist.x86.exe");
                failures++;
            }
        }
        else
        {
            Console.WriteLine("[WARN] Non-Windows OS detected; skipping Win32 VC++ x86 redistributable check.");
        }

        // 3. Optional Zero Hour 1.04 clone validation
        if (!string.IsNullOrWhiteSpace(cloneRoot))
        {
            if (!Path.IsPathFullyQualified(cloneRoot))
            {
                Console.WriteLine($"[FAIL] Clone path must be absolute: {cloneRoot}");
                return 1;
            }
            string root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(cloneRoot));
            if (!Directory.Exists(root))
            {
                Console.WriteLine($"[FAIL] Clone folder does not exist: {root}");
                return 1;
            }
            WarnIfUnderProgramFiles(root);
            Console.WriteLine($"Checking clone: {root}");

            string[] requiredArchives = ["WindowZH.big", "INIZH.big", "MapsZH.big", "TexturesZH.big", "AudioZH.big"];
            List<string> missingArchives = [];
            foreach (string arch in requiredArchives)
            {
                string p = Path.Combine(root, arch);
                if (!File.Exists(p))
                    missingArchives.Add(arch);
            }
            if (missingArchives.Count == 0)
            {
                Console.WriteLine("[PASS] Retail Zero Hour 1.04 core archives present (WindowZH/INIZH/MapsZH/TexturesZH/AudioZH.big).");
            }
            else
            {
                bool hasBase = File.Exists(Path.Combine(root, "Window.big"));
                string hint = hasBase
                    ? " (Found base Generals Window.big; be sure to clone Zero Hour, not base Generals.)"
                    : "";
                Console.WriteLine($"[FAIL] Missing retail Zero Hour archive(s): {string.Join(", ", missingArchives)}{hint}");
                failures++;
            }

            foreach (string bin in new[] { "generalszh.exe", "zlib1.dll" })
            {
                if (File.Exists(Path.Combine(root, bin)))
                    Console.WriteLine($"[PASS] Overlay file present: {bin}");
                else
                {
                    Console.WriteLine($"[FAIL] Missing overlay file: {bin}. Copy payload\\Game\\ into '{root}'.");
                    failures++;
                }
            }

            List<string> missingPages = Pages.Where(p => !File.Exists(Path.Combine(root, "Window", "Menus", p))).ToList();
            if (missingPages.Count == 0)
                Console.WriteLine("[PASS] Archipelago menu pages present.");
            else
            {
                Console.WriteLine($"[FAIL] Missing AP menu page(s): {string.Join(", ", missingPages)}. Copy payload\\Game\\ into '{root}'.");
                failures++;
            }

            string mainMenu = Path.Combine(root, "Window", "Menus", "MainMenu.wnd");
            if (File.Exists(mainMenu))
                Console.WriteLine("[PASS] Prepared Window\\Menus\\MainMenu.wnd present.");
            else
            {
                Console.WriteLine($"[FAIL] Prepared Window\\Menus\\MainMenu.wnd missing. Run: GeneralsAPBridge.exe --prepare-player-clone \"{root}\"");
                failures++;
            }

            bool hasLocaleCsf = false;
            string dataDir = Path.Combine(root, "Data");
            if (Directory.Exists(dataDir))
            {
                foreach (string sub in Directory.EnumerateDirectories(dataDir))
                {
                    if (File.Exists(Path.Combine(sub, "Generals.csf")))
                    {
                        hasLocaleCsf = true;
                        break;
                    }
                }
            }
            if (hasLocaleCsf)
                Console.WriteLine("[PASS] Prepared Data\\<locale>\\Generals.csf present.");
            else
            {
                Console.WriteLine($"[FAIL] Prepared Data\\<locale>\\Generals.csf missing. Run: GeneralsAPBridge.exe --prepare-player-clone \"{root}\"");
                failures++;
            }
        }

        Console.WriteLine(failures == 0
            ? "SETUP_CHECK_OK: All checked prerequisites passed."
            : $"SETUP_CHECK_FAILED: {failures} issue(s) need attention above.");
        return failures == 0 ? 0 : 1;
    }

    internal static bool EnsurePlainPath(string path)
    {
        Stack<string> chain = new();
        for (string? current = path; current is not null; current = Path.GetDirectoryName(current))
            chain.Push(current);
        while (chain.TryPop(out string? current))
        {
            FileAttributes attributes;
            try { attributes = File.GetAttributes(current); }
            catch (FileNotFoundException) { return false; }
            catch (DirectoryNotFoundException) { return false; }
            if ((attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException($"Linked paths cannot be used for clone preparation: {current}");
            if (chain.Count != 0 && (attributes & FileAttributes.Directory) == 0)
                throw new IOException($"Expected a directory: {current}");
        }
        return true;
    }

    private static byte[] ReadFile(string path)
    {
        if (!EnsurePlainPath(path) || !File.Exists(path))
            throw new FileNotFoundException($"Required clone file is missing: {path}");
        using FileStream file = File.OpenRead(path);
        if (file.Length is <= 0 or > AssetLimit)
            throw new InvalidDataException($"Unsupported asset size: {path}");
        byte[] bytes = new byte[file.Length];
        file.ReadExactly(bytes);
        return bytes;
    }

    private static void Publish(string root, Dictionary<string, byte[]> outputs)
    {
        List<(string Path, byte[] Data)> published = [];
        List<(string Temporary, string Target, byte[] Data)> pending = [];
        try
        {
            foreach ((string target, byte[] bytes) in outputs)
            {
                if (EnsurePlainPath(target))
                    throw new IOException($"Clone changed after preflight: {target}");
                string temporary = Path.Combine(root, $".generalsap-prepare-{Guid.NewGuid():N}.tmp");
                using FileStream stream = new(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                pending.Add((temporary, target, bytes));
                stream.Write(bytes);
                stream.Flush(flushToDisk: true);
            }
            foreach ((string temporary, string target, byte[] bytes) in pending)
            {
                string parent = Path.GetDirectoryName(target)!;
                EnsurePlainPath(parent);
                Directory.CreateDirectory(parent);
                if (EnsurePlainPath(target))
                    throw new IOException($"Clone changed before publication: {target}");
                File.Move(temporary, target, overwrite: false);
                published.Add((target, bytes));
            }
        }
        catch
        {
            foreach ((string path, byte[] data) in published)
            {
                try
                {
                    if (EnsurePlainPath(path) && ReadFile(path).AsSpan().SequenceEqual(data))
                        File.Delete(path);
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    Console.Error.WriteLine($"Could not roll back newly created clone file {path}: {error.Message}");
                }
            }
            throw;
        }
        finally
        {
            foreach (var entry in pending)
            {
                try
                {
                    if (EnsurePlainPath(entry.Temporary))
                        File.Delete(entry.Temporary);
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    Console.Error.WriteLine($"Could not clean up temporary clone file {entry.Temporary}: {error.Message}");
                }
            }
        }
    }
}
