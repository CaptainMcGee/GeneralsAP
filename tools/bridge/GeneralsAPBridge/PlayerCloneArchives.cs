using System.Buffers.Binary;
using System.Text;
using System.Text.Json;

namespace GeneralsAP.Bridge;

internal sealed record CloneBigMember(string Archive, long Offset, int Size)
{
    public static Dictionary<string, CloneBigMember> Index(string path)
    {
        if (!PlayerCloneSetup.EnsurePlainPath(path))
            throw new FileNotFoundException("Required clone archive is missing.", path);
        using FileStream file = File.OpenRead(path);
        Span<byte> header = stackalloc byte[16];
        file.ReadExactly(header);
        if (!header[..4].SequenceEqual("BIGF"u8) && !header[..4].SequenceEqual("BIG4"u8))
            throw new InvalidDataException($"Unknown BIG format: {path}");
        if (BinaryPrimitives.ReadUInt32LittleEndian(header[4..]) != file.Length
            && BinaryPrimitives.ReadUInt32BigEndian(header[4..]) != file.Length)
            throw new InvalidDataException($"BIG archive size differs: {path}");
        int count = BinaryPrimitives.ReadInt32BigEndian(header[8..]);
        int indexEnd = BinaryPrimitives.ReadInt32BigEndian(header[12..]);
        if (count is < 0 or > 100_000 || indexEnd < 16 || indexEnd > file.Length || indexEnd > 16 * 1024 * 1024)
            throw new InvalidDataException($"Invalid BIG index: {path}");
        Dictionary<string, CloneBigMember> members = new(StringComparer.OrdinalIgnoreCase);
        Span<byte> entry = stackalloc byte[8];
        Span<byte> nameBuffer = stackalloc byte[1024];
        for (int i = 0; i < count; i++)
        {
            file.ReadExactly(entry);
            long offset = BinaryPrimitives.ReadUInt32BigEndian(entry);
            int size = BinaryPrimitives.ReadInt32BigEndian(entry[4..]);
            int length = 0;
            while (true)
            {
                int next = file.ReadByte();
                if (next < 0 || next > 127 || file.Position > indexEnd || length == nameBuffer.Length)
                    throw new InvalidDataException($"Invalid BIG member name: {path}");
                if (next == 0)
                    break;
                nameBuffer[length++] = (byte)next;
            }
            string name = Encoding.ASCII.GetString(nameBuffer[..length]).Replace('\\', '/');
            // The retail PatchZH.big starts with a zero-length Data/* archive marker.
            if (offset == 0 && size == 0 && name.EndsWith("/*", StringComparison.Ordinal))
                continue;
            if (name.Length == 0 || offset < indexEnd || size < 0 || offset + size > file.Length)
                throw new InvalidDataException($"Invalid BIG member bounds: {path}");
            var member = new CloneBigMember(path, offset, size);
            if (!members.TryAdd(name, member))
                throw new InvalidDataException($"Repeated BIG member: {name}");
        }
        return members;
    }

    public byte[] Read()
    {
        if (Size is <= 0 or > 16 * 1024 * 1024 || !PlayerCloneSetup.EnsurePlainPath(Archive))
            throw new InvalidDataException("Unsupported clone archive asset.");
        using FileStream file = File.OpenRead(Archive);
        file.Position = Offset;
        byte[] bytes = new byte[Size];
        file.ReadExactly(bytes);
        return bytes;
    }
}

internal static class PlayerCloneStrings
{
    private const int HeaderSize = 24;
    private const int NativeBufferLimit = 10 * 1024;
    private static readonly Encoding Utf16 = new UnicodeEncoding(bigEndian: false, byteOrderMark: false,
        throwOnInvalidBytes: true);

    private static int ReadSize(BinaryReader reader, int max)
    {
        int value = reader.ReadInt32();
        if (value < 0 || value > max)
            throw new InvalidDataException("Out-of-range value in the stock CSF table.");
        return value;
    }

