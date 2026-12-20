[CmdletBinding()]
param(
    [string]$OutputPath = "",
    [ValidateSet("win-x64")]
    [string]$RuntimeIdentifier = "win-x64",
    [switch]$FrameworkDependent,
    [string]$FoundryContractRoot = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
}

$repoRoot = Get-RepoRoot
$projectPath = Join-Path $repoRoot "tools\bridge\GeneralsAPBridge\GeneralsAPBridge.csproj"
if (-not (Test-Path -LiteralPath $projectPath -PathType Leaf)) {
    throw "Bridge project missing: $projectPath"
}

if (-not $OutputPath) {
    $default = if ($FrameworkDependent) { "build\release-tools\framework-bridge" } else { "build\release-tools" }
    $OutputPath = Join-Path (Join-Path $repoRoot $default) "GeneralsAPBridge.exe"
}
else {
    $OutputPath = [System.IO.Path]::GetFullPath($OutputPath)
}

$outputDir = Split-Path -Path $OutputPath -Parent
$publishRoot = Join-Path $repoRoot "build\bridge-publish"
$extra = @()
if ($FoundryContractRoot) {
    $contract = (Resolve-Path -LiteralPath $FoundryContractRoot).Path
    $extra += "-p:FoundryContractRoot=$contract"
}
if ($FrameworkDependent) {
    if ((Split-Path -Path $OutputPath -Leaf) -cne 'GeneralsAPBridge.exe' -or (Test-Path -LiteralPath $outputDir)) {
        throw 'Framework-dependent output must be GeneralsAPBridge.exe in a new directory.'
    }
    $publishRoot = Join-Path (Split-Path -Path $outputDir -Parent) ('.bridge-publish-' + [guid]::NewGuid().ToString('N'))
    $stage = Join-Path $publishRoot 'publish'
    New-Item -ItemType Directory -Path $publishRoot | Out-Null
    $extra += @('--artifacts-path', (Join-Path $publishRoot 'artifacts'), '--disable-build-servers',
        '--source', $publishRoot, '-p:NuGetAudit=false', '-p:DebugType=None', '-p:DebugSymbols=false',
        '-p:PublishSingleFile=false', '--self-contained:false')
} else {
    $stage = $publishRoot
    $extra += @('--self-contained:true', '-p:PublishSingleFile=true', '-p:IncludeNativeLibrariesForSelfExtract=true')
}

& dotnet publish $projectPath `
    -c Release `
    -r $RuntimeIdentifier `
    -o $stage @extra

if ($LASTEXITCODE -ne 0) {
    throw "dotnet publish failed with exit code $LASTEXITCODE"
}

$publishedExe = Join-Path $stage "GeneralsAPBridge.exe"
if (-not (Test-Path -LiteralPath $publishedExe -PathType Leaf)) {
    throw "Published bridge exe missing: $publishedExe"
}

if ($FrameworkDependent) {
    $bridgeFiles = @('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json')
    foreach ($name in $bridgeFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $name) -PathType Leaf)) {
            throw "Published bridge file missing: $name"
        }
    }
    [System.IO.Directory]::Move($stage, $outputDir)
} else {
    New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
    Copy-Item -LiteralPath $publishedExe -Destination $OutputPath -Force
}

$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $OutputPath).Hash
Write-Host ("Wrote bridge executable: {0}" -f $OutputPath)
Write-Host ("SHA256: {0}" -f $hash)
