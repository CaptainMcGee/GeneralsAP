<#
.SYNOPSIS
Stage an alpha overlay as a new version and validate it before making it available.
.PARAMETER CandidateBinding
Select an inspection-only Foundry package with -ApWorldPath, -CandidateAssetsDir,
-BridgePath and -BridgeKind real. Supply a reviewed JSON object with kind
generalsap_alpha_foundry_input_binding, schemaVersion 1, generalsApCommit,
superHackersRef, bridgeVersion, apworldVersion, bridgeFiles, apworldSha256,
bundleHash, sourceHash, combatProfileHash and gameFiles. The gameFiles object
maps the package's relative game paths to SHA-256 hashes. Include the loose
Data/APCampMarauder.ini asset and omit the generated Run-GeneralsAP.cmd.
The bridgeFiles object maps GeneralsAPBridge.exe, GeneralsAPBridge.dll,
GeneralsAPBridge.deps.json and GeneralsAPBridge.runtimeconfig.json to SHA-256
hashes. Supply all four files from the same .NET 8 bridge build.
#>
[CmdletBinding()]
param(
    [string]$RuntimeDir = "",
    [string]$OutputDir = "",
    [ValidatePattern('\A[A-Za-z0-9](?:[A-Za-z0-9._-]{0,62}[A-Za-z0-9_-])?\z')]
    [string]$PackageVersion = "0.1.0-alpha",
    [string]$BridgePath = "",
    [ValidateSet("staging_stub", "file_bridge", "real")]
    [string]$BridgeKind = "staging_stub",
    [string]$SourceArchiveUrl = "",
    [string]$SourceArchiveSha256 = "",
    [string]$ApWorldPath = "",
    [string]$CandidateAssetsDir = "",
    [string]$CandidateBinding = "",
    [string]$NativeBuildReceipt = "",
    [string]$D3d8DllPath = "",
    [switch]$EnableQoLLaunchFlags,
    [switch]$NoZip
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
}

function Assert-NoReparsePath {
    param([Parameter(Mandatory = $true)][string]$Path)

    $fullPath = [IO.Path]::GetFullPath($Path)
    while ($fullPath) {
        $item = Get-Item -LiteralPath $fullPath -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Package path contains a symbolic link or junction: $fullPath"
        }
        $fullPath = [IO.Path]::GetDirectoryName($fullPath)
    }
}

