[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$WindowsSdkRoot, [string]$OnlySource = '',
    [string]$OutputDirectory = 'build\archipelago\foundry-integration-20261023-c\native')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Existing Visual Studio C++ tools required' }
& (Join-Path $vs 'Common7\Tools\Launch-VsDevShell.ps1') -Arch x86 -HostArch amd64 -SkipAutomaticLocation
$sdkInclude = Join-Path $WindowsSdkRoot 'microsoft.windows.sdk.cpp\c\Include\10.0.22621.0'
$sdkLib = Join-Path $WindowsSdkRoot 'microsoft.windows.sdk.cpp.x86\c'
foreach ($path in @("$sdkInclude\ucrt\ctype.h", "$sdkInclude\um\Windows.h", "$sdkLib\ucrt\x86\libucrt.lib", "$sdkLib\um\x86\kernel32.lib")) {
    if (!(Test-Path -LiteralPath $path)) { throw "Missing existing SDK file: $path" }
}
$env:INCLUDE = "$sdkInclude\ucrt;$sdkInclude\shared;$sdkInclude\um;$env:INCLUDE"
$env:LIB = "$sdkLib\ucrt\x86;$sdkLib\um\x86;$env:LIB"
$output = Join-Path $root $OutputDirectory
New-Item -ItemType Directory -Force -Path $output | Out-Null
# The existing progress executable intentionally requires x64. Do not weaken its
# assertion to run it with this x86-only SDK. Compile production x86 callers here.
$engineIncludes = @(
    'GeneralsMD\Code\GameEngine\Include', 'GeneralsMD\Code\GameEngine\Include\Precompiled',
    'Core\GameEngine\Include', 'Core\Libraries\Include', 'Dependencies\Utility',
    'GeneralsMD\Code\Libraries\Source\WWVegas', 'Core\Libraries\Source\WWVegas',
    'Core\Libraries\Source\WWVegas\WWLib', 'Core\Libraries\Source\WWVegas\WWMath',
    'Core\Libraries\Source\WWVegas\WWDebug', 'Core\Libraries\Source\WWVegas\WWSaveLoad',
    'Core\Libraries\Source\WWVegas\WWAudio', 'Core\Libraries\Source\WWVegas\WW3D2',
    'GeneralsMD\Code\Libraries\Source\WWVegas\WW3D2', 'resources'
) | ForEach-Object { '/I' + (Join-Path $root $_) }
$include = Join-Path $root 'GeneralsMD\Code\GameEngine\Include'
$testSource = Join-Path $root 'scripts\tests\foundry_native\SlotTests.cpp'
& cl.exe /nologo /std:c++17 /EHsc /W4 /WX /MT "/I$include" $testSource "/Fo$output\SlotTests.obj" "/Fe$output\SlotTests.exe"
if ($LASTEXITCODE -ne 0) { throw 'Foundry reader test compilation failed' }
$contract = Join-Path $root 'build\archipelago\foundry-integration-20261023-c\loadout-contract.json'
if (!(Test-Path -LiteralPath $contract)) { throw 'Generate the isolated loadout contract with test_foundry_camp_setup.py --write-contract first' }
& "$output\SlotTests.exe" (Join-Path $root 'build\archipelago\foundry-integration-20261023-b\reader-fixture.json') $contract
if ($LASTEXITCODE -ne 0) { throw 'Foundry reader contracts failed' }
$compiled = 0
foreach ($relative in @('ArchipelagoState', 'ArchipelagoSlotData', 'APCombatBehavior', 'APCampSetup', 'UnlockableCheckSpawner',
    'AI\AIStates', 'AI\AIGuard', 'Object\Update\AIUpdate', 'Object\Update\MobMemberSlavedUpdate',
    'Object\Collide\SquishCollide', 'Object\Contain\OpenContain', 'Object\Weapon',
    'Object\Update\PointDefenseLaserUpdate', 'Object\Die\EjectPilotDie', 'Object\Object', 'Object\WeaponSet', 'Object\Body\ActiveBody',
    'Object\Behavior\PropagandaTowerBehavior', 'Object\Behavior\SpawnBehavior', 'Object\ObjectCreationList',
    'Object\Update\AIUpdate\AssaultTransportAIUpdate', 'Common\Thing\ThingFactory')) {
    if ($OnlySource -and $relative -ne $OnlySource) { continue }
    $name = $relative.Replace('\', '_')
    $folder = if ($relative.StartsWith('Common\')) { '' } else { 'GameLogic\' }
    $engineSource = Join-Path $root "GeneralsMD\Code\GameEngine\Source\$folder$relative.cpp"
    & cl.exe /nologo /c /std:c++20 /Zc:__cplusplus /EHsc /MD /W3 /DRTS_ZEROHOUR=1 /DRTS_DEBUG /DDEBUG_LOGGING /D_CRT_SECURE_NO_WARNINGS /D_CRT_NONSTDC_NO_WARNINGS /FIUtility/CppMacros.h @engineIncludes $engineSource "/Fo$output\$name.win32.obj"
    if ($LASTEXITCODE -ne 0) { throw "Production caller compilation failed: $name" }
    $compiled++
}
if ($OnlySource -and $compiled -ne 1) { throw 'OnlySource did not select exactly one approved caller' }
