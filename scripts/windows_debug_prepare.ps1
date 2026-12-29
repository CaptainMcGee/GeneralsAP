[CmdletBinding()]
param(
    [switch]$Rebuild,
    [string]$Preset = "win32-vcpkg-debug",
    [string]$RuntimeConfiguration = "Debug",
    [string]$ReferenceRuntimeDir = "",
    [switch]$UseReferenceExecutable,
    [ValidateSet("reference-clean", "demo-playable", "demo-ai-stress", "archipelago-bisect", "archipelago-current")]
    [string]$RuntimeProfile = "reference-clean",
    [ValidateSet("categorized", "individual", "per_general")]
    [string]$UnitGranularity = "categorized",
    [ValidateSet("categorized", "individual", "per_general")]
    [string]$BuildingGranularity = "categorized",
    [ValidateSet("categorized", "individual", "per_general")]
    [string]$UpgradeGranularity = "categorized"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
}

function Get-RuntimeProfilesManifestPath {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    return (Join-Path $RepoRoot "Data\Archipelago\runtime_profiles\profiles.json")
}

function Invoke-External {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [string]$WorkingDirectory = ""
    )

    if ($WorkingDirectory) {
        Push-Location $WorkingDirectory
    }

    try {
        & $FilePath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$FilePath exited with code $LASTEXITCODE"
        }
    }
    finally {
        if ($WorkingDirectory) {
            Pop-Location
        }
    }
}

function Invoke-Robocopy {
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    & robocopy $Source $Destination @Arguments
    $code = $LASTEXITCODE
    if ($code -gt 7) {
        throw "robocopy failed with exit code $code"
    }
}

function Get-VsWherePath {
    $candidate = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path -LiteralPath $candidate) {
        return $candidate
    }

    $command = Get-Command vswhere.exe -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    throw "vswhere.exe not found. Install Visual Studio 2022 with the C++ workload."
}

function Import-VsDevEnvironment {
    $vswhere = Get-VsWherePath
    $installationPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $installationPath) {
        throw "Unable to locate a Visual Studio installation with x86/x64 C++ tools."
    }

    $vsDevCmd = Join-Path $installationPath "Common7\Tools\VsDevCmd.bat"
    if (-not (Test-Path -LiteralPath $vsDevCmd)) {
        throw "VsDevCmd.bat not found at $vsDevCmd"
    }

    $envDump = & cmd.exe /s /c "`"$vsDevCmd`" -no_logo -arch=x86 -host_arch=x64 >nul && set"
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to import Visual Studio developer environment from $vsDevCmd"
    }

    foreach ($line in $envDump) {
        if ($line -notmatch "=") {
            continue
        }
        $name, $value = $line -split "=", 2
        Set-Item -Path "Env:$name" -Value $value
    }

    if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
        throw "cl.exe is still not available after importing the Visual Studio developer environment."
    }
    if (-not $env:INCLUDE) {
        throw "INCLUDE is not set after importing the Visual Studio developer environment."
    }
}

function Assert-VcpkgRoot {
    if (-not $env:VCPKG_ROOT) {
        throw "VCPKG_ROOT is not set. Install/configure vcpkg before running this script."
    }
    if (-not (Test-Path -LiteralPath $env:VCPKG_ROOT)) {
        throw "VCPKG_ROOT points to a path that does not exist: $($env:VCPKG_ROOT)"
    }
}

function Resolve-ReferenceRuntimeDirectory {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [string]$RequestedPath
    )

    if ($RequestedPath) {
        return [System.IO.Path]::GetFullPath($RequestedPath)
    }

    if ($env:GENERALS_REFERENCE_RUNTIME_DIR) {
        return [System.IO.Path]::GetFullPath($env:GENERALS_REFERENCE_RUNTIME_DIR)
    }

    $candidates = @(
        (Join-Path $RepoRoot "build\win32-vcpkg-debug\GeneralsMD\Debug")
    )
    if ($RepoRoot -match '[\\/]\.codex[\\/]worktrees[\\/][^\\/]+[\\/]') {
        $candidates += (Join-Path ([System.IO.Path]::GetFullPath((Join-Path $RepoRoot "..\..\.."))) "build\win32-vcpkg-debug\GeneralsMD\Debug")
    }

    foreach ($candidate in $candidates) {
        if ((Test-Path -LiteralPath (Join-Path $candidate "generalszh.exe")) -or
            (Test-Path -LiteralPath (Join-Path $candidate "INIZH.big"))) {
            return $candidate
        }
    }

    return ""
}

function Get-RuntimeDirectory {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$Preset,
        [Parameter(Mandatory = $true)][string]$RuntimeConfiguration
    )

    $runtimeDir = Join-Path $RepoRoot ("build\{0}\GeneralsMD\{1}" -f $Preset, $RuntimeConfiguration)
    $exePath = Join-Path $runtimeDir "generalszh.exe"
    if (-not (Test-Path -LiteralPath $exePath)) {
        throw "Expected debug runtime executable was not found at $exePath"
    }

    return $runtimeDir
}

function Remove-DirectoryRobust {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return
    }

    $attemptErrors = @()
    for ($attempt = 1; $attempt -le 3; ++$attempt) {
        try {
            Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop
            if (-not (Test-Path -LiteralPath $Path)) {
                return
            }
        }
        catch {
            $attemptErrors += $_.Exception.Message
        }

        & cmd.exe /c "rmdir /s /q `"$Path`"" | Out-Null
        if (-not (Test-Path -LiteralPath $Path)) {
            return
        }

        Start-Sleep -Milliseconds (250 * $attempt)
    }

    $message = ($attemptErrors | Where-Object { $_ } | Select-Object -Unique) -join " | "
    if (-not $message) {
        $message = "Directory still exists after repeated deletion attempts."
    }
    throw "Failed to remove build directory '$Path'. $message"
}

