[CmdletBinding(DefaultParameterSetName = "PackageRoot")]
param(
    [Parameter(Mandatory = $true, ParameterSetName = "PackageRoot")]
    [string]$PackageRoot,
    [Parameter(Mandatory = $true, ParameterSetName = "ZipPath")]
    [string]$ZipPath,
    [string]$RepoRoot = "",
    [switch]$KeepExtracted
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    if ($RepoRoot) {
        return [System.IO.Path]::GetFullPath($RepoRoot)
    }
    return [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
}

function Get-JsonPropertyValue {
    param(
        [AllowNull()][object]$Object,
        [Parameter(Mandatory = $true)][string]$Name
    )

    if ($null -eq $Object) {
        return $null
    }
    if ($Object -is [System.Collections.IDictionary]) {
        if ($Object.ContainsKey($Name)) {
            $value = $Object[$Name]
            if ($value -is [System.Array]) {
                return ,$value
            }
            return $value
        }
        return $null
    }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) {
        return $null
    }
    if ($property.Value -is [System.Array]) {
        return ,$property.Value
    }
    return $property.Value
}

function Test-JsonProperty {
    param(
        [AllowNull()][object]$Object,
        [Parameter(Mandatory = $true)][string]$Name
    )

    if ($null -eq $Object) {
        return $false
    }
    if ($Object -is [System.Collections.IDictionary]) {
        return $Object.ContainsKey($Name)
    }
    return $null -ne $Object.PSObject.Properties[$Name]
}

function Get-JsonPropertyNames {
    param([AllowNull()][object]$Object)

    if ($null -eq $Object) {
        return @()
    }
    if ($Object -is [System.Collections.IDictionary]) {
        return @($Object.Keys)
    }
    return @($Object.PSObject.Properties | ForEach-Object { $_.Name })
}

function ConvertFrom-JsonText {
    param([Parameter(Mandatory = $true)][string]$Text)

    if ($PSVersionTable.PSEdition -eq "Core") {
        return ConvertFrom-Json -InputObject $Text -AsHashtable -NoEnumerate
    }
    Add-Type -AssemblyName System.Web.Extensions
    $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
    $serializer.MaxJsonLength = [int]::MaxValue
    return $serializer.DeserializeObject($Text)
}

function Read-JsonFile {
    param([Parameter(Mandatory = $true)][string]$Path)

    $text = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    return ConvertFrom-JsonText -Text $text
}

function ConvertTo-ComparableJson {
    param([AllowNull()][object]$Value)

    if ($null -eq $Value) {
        return "null"
    }
    return ($Value | ConvertTo-Json -Depth 32 -Compress)
}

function Assert-JsonValueEquals {
    param(
        [AllowNull()][object]$Actual,
        [AllowNull()][object]$Expected,
        [Parameter(Mandatory = $true)][string]$Path
    )

    if ((ConvertTo-ComparableJson -Value $Actual) -ne (ConvertTo-ComparableJson -Value $Expected)) {
        throw "Manifest schema validation failed at ${Path}: expected $(ConvertTo-ComparableJson -Value $Expected), got $(ConvertTo-ComparableJson -Value $Actual)"
    }
}

function Test-JsonType {
    param(
        [AllowNull()][object]$Value,
        [Parameter(Mandatory = $true)][string]$Type
    )

    switch ($Type) {
        "null" { return $null -eq $Value }
        "string" { return $Value -is [string] }
        "boolean" { return $Value -is [bool] }
        "integer" {
            if ($Value -is [bool] -or $null -eq $Value) {
                return $false
            }
            if ($Value -is [byte] -or $Value -is [int16] -or $Value -is [int32] -or $Value -is [int64]) {
                return $true
            }
            if ($Value -is [single] -or $Value -is [double] -or $Value -is [decimal]) {
                $decimalValue = [decimal]$Value
                return ([decimal]::Floor($decimalValue) -eq $decimalValue)
            }
            return $false
        }
        "array" { return $Value -is [System.Array] }
        "object" { return ($Value -is [System.Collections.IDictionary] -or $Value -is [pscustomobject] -or $Value -is [hashtable]) -and -not ($Value -is [System.Array]) }
        default { throw "Unsupported JSON schema type '$Type'" }
    }
}

function Get-SchemaValues {
    param([AllowNull()][object]$Value)

    if ($null -eq $Value) {
        return @()
    }
    if ($Value -is [System.Array]) {
        return @($Value)
    }
    return @($Value)
}

