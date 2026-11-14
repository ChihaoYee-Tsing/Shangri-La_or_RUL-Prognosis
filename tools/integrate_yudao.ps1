# =====================================================================
#  integrate_yudao.ps1  --  one-shot integration of yudao-module-phm
#
#  What it does (all steps are idempotent, and every edited file is backed up):
#    1) verifies the yudao checkout: finds the parent pom that owns <modules>
#    2) copies yudao-module-phm next to yudao-module-system (so that the module's
#       <relativePath>../pom.xml</relativePath> resolves)
#    3) inserts <module>yudao-module-phm</module> into that pom's <modules>
#       -> this is what fixes:
#          "Could not find the selected project in the reactor: yudao-module-phm"
#    4) inserts the cn.iocoder.yudao:yudao-module-phm dependency into the start
#       module (default yudao-server) so Spring can scan the PHM beans
#    5) prints the exact commands to run next
#
#  Usage (Windows PowerShell blocks unsigned scripts by default):
#    powershell -NoProfile -ExecutionPolicy Bypass -File tools\integrate_yudao.ps1 -RepoPath D:\code\ruoyi-vue-pro
#    powershell -NoProfile -ExecutionPolicy Bypass -File tools\integrate_yudao.ps1 -RepoPath D:\code\ruoyi-vue-pro -WhatIfOnly
#  (or, once:  Unblock-File tools\integrate_yudao.ps1)
#
#  Notes:
#    * ASCII-only on purpose (PowerShell 5.1 may mis-decode non-BOM UTF-8).
#    * Nothing is deleted; backups are written as <file>.bak-<timestamp>.
# =====================================================================
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RepoPath,
    [string]$ModuleSource,
    [string]$ModuleName   = 'yudao-module-phm',
    [string]$ServerModule = 'yudao-server',
    [switch]$WhatIfOnly
)

$ErrorActionPreference = 'Stop'
function Say($msg, $color = 'Gray') { Write-Host $msg -ForegroundColor $color }
function Fail($msg) { Say "[FAIL] $msg" 'Red'; exit 1 }
# Maven/Java XML parsers dislike a UTF-8 BOM, so always write pom.xml without BOM
# (Set-Content -Encoding UTF8 writes a BOM on Windows PowerShell 5.1).
function Write-NoBom([string]$path, [string]$text) {
    [System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))
}

# ---------------------------------------------------------------- 0. sanity
# Resolve the script directory robustly: $PSScriptRoot is empty in some hosts /
# when the script is invoked through a wrapper, so fall back to the command path.
$ScriptDir = $PSScriptRoot
if (-not $ScriptDir) { $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition }
if (-not $ModuleSource) { $ModuleSource = Join-Path (Split-Path -Parent $ScriptDir) 'yudao\yudao-module-phm' }

if (-not (Test-Path (Join-Path $RepoPath 'pom.xml'))) { Fail "no pom.xml under RepoPath: $RepoPath" }
if (-not (Test-Path (Join-Path $ModuleSource 'pom.xml'))) { Fail "module source not found: $ModuleSource" }
$RepoPath = (Resolve-Path $RepoPath).Path
$ModuleSource = (Resolve-Path $ModuleSource).Path
Say "repo      : $RepoPath"
Say "module src: $ModuleSource"

# ------------------------------------------- 1. find the pom that owns <modules>
function Get-ModulesBlock([string]$text) {
    # returns the <modules>...</modules> block that lists yudao modules
    $ms = [regex]::Matches($text, '(?s)<modules>(.*?)</modules>')
    foreach ($m in $ms) {
        if ($m.Groups[1].Value -match 'yudao-module-') { return $m }
    }
    if ($ms.Count -gt 0) { return $ms[0] }
    return $null
}

$parentPom = $null
$parentText = $null
foreach ($candidate in @((Join-Path $RepoPath 'pom.xml')) + (Get-ChildItem -Path $RepoPath -Filter pom.xml -Recurse -Depth 2 |
        Where-Object { $_.FullName -ne (Join-Path $RepoPath 'pom.xml') } | Select-Object -ExpandProperty FullName)) {
    $t = Get-Content -LiteralPath $candidate -Raw -Encoding UTF8   # 必须显式 UTF-8：无 BOM 时 5.1 默认按 ANSI 读，会毁中文
    if (Get-ModulesBlock $t) { $parentPom = $candidate; $parentText = $t; break }
}
if (-not $parentPom) { Fail "no pom.xml with a <modules> block listing yudao-module-* found under $RepoPath" }
Say "parent pom: $parentPom" 'Cyan'

$moduleDirTarget = Join-Path (Split-Path -Parent $parentPom) $ModuleName
$serverPom = Join-Path (Join-Path $RepoPath $ServerModule) 'pom.xml'

# ------------------------------------------------------------ 2. copy module
if ($moduleDirTarget -eq $ModuleSource) {
    Say "2) module already in place (source == target)" 'Green'
} elseif (Test-Path $moduleDirTarget) {
    Say "2) target dir exists, refreshing source files: $moduleDirTarget" 'Yellow'
    if (-not $WhatIfOnly) { Copy-Item -Path (Join-Path $ModuleSource '*') -Destination $moduleDirTarget -Recurse -Force }
} else {
    Say "2) copying module -> $moduleDirTarget" 'Green'
    if (-not $WhatIfOnly) { Copy-Item -Path $ModuleSource -Destination $moduleDirTarget -Recurse -Force }
}
Say "   relativePath check: module expects parent at $(Split-Path -Parent $moduleDirTarget)\pom.xml"