function Resolve-PythonCommand {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python) {
        return ,@($python.Source)
    }

    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        return ,@($py.Source, "-3")
    }

    $fallback = Join-Path $env:LocalAppData "Programs\Python\Python312\python.exe"
    if (Test-Path -LiteralPath $fallback) {
        return ,@($fallback)
    }

    throw "Unable to locate python.exe or py.exe. Install Python 3 and make it available from PowerShell."
}

function Load-RuntimeProfilesManifest {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    $manifestPath = Get-RuntimeProfilesManifestPath -RepoRoot $RepoRoot
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        throw "Runtime profiles manifest not found at $manifestPath"
    }

    return Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
}

function Resolve-RuntimeProfileConfig {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$ProfileName,
        [Parameter(Mandatory = $true)]$Manifest
    )

    $profileProperty = $Manifest.profiles.PSObject.Properties[$ProfileName]
    if (-not $profileProperty) {
        $knownProfiles = ($Manifest.profiles.PSObject.Properties.Name | Sort-Object) -join ", "
        throw "Unknown runtime profile '$ProfileName'. Known profiles: $knownProfiles"
    }

    $profile = $profileProperty.Value
    $roots = New-Object System.Collections.Generic.List[string]
    $lineage = New-Object System.Collections.Generic.List[string]
    $visited = New-Object System.Collections.Generic.HashSet[string]([System.StringComparer]::OrdinalIgnoreCase)

    function Resolve-RuntimeProfileLayer {
        param([string]$Name)

        if (-not $visited.Add($Name)) {
            throw "Runtime profile inheritance cycle detected at '$Name'"
        }

        $layerProperty = $Manifest.profiles.PSObject.Properties[$Name]
        if (-not $layerProperty) {
            throw "Runtime profile '$ProfileName' inherits unknown profile '$Name'"
        }

        $layer = $layerProperty.Value
        $inheritsProperty = $layer.PSObject.Properties["inherits"]
        if ($inheritsProperty -and $inheritsProperty.Value) {
            Resolve-RuntimeProfileLayer -Name ([string]$inheritsProperty.Value)
        }

        $layerRoot = Join-Path $RepoRoot $layer.root
        if (-not (Test-Path -LiteralPath $layerRoot -PathType Container)) {
            throw "Runtime profile root does not exist for '$Name': $layerRoot"
        }

        $roots.Add($layerRoot) | Out-Null
        $lineage.Add($Name) | Out-Null
    }

    Resolve-RuntimeProfileLayer -Name $ProfileName

    return [PSCustomObject]@{
        Name = $ProfileName
        Description = [string]$profile.description
        Roots = @($roots)
        Lineage = @($lineage)
        ArchipelagoIni = [System.IO.Path]::GetFullPath((Join-Path $RepoRoot $profile.archipelago_ini))
        UnlockableChecksIni = [System.IO.Path]::GetFullPath((Join-Path $RepoRoot $profile.unlockable_checks_ini))
    }
}

