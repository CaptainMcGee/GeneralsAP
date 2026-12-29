using System.Collections.Concurrent;
using System.Net;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace GeneralsAP.Bridge.WebUi;

internal sealed class CompanionWebServer : IAsyncDisposable
{
    public const int DefaultPort = 18765;
    public const string DefaultHost = "127.0.0.1";
    private const string GameName = "Command & Conquer Generals: Zero Hour";
    private const string ServerVersion = "0.2.0";
    private const int MaxRequestBodyBytes = 512 * 1024;
    private const int MaxChatMessageLength = 500;
    private const int ChatRateLimitCount = 20;
    private static readonly TimeSpan ChatRateLimitWindow = TimeSpan.FromSeconds(10);
    private const string ChatOutboxFileName = "web_chat_outbox.jsonl";
    private const string ChatLogFileName = "chat_log.jsonl";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        WriteIndented = false,
    };

    private static readonly Dictionary<string, string> AllowedMapDirs = new(StringComparer.Ordinal)
    {
        ["air_force"] = "GC_AirGeneral",
        ["laser"] = "GC_LaserGeneral",
        ["superweapon"] = "GC_SuperWeaponsGeneral",
        ["tank"] = "GC_TankGeneral",
        ["nuke"] = "GC_NukeGeneral",
        ["stealth"] = "GC_Stealth",
        ["toxin"] = "GC_ChemGeneral",
        ["boss"] = "GC_ChinaBoss",
    };

    private static readonly Dictionary<string, string> MapDisplayNames = new(StringComparer.Ordinal)
    {
        ["air_force"] = "Air Force General",
        ["laser"] = "Laser General",
        ["superweapon"] = "Superweapons General",
        ["tank"] = "Tank General",
        ["nuke"] = "Nuke General",
        ["stealth"] = "Stealth General",
        ["toxin"] = "Toxin General",
        ["boss"] = "Boss General",
    };

    private static readonly HashSet<string> AllowedYamlOverrideKeys = new(StringComparer.Ordinal)
    {
        "general_roster",
        "camps_per_mission",
        "camp_check_granularity",
        "medals_required_for_boss",
        "tech_building_capture_checks",
        "pair_specific_camps",
        "per_general_victories",
        "mission_entry_mode",
        "logic_comfort",
        "unit_unlock_mode",
        "upgrade_unlock_mode",
        "general_promotions",
        "initial_cash",
        "starting_money_cap",
        "supply_yield_cap",
        "supply_reserve_cap",
        "extra_starting_builder_cap",
        "secondary_income_boost_cap",
        "cooldown_reduction_cap",
        "trap_percent",
    };

    private static readonly string[] WatchedStateFiles =
    [
        "Bridge-Status.json",
        "Logic-Map-State.json",
        "Received-Items.json",
        "Bridge-Events.jsonl",
        ChatOutboxFileName,
        ChatLogFileName,
    ];

    private static readonly object ConsoleCaptureLock = new();
    private static readonly object OutboxWriteLock = new();
    private static readonly Regex MapKeyRegex = new("^[a-z_]{3,20}$", RegexOptions.Compiled);
    private static readonly Regex SafeOverrideValueRegex = new("^[A-Za-z0-9_.-]{1,48}$", RegexOptions.Compiled);

    private readonly string _archipelagoDir;
    private readonly string _host;
    private readonly int _port;
    private readonly string? _authToken;
    private readonly byte[]? _authTokenBytes;
    private readonly bool _isLoopback;
    private readonly DateTimeOffset _startedAtUtc = DateTimeOffset.UtcNow;
    private readonly HttpListener _listener = new();
    private readonly ConcurrentDictionary<Guid, WebSocket> _wsClients = new();
    private readonly Queue<DateTimeOffset> _chatTimestamps = new();
    private readonly object _chatRateLock = new();

    private CancellationTokenSource? _cts;
    private Task? _acceptLoopTask;
    private Task? _watchLoopTask;
    private int _disposed;

    public CompanionWebServer(string archipelagoDir, string host = DefaultHost, int port = DefaultPort, string? authToken = null)
    {
        if (port is < 1 or > 65535)
            throw new ArgumentOutOfRangeException(nameof(port), "Port must be between 1 and 65535.");

        _archipelagoDir = Path.GetFullPath(archipelagoDir);
        _host = string.IsNullOrWhiteSpace(host) ? DefaultHost : host.Trim();
        _port = port;
        _authToken = string.IsNullOrWhiteSpace(authToken) ? null : authToken.Trim();
        _authTokenBytes = _authToken is null ? null : Encoding.UTF8.GetBytes(_authToken);
        _isLoopback = IsLoopbackHost(_host);

        string prefixHost = _host switch
        {
            "0.0.0.0" or "*" or "+" => "+",
            _ => _host.Contains(':') && !_host.StartsWith('[') ? $"[{_host}]" : _host,
        };
        _listener.Prefixes.Add($"http://{prefixHost}:{_port}/");
    }

    public bool IsLoopback => _isLoopback;
    public int Port => _port;
    public string Host => _host;

    public static async Task<int> RunCliAsync(string archipelagoDir, string host, int port, string? authToken)
    {
        await using CompanionWebServer server = new(archipelagoDir, host, port, authToken);
        using CancellationTokenSource stopCts = new();
        ConsoleCancelEventHandler handler = (_, e) =>
        {
            e.Cancel = true;
            stopCts.Cancel();
        };
        Console.CancelKeyPress += handler;
        AppDomain.CurrentDomain.ProcessExit += (_, _) =>
        {
            try { stopCts.Cancel(); } catch { }
        };

        try
        {
            server.Start(stopCts.Token);
            Console.WriteLine($"[GeneralsAPBridge] Companion Web UI listening on http://{(host is "0.0.0.0" or "*" or "+" ? "127.0.0.1" : host)}:{port}/ (bind={host}, auth={(string.IsNullOrWhiteSpace(authToken) ? "off" : "token")})");
            Console.WriteLine($"[GeneralsAPBridge] Watching Archipelago dir: {Path.GetFullPath(archipelagoDir)}");
            if (!server.IsLoopback)
            {
                Console.Error.WriteLine("======================================================================");
                Console.Error.WriteLine($"[SECURITY WARNING] Companion Web UI is bound to non-loopback '{host}'.");
                if (string.IsNullOrWhiteSpace(authToken))
                {
                    Console.Error.WriteLine("No --web-token was supplied! Anyone on your LAN can read state,");
                    Console.Error.WriteLine("queue chat/hints, or invoke setup endpoints. Pass --web-token <secret>.");
                }
                else
                {
                    Console.Error.WriteLine("Token authentication is ENABLED. Open with ?token=<your-token> on S23.");
                }
                Console.Error.WriteLine("======================================================================");
            }
            try
            {
                await Task.Delay(Timeout.Infinite, stopCts.Token);
            }
            catch (OperationCanceledException)
            {
                // Graceful shutdown.
            }
            return 0;
        }
        catch (HttpListenerException ex)
        {
            string hint = !server.IsLoopback && OperatingSystem.IsWindows()
                ? $" Windows may require a URL reservation or running loopback (127.0.0.1): netsh http add urlacl url=http://+:{port}/ user=\"%USERNAME%\""
                : "";
            Console.Error.WriteLine($"ERROR: Failed to start Web UI listener on '{host}:{port}': {ex.Message}.{hint}");
            return 1;
        }
        finally
        {
            Console.CancelKeyPress -= handler;
        }
    }

    public void Start(CancellationToken externalToken = default)
    {
        _cts = CancellationTokenSource.CreateLinkedTokenSource(externalToken);
        _listener.Start();
        _acceptLoopTask = Task.Run(() => AcceptLoopAsync(_cts.Token), CancellationToken.None);
        _watchLoopTask = Task.Run(() => WatchStateLoopAsync(_cts.Token), CancellationToken.None);
    }

    public async ValueTask DisposeAsync()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0)
            return;

        if (_cts is not null)
        {
            try { _cts.Cancel(); } catch { }
        }

        try { _listener.Stop(); } catch { }

        List<Task> closeTasks = [];
        foreach ((Guid id, WebSocket ws) in _wsClients.ToArray())
        {
            _wsClients.TryRemove(id, out _);
            closeTasks.Add(CloseWebSocketQuietlyAsync(ws));
        }
        if (closeTasks.Count > 0)
        {
            try { await Task.WhenAll(closeTasks).WaitAsync(TimeSpan.FromSeconds(2)); } catch { }
        }

        try { _listener.Close(); } catch { }

        if (_acceptLoopTask is not null)
        {
            try { await _acceptLoopTask.WaitAsync(TimeSpan.FromSeconds(2)); } catch { }
        }
        if (_watchLoopTask is not null)
        {
            try { await _watchLoopTask.WaitAsync(TimeSpan.FromSeconds(2)); } catch { }
        }

        _cts?.Dispose();
    }

    private static bool IsLoopbackHost(string host)
    {
        if (host.Equals("localhost", StringComparison.OrdinalIgnoreCase)
            || host.Equals("127.0.0.1", StringComparison.Ordinal)
            || host.Equals("::1", StringComparison.Ordinal)
            || host.Equals("[::1]", StringComparison.Ordinal))
        {
            return true;
        }
        return IPAddress.TryParse(host.Trim('[', ']'), out IPAddress? ip) && IPAddress.IsLoopback(ip);
    }

    private async Task AcceptLoopAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested && _listener.IsListening)
        {
            HttpListenerContext ctx;
            try
            {
                ctx = await _listener.GetContextAsync().WaitAsync(ct);
            }
            catch (Exception ex) when (ct.IsCancellationRequested || ex is OperationCanceledException or HttpListenerException or ObjectDisposedException)
            {
                break;
            }

            _ = Task.Run(() => HandleContextSafeAsync(ctx, ct), CancellationToken.None);
        }
    }

    private async Task HandleContextSafeAsync(HttpListenerContext ctx, CancellationToken ct)
    {
        try
        {
            await RouteRequestAsync(ctx, ct);
        }
        catch (Exception ex)
        {
            if (ctx.Response.OutputStream.CanWrite)
            {
                try
                {
                    await WriteJsonAsync(ctx.Response, 500, new JsonObject
                    {
                        ["ok"] = false,
                        ["error"] = ex.Message,
                    });
                }
                catch
                {
                    TryCloseResponse(ctx.Response);
                }
            }
        }
    }

    private async Task RouteRequestAsync(HttpListenerContext ctx, CancellationToken ct)
    {
        HttpListenerRequest req = ctx.Request;
        HttpListenerResponse res = ctx.Response;
        string path = req.Url?.AbsolutePath ?? "/";
        string method = req.HttpMethod.ToUpperInvariant();

        res.Headers["X-Content-Type-Options"] = "nosniff";
        res.Headers["Referrer-Policy"] = "no-referrer";

        if (method == "GET" && (path == "/" || path == "/index.html"))
        {
            res.Headers["Content-Security-Policy"] =
                "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws: wss:;";
            res.Headers["Cache-Control"] = "no-cache";
            byte[] bytes = Encoding.UTF8.GetBytes(CompanionDashboardHtml.Page);
            res.StatusCode = 200;
            res.ContentType = "text/html; charset=utf-8";
            res.ContentLength64 = bytes.Length;
            await res.OutputStream.WriteAsync(bytes, ct);
            res.Close();
            return;
        }

        if (method == "GET" && path == "/favicon.ico")
        {
            res.StatusCode = 204;
            res.Close();
            return;
        }

        bool authed = IsAuthorized(req);

        if (method == "GET" && path == "/api/health")
        {
            JsonObject health = new()
            {
                ["ok"] = true,
                ["version"] = ServerVersion,
                ["uptimeSeconds"] = Math.Round((DateTimeOffset.UtcNow - _startedAtUtc).TotalSeconds, 1),
                ["host"] = _host,
                ["port"] = _port,
                ["isLoopback"] = _isLoopback,
                ["authRequired"] = _authToken is not null,
                ["authenticated"] = authed,
                ["wsClients"] = _wsClients.Count,
            };
            if (authed)
                health["archipelagoDir"] = _archipelagoDir;
            await WriteJsonAsync(res, 200, health);
            return;
        }

        if (!authed)
        {
            await WriteJsonAsync(res, 401, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Unauthorized. Supply the --web-token via ?token=, X-GeneralsAP-Token, or Authorization: Bearer.",
            });
            return;
        }

        if (path == "/ws")
        {
            if (!req.IsWebSocketRequest)
            {
                await WriteJsonAsync(res, 400, new JsonObject
                {
                    ["ok"] = false,
                    ["error"] = "Expected WebSocket upgrade request.",
                });
                return;
            }
            await HandleWebSocketAsync(ctx, ct);
            return;
        }

        if (method == "GET" && path == "/api/setup/status")
        {
            string? cloneRoot = req.QueryString["cloneRoot"];
            if (!string.IsNullOrWhiteSpace(cloneRoot) && !ValidateClonePathInput(cloneRoot, mustExist: false, out string? pathErr))
            {
                await WriteJsonAsync(res, 400, new JsonObject { ["ok"] = false, ["error"] = pathErr });
                return;
            }
            await HandleSetupStatusAsync(res, string.IsNullOrWhiteSpace(cloneRoot) ? null : cloneRoot.Trim());
            return;
        }

        if (method == "POST" && path == "/api/setup/prepare")
        {
            JsonObject? body = await ReadJsonBodyAsync(req, ct);
            string cloneRoot = body?["cloneRoot"]?.GetValue<string>()?.Trim() ?? "";
            if (!ValidateClonePathInput(cloneRoot, mustExist: true, out string? pathErr))
            {
                await WriteJsonAsync(res, 400, new JsonObject { ["ok"] = false, ["error"] = pathErr });
                return;
            }
            await HandleSetupPrepareAsync(res, cloneRoot);
            return;
        }

        if (method == "GET" && path == "/api/presets")
        {
            await HandleListPresetsAsync(res);
            return;
        }

        if (method == "POST" && path == "/api/presets/generate")
        {
            JsonObject? body = await ReadJsonBodyAsync(req, ct);
            await HandleGeneratePresetAsync(res, body);
            return;
        }

        if (method == "POST" && path == "/api/presets/check")
        {
            JsonObject? body = await ReadJsonBodyAsync(req, ct);
            await HandleCheckYamlAsync(res, body);
            return;
        }

        if (method == "GET" && path == "/api/state")
        {
            await WriteJsonAsync(res, 200, BuildStateSnapshot());
            return;
        }

        if (method == "POST" && path == "/api/chat")
        {
            JsonObject? body = await ReadJsonBodyAsync(req, ct);
            await HandlePostChatAsync(res, body);
            return;
        }

        if (method == "GET" && path.StartsWith("/api/map-image/", StringComparison.Ordinal))
        {
            string rawKey = path["/api/map-image/".Length..];
            await HandleMapImageAsync(res, rawKey, ct);
            return;
        }

        await WriteJsonAsync(res, 404, new JsonObject
        {
            ["ok"] = false,
            ["error"] = $"Not found: {method} {path}",
        });
    }

    private bool IsAuthorized(HttpListenerRequest req)
    {
        if (_authTokenBytes is null)
            return true;

        string? candidate = req.Headers["X-GeneralsAP-Token"];
        if (string.IsNullOrEmpty(candidate))
        {
            string? authHeader = req.Headers["Authorization"];
            if (authHeader is not null && authHeader.StartsWith("Bearer ", StringComparison.OrdinalIgnoreCase))
                candidate = authHeader["Bearer ".Length..].Trim();
        }
        if (string.IsNullOrEmpty(candidate))
            candidate = req.QueryString["token"];

        if (string.IsNullOrEmpty(candidate))
            return false;

        byte[] candidateBytes = Encoding.UTF8.GetBytes(candidate);
        return CryptographicOperations.FixedTimeEquals(candidateBytes, _authTokenBytes);
    }

    private static bool ValidateClonePathInput(string? raw, bool mustExist, out string? error)
    {
        error = null;
        if (string.IsNullOrWhiteSpace(raw))
        {
            error = "Clone path is required and must be an absolute local folder path.";
            return false;
        }
        string trimmed = raw.Trim();
        if (trimmed.Contains('\0'))
        {
            error = "Clone path contains an invalid null character.";
            return false;
        }
        if (trimmed.StartsWith(@"\\", StringComparison.Ordinal) || trimmed.StartsWith("//", StringComparison.Ordinal))
        {
            error = "Network (UNC) paths are not supported. Use a local writable drive path such as C:\\Games\\GeneralsAP.";
            return false;
        }
        string[] segments = trimmed.Split(['\\', '/'], StringSplitOptions.RemoveEmptyEntries);
        if (segments.Any(s => s == ".."))
        {
            error = "Path traversal segments ('..') are not allowed in clone paths.";
            return false;
        }
        if (!Path.IsPathFullyQualified(trimmed))
        {
            error = "Use a full absolute path such as C:\\Games\\GeneralsAP.";
            return false;
        }
        string full;
        try
        {
            full = Path.TrimEndingDirectorySeparator(Path.GetFullPath(trimmed));
        }
        catch (Exception ex) when (ex is ArgumentException or NotSupportedException or PathTooLongException)
        {
            error = $"Invalid folder path: {ex.Message}";
            return false;
        }
        if (Path.GetPathRoot(full) == full)
        {
            error = "Choose a subfolder below the drive root, such as C:\\Games\\GeneralsAP.";
            return false;
        }
        try
        {
            if (mustExist && !Directory.Exists(full))
            {
                error = $"Clone folder does not exist: {full}. Copy your retail Zero Hour 1.04 folder there first.";
                return false;
            }
            if (Directory.Exists(full) || File.Exists(full))
                PlayerCloneSetup.EnsurePlainPath(full);
        }
        catch (IOException ex)
        {
            error = ex.Message;
            return false;
        }
        return true;
    }

    private static (string Stdout, string Stderr, int ExitCode) CaptureConsole(Func<int> action)
    {
        lock (ConsoleCaptureLock)
        {
            TextWriter origOut = Console.Out;
            TextWriter origErr = Console.Error;
            using StringWriter capOut = new();
            using StringWriter capErr = new();
            try
            {
                Console.SetOut(capOut);
                Console.SetError(capErr);
                int code = action();
                return (capOut.ToString(), capErr.ToString(), code);
            }
            finally
            {
                Console.SetOut(origOut);
                Console.SetError(origErr);
            }
        }
    }

    private static async Task HandleSetupStatusAsync(HttpListenerResponse res, string? cloneRoot)
    {
        (string stdout, string stderr, int exitCode) = CaptureConsole(() => PlayerCloneSetup.CheckSetup(cloneRoot));
        JsonArray checks = [];
        JsonArray warnings = [];
        bool dotnetOk = false;
        bool vcX86Ok = false;

        foreach (string rawLine in stdout.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
        {
            string line = rawLine.Trim();
            if (line.StartsWith("[PASS] ", StringComparison.Ordinal))
            {
                string detail = line["[PASS] ".Length..];
                if (detail.StartsWith(".NET Runtime:", StringComparison.Ordinal)) dotnetOk = true;
                if (detail.StartsWith("Visual C++", StringComparison.Ordinal)) vcX86Ok = true;
                checks.Add(new JsonObject { ["status"] = "pass", ["detail"] = detail, ["remediation"] = "" });
            }
            else if (line.StartsWith("[FAIL] ", StringComparison.Ordinal))
            {
                string detail = line["[FAIL] ".Length..];
                checks.Add(new JsonObject
                {
                    ["status"] = "fail",
                    ["detail"] = detail,
                    ["remediation"] = DeriveRemediationHint(detail),
                });
            }
            else if (line.StartsWith("[WARN] ", StringComparison.Ordinal))
            {
                string detail = line["[WARN] ".Length..];
                checks.Add(new JsonObject { ["status"] = "warn", ["detail"] = detail, ["remediation"] = "" });
                warnings.Add(detail);
            }
        }
        foreach (string errLine in stderr.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
            warnings.Add(errLine.Trim());

        await WriteJsonAsync(res, 200, new JsonObject
        {
            ["ok"] = exitCode == 0,
            ["exitCode"] = exitCode,
            ["dotnetOk"] = dotnetOk,
            ["vcX86Ok"] = vcX86Ok,
            ["cloneChecked"] = !string.IsNullOrWhiteSpace(cloneRoot),
            ["cloneRoot"] = cloneRoot ?? "",
            ["message"] = exitCode == 0 ? "All checked prerequisites passed." : "One or more setup checks failed.",
            ["checks"] = checks,
            ["warnings"] = warnings,
            ["rawOutput"] = string.IsNullOrEmpty(stderr) ? stdout.TrimEnd() : $"{stdout.TrimEnd()}\n{stderr.TrimEnd()}",
        });
    }

    private static string DeriveRemediationHint(string detail)
    {
        if (detail.Contains(".NET Runtime", StringComparison.OrdinalIgnoreCase))
            return "Install Microsoft .NET 8 Runtime (x64) from dotnet.microsoft.com and restart the bridge.";
        if (detail.Contains("Visual C++", StringComparison.OrdinalIgnoreCase))
            return "Install Microsoft Visual C++ 2015-2022 Redistributable (x86) — needed even on 64-bit Windows.";
        if (detail.Contains("base Generals", StringComparison.OrdinalIgnoreCase))
            return "Select your Zero Hour folder (contains WindowZH.big), not base Generals.";
        if (detail.Contains("Overlay file", StringComparison.OrdinalIgnoreCase) || detail.Contains("AP menu page", StringComparison.OrdinalIgnoreCase))
            return "Copy the contents of payload\\Game\\ into your writable Zero Hour clone folder first.";
        if (detail.Contains("--prepare-player-clone", StringComparison.OrdinalIgnoreCase))
            return "Click 'Prepare Clone' below once the retail Zero Hour files and payload\\Game\\ overlay are in place.";
        if (detail.Contains("does not exist", StringComparison.OrdinalIgnoreCase))
            return "Create the folder and copy a retail Zero Hour 1.04 installation into it.";
        return "";
    }

    private static async Task HandleSetupPrepareAsync(HttpListenerResponse res, string cloneRoot)
    {
        try
        {
            (string stdout, string stderr, _) = CaptureConsole(() =>
            {
                PlayerCloneSetup.Prepare(cloneRoot);
                return 0;
            });
            JsonArray warnings = [];
            foreach (string line in stderr.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
                warnings.Add(line.Trim());
            string msg = stdout.Trim();
            if (msg.Length == 0) msg = "Clone prepared successfully.";
            await WriteJsonAsync(res, 200, new JsonObject
            {
                ["ok"] = true,
                ["cloneRoot"] = cloneRoot,
                ["message"] = msg,
                ["warnings"] = warnings,
                ["rawOutput"] = string.IsNullOrEmpty(stderr) ? stdout.TrimEnd() : $"{stdout.TrimEnd()}\n{stderr.TrimEnd()}",
            });
        }
        catch (Exception ex) when (ex is ArgumentException or FileNotFoundException or InvalidDataException or IOException or UnauthorizedAccessException)
        {
            int status = ex is FileNotFoundException ? 404 : ex is IOException ? 409 : 400;
            await WriteJsonAsync(res, status, new JsonObject
            {
                ["ok"] = false,
                ["cloneRoot"] = cloneRoot,
                ["error"] = ex.Message,
                ["message"] = ex.Message,
            });
        }
    }

    private static async Task HandleListPresetsAsync(HttpListenerResponse res)
    {
        JsonArray list = [];
        foreach (var p in YamlPresetHelper.Presets)
        {
            var opts = YamlPresetHelper.PresetToOptions(p);
            var est = YamlPresetHelper.EstimateCapacity(opts);
            JsonObject optsObj = new();
            foreach (var (k, v) in opts) optsObj[k] = v;
            list.Add(new JsonObject
            {
                ["id"] = p.Id,
                ["displayName"] = p.DisplayName,
                ["description"] = p.Description,
                ["options"] = optsObj,
                ["estimate"] = EstimateToJson(est),
            });
        }
        await WriteJsonAsync(res, 200, new JsonObject
        {
            ["ok"] = true,
            ["gameName"] = GameName,
            ["presets"] = list,
        });
    }

    private static async Task HandleGeneratePresetAsync(HttpListenerResponse res, JsonObject? body)
    {
        string presetId = body?["preset"]?.GetValue<string>()?.Trim() ?? "";
        var preset = YamlPresetHelper.FindPreset(presetId);
        if (preset is null)
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = $"Unknown preset '{presetId}'. Valid presets: {string.Join(", ", YamlPresetHelper.Presets.Select(p => p.Id))}",
            });
            return;
        }

        string rawPlayer = body?["player"]?.GetValue<string>()?.Trim() ?? "GeneralsPlayer";
        if (rawPlayer.Length == 0) rawPlayer = "GeneralsPlayer";
        if (rawPlayer.Length > 64 || rawPlayer.Any(c => char.IsControl(c) || c is ':' or '#' or '\n' or '\r'))
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Player name must be 1-64 characters without control characters, colons, or '#'.",
            });
            return;
        }

        Dictionary<string, string> opts = YamlPresetHelper.PresetToOptions(preset);
        bool hasOverrides = false;
        if (body?["overrides"] is JsonObject overrides)
        {
            foreach ((string key, JsonNode? valNode) in overrides)
            {
                if (!AllowedYamlOverrideKeys.Contains(key))
                {
                    await WriteJsonAsync(res, 400, new JsonObject
                    {
                        ["ok"] = false,
                        ["error"] = $"Unsupported YAML override key: '{key}'.",
                    });
                    return;
                }
                string val = valNode?.ToString().Trim() ?? "";
                if (!SafeOverrideValueRegex.IsMatch(val))
                {
                    await WriteJsonAsync(res, 400, new JsonObject
                    {
                        ["ok"] = false,
                        ["error"] = $"Invalid value for override '{key}'.",
                    });
                    return;
                }
                opts[key] = val;
                hasOverrides = true;
            }
        }

        var est = YamlPresetHelper.EstimateCapacity(opts);
        string yaml;
        if (!hasOverrides)
        {
            yaml = YamlPresetHelper.RenderYaml(preset, rawPlayer);
        }
        else
        {
            List<string> lines =
            [
                $"# GeneralsAP Curated Preset: {preset.DisplayName} ({preset.Id}) + custom overrides",
                $"# {preset.Description}",
                $"name: {rawPlayer}",
                $"game: \"{GameName}\"",
                $"{GameName}:",
            ];
            foreach ((string k, string v) in opts)
                lines.Add($"  {k}: {v}");
            yaml = string.Join("\n", lines) + "\n";
        }

        JsonObject optsJson = new();
        foreach ((string k, string v) in opts) optsJson[k] = v;

        await WriteJsonAsync(res, 200, new JsonObject
        {
            ["ok"] = true,
            ["preset"] = preset.Id,
            ["player"] = rawPlayer,
            ["options"] = optsJson,
            ["yaml"] = yaml,
            ["estimate"] = EstimateToJson(est),
        });
    }

    private static async Task HandleCheckYamlAsync(HttpListenerResponse res, JsonObject? body)
    {
        string yaml = body?["yaml"]?.GetValue<string>() ?? "";
        if (string.IsNullOrWhiteSpace(yaml))
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "YAML text is required.",
            });
            return;
        }
        if (yaml.Length > 256 * 1024)
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "YAML payload exceeds 256 KB limit.",
            });
            return;
        }

        Dictionary<string, string> opts = YamlPresetHelper.ParseYamlOptions(yaml);
        if (opts.Count == 0)
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = $"No '{GameName}' options section found in the provided YAML.",
            });
            return;
        }

        var est = YamlPresetHelper.EstimateCapacity(opts);
        JsonObject optsJson = new();
        foreach ((string k, string v) in opts) optsJson[k] = v;

        await WriteJsonAsync(res, 200, new JsonObject
        {
            ["ok"] = true,
            ["optionCount"] = opts.Count,
            ["options"] = optsJson,
            ["estimate"] = EstimateToJson(est),
        });
    }

    private static JsonObject EstimateToJson(YamlPresetHelper.CapacityEstimate est) => new()
    {
        ["estimatedLocations"] = est.EstimatedLocations,
        ["estimatedCore"] = est.EstimatedCore,
        ["estimatedOptional"] = est.EstimatedOptional,
        ["estimatedTraps"] = est.EstimatedTraps,
        ["estimatedFiller"] = est.EstimatedFiller,
        ["excess"] = est.Excess,
        ["poolOverflowWarning"] = est.PoolOverflowWarning,
        ["summary"] = est.Summary,
    };

    private async Task HandlePostChatAsync(HttpListenerResponse res, JsonObject? body)
    {
        string rawMessage = body?["message"]?.GetValue<string>() ?? "";
        string message = rawMessage.Trim();
        if (message.Length == 0)
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Chat message cannot be empty.",
            });
            return;
        }
        if (message.Length > MaxChatMessageLength)
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = $"Chat message exceeds {MaxChatMessageLength} characters.",
            });
            return;
        }
        if (message.Any(char.IsControl))
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Chat message cannot contain newlines or control characters.",
            });
            return;
        }

        DateTimeOffset now = DateTimeOffset.UtcNow;
        bool rateLimited = false;
        lock (_chatRateLock)
        {
            while (_chatTimestamps.Count > 0 && now - _chatTimestamps.Peek() > ChatRateLimitWindow)
                _chatTimestamps.Dequeue();
            if (_chatTimestamps.Count >= ChatRateLimitCount)
            {
                rateLimited = true;
            }
            else
            {
                _chatTimestamps.Enqueue(now);
            }
        }
        if (rateLimited)
        {
            await WriteJsonAsync(res, 429, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Rate limit reached. Wait a few seconds before sending more chat messages.",
            });
            return;
        }

        JsonObject record = new()
        {
            ["id"] = Guid.NewGuid().ToString("N"),
            ["timestampUtc"] = now.ToString("O"),
            ["message"] = message,
            ["isCommand"] = message.StartsWith('!'),
            ["source"] = "outbox",
        };
        string outboxPath = Path.Combine(_archipelagoDir, ChatOutboxFileName);
        AppendJsonLineAtomic(outboxPath, record);

        await WriteJsonAsync(res, 200, new JsonObject
        {
            ["ok"] = true,
            ["queued"] = record,
            ["outboxFile"] = ChatOutboxFileName,
        });
    }

    private static void AppendJsonLineAtomic(string path, JsonObject record)
    {
        string line = record.ToJsonString(JsonOptions) + "\n";
        lock (OutboxWriteLock)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            string existing = File.Exists(path) ? ReadAllTextSafe(path) : "";
            string tempPath = path + ".tmp." + Guid.NewGuid().ToString("N");
            using (FileStream fs = new(tempPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                byte[] bytes = Encoding.UTF8.GetBytes(existing + line);
                fs.Write(bytes);
                fs.Flush(flushToDisk: true);
            }
            if (File.Exists(path))
                File.Replace(tempPath, path, null);
            else
                File.Move(tempPath, path);
        }
    }

    private async Task HandleMapImageAsync(HttpListenerResponse res, string rawKey, CancellationToken ct)
    {
        string key = Uri.UnescapeDataString(rawKey).Trim();
        if (!MapKeyRegex.IsMatch(key) || !AllowedMapDirs.TryGetValue(key, out string? mapDirName))
        {
            await WriteJsonAsync(res, 400, new JsonObject
            {
                ["ok"] = false,
                ["error"] = "Invalid or disallowed map key.",
            });
            return;
        }

        string? found = FindMapImagePath(key, mapDirName);
        if (found is null)
        {
            await WriteJsonAsync(res, 404, new JsonObject
            {
                ["ok"] = false,
                ["error"] = $"No map image available for '{key}'.",
            });
            return;
        }

        byte[] pngBytes = await File.ReadAllBytesAsync(found, ct);
        res.StatusCode = 200;
        res.ContentType = "image/png";
        res.Headers["Cache-Control"] = "private, max-age=300";
        res.ContentLength64 = pngBytes.Length;
        await res.OutputStream.WriteAsync(pngBytes, ct);
        res.Close();
    }

    private string? FindMapImagePath(string allowlistedKey, string allowlistedDirName)
    {
        // Strictly constructed from allowlisted dictionary entries only.
        string direct = Path.Combine(_archipelagoDir, "maps", allowlistedKey + ".png");
        if (File.Exists(direct))
            return direct;

        string repoRoot = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", ".."));
        string dataCandidate = Path.Combine(repoRoot, "Data", "Archipelago", "maps", allowlistedDirName + ".png");
        if (File.Exists(dataCandidate))
            return dataCandidate;

        return null;
    }

    private JsonObject BuildStateSnapshot()
    {
        JsonObject? bridgeStatus = TryReadJsonObject(Path.Combine(_archipelagoDir, "Bridge-Status.json"));
        JsonObject? logicMap = TryReadJsonObject(Path.Combine(_archipelagoDir, "Logic-Map-State.json"));
        JsonObject? receivedItems = TryReadJsonObject(Path.Combine(_archipelagoDir, "Received-Items.json"));

        string connState = bridgeStatus?["state"]?.GetValue<string>() ?? "offline";
        string seedId = bridgeStatus?["seedId"]?.GetValue<string>()
            ?? logicMap?["identity"]?["seedId"]?.GetValue<string>()
            ?? "";
        string slotName = bridgeStatus?["slotName"]?.GetValue<string>()
            ?? logicMap?["identity"]?["slotName"]?.GetValue<string>()
            ?? "";

        JsonObject session = logicMap?["session"] as JsonObject ?? new JsonObject();
        JsonObject lmTotals = session["totals"] as JsonObject ?? new JsonObject();
        int medalsOwned = session["medalsOwned"] is JsonArray ma ? ma.Count : 0;
        int medalsReq = session["medalsRequiredForBoss"]?.GetValue<int>()
            ?? session["medalsRequired"]?.GetValue<int>()
            ?? 7;

        JsonObject totals = new()
        {
            ["total"] = lmTotals["total"]?.DeepClone() ?? JsonValue.Create(0),
            ["cleared"] = lmTotals["cleared"]?.DeepClone() ?? JsonValue.Create(0),
            ["confirmed"] = lmTotals["confirmed"]?.DeepClone() ?? JsonValue.Create(0),
            ["inLogic"] = lmTotals["inLogic"]?.DeepClone() ?? JsonValue.Create(0),
            ["yellow"] = lmTotals["yellow"]?.DeepClone() ?? JsonValue.Create(0),
            ["hinted"] = lmTotals["hinted"]?.DeepClone() ?? JsonValue.Create(0),
            ["medalsOwned"] = medalsOwned,
            ["medalsRequired"] = medalsReq,
            ["effectiveCash"] = session["effectiveCash"]?.DeepClone() ?? JsonValue.Create(0),
            ["hintPoints"] = session["hintPoints"]?.DeepClone() ?? JsonValue.Create(0),
            ["hintCost"] = session["hintCost"]?.DeepClone() ?? JsonValue.Create(0),
        };

        JsonObject logicSummary = new()
        {
            ["updatedAtUnixSeconds"] = logicMap?["updatedAtUnixSeconds"]?.DeepClone(),
            ["activeComfort"] = session["activeComfort"]?.DeepClone(),
            ["unitUnlockMode"] = session["unitUnlockMode"]?.DeepClone(),
            ["campCheckGranularity"] = session["campCheckGranularity"]?.DeepClone(),
            ["entryMode"] = session["entryMode"]?.DeepClone(),
            ["pairSpecificCamps"] = session["pairSpecificCamps"]?.DeepClone(),
        };

        JsonArray missions = [];
        JsonArray hintedLocations = [];
        if (logicMap?["maps"] is JsonObject mapsObj)
        {
            foreach ((string mapKey, JsonNode? mNode) in mapsObj)
            {
                if (mNode is not JsonObject mo) continue;
                JsonObject mCounts = mo["counts"] as JsonObject ?? new JsonObject();
                int mTotal = mCounts["total"]?.GetValue<int>() ?? 0;
                int mCleared = mCounts["cleared"]?.GetValue<int>() ?? 0;
                int mInLogic = mCounts["inLogic"]?.GetValue<int>() ?? 0;
                int mYellow = mCounts["yellow"]?.GetValue<int>() ?? 0;
                int mHinted = mCounts["hinted"]?.GetValue<int>() ?? 0;

                string vSt = mo["victoryStatus"]?.GetValue<string>() ?? "unchecked";
                bool mClearedFlag = vSt is "confirmed" or "saved";
                bool entryAllowed = mo["entryAllowed"]?.GetValue<bool>() ?? false;
                string mState = mClearedFlag
                    ? "green"
                    : mInLogic > 0
                        ? "green"
                        : mYellow > 0
                            ? "yellow"
                            : entryAllowed
                                ? "yellow"
                                : "red";

                if (mo["victoryHint"] is JsonObject mvHint)
                {
                    hintedLocations.Add(BuildHintRow(mapKey, "Mission Victory", mvHint, vSt));
                }

                JsonArray campsOut = [];
                if (mo["camps"] is JsonArray campsArr)
                {
                    int idx = 0;
                    foreach (JsonNode? cNode in campsArr)
                    {
                        idx++;
                        if (cNode is not JsonObject co) continue;
                        string tier = co["tier"]?.GetValue<string>() ?? "";
                        string cState = co["logicState"]?.GetValue<string>()
                            ?? co["state"]?.GetValue<string>()
                            ?? "red";
                        string cLabel = co["displayName"]?.GetValue<string>() ?? $"Camp {idx}";
                        int cTotal = co["total"]?.GetValue<int>() ?? 0;
                        int cSaved = co["saved"]?.GetValue<int>() ?? 0;
                        bool cCleared = (cTotal > 0 && cSaved >= cTotal)
                            || (co["clearStatus"]?.GetValue<string>() is "confirmed" or "saved");
                        bool cHinted = (co["hinted"]?.GetValue<int>() ?? 0) > 0;

                        if (co["clearHint"] is JsonObject clHint)
                        {
                            cHinted = true;
                            string clSt = co["clearStatus"]?.GetValue<string>() ?? "unchecked";
                            hintedLocations.Add(BuildHintRow(mapKey, cLabel, clHint, clSt));
                        }

                        if (co["units"] is JsonArray units)
                        {
                            foreach (JsonNode? uNode in units)
                            {
                                if (uNode is not JsonObject uo) continue;
                                if (uo["hint"] is JsonObject uHint)
                                {
                                    cHinted = true;
                                    string uSt = uo["status"]?.GetValue<string>() ?? "unchecked";
                                    string uLabel = uo["displayName"]?.GetValue<string>() ?? uo["template"]?.GetValue<string>() ?? "Unit";
                                    hintedLocations.Add(BuildHintRow(mapKey, $"{cLabel}: {uLabel}", uHint, uSt));
                                }
                            }
                        }

                        string shortTier = tier.Length > 0 ? tier[..1].ToUpperInvariant() + idx : $"C{idx}";
                        campsOut.Add(new JsonObject
                        {
                            ["shortLabel"] = shortTier,
                            ["label"] = cLabel,
                            ["tier"] = tier,
                            ["state"] = cState,
                            ["cleared"] = cCleared,
                            ["hinted"] = cHinted,
                        });
                    }
                }

                if (mo["techBuildings"] is JsonArray techBuildings)
                {
                    foreach (JsonNode? bNode in techBuildings)
                    {
                        if (bNode is not JsonObject bo) continue;
                        if (bo["hint"] is JsonObject bHint)
                        {
                            string bSt = bo["status"]?.GetValue<string>() ?? "unchecked";
                            string bLabel = bo["label"]?.GetValue<string>() ?? "Tech Building";
                            hintedLocations.Add(BuildHintRow(mapKey, bLabel, bHint, bSt));
                        }
                    }
                }

                missions.Add(new JsonObject
                {
                    ["mapKey"] = mapKey,
                    ["displayName"] = mo["label"]?.GetValue<string>() ?? MapDisplayNames.GetValueOrDefault(mapKey, mapKey),
                    ["state"] = mState,
                    ["cleared"] = mClearedFlag,
                    ["entryAllowed"] = entryAllowed,
                    ["entryReason"] = mo["entryReason"]?.GetValue<string>() ?? "",
                    ["totalCount"] = mTotal,
                    ["clearedCount"] = mCleared,
                    ["inLogicCount"] = mInLogic,
                    ["hintedCount"] = mHinted,
                    ["camps"] = campsOut,
                });
            }
        }

        JsonArray checkFeed = ReadJsonlTailFiltered(
            Path.Combine(_archipelagoDir, "Bridge-Events.jsonl"),
            50,
            obj =>
            {
                string evName = obj["event"]?.GetValue<string>() ?? "event";
                if (IsInternalNoiseEvent(evName))
                    return null;
                return new JsonObject
                {
                    ["timestampUtc"] = obj["timestampUtc"]?.DeepClone() ?? JsonValue.Create(""),
                    ["event"] = evName,
                    ["summary"] = FormatFeedEventSummary(evName, obj),
                };
            });

        List<JsonObject> chatCombined = [];
        foreach (var node in ReadJsonlTail(Path.Combine(_archipelagoDir, ChatLogFileName), 30, o => (JsonObject)o.DeepClone()))
        {
            if (node is JsonObject co)
            {
                co["source"] ??= "ap";
                chatCombined.Add(co);
            }
        }
        foreach (var node in ReadJsonlTail(Path.Combine(_archipelagoDir, ChatOutboxFileName), 30, o => (JsonObject)o.DeepClone()))
        {
            if (node is JsonObject co)
            {
                co["source"] = "outbox";
                chatCombined.Add(co);
            }
        }
        JsonArray chatLines = new(chatCombined
            .OrderByDescending(x => x["timestampUtc"]?.GetValue<string>() ?? "", StringComparer.Ordinal)
            .Take(40)
            .Select(x => x.DeepClone())
            .ToArray());

        JsonArray recentItems = [];
        if (receivedItems?["items"] is JsonArray itemsArr)
        {
            foreach (JsonNode? itemNode in itemsArr.Skip(Math.Max(0, itemsArr.Count - 25)).Reverse())
                recentItems.Add(itemNode?.DeepClone());
        }

        return new JsonObject
        {
            ["ok"] = true,
            ["updatedAtUtc"] = DateTimeOffset.UtcNow.ToString("O"),
            ["connectionState"] = connState,
            ["seedId"] = seedId,
            ["slotName"] = slotName,
            ["totals"] = totals,
            ["logicSummary"] = logicSummary,
            ["missions"] = missions,
            ["hintedLocations"] = hintedLocations,
            ["checkFeed"] = checkFeed,
            ["chatLines"] = chatLines,
            ["recentItems"] = recentItems,
            ["bridgeStatus"] = bridgeStatus,
        };
    }

    private static JsonObject BuildHintRow(string mapKey, string label, JsonObject hint, string status) => new()
    {
        ["mapKey"] = mapKey,
        ["label"] = label,
        ["itemName"] = hint["itemName"]?.GetValue<string>() ?? "Unknown Item",
        ["receivingPlayer"] = hint["receivingPlayer"]?.GetValue<string>() ?? "",
        ["flags"] = hint["flags"]?.DeepClone() ?? JsonValue.Create(0),
        ["found"] = hint["found"]?.GetValue<bool>() == true || status is "confirmed" or "saved",
    };

    private static JsonObject? TryReadJsonObject(string path)
    {
        if (!File.Exists(path)) return null;
        try
        {
            string text = ReadAllTextSafe(path);
            return JsonNode.Parse(text) as JsonObject;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            return null;
        }
    }

    private static bool IsInternalNoiseEvent(string evName) => evName is
        "network_cycle_merged" or "network_cycle_ready" or "cycle_merged" or "cycle_ready";

    private static string FormatFeedEventSummary(string evName, JsonObject obj) => evName switch
    {
        "item_received" => $"Received: {obj["itemName"]?.GetValue<string>() ?? "item"}",
        "check_sent" or "location_checked" => $"Check Sent: {obj["locationName"]?.GetValue<string>() ?? obj["checkKey"]?.GetValue<string>() ?? obj["locationId"]?.ToString() ?? "location"}",
        "victory_sent" => "Victory Sent to Archipelago!",
        "hint_received" => $"Hint: {obj["itemName"]?.GetValue<string>() ?? "item"}",
        _ => evName.Replace('_', ' '),
    };

    private static JsonArray ReadJsonlTail(string path, int maxLines, Func<JsonObject, JsonObject> transform) =>
        ReadJsonlTailFiltered(path, maxLines, obj => transform(obj));

    private static JsonArray ReadJsonlTailFiltered(string path, int maxLines, Func<JsonObject, JsonObject?> transform)
    {
        JsonArray result = [];
        if (!File.Exists(path)) return result;
        try
        {
            string text = ReadAllTextSafe(path);
            string[] lines = text.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries);
            foreach (string line in lines.Reverse())
            {
                if (result.Count >= maxLines)
                    break;
                try
                {
                    if (JsonNode.Parse(line) is JsonObject obj)
                    {
                        JsonObject? mapped = transform(obj);
                        if (mapped is not null)
                            result.Add(mapped);
                    }
                }
                catch (JsonException)
                {
                    // Skip partial/corrupt trailing line safely.
                }
            }
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            // Keep dashboard alive if bridge momentarily replaces the file.
        }
        return result;
    }

    private static string ReadAllTextSafe(string path)
    {
        using FileStream fs = new(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        using StreamReader sr = new(fs, Encoding.UTF8);
        return sr.ReadToEnd();
    }

    private async Task HandleWebSocketAsync(HttpListenerContext ctx, CancellationToken ct)
    {
        HttpListenerWebSocketContext wsCtx = await ctx.AcceptWebSocketAsync(subProtocol: null);
        WebSocket ws = wsCtx.WebSocket;
        Guid id = Guid.NewGuid();
        _wsClients[id] = ws;

        try
        {
            JsonObject snapshotFrame = new()
            {
                ["type"] = "snapshot",
                ["timestampUtc"] = DateTimeOffset.UtcNow.ToString("O"),
                ["state"] = BuildStateSnapshot(),
            };
            await SendWsTextAsync(ws, snapshotFrame.ToJsonString(JsonOptions), ct);

            byte[] buffer = new byte[1024];
            while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
            {
                WebSocketReceiveResult result = await ws.ReceiveAsync(buffer, ct);
                if (result.MessageType == WebSocketMessageType.Close)
                    break;
            }
        }
        catch (Exception ex) when (ct.IsCancellationRequested || ex is OperationCanceledException or WebSocketException or IOException)
        {
            // Client disconnected or server shutting down.
        }
        finally
        {
            _wsClients.TryRemove(id, out _);
            await CloseWebSocketQuietlyAsync(ws);
        }
    }

    private static async Task SendWsTextAsync(WebSocket ws, string text, CancellationToken ct)
    {
        if (ws.State != WebSocketState.Open) return;
        byte[] bytes = Encoding.UTF8.GetBytes(text);
        await ws.SendAsync(bytes, WebSocketMessageType.Text, endOfMessage: true, ct);
    }

    private static async Task CloseWebSocketQuietlyAsync(WebSocket ws)
    {
        try
        {
            if (ws.State is WebSocketState.Open or WebSocketState.CloseReceived)
            {
                using CancellationTokenSource cts = new(TimeSpan.FromSeconds(1));
                await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "shutdown", cts.Token);
            }
        }
        catch
        {
            // Best-effort close.
        }
        finally
        {
            ws.Dispose();
        }
    }

    private async Task WatchStateLoopAsync(CancellationToken ct)
    {
        Dictionary<string, string> lastStamps = ComputeFileStamps();
        while (!ct.IsCancellationRequested)
        {
            try
            {
                await Task.Delay(400, ct);
            }
            catch (OperationCanceledException)
            {
                break;
            }

            if (_wsClients.IsEmpty)
            {
                lastStamps = ComputeFileStamps();
                continue;
            }

            Dictionary<string, string> current = ComputeFileStamps();
            List<string> changed = [];
            foreach (string file in WatchedStateFiles)
            {
                if (lastStamps.GetValueOrDefault(file, "") != current.GetValueOrDefault(file, ""))
                    changed.Add(file);
            }

            if (changed.Count == 0)
                continue;

            // Bounded debounce so rapid multi-file bridge writes collapse into one delta push.
            try
            {
                await Task.Delay(250, ct);
            }
            catch (OperationCanceledException)
            {
                break;
            }
            lastStamps = ComputeFileStamps();

            JsonObject deltaFrame = new()
            {
                ["type"] = "delta",
                ["timestampUtc"] = DateTimeOffset.UtcNow.ToString("O"),
                ["changedFiles"] = new JsonArray(changed.Select(f => (JsonNode)f).ToArray()),
                ["state"] = BuildStateSnapshot(),
            };
            string payload = deltaFrame.ToJsonString(JsonOptions);

            foreach ((Guid id, WebSocket ws) in _wsClients.ToArray())
            {
                try
                {
                    if (ws.State != WebSocketState.Open)
                    {
                        _wsClients.TryRemove(id, out _);
                        ws.Dispose();
                        continue;
                    }
                    await SendWsTextAsync(ws, payload, ct);
                }
                catch
                {
                    _wsClients.TryRemove(id, out _);
                    await CloseWebSocketQuietlyAsync(ws);
                }
            }
        }
    }

    private Dictionary<string, string> ComputeFileStamps()
    {
        Dictionary<string, string> stamps = new(StringComparer.Ordinal);
        foreach (string file in WatchedStateFiles)
        {
            string full = Path.Combine(_archipelagoDir, file);
            try
            {
                if (File.Exists(full))
                {
                    FileInfo fi = new(full);
                    stamps[file] = $"{fi.LastWriteTimeUtc.Ticks}:{fi.Length}";
                }
                else
                {
                    stamps[file] = "";
                }
            }
            catch (IOException)
            {
                stamps[file] = "";
            }
        }
        return stamps;
    }

    private static async Task<JsonObject?> ReadJsonBodyAsync(HttpListenerRequest req, CancellationToken ct)
    {
        if (!req.HasEntityBody)
            return null;
        if (req.ContentLength64 > MaxRequestBodyBytes)
            throw new InvalidDataException($"Request body exceeds {MaxRequestBodyBytes} bytes.");

        using MemoryStream ms = new();
        byte[] buffer = new byte[4096];
        int total = 0;
        while (true)
        {
            int read = await req.InputStream.ReadAsync(buffer, ct);
            if (read <= 0) break;
            total += read;
            if (total > MaxRequestBodyBytes)
                throw new InvalidDataException($"Request body exceeds {MaxRequestBodyBytes} bytes.");
            ms.Write(buffer, 0, read);
        }
        string text = Encoding.UTF8.GetString(ms.ToArray());
        if (string.IsNullOrWhiteSpace(text))
            return null;
        try
        {
            return JsonNode.Parse(text) as JsonObject;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private static async Task WriteJsonAsync(HttpListenerResponse res, int statusCode, JsonObject payload)
    {
        byte[] bytes = Encoding.UTF8.GetBytes(payload.ToJsonString(JsonOptions));
        res.StatusCode = statusCode;
        res.ContentType = "application/json; charset=utf-8";
        res.Headers["Cache-Control"] = "no-store";
        res.ContentLength64 = bytes.Length;
        await res.OutputStream.WriteAsync(bytes);
        res.Close();
    }

    private static void TryCloseResponse(HttpListenerResponse res)
    {
        try { res.Close(); } catch { }
    }
}
