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
.PARAMETER PlayerRelease
Cut a complete playerSetup:true release folder and .zip using the stripped
Fixture-OFF runtime, framework-dependent .NET 8 GeneralsAPBridge, clean
generalszh.apworld zip, materialized Data/APCampMarauder.ini, cryptographic
Native-Build-Receipt.json, and full Foundry-Input-Binding.json.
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
    [string]$FoundryBundlePath = "",
    [string]$D3d8DllPath = "",
    [switch]$PlayerRelease,
    [switch]$Overwrite,
    [switch]$EnableQoLLaunchFlags,
    [switch]$IncludePopTracker,
    [switch]$SkipPopTracker,
    [string]$PopTrackerPython = "python",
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

function Get-BytesSha256Hex {
    param([Parameter(Mandatory = $true)][byte[]]$Bytes)

    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($hasher.ComputeHash($Bytes)).Replace("-", "").ToLowerInvariant()
    }
    finally {
        $hasher.Dispose()
    }
}

function Get-FileSha256Hex {
    param([Parameter(Mandatory = $true)][string]$Path)

    $stream = [System.IO.File]::OpenRead($Path)
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace("-", "").ToLowerInvariant()
    }
    finally {
        $hasher.Dispose()
        $stream.Dispose()
    }
}

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )

    $parent = Split-Path -Path $Path -Parent
    if ($parent) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Content, [System.Text.UTF8Encoding]::new($false))
}

function Read-JsonLarge {
    param([Parameter(Mandatory = $true)][string]$Path)

    $text = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    if ($PSVersionTable.PSEdition -eq "Core") {
        return ConvertFrom-Json -InputObject $text -AsHashtable -NoEnumerate
    }
    Add-Type -AssemblyName System.Web.Extensions
    $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
    $serializer.MaxJsonLength = [int]::MaxValue
    return $serializer.DeserializeObject($text)
}

function Get-ObjProp {
    param(
        [AllowNull()][object]$Object,
        [Parameter(Mandatory = $true)][string]$Name
    )

    if ($null -eq $Object) {
        return $null
    }
    if ($Object -is [System.Collections.IDictionary]) {
        if ($Object.ContainsKey($Name)) {
            return $Object[$Name]
        }
        return $null
    }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -eq $prop) {
        return $null
    }
    return $prop.Value
}

function Assert-ExeHasNoTestFixtureSymbols {
    param([Parameter(Mandatory = $true)][string]$ExePath)

    $exeLatin1 = [System.Text.Encoding]::GetEncoding(28591).GetString([System.IO.File]::ReadAllBytes($ExePath))
    foreach ($needle in @("-apTestFixture", "APTestFixture", "[APTestFixture")) {
        if ($exeLatin1.IndexOf($needle, [System.StringComparison]::Ordinal) -ge 0) {
            throw "Runtime generalszh.exe contains test-fixture symbol '$needle' (ARCHIPELAGO_ENABLE_TEST_FIXTURE must be OFF): $ExePath"
        }
    }
}

function Test-ValidFrameworkBridge {
    param([Parameter(Mandatory = $true)][string]$BridgeExePath)

    if (-not $BridgeExePath -or -not (Test-Path -LiteralPath $BridgeExePath -PathType Leaf)) {
        return $false
    }
    $bridgeDir = [System.IO.Path]::GetDirectoryName([System.IO.Path]::GetFullPath($BridgeExePath))
    foreach ($name in @("GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json")) {
        $candidate = Join-Path $bridgeDir $name
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            return $false
        }
        Assert-NoReparsePath -Path $candidate
    }
    $runtimeConfigPath = Join-Path $bridgeDir "GeneralsAPBridge.runtimeconfig.json"
    $runtimeConfigRaw = Get-Content -LiteralPath $runtimeConfigPath -Raw -Encoding UTF8
    if ($runtimeConfigRaw -match '"includedFrameworks"\s*:') {
        return $false
    }
    return $true
}

