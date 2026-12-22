[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$WindowsSdkRoot,
    [Parameter(Mandatory=$true)][string]$DependencyBuild,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$CompilerDirectory,
    [string]$CandidateBundle,
    [switch]$Resume,
    [switch]$SyntheticConnectionAcceptance,
    [switch]$PlayerRelease,
    [switch]$ConsoleOutputOnly
)
$ErrorActionPreference = 'Stop'
# Process-local only; never alter the installed tools or user/machine settings.
$env:VSCMD_SKIP_SENDTELEMETRY = '1'
$env:POWERSHELL_TELEMETRY_OPTOUT = '1'
$env:VCPKG_DISABLE_METRICS = '1'
$root = (Resolve-Path (Split-Path $PSScriptRoot -Parent)).Path
$output = [IO.Path]::GetFullPath($(if ([IO.Path]::IsPathRooted($OutputDirectory)) { $OutputDirectory } else { Join-Path $root $OutputDirectory }))
$buildRoot = Join-Path $root 'build\'
if (!$output.StartsWith($buildRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Candidate must stay inside this checkout build directory' }
if ($PlayerRelease -and (!$CandidateBundle -or $Resume -or $SyntheticConnectionAcceptance)) {
    throw 'Player release requires a fresh selected candidate without synthetic connection acceptance'
}
if ((Test-Path -LiteralPath $output) -and !$Resume) { throw 'Output already exists; use -Resume only for this same candidate' }
if ($Resume -and $ConsoleOutputOnly) { throw 'Console-only builds require a fresh candidate output' }
if ($Resume) {
    $cache = Join-Path $output 'CMakeCache.txt'
    if (!(Test-Path -LiteralPath $cache)) { throw 'Resume requires an existing candidate CMake cache' }
    $cacheSource = (Select-String -LiteralPath $cache -Pattern '^CMAKE_HOME_DIRECTORY:INTERNAL=(.*)$').Matches.Groups[1].Value
    if (!$cacheSource -or [IO.Path]::GetFullPath($cacheSource) -ne $root) { throw 'Resume cache belongs to a different source checkout' }
}
$deps = (Resolve-Path -LiteralPath $DependencyBuild).Path
if ($output.StartsWith($deps, [StringComparison]::OrdinalIgnoreCase)) { throw 'Cannot build into the dependency donor' }
$python = (Get-Command python -ErrorAction Stop).Source
if ((Get-PSDrive -Name ([IO.Path]::GetPathRoot($output).Substring(0,1))).Free -lt 4GB) { throw 'At least 4 GiB free space required for a separate candidate build' }
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Existing Visual Studio C++ tools required' }
& (Join-Path $vs 'Common7\Tools\Launch-VsDevShell.ps1') -Arch x86 -HostArch amd64 -SkipAutomaticLocation
$sdk = (Resolve-Path -LiteralPath $WindowsSdkRoot).Path
$include = Join-Path $sdk 'microsoft.windows.sdk.cpp\c\Include\10.0.22621.0'
$lib = Join-Path $sdk 'microsoft.windows.sdk.cpp.x86\c'
$bin = Join-Path $sdk 'microsoft.windows.sdk.cpp\c\bin\10.0.22621.0\x64'
foreach ($file in @("$include\um\Windows.h", "$lib\um\x86\kernel32.lib", "$lib\ucrt\x86\libucrt.lib", "$bin\rc.exe", "$bin\mt.exe", "$deps\vcpkg_installed\x86-windows\share\zlib\vcpkg-cmake-wrapper.cmake")) {
    if (!(Test-Path -LiteralPath $file)) { throw "Missing existing tool/dependency: $file" }
}
$env:INCLUDE = "$include\ucrt;$include\shared;$include\um;$env:INCLUDE"
$env:LIB = "$lib\ucrt\x86;$lib\um\x86;$env:LIB"
$env:PATH = "$bin;$PSHOME;$env:PATH"
$privateCompilerArgs = @()
if ($CompilerDirectory) {
    $compiler = (Resolve-Path -LiteralPath $CompilerDirectory).Path
    if (!$compiler.StartsWith($buildRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Private compiler must remain inside the integration build directory' }
    if ((Test-Path -LiteralPath "$compiler\vctip.exe") -or !(Test-Path -LiteralPath "$compiler\cl.exe") -or !(Test-Path -LiteralPath "$compiler\link.exe")) { throw 'Unqualified private compiler layout' }
    $env:PATH = "$compiler;$env:PATH"
    $privateCompilerArgs = @("-DCMAKE_C_COMPILER=$compiler/cl.exe", "-DCMAKE_CXX_COMPILER=$compiler/cl.exe", "-DCMAKE_LINKER=$compiler/link.exe", "-DCMAKE_AR=$compiler/lib.exe")
}
New-Item -ItemType Directory -Force -Path $output | Out-Null
$candidateContract = $null
if ($CandidateBundle) {
    if ($Resume) { throw 'Candidate profile builds require a fresh isolated output' }
    $bundle = (Resolve-Path -LiteralPath $CandidateBundle).Path
    $candidateContract = Join-Path $output 'foundry-contract'
    & $python -B (Join-Path $root 'scripts\archipelago_generate_foundry_contract.py') --bundle $bundle --out-root $candidateContract
    if ($LASTEXITCODE -ne 0) { throw 'Candidate contract generation failed' }
}
$attempt = 1
while (Test-Path -LiteralPath (Join-Path $output "configure-$attempt.log")) { $attempt++ }
$configureLog = Join-Path $output "configure-$attempt.log"
$buildLog = Join-Path $output "build-$attempt.log"
$args = @('-S', $root, '-B', $output, '-G', 'Ninja Multi-Config',
    "-DCMAKE_TOOLCHAIN_FILE=$vs\VC\vcpkg\scripts\buildsystems\vcpkg.cmake",
    "-DVCPKG_INSTALLED_DIR=$deps\vcpkg_installed", '-DVCPKG_MANIFEST_INSTALL=OFF', '-DVCPKG_TARGET_TRIPLET=x86-windows',
    '-DFETCHCONTENT_FULLY_DISCONNECTED=ON', '-DFETCHCONTENT_UPDATES_DISCONNECTED=ON',
    "-DPython3_EXECUTABLE=$python", "-DARCHIPELAGO_GENERATED_METADATA_DIR=$output\generated-metadata",
    "-DVCPKG_OVERLAY_TRIPLETS=$root\triplets", "-DCMAKE_RC_COMPILER=$bin\rc.exe", "-DCMAKE_MT=$bin\mt.exe",
    '-DCMAKE_MSVC_DEBUG_INFORMATION_FORMAT=Embedded', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
    '-DRTS_BUILD_ZEROHOUR=ON', '-DRTS_BUILD_GENERALS=OFF', '-DRTS_BUILD_CORE_TOOLS=OFF',
    '-DRTS_BUILD_ZEROHOUR_TOOLS=OFF', '-DRTS_BUILD_CORE_EXTRAS=OFF', '-DRTS_BUILD_ZEROHOUR_EXTRAS=OFF',
    '-DRTS_DEBUG_LOGGING=ON', "-DRTS_DEBUG_CHEATS=$(if ($PlayerRelease) { 'OFF' } else { 'ON' })",
    '-DRTS_DEBUG_CRASHING=OFF', '-DRTS_DEBUG_STACKTRACE=OFF',
    '-DRTS_FLAGS=/W3', "-DRTS_INSTALL_PREFIX_ZEROHOUR=$output\not-installed")
foreach ($name in @('bink', 'miles', 'dx8', 'gamespy')) {
    $source = Join-Path $deps "_deps\$name-src"
    if (!(Test-Path -LiteralPath "$source\CMakeLists.txt")) { throw "Missing frozen source: $source" }
    $args += "-DFETCHCONTENT_SOURCE_DIR_$($name.ToUpperInvariant())=$source"
}
$lzhl = Join-Path $deps '_deps\lzhl-src\CompLibHeader'
foreach ($file in @('Huff.cpp', 'Lz.cpp', 'Lzhl.cpp', 'lzhl.h')) {
    if (!(Test-Path -LiteralPath (Join-Path $lzhl $file))) { throw "Missing frozen LZHL source: $file" }
}
$args += "-DFETCHCONTENT_SOURCE_DIR_LZHL=$lzhl"
$args += $privateCompilerArgs
if ($candidateContract) { $args += "-DRTS_AP_FOUNDRY_CONTRACT_ROOT=$candidateContract" }
$args += "-DRTS_AP_SYNTHETIC_CONNECTION_ACCEPTANCE=$(if ($SyntheticConnectionAcceptance) { 'ON' } else { 'OFF' })"
$args += "-DARCHIPELAGO_ENABLE_TEST_FIXTURE=OFF"
$sourceLock = Join-Path $output 'player-release-source.json'
$snapshot = Join-Path $root 'scripts\archipelago_integration_snapshot.py'
if ($PlayerRelease) {
    $profileFile = Join-Path $candidateContract 'Data\Archipelago\contracts\foundry_combat_profile.json'
    $pinsFile = Join-Path $output 'player-release-pins.json'
    $assetRoot = if ($env:GENERALS_ASSET_ROOT) { [IO.Path]::GetFullPath($env:GENERALS_ASSET_ROOT) } else { $root }
    $assetData = if (Test-Path -LiteralPath (Join-Path $assetRoot 'Data') -PathType Container) { Join-Path $assetRoot 'Data' } else { $assetRoot }
    $pins = @($bundle, $profileFile, "$deps\vcpkg_installed\vcpkg\status",
        "$include\um\Windows.h", "$lib\um\x86\kernel32.lib", "$bin\rc.exe", "$bin\mt.exe")
    foreach ($asset in @('English\generals.csf', 'INI\CommandButton.ini', 'INI\Object\FactionUnit.ini', 'INI\Object\FactionBuilding.ini')) {
        $pins += Join-Path $assetData $asset
    }
    foreach ($tool in @('cl.exe', 'link.exe', 'cmake.exe')) {
        $pins += (Get-Command $tool -ErrorAction Stop).Source
    }
    $ninja = Get-Command ninja.exe -ErrorAction SilentlyContinue
    $ninjaPath = if ($ninja) { $ninja.Source } else { Join-Path $vs 'Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe' }
    if (!(Test-Path -LiteralPath $ninjaPath -PathType Leaf)) { throw 'Player release needs an existing Ninja executable' }
    $args += "-DCMAKE_MAKE_PROGRAM=$ninjaPath"
    $pins += $ninjaPath
    foreach ($name in @('bink', 'miles', 'dx8', 'gamespy')) {
        $pins += "$deps\_deps\$name-src\CMakeLists.txt"
    }
    foreach ($file in @('Huff.cpp', 'Lz.cpp', 'Lzhl.cpp', 'lzhl.h')) {
        $pins += Join-Path $lzhl $file
    }
    ConvertTo-Json -InputObject $pins | Set-Content -LiteralPath $pinsFile -Encoding utf8
    $snapshotArgs = @('--root', $root, '--pins', $pinsFile)
    foreach ($path in @('CMakeLists.txt', 'Core', 'GeneralsMD', 'Dependencies/Utility', 'cmake', 'resources',
            'triplets', 'Data/Archipelago', 'vcpkg.json', 'scripts/build_foundry_candidate.ps1',
            'scripts/archipelago_integration_snapshot.py', 'scripts/archipelago_build_*.py',
            'scripts/archipelago_data_helpers.py', 'scripts/archipelago_expand_group_templates.py',
            'scripts/archipelago_generate*.py')) {
        $snapshotArgs += @('--path', $path)
    }
    & $python -B $snapshot @snapshotArgs --out $sourceLock
    if ($LASTEXITCODE -ne 0) { throw 'Could not record player release build inputs' }
}
# Only configure and build. Never invoke install, a launcher or the resulting executable.
$args = $args | ForEach-Object { $_.Replace('\', '/') }
$ErrorActionPreference = 'Continue' # Native stderr belongs in the log, not a PowerShell terminating error.
if ($ConsoleOutputOnly) { & cmake @args } else { & cmake @args *> $configureLog }
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) { throw $(if ($ConsoleOutputOnly) { 'Candidate configure failed; see bounded console receipt' } else { "Candidate configure failed; see $configureLog" }) }
$ErrorActionPreference = 'Continue'
if ($ConsoleOutputOnly) { & cmake --build $output --config Release --target z_generals --parallel 4 }
else { & cmake --build $output --config Release --target z_generals --parallel 4 *> $buildLog }
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) { throw $(if ($ConsoleOutputOnly) { 'Candidate build failed; see bounded console receipt' } else { "Candidate build failed; see $buildLog" }) }
$exe = Join-Path $output 'GeneralsMD\Release\generalszh.exe'
if (!(Test-Path -LiteralPath $exe)) { throw 'Expected candidate executable missing' }
$exeHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($PlayerRelease) {
    $cache = Join-Path $output 'CMakeCache.txt'
    $commands = Join-Path $output 'compile_commands.json'
    $releaseCommands = @((Get-Content -LiteralPath $commands -Raw | ConvertFrom-Json) | Where-Object { $_.output -match '(?:^|[/\\])Release[/\\]' })
    if (!(Select-String -LiteralPath $cache -Pattern '^RTS_DEBUG_CHEATS:BOOL=OFF$' -Quiet) -or
        !(Select-String -LiteralPath $cache -Pattern '^RTS_AP_SYNTHETIC_CONNECTION_ACCEPTANCE:BOOL=OFF$' -Quiet) -or
        !(Select-String -LiteralPath $cache -Pattern '^ARCHIPELAGO_ENABLE_TEST_FIXTURE:BOOL=OFF$' -Quiet) -or
        !$releaseCommands.Count -or ($releaseCommands.command -match '(?:^|\s)[/-]D(?:RTS_DEBUG|_ALLOW_DEBUG_CHEATS_IN_RELEASE|ARCHIPELAGO_ENABLE_TEST_FIXTURE)(?:\s|=|$)')) {
        throw 'Unable to verify Release commands with debug cheats, synthetic connection acceptance, and test fixture disabled'
    }
    $verifiedInputs = Join-Path $output 'player-release-source-verified.json'
    & $python -B $snapshot @snapshotArgs --verify $sourceLock --out $verifiedInputs
    if ($LASTEXITCODE -ne 0) { throw 'Player release build inputs changed during build' }
    $lock = Get-Content -LiteralPath $sourceLock -Raw | ConvertFrom-Json
    $sourceCommit = ($lock.repositories.PSObject.Properties | Select-Object -First 1 -ExpandProperty Value).head
    $selected = Get-Content -LiteralPath $bundle -Raw | ConvertFrom-Json
    [ordered]@{ kind = 'generalsap_native_player_release_build'; schemaVersion = 1; configuration = 'Release';
        nativeExeSha256 = $exeHash; sourceCommit = $sourceCommit;
        sourceLockSha256 = (Get-FileHash -LiteralPath $sourceLock -Algorithm SHA256).Hash.ToLowerInvariant();
        cacheSha256 = (Get-FileHash -LiteralPath $cache -Algorithm SHA256).Hash.ToLowerInvariant();
        compileCommandsSha256 = (Get-FileHash -LiteralPath $commands -Algorithm SHA256).Hash.ToLowerInvariant();
        candidateBundleHash = $selected.bundleHash; combatProfileHash = $selected.combatProfileHash;
        debugCheats = $false; syntheticConnectionAcceptance = $false } |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'player-release-build.json') -Encoding UTF8
}
[ordered]@{ schemaVersion = 1; executable = $exe; sha256 = $exeHash; syntheticConnectionAcceptance = [bool]$SyntheticConnectionAcceptance; installed = $false; launched = $false } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output "candidate-$attempt.json") -Encoding UTF8
Write-Output "Candidate linked, not installed or launched: $exe"
