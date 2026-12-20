using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static partial class Program
{
    internal static void RejectPrivateProfileForCli(BridgeArgs args)
    {
        if (args.PrivateIdentity != null) return;
        string sessionDirectory = Path.GetDirectoryName(Path.GetFullPath(GetSessionPath(args)))!;
        foreach (string directory in new[] { args.ArchipelagoDir, sessionDirectory }.Distinct(StringComparer.OrdinalIgnoreCase))
        foreach (string name in new[] { "PrivateBridgeProfile.v1", "Bridge-Launch.json", "Bridge-Owner.lock" })
        {
            try { _ = File.GetAttributes(Path.Combine(directory, name)); }
            catch (FileNotFoundException) { continue; }
            catch (DirectoryNotFoundException) { continue; }
            catch { throw new InvalidDataException("Private profiles require owned private startup"); }
            throw new InvalidDataException("Private profiles require owned private startup");
        }
    }
    // Only an admitted, lifetime-owned profile can reach this seam. Main/menu
    // dispatch remains disabled pending trusted native profile provisioning.
    internal static async Task<int> RunPrivateAdmittedAsync(PrivateConnectionChannel.Admission admission,
        CancellationToken stop, Func<BridgeArgs, CancellationToken, Task<int>> session)
    {
        BridgeArgs args = BridgeArgs.FromPrivate(admission.Frame);
        try
        {
            stop.ThrowIfCancellationRequested();
            ValidatePrivateExistingState(args);
            return await session(args, stop);
        }
        finally { args.ForgetPrivatePassword(); }
    }

    private static string IdentityText(JsonObject value, string key)
    {
        if (value[key] is not JsonValue field || !field.TryGetValue<string>(out string? text)
            || string.IsNullOrEmpty(text)) throw new InvalidDataException("Private session identity rejected");
        return text;
    }

    private static void SameIdentity(JsonObject left, JsonObject right)
    {
        foreach (string key in new[] { "seedId", "slotName", "sessionNonce", "sourceHash", "combatProfileHash" })
            if (IdentityText(left, key) != IdentityText(right, key))
                throw new InvalidDataException("Private session identity rejected");
    }

    internal static void ValidatePrivateExistingState(BridgeArgs args)
    {
        if (args.PrivateIdentity is not { } frame) return;
        string slot = Path.Combine(args.ArchipelagoDir, SlotDataFileName);
        string session = GetSessionPath(args);
        // A resumed private profile must retain its validated slot contract.
        if (File.Exists(session) && !File.Exists(slot)) throw new InvalidDataException("Private session identity rejected");
        if (File.Exists(slot)) ValidatePrivateSeed(args, LoadObject(slot, "private slot data"));
        else if (frame.SeedId.Length != 0) throw new InvalidDataException("Private session identity rejected");
    }

    internal static void ValidatePrivateSeed(BridgeArgs args, JsonObject incoming)
    {
        if (args.PrivateIdentity is not { } frame) return; // Legacy CLI unchanged.
        ValidateFoundrySlotData(incoming);
        if (IdentityText(incoming, "slotName") != frame.SlotName)
            throw new InvalidDataException("Private session identity rejected");
        if (frame.SeedId.Length != 0)
        {
            SameIdentity(incoming, new JsonObject
            {
                ["seedId"] = frame.SeedId, ["slotName"] = frame.SlotName,
                ["sessionNonce"] = frame.SessionNonce, ["sourceHash"] = frame.SourceHash,
                ["combatProfileHash"] = frame.CombatProfileHash,
            });
        }
        string existingPath = Path.Combine(args.ArchipelagoDir, SlotDataFileName);
        if (File.Exists(existingPath)) SameIdentity(incoming, LoadObject(existingPath, "private slot data"));
        string sessionPath = GetSessionPath(args);
        if (File.Exists(sessionPath))
        {
            JsonObject saved = LoadObject(sessionPath, "private bridge session");
            // BridgeSession stores seed/slot/nonce; source/profile are in the
            // pinned Seed-Slot-Data contract, not invented in legacy sessions.
            foreach (string key in new[] { "seedId", "slotName", "sessionNonce" })
                if (IdentityText(saved, key) != IdentityText(incoming, key))
                    throw new InvalidDataException("Private session identity rejected");
        }
    }
}