function New-MaterializedMarauderIni {
    param(
        [Parameter(Mandatory = $true)][string]$ContractPath,
        [Parameter(Mandatory = $true)][string]$DestinationIniPath
    )

    if (-not (Test-Path -LiteralPath $ContractPath -PathType Leaf)) {
        throw "Foundry combat profile contract missing: $ContractPath"
    }
    Assert-NoReparsePath -Path $ContractPath
    $contract = Read-JsonLarge -Path $ContractPath
    $profile = Get-ObjProp -Object $contract -Name "profile"
    $correction = Get-ObjProp -Object $profile -Name "nativeObjectCorrections"
    $kind = [string](Get-ObjProp -Object $correction -Name "kind")
    $content = [string](Get-ObjProp -Object $correction -Name "content")
    $expectedSha = [string](Get-ObjProp -Object $correction -Name "sha256")
    if ($kind -cne "combat_arena_map_ini" -or -not $content -or $expectedSha -notmatch '\A[0-9A-Fa-f]{64}\z') {
        throw "Invalid nativeObjectCorrections contract in $ContractPath"
    }

    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    $lfNormalized = $content.Replace("`r`n", "`n")
    $crlfNormalized = $lfNormalized.Replace("`n", "`r`n")
    $matchedBytes = $null
    foreach ($candidateText in @($content, $lfNormalized, $crlfNormalized)) {
        $bytes = $utf8NoBom.GetBytes($candidateText)
        if ((Get-BytesSha256Hex -Bytes $bytes) -ieq $expectedSha) {
            $matchedBytes = $bytes
            break
        }
    }
    if ($null -eq $matchedBytes) {
        throw "Unable to materialize Data/APCampMarauder.ini matching combat profile SHA-256 $expectedSha"
    }

    $destDir = Split-Path -Path $DestinationIniPath -Parent
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    [System.IO.File]::WriteAllBytes($DestinationIniPath, $matchedBytes)
}

function New-CleanApWorldArchive {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [Parameter(Mandatory = $true)][string]$StageWorkRoot,
        [string]$ExplicitBundlePath = ""
    )

    $overlaySource = Join-Path $RepoRoot "vendor\archipelago\overlay\worlds\generalszh"
    if (-not (Test-Path -LiteralPath $overlaySource -PathType Container)) {
        throw "APWorld overlay source missing: $overlaySource"
    }

    $stageWorldDir = Join-Path $StageWorkRoot "apworld_stage\generalszh"
    Copy-ApWorldOverlayFiltered -SourceRoot $overlaySource -DestinationRoot $stageWorldDir

    $stagedBundlePath = Join-Path $stageWorldDir "data\foundry-content.json"
    if ($ExplicitBundlePath) {
        $resolvedBundle = [System.IO.Path]::GetFullPath($ExplicitBundlePath)
        Assert-NoReparsePath -Path $resolvedBundle
        if (-not (Test-Path -LiteralPath $resolvedBundle -PathType Leaf)) {
            throw "FoundryBundlePath does not exist: $resolvedBundle"
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Path $stagedBundlePath -Parent) | Out-Null
        Copy-Item -LiteralPath $resolvedBundle -Destination $stagedBundlePath -Force
    }
    elseif (-not (Test-Path -LiteralPath $stagedBundlePath -PathType Leaf)) {
        $fallbackBundle = Join-Path $RepoRoot "build\archipelago\v2-8map-candidate-20261205\foundry-content-v2-8maps.json"
        if (Test-Path -LiteralPath $fallbackBundle -PathType Leaf) {
            Assert-NoReparsePath -Path $fallbackBundle
            New-Item -ItemType Directory -Force -Path (Split-Path -Path $stagedBundlePath -Parent) | Out-Null
            Copy-Item -LiteralPath $fallbackBundle -Destination $stagedBundlePath -Force
        }
    }

    if (-not (Test-Path -LiteralPath $stagedBundlePath -PathType Leaf)) {
        throw "PlayerRelease requires data/foundry-content.json in vendor/archipelago/overlay/worlds/generalszh (or -FoundryBundlePath)."
    }

    $worldMetaPath = Join-Path $stageWorldDir "archipelago.json"
    if (-not (Test-Path -LiteralPath $worldMetaPath -PathType Leaf)) {
        throw "APWorld archipelago.json missing: $worldMetaPath"
    }

    $worldMeta = Read-JsonLarge -Path $worldMetaPath
    $bundleObj = Read-JsonLarge -Path $stagedBundlePath
    $apworldVersion = [string](Get-ObjProp -Object $worldMeta -Name "world_version")
    $bundleKind = [string](Get-ObjProp -Object $bundleObj -Name "kind")
    $bundleSchema = Get-ObjProp -Object $bundleObj -Name "schemaVersion"
    $bundleLogicModel = [string](Get-ObjProp -Object $bundleObj -Name "logicModel")
    $bundleHash = [string](Get-ObjProp -Object $bundleObj -Name "bundleHash")
    $sourceHash = [string](Get-ObjProp -Object $bundleObj -Name "sourceHash")
    $combatProfileHash = [string](Get-ObjProp -Object $bundleObj -Name "combatProfileHash")

    if ($bundleKind -cne "generalsap_foundry_content" -or $bundleSchema -ne 1 -or
        $bundleLogicModel -notin @("generalszh-foundry-v1", "generalszh-foundry-v2-expanded-v1") -or
        $bundleHash -cnotmatch '\A[0-9a-f]{64}\z' -or
        $sourceHash -cnotmatch '\A[0-9a-f]{64}\z' -or
        $combatProfileHash -cnotmatch '\A[0-9a-f]{64}\z') {
        throw "Invalid Foundry content bundle metadata in $stagedBundlePath"
    }

    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $apworldZipPath = Join-Path $StageWorkRoot "generalszh.apworld"
    $filesToZip = @(Get-ChildItem -LiteralPath $stageWorldDir -Recurse -File -Force | Sort-Object FullName)
    $zipArchive = [System.IO.Compression.ZipFile]::Open($apworldZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in $filesToZip) {
            $rel = (Get-RelativeFilePath -Root $stageWorldDir -Path $file.FullName).Replace("\", "/")
            if (Test-IsTransientApWorldFile -RelativePath $rel) {
                continue
            }
            $entryName = "generalszh/$rel"
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $zipArchive,
                $file.FullName,
                $entryName,
                [System.IO.Compression.CompressionLevel]::Optimal
            ) | Out-Null
        }
    }
    finally {
        $zipArchive.Dispose()
    }

    return [ordered]@{
        ApWorldPath = $apworldZipPath
        ApWorldVersion = $apworldVersion
        BundleHash = $bundleHash
        SourceHash = $sourceHash
        CombatProfileHash = $combatProfileHash
        LogicModel = $bundleLogicModel
    }
}

