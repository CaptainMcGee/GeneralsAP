# GeneralsAP — *Command & Conquer: Generals — Zero Hour* Archipelago Multiworld

**GeneralsAP** brings full [Archipelago](https://archipelago.gg/) multiworld randomization to *Command & Conquer: Generals — Zero Hour*, built directly on top of [TheSuperHackers/GeneralsGameCode](https://github.com/TheSuperHackers/GeneralsGameCode) C++20 engine modernization, a standalone `.NET 8` sidecar network client (`GeneralsAPBridge`), and a native Archipelago `0.6.7` world (`generalszh.apworld`).

No retail game archives (`.big` files, textures, maps, audio, or movies) are distributed in this repository or in GeneralsAP release packages. Players apply the GeneralsAP overlay to a writable clone of their own legal *Zero Hour* `1.04`-compatible installation.

---

## Key Features

- **8-Mission General's Challenge Campaign + Boss Finale**: Progress across all 7 General's Challenge maps (*Air Force*, *Laser*, *Superweapons*, *Tank*, *Nuke*, *Stealth*, and *Toxin*) to earn shuffled General Victory Medals (`medals_required_for_boss`: `4–7`, default `7`) and unlock the *Boss General* finale.
- **Dynamic `6–9` Camps/Map + `0`-Camp Boss Showdown**: Each of the 7 main Challenge maps spawns `6–9` non-conflicting defender camps (`camps_per_mission`, default `7`: `3` Easy / `2` Medium / `2` Hard) selected from the terrain-audited **82-camp v3 pool**, leading into a pure **`0`-camp Boss General** final showdown. Supports per-defender (`per_unit`) or per-camp (`per_camp`) check granularity (`camp_check_granularity`, including automatic budget scaling) and camp anti-cheese / EMP subdual protections.
- **`46` Neutral Tech Building Capture Checks**: Capturing neutral Oil Derricks, Reinforcement Pads, Hospitals, Repair Bays, and Artillery Platforms across the Challenge maps sends Archipelago checks (`tech_building_capture_checks`, enabled by default), alongside optional additive `per_general_victories` checks for every legal non-mirror matchup.
- **Flexible Roster & Item Scopes**: Play one starting general per faction (`one_per_faction`, all 27 USA × China × GLA trios) or all 9 Zero Hour generals (`all_nine`), with shared or per-general unit and research unlocks (`grouped`, `individual_shared`, `grouped_per_general`, `individual_general`), earned or shuffled General's Promotions, mission entry tickets (`shared`, `pair_specific`, `legacy`), and opt-in **`pair_specific_camps`** (tracking camp checks independently per playable general × opponent pairing while keeping Boss as the shared final goal).
- **Combat-Lab-Grounded Logic v2 (`combat_lab_v2`)**: Deterministic, battle-tested progression logic shared with 100% parity between the Python APWorld and C# `GeneralsAPBridge`—evaluating Opening cash/supply floors, Hold base-defense sustainability, BaseBreaker Win pillars, stealth detection, water-crossing/island safety, and `logic_comfort` (`tight`, `standard`, `comfortable`).
- **Permanent Rewards & Save-Persistent Filler**: Meaningful progression and useful items—`Progressive Starting Money`, unpaused `Progressive Production` (+25% build speed/stack), `Vehicle Discount` (-5% vehicle cost/stack), `Supply Economy` upgrades, `Extra Starting Dozer / Worker`, `Secondary Income Boost`, `Superweapon & General Power Cooldown Reduction`, free research/addon choices, and starting reinforcements—paired with persistent `.sav`-safe filler crates (`Supply Drop Cash Crate`, `General Experience Crate`) and bounded sequential traps.
- **Native In-Game Archipelago UI & Interactive `F9` Logic Map**: First-party C++ Shell menus (**Archipelago Hub**, **APConnect**, **Mission Intel**, **Check Tracker**) and a live in-mission **`F9` Logic Map Overlay** displaying real-time In-Logic (`green` / `green_strong`), Hard-Logic (`yellow`), Locked (`red`), Cleared, and Hinted pins for missions, camps, and Tech Buildings—with **`PLAYING AS`** route overrides, tactical **`PING`** callouts, and terrain-elevation-aware **`JUMP`** camera snapping.
- **Modernized Engine & Decoupled Camera Zoom QoL**: Profile-isolated `-userDataDir`, borderless windowing (`-borderless` / `BorderlessWindow`), quickstart, background audio options, and decoupled Camera Zoom QoL (`-noZoomLimit` / `DisableZoomLimit` and `-maxCameraHeight <height>` / `MaxCameraHeight` raise the maximum zoom-out cap while keeping default starting/reset camera height and scripted mission cutscenes at authentic framing).

---

## Player Quickstart

### Prerequisites

1. A legal, healthy *Command & Conquer: Generals — Zero Hour* (`1.04`-compatible) installation (e.g., *Command & Conquer The Ultimate Collection* on Steam or EA App). Verify the clean base game launches at least once before cloning.
2. [Microsoft Visual C++ 2015–2022 Redistributable (`x86`)](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) (required by the 32-bit `generalszh.exe` engine).
3. [Microsoft .NET 8 Runtime (`x64`)](https://dotnet.microsoft.com/en-us/download/dotnet/8.0) (required by `GeneralsAPBridge.exe`).
4. [Archipelago `0.6.7`](https://github.com/ArchipelagoMW/Archipelago/releases/tag/0.6.7) (for generating or hosting seeds).

### 1. Clone Your Retail Zero Hour Install & Apply the Release ZIP

1. Copy your clean *Zero Hour* installation folder to a dedicated writable path outside `Program Files`, such as `C:\Games\GeneralsAP`.
2. Download and extract `GeneralsAP-<version>.zip` (built via `-PlayerRelease`).
3. Copy the contents of `payload\Game\` over `C:\Games\GeneralsAP\`.
4. From `payload\Bridge\`, run first-time clone preparation to compose the Archipelago main-menu entry and localized strings from your clone's base archives:

```powershell
.\GeneralsAPBridge.exe --prepare-player-clone "C:\Games\GeneralsAP"
```

### 2. Install `generalszh.apworld` & Generate a Seed

1. Copy `payload\APWorld\generalszh.apworld` into your Archipelago `0.6.7` `custom_worlds\` folder.
2. Create a player YAML (or export template options from Archipelago Launcher). Minimal recommended `combat_lab_v2` YAML:

```yaml
name: GeneralsPlayer
game: "Command & Conquer Generals: Zero Hour"
Command & Conquer Generals: Zero Hour:
  content_mode: combat_lab_v2
  reward_mode: permanent
  general_roster: one_per_faction
  camps_per_mission: 7
  medals_required_for_boss: 7
  tech_building_capture_checks: true
  pair_specific_camps: false
  logic_comfort: standard
```

3. Place the YAML in Archipelago's `Players\` folder, run Archipelago `Generate`, and host the resulting `AP_*.zip` room locally (`MultiServer`) or on `archipelago.gg`.

### 3. Connect `GeneralsAPBridge` & Play

1. Start `GeneralsAPBridge.exe` from `payload\Bridge\` pointing at your clone's `UserData\Archipelago` folder:

```powershell
.\GeneralsAPBridge.exe --archipelago-dir "C:\Games\GeneralsAP\UserData\Archipelago" --connect "archipelago.gg:38281" --slot-name "GeneralsPlayer"
```

*(Add `--password "YOUR_PASSWORD"` if your room uses one.)*

2. Once `GeneralsAPBridge` verifies slot data and connects, launch `C:\Games\GeneralsAP\Run-GeneralsAP.cmd` (which passes `-win -userDataDir ".\UserData\"`).
3. Click **Archipelago** on the Main Menu to view **Mission Intel**, **Check Tracker**, and connection status, or press **`F9`** during any Challenge mission to open the interactive Logic Map overlay (`PING` / `JUMP`).

### First-Time Player Troubleshooting & Companion Tools

- **Verify prerequisites in one command**:
  ```powershell
  .\GeneralsAPBridge.exe --check-setup "C:\Games\GeneralsAP"
  ```
  Checks `.NET 8 Runtime (x64)`, `Visual C++ 2015–2022 Redistributable (x86)` (required by 32-bit `generalszh.exe` even on 64-bit Windows), retail Zero Hour `1.04` archives (`WindowZH.big`, `INIZH.big`, `MapsZH.big`, `TexturesZH.big`, `AudioZH.big`), and prepared menu/locale files.
- **Missing `.NET 8 x64` Runtime**: Install the **x64** build of [.NET 8 Runtime](https://dotnet.microsoft.com/en-us/download/dotnet/8.0) (the x86 build will not run `GeneralsAPBridge.exe`).
- **Missing `vcruntime140.dll` / `MSVCP140.dll` on game launch**: Install the **x86** build of [Microsoft Visual C++ 2015–2022 Redistributable (`vc_redist.x86.exe`)](https://aka.ms/vs/17/release/vc_redist.x86.exe).
- **Clone location & permissions**: Keep your clone outside `Program Files` (e.g., `C:\Games\GeneralsAP`) so `UserData\`, saves, and `--prepare-player-clone` never hit Windows UAC denials.
- **Base Generals vs. Zero Hour**: If `--prepare-player-clone` or `Run-GeneralsAP.cmd` reports missing `WindowZH.big` (or finds `Window.big`), you cloned base *Generals* instead of *Zero Hour*.
- **Curated YAML Presets & Pre-Generation Overflow Check**:
  ```powershell
  .\GeneralsAPBridge.exe --list-presets
  .\GeneralsAPBridge.exe --generate-yaml standard-7camp --player GeneralsPlayer --out GeneralsPlayer.yaml
  .\GeneralsAPBridge.exe --check-yaml GeneralsPlayer.yaml
  ```
  Included presets: `casual-3gen`, `standard-7camp`, `all9-pair-chaos`, and `boss-rush`.
- **Auto-Generated PopTracker Pack**:
  ```powershell
  python scripts\archipelago_export_poptracker_pack.py --zip build\poptracker\generalsap_zh.zip
  ```
  Exports a ready-to-load PopTracker pack (8 PNG maps, 8 Victory pins, 82 v3 camps, 46 Tech Buildings, items, layouts, and Lua autotracking mappings) directly from `map_geometry.json` and `foundry-content.json`.
- **Optional EVA Audio Cue Toggle**: Set `ArchipelagoEvaCues = no` in `UserData\Options.ini` if you prefer silent toast/radar-ping notifications for incoming AP items, filler crates, and traps.

---

## Developer Build & Headless Verification

All developer builds and verification suites run 100% headlessly (`observedTopLevelWindows == 0`, zero audio device initialization, zero focus stealing).

### 1. Native Engine Builds (`generalszh.exe`, Win32 / Visual Studio 2022 + CMake 3.28+)

GeneralsAP maintains two CMake build configurations—**Fixture-OFF** (clean player release binary with `ARCHIPELAGO_ENABLE_TEST_FIXTURE=OFF` and zero test-fixture symbols) and **Fixture-ON** (headless deterministic verification binary with `ARCHIPELAGO_ENABLE_TEST_FIXTURE=ON`):

```powershell
# Clean Player Release binary (Fixture-OFF -> build/headless-fixture-off/GeneralsMD/Release/generalszh.exe)
cmake --preset win32-vcpkg -B build/headless-fixture-off -DRTS_BUILD_ZEROHOUR=ON -DRTS_BUILD_GENERALS=OFF -DARCHIPELAGO_ENABLE_TEST_FIXTURE=OFF
cmake --build build/headless-fixture-off --config Release --target z_generals

# Headless Verification binary (Fixture-ON -> build/headless-fixture/GeneralsMD/Release/generalszh.exe)
cmake --preset win32-vcpkg -B build/headless-fixture -DRTS_BUILD_ZEROHOUR=ON -DRTS_BUILD_GENERALS=OFF -DARCHIPELAGO_ENABLE_TEST_FIXTURE=ON
cmake --build build/headless-fixture --config Release --target z_generals
```

### 2. `.NET 8` Sidecar Bridge Build (`GeneralsAPBridge`)

```powershell
# Build Release framework-dependent bridge (.exe + .dll + .deps.json + .runtimeconfig.json)
dotnet build tools\bridge\GeneralsAPBridge\GeneralsAPBridge.csproj -c Release

# Or publish via the packaging helper script
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_generalsap_bridge.ps1 -FrameworkDependent -OutputPath .\build\release-tools\GeneralsAPBridge\GeneralsAPBridge.exe
```

### 3. Headless Test & Verification Suites

```powershell
# Single-process Python unit & contract test discovery
python -u -m unittest discover -s scripts/tests

# Headless C++ engine feature matrix (headless_v2: rewards, camps, tech captures, Xfer save/load, F9 JUMP)
python scripts/ap_feature_matrix.py

# 300-seed AP 0.6.7 YAML generation + Python <-> C# Logic v2 parity + Save-v14 migration torture suite
python scripts/ap_torture_suite.py

# Full 8-map Sphere 1 -> Boss Victory headless playthrough (real AP 0.6.7 MultiServer.py + Bridge + generalszh.exe)
python scripts/ap_seed_playthrough.py
```

### 4. Cut & Validate a Clean `-PlayerRelease` Package

```powershell
# Stage, hash-bind, and validate GeneralsAP-<version> folder + .zip into build\release\
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\package_generalsap_alpha.ps1 -PlayerRelease
```

---

## Upstream Attribution & License

GeneralsAP is built upon the community engine modernization work of **TheSuperHackers**:

- **[TheSuperHackers/GeneralsGameCode](https://github.com/TheSuperHackers/GeneralsGameCode)** — Modern C++20 engine update, bug fixes, rendering/windowing QoL, and cross-platform/tooling improvements for *Command & Conquer: Generals* and *Zero Hour*.
- **[TheSuperHackers/GeneralsGamePatch](https://github.com/TheSuperHackers/GeneralsGamePatch)** — Community game data, INI, GUI, map, and localization fixes.
- **[Archipelago Multiworld](https://github.com/ArchipelagoMW/Archipelago)** — Multi-game randomizer framework and network protocol (`0.6.7`).

### Legal Disclaimer & License

Electronic Arts (EA) has not endorsed and does not support this product. *Command & Conquer*, *Generals*, and *Zero Hour* are trademarks or registered trademarks of Electronic Arts Inc. All trademarks are the property of their respective owners. No copyrighted retail game assets are included in this repository or its release packages.

This project is free software licensed under the **[GNU General Public License v3.0 (GPL-3.0)](LICENSE.md)**. See [LICENSE.md](LICENSE.md) for full terms and conditions.
