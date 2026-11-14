<#
  Build the PHM Java module inside a real yudao checkout.

  Why a checkout is required: yudao-module-phm declares parent
  cn.iocoder.yudao:yudao with a revision property, which only exists inside the
  yudao repository. Compiling the module alone fails with:
      Invalid Version Range Request: cn.iocoder.yudao:yudao:pom:...

  Source resolution order (first match wins):
    1. -RepoPath <dir>              an existing checkout (dir with pom.xml + yudao-server)
    2. -ZipPath <file.zip>          a zip downloaded in a browser
    3. <PHM>\yudao-src\yudao.zip    the same, at the conventional location
    4. -Download / no source        try HTTPS download (Gitee, then GitHub)

  Usage
  -----
    ... -File tools\build_yudao.ps1 -RepoPath D:\code\ruoyi-vue-pro
    ... -File tools\build_yudao.ps1 -ZipPath D:\downloads\ruoyi-vue-pro.zip
    ... -File tools\build_yudao.ps1 -Download
    ... -File tools\build_yudao.ps1 -WhatIfOnly

  ASCII-only on purpose (PowerShell 5.1 reads .ps1 without BOM as ANSI).
#>
[CmdletBinding()]
param(
    [string]$RepoPath = '',
    [string]$ZipPath = '',
    [switch]$Download,
    [string]$WorkDir = '',
    [switch]$WhatIfOnly,
    [int]$TimeoutMinutes = 30,
    [string]$JavaVersion = ''
)

$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Definition
$Root = Split-Path -Parent $Here
$LogDir = Join-Path $Root 'artifacts'
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }
$Log = Join-Path $LogDir 'java-build.log'
if (-not $WorkDir) { $WorkDir = Join-Path $Root 'yudao-src' }

$UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
$GITEE_REPO = 'https://gitee.com/zhijiantianya/ruoyi-vue-pro'
$URLS = @(
    'https://github.com/zhijiantianya/ruoyi-vue-pro/archive/refs/heads/master-jdk17.zip',
    'https://github.com/zhijiantianya/ruoyi-vue-pro/archive/refs/heads/master.zip',
    ($GITEE_REPO + '/repository/archive/refs/heads/master-jdk17.zip'),
    ($GITEE_REPO + '/repository/archive/refs/heads/master.zip')
)

function Say($m) { Write-Host $m }
function Fail($m) { Write-Host ''; Write-Host "[FAIL] $m" -ForegroundColor Red; exit 1 }

Say '=============================================================='
Say ' PHM Java module build (inside a yudao checkout)'
Say '=============================================================='

