namespace GeneralsAP.Bridge.WebUi;

internal static class CompanionDashboardHtml
{
    public const string Page = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0d1117">
<title>GeneralsAP Companion</title>
<style>
  :root {
    --bg: #0b0f14;
    --bg-elev: #121821;
    --bg-card: #161e29;
    --bg-input: #0e141c;
    --border: #263244;
    --text: #e6edf3;
    --text-dim: #9aa7b8;
    --accent: #3fb9a8;
    --accent-soft: rgba(63, 185, 168, 0.16);
    --amber: #e3a83d;
    --amber-soft: rgba(227, 168, 61, 0.16);
    --red: #e5534b;
    --red-soft: rgba(229, 83, 75, 0.16);
    --green: #46c26f;
    --green-soft: rgba(70, 194, 111, 0.16);
    --blue: #58a6ff;
    --blue-soft: rgba(88, 166, 255, 0.16);
    --radius: 12px;
    --mono: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", Menlo, monospace;
    --sans: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    font-size: 15px;
    line-height: 1.45;
    -webkit-font-smoothing: antialiased;
  }
  body { min-height: 100vh; display: flex; flex-direction: column; }

  header {
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(11, 15, 20, 0.94);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
    padding: 10px 16px;
  }
  .header-inner {
    max-width: 1360px;
    margin: 0 auto;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 16px;
    justify-content: space-between;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    letter-spacing: 0.02em;
    font-size: 16px;
  }
  .brand-badge {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--amber);
    box-shadow: 0 0 8px var(--amber);
    flex-shrink: 0;
  }
  .brand-badge.connected { background: var(--green); box-shadow: 0 0 8px var(--green); }
  .brand-badge.offline { background: var(--red); box-shadow: 0 0 8px var(--red); }

  .conn-pills {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 12px;
  }
  .pill {
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--bg-elev);
    color: var(--text-dim);
    white-space: nowrap;
  }
  .pill.ok { border-color: rgba(70,194,111,0.45); color: var(--green); background: var(--green-soft); }
  .pill.warn { border-color: rgba(227,168,61,0.45); color: var(--amber); background: var(--amber-soft); }
  .pill.err { border-color: rgba(229,83,75,0.45); color: var(--red); background: var(--red-soft); }
  .pill.info { border-color: rgba(88,166,255,0.45); color: var(--blue); background: var(--blue-soft); }
  .pill-seed {
    max-width: 240px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    display: inline-block;
    vertical-align: middle;
  }

  nav.tabs {
    display: flex;
    gap: 6px;
    max-width: 1360px;
    margin: 10px auto 0;
  }
  .tab-btn {
    flex: 1 1 auto;
    max-width: 220px;
    padding: 10px 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-elev);
    color: var(--text-dim);
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.15s, color 0.15s, border-color 0.15s;
  }
  .tab-btn:hover { color: var(--text); border-color: #3a4c66; }
  .tab-btn.active {
    background: var(--accent-soft);
    border-color: var(--accent);
    color: var(--text);
  }

  main {
    flex: 1;
    width: 100%;
    max-width: 1360px;
    margin: 0 auto;
    padding: 16px;
  }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  .banner {
    display: none;
    margin-bottom: 14px;
    padding: 10px 14px;
    border-radius: var(--radius);
    border: 1px solid rgba(227,168,61,0.5);
    background: var(--amber-soft);
    color: #f6d58e;
    font-size: 13px;
  }
  .banner.show { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; justify-content: space-between; }

  .stats-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
    gap: 10px;
    margin-bottom: 16px;
  }
  .stat-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 14px;
  }
  .stat-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-dim); }
  .stat-value { font-size: 22px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }

  .grid-2 {
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }
  .stack { display: flex; flex-direction: column; gap: 16px; }

  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 14px 16px;
  }
  .card h2 {
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .muted { color: var(--text-dim); font-size: 13px; }
  .mono { font-family: var(--mono); }

  .missions-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    gap: 10px;
  }
  .mission-tile {
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--bg-elev);
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .mission-tile.state-green { border-color: rgba(70,194,111,0.5); }
  .mission-tile.state-yellow { border-color: rgba(227,168,61,0.55); }
  .mission-tile.state-red { border-color: rgba(229,83,75,0.4); }
  .mission-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
  .mission-name { font-weight: 700; font-size: 14px; }
  .state-dot {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
    text-transform: uppercase;
  }
  .state-dot.green { background: var(--green-soft); color: var(--green); }
  .state-dot.yellow { background: var(--amber-soft); color: var(--amber); }
  .state-dot.red { background: var(--red-soft); color: var(--red); }
  .state-dot.cleared { background: var(--blue-soft); color: var(--blue); }
  .camp-dots { display: flex; flex-wrap: wrap; gap: 4px; }
  .camp-pip {
    font-size: 11px;
    padding: 2px 6px;
    border-radius: 6px;
    border: 1px solid var(--border);
    color: var(--text-dim);
    background: var(--bg-input);
  }
  .camp-pip.green { color: var(--green); border-color: rgba(70,194,111,0.4); }
  .camp-pip.yellow { color: var(--amber); border-color: rgba(227,168,61,0.4); }
  .camp-pip.cleared { color: var(--blue); border-color: rgba(88,166,255,0.45); }
  .camp-pip.hinted { box-shadow: inset 0 0 0 1px var(--amber); }

  .feed-list {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 290px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .feed-item {
    border: 1px solid var(--border);
    background: var(--bg-elev);
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 13px;
  }
  .feed-item-top { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
  .feed-time { color: var(--text-dim); font-size: 11px; font-family: var(--mono); white-space: nowrap; }

  .chat-form {
    display: flex;
    gap: 8px;
    margin-top: 10px;
  }
  input[type="text"], input[type="password"], input[type="number"], select, textarea {
    width: 100%;
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--bg-input);
    color: var(--text);
    font-family: inherit;
    font-size: 14px;
  }
  textarea { font-family: var(--mono); font-size: 12.5px; line-height: 1.45; resize: vertical; }
  button.primary, button.secondary {
    padding: 10px 14px;
    border-radius: 8px;
    font-weight: 600;
    font-size: 14px;
    cursor: pointer;
    border: 1px solid transparent;
    white-space: nowrap;
  }
  button.primary { background: var(--accent); color: #06211d; }
  button.primary:hover { filter: brightness(1.07); }
  button.secondary { background: var(--bg-elev); border-color: var(--border); color: var(--text); }
  button.secondary:hover { border-color: #3d5270; }
  button:disabled { opacity: 0.55; cursor: not-allowed; }

  .preset-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 10px;
    margin-bottom: 14px;
  }
  .preset-card {
    text-align: left;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--bg-elev);
    color: var(--text);
    padding: 12px;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .preset-card:hover { border-color: #3f5574; }
  .preset-card.selected { border-color: var(--accent); background: var(--accent-soft); }
  .preset-title { font-weight: 700; font-size: 14px; }

  .meter-wrap { margin: 12px 0; }
  .meter-track {
    height: 12px;
    border-radius: 999px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    overflow: hidden;
  }
  .meter-fill {
    height: 100%;
    width: 0%;
    background: var(--green);
    transition: width 0.2s, background 0.2s;
  }
  .meter-fill.warn { background: var(--amber); }
  .meter-fill.over { background: var(--red); }

  .form-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 10px;
    margin-bottom: 12px;
  }
  label.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-dim); }
  .btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }

  .check-list { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
  .check-row {
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--bg-elev);
    padding: 10px 12px;
    display: flex;
    align-items: flex-start;
    gap: 10px;
  }
  .check-row.pass { border-color: rgba(70,194,111,0.45); }
  .check-row.fail { border-color: rgba(229,83,75,0.5); }
  .check-row.warn { border-color: rgba(227,168,61,0.5); }
  .check-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 6px;
    flex-shrink: 0;
  }
  .check-badge.pass { background: var(--green-soft); color: var(--green); }
  .check-badge.fail { background: var(--red-soft); color: var(--red); }
  .check-badge.warn { background: var(--amber-soft); color: var(--amber); }

  pre.raw-log {
    margin: 10px 0 0;
    padding: 10px;
    border-radius: 8px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    font-family: var(--mono);
    font-size: 12px;
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 240px;
    overflow-y: auto;
  }

  .map-preview-img {
    width: 100%;
    max-height: 220px;
    object-fit: cover;
    border-radius: 8px;
    border: 1px solid var(--border);
    display: none;
    margin-top: 8px;
  }
  .map-preview-img.show { display: block; }

  @media (max-width: 900px) {
    .grid-2 { grid-template-columns: 1fr; }
    header { padding: 10px 12px; }
    main { padding: 12px; }
    .tab-btn { font-size: 13px; padding: 10px 8px; max-width: none; }
    .stats-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .pill-seed { max-width: 170px; }
    .chat-form { flex-direction: column; }
    .chat-form button { width: 100%; }
  }