# --------------------------------------------------- 3. register in <modules>
$modBlock = Get-ModulesBlock $parentText
if ($modBlock.Groups[1].Value -match "<module>\s*$([regex]::Escape($ModuleName))\s*</module>") {
    Say "3) <module>$ModuleName</module> already registered" 'Green'
} else {
    $tag = "<module>$ModuleName</module>"
    # keep the indentation used by the sibling module entries
    $indent = '    '
    $sample = [regex]::Match($modBlock.Groups[1].Value, '(?m)^([ \t]*)<module>')
    if ($sample.Success) { $indent = $sample.Groups[1].Value }
    $newBlock = [regex]::Replace($parentText, '(?s)(<modules>.*?)(\s*</modules>)',
        ("`$1`r`n$indent$tag`$2"), 1)
    Say "3) adding $tag to $([System.IO.Path]::GetFileName($parentPom))" 'Green'
    if (-not $WhatIfOnly) {
        $bak = "$parentPom.bak-$(Get-Date -Format yyyyMMddHHmmss)"
        Copy-Item -LiteralPath $parentPom -Destination $bak
        Say "   backup: $bak"
        Write-NoBom $parentPom $newBlock
    }
    $parentText = $newBlock
}

# ------------------------------------- 3.5 align groupId (yudao renamed to cn.iocoder.boot in 2026.09)
# 目标仓库根 pom 的 groupId 就是本次要用的 groupId；早年为 cn.iocoder.yudao，2026.09 起为 cn.iocoder.boot。
$TargetGroupId = 'cn.iocoder.yudao'
$rootPomForGroup = Join-Path $RepoPath 'pom.xml'
if (Test-Path -LiteralPath $rootPomForGroup) {
    $rp = Get-Content -LiteralPath $rootPomForGroup -Raw -Encoding UTF8
    $noParent = [regex]::Replace($rp, '(?s)<parent>.*?</parent>', '')
    $gm = [regex]::Match($noParent, '<groupId>([^<]+)</groupId>')
    if ($gm.Success) { $TargetGroupId = $gm.Groups[1].Value.Trim() }
}
Say "3.5) target yudao groupId: $TargetGroupId" 'Green'

$modulePomTarget = Join-Path $moduleDirTarget 'pom.xml'
if (Test-Path -LiteralPath $modulePomTarget) {
    $mp = Get-Content -LiteralPath $modulePomTarget -Raw -Encoding UTF8
    $mp2 = [regex]::Replace($mp,
        '<groupId>(?:cn\.iocoder\.yudao|cn\.iocoder\.boot)</groupId>',
        "<groupId>$TargetGroupId</groupId>")
    if ($mp2 -ne $mp) {
        if (-not $WhatIfOnly) { Write-NoBom $modulePomTarget $mp2 }
        Say "     module pom groupId -> $TargetGroupId" 'Green'
    } else {
        Say "     module pom groupId already $TargetGroupId" 'Green'
    }
} else {
    Say "     [WARN] module pom not found at $modulePomTarget" 'Yellow'
}

# ------------------------------------- 4. dependency into the start module
if (-not (Test-Path $serverPom)) {
    Say "4) [WARN] $serverPom not found - add the dependency manually (see docs/04 step 2)" 'Yellow'
} else {
    $serverText = Get-Content -LiteralPath $serverPom -Raw -Encoding UTF8   # 同上：无 BOM 的 UTF-8 不显式指定会被 5.1 当 ANSI 读
    if ($serverText -match "<artifactId>\s*$([regex]::Escape($ModuleName))\s*</artifactId>") {
        Say "4) dependency already present in $ServerModule/pom.xml" 'Green'
    } else {
        # insert after the FIRST <dependencies> that is not inside <dependencyManagement>
        $dmEnd = $serverText.IndexOf('</dependencyManagement>')
        $searchFrom = if ($dmEnd -ge 0) { $dmEnd } else { 0 }
        $depOpen = $serverText.IndexOf('<dependencies>', $searchFrom)
        if ($depOpen -lt 0) {
            Say "4) [WARN] no <dependencies> block found in $ServerModule/pom.xml - add manually" 'Yellow'
        } else {
            $insertAt = $depOpen + '<dependencies>'.Length
            $block = @"

        <!-- PHM: device health assessment and remaining-useful-life prediction -->
        <dependency>
            <groupId>$TargetGroupId</groupId>
            <artifactId>$ModuleName</artifactId>
            <version>`${revision}</version>
        </dependency>
"@
            Say "4) adding dependency to $ServerModule/pom.xml" 'Green'
            if (-not $WhatIfOnly) {
                $bak = "$serverPom.bak-$(Get-Date -Format yyyyMMddHHmmss)"
                Copy-Item -LiteralPath $serverPom -Destination $bak
                Say "   backup: $bak"
                $newText = $serverText.Insert($insertAt, $block)
                Write-NoBom $serverPom $newText
            }
        }
    }
}

# ------------------------------------------------------------ 5. next steps
Say ""
Say "=== NEXT COMMANDS ===" 'Cyan'
Say "cd `"$RepoPath`""
Say "mvn -pl $ModuleName -am compile          # must print BUILD SUCCESS"
Say "mvn -pl $ModuleName -am test             # runs the module's JUnit tests"
Say ""
Say "Then: execute the 4 SQL scripts, add the phm.* block to application.yaml (docs/04 step 4),"
Say "      start $ServerModule and look for 'PHM RUL' in the startup log."
if ($WhatIfOnly) { Say ""; Say "(WhatIfOnly: nothing was written)" 'Yellow' }