# ---- 0. TLS: Windows PowerShell may default to TLS 1.0, which modern sites reject ----
try {
    [Net.ServicePointManager]::SecurityProtocol = `
        [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
} catch {
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
}
Say ("  TLS: " + [Net.ServicePointManager]::SecurityProtocol)

# ---- 1. toolchain ----
$javac = Get-Command javac -ErrorAction SilentlyContinue
$mvn = Get-Command mvn -ErrorAction SilentlyContinue
if (-not $javac -or -not $mvn) { Fail 'JDK / Maven not found on PATH. Install JDK 17 + Maven 3.8+ first.' }
Say ("  JDK   : " + (& javac -version 2>&1))
Say ("  Maven : " + ((& mvn -v 2>&1) | Select-Object -First 1))
Say ("  JAVA_HOME: " + $env:JAVA_HOME)
$m2 = Join-Path $env:USERPROFILE '.m2\repository'
$m2Dirs = 0
if (Test-Path $m2) { $m2Dirs = (Get-ChildItem $m2 -Directory -ErrorAction SilentlyContinue).Count }
Say ("  Local Maven repo: " + $m2 + "  (" + $m2Dirs + " groupId dirs)")
if ($m2Dirs -eq 0) {
    Say '  [note] Local maven repo is empty: the first build downloads a lot of jars.'
    Say '         If it is slow, uncomment the aliyun mirror in ~/.m2/settings.xml.'
}

function Test-YudaoRoot($p) {
    if (-not $p) { return $false }
    return (Test-Path (Join-Path $p 'pom.xml')) -and (Test-Path (Join-Path $p 'yudao-server'))
}

function Find-ExtractedRoot($dir) {
    $direct = Get-ChildItem $dir -Directory -ErrorAction SilentlyContinue |
              Where-Object { Test-Path (Join-Path $_.FullName 'pom.xml') } |
              Sort-Object Name -Descending | Select-Object -First 1
    if ($direct) { return $direct.FullName }
    return $null
}

function Test-ZipPackage([string]$path) {
    $r = @{ Ok = $false; Reason = ''; SizeMb = 0; Head = '' }
    if (-not (Test-Path -LiteralPath $path)) { $r.Reason = 'file not found'; return $r }
    $fi = Get-Item -LiteralPath $path
    $r.SizeMb = [math]::Round($fi.Length / 1MB, 2)
    if ($fi.Length -lt 4096) { $r.Reason = "too small ($($fi.Length) bytes)"; return $r }
    try { $b = Get-Content -LiteralPath $path -Encoding Byte -TotalCount 8 } catch {
        $r.Reason = 'cannot read file'; return $r
    }
    $hex = (($b | ForEach-Object { $_.ToString('X2') }) -join ' ')
    $r.Head = $hex
    if ($b[0] -eq 0x3C) {                       # '<' : HTML page
        $r.Reason = 'this is an HTML page, not a zip (login / anti-bot / error page)'
        return $r
    }
    if (-not ($b[0] -eq 0x50 -and $b[1] -eq 0x4B)) {
        $r.Reason = "not a zip (first bytes: $hex)"
        return $r
    }
    if ($r.SizeMb -lt 2) {
        $r.Reason = "suspiciously small for the yudao repo ($($r.SizeMb) MB): probably truncated"
        return $r
    }
    $r.Ok = $true
    return $r
}

function Expand-YudaoZip($zip, $dest) {
    $chk = Test-ZipPackage $zip
    if (-not $chk.Ok) {
        Fail ("Local zip is not usable: " + $zip + "`n" +
              "  size: " + $chk.SizeMb + " MB, reason: " + $chk.Reason + "`n" +
              "  Save a real source zip (BROWSER download) at:`n" +
              "    " + (Join-Path $WorkDir 'yudao.zip') + "`n" +
              "  Try: " + $URLS[0] + "`n" +
              "  Valid zip = tens of MB and starts with 'PK' (not '<!DOCTYPE').")
    }
    Say ('  extracting: ' + $zip + '  (' + $chk.SizeMb + ' MB)')
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $ok = $false
    # IMPORTANT: use .NET first. Windows PowerShell 5.1 Expand-Archive round-trips
    # file CONTENT through the ANSI code page and corrupts non-ASCII text. Real case:
    # yudao root pom.xml became non-parseable ("TEXT must be immediately followed by
    # END_TAG"), 7835 -> 8074 bytes, Chinese <description> line destroyed.
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $dest)
        $ok = $true
    } catch {
        Say ('  [warn] .NET extraction failed: ' + ($_.Exception.Message -split "`n")[0])
    }
    if (-not $ok) {
        try {
            Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force -ErrorAction Stop
            Say '  [warn] fell back to Expand-Archive: non-ASCII content may be corrupted on PS 5.1'
            $ok = $true
        } catch {
            Fail ("Extraction failed: " + ($_.Exception.Message -split "`n")[0] + "`n" +
                  "  The file is probably truncated. Re-download it in a browser.")
        }
    }
    # post-check: the root pom must parse, otherwise the extraction corrupted it
    $candCheck = Find-ExtractedRoot $dest
    if ($candCheck) {
        try {
            $null = [xml](Get-Content -LiteralPath (Join-Path $candCheck 'pom.xml') -Raw -Encoding UTF8)
            Say '  pom.xml XML check: OK'
        } catch {
            Fail ("Extracted pom.xml is NOT valid XML -> the extraction corrupted it.`n" +
                  "  Delete '" + $dest + "' and run again." + "`n" +
                  "  Detail: " + ($_.Exception.Message -split "`n")[0])
        }
    }
    $cand = Find-ExtractedRoot $dest
    if (-not $cand) { Fail ('No directory with pom.xml found under ' + $dest) }
    return $cand
}

