#requires -Version 5.1
<#
  create_release.ps1 -- create an annotated git tag, push it, and print the GitHub
  "new release" URL with the prepared release notes file.

  Usage:
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\create_release.ps1 -DryRun
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\create_release.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\create_release.ps1 -Tag v1.3.0 -NotesFile docs\releases\v1.3.0.md

  Exit codes:
    0  tag created and pushed (or DryRun printed)
    2  git not installed
    3  tag or push failed
    4  working tree is dirty (pass -Force to ignore)
#>
param(
    [string]$Tag = 'v1.2.0',
    [string]$Title = '',
    [string]$NotesFile = 'docs/releases/v1.2.0.md',
    [string]$RepoUrl = 'https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis',
    [string]$Branch = 'main',
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location -LiteralPath $Root

function Step([string]$Text) { Write-Host ('== ' + $Text) -ForegroundColor Cyan }
function Info([string]$Text) { Write-Host ('   ' + $Text) }

Step 'checking git'
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host '[ERROR] git is not installed or not on PATH.' -ForegroundColor Red
    Info 'winget install -e --id Git.Git   (then reopen the terminal)'
    exit 2
}
Info ((& git --version) -join ' ')

Step 'checking working tree'
$dirty = @(& git status --porcelain)
if ($dirty.Count -gt 0 -and -not $Force) {
    Write-Host '[WARN] working tree is not clean:' -ForegroundColor Yellow
    $dirty | Select-Object -First 10 | ForEach-Object { Info $_ }
    Info 'Commit or discard the changes first, or pass -Force to tag the current HEAD anyway.'
    if (-not $DryRun) { exit 4 }
}

$notesPath = Join-Path $Root $NotesFile
if (-not $Title -and (Test-Path -LiteralPath $notesPath)) {
    $firstHeading = Get-Content -LiteralPath $notesPath -Encoding UTF8 -TotalCount 8 |
        Where-Object { $_ -match '^#\s+' } | Select-Object -First 1
    if ($firstHeading) { $Title = ($firstHeading -replace '^#\s*', '').Trim() }
}
if (-not $Title) { $Title = $Tag }
Step 'release metadata'
Info ('tag        : ' + $Tag)
Info ('title      : ' + $Title)
Info ('notes file : ' + $NotesFile + '  (exists: ' + (Test-Path $notesPath) + ')')
Info ('branch     : ' + $Branch)

if ($DryRun) {
    Step 'DryRun - commands that would run'
    Info ('git tag -a ' + $Tag + ' -m "' + $Title + '"')
    Info ('git push origin ' + $Tag)
    Info ('open: ' + $RepoUrl + '/releases/new?tag=' + $Tag)
    exit 0
}

Step 'creating annotated tag'
$existing = @(& git tag -l $Tag)
if ($existing.Count -gt 0) {
    Info ('tag ' + $Tag + ' already exists - skip creation')
} else {
    & git tag -a $Tag -m $Title
    if ($LASTEXITCODE -ne 0) {
        Write-Host '[ERROR] git tag failed.' -ForegroundColor Red
        exit 3
    }
    Info ('tag ' + $Tag + ' created')
}

Step 'pushing tag'
& git push origin $Tag
if ($LASTEXITCODE -ne 0) {
    Write-Host '[WARN] push failed.' -ForegroundColor Yellow
    Info ('If the tag already exists on the remote: git push --force origin ' + $Tag)
    Info 'If network is blocked: configure the proxy (see docs/14 section 3.1).'
    exit 3
}

Step 'next step - create the release on the web'
Info ('open: ' + $RepoUrl + '/releases/new?tag=' + $Tag)
Info ('paste the content of: ' + $NotesFile)
Info 'Attach (Assets) - files found under dist:'
$distDir = Join-Path $Root 'dist'
Get-ChildItem -LiteralPath $distDir -File -Filter '*.zip' -ErrorAction SilentlyContinue |
    ForEach-Object { Info ('  ' + $_.FullName) }
$pkgDir = Get-ChildItem -LiteralPath $distDir -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like 'PHM-*' } | Select-Object -First 1
if ($pkgDir) {
    Get-ChildItem -LiteralPath $pkgDir.FullName -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Extension -in '.docx', '.md' } |
        ForEach-Object { Info ('  ' + $_.FullName) }
}
Info 'Then click "Publish release" (tick "Set as the latest release").'

Step 'done'
exit 0