function Copy-IfPresent {
    param(
        [Parameter(Mandatory = $true)][string]$SourceRoot,
        [Parameter(Mandatory = $true)][string]$RelativePath,
        [Parameter(Mandatory = $true)][string]$DestinationRoot,
        [AllowEmptyCollection()][Parameter(Mandatory = $true)][System.Collections.Generic.List[string]]$CopiedFiles
    )

    $source = Join-Path $SourceRoot $RelativePath
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        return
    }
    Assert-NoReparsePath -Path $source

    $destination = Join-Path $DestinationRoot $RelativePath
    $destinationDir = Split-Path -Path $destination -Parent
    New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Force
    $CopiedFiles.Add($RelativePath.Replace("\", "/")) | Out-Null
}

function Copy-MappedImageIfPresent {
    param(
        [Parameter(Mandatory = $true)][string]$DestinationRoot,
        [Parameter(Mandatory = $true)][string]$TargetRelativePath,
        [Parameter(Mandatory = $true)][string[]]$CandidateSources,
        [AllowEmptyCollection()][Parameter(Mandatory = $true)][System.Collections.Generic.List[string]]$CopiedFiles
    )

    $normalized = $TargetRelativePath.Replace("\", "/")
    if ($CopiedFiles.Contains($normalized)) {
        return
    }

    foreach ($source in $CandidateSources) {
        if (-not $source -or -not (Test-Path -LiteralPath $source -PathType Leaf)) {
            continue
        }
        Assert-NoReparsePath -Path $source
        $destination = Join-Path $DestinationRoot $TargetRelativePath
        $destinationDir = Split-Path -Path $destination -Parent
        New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
        Copy-Item -LiteralPath $source -Destination $destination -Force
        $CopiedFiles.Add($normalized) | Out-Null
        return
    }
}

function Assert-NoRetailArchives {
    param([Parameter(Mandatory = $true)][string]$PackageRoot)

    $forbiddenExtensions = @(".big")
    $badFiles = Get-ChildItem -LiteralPath $PackageRoot -Recurse -File |
        Where-Object { $forbiddenExtensions -contains $_.Extension.ToLowerInvariant() }

    if ($badFiles) {
        $message = ($badFiles | ForEach-Object { $_.FullName }) -join [Environment]::NewLine
        throw "Package contains forbidden retail archive files:`n$message"
    }
}

function Get-RelativeFilePath {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$Path
    )

    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd("\", "/")
    $pathFull = [System.IO.Path]::GetFullPath($Path)
    if (-not $pathFull.StartsWith($rootFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Path is not under expected root: $Path"
    }
    return $pathFull.Substring($rootFull.Length).TrimStart("\", "/")
}

function Test-IsTransientApWorldFile {
    param([Parameter(Mandatory = $true)][string]$RelativePath)

    $normalized = $RelativePath.Replace("\", "/")
    $segments = $normalized.Split("/")
    if ($segments -contains "__pycache__" -or $segments -contains ".pytest_cache") {
        return $true
    }

    $fileName = [System.IO.Path]::GetFileName($normalized)
    if ($fileName -in @("host.yaml", "host.yml")) {
        return $true
    }

    $extension = [System.IO.Path]::GetExtension($normalized).ToLowerInvariant()
    return $extension -in @(".pyc", ".pyo", ".log", ".tmp")
}

function Copy-ApWorldOverlayFiltered {
    param(
        [Parameter(Mandatory = $true)][string]$SourceRoot,
        [Parameter(Mandatory = $true)][string]$DestinationRoot
    )

    Assert-NoReparsePath -Path $SourceRoot
    New-Item -ItemType Directory -Force -Path $DestinationRoot | Out-Null
    foreach ($sourceFile in (Get-ChildItem -LiteralPath $SourceRoot -Recurse -File -Force)) {
        $relativePath = Get-RelativeFilePath -Root $SourceRoot -Path $sourceFile.FullName
        if (Test-IsTransientApWorldFile -RelativePath $relativePath) {
            continue
        }
        Assert-NoReparsePath -Path $sourceFile.FullName
        $destination = Join-Path $DestinationRoot $relativePath
        $destinationDir = Split-Path -Path $destination -Parent
        New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
        Copy-Item -LiteralPath $sourceFile.FullName -Destination $destination -Force
    }
}

function Invoke-PackageValidation {
    param(
        [string]$PackageRoot = "",
        [string]$ZipPath = ""
    )

    if (-not $PackageRoot -and -not $ZipPath) {
        throw "Package validation requires PackageRoot or ZipPath."
    }

    $validatorScript = Join-Path $PSScriptRoot "validate_generalsap_alpha_package.ps1"
    if (-not (Test-Path -LiteralPath $validatorScript -PathType Leaf)) {
        throw "Package validator missing: $validatorScript"
    }

    if ($PackageRoot) {
        & $validatorScript -PackageRoot $PackageRoot
    }

    if ($ZipPath) {
        & $validatorScript -ZipPath $ZipPath
    }
}

function Get-GitValue {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$Fallback
    )

    Push-Location $RepoRoot
    try {
        $value = & git @Arguments 2>$null
        if ($LASTEXITCODE -eq 0 -and $value) {
            return ($value | Select-Object -First 1).ToString().Trim()
        }
    }
    catch {
    }
    finally {
        Pop-Location
    }
    return $Fallback
}

$repoRoot = Get-RepoRoot
if (-not $RuntimeDir) {
    $fixtureOffRelease = Join-Path $repoRoot "build\headless-fixture-off\GeneralsMD\Release"
    $legacyPlaytest = Join-Path $repoRoot "build\win32-vcpkg-playtest\GeneralsMD\Release"
    if (Test-Path -LiteralPath (Join-Path $fixtureOffRelease "generalszh.exe") -PathType Leaf) {
        $RuntimeDir = $fixtureOffRelease
    }
    else {
        $RuntimeDir = $legacyPlaytest
    }
}
else {
    $RuntimeDir = [System.IO.Path]::GetFullPath($RuntimeDir)
}

if (-not $OutputDir) {
    $OutputDir = Join-Path $repoRoot "build\release"
}
else {
    $OutputDir = [System.IO.Path]::GetFullPath($OutputDir)
}

if (-not (Test-Path -LiteralPath $RuntimeDir -PathType Container)) {
    throw "RuntimeDir does not exist: $RuntimeDir"
}

$exePath = Join-Path $RuntimeDir "generalszh.exe"
if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
    throw "Prepared runtime is missing generalszh.exe: $exePath"
}

$packageName = "GeneralsAP-$PackageVersion"
$finalRoot = Join-Path $OutputDir $packageName
$finalZip = Join-Path $OutputDir "$packageName.zip"
if ([bool]$SourceArchiveUrl -ne [bool]$SourceArchiveSha256) {
    throw "Supply SourceArchiveUrl and SourceArchiveSha256 together."
}
if ($SourceArchiveUrl) {
    $archiveUri = $null
    if (-not [Uri]::TryCreate($SourceArchiveUrl, [UriKind]::Absolute, [ref]$archiveUri) -or
        $archiveUri.Scheme -ne "https" -or $archiveUri.UserInfo -or $archiveUri.Query -or $archiveUri.Fragment -or
        $SourceArchiveUrl -match '[\x00-\x20]' -or
        $SourceArchiveSha256 -notmatch '\A[0-9A-Fa-f]{64}\z') {
        throw "SourceArchiveUrl must be a public HTTPS archive address with no credentials, query or fragment, and SourceArchiveSha256 must be a SHA-256."
    }
}

$contentBound = [bool]($ApWorldPath -or $CandidateAssetsDir -or $CandidateBinding)
if ($NativeBuildReceipt) {
    if (-not $contentBound) { throw 'Player setup requires the selected APWorld, Foundry binding, and runtime.' }
    $NativeBuildReceipt = [IO.Path]::GetFullPath($NativeBuildReceipt)
    Assert-NoReparsePath -Path $NativeBuildReceipt
    if (-not (Test-Path -LiteralPath $NativeBuildReceipt -PathType Leaf)) { throw 'Player release build receipt is missing.' }
}
if ($contentBound) {
    if (-not ($ApWorldPath -and $CandidateAssetsDir -and $CandidateBinding -and $BridgeKind -eq "real" -and $BridgePath)) {
        throw "Content-bound inspection requires ApWorldPath, CandidateAssetsDir, CandidateBinding and an explicit real BridgePath."
    }
    $ApWorldPath = [IO.Path]::GetFullPath($ApWorldPath)
    $CandidateAssetsDir = [IO.Path]::GetFullPath($CandidateAssetsDir)
    $CandidateBinding = [IO.Path]::GetFullPath($CandidateBinding)
    Assert-NoReparsePath -Path $ApWorldPath
    Assert-NoReparsePath -Path $CandidateAssetsDir
    Assert-NoReparsePath -Path $CandidateBinding
    if (-not (Test-Path -LiteralPath $ApWorldPath -PathType Leaf) -or
        -not (Test-Path -LiteralPath $CandidateBinding -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $CandidateAssetsDir "Data\APCampMarauder.ini") -PathType Leaf)) {
        throw "The selected APWorld, Foundry input binding and Data/APCampMarauder.ini must exist."
    }
}

function New-StagedAlphaPackage {
    param([Parameter(Mandatory = $true)][string]$PackageRoot)

    $payloadRoot = Join-Path $packageRoot "payload"
    $gameRoot = Join-Path $payloadRoot "Game"
    $bridgeRoot = Join-Path $payloadRoot "Bridge"
    $apworldRoot = Join-Path $payloadRoot "APWorld"
    $docsRoot = Join-Path $payloadRoot "Docs"

    New-Item -ItemType Directory -Force -Path $gameRoot, $bridgeRoot, $apworldRoot, $docsRoot | Out-Null

    $copiedFiles = New-Object System.Collections.Generic.List[string]
    $allowlist = @(
        "generalszh.exe",
        "zlib1.dll",
        "Game.dat",
        "Data\INI\Archipelago.ini",
        "Data\INI\ArchipelagoChallengeUnitProtection.ini",
        "Data\INI\UnlockableChecksDemo.ini"
    )

    foreach ($relativePath in $allowlist) {
        Copy-IfPresent -SourceRoot $RuntimeDir -RelativePath $relativePath -DestinationRoot $gameRoot -CopiedFiles $copiedFiles
    }

    Copy-MappedImageIfPresent `
        -DestinationRoot $gameRoot `
        -TargetRelativePath "Data\INI\MappedImages\HandCreated\zz_ArchipelagoLock.ini" `
        -CandidateSources @(
            (Join-Path $RuntimeDir "Data\INI\MappedImages\HandCreated\zz_ArchipelagoLock.ini"),
            (Join-Path $RuntimeDir "MappedImages\HandCreated\zz_ArchipelagoLock.ini"),
            (Join-Path $repoRoot "Data\INI\MappedImages\HandCreated\zz_ArchipelagoLock.ini")
        ) `
        -CopiedFiles $copiedFiles

    foreach ($optionalMappedRel in @(
        "MappedImages\HandCreated\HandCreatedMappedImages.INI",
        "MappedImages\TextureSize_512\HandCreatedMappedImages.INI"
    )) {
        Copy-MappedImageIfPresent `
            -DestinationRoot $gameRoot `
            -TargetRelativePath ("Data\INI\" + $optionalMappedRel) `
            -CandidateSources @(
                (Join-Path $RuntimeDir ("Data\INI\" + $optionalMappedRel)),
                (Join-Path $RuntimeDir $optionalMappedRel)
            ) `
            -CopiedFiles $copiedFiles
    }

    foreach ($requiredPath in @(
        "generalszh.exe",
        "zlib1.dll",
        "Data/INI/Archipelago.ini",
        "Data/INI/ArchipelagoChallengeUnitProtection.ini",
        "Data/INI/UnlockableChecksDemo.ini",
        "Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini"
    )) {
        if (-not $copiedFiles.Contains($requiredPath)) {
            throw "Prepared runtime missing required package overlay file: $requiredPath"
        }
    }
    $d3d8Bundled = $false
    if ($D3d8DllPath) {
        $d3d8FullPath = [System.IO.Path]::GetFullPath($D3d8DllPath)
        if (-not (Test-Path -LiteralPath $d3d8FullPath -PathType Leaf)) {
            throw "D3d8DllPath does not exist: $d3d8FullPath"
        }
        Assert-NoReparsePath -Path $d3d8FullPath
        Copy-Item -LiteralPath $d3d8FullPath -Destination (Join-Path $gameRoot "d3d8.dll") -Force
        $copiedFiles.Add("d3d8.dll") | Out-Null
        $d3d8Bundled = $true
    }
    $binding = $null
    if ($contentBound) {
        Copy-IfPresent -SourceRoot $CandidateAssetsDir -RelativePath "Data\APCampMarauder.ini" -DestinationRoot $gameRoot -CopiedFiles $copiedFiles
        Copy-Item -LiteralPath $CandidateBinding -Destination (Join-Path $docsRoot "Foundry-Input-Binding.json")
        $binding = Get-Content -LiteralPath (Join-Path $docsRoot "Foundry-Input-Binding.json") -Raw | ConvertFrom-Json
    }
    if ($NativeBuildReceipt) {
        $uiSource = Join-Path $repoRoot 'Data\Archipelago\UI'
        foreach ($wnd in @('ArchipelagoHub.wnd', 'APConnect.wnd', 'APMissionIntel.wnd', 'APCheckTracker.wnd', 'APLogicMapOverlay.wnd')) {
            $wndSrc = Join-Path $uiSource "Wnd\$wnd"
            if (-not (Test-Path -LiteralPath $wndSrc -PathType Leaf)) { continue }
            $target = "Window\Menus\$wnd"
            Assert-NoReparsePath -Path $wndSrc
            New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Window\Menus') -Force | Out-Null
            Copy-Item -LiteralPath $wndSrc -Destination (Join-Path $gameRoot $target)
            $copiedFiles.Add($target.Replace('\', '/'))
        }
        $themeSrc = Join-Path $uiSource 'ap_logic_map_theme.json'
        if (Test-Path -LiteralPath $themeSrc -PathType Leaf) {
            Assert-NoReparsePath -Path $themeSrc
            New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Data\Archipelago\UI') -Force | Out-Null
            Copy-Item -LiteralPath $themeSrc -Destination (Join-Path $gameRoot 'Data\Archipelago\UI\ap_logic_map_theme.json')
            $copiedFiles.Add('Data/Archipelago/UI/ap_logic_map_theme.json')
        }
        $mapsSrc = Join-Path $uiSource 'Maps'
        $mapsIni = Join-Path $mapsSrc 'zz_ArchipelagoMaps.ini'
        if (Test-Path -LiteralPath $mapsIni -PathType Leaf) {
            Assert-NoReparsePath -Path $mapsIni
            New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Data\INI\MappedImages\HandCreated') -Force | Out-Null
            Copy-Item -LiteralPath $mapsIni -Destination (Join-Path $gameRoot 'Data\INI\MappedImages\HandCreated\zz_ArchipelagoMaps.ini')
            $copiedFiles.Add('Data/INI/MappedImages/HandCreated/zz_ArchipelagoMaps.ini')
            New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Art\Textures') -Force | Out-Null
            foreach ($tga in (Get-ChildItem -LiteralPath $mapsSrc -Filter 'APMap_GC_*.tga' -File)) {
                Assert-NoReparsePath -Path $tga.FullName
                Copy-Item -LiteralPath $tga.FullName -Destination (Join-Path $gameRoot "Art\Textures\$($tga.Name)")
                $copiedFiles.Add("Art/Textures/$($tga.Name)")
            }
            $mapGeom = Join-Path $mapsSrc 'map_geometry.json'
            if (Test-Path -LiteralPath $mapGeom -PathType Leaf) {
                Assert-NoReparsePath -Path $mapGeom
                New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Data\Archipelago\UI\Maps') -Force | Out-Null
                Copy-Item -LiteralPath $mapGeom -Destination (Join-Path $gameRoot 'Data\Archipelago\UI\Maps\map_geometry.json')
                $copiedFiles.Add('Data/Archipelago/UI/Maps/map_geometry.json')
            }
        }
        $transitionsIni = Join-Path $repoRoot 'Data\INI\WindowTransitions\zz_ArchipelagoTransitions.ini'
        if (Test-Path -LiteralPath $transitionsIni -PathType Leaf) {
            Assert-NoReparsePath -Path $transitionsIni
            New-Item -ItemType Directory -Path (Join-Path $gameRoot 'Data\INI\WindowTransitions') -Force | Out-Null
            Copy-Item -LiteralPath $transitionsIni -Destination (Join-Path $gameRoot 'Data\INI\WindowTransitions\zz_ArchipelagoTransitions.ini')
            $copiedFiles.Add('Data/INI/WindowTransitions/zz_ArchipelagoTransitions.ini')
        }
        $setupRoot = Join-Path $gameRoot 'Data\Archipelago\Setup'
        New-Item -ItemType Directory -Path $setupRoot | Out-Null
        foreach ($name in @('main_menu_patch_recipe.json', 'ap_shell_strings.json')) {
            Assert-NoReparsePath -Path (Join-Path $uiSource $name)
            Copy-Item -LiteralPath (Join-Path $uiSource $name) -Destination (Join-Path $setupRoot $name)
            $copiedFiles.Add("Data/Archipelago/Setup/$name")
        }
        Copy-Item -LiteralPath $NativeBuildReceipt -Destination (Join-Path $docsRoot 'Native-Build-Receipt.json')
    }

    $bridgeBundled = $false
    $manifestBridgeKind = "none"
    $bridgeManifestPath = $null
    if ($BridgePath) {
        if ($BridgeKind -eq "staging_stub") {
            throw "BridgePath requires explicit non-staging bridge kind: use -BridgeKind file_bridge for file-mode staging or -BridgeKind real for AP network release."
        }
        $bridgeFullPath = [System.IO.Path]::GetFullPath($BridgePath)
        if (-not (Test-Path -LiteralPath $bridgeFullPath -PathType Leaf)) {
            throw "BridgePath does not exist: $bridgeFullPath"
        }
        Assert-NoReparsePath -Path $bridgeFullPath
        Copy-Item -LiteralPath $bridgeFullPath -Destination (Join-Path $bridgeRoot "GeneralsAPBridge.exe") -Force
        if ($contentBound) {
            $bridgeSourceRoot = [IO.Path]::GetDirectoryName($bridgeFullPath)
            foreach ($name in @("GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json")) {
                $sidecar = Join-Path $bridgeSourceRoot $name
                if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
                    throw "Content-bound bridge is missing its framework-dependent file: $name"
                }
                Assert-NoReparsePath -Path $sidecar
                Copy-Item -LiteralPath $sidecar -Destination (Join-Path $bridgeRoot $name)
            }
        }
        $bridgeBundled = $true
        $manifestBridgeKind = $BridgeKind
        $bridgeManifestPath = "payload/Bridge/GeneralsAPBridge.exe"
    }
    else {
        @"
No AP bridge executable is bundled in this package.

This overlay package is valid only for harness or overlay inspection. For release-staging or public AP packaging, supply -BridgePath and the intended -BridgeKind.
"@ | Set-Content -LiteralPath (Join-Path $bridgeRoot "README-BRIDGE-NOT-BUNDLED.txt") -Encoding UTF8
    }

    $apworldSource = Join-Path $repoRoot "vendor\archipelago\overlay\worlds\generalszh"
    if ($contentBound) {
        Copy-Item -LiteralPath $ApWorldPath -Destination (Join-Path $apworldRoot "generalszh.apworld")
    }
    else {
        if (-not (Test-Path -LiteralPath $apworldSource -PathType Container)) {
            throw "APWorld overlay source missing: $apworldSource"
        }
        $apworldFolder = Join-Path $apworldRoot "generalszh"
        Copy-ApWorldOverlayFiltered -SourceRoot $apworldSource -DestinationRoot $apworldFolder
    }

    Copy-Item -LiteralPath (Join-Path $repoRoot "Docs\Archipelago\Operations\Player-Release-Architecture.md") -Destination (Join-Path $docsRoot "Player-Release-Architecture.md") -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "TESTING.md") -Destination (Join-Path $docsRoot "TESTING.md") -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "LICENSE.md") -Destination (Join-Path $docsRoot "LICENSE.md") -Force

    $runLaunchLine = if ($EnableQoLLaunchFlags) {
        'start "" "generalszh.exe" -win -borderless -quickstart -winCursors -userDataDir ".\UserData\"'
    }
    else {
        'start "" "generalszh.exe" -win -userDataDir ".\UserData\"'
    }
    @"
@echo off
pushd "%~dp0"
$runLaunchLine
popd
"@ | Set-Content -LiteralPath (Join-Path $gameRoot "Run-GeneralsAP.cmd") -Encoding ASCII
    $copiedFiles.Add("Run-GeneralsAP.cmd") | Out-Null

    $vendorMetadata = Get-Content -LiteralPath (Join-Path $repoRoot "vendor\archipelago\vendor.json") -Raw | ConvertFrom-Json
    if ($contentBound) {
        $apworldVersion = $binding.apworldVersion
        $slotDataVersion = 3
        $logicModel = "generalszh-foundry-v1"
    }
    else {
        $worldMetadata = Get-Content -LiteralPath (Join-Path $apworldSource "archipelago.json") -Raw | ConvertFrom-Json
        $constantsText = Get-Content -LiteralPath (Join-Path $apworldSource "constants.py") -Raw
        $apworldVersion = [string]$worldMetadata.world_version
        $slotDataVersion = if ($constantsText -match "SLOT_DATA_VERSION\s*=\s*(\d+)") { [int]$Matches[1] } else { 2 }
        $logicModel = if ($constantsText -match "LOGIC_MODEL\s*=\s*`"([^`"]+)`"") { $Matches[1] } else { "generalszh-alpha-grouped-v1" }
    }
    $checkoutCommit = Get-GitValue -RepoRoot $repoRoot -Arguments @("rev-parse", "HEAD") -Fallback "unknown"
    $sourceDetails = if ($SourceArchiveUrl) {
        "Download the corresponding source archive from $SourceArchiveUrl`r`nSHA-256 $SourceArchiveSha256"
    }
    else {
        "A corresponding source archive was not supplied. Before distribution, supply the corresponding source and build inputs for the binaries actually packaged."
    }

    @"
GeneralsAP source and license

See LICENSE.md for the GPLv3 license and additional terms.
$sourceDetails

Packaging checkout commit $checkoutCommit
The packaging checkout identifies the scripts used to create this overlay. Build provenance requires a separate matching build record.
"@ | Set-Content -LiteralPath (Join-Path $docsRoot "SOURCE.txt") -Encoding UTF8

    $bridgeInstructions = switch ($manifestBridgeKind) {
        "real" {
    @"
1. Clone your healthy Zero Hour runtime into a separate writable directory.
2. Overlay payload\Game into that clone. The launcher uses the clone's UserData directory.
3. Install the matching Generals Zero Hour APWorld on the Archipelago generator and use the host's room address and your assigned slot.
4. From Command Prompt start the packaged bridge using the absolute UserData\Archipelago path under the same clone.

GeneralsAPBridge.exe --archipelago-dir "C:\Games\MyGeneralsAP\UserData\Archipelago" --connect "HOST:PORT" --slot-name "YOUR SLOT"

Run this from payload\Bridge. Add --password if your room requires one. Wait for the bridge to connect and write verified slot data, then run Run-GeneralsAP.cmd in the clone.
"@
        }
        "file_bridge" { "This package includes a file-mode test bridge. Use it for offline staging and see TESTING.md for the seeded bridge fixture." }
        default { "This package omits the bridge. Use it for overlay inspection. Obtain a matching real AP network bridge and APWorld before multiplayer setup." }
    }
    if ($contentBound) {
        $bridgeInstructions = "The selected bridge requires the Microsoft .NET 8 Runtime for its architecture. Keep the bridge EXE, DLL, .deps.json and .runtimeconfig.json together.`r`n`r`n$bridgeInstructions"
    }
    if ($NativeBuildReceipt) {
        $bridgeInstructions = @"
Copy the game overlay to a writable clone of your Zero Hour install. From payload\Bridge, run:

GeneralsAPBridge.exe --prepare-player-clone "C:\Games\MyGeneralsAP"

Setup composes the Archipelago menu and string additions using the clone's game archives. Start the bridge for your assigned room and slot:

GeneralsAPBridge.exe --archipelago-dir "C:\Games\MyGeneralsAP\UserData\Archipelago" --connect "HOST:PORT" --slot-name "YOUR SLOT"

When the bridge reports the verified slot, start Run-GeneralsAP.cmd in the clone and open Archipelago from the main menu.

The selected bridge requires the Microsoft .NET 8 Runtime for its architecture. Keep its four files together. Install the matching Generals Zero Hour APWorld on the Archipelago generator.
"@
    }
    @"
GeneralsAP external bridge setup

$bridgeInstructions

The game and bridge share the selected clone's UserData\Archipelago directory.
"@ | Set-Content -LiteralPath (Join-Path $docsRoot "BRIDGE-SETUP.txt") -Encoding UTF8

    $manifest = [ordered]@{
        packageVersion = $PackageVersion
        releaseChannel = "alpha"
        generalsApCommit = if ($contentBound) { $binding.generalsApCommit } else { $checkoutCommit }
        superHackersRef = if ($contentBound) { $binding.superHackersRef } else { "unverified" }
        archipelagoVersion = [string]$vendorMetadata.upstream.current_release_tag
        apworldName = "generalszh.apworld"
        apworldVersion = $apworldVersion
        bridgeVersion = if ($contentBound) { $binding.bridgeVersion } else { 1 }
        bridgeBundled = $bridgeBundled
        bridgeKind = $manifestBridgeKind
        slotDataVersion = $slotDataVersion
        logicModel = $logicModel
        requiresExternalBasePatcher = $false
        requiredBaseGame = "Command & Conquer Generals Zero Hour 1.04-compatible healthy install"
        retailAssetsIncluded = $false
        userDataDirRequired = $true
        launchArgs = @("-win", "-userDataDir", ".\UserData\")
        payload = [ordered]@{
            gameOverlayFiles = @($copiedFiles | Sort-Object)
            forbiddenRetailExtensions = @(".big")
            bridgePath = $bridgeManifestPath
            apworldPayload = if ($contentBound) { "apworld" } else { "folder" }
        }
    }
    if ($contentBound) {
        $manifest.contentBoundInspection = $true
    }
    if ($NativeBuildReceipt) {
        $manifest.playerSetup = $true
    }

    $manifestPath = Join-Path $packageRoot "GeneralsAP-Release-Manifest.json"
    ($manifest | ConvertTo-Json -Depth 8) + [Environment]::NewLine | Set-Content -LiteralPath $manifestPath -Encoding UTF8

    $packagePurpose = if ($contentBound) {
        "Content-bound Foundry inspection package. Runtime and bridge acceptance and corresponding-source distribution are separate release steps."
    }
    else { "GeneralsAP alpha overlay staging package." }
    $d3d8Note = if ($d3d8Bundled) {
        "Optional d3d8.dll wrapper included in payload\Game\d3d8.dll (supplied via -D3d8DllPath)."
    }
    else {
        "No external d3d8.dll wrapper is bundled. Retail-1.04 GenTool is binary-incompatible with custom-compiled SuperHackers executables; pass -D3d8DllPath <path> only if supplying a compatible DX8 wrapper (e.g., d3d8to9/DXVK)."
    }
    $qolNote = if ($EnableQoLLaunchFlags) {
        "Run-GeneralsAP.cmd enables native SuperHackers QoL launch flags (-borderless -quickstart -winCursors). Optional CLI flags: -noZoomLimit, -maxCameraHeight <height>, -playAudioInBackground, -noAudioInBackground, -noFPSLimit. User-configurable in Options.ini: BorderlessWindow, DisableZoomLimit, MaxCameraHeight, PlayAudioInBackground."
    }
    else {
        "Run-GeneralsAP.cmd uses default flags (-win -userDataDir "".\UserData\""). Pass -EnableQoLLaunchFlags to enable -borderless -quickstart -winCursors, or add -borderless, -noZoomLimit, -maxCameraHeight <height>, -playAudioInBackground, -noAudioInBackground, or -noFPSLimit manually (or configure BorderlessWindow, DisableZoomLimit, MaxCameraHeight, PlayAudioInBackground in Options.ini)."
    }
    @"
$packagePurpose

This package is not a standalone Zero Hour install.

Apply payload\Game onto a cloned healthy Zero Hour runtime. Use payload\Docs\BRIDGE-SETUP.txt for bridge and launch setup.
See payload\Docs\LICENSE.md and payload\Docs\SOURCE.txt for license and source details.
Do not copy retail .big archives into this package.

QoL & Graphics Notes:
- $qolNote
- $d3d8Note
"@ | Set-Content -LiteralPath (Join-Path $packageRoot "README-PACKAGE.txt") -Encoding UTF8

    Assert-NoRetailArchives -PackageRoot $packageRoot
    Invoke-PackageValidation -PackageRoot $packageRoot
    return $bridgeBundled
}

foreach ($destination in @($finalRoot, $finalZip)) {
    if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($destination)).TrimEnd("\", "/") -ne $OutputDir.TrimEnd("\", "/")) {
        throw "Package destination escaped OutputDir: $destination"
    }
    Assert-NoReparsePath -Path $destination
    if (Test-Path -LiteralPath $destination) {
        throw "Package version already exists. Choose a new version or output directory: $destination"
    }
}

$stagingRoot = Join-Path $OutputDir (".GeneralsAP-stage-" + [guid]::NewGuid().ToString("N"))
$stagePackage = Join-Path $stagingRoot "package"
$stageZip = Join-Path $stagingRoot "$packageName.zip"
New-Item -ItemType Directory -Path $stagingRoot | Out-Null
try {
    $bridgeBundled = New-StagedAlphaPackage -PackageRoot $stagePackage
    if (-not $NoZip) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($stagePackage, $stageZip)
        Invoke-PackageValidation -ZipPath $stageZip
    }
    Assert-NoReparsePath -Path $finalRoot
    Assert-NoReparsePath -Path $finalZip
    if ((Test-Path -LiteralPath $finalRoot) -or (Test-Path -LiteralPath $finalZip)) {
        throw "Package version appeared during staging. Choose a new version or output directory."
    }
    [IO.Directory]::Move($stagePackage, $finalRoot)
    if (-not $NoZip) {
        try {
            [IO.File]::Move($stageZip, $finalZip)
        }
        catch {
            Assert-NoReparsePath -Path $finalRoot
            [IO.Directory]::Move($finalRoot, $stagePackage)
            throw
        }
        Write-Host ("Wrote package zip: {0}" -f $finalZip)
    }
}
finally {
    if ([IO.Path]::GetDirectoryName($stagingRoot).TrimEnd("\", "/") -eq $OutputDir.TrimEnd("\", "/")) {
        Assert-NoReparsePath -Path $stagingRoot
        Remove-Item -LiteralPath $stagingRoot -Recurse -Force
    }
}

Write-Host ("Wrote package root: {0}" -f $finalRoot)
Write-Host ("Bridge bundled: {0}" -f $bridgeBundled)
Write-Host ("Retail assets included: false")
