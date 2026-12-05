#Requires -Version 7.0
<#
.SYNOPSIS
  Collect the ra2-yr-vera20k-ini data snapshot.

.DESCRIPTION
  Idempotent collector for the stage-one skill data directory:
    1. validate source paths
    2. run extract-ini.exe in data/.staging (CWD must be staging; output lands in ini/)
    3. move the 29 retail INIs + extraction.log into data/retail/
    4. copy the 153 top-level VERA20K docs .md + _config.yml
    5. copy the 8 FA2 reference files
    6. copy the 5 runtime files (config.toml itself is NEVER copied)
    7. hash the 16 MIX files: Steam vs GameData -> data/steam-source.json
    8. hash lightning (29) and red2 (34) -> data/crosscheck/{hashes.json,baseline-diff.md}
    9. write data/vera20k/engine.json (git/Cargo/docs/config keys/INI sections)
   10. run scan_engine_keys.py -> data/vera20k/supported-keys-raw.json
   11. fetch the ModEnc category index (non-fatal on network failure)
   12. write data/MANIFEST.json + data/MANIFEST.md

  Re-running overwrites derived files. Extraction is skipped when data/retail already
  holds the INIs unless -Force is passed; -Force wipes data/retail and re-extracts.

.PARAMETER Force
  Re-extract from the MIX archives (clears data/retail first).

.PARAMETER SkipModEnc
  Skip the ModEnc API step (offline runs).

.EXAMPLE
  pwsh -NoProfile -File .dsh\skills\ra2-yr-vera20k-ini\scripts\collect_data.ps1 -Force
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [switch]$SkipModEnc
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

# ---------------------------------------------------------------- paths ----
$SkillRoot = Split-Path -Parent $PSScriptRoot
$DataDir   = Join-Path $SkillRoot 'data'
$RetailDir = Join-Path $DataDir 'retail'
$CrossDir  = Join-Path $DataDir 'crosscheck'
$Fa2Dir    = Join-Path $DataDir 'fa2'
$VeraDir   = Join-Path $DataDir 'vera20k'
$DocsDir   = Join-Path $VeraDir 'docs'
$RunDir    = Join-Path $VeraDir 'runtime'
$ModencDir = Join-Path $DataDir 'modenc'
$Staging   = Join-Path $DataDir '.staging'

# 本机路径不进仓库：由环境变量提供，缺一个就立刻报错。
$GameData     = $env:VERA20K_GAMEDATA
$SteamYR      = $env:YR_STEAM_DIR
$ExtractExe   = $env:VERA20K_EXTRACT
$SrcRoot      = $env:VERA20K_SRC
$LightningIni = $env:VERA20K_LIGHTNING_INI
$Red2Dir      = $env:YR_DATA_DIR
$Fa2Src       = $env:FA2_SRC
$VeraInstall  = $env:VERA20K_DIR
$requiredEnv = [ordered]@{
    VERA20K_GAMEDATA      = $GameData
    YR_STEAM_DIR          = $SteamYR
    VERA20K_EXTRACT       = $ExtractExe
    VERA20K_SRC           = $SrcRoot
    VERA20K_LIGHTNING_INI = $LightningIni
    YR_DATA_DIR           = $Red2Dir
    FA2_SRC               = $Fa2Src
    VERA20K_DIR           = $VeraInstall
}
foreach ($pair in $requiredEnv.GetEnumerator()) {
    if (-not $pair.Value) {
        throw "collect_data.ps1: 环境变量 $($pair.Key) 未设置（本机路径不进仓库）"
    }
}
$Python       = 'python'

$Core6 = @('rulesmd.ini', 'artmd.ini', 'aimd.ini', 'soundmd.ini', 'evamd.ini', 'thememd.ini')
$Fa2Names = @(
    'FAData.ini', 'FALanguage.ini', 'FALangmdcs.ini', '字典.txt',
    'rule.ini翻译.txt', 'rules.ini', 'StdMapRA2.ini', '_BATTLE.INI'
)
$RunNames = @(
    'config.toml.example', 'VERA.INI', 'SkirmishSetups.ini', 'MapLibrary.json', 'README.txt'
)
# Exact ModEnc category titles (discovered via list=allcategories; the shorthand in the
# brief maps to these "…Flags"/"…Sections" titles).
$ModEncCategories = @(
    'Rules(md).ini Flags', 'Rules(md).ini Sections', 'Art(md).ini Flags',
    'Ai(md).ini Flags', 'Ai(md).ini Sections', 'AircraftTypes Flags',
    'BuildingTypes Flags', 'VehicleTypes Flags', 'InfantryTypes Flags',
    'TechnoTypes Flags', 'Warhead Flags', 'Weapon Flags', 'SuperWeaponTypes Flags',
    'Animations Flags', 'Projectile Flags', 'Ares Flags', 'General Flags',
    'CombatDamage Flags', 'Maps Flags'
)