</style>
</head>
<body>
<header>
  <div class="header-inner">
    <div class="brand">
      <span id="connDot" class="brand-badge"></span>
      <span>GeneralsAP Companion</span>
    </div>
    <div class="conn-pills">
      <span id="pillBridge" class="pill">Bridge: offline</span>
      <span id="pillWs" class="pill">WS: connecting</span>
      <span id="pillSeed" class="pill">No seed loaded</span>
    </div>
  </div>
  <nav class="tabs" role="tablist">
    <button class="tab-btn active" data-tab="mirror" role="tab" aria-selected="true">Live Mirror</button>
    <button class="tab-btn" data-tab="yaml" role="tab" aria-selected="false">YAML Builder</button>
    <button class="tab-btn" data-tab="setup" role="tab" aria-selected="false">Setup Wizard</button>
  </nav>
</header>

<main>
  <div id="authBanner" class="banner">
    <span><strong>Access token required</strong> for this companion server.</span>
    <span style="display:flex;gap:8px;align-items:center;flex:1;max-width:360px;">
      <input id="tokenInput" type="password" placeholder="Enter --web-token">
      <button id="tokenSaveBtn" class="primary" type="button">Unlock</button>
    </span>
  </div>

  <!-- LIVE MIRROR -->
  <section id="tab-mirror" class="tab-panel active">
    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-label">Cleared</div>
        <div class="stat-value" id="statCleared">0 / 0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">In Logic</div>
        <div class="stat-value" id="statInLogic" style="color:var(--green)">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Hinted</div>
        <div class="stat-value" id="statHinted" style="color:var(--amber)">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Medals</div>
        <div class="stat-value" id="statMedals">0 / 7</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Cash Floor</div>
        <div class="stat-value" id="statCash">$0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Hint Pts</div>
        <div class="stat-value" id="statHintPts">0</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="stack">
        <div class="card">
          <h2>
            <span>Logic Map Missions</span>
            <span class="muted" id="logicMetaLabel">Waiting for Logic-Map-State.json</span>
          </h2>
          <div id="missionsGrid" class="missions-grid">
            <div class="muted">No live mission state yet. Start the bridge or run a local cycle to populate.</div>
          </div>
          <img id="mapPreviewImg" class="map-preview-img" alt="Map preview">
        </div>

        <div class="card">
          <h2>
            <span>Hinted Locations</span>
            <span class="muted" id="hintedCountLabel">0 active</span>
          </h2>
          <ul id="hintedList" class="feed-list">
            <li class="muted">No hinted locations yet.</li>
          </ul>
        </div>
      </div>

      <div class="stack">
        <div class="card">
          <h2>
            <span>AP Chat &amp; !hint Outbox</span>
            <span class="muted" id="chatStatus"></span>
          </h2>
          <ul id="chatList" class="feed-list" style="max-height:220px;">
            <li class="muted">Queue AP chat or <code>!hint</code> commands below.</li>
          </ul>
          <form id="chatForm" class="chat-form">
            <input id="chatInput" type="text" maxlength="500" placeholder="!hint Tank General Medal or chat message..." autocomplete="off">
            <button id="chatSendBtn" class="primary" type="submit">Send</button>
          </form>
        </div>

        <div class="card">
          <h2>
            <span>Check &amp; Event Feed</span>
            <span class="muted" id="feedCountLabel">0 events</span>
          </h2>
          <ul id="feedList" class="feed-list">
            <li class="muted">No bridge events recorded yet.</li>
          </ul>
        </div>
      </div>
    </div>
  </section>

  <!-- YAML BUILDER -->
  <section id="tab-yaml" class="tab-panel">
    <div class="card">
      <h2>
        <span>Curated Presets</span>
        <span class="muted">AP 0.6.7 Zero Hour</span>
      </h2>
      <div id="presetGrid" class="preset-grid">
        <div class="muted">Loading presets...</div>
      </div>

      <div class="form-grid">
        <label class="field">Player Slot Name
          <input id="yamlPlayer" type="text" value="GeneralsPlayer" maxlength="64">
        </label>
        <label class="field">Camps per Mission (6–9)
          <input id="optCamps" type="number" min="6" max="9" value="7">
        </label>
        <label class="field">Camp Granularity
          <select id="optGranularity">
            <option value="auto">auto</option>
            <option value="per_unit">per_unit</option>
            <option value="per_camp">per_camp</option>
          </select>
        </label>
        <label class="field">Medals for Boss (1–7)
          <input id="optMedals" type="number" min="1" max="7" value="7">
        </label>
        <label class="field">Logic Comfort
          <select id="optComfort">
            <option value="comfortable">comfortable</option>
            <option value="standard" selected>standard</option>
            <option value="tight">tight</option>
          </select>
        </label>
        <label class="field">Trap Percent (0–10%)
          <input id="optTraps" type="number" min="0" max="10" value="0">
        </label>
      </div>

      <div class="meter-wrap">
        <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px;">
          <span id="overflowLabel">Pool capacity estimate</span>
          <span id="overflowNumbers" class="mono muted">-</span>
        </div>
        <div class="meter-track"><div id="overflowBar" class="meter-fill"></div></div>
      </div>

      <div class="btn-row">
        <button id="yamlGenerateBtn" class="primary" type="button">Generate YAML</button>
        <button id="yamlCheckBtn" class="secondary" type="button">Check YAML</button>
        <button id="yamlCopyBtn" class="secondary" type="button">Copy</button>
        <button id="yamlDownloadBtn" class="secondary" type="button">Download .yaml</button>
      </div>
      <div id="yamlNotice" class="muted" style="margin-top:8px;"></div>
      <textarea id="yamlOutput" rows="16" spellcheck="false" style="margin-top:10px;" placeholder="Select a preset and click Generate YAML, or paste YAML here to check capacity."></textarea>
    </div>
  </section>

  <!-- SETUP WIZARD -->
  <section id="tab-setup" class="tab-panel">
    <div class="card">
      <h2>
        <span>First-Run Setup Preflight</span>
        <span class="muted">--check-setup &amp; clone prepare</span>
      </h2>
      <p class="muted" style="margin-top:0;">
        Verify .NET 8 x64, VC++ 2015–2022 Redistributable (x86), and an optional writable Zero Hour 1.04 clone folder.
      </p>
      <div class="form-grid" style="grid-template-columns:minmax(0,1fr);">
        <label class="field">Zero Hour Clone Folder (optional for preflight, required for Prepare)
          <input id="cloneRootInput" type="text" placeholder="e.g. C:\Games\GeneralsAP">
        </label>
      </div>
      <div class="btn-row">
        <button id="setupCheckBtn" class="primary" type="button">Run Setup Check</button>
        <button id="setupPrepareBtn" class="secondary" type="button">Prepare Clone</button>
      </div>
      <div id="setupSummary" class="muted" style="margin-top:10px;"></div>
      <div id="setupChecks" class="check-list"></div>
      <pre id="setupRaw" class="raw-log" style="display:none;"></pre>
    </div>
  </section>