function Ensure-UserDataFolders {
    param([Parameter(Mandatory = $true)][string]$RuntimeDir)

    foreach ($relativePath in @("UserData", "UserData\Archipelago")) {
        New-Item -ItemType Directory -Force -Path (Join-Path $RuntimeDir $relativePath) | Out-Null
    }
}

function Assert-DebugRuntimeLayout {
    param([Parameter(Mandatory = $true)][string]$RuntimeDir)

    $requiredDirectories = @(
        "Data",
        "Data\Cursors",
        "Data\English",
        "Data\INI",
        "Data\Movies",
        "Data\Scripts",
        "Data\WaterPlane",
        "MSS",
        "ZH_Generals"
    )

    $requiredFiles = @(
        "generalszh.exe",
        "zlib1.dll",
        "BINKW32.DLL",
        "mss32.dll",
        "DebugWindow.dll",
        "AudioEnglishZH.big",
        "AudioZH.big",
        "EnglishZH.big",
        "gensecZH.big",
        "INIZH.big",
        "MapsZH.big",
        "Music.big",
        "MusicZH.big",
        "PatchData.big",
        "PatchINI.big",
        "PatchZH.big",
        "ShadersZH.big",
        "SpeechEnglishZH.big",
        "SpeechZH.big",
        "TerrainZH.big",
        "TexturesZH.big",
        "W3DEnglishZH.big",
        "W3DZH.big",
        "WindowZH.big"
    )

    $missing = New-Object System.Collections.Generic.List[string]

    foreach ($relativePath in $requiredDirectories) {
        if (-not (Test-Path -LiteralPath (Join-Path $RuntimeDir $relativePath) -PathType Container)) {
            $missing.Add($relativePath)
        }
    }

    foreach ($relativePath in $requiredFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $RuntimeDir $relativePath) -PathType Leaf)) {
            $missing.Add($relativePath)
        }
    }

    if ($missing.Count -gt 0) {
        $message = ($missing | Sort-Object | ForEach-Object { " - $_" }) -join [Environment]::NewLine
        throw "Direct debug runtime is incomplete at '$RuntimeDir'. Missing required runtime entries:`n$message"
    }
}

function Backup-RuntimeFiles {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeDir,
        [Parameter(Mandatory = $true)][string[]]$RelativePaths
    )

    $backupRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("GeneralsAP-DebugRuntimeFiles-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

    foreach ($relativePath in $RelativePaths) {
        $sourcePath = Join-Path $RuntimeDir $relativePath
        if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
            continue
        }

        $destinationPath = Join-Path $backupRoot $relativePath
        $destinationDir = Split-Path -Path $destinationPath -Parent
        New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
        Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Force
    }

    return $backupRoot
}

function Restore-RuntimeFiles {
    param(
        [Parameter(Mandatory = $true)][string]$BackupRoot,
        [Parameter(Mandatory = $true)][string]$RuntimeDir
    )

    if (-not (Test-Path -LiteralPath $BackupRoot)) {
        return
    }

    $backupFiles = Get-ChildItem -LiteralPath $BackupRoot -Recurse -File -ErrorAction SilentlyContinue
    foreach ($file in $backupFiles) {
        $relativePath = $file.FullName.Substring($BackupRoot.Length + 1)
        $destinationPath = Join-Path $RuntimeDir $relativePath
        $destinationDir = Split-Path -Path $destinationPath -Parent
        New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $destinationPath -Force
    }

    Remove-Item -LiteralPath $BackupRoot -Recurse -Force
}

function Mirror-ReferenceRuntimeTree {
    param(
        [Parameter(Mandatory = $true)][string]$SourceRuntimeDir,
        [Parameter(Mandatory = $true)][string]$TargetRuntimeDir
    )

    # Additive directory copy (/E) rather than destructive /MIR so target-local artifacts are never purged.
    & robocopy $SourceRuntimeDir $TargetRuntimeDir /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD UserData UserDataProbe
    $code = $LASTEXITCODE
    if ($code -gt 7) {
        throw "robocopy failed with exit code $code"
    }
}

