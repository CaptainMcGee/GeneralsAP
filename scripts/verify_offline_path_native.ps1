[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$WindowsSdkRoot,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$output = [IO.Path]::GetFullPath((Join-Path $root $OutputDirectory))
if (!$output.StartsWith((Join-Path $root 'build\archipelago\'), [StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $output)) {
    throw 'Use a new integration build output directory'
}
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Existing Visual Studio tools required' }
& (Join-Path $vs 'Common7\Tools\Launch-VsDevShell.ps1') -Arch x86 -HostArch amd64 -SkipAutomaticLocation
$include = Join-Path $WindowsSdkRoot 'microsoft.windows.sdk.cpp\c\Include\10.0.22621.0'
$lib = Join-Path $WindowsSdkRoot 'microsoft.windows.sdk.cpp.x86\c'
$env:INCLUDE = "$include\ucrt;$include\shared;$include\um;$env:INCLUDE"
$env:LIB = "$lib\ucrt\x86;$lib\um\x86;$env:LIB"
New-Item -ItemType Directory -Path $output | Out-Null
& cl.exe /nologo /std:c++17 /EHsc /W4 /WX /MT "/I$root\GeneralsMD\Code\GameEngine\Include" "$root\scripts\tests\foundry_native\OfflinePathTests.cpp" "/Fo$output\OfflinePathTests.obj" "/Fe$output\OfflinePathTests.exe"
if ($LASTEXITCODE -ne 0) { throw 'Offline native reader compilation failed' }
# Compilation only. The separate owned console job runs this test executable,
# never generalszh.exe or another GUI application.