</main>

<script>
(() => {
  const params = new URLSearchParams(location.search);
  let authToken = params.get("token") || localStorage.getItem("gap_web_token") || "";
  if (params.get("token")) {
    localStorage.setItem("gap_web_token", authToken);
  }

  let ws = null;
  let wsRetryMs = 1000;
  let presets = [];
  let selectedPresetId = null;

  const $ = (id) => document.getElementById(id);

  function apiHeaders(extra = {}) {
    const h = Object.assign({}, extra);
    if (authToken) h["X-GeneralsAP-Token"] = authToken;
    return h;
  }

  async function apiFetch(path, opts = {}) {
    const res = await fetch(path, Object.assign({}, opts, { headers: apiHeaders(opts.headers) }));
    if (res.status === 401) {
      $("authBanner").classList.add("show");
      throw new Error("Token required (401). Enter the --web-token above.");
    }
    $("authBanner").classList.remove("show");
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text }; }
    if (!res.ok) throw new Error(data.error || data.message || `HTTP ${res.status}`);
    return data;
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function shortTime(ts) {
    if (!ts) return "";
    const d = new Date(ts);
    if (Number.isNaN(d.getTime())) return String(ts).slice(11, 19);
    return d.toLocaleTimeString([], { hour12: false });
  }

  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) => {
        const on = b.dataset.tab === target;
        b.classList.toggle("active", on);
        b.setAttribute("aria-selected", String(on));
      });
      document.querySelectorAll(".tab-panel").forEach((p) => {
        p.classList.toggle("active", p.id === "tab-" + target);
      });
      if (target === "yaml" && presets.length === 0) loadPresets();
    });
  });

  $("tokenSaveBtn").addEventListener("click", () => {
    authToken = $("tokenInput").value.trim();
    if (authToken) localStorage.setItem("gap_web_token", authToken);
    else localStorage.removeItem("gap_web_token");
    $("authBanner").classList.remove("show");
    loadState();
    loadPresets();
    connectWs();
  });

  function renderState(s) {
    if (!s) return;
    const connState = s.connectionState || "offline";
    const dot = $("connDot");
    dot.className = "brand-badge " + (connState === "connected" ? "connected" : connState === "offline" || connState === "error" ? "offline" : "");

    const pb = $("pillBridge");
    pb.textContent = "Bridge: " + connState;
    pb.className = "pill " + (connState === "connected" ? "ok" : connState === "syncing" || connState === "connecting" || connState === "reconnecting" ? "warn" : "err");

    const seed = s.seedId || "";
    const slot = s.slotName || "";
    const ps = $("pillSeed");
    ps.textContent = seed ? `${slot || "Slot"} (${seed})` : "No seed loaded";
    ps.title = seed ? `Slot: ${slot || "Slot"} | Seed: ${seed}` : "";
    ps.className = "pill pill-seed" + (seed ? " info" : "");

    const t = s.totals || {};
    $("statCleared").textContent = `${t.cleared ?? 0} / ${t.total ?? 0}`;
    $("statInLogic").textContent = `${t.inLogic ?? 0}`;
    $("statHinted").textContent = `${t.hinted ?? 0}`;
    $("statMedals").textContent = `${t.medalsOwned ?? 0} / ${t.medalsRequired ?? 7}`;
    $("statCash").textContent = `$${Number(t.effectiveCash ?? 0).toLocaleString()}`;
    $("statHintPts").textContent = `${t.hintPoints ?? 0}${t.hintCost ? ` / ${t.hintCost}` : ""}`;

    const meta = s.logicSummary || {};
    $("logicMetaLabel").textContent = meta.updatedAtUnixSeconds
      ? `${meta.activeComfort || "standard"} · ${meta.campCheckGranularity || "per_unit"}`
      : "Waiting for Logic-Map-State.json";

    const missions = Array.isArray(s.missions) ? s.missions : [];
    const mg = $("missionsGrid");
    if (missions.length === 0) {
      mg.innerHTML = `<div class="muted">No live mission state yet. Start the bridge or run a local cycle to populate.</div>`;
    } else {
      mg.innerHTML = missions.map((m) => {
        const st = m.state || "red";
        const camps = Array.isArray(m.camps) ? m.camps : [];
        const campHtml = camps.length
          ? `<div class="camp-dots">${camps.map((c) => {
              const cls = c.cleared ? "cleared" : (c.state === "green" ? "green" : c.state === "yellow" ? "yellow" : "");
              const hcls = c.hinted ? " hinted" : "";
              return `<span class="camp-pip ${cls}${hcls}" title="${escapeHtml(c.label || c.tier || "")}">${escapeHtml(c.shortLabel || c.tier || "?")}</span>`;
            }).join("")}</div>`
          : `<span class="muted" style="font-size:12px;">${m.cleared ? "Cleared" : "No camp pins"}</span>`;
        return `<div class="mission-tile state-${escapeHtml(st)}" data-mapkey="${escapeHtml(m.mapKey)}">
          <div class="mission-top">
            <span class="mission-name">${escapeHtml(m.displayName || m.mapKey)}</span>
            <span class="state-dot ${escapeHtml(m.cleared ? "cleared" : st)}">${escapeHtml(m.cleared ? "cleared" : st)}</span>
          </div>
          <div class="muted" style="font-size:12px;">${m.clearedCount ?? 0}/${m.totalCount ?? 0} checks${m.hintedCount ? ` · ${m.hintedCount} hinted` : ""}</div>
          ${campHtml}
        </div>`;
      }).join("");
      mg.querySelectorAll(".mission-tile[data-mapkey]").forEach((tile) => {
        tile.addEventListener("click", () => tryShowMapPreview(tile.dataset.mapkey));
      });
    }

    const hinted = Array.isArray(s.hintedLocations) ? s.hintedLocations : [];
    $("hintedCountLabel").textContent = `${hinted.length} active`;
    $("hintedList").innerHTML = hinted.length === 0
      ? `<li class="muted">No hinted locations yet.</li>`
      : hinted.map((h) => `<li class="feed-item">
          <div class="feed-item-top">
            <strong>${escapeHtml(h.itemName || "Hint")}</strong>
            <span class="pill ${h.found ? "ok" : "warn"}" style="padding:1px 7px;font-size:11px;">${h.found ? "found" : "needed"}</span>
          </div>
          <div class="muted" style="font-size:12px;">${escapeHtml(h.mapKey || "")} · ${escapeHtml(h.label || "")}${h.receivingPlayer ? ` → ${escapeHtml(h.receivingPlayer)}` : ""}</div>
        </li>`).join("");

    const feed = Array.isArray(s.checkFeed) ? s.checkFeed : [];
    $("feedCountLabel").textContent = `${feed.length} events`;
    $("feedList").innerHTML = feed.length === 0
      ? `<li class="muted">No bridge events recorded yet.</li>`
      : feed.map((ev) => `<li class="feed-item">
          <div class="feed-item-top">
            <span>${escapeHtml(ev.summary || ev.event || "event")}</span>
            <span class="feed-time">${escapeHtml(shortTime(ev.timestampUtc))}</span>
          </div>
        </li>`).join("");

    const chatLines = Array.isArray(s.chatLines) ? s.chatLines : [];
    $("chatList").innerHTML = chatLines.length === 0
      ? `<li class="muted">Queue AP chat or <code>!hint</code> commands below.</li>`
      : chatLines.map((c) => `<li class="feed-item">
          <div class="feed-item-top">
            <span>${c.isCommand ? `<code style="color:var(--accent)">${escapeHtml(c.message)}</code>` : escapeHtml(c.message)}</span>
            <span class="feed-time">${escapeHtml(c.source === "outbox" ? "queued " : "")}${escapeHtml(shortTime(c.timestampUtc))}</span>
          </div>
        </li>`).join("");
  }

  function tryShowMapPreview(mapKey) {
    if (!mapKey) return;
    const img = $("mapPreviewImg");
    const url = `/api/map-image/${encodeURIComponent(mapKey)}${authToken ? `?token=${encodeURIComponent(authToken)}` : ""}`;
    img.onload = () => img.classList.add("show");
    img.onerror = () => img.classList.remove("show");
    img.src = url;
  }

  async function loadState() {
    try {
      const data = await apiFetch("/api/state");
      renderState(data);
    } catch (e) {
      $("pillBridge").textContent = "Bridge: " + e.message.slice(0, 32);
    }
  }

  function connectWs() {
    if (ws) { try { ws.close(); } catch {} ws = null; }
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const q = authToken ? `?token=${encodeURIComponent(authToken)}` : "";
    const url = `${proto}//${location.host}/ws${q}`;
    try {
      ws = new WebSocket(url);
    } catch {
      $("pillWs").textContent = "WS: unavailable";
      return;
    }
    ws.onopen = () => {
      wsRetryMs = 1000;
      const pw = $("pillWs");
      pw.textContent = "WS: live";
      pw.className = "pill ok";
    };
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (frame.state) renderState(frame.state);
      } catch {}
    };
    ws.onclose = () => {
      const pw = $("pillWs");
      pw.textContent = "WS: retrying";
      pw.className = "pill warn";
      setTimeout(connectWs, wsRetryMs);
      wsRetryMs = Math.min(10000, wsRetryMs * 1.5);
    };
  }

  $("chatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("chatInput").value.trim();
    if (!msg) return;
    $("chatSendBtn").disabled = true;
    $("chatStatus").textContent = "sending...";
    try {
      await apiFetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg }),
      });
      $("chatInput").value = "";
      $("chatStatus").textContent = "queued";
      await loadState();
    } catch (err) {
      $("chatStatus").textContent = err.message;
    } finally {
      $("chatSendBtn").disabled = false;
    }
  });

  // YAML Builder
  function renderEstimate(est) {
    if (!est) return;
    const locs = Math.max(1, Number(est.estimatedLocations || 0));
    const req = Number(est.estimatedCore || 0) + Number(est.estimatedOptional || 0) + Number(est.estimatedTraps || 0);
    const pct = Math.min(100, Math.round((req / locs) * 100));
    const bar = $("overflowBar");
    bar.style.width = `${pct}%`;
    bar.className = "meter-fill" + (est.poolOverflowWarning ? " over" : pct >= 85 ? " warn" : "");
    $("overflowNumbers").textContent = `${req} / ~${est.estimatedLocations ?? 0} locs (${pct}%)`;
    $("overflowLabel").textContent = est.poolOverflowWarning ? "OVERFLOW WARNING" : "Pool fits comfortably";
    $("overflowLabel").style.color = est.poolOverflowWarning ? "var(--red)" : pct >= 85 ? "var(--amber)" : "var(--green)";
    $("yamlNotice").textContent = est.summary || "";
  }

  function applyPresetToForm(p) {
    selectedPresetId = p.id;
    document.querySelectorAll(".preset-card").forEach((c) => {
      c.classList.toggle("selected", c.dataset.preset === p.id);
    });
    const o = p.options || {};
    if (o.camps_per_mission) $("optCamps").value = o.camps_per_mission;
    if (o.camp_check_granularity) $("optGranularity").value = o.camp_check_granularity;
    if (o.medals_required_for_boss) $("optMedals").value = o.medals_required_for_boss;
    if (o.logic_comfort) $("optComfort").value = o.logic_comfort;
    if (o.trap_percent !== undefined) $("optTraps").value = o.trap_percent;
    renderEstimate(p.estimate);
  }

  async function loadPresets() {
    try {
      const data = await apiFetch("/api/presets");
      presets = data.presets || [];
      const grid = $("presetGrid");
      grid.innerHTML = presets.map((p) => {
        const over = p.estimate && p.estimate.poolOverflowWarning;
        return `<button type="button" class="preset-card" data-preset="${escapeHtml(p.id)}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <span class="preset-title">${escapeHtml(p.displayName)}</span>
            <span class="pill ${over ? "err" : "ok"}" style="padding:1px 7px;font-size:11px;">${over ? "overflow" : "fits"}</span>
          </div>
          <span class="muted" style="font-size:12px;">${escapeHtml(p.description)}</span>
        </button>`;
      }).join("");
      grid.querySelectorAll(".preset-card").forEach((card) => {
        card.addEventListener("click", () => {
          const found = presets.find((x) => x.id === card.dataset.preset);
          if (found) applyPresetToForm(found);
        });
      });
      if (presets.length > 0 && !selectedPresetId) {
        const preferred = presets.find((x) => x.id === "standard-7camp") || presets[0];
        applyPresetToForm(preferred);
      }
    } catch (e) {
      $("presetGrid").innerHTML = `<div class="muted">${escapeHtml(e.message)}</div>`;
    }
  }

  $("yamlGenerateBtn").addEventListener("click", async () => {
    if (!selectedPresetId) await loadPresets();
    if (!selectedPresetId) return;
    $("yamlGenerateBtn").disabled = true;
    try {
      const data = await apiFetch("/api/presets/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preset: selectedPresetId,
          player: $("yamlPlayer").value.trim() || "GeneralsPlayer",
          overrides: {
            camps_per_mission: String($("optCamps").value),
            camp_check_granularity: $("optGranularity").value,
            medals_required_for_boss: String($("optMedals").value),
            logic_comfort: $("optComfort").value,
            trap_percent: String($("optTraps").value),
          },
        }),
      });
      $("yamlOutput").value = data.yaml || "";
      renderEstimate(data.estimate);
    } catch (e) {
      $("yamlNotice").textContent = "Error: " + e.message;
    } finally {
      $("yamlGenerateBtn").disabled = false;
    }
  });

  $("yamlCheckBtn").addEventListener("click", async () => {
    const yaml = $("yamlOutput").value;
    if (!yaml.trim()) { $("yamlNotice").textContent = "Paste or generate YAML first."; return; }
    $("yamlCheckBtn").disabled = true;
    try {
      const data = await apiFetch("/api/presets/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ yaml }),
      });
      renderEstimate(data.estimate);
    } catch (e) {
      $("yamlNotice").textContent = "Error: " + e.message;
    } finally {
      $("yamlCheckBtn").disabled = false;
    }
  });

  $("yamlCopyBtn").addEventListener("click", async () => {
    const text = $("yamlOutput").value;
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      $("yamlNotice").textContent = "Copied YAML to clipboard.";
    } catch {
      $("yamlOutput").select();
      document.execCommand("copy");
      $("yamlNotice").textContent = "Copied YAML.";
    }
  });

  $("yamlDownloadBtn").addEventListener("click", () => {
    const text = $("yamlOutput").value;
    if (!text) return;
    const blob = new Blob([text], { type: "text/yaml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const player = ($("yamlPlayer").value.trim() || "GeneralsPlayer").replace(/[^a-zA-Z0-9_-]/g, "_");
    a.href = url;
    a.download = `${player}-${selectedPresetId || "custom"}.yaml`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  // Setup Wizard
  function renderSetupChecks(data) {
    $("setupSummary").textContent = data.ok
      ? "All checked prerequisites passed."
      : `${data.message || "Some checks need attention below."}`;
    $("setupSummary").style.color = data.ok ? "var(--green)" : "var(--amber)";
    const list = $("setupChecks");
    const checks = Array.isArray(data.checks) ? data.checks : [];
    list.innerHTML = checks.map((c) => {
      const st = (c.status || "warn").toLowerCase();
      return `<div class="check-row ${escapeHtml(st)}">
        <span class="check-badge ${escapeHtml(st)}">${escapeHtml(st.toUpperCase())}</span>
        <div>
          <div>${escapeHtml(c.detail || "")}</div>
          ${c.remediation ? `<div class="muted" style="font-size:12px;margin-top:2px;">Fix: ${escapeHtml(c.remediation)}</div>` : ""}
        </div>
      </div>`;
    }).join("");
    const raw = $("setupRaw");
    if (data.rawOutput) {
      raw.textContent = data.rawOutput;
      raw.style.display = "block";
    } else {
      raw.style.display = "none";
    }
  }

  $("setupCheckBtn").addEventListener("click", async () => {
    $("setupCheckBtn").disabled = true;
    $("setupSummary").textContent = "Running preflight...";
    try {
      const root = $("cloneRootInput").value.trim();
      const q = root ? `?cloneRoot=${encodeURIComponent(root)}` : "";
      const data = await apiFetch("/api/setup/status" + q);
      renderSetupChecks(data);
    } catch (e) {
      $("setupSummary").textContent = "Error: " + e.message;
      $("setupSummary").style.color = "var(--red)";
    } finally {
      $("setupCheckBtn").disabled = false;
    }
  });

  $("setupPrepareBtn").addEventListener("click", async () => {
    const root = $("cloneRootInput").value.trim();
    if (!root) {
      $("setupSummary").textContent = "Enter the absolute path to your Zero Hour clone folder first.";
      $("setupSummary").style.color = "var(--amber)";
      return;
    }
    $("setupPrepareBtn").disabled = true;
    $("setupSummary").textContent = "Preparing clone...";
    try {
      const data = await apiFetch("/api/setup/prepare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cloneRoot: root }),
      });
      $("setupSummary").textContent = data.message || "Clone prepared.";
      $("setupSummary").style.color = "var(--green)";
      const raw = $("setupRaw");
      if (data.rawOutput) { raw.textContent = data.rawOutput; raw.style.display = "block"; }
    } catch (e) {
      $("setupSummary").textContent = "Error: " + e.message;
      $("setupSummary").style.color = "var(--red)";
    } finally {
      $("setupPrepareBtn").disabled = false;
    }
  });

  // Boot
  loadState();
  connectWs();
})();
</script>
</body>
</html>
""";
}