    private static void Skip(BinaryReader reader, int bytes)
    {
        if (reader.BaseStream.Position + bytes > reader.BaseStream.Length)
            throw new InvalidDataException("Truncated stock CSF string or speech chunk.");
        reader.BaseStream.Position += bytes;
    }

    public static byte[] Merge(byte[] source, JsonElement extra)
    {
        using BinaryReader reader = new(new MemoryStream(source, writable: false));
        if (!reader.ReadBytes(4).AsSpan().SequenceEqual(" FSC"u8) || reader.ReadInt32() != 3)
            throw new InvalidDataException("Expected a retail version-three CSF table.");
        int labels = ReadSize(reader, 100_000);
        int strings = ReadSize(reader, 200_000);
        Skip(reader, 8); // Retain both unused and language fields verbatim.
        int seenStrings = 0;
        HashSet<string> names = new(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < labels; i++)
        {
            if (!reader.ReadBytes(4).AsSpan().SequenceEqual(" LBL"u8))
                throw new InvalidDataException("Invalid label chunk in the stock CSF table.");
            int count = ReadSize(reader, 64);
            int size = ReadSize(reader, NativeBufferLimit - 1);
            byte[] name = reader.ReadBytes(size);
            if (size == 0 || name.Length != size || name.Any(c => c is 0 or > 127)
                || !names.Add(Encoding.ASCII.GetString(name)))
                throw new InvalidDataException("Invalid or duplicate stock CSF label.");
            seenStrings += count;
            for (int n = 0; n < count; n++)
            {
                byte[] kind = reader.ReadBytes(4);
                bool speech = kind.AsSpan().SequenceEqual("WRTS"u8);
                if (!speech && !kind.AsSpan().SequenceEqual(" RTS"u8))
                    throw new InvalidDataException("Unknown stock CSF string chunk.");
                Skip(reader, ReadSize(reader, NativeBufferLimit - 1) * 2);
                if (speech)
                    Skip(reader, ReadSize(reader, NativeBufferLimit - 1));
            }
        }
        if (seenStrings != strings || reader.BaseStream.Position != reader.BaseStream.Length)
            throw new InvalidDataException("Stock CSF header counts differ from the original chunks.");

        using MemoryStream output = new(source.Length + 8192);
        using BinaryWriter writer = new(output);
        writer.Write(source, 0, 8);
        writer.Write(labels + extra.EnumerateObject().Count());
        writer.Write(strings + extra.EnumerateObject().Count());
        writer.Write(source, 16, source.Length - 16);
        bool mainMenuLabel = false;
        foreach (JsonProperty row in extra.EnumerateObject())
        {
            string key = row.Name;
            string text = row.Value.GetString() ?? throw new InvalidDataException("Expected text in the AP string recipe.");
            if (key == "GUI:Archipelago")
                mainMenuLabel = true;
            if ((key != "GUI:Archipelago" && !key.StartsWith("GUI:AP", StringComparison.Ordinal))
                || key.Length > 100 || key.Any(c => !char.IsAsciiLetterOrDigit(c) && c != ':')
                || !names.Add(key) || text.Length >= NativeBufferLimit || text.Any(c => c is '\0' or '\uffff'))
                throw new InvalidDataException($"Invalid or colliding AP string label: {key}");
            writer.Write(" LBL"u8);
            writer.Write(1);
            writer.Write(key.Length);
            writer.Write(Encoding.ASCII.GetBytes(key));
            writer.Write(" RTS"u8);
            writer.Write(text.Length);
            byte[] encoded = Utf16.GetBytes(text);
            for (int i = 0; i < encoded.Length; i++)
                encoded[i] = (byte)~encoded[i];
            writer.Write(encoded);
        }
        if (!mainMenuLabel)
            throw new InvalidDataException("The AP strings are missing the main menu label.");
        writer.Flush();
        return output.ToArray();
    }
}
