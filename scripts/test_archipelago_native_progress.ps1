[CmdletBinding()]
param([string]$WindowsSdkRoot = "", [switch]$CompileEngineObjects)
$ErrorActionPreference = "Stop"
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (!(Test-Path -LiteralPath $vswhere)) { throw "Visual Studio C++ developer environment is required." }
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw "Installed Visual Studio C++ tools not found." }
& (Join-Path $vs "Common7\Tools\Launch-VsDevShell.ps1") -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
if ($WindowsSdkRoot) {
    $sdkInclude = Join-Path $WindowsSdkRoot "microsoft.windows.sdk.cpp\c\Include\10.0.22621.0"
    $sdkLib = Join-Path $WindowsSdkRoot "microsoft.windows.sdk.cpp.x64\c"
    foreach ($path in @("$sdkInclude\ucrt\ctype.h", "$sdkInclude\um\Windows.h", "$sdkLib\ucrt\x64\libucrt.lib", "$sdkLib\um\x64\kernel32.lib")) {
        if (!(Test-Path -LiteralPath $path)) { throw "Required pinned SDK input missing: $path" }
    }
    $env:INCLUDE = "$sdkInclude\ucrt;$sdkInclude\shared;$sdkInclude\um;$env:INCLUDE"
    $env:LIB = "$sdkLib\ucrt\x64;$sdkLib\um\x64;$env:LIB"
}
$includes = @($env:INCLUDE -split ';' | Where-Object { $_ })
if (!($includes | Where-Object { Test-Path -LiteralPath (Join-Path $_ "ctype.h") }) -or
    !($includes | Where-Object { Test-Path -LiteralPath (Join-Path $_ "windows.h") })) {
    throw "Windows SDK/UCRT development headers are unavailable (ctype.h/windows.h). No dependencies were installed."
}
$root = Split-Path $PSScriptRoot -Parent
$output = Join-Path $root "build\archipelago\native-progress-tests"
New-Item -ItemType Directory -Force -Path $output | Out-Null
$source = Join-Path $root "scripts\tests\native_progress\ProgressTests.cpp"
$include = Join-Path $root "GeneralsMD\Code\GameEngine\Include"
$exe = Join-Path $output "ProgressTests.exe"
& cl.exe /nologo /std:c++17 /EHsc /W4 /WX /MT "/I$include" $source "/Fo$output\ProgressTests.obj" "/Fe$exe"
if ($LASTEXITCODE -ne 0) { throw "Native progress contract compilation failed: $LASTEXITCODE" }
& $exe
if ($LASTEXITCODE -ne 0) { throw "Native progress contracts failed: $LASTEXITCODE" }
if ($CompileEngineObjects) {
    & (Join-Path $vs "Common7\Tools\Launch-VsDevShell.ps1") -Arch x86 -HostArch amd64 -SkipAutomaticLocation
    if ($WindowsSdkRoot) { $env:INCLUDE = "$sdkInclude\ucrt;$sdkInclude\shared;$sdkInclude\um;$env:INCLUDE" }
    $engineIncludes = @(
        "GeneralsMD\Code\GameEngine\Include", "GeneralsMD\Code\GameEngine\Include\Precompiled",
        "Core\GameEngine\Include", "Core\Libraries\Include", "Dependencies\Utility",
        "GeneralsMD\Code\Libraries\Source\WWVegas", "Core\Libraries\Source\WWVegas",
        "Core\Libraries\Source\WWVegas\WWLib", "Core\Libraries\Source\WWVegas\WWMath",
        "Core\Libraries\Source\WWVegas\WWDebug", "Core\Libraries\Source\WWVegas\WWSaveLoad",
        "Core\Libraries\Source\WWVegas\WWAudio", "Core\Libraries\Source\WWVegas\WW3D2",
        "GeneralsMD\Code\Libraries\Source\WWVegas\WW3D2", "resources"
    ) | ForEach-Object { "/I" + (Join-Path $root $_) }
    foreach ($name in @("ArchipelagoState", "ArchipelagoSlotData")) {
        $engineSource = Join-Path $root "GeneralsMD\Code\GameEngine\Source\GameLogic\$name.cpp"
        & cl.exe /nologo /c /std:c++20 /Zc:__cplusplus /EHsc /MD /W3 /DRTS_ZEROHOUR=1 /DRTS_DEBUG /DDEBUG_LOGGING /D_CRT_SECURE_NO_WARNINGS /D_CRT_NONSTDC_NO_WARNINGS /FIUtility/CppMacros.h @engineIncludes $engineSource "/Fo$output\$name.win32.obj"
        if ($LASTEXITCODE -ne 0) { throw "Win32 production object compilation failed for ${name}: $LASTEXITCODE" }
    }
}
