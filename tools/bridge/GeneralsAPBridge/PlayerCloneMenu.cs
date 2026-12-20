using System.Text;
using System.Text.Json;

namespace GeneralsAP.Bridge;

internal static class PlayerCloneMenu
{
    private static readonly HashSet<string> Statements =
        ["STARTLAYOUTBLOCK", "ENDLAYOUTBLOCK", "WINDOW", "CHILD", "ENDALLCHILDREN", "END"];

    private sealed class Window
    {
        public readonly Dictionary<string, string> Properties = new(StringComparer.Ordinal);
        public readonly List<Window> Children = [];
        public string Name => Unquote(Properties.GetValueOrDefault("NAME", ""));

        public Window Copy()
        {
            Window result = new();
            foreach ((string key, string value) in Properties)
                result.Properties.Add(key, value);
            result.Children.AddRange(Children.Select(child => child.Copy()));
            return result;
        }
    }

    private static string StripInlineComment(string raw)
    {
        bool inQuotes = false;
        bool escaped = false;
        for (int i = 0; i < raw.Length; i++)
        {
            char c = raw[i];
            if (inQuotes)
            {
                if (escaped) escaped = false;
                else if (c == '\\') escaped = true;
                else if (c == '"') inQuotes = false;
                continue;
            }
            if (c == '"') inQuotes = true;
            else if (c == ';' && i + 1 < raw.Length && raw[i + 1] == ';')
                return raw[..i].Trim();
        }
        return raw.Trim();
    }

    private static IEnumerable<string> ReadStatements(string text)
    {
        using StringReader source = new(text);
        List<string> parts = [];
        for (string? raw = source.ReadLine(); raw is not null; raw = source.ReadLine())
        {
            string line = StripInlineComment(raw);
            if (line.Length == 0)
                continue;
            if (!line.Contains('='))
            {
                string first = line.Split((char[]?)null, 2)[0];
                if (Statements.Contains(first))
                    line = first;
            }
            if (parts.Count == 0 && Statements.Contains(line))
            {
                yield return line;
                continue;
            }
            parts.Add(line);
            if (line.Contains(';'))
            {
                string statement = string.Join(' ', parts);
                yield return statement[..(statement.LastIndexOf(';') + 1)];
                parts.Clear();
            }
        }
        if (parts.Count != 0)
            throw new InvalidDataException("Unterminated MainMenu WND assignment.");
    }

    private static string Unquote(string value)
    {
        if (value.Length < 2 || value[0] != '"' || value[^1] != '"')
            return value;
        StringBuilder sb = new(value.Length - 2);
        for (int i = 1; i < value.Length - 1; i++)
        {
            if (value[i] == '\\' && i + 1 < value.Length - 1 && (value[i + 1] == '"' || value[i + 1] == '\\'))
            {
                sb.Append(value[i + 1]);
                i++;
            }
            else
            {
                sb.Append(value[i]);
            }
        }
        return sb.ToString();
    }

    private static string Quote(string value) =>
        "\"" + value.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";

    private static IEnumerable<(List<Window> Siblings, Window Control)> Controls(List<Window> windows)
    {
        foreach (Window window in windows)
        {
            yield return (windows, window);
            foreach (var child in Controls(window.Children))
                yield return child;
        }
    }

    private static (List<Window> Siblings, Window Control) Find(List<Window> roots, string? name)
    {
        var matches = Controls(roots).Where(reference => reference.Control.Name == name).Take(2).ToList();
        if (matches.Count != 1)
            throw new InvalidDataException($"Expected exactly one MainMenu control named {name}.");
        return matches[0];
    }

    private static int[] ReadPosition(JsonElement row, string key)
    {
        int[] point = row.GetProperty(key).EnumerateArray().Select(value => value.GetInt32()).ToArray();
        if (point.Length != 2 || point[0] is < 0 or > 800 || point[1] is < 0 or > 600)
            throw new InvalidDataException("MainMenu rectangle is outside the reviewed resolution.");
        return point;
    }