# ---- 2. resolve yudao source: dir -> zip -> conventional zip -> download ----
$zipCandidates = @()
if ($ZipPath) { $zipCandidates += $ZipPath }
$zipCandidates += (Join-Path $WorkDir 'yudao.zip')
$existingZip = $zipCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($existingZip) {
    $chk = Test-ZipPackage $existingZip
    if (-not $chk.Ok) {
        Say ('  [warn] local zip is NOT usable: ' + $existingZip)
        Say ('         size=' + $chk.SizeMb + ' MB, reason: ' + $chk.Reason)
        Say '         (Gitee archive links return an HTML page to non-browser clients.)'
        Say '         Will try to download the source automatically...'
        $existingZip = $null
        $Download = $true
    }
}

if ($RepoPath -and (Test-YudaoRoot $RepoPath)) {
    Say ('  yudao repo: ' + $RepoPath)
}
elseif ($existingZip) {
    $sizeMb = [math]::Round((Get-Item $existingZip).Length / 1MB, 1)
    Say ('  using local zip: ' + $existingZip + '  (' + $sizeMb + ' MB)')
    if ($WhatIfOnly) { Say '  [WhatIfOnly] would extract and stop here.'; exit 0 }
    $extractTo = Join-Path $WorkDir 'unpacked'
    if (Test-Path $extractTo) { Remove-Item -Recurse -Force $extractTo -ErrorAction SilentlyContinue }
    $RepoPath = Expand-YudaoZip $existingZip $extractTo
    Say ('  yudao repo: ' + $RepoPath)
}
elseif ($Download -or (-not $RepoPath -and -not $ZipPath)) {
    Say ('  no local source; will try HTTPS download into: ' + $WorkDir)
    if ($WhatIfOnly) { Say '  [WhatIfOnly] would download from Gitee/GitHub and stop here.'; exit 0 }
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $urls = $URLS
    $zip = Join-Path $WorkDir 'yudao.zip'
    $got = $false
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    foreach ($u in $urls) {
        if ($got) { break }
        Say ('  downloading: ' + $u)
        if ($curl) {
            & curl.exe -L --fail --max-time 900 --retry 2 -A $UA -e $GITEE_REPO -o $zip $u 2>&1 | Out-Null
            if (Test-Path $zip) {
                $dchk = Test-ZipPackage $zip
                if ($dchk.Ok) { $got = $true; Say ('    ok: ' + $dchk.SizeMb + ' MB'); break }
                Say ('    [warn] downloaded file rejected: ' + $dchk.Reason)
            } else { Say '    [warn] curl failed for this url' }
        }
        try {
            $ProgressPreference = 'SilentlyContinue'
            Invoke-WebRequest -Uri $u -OutFile $zip -TimeoutSec 900 -UseBasicParsing `
                -UserAgent $UA -Headers @{ Referer = $GITEE_REPO }
            $ichk = Test-ZipPackage $zip
            if ($ichk.Ok) { $got = $true; Say ('    ok: ' + $ichk.SizeMb + ' MB'); break }
            Say ('    [warn] downloaded file rejected: ' + $ichk.Reason)
        } catch {
            Say ('    [warn] Invoke-WebRequest failed: ' + ($_.Exception.Message -split "`n")[0])
        }
    }
    if (-not $got) {
        Fail ('Cannot download yudao automatically (network/TLS). ' +
              'FALLBACK: open this url in a browser and save the zip to ' +
              (Join-Path $WorkDir 'yudao.zip') + ' then run again. URL: ' + $URLS[0] + "`n" +
              '  Sanity check: the zip must be tens of MB and start with PK, not <!DOCTYPE.')
    }
    $RepoPath = Expand-YudaoZip $zip (Join-Path $WorkDir 'unpacked')
    Say ('  yudao repo: ' + $RepoPath)
}
else {
    Fail ('No usable yudao source. Options: -RepoPath <dir> | -ZipPath <zip> | -Download. ' +
          'Conventional zip location: ' + (Join-Path $WorkDir 'yudao.zip'))
}

