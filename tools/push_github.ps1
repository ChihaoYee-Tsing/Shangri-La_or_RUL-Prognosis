#requires -Version 5.1
<#
  push_github.ps1 -- initialize the local git repo and push it to GitHub.

  Usage:
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -DryRun
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -RepoUrl <url> -Branch main

  Exit codes:
    0  success (or DryRun printed)
    2  git not installed
    3  push failed (auth / non-fast-forward)
#>
param(
    [string]$RepoUrl = 'https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis.git',
    [string]$Branch  = 'main',
    [string]$Message = 'chore: initial commit - PHM (health assessment + RUL) with demo dashboard, algorithms, yudao module and docs',
    [string]$UserName  = 'ChihaoYee-Tsing',
    [string]$UserEmail = 'ChihaoYee-Tsing@users.noreply.github.com',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location -LiteralPath $Root

function Step([string]$Text) { Write-Host ('== ' + $Text) -ForegroundColor Cyan }
function Info([string]$Text) { Write-Host ('   ' + $Text) }

Step 'checking git'
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
if (-not $gitCmd) {
    Write-Host '[ERROR] git is not installed or not on PATH.' -ForegroundColor Red
    Info 'Install it, then reopen the terminal:'
    Info '    winget install -e --id Git.Git'
    Info 'Then run the wrapper cmd in the repo root again.'
    exit 2
}
Info ((& git --version) -join ' ')

Step 'plan'
Info ('repo root : ' + $Root)
Info ('remote    : ' + $RepoUrl)
Info ('branch    : ' + $Branch)
Info ('commit    : ' + $Message)

if ($DryRun) {
    Step 'DryRun - commands that would run'
    Info ('git init -b ' + $Branch)
    Info ('git config user.name ' + $UserName)
    Info ('git config user.email ' + $UserEmail)
    Info ('git remote add origin ' + $RepoUrl)
    Info 'git add -A'
    Info ('git commit -m "' + $Message + '"')
    Info ('git push -u origin ' + $Branch)
    exit 0
}

# 1) init
if (-not (Test-Path -LiteralPath (Join-Path $Root '.git'))) {
    Step 'git init'
    & git init -b $Branch 2>$null
    if ($LASTEXITCODE -ne 0) {
        & git init | Out-Null
        & git checkout -b $Branch | Out-Null
    }
    Info 'initialized'
} else {
    Step 'git repo already exists'
    $cur = (& git rev-parse --abbrev-ref HEAD 2>$null)
    Info ('current branch: ' + $cur)
}

# 2) repo-local identity (do not touch global config)
Step 'ensure user identity (repo-local)'
$name = (& git config user.name)
if (-not $name) { & git config user.name $UserName; Info ('set user.name = ' + $UserName) }
$email = (& git config user.email)
if (-not $email) { & git config user.email $UserEmail; Info ('set user.email = ' + $UserEmail) }
& git config core.quotepath false | Out-Null

# 3) remote
Step 'configure remote origin'
$remotes = @(& git remote)
if ($remotes -contains 'origin') {
    & git remote set-url origin $RepoUrl
    Info 'origin updated'
} else {
    & git remote add origin $RepoUrl
    Info 'origin added'
}

# 4) stage + commit
Step 'stage files'
& git add -A
$pending = (& git status --porcelain)
if (-not $pending) {
    Info 'nothing to commit'
} else {
    Step 'commit'
    & git commit -m $Message
    if ($LASTEXITCODE -ne 0) {
        Write-Host '[ERROR] commit failed. Check git output above.' -ForegroundColor Red
        exit 3
    }
}

# 5) push
Step 'push'
& git push -u origin $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host '[WARN] push failed.' -ForegroundColor Yellow
    Info 'If the remote already contains commits (e.g. a README created on GitHub), run:'
    Info ('    git pull --rebase origin ' + $Branch)
    Info ('    git push -u origin ' + $Branch)
    Info 'If authentication failed: sign in via the Git Credential Manager popup,'
    Info 'or use a Personal Access Token (repo scope) as the password.'
    exit 3
}

Step 'done'
Info ('open: ' + $RepoUrl)
exit 0