function Clear-ArchipelagoRuntimeOverlayTargets {
    param([Parameter(Mandatory = $true)][string]$RuntimeDir)

    $overlayTargets = @(
        "Data\INI\Archipelago.ini",
        "Data\INI\ArchipelagoChallengeUnitProtection.ini",
        "Data\INI\UnlockableChecksDemo.ini",
        "Data\INI\CommandMap.ini",
        "Data\INI\CommandMapDebug.ini",
        "Data\INI\CommandMapDebug",
        "Data\INI\CommandMapDemo",
        "Data\INI\PlayerTemplate\zz_APCoalitionPlayerTemplate.ini",
        "Data\INI\ControlBarScheme\zz_APCoalitionControlBarScheme.ini",
        "Data\INI\CommandButton\zz_APCoalitionCommandButtons.ini",
        "Data\INI\CommandSet\zz_APCoalitionCommandSets.ini",
        "Data\INI\Object\zz_APCoalitionObjects.ini",
        "MappedImages\HandCreated\zz_ArchipelagoLock.ini",
        "MappedImages\HandCreated\HandCreatedMappedImages.INI",
        "MappedImages\TextureSize_512\HandCreatedMappedImages.INI"
    )

    foreach ($relativePath in $overlayTargets) {
        $targetPath = Join-Path $RuntimeDir $relativePath
        if (-not (Test-Path -LiteralPath $targetPath)) {
            continue
        }

        $item = Get-Item -LiteralPath $targetPath
        if ($item.PSIsContainer) {
            Remove-Item -LiteralPath $targetPath -Recurse -Force
        }
        else {
            Remove-Item -LiteralPath $targetPath -Force
        }
    }
}

function Apply-RuntimeProfileFiles {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeDir,
        [Parameter(Mandatory = $true)][string[]]$ProfileRoots
    )

    foreach ($profileRoot in $ProfileRoots) {
        $profileFiles = Get-ChildItem -LiteralPath $profileRoot -Recurse -File -ErrorAction SilentlyContinue
        foreach ($file in $profileFiles) {
            $relativePath = $file.FullName.Substring($profileRoot.Length + 1)
            $destinationPath = Join-Path $RuntimeDir $relativePath
            $destinationDir = Split-Path -Path $destinationPath -Parent
            New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null
            Copy-Item -LiteralPath $file.FullName -Destination $destinationPath -Force
        }
    }
}

function Sync-ReferenceRuntimeAssets {
    param(
        [Parameter(Mandatory = $true)][string]$SourceRuntimeDir,
        [Parameter(Mandatory = $true)][string]$TargetRuntimeDir,
        [switch]$SyncExecutable
    )

    $sourceFull = [System.IO.Path]::GetFullPath($SourceRuntimeDir)
    $targetFull = [System.IO.Path]::GetFullPath($TargetRuntimeDir)
    if ($sourceFull.Equals($targetFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        return
    }

    # Validate that the reference directory has game assets. Some Steam/TUC
    # installs do not ship a loose top-level MappedImages directory, so do not
    # require it for launch prep.
    # but don't require generalszh.exe — the exe comes from the build, not the reference.
    $requiredAssetEntries = @("Data", "INIZH.big")
    $missingAssets = New-Object System.Collections.Generic.List[string]
    foreach ($entry in $requiredAssetEntries) {
        $entryPath = Join-Path $sourceFull $entry
        if (-not (Test-Path -LiteralPath $entryPath)) {
            $missingAssets.Add($entry)
        }
    }
    if ($missingAssets.Count -gt 0) {
        $message = ($missingAssets | ForEach-Object { " - $_" }) -join [Environment]::NewLine
        throw "Reference runtime directory is missing required game assets at '$sourceFull':`n$message"
    }

    $currentExecutableBackup = $null
    try {
        if (-not $SyncExecutable) {
            $currentExecutableBackup = Backup-RuntimeFiles -RuntimeDir $targetFull -RelativePaths @("generalszh.exe", "generalszh.pdb", "Game.dat", "zlib1.dll")
        }

        Mirror-ReferenceRuntimeTree -SourceRuntimeDir $sourceFull -TargetRuntimeDir $targetFull

        if (-not $SyncExecutable -and $currentExecutableBackup) {
            Restore-RuntimeFiles -BackupRoot $currentExecutableBackup -RuntimeDir $targetFull
            $currentExecutableBackup = $null
        }
    }
    finally {
        if ($currentExecutableBackup) {
            Restore-RuntimeFiles -BackupRoot $currentExecutableBackup -RuntimeDir $targetFull
        }
    }
}

function Assert-ReferenceExecutableSync {
    param(
        [Parameter(Mandatory = $true)][string]$ReferenceRuntimeDir,
        [Parameter(Mandatory = $true)][string]$RuntimeDir
    )

    foreach ($fileName in @("generalszh.exe", "Game.dat")) {
        $referenceFile = Join-Path $ReferenceRuntimeDir $fileName
        $runtimeFile = Join-Path $RuntimeDir $fileName
        if (-not (Test-Path -LiteralPath $referenceFile -PathType Leaf)) {
            throw "Reference runtime file missing: $referenceFile"
        }
        if (-not (Test-Path -LiteralPath $runtimeFile -PathType Leaf)) {
            throw "Prepared runtime file missing after sync: $runtimeFile"
        }

        $referenceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $referenceFile).Hash
        $runtimeHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $runtimeFile).Hash
        if ($referenceHash -ne $runtimeHash) {
            throw "Reference executable sync failed for $fileName. Expected hash $referenceHash but found $runtimeHash."
        }
    }
}

