using System.Text.Json;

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
        foreach (string page in Pages)
            ReadFile(Path.Combine(root, "Window", "Menus", page));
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