$SourceMap = @{}
$Timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')

# -------------------------------------------------------------- helpers ----
function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "== $Message"
}

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Save-Json($Object, [string]$Path) {
    $json = $Object | ConvertTo-Json -Depth 12
    Set-Content -LiteralPath $Path -Value $json -Encoding utf8
}

function Set-Source([string]$RelPath, [string]$Label) {
    $SourceMap[$RelPath] = $Label
}

function Get-IniTable([string]$Dir, [int]$Expected) {
    $items = @(Get-ChildItem -LiteralPath $Dir -File -Filter *.ini | Sort-Object Name)
    if ($items.Count -ne $Expected) {
        throw "$Dir INI 数 = $($items.Count)（期望 $Expected）"
    }
    $rows = New-Object System.Collections.Generic.List[object]
    foreach ($file in $items) {
        $rows.Add([ordered]@{
            name   = $file.Name
            bytes  = $file.Length
            sha256 = (Get-Sha256 $file.FullName)
        })
    }
    return $rows
}

function Compare-IniTables($Base, $Other) {
    $otherByName = @{}
    foreach ($item in $Other) {
        $otherByName[$item.name.ToLowerInvariant()] = $item
    }
    $rows = New-Object System.Collections.Generic.List[object]
    foreach ($b in $Base) {
        $key = $b.name.ToLowerInvariant()
        $present = $otherByName.ContainsKey($key)
        $otherSha = $null
        $equal = $false
        if ($present) {
            $other = $otherByName[$key]
            $otherSha = $other.sha256
            $equal = ($b.sha256 -eq $otherSha)
        }
        $rows.Add([ordered]@{
            name          = $b.name
            retail_sha256 = $b.sha256
            other_sha256  = $otherSha
            present       = $present
            equal         = $equal
        })
    }
    return $rows
}

function Get-TomlSections([string]$Path) {
    $sections = New-Object System.Collections.Generic.List[object]
    $current = $null
    $keys = $null
    foreach ($line in (Get-Content -LiteralPath $Path)) {
        $trimmed = $line.Trim()
        if ($trimmed -eq '' -or $trimmed.StartsWith('#')) { continue }
        $m = [regex]::Match($trimmed, '^\[(.+)\]$')
        if ($m.Success) {
            if ($null -ne $current) {
                $sections.Add([ordered]@{ name = $current; keys = $keys.ToArray() })
            }
            $current = $m.Groups[1].Value
            $keys = New-Object System.Collections.Generic.List[string]
            continue
        }
        if ($null -ne $current) {
            $km = [regex]::Match($trimmed, '^([A-Za-z0-9_]+)\s*=')
            if ($km.Success) { $keys.Add($km.Groups[1].Value) }
        }
    }
    if ($null -ne $current) {
        $sections.Add([ordered]@{ name = $current; keys = $keys.ToArray() })
    }
    return $sections
}

function Get-IniSectionNames([string]$Path) {
    $names = New-Object System.Collections.Generic.List[string]
    foreach ($line in (Get-Content -LiteralPath $Path)) {
        $m = [regex]::Match($line, '^\s*\[(.+?)\]\s*$')
        if ($m.Success) { $names.Add($m.Groups[1].Value) }
    }
    return $names
}