$repoRoot = Get-RepoRoot
if ($Preset -notmatch '^[A-Za-z0-9._-]+$') {
    throw "Invalid CMake preset name '$Preset'. Allowed characters: A-Z, a-z, 0-9, '.', '_', '-'."
}
$buildRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot "build"))
$buildDir = [System.IO.Path]::GetFullPath((Join-Path $buildRoot $Preset))
if (-not $buildDir.StartsWith($buildRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Resolved build directory '$buildDir' escapes '$buildRoot'."
}
$referenceRuntimeDir = Resolve-ReferenceRuntimeDirectory -RepoRoot $repoRoot -RequestedPath $ReferenceRuntimeDir
$runtimeProfilesManifest = Load-RuntimeProfilesManifest -RepoRoot $repoRoot
$runtimeProfileConfig = Resolve-RuntimeProfileConfig -RepoRoot $repoRoot -ProfileName $RuntimeProfile -Manifest $runtimeProfilesManifest

if ($Rebuild -and (Test-Path -LiteralPath $buildDir)) {
    Remove-DirectoryRobust -Path $buildDir
}

Import-VsDevEnvironment
Assert-VcpkgRoot

Invoke-External -FilePath "cmake" -Arguments @("--preset", $Preset) -WorkingDirectory $repoRoot
Invoke-External -FilePath "cmake" -Arguments @("--build", "--preset", $Preset, "--target", "archipelago_config", "z_generals") -WorkingDirectory $repoRoot

$runtimeDir = Get-RuntimeDirectory -RepoRoot $repoRoot -Preset $Preset -RuntimeConfiguration $RuntimeConfiguration
Ensure-UserDataFolders -RuntimeDir $runtimeDir
if ($referenceRuntimeDir) {
    Sync-ReferenceRuntimeAssets -SourceRuntimeDir $referenceRuntimeDir -TargetRuntimeDir $runtimeDir -SyncExecutable:$UseReferenceExecutable
    if ($UseReferenceExecutable) {
        Assert-ReferenceExecutableSync -ReferenceRuntimeDir $referenceRuntimeDir -RuntimeDir $runtimeDir
    }
}
Clear-ArchipelagoRuntimeOverlayTargets -RuntimeDir $runtimeDir
Apply-RuntimeProfileFiles -RuntimeDir $runtimeDir -ProfileRoots $runtimeProfileConfig.Roots
$generatedProtectionIni = Join-Path $buildDir "Data\INI\ArchipelagoChallengeUnitProtection.ini"
$runtimeProtectionIni = Join-Path $runtimeDir "Data\INI\ArchipelagoChallengeUnitProtection.ini"
if ((-not (Test-Path -LiteralPath $runtimeProtectionIni -PathType Leaf)) -and (Test-Path -LiteralPath $generatedProtectionIni -PathType Leaf)) {
    $runtimeProtectionDir = Split-Path -Path $runtimeProtectionIni -Parent
    New-Item -ItemType Directory -Force -Path $runtimeProtectionDir | Out-Null
    Copy-Item -LiteralPath $generatedProtectionIni -Destination $runtimeProtectionIni -Force
}
$rewardScript = Join-Path $repoRoot "scripts\archipelago_apply_mission_check_rewards.py"
$runtimeChecksIni = Join-Path $runtimeDir "Data\INI\UnlockableChecksDemo.ini"
if ((Test-Path -LiteralPath $rewardScript -PathType Leaf) -and (Test-Path -LiteralPath $runtimeChecksIni -PathType Leaf)) {
    $pythonCommand = Resolve-PythonCommand
    $pythonExe = $pythonCommand[0]
    $pythonArgs = @()
    if ($pythonCommand.Length -gt 1) {
        $pythonArgs += $pythonCommand[1..($pythonCommand.Length - 1)]
    }
    $pythonArgs += @($rewardScript, "--ini", $runtimeChecksIni)
    Invoke-External -FilePath $pythonExe -Arguments $pythonArgs -WorkingDirectory $repoRoot
}
# Regenerate Archipelago.ini with granularity overrides when any granularity is non-default.
# This replaces the runtime profile's pre-baked INI with a freshly generated one that
# decomposes categorized groups into individual or per-general items as requested.
# When all granularities are "categorized" (default), the profile's INI is used as-is.
$anyGranularityOverride = ($UnitGranularity -ne "categorized") -or ($BuildingGranularity -ne "categorized") -or ($UpgradeGranularity -ne "categorized")
if ($anyGranularityOverride) {
    $generateIniScript = Join-Path $repoRoot "scripts\archipelago_generate_ini.py"
    $runtimeArchipelagoIni = Join-Path $runtimeDir "Data\INI\Archipelago.ini"
    $pythonCommand = Resolve-PythonCommand
    $pythonExe = $pythonCommand[0]
    $pythonArgs = @()
    if ($pythonCommand.Length -gt 1) {
        $pythonArgs += $pythonCommand[1..($pythonCommand.Length - 1)]
    }
    $pythonArgs += @(
        $generateIniScript,
        "--runtime-schema", "current",
        "--output", $runtimeArchipelagoIni,
        "--unit-granularity", $UnitGranularity,
        "--building-granularity", $BuildingGranularity,
        "--upgrade-granularity", $UpgradeGranularity
    )
    Invoke-External -FilePath $pythonExe -Arguments $pythonArgs -WorkingDirectory $repoRoot
    $validateIniScript = Join-Path $repoRoot "scripts\archipelago_validate_ini.py"
    if (Test-Path -LiteralPath $validateIniScript -PathType Leaf) {
        $validateArgs = @()
        if ($pythonCommand.Length -gt 1) {
            $validateArgs += $pythonCommand[1..($pythonCommand.Length - 1)]
        }
        $validateArgs += @($validateIniScript, "--ini", $runtimeArchipelagoIni)
        Invoke-External -FilePath $pythonExe -Arguments $validateArgs -WorkingDirectory $repoRoot
    }
    Write-Host ("Regenerated Archipelago.ini with granularity: units={0}, buildings={1}, upgrades={2}" -f $UnitGranularity, $BuildingGranularity, $UpgradeGranularity)
}
Assert-DebugRuntimeLayout -RuntimeDir $runtimeDir

$preparedExeHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $runtimeDir "generalszh.exe")).Hash

