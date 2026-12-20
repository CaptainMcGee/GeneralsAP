[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Package, [Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$Package = (Resolve-Path -LiteralPath $Package).Path
$Output = [IO.Path]::GetFullPath($Output)
if (Test-Path -LiteralPath $Output) { throw 'Verification output must be new' }
if (!$Output.StartsWith((Join-Path $root 'build\archipelago\'), [StringComparison]::OrdinalIgnoreCase)) { throw 'Output outside integration build directory' }
New-Item -ItemType Directory -Path $Output | Out-Null
$vs = 'C:\Program Files\Microsoft Visual Studio\2022\Community'
& (Join-Path $vs 'Common7\Tools\Launch-VsDevShell.ps1') -Arch x86 -HostArch amd64 -SkipAutomaticLocation
$sdk = 'C:\Users\Matt\.codex\worktrees\46e5\GeneralsAP\build\toolchains\windows-sdk-10.0.22621.1'
$inc = Join-Path $sdk 'microsoft.windows.sdk.cpp\c\Include\10.0.22621.0'
$lib = Join-Path $sdk 'microsoft.windows.sdk.cpp.x86\c'
$env:INCLUDE = "$inc\ucrt;$inc\shared;$inc\um;$env:INCLUDE"
$env:LIB = "$lib\ucrt\x86;$lib\um\x86;$env:LIB"
& cl.exe /nologo /std:c++17 /EHsc /W4 /WX /MT "/I$root\GeneralsMD\Code\GameEngine\Include" "$root\scripts\tests\foundry_native\EasyPacketTests.cpp" "/Fo$Output\EasyPacketTests.obj" "/Fe$Output\EasyPacketTests.exe"
if ($LASTEXITCODE -ne 0) { throw 'Native validator compilation failed' }
& "$Output\EasyPacketTests.exe" "$Package\Inputs\Seed-Slot-Data.fixture.json"
if ($LASTEXITCODE -ne 0) { throw 'Native validator failed' }
# Only this audited console Python checker runs the console bridge. Never the game.
& "$root\build\archipelago\ap-smoke-venv\Scripts\python.exe" "$root\scripts\archipelago_check_easy_bridge.py" --package $Package --out "$Output\bridge"
if ($LASTEXITCODE -ne 0) { throw 'Bridge validation failed' }