function Assert-ValueMatchesJsonSchema {
    param(
        [AllowNull()][object]$Value,
        [Parameter(Mandatory = $true)][object]$Schema,
        [Parameter(Mandatory = $true)][string]$Path
    )

    if (Test-JsonProperty -Object $Schema -Name "type") {
        $typeOptions = Get-SchemaValues -Value (Get-JsonPropertyValue -Object $Schema -Name "type")
        $matchedType = $false
        foreach ($typeOption in $typeOptions) {
            if (Test-JsonType -Value $Value -Type ([string]$typeOption)) {
                $matchedType = $true
                break
            }
        }
        if (-not $matchedType) {
            throw "Manifest schema validation failed at ${Path}: expected type $($typeOptions -join '/'), got $(if ($null -eq $Value) { 'null' } else { $Value.GetType().Name })"
        }
    }

    if (Test-JsonProperty -Object $Schema -Name "const") {
        Assert-JsonValueEquals -Actual $Value -Expected (Get-JsonPropertyValue -Object $Schema -Name "const") -Path $Path
    }

    if (Test-JsonProperty -Object $Schema -Name "enum") {
        $enumValues = Get-SchemaValues -Value (Get-JsonPropertyValue -Object $Schema -Name "enum")
        $actualJson = ConvertTo-ComparableJson -Value $Value
        $matchedEnum = $false
        foreach ($enumValue in $enumValues) {
            if ($actualJson -eq (ConvertTo-ComparableJson -Value $enumValue)) {
                $matchedEnum = $true
                break
            }
        }
        if (-not $matchedEnum) {
            throw "Manifest schema validation failed at ${Path}: value $actualJson is not in enum"
        }
    }

    if ($Value -is [string]) {
        if (Test-JsonProperty -Object $Schema -Name "minLength") {
            $minLength = [int](Get-JsonPropertyValue -Object $Schema -Name "minLength")
            if ($Value.Length -lt $minLength) {
                throw "Manifest schema validation failed at ${Path}: string shorter than $minLength"
            }
        }
        if (Test-JsonProperty -Object $Schema -Name "pattern") {
            $pattern = [string](Get-JsonPropertyValue -Object $Schema -Name "pattern")
            if ($Value -notmatch $pattern) {
                throw "Manifest schema validation failed at ${Path}: value '$Value' does not match $pattern"
            }
        }
    }

    if (Test-JsonType -Value $Value -Type "integer") {
        if (Test-JsonProperty -Object $Schema -Name "minimum") {
            $minimum = [decimal](Get-JsonPropertyValue -Object $Schema -Name "minimum")
            if ([decimal]$Value -lt $minimum) {
                throw "Manifest schema validation failed at ${Path}: value below minimum $minimum"
            }
        }
    }

    if (Test-JsonType -Value $Value -Type "object") {
        $propertiesSchema = Get-JsonPropertyValue -Object $Schema -Name "properties"
        $allowedProperties = @()
        if ($null -ne $propertiesSchema) {
            $allowedProperties = Get-JsonPropertyNames -Object $propertiesSchema
        }

        if (Test-JsonProperty -Object $Schema -Name "required") {
            foreach ($requiredName in (Get-SchemaValues -Value (Get-JsonPropertyValue -Object $Schema -Name "required"))) {
                if (-not (Test-JsonProperty -Object $Value -Name ([string]$requiredName))) {
                    throw "Manifest schema validation failed at ${Path}: missing required property '$requiredName'"
                }
            }
        }

        if ((Test-JsonProperty -Object $Schema -Name "additionalProperties") -and
            ((Get-JsonPropertyValue -Object $Schema -Name "additionalProperties") -eq $false)) {
            foreach ($actualName in (Get-JsonPropertyNames -Object $Value)) {
                if ($allowedProperties -notcontains $actualName) {
                    throw "Manifest schema validation failed at ${Path}: unexpected property '$actualName'"
                }
            }
        }

        foreach ($propertyName in $allowedProperties) {
            if (Test-JsonProperty -Object $Value -Name $propertyName) {
                $childSchema = Get-JsonPropertyValue -Object $propertiesSchema -Name $propertyName
                $childValue = Get-JsonPropertyValue -Object $Value -Name $propertyName
                Assert-ValueMatchesJsonSchema -Value $childValue -Schema $childSchema -Path "$Path.$propertyName"
            }
        }
    }

    if (Test-JsonType -Value $Value -Type "array") {
        $items = @($Value)
        if (Test-JsonProperty -Object $Schema -Name "minItems") {
            $minItems = [int](Get-JsonPropertyValue -Object $Schema -Name "minItems")
            if ($items.Count -lt $minItems) {
                throw "Manifest schema validation failed at ${Path}: fewer than $minItems items"
            }
        }
        if (Test-JsonProperty -Object $Schema -Name "maxItems") {
            $maxItems = [int](Get-JsonPropertyValue -Object $Schema -Name "maxItems")
            if ($items.Count -gt $maxItems) {
                throw "Manifest schema validation failed at ${Path}: more than $maxItems items"
            }
        }

        $prefixItems = @()
        if (Test-JsonProperty -Object $Schema -Name "prefixItems") {
            $prefixItems = Get-SchemaValues -Value (Get-JsonPropertyValue -Object $Schema -Name "prefixItems")
            for ($index = 0; $index -lt [Math]::Min($items.Count, $prefixItems.Count); $index++) {
                Assert-ValueMatchesJsonSchema -Value $items[$index] -Schema $prefixItems[$index] -Path "$Path[$index]"
            }
        }

        if (Test-JsonProperty -Object $Schema -Name "items") {
            $itemsSchema = Get-JsonPropertyValue -Object $Schema -Name "items"
            if ($itemsSchema -is [bool]) {
                if (($itemsSchema -eq $false) -and ($items.Count -gt $prefixItems.Count)) {
                    throw "Manifest schema validation failed at ${Path}: additional array items are not allowed"
                }
            }
            elseif ($null -ne $itemsSchema) {
                for ($index = 0; $index -lt $items.Count; $index++) {
                    if ($index -ge $prefixItems.Count) {
                        Assert-ValueMatchesJsonSchema -Value $items[$index] -Schema $itemsSchema -Path "$Path[$index]"
                    }
                }
            }
        }

        if (Test-JsonProperty -Object $Schema -Name "contains") {
            $containsSchema = Get-JsonPropertyValue -Object $Schema -Name "contains"
            $matchedContains = $false
            foreach ($item in $items) {
                try {
                    Assert-ValueMatchesJsonSchema -Value $item -Schema $containsSchema -Path $Path
                    $matchedContains = $true
                    break
                }
                catch {
                }
            }
            if (-not $matchedContains) {
                throw "Manifest schema validation failed at ${Path}: no array item matched contains"
            }
        }
    }
}