Write-Host ("Prepared direct debug runtime: {0}" -f $runtimeDir)
if ($referenceRuntimeDir) {
    Write-Host ("Synced runtime assets from: {0}" -f $referenceRuntimeDir)
    if ($UseReferenceExecutable) {
        Write-Host "Using reference runtime executable (generalszh.exe/Game.dat) from the known-good debug build."
    }
}
Write-Host ("Runtime profile: {0}" -f $runtimeProfileConfig.Name)
Write-Host ("Runtime profile description: {0}" -f $runtimeProfileConfig.Description)
Write-Host ("Runtime profile lineage: {0}" -f ($runtimeProfileConfig.Lineage -join " -> "))
if ($anyGranularityOverride) {
    Write-Host ("Archipelago.ini: regenerated with granularity (units={0}, buildings={1}, upgrades={2})" -f $UnitGranularity, $BuildingGranularity, $UpgradeGranularity)
}
else {
    Write-Host ("Staged Archipelago.ini from: {0}" -f $runtimeProfileConfig.ArchipelagoIni)
}
Write-Host ("Staged UnlockableChecksDemo.ini from: {0}" -f $runtimeProfileConfig.UnlockableChecksIni)
Write-Host ("Prepared generalszh.exe SHA256: {0}" -f $preparedExeHash)
$runtimeDir