function Find-JdkMajor([int]$major) {
    $roots = @(
        'C:\Program Files\Eclipse Adoptium',
        'C:\Program Files\Java',
        'C:\Program Files\Microsoft',
        'C:\Program Files\Amazon Corretto',
        'C:\Program Files\BellSoft',
        'C:\Program Files\Zulu',
        (Join-Path $env:LOCALAPPDATA 'Programs\Java')
    )
    foreach ($r in $roots) {
        if (-not (Test-Path $r)) { continue }
        $hit = Get-ChildItem $r -Directory -ErrorAction SilentlyContinue |
               Where-Object {
                   $_.Name -match ('(^|[^0-9])' + $major + '([^0-9]|$)') -and
                   (Test-Path (Join-Path $_.FullName 'bin\javac.exe'))
               } | Sort-Object Name -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    return $null
}

# ---- 2.5 JDK version vs pom target ----
$pomJava = ''
$pomPath = Join-Path $RepoPath 'pom.xml'
if (Test-Path -LiteralPath $pomPath) {
    $m = Select-String -LiteralPath $pomPath -Pattern '<java.version>([^<]+)</java.version>' |
         Select-Object -First 1
    if ($m) { $pomJava = $m.Matches[0].Groups[1].Value }
}
$javacRaw = ('' + (& javac -version 2>&1))
$javacMajor = ($javacRaw -replace '[^0-9.]', '') -split '\.' | Select-Object -First 1
Say ''
Say ('  pom java.version = ' + $(if ($pomJava) { $pomJava } else { '(not set)' }) +
     '   local javac = ' + $javacMajor)
$wantJava = if ($JavaVersion) { $JavaVersion } else { $pomJava }
if ($wantJava -and $javacMajor -and ([int]$javacMajor -ne [int]$wantJava)) {
    $jdkHome = Find-JdkMajor ([int]$wantJava)
    if ($jdkHome) {
        $env:JAVA_HOME = $jdkHome
        $env:Path = (Join-Path $jdkHome 'bin') + ';' + $env:Path
        Say ('  [auto] JAVA_HOME -> ' + $jdkHome + '   (project needs Java ' + $wantJava + ')')
        $javacRaw = ('' + (& javac -version 2>&1))
        $javacMajor = ($javacRaw -replace '[^0-9.]', '') -split '\.' | Select-Object -First 1
        Say ('  now javac = ' + $javacMajor)
    } else {
        Say ('  [WARN] project needs Java ' + $wantJava + ' but no matching JDK was found.')
        Say ('         Install it, then re-run:  winget install -e --id EclipseAdoptium.Temurin.' + $wantJava + '.JDK')
        Say ('         Existing JAVA_HOME: ' + $env:JAVA_HOME)
    }
} elseif ($JavaVersion) {
    Say ('  [force] add -Djava.version=' + $JavaVersion + ' to the maven command')
}

# ---- 3. integrate ----
Say ''
Say '--- step 1/2: integrate yudao-module-phm ---'
$integrate = Join-Path $Here 'integrate_yudao.ps1'
if (-not (Test-Path $integrate)) { Fail ('missing ' + $integrate) }
& $integrate -RepoPath $RepoPath
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { Fail 'integrate_yudao.ps1 failed' }
# 集成会改写根 pom 与 yudao-server/pom.xml：必须确认它们仍是合法 XML
# （编码错误会把中文 description 毁掉，Maven 报 Non-parseable POM）
foreach ($pc in @((Join-Path $RepoPath 'pom.xml'), (Join-Path $RepoPath 'yudao-server\pom.xml'))) {
    if (-not (Test-Path -LiteralPath $pc)) { continue }
    $bad = $null
    try { $null = [xml](Get-Content -LiteralPath $pc -Raw -Encoding UTF8) }
    catch { $bad = $_.Exception.Message }
    if ($bad) {
        $dir = Split-Path $pc; $leaf = Split-Path $pc -Leaf
        $bak = Get-ChildItem $dir -Filter ($leaf + '.bak-*') -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($bak) { Copy-Item -LiteralPath $bak.FullName -Destination $pc -Force;
                    Say ('  [restore] ' + $leaf + ' restored from ' + $bak.Name) }
        Fail ('POM was corrupted during integration: ' + $pc + "`n" +
              '  (non-ASCII text lost; normally caused by reading UTF-8 without BOM as ANSI)' + "`n" +
              '  Detail: ' + ($bad -split "`n")[0])
    }
}
Say '  post-integration POM check: OK'
if ($WhatIfOnly) { Say ''; Say '[WhatIfOnly] stop before mvn.'; exit 0 }

# ---- 4. compile ----
Say ''
Say '--- step 2/2: mvn compile ---'
$mvnArgs = @('-pl', 'yudao-module-phm', '-am', 'compile', '-B')
if ($JavaVersion) {
    $mvnArgs += @("-Djava.version=$JavaVersion", "-Dmaven.compiler.source=$JavaVersion", '-Dmaven.compiler.target=' + $JavaVersion)
}
Say ('  mvn ' + ($mvnArgs -join ' '))
Push-Location $RepoPath
try {
    $started = Get-Date
    & mvn @mvnArgs 2>&1 | Tee-Object -FilePath $Log
    $code = $LASTEXITCODE
    $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
} finally { Pop-Location }
Say ''
Say ('  exit code: ' + $code + '   elapsed: ' + $elapsed + ' s   log: ' + $Log)

# ---- 5. triage ----
if ($code -eq 0) {
    Say ''
    Say '=============================================================='
    Say ' BUILD SUCCESS'
    Say '=============================================================='
    Say ' Next: run the 5 SQL scripts, add the phm.* block to application.yaml,'
    Say ' start yudao-server and look for "PHM RUL" in the startup log.'
    exit 0
}

Say ''
Say '--- triage (first matching pattern) ---'
$text = ''
if (Test-Path $Log) { $text = Get-Content $Log -Raw }
$rules = @(
    @{ p = 'Non-parseable POM'; h = 'The extracted pom.xml is corrupted (PS 5.1 Expand-Archive mangles non-ASCII). Delete yudao-src\\unpacked and re-run; the fixed script extracts with .NET.' },
    @{ p = 'Invalid Version Range Request: cn.iocoder.yudao:yudao'; h = 'Parent pom not found: our module must sit INSIDE the yudao repo. Re-run with -RepoPath pointing at the repo root.' },
    @{ p = 'Non-resolvable parent POM';                            h = 'Same cause: wrong folder, or the integration step was skipped.' },
    @{ p = 'Could not resolve dependencies';                       h = 'Network/mirror problem. Run once at repo root: mvn -U clean install -DskipTests, then retry.' },
    @{ p = 'cannot find symbol.*builder\(\)';                      h = 'MapStruct/Lombok annotation processing did not run. Check maven-compiler-plugin annotationProcessorPaths.' },
    @{ p = 'package com.alibaba.excel';                            h = 'EasyExcel vs FastExcel mismatch: newer yudao uses cn.idev.excel. Align imports or yudao version.' },
    @{ p = 'package cn.iocoder.yudao.framework.* does not exist';  h = 'Framework API mismatch: yudao version differs. Check the branch (master-jdk17).' },
    @{ p = 'duplicate class';                                      h = 'Module added twice: check the parent pom for a duplicate module entry.' },
    @{ p = 'release version 17 not supported';                     h = 'Wrong JDK: set JAVA_HOME to JDK 17.' }
)
$matched = $false
foreach ($r in $rules) {
    if ($text -match $r.p) { Say ('  >>> ' + $r.h); $matched = $true; break }
}
if (-not $matched) { Say '  >>> No known pattern matched. Send the log file to the Lead for analysis.' }
Say ''
Say ('  Full log: ' + $Log)
if ($text) {
    ($text -split "`r?`n") | Where-Object { $_ -match '\[ERROR\]' } | Select-Object -First 12 |
        ForEach-Object { Say ('    ' + $_) }
}
exit 1