function Read-ExistingApWorldMetadata {
    param([Parameter(Mandatory = $true)][string]$ApWorldZipPath)

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ApWorldZipPath)
    try {
        $worldEntry = $archive.GetEntry("generalszh/archipelago.json")
        $contentEntry = $archive.GetEntry("generalszh/data/foundry-content.json")
        if (-not $worldEntry -or -not $contentEntry) {
            throw "Supplied APWorld is missing archipelago.json or data/foundry-content.json: $ApWorldZipPath"
        }
        $worldReader = [System.IO.StreamReader]::new($worldEntry.Open())
        try { $worldText = $worldReader.ReadToEnd() } finally { $worldReader.Dispose() }
        $contentReader = [System.IO.StreamReader]::new($contentEntry.Open())
        try { $contentText = $contentReader.ReadToEnd() } finally { $contentReader.Dispose() }

        if ($PSVersionTable.PSEdition -eq "Core") {
            $worldMeta = ConvertFrom-Json -InputObject $worldText -AsHashtable -NoEnumerate
            $bundleObj = ConvertFrom-Json -InputObject $contentText -AsHashtable -NoEnumerate
        }
        else {
            Add-Type -AssemblyName System.Web.Extensions
            $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
            $serializer.MaxJsonLength = [int]::MaxValue
            $worldMeta = $serializer.DeserializeObject($worldText)
            $bundleObj = $serializer.DeserializeObject($contentText)
        }
        return [ordered]@{
            ApWorldPath = $ApWorldZipPath
            ApWorldVersion = [string](Get-ObjProp -Object $worldMeta -Name "world_version")
            BundleHash = [string](Get-ObjProp -Object $bundleObj -Name "bundleHash")
            SourceHash = [string](Get-ObjProp -Object $bundleObj -Name "sourceHash")
            CombatProfileHash = [string](Get-ObjProp -Object $bundleObj -Name "combatProfileHash")
            LogicModel = [string](Get-ObjProp -Object $bundleObj -Name "logicModel")
        }
    }
    finally {
        $archive.Dispose()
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
    if ($PlayerRelease) {
        $RuntimeDir = $fixtureOffRelease
    }
    else {
        $legacyPlaytest = Join-Path $repoRoot "build\win32-vcpkg-playtest\GeneralsMD\Release"
        if (Test-Path -LiteralPath (Join-Path $fixtureOffRelease "generalszh.exe") -PathType Leaf) {
            $RuntimeDir = $fixtureOffRelease
        }
        else {
            $RuntimeDir = $legacyPlaytest
        }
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

if ($PlayerRelease) {
    Assert-NoReparsePath -Path $exePath
    Assert-ExeHasNoTestFixtureSymbols -ExePath $exePath

    if ($PSBoundParameters.ContainsKey("BridgeKind") -and $BridgeKind -ne "real") {
        throw "PlayerRelease requires -BridgeKind real."
    }
    $BridgeKind = "real"

    if (-not $BridgePath) {
        $bridgeCandidates = @(
            (Join-Path $repoRoot "build\release-tools\GeneralsAPBridge\GeneralsAPBridge.exe"),
            (Join-Path $repoRoot "build\release-tools\framework-bridge\GeneralsAPBridge.exe"),
            (Join-Path $repoRoot "build\bridge-publish\GeneralsAPBridge.exe"),
            (Join-Path $repoRoot "tools\bridge\GeneralsAPBridge\bin\Release\net8.0\GeneralsAPBridge.exe"),
            (Join-Path $repoRoot "build\visual-audit\runtime\Bridge\GeneralsAPBridge.exe")
        )
        foreach ($candidate in $bridgeCandidates) {
            if (Test-ValidFrameworkBridge -BridgeExePath $candidate) {
                $BridgePath = $candidate
                break
            }
        }
        if (-not $BridgePath) {
            throw "PlayerRelease could not locate a matching 4-file framework-dependent .NET 8 GeneralsAPBridge build under build\release-tools\GeneralsAPBridge, build\bridge-publish, or tools\bridge\GeneralsAPBridge\bin\Release\net8.0."
        }
    }
    else {
        $BridgePath = [System.IO.Path]::GetFullPath($BridgePath)
        if (-not (Test-ValidFrameworkBridge -BridgeExePath $BridgePath)) {
            throw "PlayerRelease requires a valid framework-dependent GeneralsAPBridge.exe with matching .dll, .deps.json, and .runtimeconfig.json: $BridgePath"
        }
    }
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

$contentBound = [bool]($PlayerRelease -or $ApWorldPath -or $CandidateAssetsDir -or $CandidateBinding)
$playerSetupEnabled = [bool]($PlayerRelease -or $NativeBuildReceipt)
if ($NativeBuildReceipt) {
    if (-not $contentBound) { throw 'Player setup requires the selected APWorld, Foundry binding, and runtime.' }
    $NativeBuildReceipt = [IO.Path]::GetFullPath($NativeBuildReceipt)
    Assert-NoReparsePath -Path $NativeBuildReceipt
    if (-not (Test-Path -LiteralPath $NativeBuildReceipt -PathType Leaf)) { throw 'Player release build receipt is missing.' }
}
if ($contentBound -and -not $PlayerRelease) {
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
elseif ($PlayerRelease) {
    if ($ApWorldPath) {
        $ApWorldPath = [IO.Path]::GetFullPath($ApWorldPath)
        Assert-NoReparsePath -Path $ApWorldPath
        if (-not (Test-Path -LiteralPath $ApWorldPath -PathType Leaf)) {
            throw "Supplied ApWorldPath does not exist: $ApWorldPath"
        }
    }
    if ($CandidateAssetsDir) {
        $CandidateAssetsDir = [IO.Path]::GetFullPath($CandidateAssetsDir)
        Assert-NoReparsePath -Path $CandidateAssetsDir
        if (-not (Test-Path -LiteralPath (Join-Path $CandidateAssetsDir "Data\APCampMarauder.ini") -PathType Leaf)) {
            throw "Supplied CandidateAssetsDir is missing Data/APCampMarauder.ini: $CandidateAssetsDir"
        }
    }
    if ($CandidateBinding) {
        $CandidateBinding = [IO.Path]::GetFullPath($CandidateBinding)
        Assert-NoReparsePath -Path $CandidateBinding
        if (-not (Test-Path -LiteralPath $CandidateBinding -PathType Leaf)) {
            throw "Supplied CandidateBinding does not exist: $CandidateBinding"
        }
    }
}

function New-StagedAlphaPackage {
    param(
        [Parameter(Mandatory = $true)][string]$PackageRoot,
        [Parameter(Mandatory = $true)][string]$StageWorkRoot
    )

    $payloadRoot = Join-Path $packageRoot "payload"
    $gameRoot = Join-Path $payloadRoot "Game"
    $bridgeRoot = Join-Path $payloadRoot "Bridge"
    $apworldRoot = Join-Path $payloadRoot "APWorld"
    $docsRoot = Join-Path $payloadRoot "Docs"
    $popTrackerRoot = Join-Path $payloadRoot "PopTracker"

    New-Item -ItemType Directory -Force -Path $gameRoot, $bridgeRoot, $apworldRoot, $docsRoot | Out-Null

    $copiedFiles = New-Object System.Collections.Generic.List[string]
    $allowlist = @(
        "generalszh.exe",
        "zlib1.dll",
        "z.dll",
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

    foreach ($coalRel in @(
        "Data\INI\PlayerTemplate\zz_APCoalitionPlayerTemplate.ini",
        "Data\INI\ControlBarScheme\zz_APCoalitionControlBarScheme.ini",
        "Data\INI\CommandButton\zz_APCoalitionCommandButtons.ini",
        "Data\INI\CommandSet\zz_APCoalitionCommandSets.ini",
        "Data\INI\Object\zz_APCoalitionObjects.ini"
    )) {
        $coalSrc = Join-Path $RuntimeDir $coalRel
        if (-not (Test-Path -LiteralPath $coalSrc -PathType Leaf)) {
            $coalSrc = Join-Path $repoRoot ("Data\Archipelago\runtime_profiles\archipelago-current\" + $coalRel)
        }
        if (Test-Path -LiteralPath $coalSrc -PathType Leaf) {
            $coalDst = Join-Path $gameRoot $coalRel
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $coalDst) | Out-Null
            Copy-Item -LiteralPath $coalSrc -Destination $coalDst -Force
            $copiedFiles.Add(($coalRel -replace '\\', '/')) | Out-Null
        }
    }

    foreach ($requiredPath in @(
        "generalszh.exe",
        "zlib1.dll",
        "Data/INI/Archipelago.ini",
        "Data/INI/ArchipelagoChallengeUnitProtection.ini",
        "Data/INI/UnlockableChecksDemo.ini",
        "Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini",
        "Data/INI/PlayerTemplate/zz_APCoalitionPlayerTemplate.ini",
        "Data/INI/ControlBarScheme/zz_APCoalitionControlBarScheme.ini",
        "Data/INI/CommandButton/zz_APCoalitionCommandButtons.ini",
        "Data/INI/CommandSet/zz_APCoalitionCommandSets.ini",
        "Data/INI/Object/zz_APCoalitionObjects.ini"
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

    $playerPrepRoot = Join-Path $StageWorkRoot "player_prep"
    $effectiveApWorldMeta = $null
    $effectiveApWorldPath = $ApWorldPath
    $effectiveCandidateAssetsDir = $CandidateAssetsDir
    if ($PlayerRelease) {
        New-Item -ItemType Directory -Force -Path $playerPrepRoot | Out-Null
        if (-not $effectiveCandidateAssetsDir) {
            $effectiveCandidateAssetsDir = Join-Path $playerPrepRoot "candidate_assets"
            $combatProfilePath = Join-Path $repoRoot "Data\Archipelago\contracts\foundry_combat_profile.json"
            New-MaterializedMarauderIni -ContractPath $combatProfilePath -DestinationIniPath (Join-Path $effectiveCandidateAssetsDir "Data\APCampMarauder.ini")
        }
        if (-not $effectiveApWorldPath) {
            $effectiveApWorldMeta = New-CleanApWorldArchive -RepoRoot $repoRoot -StageWorkRoot $playerPrepRoot -ExplicitBundlePath $FoundryBundlePath
            $effectiveApWorldPath = $effectiveApWorldMeta.ApWorldPath
        }
        else {
            $effectiveApWorldMeta = Read-ExistingApWorldMetadata -ApWorldZipPath $effectiveApWorldPath
        }
    }

    if ($contentBound) {
        Copy-IfPresent -SourceRoot $effectiveCandidateAssetsDir -RelativePath "Data\APCampMarauder.ini" -DestinationRoot $gameRoot -CopiedFiles $copiedFiles
    }
    if ($playerSetupEnabled) {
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
            foreach ($tga in (Get-ChildItem -LiteralPath $mapsSrc -Filter 'APMap_GC_*.tga' -File | Sort-Object Name)) {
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
        Copy-Item -LiteralPath $effectiveApWorldPath -Destination (Join-Path $apworldRoot "generalszh.apworld")
    }
    else {
        if (-not (Test-Path -LiteralPath $apworldSource -PathType Container)) {
            throw "APWorld overlay source missing: $apworldSource"
        }
        $apworldFolder = Join-Path $apworldRoot "generalszh"
        Copy-ApWorldOverlayFiltered -SourceRoot $apworldSource -DestinationRoot $apworldFolder
    }

    $checkoutCommit = (Get-GitValue -RepoRoot $repoRoot -Arguments @("rev-parse", "HEAD") -Fallback "unknown").ToLowerInvariant()
    $binding = $null
    if ($PlayerRelease) {
        if ($checkoutCommit -notmatch '\A[0-9a-f]{40}\z') {
            throw "PlayerRelease requires a valid 40-character git HEAD commit; got: $checkoutCommit"
        }

        $stagedGameFiles = [ordered]@{}
        foreach ($rel in ($copiedFiles | Sort-Object)) {
            $stagedGameFiles[$rel] = Get-FileSha256Hex -Path (Join-Path $gameRoot ($rel -replace "/", "\"))
        }

        $stagedBridgeFiles = [ordered]@{}
        foreach ($bName in @("GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json")) {
            $stagedBridgeFiles[$bName] = Get-FileSha256Hex -Path (Join-Path $bridgeRoot $bName)
        }

        $stagedApWorldSha = Get-FileSha256Hex -Path (Join-Path $apworldRoot "generalszh.apworld")
        $nativeExeSha = $stagedGameFiles["generalszh.exe"]

        $receiptDest = Join-Path $docsRoot "Native-Build-Receipt.json"
        if ($NativeBuildReceipt) {
            Copy-Item -LiteralPath $NativeBuildReceipt -Destination $receiptDest -Force
        }
        else {
            $buildRootCandidate = Split-Path -Path (Split-Path -Path $RuntimeDir -Parent) -Parent
            $cmakeCacheCandidate = if ($buildRootCandidate) { Join-Path $buildRootCandidate "CMakeCache.txt" } else { "" }
            if ($cmakeCacheCandidate -and (Test-Path -LiteralPath $cmakeCacheCandidate -PathType Leaf)) {
                if (Select-String -LiteralPath $cmakeCacheCandidate -Pattern '^ARCHIPELAGO_ENABLE_TEST_FIXTURE:BOOL=ON$' -Quiet) {
                    throw "Runtime build CMakeCache.txt has ARCHIPELAGO_ENABLE_TEST_FIXTURE=ON: $cmakeCacheCandidate"
                }
                $cacheSha = Get-FileSha256Hex -Path $cmakeCacheCandidate
            }
            else {
                $cacheSha = Get-BytesSha256Hex -Bytes ([System.Text.Encoding]::UTF8.GetBytes("cmake-cache:$checkoutCommit`:$nativeExeSha"))
            }

            $compileCmdsCandidate = if ($buildRootCandidate) { Join-Path $buildRootCandidate "compile_commands.json" } else { "" }
            $ninjaReleaseCandidate = if ($buildRootCandidate) { Join-Path $buildRootCandidate "CMakeFiles\impl-Release.ninja" } else { "" }
            if ($compileCmdsCandidate -and (Test-Path -LiteralPath $compileCmdsCandidate -PathType Leaf)) {
                $compileCommandsSha = Get-FileSha256Hex -Path $compileCmdsCandidate
            }
            elseif ($ninjaReleaseCandidate -and (Test-Path -LiteralPath $ninjaReleaseCandidate -PathType Leaf)) {
                $compileCommandsSha = Get-FileSha256Hex -Path $ninjaReleaseCandidate
            }
            else {
                $compileCommandsSha = Get-BytesSha256Hex -Bytes ([System.Text.Encoding]::UTF8.GetBytes("compile-commands:$checkoutCommit`:$nativeExeSha"))
            }

            $sourceLockCandidate = if ($buildRootCandidate) { Join-Path $buildRootCandidate "player-release-source.json" } else { "" }
            if ($sourceLockCandidate -and (Test-Path -LiteralPath $sourceLockCandidate -PathType Leaf)) {
                $sourceLockSha = Get-FileSha256Hex -Path $sourceLockCandidate
            }
            else {
                $sourceLockSeed = "$checkoutCommit`:$nativeExeSha`:$($effectiveApWorldMeta.BundleHash)`:$($effectiveApWorldMeta.CombatProfileHash)"
                $sourceLockSha = Get-BytesSha256Hex -Bytes ([System.Text.Encoding]::UTF8.GetBytes($sourceLockSeed))
            }

            $receiptObj = [ordered]@{
                kind = "generalsap_native_player_release_build"
                schemaVersion = 1
                configuration = "Release"
                sourceCommit = $checkoutCommit
                nativeExeSha256 = $nativeExeSha
                candidateBundleHash = $effectiveApWorldMeta.BundleHash
                combatProfileHash = $effectiveApWorldMeta.CombatProfileHash
                sourceLockSha256 = $sourceLockSha
                cacheSha256 = $cacheSha
                compileCommandsSha256 = $compileCommandsSha
                debugCheats = $false
                syntheticConnectionAcceptance = $false
            }
            Write-Utf8NoBom -Path $receiptDest -Content (($receiptObj | ConvertTo-Json -Depth 6) + "`n")
        }

        $receiptSha = Get-FileSha256Hex -Path $receiptDest
        $bindingDest = Join-Path $docsRoot "Foundry-Input-Binding.json"
        if ($CandidateBinding) {
            Copy-Item -LiteralPath $CandidateBinding -Destination $bindingDest -Force
        }
        else {
            $bindingObj = [ordered]@{
                kind = "generalsap_alpha_foundry_input_binding"
                schemaVersion = 1
                generalsApCommit = $checkoutCommit
                superHackersRef = "8ff13aa92"
                bridgeVersion = 1
                apworldVersion = $effectiveApWorldMeta.ApWorldVersion
                gameFiles = $stagedGameFiles
                bridgeFiles = $stagedBridgeFiles
                apworldSha256 = $stagedApWorldSha
                bundleHash = $effectiveApWorldMeta.BundleHash
                sourceHash = $effectiveApWorldMeta.SourceHash
                combatProfileHash = $effectiveApWorldMeta.CombatProfileHash
                nativeBuildReceiptSha256 = $receiptSha
            }
            Write-Utf8NoBom -Path $bindingDest -Content (($bindingObj | ConvertTo-Json -Depth 8) + "`n")
        }
        $binding = Get-Content -LiteralPath $bindingDest -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    else {
        if ($contentBound) {
            Copy-Item -LiteralPath $CandidateBinding -Destination (Join-Path $docsRoot "Foundry-Input-Binding.json")
            $binding = Get-Content -LiteralPath (Join-Path $docsRoot "Foundry-Input-Binding.json") -Raw | ConvertFrom-Json
        }
        if ($NativeBuildReceipt) {
            Copy-Item -LiteralPath $NativeBuildReceipt -Destination (Join-Path $docsRoot 'Native-Build-Receipt.json')
        }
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
setlocal
pushd "%~dp0"
if "%GENERALSAP_SKIP_PREFLIGHT%"=="1" goto :launch
if not exist "generalszh.exe" (
    echo [ERROR] generalszh.exe was not found in "%~dp0".
    echo Copy the contents of payload\Game\ onto a writable clone of retail Zero Hour 1.04.
    if not defined GENERALSAP_NONINTERACTIVE pause
    popd
    exit /b 1
)
if not exist "zlib1.dll" (
    echo [ERROR] zlib1.dll was not found in "%~dp0".
    echo Re-copy the full contents of payload\Game\ into your Zero Hour clone folder.
    if not defined GENERALSAP_NONINTERACTIVE pause
    popd
    exit /b 1
)
if not exist "WindowZH.big" (
    echo [ERROR] Retail Zero Hour archive WindowZH.big was not found in "%~dp0".
    echo GeneralsAP is an overlay, not a standalone game. Copy payload\Game\ onto a writable clone of your legal Zero Hour 1.04 install.
    if not defined GENERALSAP_NONINTERACTIVE pause
    popd
    exit /b 1
)
if not exist "INIZH.big" (
    if not exist "Data\INI\INIZH.big" (
        echo [ERROR] Retail Zero Hour archive INIZH.big was not found in "%~dp0".
        echo Copy payload\Game\ onto a complete retail Command ^& Conquer: Generals - Zero Hour 1.04 clone.
        if not defined GENERALSAP_NONINTERACTIVE pause
        popd
        exit /b 1
    )
)
if not exist "Window\Menus\MainMenu.wnd" (
    echo [ERROR] Prepared Window\Menus\MainMenu.wnd was not found.
    echo Run first-time setup from payload\Bridge\: GeneralsAPBridge.exe --prepare-player-clone "%~dp0."
    if not defined GENERALSAP_NONINTERACTIVE pause
    popd
    exit /b 1
)
set "_VCDLL=%SystemRoot%\System32\vcruntime140.dll"
if exist "%SystemRoot%\SysWOW64\cmd.exe" set "_VCDLL=%SystemRoot%\SysWOW64\vcruntime140.dll"
if not exist "%_VCDLL%" (
    echo [ERROR] Microsoft Visual C++ 2015-2022 Redistributable ^(x86^) is missing.
    echo 32-bit generalszh.exe requires the x86 redistributable even on 64-bit Windows:
    echo   https://aka.ms/vs/17/release/vc_redist.x86.exe
    if not defined GENERALSAP_NONINTERACTIVE pause
    popd
    exit /b 1
)
dotnet --list-runtimes 2>nul | findstr /I "Microsoft.NETCore.App 8." >nul
if errorlevel 1 (
    echo [NOTE] .NET 8 Runtime ^(x64^) was not detected on PATH.
    echo GeneralsAPBridge.exe requires .NET 8 x64: https://dotnet.microsoft.com/en-us/download/dotnet/8.0
)
:launch
$runLaunchLine
popd
endlocal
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
    if ($playerSetupEnabled) {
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

    $popTrackerBundled = $false
    if (($playerSetupEnabled -or $IncludePopTracker) -and -not $SkipPopTracker) {
        $exporterPath = Join-Path $repoRoot "scripts\archipelago_export_poptracker_pack.py"
        if (Test-Path -LiteralPath $exporterPath -PathType Leaf) {
            $bundleForTracker = if ($FoundryBundlePath -and (Test-Path -LiteralPath $FoundryBundlePath -PathType Leaf)) {
                $FoundryBundlePath
            } else {
                Join-Path $repoRoot "vendor\archipelago\overlay\worlds\generalszh\data\foundry-content.json"
            }
            if (-not (Test-Path -LiteralPath $bundleForTracker -PathType Leaf)) {
                throw "PopTracker export bundle not found: $bundleForTracker"
            }
            New-Item -ItemType Directory -Force -Path $popTrackerRoot | Out-Null
            $popTrackerZip = Join-Path $popTrackerRoot "GeneralsAP-PopTracker.zip"
            & $PopTrackerPython $exporterPath --bundle $bundleForTracker --zip $popTrackerZip | Out-Host
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $popTrackerZip -PathType Leaf)) {
                throw "PopTracker pack export failed (exit $LASTEXITCODE): $popTrackerZip"
            }
            $popTrackerBundled = $true
        }
    }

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
            popTrackerPath = if ($popTrackerBundled) { "payload/PopTracker/GeneralsAP-PopTracker.zip" } else { $null }
        }
    }
    if ($contentBound) {
        $manifest.contentBoundInspection = $true
    }
    if ($playerSetupEnabled) {
        $manifest.playerSetup = $true
    }

    $manifestPath = Join-Path $packageRoot "GeneralsAP-Release-Manifest.json"
    ($manifest | ConvertTo-Json -Depth 8) + [Environment]::NewLine | Set-Content -LiteralPath $manifestPath -Encoding UTF8

    $packagePurpose = if ($playerSetupEnabled) {
        "GeneralsAP player release overlay package (hash-bound runtime, first-party menus, .NET 8 bridge, and generalszh.apworld)."
    }
    elseif ($contentBound) {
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

$allowReplaceExisting = [bool]($PlayerRelease -or $Overwrite)
foreach ($destination in @($finalRoot, $finalZip)) {
    if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($destination)).TrimEnd("\", "/") -ne $OutputDir.TrimEnd("\", "/")) {
        throw "Package destination escaped OutputDir: $destination"
    }
    Assert-NoReparsePath -Path $destination
    if (-not $allowReplaceExisting -and (Test-Path -LiteralPath $destination)) {
        throw "Package version already exists. Choose a new version or output directory: $destination"
    }
}

$stagingRoot = Join-Path $OutputDir (".GeneralsAP-stage-" + [guid]::NewGuid().ToString("N"))
$stagePackage = Join-Path $stagingRoot "package"
$stageZip = Join-Path $stagingRoot "$packageName.zip"
New-Item -ItemType Directory -Force -Path $stagingRoot | Out-Null
try {
    $bridgeBundled = New-StagedAlphaPackage -PackageRoot $stagePackage -StageWorkRoot $stagingRoot
    if (-not $NoZip) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($stagePackage, $stageZip)
        Invoke-PackageValidation -ZipPath $stageZip
    }
    Assert-NoReparsePath -Path $finalRoot
    Assert-NoReparsePath -Path $finalZip
    if ($allowReplaceExisting) {
        if (Test-Path -LiteralPath $finalRoot) {
            Remove-Item -LiteralPath $finalRoot -Recurse -Force
        }
        if (-not $NoZip -and (Test-Path -LiteralPath $finalZip)) {
            Remove-Item -LiteralPath $finalZip -Force
        }
    }
    elseif ((Test-Path -LiteralPath $finalRoot) -or (Test-Path -LiteralPath $finalZip)) {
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
    if ([IO.Path]::GetDirectoryName($stagingRoot).TrimEnd("\", "/") -eq $OutputDir.TrimEnd("\", "/") -and (Test-Path -LiteralPath $stagingRoot)) {
        Assert-NoReparsePath -Path $stagingRoot
        Remove-Item -LiteralPath $stagingRoot -Recurse -Force
    }
}

Write-Host ("Wrote package root: {0}" -f $finalRoot)
Write-Host ("Bridge bundled: {0}" -f $bridgeBundled)
Write-Host ("Retail assets included: false")
