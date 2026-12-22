using System.Buffers.Binary;
using System.Text;
using System.Text.Json.Nodes;

namespace GeneralsAP.Bridge;

internal static class PrivateFrameTests
{
    internal static void Run()
    {
        const string id = "0123456789abcdef0123456789abcdef";
        const string secret = "SYNTHETIC-NOT-A-CREDENTIAL";
        string directory = Path.GetFullPath("synthetic-private-profile");
        JsonObject Valid() => new()
        {
            ["schemaVersion"] = 1, ["kind"] = "generalsap_private_connection",
            ["instanceId"] = id, ["endpoint"] = "ws://127.0.0.1:1/",
            ["slotName"] = "Synthetic", ["password"] = secret,
            ["profileDirectory"] = directory, ["seedId"] = "", ["sessionNonce"] = "",
            ["sourceHash"] = "", ["combatProfileHash"] = "",
        };
        byte[] Frame(string json)
        {
            byte[] body = Encoding.UTF8.GetBytes(json);
            byte[] bytes = new byte[body.Length + 4];
            BinaryPrimitives.WriteUInt32LittleEndian(bytes, (uint)body.Length);
            body.CopyTo(bytes, 4);
            return bytes;
        }
        int checks = 0;
        void Reject(byte[] bytes)
        {
            try { using var unexpected = PrivateConnectionFrame.Parse(bytes, id, directory); }
            catch (InvalidDataException error)
            {
                if (error.Message != "Private connection configuration rejected") throw;
                checks++; return;
            }
            throw new Exception("Invalid private frame accepted");
        }
        var accepted = PrivateConnectionFrame.Parse(Frame(Valid().ToJsonString()), id, directory);
        if (accepted.Password != secret || accepted.SlotName != "Synthetic"
            || accepted.ToString().Contains(secret)) throw new Exception("Configuration changed or leaked");
        accepted.Dispose();
        if (accepted.Password != null) throw new Exception("Password reference retained");
        checks += 2;
        Reject([]);
        Reject(new byte[PrivateConnectionFrame.MaximumPayloadBytes + 5]);
        byte[] valid = Frame(Valid().ToJsonString());
        Reject(valid[..^1]);
        Reject(valid.Concat(new byte[] { 0 }).ToArray());
        Reject(Frame("{\"password\":\"" + secret + "\""));
        foreach (string field in Valid().Select(pair => pair.Key).ToArray())
        {
            JsonObject missing = Valid(); missing.Remove(field); Reject(Frame(missing.ToJsonString()));
            JsonObject wrong = Valid(); wrong[field] = false; Reject(Frame(wrong.ToJsonString()));
        }
        foreach (var (key, value) in new[]
        {
            ("instanceId", new string('a', 32)), ("profileDirectory", "relative"),
            ("profileDirectory", directory + "-other"), ("endpoint", "http://localhost/"),
            ("endpoint", "ws://name:secret@localhost/"), ("endpoint", "ws://localhost/?secret"),
            ("endpoint", "ws://localhost/path"), ("slotName", " "),
            ("password", new string('x', 1025)), ("slotName", "bad\nslot"),
            ("seedId", "partial-binding"),
        })
        {
            JsonObject bad = Valid(); bad[key] = value; Reject(Frame(bad.ToJsonString()));
        }
        JsonObject extra = Valid(); extra["resetSession"] = true; Reject(Frame(extra.ToJsonString()));
        string duplicate = Valid().ToJsonString().TrimEnd('}') + ",\"password\":\"second\"}";
        Reject(Frame(duplicate));
        JsonObject bound = Valid(); bound["seedId"] = "seed"; bound["sessionNonce"] = "nonce";
        bound["sourceHash"] = new string('a', 64); bound["combatProfileHash"] = new string('b', 64);
        using var boundFrame = PrivateConnectionFrame.Parse(Frame(bound.ToJsonString()), id, directory);
        if (boundFrame.SeedId != "seed") throw new Exception("Binding lost");
        Console.WriteLine($"Private frame checks passed: {checks + 1}; no network or files used");
    }
}