function Assert-ManifestSchemaIfAvailable {
    param(
        [Parameter(Mandatory = $true)][object]$Manifest,
        [Parameter(Mandatory = $true)][string]$RepoRoot
    )

    $schemaPath = Join-Path $RepoRoot "Data\Archipelago\release_manifest_schema.json"
    if (-not (Test-Path -LiteralPath $schemaPath -PathType Leaf)) {
        Write-Warning "release_manifest_schema.json not found; skipping schema validation."
        return
    }

    $schema = Read-JsonFile -Path $schemaPath
    Assert-ValueMatchesJsonSchema -Value $Manifest -Schema $schema -Path "$"
}

function Assert-SafeRelativePackagePath {
    param([Parameter(Mandatory = $true)][string]$RelativePath)

    if ([string]::IsNullOrWhiteSpace($RelativePath)) {
        throw "Package manifest contains an empty relative path."
    }
    if ([System.IO.Path]::IsPathRooted($RelativePath)) {
        throw "Package manifest path must be relative: $RelativePath"
    }
    $normalized = $RelativePath.Replace("\", "/")
    foreach ($segment in $normalized.Split("/")) {
        if ($segment -match '[<>:"|?*\x00-\x1f]' -or $segment -match '[. ]$' -or -not $segment) {
            throw "Package manifest path has an unsafe segment: $RelativePath"
        }
    }
}

function Join-PackagePath {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$RelativePath
    )

    Assert-SafeRelativePackagePath -RelativePath $RelativePath
    return (Join-Path $Root ($RelativePath -replace "/", "\"))
}

function Assert-FileExists {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$RelativePath
    )

    $path = Join-PackagePath -Root $Root -RelativePath $RelativePath
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Package missing expected file: $RelativePath"
    }
}

function Assert-DirectoryExists {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$RelativePath
    )

    $path = Join-PackagePath -Root $Root -RelativePath $RelativePath
    if (-not (Test-Path -LiteralPath $path -PathType Container)) {
        throw "Package missing expected directory: $RelativePath"
    }
}