    public static byte[] Compose(byte[] input, JsonElement recipe)
    {
        if (recipe.GetProperty("source").GetString() != PlayerCloneSetup.MainMenu
            || recipe.GetProperty("output").GetString() != PlayerCloneSetup.MainMenu)
            throw new InvalidDataException("The setup recipe must operate on Window/Menus/MainMenu.wnd.");

        string version = "";
        Dictionary<string, string> layout = new(StringComparer.Ordinal);
        List<Window> roots = [];
        Stack<Window> windows = new();
        bool inLayout = false;
        foreach (string statement in ReadStatements(Encoding.Latin1.GetString(input)))
        {
            switch (statement)
            {
                case "STARTLAYOUTBLOCK": inLayout = true; continue;
                case "ENDLAYOUTBLOCK": inLayout = false; continue;
                case "CHILD":
                case "ENDALLCHILDREN": continue;
                case "WINDOW":
                    if (windows.Count >= 32)
                        throw new InvalidDataException("Excessive MainMenu control nesting.");
                    Window control = new();
                    (windows.TryPeek(out Window? parent) ? parent.Children : roots).Add(control);
                    windows.Push(control);
                    continue;
                case "END":
                    if (!windows.TryPop(out _))
                        throw new InvalidDataException("Unexpected END in the retail MainMenu.");
                    continue;
            }
            int equal = statement.IndexOf('=');
            if (equal < 1 || !statement.EndsWith(';'))
                throw new InvalidDataException("Unexpected statement in the retail MainMenu.");
            string property = statement[..equal].Trim().ToUpperInvariant();
            string value = statement[(equal + 1)..^1].Trim();
            if (property == "FILE_VERSION")
                version = Unquote(value);
            else if (inLayout)
                layout[property] = Unquote(value);
            else if (windows.TryPeek(out Window? window))
                window.Properties[property] = value;
        }
        if (windows.Count != 0 || inLayout || roots.Count == 0 || version.Length == 0)
            throw new InvalidDataException("Incomplete retail MainMenu window layout.");

        var operations = recipe.GetProperty("operations");
        if (operations.GetArrayLength() is < 1 or > 64)
            throw new InvalidDataException("Unexpected number of MainMenu recipe operations.");
        foreach (JsonElement row in operations.EnumerateArray())
        {
            switch (row.GetProperty("op").GetString())
            {
                case "copy_control":
                    var (_, original) = Find(roots, row.GetProperty("source").GetString());
                    string name = row.GetProperty("new_name").GetString() ?? "";
                    if (name != "MainMenu.wnd:ButtonArchipelago" || Controls(roots).Any(x => x.Control.Name == name))
                        throw new InvalidDataException("MainMenu recipe would duplicate or create an unexpected control.");
                    var (siblings, predecessor) = Find(roots, row.GetProperty("insert_after").GetString());
                    Window copy = original.Copy();
                    copy.Properties["NAME"] = Quote(name);
                    siblings.Insert(siblings.IndexOf(predecessor) + 1, copy);
                    break;
                case "set_text":
                    string target = row.GetProperty("target").GetString() ?? "";
                    string label = row.GetProperty("text").GetString() ?? "";
                    if (target != "MainMenu.wnd:ButtonArchipelago" || label != "GUI:Archipelago")
                        throw new InvalidDataException("The MainMenu recipe changes an unexpected text control.");
                    Find(roots, target).Control.Properties["TEXT"] = Quote(label);
                    break;
                case "set_rect":
                    int[] upper = ReadPosition(row, "upper_left");
                    int[] lower = ReadPosition(row, "bottom_right");
                    if (upper[0] >= lower[0] || upper[1] >= lower[1])
                        throw new InvalidDataException("Empty MainMenu recipe rectangle.");
                    Find(roots, row.GetProperty("target").GetString()).Control.Properties["SCREENRECT"] =
                        $"UPPERLEFT: {upper[0]} {upper[1]}, BOTTOMRIGHT: {lower[0]} {lower[1]}, CREATIONRESOLUTION: 800 600";
                    break;
                default:
                    throw new InvalidDataException("Unsupported MainMenu recipe operation.");
            }
        }
        if (Find(roots, "MainMenu.wnd:ButtonArchipelago").Control.Properties.GetValueOrDefault("TEXT") != "\"GUI:Archipelago\"")
            throw new InvalidDataException("The composed MainMenu lacks the Archipelago button label.");

        StringBuilder output = new();
        output.AppendLine($"FILE_VERSION = {version};");
        if (layout.Count != 0)
        {
            output.AppendLine("STARTLAYOUTBLOCK");
            foreach ((string key, string value) in layout)
                output.AppendLine($"  {key} = {value};");
            output.AppendLine("ENDLAYOUTBLOCK");
        }
        foreach (Window root in roots)
            WriteWindow(output, root, "");
        return Encoding.Latin1.GetBytes(output.ToString());
    }

    private static void WriteWindow(StringBuilder output, Window window, string indent)
    {
        output.AppendLine(indent + "WINDOW");
        foreach ((string key, string value) in window.Properties)
            output.AppendLine($"{indent}  {key} = {value};");
        if (window.Children.Count != 0)
        {
            foreach (Window child in window.Children)
            {
                output.AppendLine(indent + "  CHILD");
                WriteWindow(output, child, indent + "  ");
            }
            output.AppendLine(indent + "  ENDALLCHILDREN");
        }
        output.AppendLine(indent + "END");
    }
}