# ---------------------------------------------------------- 0. validate ----
Write-Step '0/11 校验源路径'
$requiredPaths = [ordered]@{
    'GameData'       = $GameData
    'Steam YR'       = $SteamYR
    'extract-ini.exe' = $ExtractExe
    'VERA20K src'    = $SrcRoot
    'lightning ini'  = $LightningIni
    'red2'           = $Red2Dir
    'FA2 dir'        = $Fa2Src
    'VERA20K install' = $VeraInstall
}
foreach ($name in $requiredPaths.Keys) {
    $path = $requiredPaths[$name]
    if (-not (Test-Path -LiteralPath $path)) { throw "缺少 $name`: $path" }
}
$mustFiles = @(
    (Join-Path $SrcRoot 'docs'),
    (Join-Path $SrcRoot 'src\rules'),
    (Join-Path $SrcRoot 'Cargo.toml'),
    (Join-Path $VeraInstall 'config.toml'),
    (Join-Path $VeraInstall 'VERA.INI'),
    (Join-Path $VeraInstall 'SkirmishSetups.ini')
)
foreach ($path in $mustFiles) {
    if (-not (Test-Path -LiteralPath $path)) { throw "缺少: $path" }
}

foreach ($dir in @($RetailDir, $CrossDir, $Fa2Dir, $VeraDir, $DocsDir, $RunDir, $ModencDir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

# --------------------------------------------------------- 1. extraction ----
Write-Step '1/11 提取零售 INI（extract-ini.exe）'
$retailReady = Test-Path -LiteralPath (Join-Path $RetailDir 'rulesmd.ini')
if ($Force) {
    if (Test-Path -LiteralPath $RetailDir) {
        Remove-Item -LiteralPath $RetailDir -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $RetailDir | Out-Null
    $retailReady = $false
}
if (-not $retailReady) {
    if (Test-Path -LiteralPath $Staging) {
        Remove-Item -LiteralPath $Staging -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $Staging | Out-Null
    $logPath = Join-Path $Staging 'extraction.log'
    Push-Location -LiteralPath $Staging
    try {
        & $ExtractExe $GameData *> $logPath
        $exitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
    if ($exitCode -ne 0) {
        throw "extract-ini 失败，exit=$exitCode，日志：$logPath"
    }
    $iniDir = Join-Path $Staging 'ini'
    if (-not (Test-Path -LiteralPath $iniDir)) { throw "extract-ini 未生成 ini/：$iniDir" }
    $produced = @(Get-ChildItem -LiteralPath $iniDir -File)
    if ($produced.Count -lt 20) {
        throw "extract-ini 仅产出 $($produced.Count) 个文件（期望 29 = 20 + 9）"
    }
    Move-Item -Path (Join-Path $iniDir '*') -Destination $RetailDir -Force
    Move-Item -LiteralPath $logPath -Destination (Join-Path $RetailDir 'extraction.log') -Force
    Remove-Item -LiteralPath $Staging -Recurse -Force
}
$retailInis = @(Get-ChildItem -LiteralPath $RetailDir -File -Filter *.ini)
Write-Host "retail INI = $($retailInis.Count)（期望 29 = 20 固定列 + 9 模式）"
if ($retailInis.Count -ne 29) {
    Write-Warning "retail INI 数不是 29；核心 6 仍会校验，其余差异记 WARN"
}
foreach ($file in (Get-ChildItem -LiteralPath $RetailDir -File)) {
    if ($file.Name -eq 'extraction.log') {
        Set-Source "data/retail/extraction.log" 'extract-ini.exe stdout/stderr'
    }
    else {
        Set-Source "data/retail/$($file.Name)" "extract-ini.exe $GameData"
    }
}

# --------------------------------------------------------------- 2. docs ----
Write-Step '2/11 复制 VERA20K docs 顶层'
$docsSrc = Join-Path $SrcRoot 'docs'
$docsTop = @(Get-ChildItem -LiteralPath $docsSrc -File | Where-Object {
        $_.Extension -eq '.md' -or $_.Name -eq '_config.yml'
    })
$docsTopMd = @($docsTop | Where-Object { $_.Extension -eq '.md' }).Count
if ($docsTopMd -ne 153) { throw "docs 顶层 md = $docsTopMd（期望 153）" }
if ($docsTop.Count -ne 154) { throw "docs 顶层文件 = $($docsTop.Count)（期望 154 = 153 md + _config.yml）" }
foreach ($file in $docsTop) {
    Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $DocsDir $file.Name) -Force
    Set-Source "data/vera20k/docs/$($file.Name)" "$docsSrc\$($file.Name)"
}
Write-Host "docs: $docsTopMd md + _config.yml"

# ---------------------------------------------------------------- 3. FA2 ----
Write-Step '3/11 复制 FA2 解释源'
foreach ($name in $Fa2Names) {
    $src = Join-Path $Fa2Src $name
    if (-not (Test-Path -LiteralPath $src)) { throw "FA2 缺少 $name" }
    Copy-Item -LiteralPath $src -Destination (Join-Path $Fa2Dir $name) -Force
    Set-Source "data/fa2/$name" $src
}
Write-Host "FA2: $($Fa2Names.Count) 个文件"

# ------------------------------------------------------------ 4. runtime ----
Write-Step '4/11 复制 runtime 快照（config.toml 只记哈希，不复制）'
foreach ($name in $RunNames) {
    $src = Join-Path $VeraInstall $name
    if (-not (Test-Path -LiteralPath $src)) { throw "runtime 缺少 $name" }
    Copy-Item -LiteralPath $src -Destination (Join-Path $RunDir $name) -Force
    Set-Source "data/vera20k/runtime/$name" $src
}
if (Test-Path -LiteralPath (Join-Path $RunDir 'config.toml')) {
    throw 'runtime/ 不应包含 config.toml'
}
Write-Host "runtime: $($RunNames.Count) 个文件（不含 config.toml）"

# ------------------------------------------------------- 5. steam source ----
Write-Step '5/11 计算 16 MIX 的 Steam vs GameData 哈希'
$gamedataMix = @(Get-ChildItem -LiteralPath $GameData -File -Filter *.mix)
$steamMix = @(Get-ChildItem -LiteralPath $SteamYR -File -Filter *.mix)
if ($gamedataMix.Count -ne 16) { throw "GameData MIX = $($gamedataMix.Count)（期望 16）" }
if ($steamMix.Count -ne 16) { throw "Steam MIX = $($steamMix.Count)（期望 16）" }
$steamByName = @{}
foreach ($file in $steamMix) { $steamByName[$file.Name.ToLowerInvariant()] = $file }
$mixes = New-Object System.Collections.Generic.List[object]
foreach ($g in $gamedataMix) {
    $key = $g.Name.ToLowerInvariant()
    if (-not $steamByName.ContainsKey($key)) { throw "Steam 缺少 $($g.Name)" }
    $s = $steamByName[$key]
    $gh = Get-Sha256 $g.FullName
    $sh = Get-Sha256 $s.FullName
    $mixes.Add([ordered]@{
        name            = $g.Name
        steam_name      = $s.Name
        gamedata_bytes  = $g.Length
        steam_bytes     = $s.Length
        gamedata_sha256 = $gh
        steam_sha256    = $sh
        equal           = ($gh -eq $sh)
    })
}
$allEqual = @($mixes | Where-Object { -not $_.equal }).Count -eq 0
Save-Json ([ordered]@{
        generated_at = $Timestamp
        steam_dir    = $SteamYR
        gamedata_dir = $GameData
        count        = $mixes.Count
        all_equal    = $allEqual
        mixes        = $mixes.ToArray()
    }) (Join-Path $DataDir 'steam-source.json')
Set-Source 'data/steam-source.json' 'computed: Steam vs GameData MIX SHA256'
if (-not $allEqual) {
    throw 'Steam/GameData MIX 哈希不一致（见 data/steam-source.json）'
}
Write-Host "MIX: 16/16 一致"

# --------------------------------------------------------- 6. crosscheck ----
Write-Step '6/11 lightning / red2 对照（核心 6 硬门）'
$retailTable = @(Get-IniTable $RetailDir 29)
$lightningTable = @(Get-IniTable $LightningIni 29)
$red2Table = @(Get-IniTable $Red2Dir 34)
$lightningCompare = @(Compare-IniTables $retailTable $lightningTable)
$red2Compare = @(Compare-IniTables $retailTable $red2Table)

$retailNames = @{}
foreach ($row in $retailTable) { $retailNames[$row.name.ToLowerInvariant()] = $true }
$red2Extra = @($red2Table | Where-Object { -not $retailNames.ContainsKey($_.name.ToLowerInvariant()) })

$coreRows = New-Object System.Collections.Generic.List[object]
$coreAllEqual = $true
foreach ($name in $Core6) {
    $r = $retailTable | Where-Object { $_.name -eq $name } | Select-Object -First 1
    $l = $lightningTable | Where-Object { $_.name -eq $name } | Select-Object -First 1
    if ($null -eq $r) { throw "核心 6 缺少 retail/$name" }
    if ($null -eq $l) { throw "核心 6 缺少 lightning/$name" }
    $equal = $r.sha256 -eq $l.sha256
    if (-not $equal) { $coreAllEqual = $false }
    $coreRows.Add([ordered]@{
        name            = $name
        retail_sha256   = $r.sha256
        lightning_sha256 = $l.sha256
        equal           = $equal
    })
}

$lightningEqualCount = @($lightningCompare | Where-Object { $_.equal }).Count
$red2EqualCount = @($red2Compare | Where-Object { $_.equal }).Count
$hashesPayload = [ordered]@{
    generated_at = $Timestamp
    baseline     = [ordered]@{ dir = $RetailDir; count = $retailTable.Count }
    lightning    = [ordered]@{
        dir     = $LightningIni
        count   = $lightningTable.Count
        files   = $lightningTable
        compare = $lightningCompare
    }
    red2         = [ordered]@{
        dir             = $Red2Dir
        count           = $red2Table.Count
        authoritative   = $false
        note            = 'red2 为二次修改，差异只作证据，不作基线'
        files           = $red2Table
        compare         = $red2Compare
        extra_in_red2   = $red2Extra
    }
    core6        = [ordered]@{ files = $Core6; all_equal = $coreAllEqual; rows = $coreRows.ToArray() }
    summary      = [ordered]@{
        lightning_equal = $lightningEqualCount
        lightning_total = $retailTable.Count
        red2_equal      = $red2EqualCount
        red2_total      = $retailTable.Count
        red2_extra      = $red2Extra.Count
    }
}
Save-Json $hashesPayload (Join-Path $CrossDir 'hashes.json')
Set-Source 'data/crosscheck/hashes.json' 'computed: retail vs lightning vs red2 SHA256'

$md = New-Object System.Collections.Generic.List[string]
$md.Add('# 基线差异（阶段一）')
$md.Add('')
$md.Add("生成时间：$Timestamp")
$md.Add('')
$md.Add("基线：``data/retail/``（$($retailTable.Count) 个零售 INI，来自 extract-ini + GameData）")
$md.Add('')
$md.Add('## 结论')
$md.Add('')
$md.Add("- 核心 6 硬门：$(if ($coreAllEqual) { '6/6 与 lightning 逐字节全等（PASS）' } else { '存在 DIFF（FAIL，提取结果不可信）' })")
$md.Add("- lightning 对照：$lightningEqualCount/$($retailTable.Count) 全等；非核心差异只记 WARN，不阻断")
$md.Add("- red2（$($red2Table.Count) 个，非权威）：$red2EqualCount/$($retailTable.Count) 与零售相同；差异是二次修改证据，**不得作基线**")
$md.Add('')
$md.Add('## 核心 6 硬门（retail vs lightning）')
$md.Add('')
$md.Add('| 文件 | retail SHA256 | lightning SHA256 | 结论 |')
$md.Add('| --- | --- | --- | --- |')
foreach ($row in $coreRows) {
    $verdict = if ($row.equal) { 'OK' } else { 'DIFF' }
    $md.Add(('| {0} | `{1}` | `{2}` | {3} |' -f $row.name, $row.retail_sha256, $row.lightning_sha256, $verdict))
}
$md.Add('')
$md.Add('## 其余零售文件 vs lightning（WARN）')
$md.Add('')
$md.Add('| 文件 | 结论 | 说明 |')
$md.Add('| --- | --- | --- |')
foreach ($row in $lightningCompare) {
    if ($row.equal) { continue }
    $verdict = if ($row.present) { 'DIFF' } else { 'MISSING' }
    $md.Add(('| {0} | {1} | {2} |' -f $row.name, $verdict, '非核心，仅记录'))
}
if (@($lightningCompare | Where-Object { -not $_.equal }).Count -eq 0) {
    $md.Add('| — | OK | 全部与 lightning 相同 |')
}
$md.Add('')
$md.Add('## red2（非权威，仅证据）')
$md.Add('')
$md.Add('red2 为二次修改版本，以下差异**不**作为基线，也不用于生成任何默认值。')
$md.Add('')
$md.Add('| 文件 | 结论 |')
$md.Add('| --- | --- |')
foreach ($row in $red2Compare) {
    if ($row.equal) { continue }
    $verdict = if ($row.present) { 'DIFF' } else { 'red2 缺失' }
    $md.Add(('| {0} | {1} |' -f $row.name, $verdict))
}
foreach ($row in $red2Extra) {
    $md.Add(('| {0} | 仅 red2 有 |' -f $row.name))
}
$md.Add('')
Set-Content -LiteralPath (Join-Path $CrossDir 'baseline-diff.md') -Value $md -Encoding utf8
Set-Source 'data/crosscheck/baseline-diff.md' 'computed: crosscheck report'

if (-not $coreAllEqual) {
    throw '核心 6 与 lightning 不全等，停止采集（见 data/crosscheck/baseline-diff.md）'
}
Write-Host "核心 6: 6/6 全等；lightning $lightningEqualCount/29；red2 $red2EqualCount/29（非权威）"

# ------------------------------------------------------------ 7. engine ----
Write-Step '7/11 生成 engine.json'
$gitHead = (& git -C $SrcRoot rev-parse HEAD 2>$null)
if ($LASTEXITCODE -ne 0) { throw "git rev-parse 失败：$SrcRoot" }
$gitHead = ($gitHead | Select-Object -First 1).Trim()
$gitRemotes = New-Object System.Collections.Generic.List[object]
foreach ($line in (& git -C $SrcRoot remote -v)) {
    $m = [regex]::Match($line, '^(\S+)\s+(\S+)\s+\((fetch|push)\)$')
    if ($m.Success -and $m.Groups[3].Value -eq 'fetch') {
        $gitRemotes.Add([ordered]@{ name = $m.Groups[1].Value; url = $m.Groups[2].Value })
    }
}

$cargoText = Get-Content -LiteralPath (Join-Path $SrcRoot 'Cargo.toml') -Raw
$packageBlock = [regex]::Match($cargoText, '(?ms)^\[package\]\s*\r?\n(.*?)(?=^\[)').Groups[1].Value
$cargoName = [regex]::Match($packageBlock, '(?m)^name\s*=\s*"([^"]+)"').Groups[1].Value
$cargoVersion = [regex]::Match($packageBlock, '(?m)^version\s*=\s*"([^"]+)"').Groups[1].Value
if (-not $cargoName -or -not $cargoVersion) { throw 'Cargo.toml [package] name/version 解析失败' }

$docsAll = @(Get-ChildItem -LiteralPath $docsSrc -Recurse -File)
$docsMdAll = @($docsAll | Where-Object { $_.Extension -eq '.md' })
$docsSubdirs = @(Get-ChildItem -LiteralPath $docsSrc -Directory | ForEach-Object { $_.Name } | Sort-Object)
$rulesFiles = @(Get-ChildItem -LiteralPath (Join-Path $SrcRoot 'src\rules') -Recurse -File -Filter *.rs |
    ForEach-Object { $_.FullName.Substring($SrcRoot.Length + 1).Replace('\', '/') } | Sort-Object)

$configToml = Join-Path $VeraInstall 'config.toml'
$configExample = Join-Path $VeraInstall 'config.toml.example'
$configSections = @(Get-TomlSections $configToml)
$configKeyCount = 0
foreach ($section in $configSections) { $configKeyCount += @($section['keys']).Count }
$veraIni = Join-Path $VeraInstall 'VERA.INI'
$skirmishIni = Join-Path $VeraInstall 'SkirmishSetups.ini'

$enginePayload = [ordered]@{
    generated_at = $Timestamp
    vera20k      = [ordered]@{
        src_root     = $SrcRoot
        git_head     = $gitHead
        git_remotes  = $gitRemotes.ToArray()
        cargo        = [ordered]@{ name = $cargoName; version = $cargoVersion }
        install_dir  = $VeraInstall
    }
    docs         = [ordered]@{
        source_dir          = $docsSrc
        top_level_md        = $docsTopMd
        top_level_config_yml = 1
        copied_files        = 154
        recursive_files     = $docsAll.Count
        recursive_md        = $docsMdAll.Count
        excluded_subdirs    = $docsSubdirs
        note                = '本地化子目录不复制，只记递归总数'
    }
    src_rules    = [ordered]@{
        dir        = 'src/rules'
        file_count = $rulesFiles.Count
        files      = $rulesFiles
    }
    config       = [ordered]@{
        path           = $configToml
        sha256         = (Get-Sha256 $configToml)
        key_count      = $configKeyCount
        sections       = $configSections
        example_path   = $configExample
        example_sha256 = (Get-Sha256 $configExample)
        example_bytes  = (Get-Item -LiteralPath $configExample).Length
        note           = '只记录键名与文件哈希，不记录配置值；绝对路径仅存在于本地快照'
    }
    vera_ini     = [ordered]@{
        path     = $veraIni
        sha256   = (Get-Sha256 $veraIni)
        sections = @(Get-IniSectionNames $veraIni)
    }
    skirmish_setups = [ordered]@{
        path     = $skirmishIni
        sha256   = (Get-Sha256 $skirmishIni)
        sections = @(Get-IniSectionNames $skirmishIni)
    }
    runtime_copied = $RunNames
}
Save-Json $enginePayload (Join-Path $VeraDir 'engine.json')
Set-Source 'data/vera20k/engine.json' 'computed: git/Cargo/docs/config/INI sections'
Write-Host "engine: HEAD=$gitHead cargo=$cargoName $cargoVersion config_keys=$configKeyCount"

# ------------------------------------------------------ 8. engine keys ----
Write-Step '8/11 扫描引擎键名'
& $Python (Join-Path $PSScriptRoot 'scan_engine_keys.py')
if ($LASTEXITCODE -ne 0) { throw "scan_engine_keys.py 失败，exit=$LASTEXITCODE" }
Set-Source 'data/vera20k/supported-keys-raw.json' 'scan_engine_keys.py over src/rules/**/*.rs'

# ------------------------------------------------------------ 9. ModEnc ----
Write-Step '9/11 ModEnc 页面索引（网络失败不致命）'
$pageIndexPath = Join-Path $ModencDir 'page-index.json'
if ($SkipModEnc) {
    $pageIndex = [ordered]@{ generated_at = $Timestamp; status = 'skipped'; note = '-SkipModEnc' }
    Write-Host 'skipped'
}
else {
    try {
        $categories = New-Object System.Collections.Generic.List[object]
        foreach ($category in $ModEncCategories) {
            $pages = New-Object System.Collections.Generic.List[object]
            $continueToken = $null
            $categoryOk = $true
            $categoryError = $null
            do {
                $uri = 'https://modenc.renegadeprojects.com/api.php?action=query&list=categorymembers&cmtitle=' +
                    [uri]::EscapeDataString("Category:$category") +
                    '&cmlimit=500&cmprop=ids%7Ctitle%7Ctimestamp&format=json&formatversion=2'
                if ($null -ne $continueToken) {
                    $uri += '&cmcontinue=' + [uri]::EscapeDataString($continueToken)
                }
                try {
                    $response = Invoke-RestMethod -Uri $uri -TimeoutSec 30 -Headers @{
                        'User-Agent' = 'vera20k-ini-skill/0.1 (local research)'
                    }
                }
                catch {
                    $categoryOk = $false
                    $categoryError = $_.Exception.Message
                    break
                }
                foreach ($page in $response.query.categorymembers) {
                    $pages.Add([ordered]@{
                            title     = $page.title
                            pageid    = $page.pageid
                            timestamp = $page.timestamp
                            url       = 'https://modenc.renegadeprojects.com/' +
                                [uri]::EscapeDataString($page.title.Replace(' ', '_'))
                        })
                }
                $continueToken = $null
                if ($response.PSObject.Properties.Name -contains 'continue') {
                    $continueToken = $response.continue.cmcontinue
                }
                Start-Sleep -Milliseconds 1000
            } while ($null -ne $continueToken)
            $categoryStatus = 'error'
            if ($categoryOk) { $categoryStatus = 'ok' }
            $categories.Add([ordered]@{
                    category = $category
                    status   = $categoryStatus
                    error    = $categoryError
                    count    = $pages.Count
                    pages    = $pages.ToArray()
                })
            Write-Host ("  {0}: {1}" -f $category, $pages.Count)
        }
        $pageIndex = [ordered]@{
            generated_at = $Timestamp
            status       = 'ok'
            api          = 'https://modenc.renegadeprojects.com/api.php'
            note         = '阶段一只存分类成员元数据，不抓正文；节流 1 req/s。'
            categories   = $categories.ToArray()
            summary      = [ordered]@{
                category_count         = $categories.Count
                page_count             = ($categories | ForEach-Object { $_['count'] } | Measure-Object -Sum).Sum
                categories_with_errors = @($categories | Where-Object { $_['status'] -ne 'ok' }).Count
            }
        }
    }
    catch {
        $pageIndex = [ordered]@{
            generated_at = $Timestamp
            status       = 'unavailable'
            error        = $_.Exception.Message
        }
        Write-Warning "ModEnc 索引不可用：$($pageIndex.error)"
    }
}
Save-Json $pageIndex $pageIndexPath
Set-Source 'data/modenc/page-index.json' 'ModEnc MediaWiki API categorymembers'

# ----------------------------------------------------------- 10. MANIFEST ----
Write-Step '10/11 生成 MANIFEST'
$allDataFiles = @(Get-ChildItem -LiteralPath $DataDir -Recurse -File | Where-Object {
        $_.FullName -notlike '*\.staging\*' -and
        $_.Name -ne 'MANIFEST.json' -and $_.Name -ne 'MANIFEST.md'
    })
$entries = New-Object System.Collections.Generic.List[object]
foreach ($file in ($allDataFiles | Sort-Object FullName)) {
    $rel = $file.FullName.Substring($DataDir.Length + 1).Replace('\', '/')
    $key = "data/$rel"
    $source = if ($SourceMap.ContainsKey($key)) { $SourceMap[$key] } else { 'generated' }
    $entries.Add([ordered]@{
            path   = $key
            bytes  = $file.Length
            sha256 = (Get-Sha256 $file.FullName)
            source = $source
        })
}
Save-Json ([ordered]@{
        generated_at = $Timestamp
        skill        = 'ra2-yr-vera20k-ini'
        data_dir     = 'data'
        entry_count  = $entries.Count
        note         = 'MANIFEST 自身不列入条目；data/ 已被 .gitignore 忽略，不入库。'
        entries      = $entries.ToArray()
    }) (Join-Path $DataDir 'MANIFEST.json')

$mdLines = New-Object System.Collections.Generic.List[string]
$mdLines.Add('# 数据清单（MANIFEST）')
$mdLines.Add('')
$mdLines.Add("生成时间：$Timestamp")
$mdLines.Add('')
$mdLines.Add("文件数：$($entries.Count)（不含 MANIFEST 自身）")
$mdLines.Add('')
$mdLines.Add('`data/` 已被 `.gitignore` 忽略；零售 INI、VERA20K docs 快照与 FA2 文本仅本地参考，不入库、不再分发。')
$mdLines.Add('')
$mdLines.Add('| 路径 | 字节 | SHA256 | 来源 |')
$mdLines.Add('| --- | --- | --- | --- |')
foreach ($entry in $entries) {
    $mdLines.Add(('| `{0}` | {1} | `{2}` | {3} |' -f $entry.path, $entry.bytes, $entry.sha256, $entry.source))
}
$mdLines.Add('')
Set-Content -LiteralPath (Join-Path $DataDir 'MANIFEST.md') -Value $mdLines -Encoding utf8

# ----------------------------------------------------------- 11. summary ----
Write-Step '11/11 完成'
$byArea = @{}
foreach ($entry in $entries) {
    $parts = $entry.path.Split('/')
    $area = if ($parts.Length -ge 3) { $parts[1] } else { 'root' }
    if (-not $byArea.ContainsKey($area)) { $byArea[$area] = 0 }
    $byArea[$area] += 1
}
foreach ($area in ($byArea.Keys | Sort-Object)) {
    Write-Host ("  {0,-12} {1}" -f $area, $byArea[$area])
}
Write-Host "MANIFEST: $($entries.Count) 个文件 -> data/MANIFEST.json / data/MANIFEST.md"
Write-Host ''
Write-Host 'OK collect_data 完成。验收：'
Write-Host '  python .dsh\skills\ra2-yr-vera20k-ini\scripts\verify_data.py'