function Get-RelativeFilePath {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$Path
    )

    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd("\", "/")
    $pathFull = [System.IO.Path]::GetFullPath($Path)
    if (-not $pathFull.StartsWith($rootFull + [IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Path is not under expected root: $Path"
    }
    return $pathFull.Substring($rootFull.Length).TrimStart("\", "/").Replace("\", "/")
}

function Assert-NoForbiddenRetailPayload {
    param(
        [Parameter(Mandatory = $true)][string]$PackageRoot,
        [Parameter(Mandatory = $true)][object]$Manifest
    )

    $payload = Get-JsonPropertyValue -Object $Manifest -Name "payload"
    $forbiddenExtensions = New-Object System.Collections.Generic.HashSet[string] ([System.StringComparer]::OrdinalIgnoreCase)
    $forbiddenExtensions.Add(".big") | Out-Null
    foreach ($extension in (Get-SchemaValues -Value (Get-JsonPropertyValue -Object $payload -Name "forbiddenRetailExtensions"))) {
        if ($extension) {
            $forbiddenExtensions.Add(([string]$extension).ToLowerInvariant()) | Out-Null
        }
    }

    $badFiles = Get-ChildItem -LiteralPath $PackageRoot -Recurse -File |
        Where-Object { $forbiddenExtensions.Contains($_.Extension.ToLowerInvariant()) }
    if ($badFiles) {
        $message = ($badFiles | ForEach-Object { Get-RelativeFilePath -Root $PackageRoot -Path $_.FullName }) -join [Environment]::NewLine
        throw "Package contains forbidden retail payload files:`n$message"
    }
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

function Assert-NoTransientApWorldPayload {
    param([Parameter(Mandatory = $true)][string]$PackageRoot)

    $apworldRoot = Join-PackagePath -Root $PackageRoot -RelativePath "payload/APWorld"
    if (-not (Test-Path -LiteralPath $apworldRoot -PathType Container)) {
        return
    }

    $badFiles = @()
    foreach ($file in (Get-ChildItem -LiteralPath $apworldRoot -Recurse -File -Force)) {
        $relativePath = Get-RelativeFilePath -Root $PackageRoot -Path $file.FullName
        if (Test-IsTransientApWorldFile -RelativePath $relativePath) {
            $badFiles += $relativePath
        }
    }

    if ($badFiles.Count -gt 0) {
        $message = ($badFiles | Sort-Object) -join [Environment]::NewLine
        throw "Package contains transient APWorld artifacts:`n$message"
    }
}

function Assert-ExpectedEntries {
    param([Parameter(Mandatory = $true)][string]$PackageRoot)

    $allowedTopLevel = @("payload", "GeneralsAP-Release-Manifest.json", "README-PACKAGE.txt")
    foreach ($entry in (Get-ChildItem -LiteralPath $PackageRoot -Force)) {
        if ($allowedTopLevel -notcontains $entry.Name) {
            throw "Unexpected top-level package entry: $($entry.Name)"
        }
    }

    $payloadRoot = Join-Path $PackageRoot "payload"
    Assert-DirectoryExists -Root $PackageRoot -RelativePath "payload"
    $allowedPayloadEntries = @("Game", "Bridge", "APWorld", "Docs", "PopTracker")
    foreach ($entry in (Get-ChildItem -LiteralPath $payloadRoot -Force)) {
        if ($allowedPayloadEntries -notcontains $entry.Name) {
            throw "Unexpected package payload entry: payload/$($entry.Name)"
        }
    }
}

function Assert-ExpectedAlphaPackage {
    param(
        [Parameter(Mandatory = $true)][string]$PackageRoot,
        [Parameter(Mandatory = $true)][object]$Manifest
    )

    Assert-ExpectedEntries -PackageRoot $PackageRoot

    foreach ($relativePath in @(
        "GeneralsAP-Release-Manifest.json",
        "README-PACKAGE.txt",
        "payload/Game/generalszh.exe",
        "payload/Game/zlib1.dll",
        "payload/Game/Run-GeneralsAP.cmd",
        "payload/Game/Data/INI/Archipelago.ini",
        "payload/Game/Data/INI/ArchipelagoChallengeUnitProtection.ini",
        "payload/Game/Data/INI/UnlockableChecksDemo.ini"
    )) {
        Assert-FileExists -Root $PackageRoot -RelativePath $relativePath
    }

    $packagedExePath = Join-PackagePath -Root $PackageRoot -RelativePath "payload/Game/generalszh.exe"
    $packagedExeLatin1 = [System.Text.Encoding]::GetEncoding(28591).GetString([System.IO.File]::ReadAllBytes($packagedExePath))
    if ($packagedExeLatin1.Contains("-apTestFixture") -or $packagedExeLatin1.Contains("APTestFixture") -or $packagedExeLatin1.Contains("[APTestFixture")) {
        throw "Packaged payload/Game/generalszh.exe contains test-fixture code (ARCHIPELAGO_ENABLE_TEST_FIXTURE must be OFF for release/alpha packages)."
    }

    $payload = Get-JsonPropertyValue -Object $Manifest -Name "payload"
    $contentBound = (Get-JsonPropertyValue -Object $Manifest -Name "contentBoundInspection") -eq $true
    if ((Get-JsonPropertyValue -Object $Manifest -Name 'playerSetup') -eq $true -and -not $contentBound) {
        throw 'Player setup requires a content-bound runtime and selected APWorld.'
    }
    $expectedSlotVersion = if ($contentBound) { 3 } else { 2 }
    $expectedLogicModel = if ($contentBound) { "generalszh-foundry-v1" } else { "generalszh-alpha-grouped-v1" }
    if ((Get-JsonPropertyValue -Object $Manifest -Name "slotDataVersion") -ne $expectedSlotVersion -or
        (Get-JsonPropertyValue -Object $Manifest -Name "logicModel") -cne $expectedLogicModel) {
        throw "Release manifest slot version, logic model and Foundry inspection mode disagree."
    }
    $gameRoot = Join-Path $PackageRoot "payload\Game"
    $claimedGameFiles = New-Object System.Collections.Generic.HashSet[string] ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($relativePath in (Get-SchemaValues -Value (Get-JsonPropertyValue -Object $payload -Name "gameOverlayFiles"))) {
        $normalized = ([string]$relativePath).Replace("\", "/")
        Assert-SafeRelativePackagePath -RelativePath $normalized
        $claimedGameFiles.Add($normalized) | Out-Null
        Assert-FileExists -Root $gameRoot -RelativePath $normalized
    }

    foreach ($requiredGameFile in @(
        "generalszh.exe",
        "zlib1.dll",
        "Run-GeneralsAP.cmd",
        "Data/INI/Archipelago.ini",
        "Data/INI/ArchipelagoChallengeUnitProtection.ini",
        "Data/INI/UnlockableChecksDemo.ini"
    )) {
        if (-not $claimedGameFiles.Contains($requiredGameFile)) {
            throw "Release manifest does not claim required game overlay file: $requiredGameFile"
        }
    }

    foreach ($actualFile in (Get-ChildItem -LiteralPath $gameRoot -Recurse -File)) {
        $relativePath = Get-RelativeFilePath -Root $gameRoot -Path $actualFile.FullName
        if (-not $claimedGameFiles.Contains($relativePath)) {
            throw "payload/Game contains an unclaimed file: $relativePath"
        }
    }

    $bridgeBundled = [bool](Get-JsonPropertyValue -Object $Manifest -Name "bridgeBundled")
    $bridgeKind = [string](Get-JsonPropertyValue -Object $Manifest -Name "bridgeKind")
    $bridgePath = Get-JsonPropertyValue -Object $payload -Name "bridgePath"
    if ($bridgeBundled) {
        if ($bridgeKind -eq "none") {
            throw "Release manifest claims bridgeBundled but bridgeKind is none."
        }
        if ($bridgeKind -eq "staging_stub") {
            throw "Release manifest bundles a bridge executable but bridgeKind is staging_stub."
        }
        if ($null -eq $bridgePath) {
            throw "Release manifest claims bridgeBundled but payload.bridgePath is null."
        }
        Assert-FileExists -Root $PackageRoot -RelativePath ([string]$bridgePath)
    }
    else {
        if ($bridgeKind -ne "none") {
            throw "Release manifest bridgeKind must be none when bridgeBundled is false."
        }
        if ($null -ne $bridgePath) {
            throw "Release manifest bridgePath must be null when bridgeBundled is false."
        }
        Assert-FileExists -Root $PackageRoot -RelativePath "payload/Bridge/README-BRIDGE-NOT-BUNDLED.txt"
    }

    $apworldPayload = [string](Get-JsonPropertyValue -Object $payload -Name "apworldPayload")
    if ($contentBound) {
        if ($apworldPayload -cne "apworld" -or -not $bridgeBundled -or $bridgeKind -cne "real" -or
            $bridgePath -cne "payload/Bridge/GeneralsAPBridge.exe") {
            throw "Content-bound inspection requires the selected .apworld and real bridge."
        }
        Assert-FoundryBinding -PackageRoot $PackageRoot -Manifest $Manifest
    }
    if ($apworldPayload -eq "folder") {
        Assert-DirectoryExists -Root $PackageRoot -RelativePath "payload/APWorld/generalszh"
        foreach ($relativePath in @(
            "payload/APWorld/generalszh/archipelago.json",
            "payload/APWorld/generalszh/__init__.py",
            "payload/APWorld/generalszh/constants.py",
            "payload/APWorld/generalszh/content_framework.py",
            "payload/APWorld/generalszh/world.py",
            "payload/APWorld/generalszh/items.py",
            "payload/APWorld/generalszh/locations.py",
            "payload/APWorld/generalszh/location_catalog.py",
            "payload/APWorld/generalszh/options.py",
            "payload/APWorld/generalszh/regions.py",
            "payload/APWorld/generalszh/rules.py",
            "payload/APWorld/generalszh/testing_catalog.py",
            "payload/APWorld/generalszh/slot_data.py"
        )) {
            Assert-FileExists -Root $PackageRoot -RelativePath $relativePath
        }
    }
    elseif ($apworldPayload -eq "apworld") {
        Assert-FileExists -Root $PackageRoot -RelativePath "payload/APWorld/generalszh.apworld"
    }

    if ($Manifest.payload.PSObject.Properties.Name -contains "popTrackerPath" -and $Manifest.payload.popTrackerPath) {
        $ptRel = [string]$Manifest.payload.popTrackerPath
        Assert-FileExists -Root $PackageRoot -RelativePath $ptRel
        $ptZipPath = Join-PackagePath -Root $PackageRoot -RelativePath $ptRel
        Assert-SafeZipEntries -ZipPath $ptZipPath
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $ptArchive = [System.IO.Compression.ZipFile]::OpenRead($ptZipPath)
        try {
            $ptEntries = @($ptArchive.Entries | ForEach-Object { $_.FullName -replace '\\', '/' })
            foreach ($req in @(
                "manifest.json",
                "maps/maps.json",
                "locations/locations.json",
                "items/items.json",
                "scripts/autotracking/location_mapping.lua",
                "scripts/autotracking/item_mapping.lua"
            )) {
                if ($ptEntries -notcontains $req) {
                    throw "Bundled PopTracker ZIP missing required entry '$req': $ptRel"
                }
            }
            $ptManifestEntry = $ptArchive.Entries | Where-Object { ($_.FullName -replace '\\', '/') -eq "manifest.json" } | Select-Object -First 1
            if ($ptManifestEntry -and (Test-Path -LiteralPath (Join-PackagePath -Root $PackageRoot -RelativePath "payload/APWorld/Foundry-Input-Binding.json") -PathType Leaf)) {
                $reader = [System.IO.StreamReader]::new($ptManifestEntry.Open(), [System.Text.Encoding]::UTF8)
                try { $ptManifest = $reader.ReadToEnd() | ConvertFrom-Json }
                finally { $reader.Dispose() }
                $bindingObj = Get-Content -LiteralPath (Join-PackagePath -Root $PackageRoot -RelativePath "payload/APWorld/Foundry-Input-Binding.json") -Raw | ConvertFrom-Json
                if ($ptManifest.source_bundle_hash -and $bindingObj.bundleHash -and ($ptManifest.source_bundle_hash -ne $bindingObj.bundleHash)) {
                    throw "PopTracker source_bundle_hash mismatch: tracker=$($ptManifest.source_bundle_hash) binding=$($bindingObj.bundleHash)"
                }
            }
        }
        finally {
            $ptArchive.Dispose()
        }
    }
}

function Assert-BoundFileHash {
    param([string]$PackageRoot, [string]$RelativePath, [object]$Expected)

    Assert-FileExists -Root $PackageRoot -RelativePath $RelativePath
    $path = Join-PackagePath -Root $PackageRoot -RelativePath $RelativePath
    $stream = [IO.File]::OpenRead($path)
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try { $actual = [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace("-", "") }
    finally {
        $hasher.Dispose()
        $stream.Dispose()
    }
    if ($Expected -isnot [string] -or $Expected -notmatch '\A[0-9A-Fa-f]{64}\z' -or $actual -ine $Expected) {
        throw "Foundry input binding SHA-256 mismatch: $RelativePath"
    }
}

function Read-ApWorldJson {
    param([object]$Archive, [string]$Name)

    $entry = $Archive.GetEntry($Name)
    if (-not $entry -or $entry.Length -gt 8388608) {
        throw "Selected APWorld is missing supported metadata: $Name"
    }
    $reader = [IO.StreamReader]::new($entry.Open())
    try { return ConvertFrom-JsonText -Text $reader.ReadToEnd() }
    finally { $reader.Dispose() }
}

function Assert-FoundryBinding {
    param([string]$PackageRoot, [object]$Manifest)

    $bindingPath = "payload/Docs/Foundry-Input-Binding.json"
    foreach ($path in @($bindingPath, "payload/Docs/LICENSE.md", "payload/Docs/SOURCE.txt", "payload/Docs/BRIDGE-SETUP.txt")) {
        Assert-FileExists -Root $PackageRoot -RelativePath $path
    }
    $binding = Read-JsonFile -Path (Join-PackagePath -Root $PackageRoot -RelativePath $bindingPath)
    $expectedKeys = @(
        "kind", "schemaVersion", "generalsApCommit", "superHackersRef", "bridgeVersion", "apworldVersion",
        "bridgeFiles", "apworldSha256", "gameFiles", "bundleHash", "sourceHash", "combatProfileHash"
    )
    $playerSetup = (Get-JsonPropertyValue -Object $Manifest -Name 'playerSetup') -eq $true
    if ($playerSetup) { $expectedKeys += 'nativeBuildReceiptSha256' }
    if ($binding -isnot [System.Collections.IDictionary] -or
        @(Compare-Object -ReferenceObject $expectedKeys -DifferenceObject @(Get-JsonPropertyNames -Object $binding)).Count -ne 0 -or
        $binding["kind"] -cne "generalsap_alpha_foundry_input_binding" -or $binding["schemaVersion"] -ne 1) {
        throw "Unsupported Foundry input binding."
    }
    foreach ($name in @("generalsApCommit", "superHackersRef", "bridgeVersion", "apworldVersion")) {
        Assert-JsonValueEquals -Actual (Get-JsonPropertyValue -Object $Manifest -Name $name) -Expected $binding[$name] -Path $name
    }
    $payload = Get-JsonPropertyValue -Object $Manifest -Name "payload"
    $gameFiles = $binding["gameFiles"]
    $gameNames = @((Get-JsonPropertyValue -Object $payload -Name "gameOverlayFiles") | Where-Object { $_ -cne "Run-GeneralsAP.cmd" })
    if ($gameFiles -isnot [System.Collections.IDictionary] -or -not $gameFiles.ContainsKey("Data/APCampMarauder.ini") -or
        @(Compare-Object -CaseSensitive -ReferenceObject $gameNames -DifferenceObject @($gameFiles.Keys)).Count -ne 0) {
        throw "Foundry input binding must identify the exact game overlay files and the selected camp asset."
    }
    foreach ($name in $gameNames) {
        Assert-BoundFileHash -PackageRoot $PackageRoot -RelativePath "payload/Game/$name" -Expected $gameFiles[$name]
    }
    if ($playerSetup) {
        foreach ($name in @('Window/Menus/ArchipelagoHub.wnd', 'Window/Menus/APConnect.wnd',
                'Window/Menus/APMissionIntel.wnd', 'Window/Menus/APCheckTracker.wnd',
                'Window/Menus/APLogicMapOverlay.wnd',
                'Data/Archipelago/Setup/main_menu_patch_recipe.json', 'Data/Archipelago/Setup/ap_shell_strings.json',
                'Data/Archipelago/UI/ap_logic_map_theme.json',
                'Data/Archipelago/UI/Maps/map_geometry.json',
                'Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini',
                'Data/INI/MappedImages/HandCreated/zz_ArchipelagoMaps.ini',
                'Data/INI/WindowTransitions/zz_ArchipelagoTransitions.ini',
                'Data/INI/PlayerTemplate/zz_APCoalitionPlayerTemplate.ini',
                'Data/INI/ControlBarScheme/zz_APCoalitionControlBarScheme.ini',
                'Data/INI/CommandButton/zz_APCoalitionCommandButtons.ini',
                'Data/INI/CommandSet/zz_APCoalitionCommandSets.ini',
                'Data/INI/Object/zz_APCoalitionObjects.ini')) {
            if (-not $gameFiles.ContainsKey($name)) { throw "Player setup is missing $name" }
        }
        $receiptPath = 'payload/Docs/Native-Build-Receipt.json'
        Assert-BoundFileHash -PackageRoot $PackageRoot -RelativePath $receiptPath -Expected $binding['nativeBuildReceiptSha256']
        $receipt = Read-JsonFile -Path (Join-PackagePath -Root $PackageRoot -RelativePath $receiptPath)
        if ($receipt -isnot [System.Collections.IDictionary] -or
            $receipt['kind'] -cne 'generalsap_native_player_release_build' -or $receipt['schemaVersion'] -ne 1 -or
            $receipt['configuration'] -cne 'Release' -or $receipt['debugCheats'] -isnot [bool] -or $receipt['debugCheats'] -or
            $receipt['syntheticConnectionAcceptance'] -isnot [bool] -or $receipt['syntheticConnectionAcceptance'] -or
            $receipt['sourceCommit'] -cne $binding['generalsApCommit'] -or $receipt['sourceCommit'] -notmatch '\A[0-9a-f]{40}\z' -or
            $receipt['nativeExeSha256'] -cne $gameFiles['generalszh.exe'] -or
            $receipt['candidateBundleHash'] -cne $binding['bundleHash'] -or
            $receipt['combatProfileHash'] -cne $binding['combatProfileHash'] -or
            $receipt['sourceLockSha256'] -notmatch '\A[0-9a-f]{64}\z' -or
            $receipt['cacheSha256'] -notmatch '\A[0-9a-f]{64}\z' -or $receipt['compileCommandsSha256'] -notmatch '\A[0-9a-f]{64}\z') {
            throw 'Player setup requires a matching native Release build with recorded sources and debug cheats disabled.'
        }
    }
    $bridgeNames = @("GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json")
    $bridgeFiles = $binding["bridgeFiles"]
    $bridgeRoot = Join-PackagePath -Root $PackageRoot -RelativePath "payload/Bridge"
    $actualBridgeNames = @(Get-ChildItem -LiteralPath $bridgeRoot -Force | ForEach-Object { $_.Name })
    if ($bridgeFiles -isnot [System.Collections.IDictionary] -or
        @(Compare-Object -CaseSensitive -ReferenceObject $bridgeNames -DifferenceObject @($bridgeFiles.Keys)).Count -ne 0 -or
        @(Compare-Object -CaseSensitive -ReferenceObject $bridgeNames -DifferenceObject $actualBridgeNames).Count -ne 0) {
        throw "Content-bound inspection must identify the bridge EXE and framework-dependent sidecars."
    }
    foreach ($name in $bridgeNames) {
        Assert-BoundFileHash -PackageRoot $PackageRoot -RelativePath "payload/Bridge/$name" -Expected $bridgeFiles[$name]
    }
    $apworld = "payload/APWorld/generalszh.apworld"
    Assert-BoundFileHash -PackageRoot $PackageRoot -RelativePath $apworld -Expected $binding["apworldSha256"]
    $apworldPath = Join-PackagePath -Root $PackageRoot -RelativePath $apworld
    $apworldRoot = Split-Path -Path $apworldPath -Parent
    if (@(Get-ChildItem -LiteralPath $apworldRoot -Force).Count -ne 1) {
        throw "Content-bound inspection contains another APWorld payload."
    }
    Assert-SafeZipEntries -ZipPath $apworldPath
    $archive = [IO.Compression.ZipFile]::OpenRead($apworldPath)
    try {
        foreach ($entry in $archive.Entries) {
            if (-not $entry.FullName.StartsWith("generalszh/", [StringComparison]::Ordinal) -or
                (Test-IsTransientApWorldFile -RelativePath $entry.FullName)) {
                throw "Selected APWorld contains an unexpected entry: $($entry.FullName)"
            }
        }
        foreach ($path in @("generalszh/__init__.py", "generalszh/world.py", "generalszh/foundry_content.py")) {
            if (-not $archive.GetEntry($path)) {
                throw "Selected APWorld is missing $path."
            }
        }
        $world = Read-ApWorldJson -Archive $archive -Name "generalszh/archipelago.json"
        $content = Read-ApWorldJson -Archive $archive -Name "generalszh/data/foundry-content.json"
        $worldGame = Get-JsonPropertyValue -Object $world -Name "game"
        $worldVersion = Get-JsonPropertyValue -Object $world -Name "world_version"
        $contentKind = Get-JsonPropertyValue -Object $content -Name "kind"
        $contentSchemaVersion = Get-JsonPropertyValue -Object $content -Name "schemaVersion"
        $contentLogicModel = Get-JsonPropertyValue -Object $content -Name "logicModel"
        if ($worldGame -cne "Command & Conquer Generals: Zero Hour" -or $worldVersion -cne $binding["apworldVersion"] -or
            $contentKind -cne "generalsap_foundry_content" -or $contentSchemaVersion -ne 1 -or
            $contentLogicModel -notin @("generalszh-foundry-v1", "generalszh-foundry-v2-expanded-v1")) {
            throw "Selected APWorld does not match the Foundry runtime metadata."
        }
        foreach ($name in @("bundleHash", "sourceHash", "combatProfileHash")) {
            $actual = Get-JsonPropertyValue -Object $content -Name $name
            if ($actual -isnot [string] -or $actual -cnotmatch '\A[0-9a-f]{64}\z' -or $actual -cne $binding[$name]) {
                throw "Selected APWorld content does not match its binding: $name"
            }
        }
    }
    finally { $archive.Dispose() }
}

function Assert-SafeZipEntries {
    param([Parameter(Mandatory = $true)][string]$ZipPath)

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        foreach ($entry in $archive.Entries) {
            $entryName = $entry.FullName.Replace("\", "/").TrimEnd("/")
            try { Assert-SafeRelativePackagePath -RelativePath $entryName }
            catch { throw "Package zip contains an unsafe entry path: $($entry.FullName)" }
            if (-not $seen.Add($entryName)) {
                throw "Package zip contains a duplicate entry path: $($entry.FullName)"
            }
            if ([System.IO.Path]::GetExtension($entry.FullName).Equals(".big", [System.StringComparison]::OrdinalIgnoreCase)) {
                throw "Package zip contains forbidden retail payload entry: $($entry.FullName)"
            }
        }
    }
    finally {
        $archive.Dispose()
    }
}

function Get-ExtractedPackageRoot {
    param([Parameter(Mandatory = $true)][string]$ExtractRoot)

    $directManifestPath = Join-Path $ExtractRoot "GeneralsAP-Release-Manifest.json"
    if (Test-Path -LiteralPath $directManifestPath -PathType Leaf) {
        return $ExtractRoot
    }

    $manifestPaths = @(Get-ChildItem -LiteralPath $ExtractRoot -Recurse -File -Filter "GeneralsAP-Release-Manifest.json")
    if ($manifestPaths.Count -ne 1) {
        throw "Package zip must contain exactly one GeneralsAP-Release-Manifest.json; found $($manifestPaths.Count)."
    }
    return (Split-Path -Path $manifestPaths[0].FullName -Parent)
}

function Test-IsSameOrUnderPath {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Root
    )

    $pathFull = [System.IO.Path]::GetFullPath($Path).TrimEnd("\", "/")
    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd("\", "/")
    return ($pathFull.Equals($rootFull, [System.StringComparison]::OrdinalIgnoreCase) -or
        $pathFull.StartsWith($rootFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase))
}

function Assert-NoExtractedEntriesOutsidePackageRoot {
    param(
        [Parameter(Mandatory = $true)][string]$ExtractRoot,
        [Parameter(Mandatory = $true)][string]$PackageRoot
    )

    $extractRootFull = [System.IO.Path]::GetFullPath($ExtractRoot)
    $packageRootFull = [System.IO.Path]::GetFullPath($PackageRoot)
    if (-not (Test-IsSameOrUnderPath -Path $packageRootFull -Root $extractRootFull)) {
        throw "Selected package root is not under zip extraction root: $packageRootFull"
    }
    if (Test-IsSameOrUnderPath -Path $extractRootFull -Root $packageRootFull) {
        return
    }

    $outsideEntries = @()
    foreach ($entry in (Get-ChildItem -LiteralPath $extractRootFull -Recurse -Force)) {
        if ((Test-IsSameOrUnderPath -Path $entry.FullName -Root $packageRootFull) -or
            (Test-IsSameOrUnderPath -Path $packageRootFull -Root $entry.FullName)) {
            continue
        }
        $outsideEntries += Get-RelativeFilePath -Root $extractRootFull -Path $entry.FullName
    }

    if ($outsideEntries.Count -gt 0) {
        $message = ($outsideEntries | Sort-Object) -join [Environment]::NewLine
        throw "Package zip contains entries outside selected package root:`n$message"
    }
}

function Assert-PackageRoot {
    param(
        [Parameter(Mandatory = $true)][string]$PackageRoot,
        [Parameter(Mandatory = $true)][string]$RepoRoot
    )

    $PackageRoot = [System.IO.Path]::GetFullPath($PackageRoot)
    if (-not (Test-Path -LiteralPath $PackageRoot -PathType Container)) {
        throw "PackageRoot does not exist: $PackageRoot"
    }

    $manifestPath = Join-Path $PackageRoot "GeneralsAP-Release-Manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        throw "Package missing GeneralsAP-Release-Manifest.json: $PackageRoot"
    }

    $manifest = Read-JsonFile -Path $manifestPath
    Assert-ManifestSchemaIfAvailable -Manifest $manifest -RepoRoot $RepoRoot
    Assert-NoForbiddenRetailPayload -PackageRoot $PackageRoot -Manifest $manifest
    Assert-NoTransientApWorldPayload -PackageRoot $PackageRoot
    Assert-ExpectedAlphaPackage -PackageRoot $PackageRoot -Manifest $manifest
    Write-Host ("PACKAGE_VALIDATION_OK: {0}" -f $PackageRoot)
}

$resolvedRepoRoot = Get-RepoRoot
$tempRoot = $null
try {
    if ($PSCmdlet.ParameterSetName -eq "ZipPath") {
        $ZipPath = [System.IO.Path]::GetFullPath($ZipPath)
        if (-not (Test-Path -LiteralPath $ZipPath -PathType Leaf)) {
            throw "ZipPath does not exist: $ZipPath"
        }
        Assert-SafeZipEntries -ZipPath $ZipPath
        $tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("GeneralsAP-PackageValidation-" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
        if ($PSVersionTable.PSVersion.Major -ge 6) {
            Expand-Archive -LiteralPath $ZipPath -DestinationPath $tempRoot -Force
        }
        else {
            [System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $tempRoot)
        }
        $extractedPackageRoot = Get-ExtractedPackageRoot -ExtractRoot $tempRoot
        Assert-NoExtractedEntriesOutsidePackageRoot -ExtractRoot $tempRoot -PackageRoot $extractedPackageRoot
        Assert-PackageRoot -PackageRoot $extractedPackageRoot -RepoRoot $resolvedRepoRoot
        Write-Host ("PACKAGE_ZIP_VALIDATION_OK: {0}" -f $ZipPath)
        if ($KeepExtracted) {
            Write-Host ("Extracted package kept at: {0}" -f $tempRoot)
            $tempRoot = $null
        }
    }
    else {
        Assert-PackageRoot -PackageRoot $PackageRoot -RepoRoot $resolvedRepoRoot
    }
}
finally {
    if ($tempRoot -and (Test-Path -LiteralPath $tempRoot)) {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
