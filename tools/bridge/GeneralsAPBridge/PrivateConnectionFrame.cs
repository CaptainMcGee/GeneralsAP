using System.Buffers.Binary;
using System.Text.Json;

namespace GeneralsAP.Bridge;

// In-memory wire contract only. No process, file, credential store or socket API.
// Deliberately not a record: generated ToString must never print the password.
internal sealed class PrivateConnectionFrame : IDisposable
{
    internal const int MaximumPayloadBytes = 16 * 1024;
    internal string InstanceId { get; private init; } = "";
    internal string Endpoint { get; private init; } = "";
    internal string SlotName { get; private init; } = "";
    internal string ProfileDirectory { get; private init; } = "";
    internal string? Password { get; private set; }
    internal string SeedId { get; private init; } = "";
    internal string SessionNonce { get; private init; } = "";
    internal string SourceHash { get; private init; } = "";
    internal string CombatProfileHash { get; private init; } = "";

    public override string ToString() => "Private AP connection configuration";
    // This releases our reference; immutable managed strings cannot be zeroized.
    public void Dispose() => Password = null;

    internal static PrivateConnectionFrame Parse(ReadOnlySpan<byte> bytes,
        string expectedInstanceId, string expectedProfileDirectory)
    {
        // Check size before parsing/allocating. Exactly one frame, no trailer.
        if (bytes.Length < 4 || bytes.Length > MaximumPayloadBytes + 4
            || BinaryPrimitives.ReadUInt32LittleEndian(bytes) != bytes.Length - 4)
            throw Invalid();
        byte[] payload = bytes[4..].ToArray();
        try
        {
            using JsonDocument doc = JsonDocument.Parse(payload,
                new JsonDocumentOptions { MaxDepth = 4 });
            JsonElement root = doc.RootElement;
            RequireFields(root, "schemaVersion", "kind", "instanceId", "endpoint", "slotName",
                "password", "profileDirectory", "seedId", "sessionNonce", "sourceHash", "combatProfileHash");
            if (!root.GetProperty("schemaVersion").TryGetInt32(out int version) || version != 1
                || Text(root, "kind", 64) != "generalsap_private_connection") throw Invalid();
            string instance = Text(root, "instanceId", 32);
            if (!Guid.TryParseExact(instance, "N", out _) || instance != expectedInstanceId) throw Invalid();
            string profile = Text(root, "profileDirectory", 2048);
            if (!Path.IsPathFullyQualified(profile) || !Path.IsPathFullyQualified(expectedProfileDirectory)
                || !string.Equals(Path.TrimEndingDirectorySeparator(Path.GetFullPath(profile)),
                    Path.TrimEndingDirectorySeparator(Path.GetFullPath(expectedProfileDirectory)),
                    StringComparison.OrdinalIgnoreCase)) throw Invalid();
            string endpoint = Text(root, "endpoint", 2048);
            if (!Uri.TryCreate(endpoint, UriKind.Absolute, out Uri? uri)
                || (uri.Scheme != "ws" && uri.Scheme != "wss") || uri.Host.Length == 0
                || uri.UserInfo.Length != 0 || uri.Query.Length != 0 || uri.Fragment.Length != 0
                || uri.AbsolutePath != "/") throw Invalid();
            string slot = Text(root, "slotName", 256);
            if (string.IsNullOrWhiteSpace(slot)) throw Invalid();
            string seed = Text(root, "seedId", 256);
            string nonce = Text(root, "sessionNonce", 256);
            string source = Text(root, "sourceHash", 64);
            string combat = Text(root, "combatProfileHash", 64);
            bool unbound = seed.Length == 0 && nonce.Length == 0 && source.Length == 0 && combat.Length == 0;
            if (!unbound && (seed.Length == 0 || nonce.Length == 0 || !Hash(source) || !Hash(combat))) throw Invalid();
            return new PrivateConnectionFrame
            {
                InstanceId = instance, Endpoint = uri.AbsoluteUri, SlotName = slot,
                ProfileDirectory = Path.GetFullPath(profile), Password = Text(root, "password", 1024),
                SeedId = seed, SessionNonce = nonce, SourceHash = source, CombatProfileHash = combat,
            };
        }
        catch (Exception error) when (error is JsonException or ArgumentException or InvalidOperationException
            or KeyNotFoundException or NotSupportedException or System.Security.SecurityException)
        {
            // Never echo input, parser details, endpoint, slot or credentials.
            throw Invalid();
        }
        finally
        {
            System.Security.Cryptography.CryptographicOperations.ZeroMemory(payload);
        }
    }

    private static bool Hash(string value) => value.Length == 64
        && value.All(c => c is >= '0' and <= '9' or >= 'a' and <= 'f');

    private static string Text(JsonElement root, string name, int max)
    {
        JsonElement field = root.GetProperty(name);
        if (field.ValueKind != JsonValueKind.String) throw Invalid();
        string value = field.GetString()!;
        if (value.Length > max || value.Any(char.IsControl)) throw Invalid();
        return value;
    }

    private static void RequireFields(JsonElement root, params string[] names)
    {
        if (root.ValueKind != JsonValueKind.Object) throw Invalid();
        HashSet<string> remaining = new(names, StringComparer.Ordinal);
        foreach (JsonProperty field in root.EnumerateObject())
            if (!remaining.Remove(field.Name)) throw Invalid();
        if (remaining.Count != 0) throw Invalid();
    }

    private static InvalidDataException Invalid() => new("Private connection configuration rejected");
}
