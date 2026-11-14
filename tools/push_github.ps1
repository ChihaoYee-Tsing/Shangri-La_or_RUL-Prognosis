#requires -Version 5.1
<#
  push_github.ps1 -- initialize the local git repo and push it to GitHub.

  Usage:
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -UseSystemProxy
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -Proxy http://127.0.0.1:7890
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -ClearProxy
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -Force      (overwrite remote)
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -Rebase     (integrate remote commits)
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -DryRun

  Notes:
    * "Recv failure: Connection was reset" on push usually means GitHub:443 is reset by the
      network. If a local proxy (Clash / V2Ray / etc.) is running, use -UseSystemProxy or -Proxy.
    * git does NOT read the Windows system proxy by default, so it must be configured here.

  Exit codes:
    0  success (or DryRun printed)
    2  git not installed
    3  push failed (auth / non-fast-forward / network)
    5  git user.name / user.email not configured (would misattribute your commits)
#>
param(
    [string]$RepoUrl = 'https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis.git',
    [string]$Branch  = 'main',
    [string]$Message = 'chore: initial commit - PHM (health assessment + RUL) with demo dashboard, algorithms, yudao module and docs',
    [string]$UserName  = '',
    [string]$UserEmail = '',
    [string]$Proxy = '',
    [switch]$UseSystemProxy,
    [switch]$ClearProxy,
    [switch]$Force,
    [switch]$Rebase,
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

# ---- resolve proxy (git does not use the Windows system proxy automatically) ----
$effectiveProxy = ''
if ($ClearProxy) {
    $effectiveProxy = ''
} elseif ($Proxy) {
    $effectiveProxy = $Proxy
} elseif ($UseSystemProxy) {
    $reg = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
    if ($reg -and $reg.ProxyEnable -eq 1 -and $reg.ProxyServer) {
        $srv = [string]$reg.ProxyServer
        if ($srv -match '://') { $effectiveProxy = $srv } else { $effectiveProxy = 'http://' + $srv }
        Info ('system proxy detected: ' + $effectiveProxy)
    } else {
        Write-Host '[WARN] -UseSystemProxy given but no enabled system proxy was found.' -ForegroundColor Yellow
    }
}

Step 'plan'
Info ('repo root : ' + $Root)
Info ('remote    : ' + $RepoUrl)
Info ('branch    : ' + $Branch)
Info ('commit    : ' + $Message)
Info ('proxy     : ' + $(if ($effectiveProxy) { $effectiveProxy } else { '(none)' }))

if ($DryRun) {
    Step 'DryRun - commands that would run'
    Info ('git init -b ' + $Branch)
    Info ('git config user.name ' + $UserName)
    Info ('git config user.email ' + $UserEmail)
    if ($effectiveProxy) {
        Info ('git config http.proxy ' + $effectiveProxy)
        Info ('git config https.proxy ' + $effectiveProxy)
    }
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
if (-not $name) {
    if (-not $UserName) {
        Write-Host '[ERROR] git user.name is not configured. GitHub attributes commits by author email,' -ForegroundColor Red
        Info 'so committing with the wrong identity makes your contributions invisible.'
        Info 'Set it first (use the name/email of YOUR GitHub account):'
        Info '    git config user.name  "YourGitHubUsername"'
        Info '    git config user.email "your-verified-email@example.com"'
        Info 'or pass -UserName/-UserEmail to this script.'
        exit 5
    }
    & git config user.name $UserName
    Info ('set user.name = ' + $UserName)
}
$email = (& git config user.email)
if (-not $email) {
    if (-not $UserEmail) {
        Write-Host '[ERROR] git user.email is not configured (same reason as above).' -ForegroundColor Red
        Info '    git config user.email "your-verified-email@example.com"'
        Info 'or pass -UserEmail to this script.'
        exit 5
    }
    & git config user.email $UserEmail
    Info ('set user.email = ' + $UserEmail)
}
& git config core.quotepath false | Out-Null

# 3) proxy (repo-local)
Step 'configure proxy'
if ($ClearProxy) {
    & git config --unset http.proxy 2>$null
    & git config --unset https.proxy 2>$null
    Info 'proxy cleared (repo-local)'
} elseif ($effectiveProxy) {
    & git config http.proxy $effectiveProxy
    & git config https.proxy $effectiveProxy
    Info ('http.proxy  = ' + $effectiveProxy)
    Info ('https.proxy = ' + $effectiveProxy)
} else {
    Info 'no proxy configured'
}

# 4) remote
Step 'configure remote origin'
$remotes = @(& git remote)
if ($remotes -contains 'origin') {
    & git remote set-url origin $RepoUrl
    Info 'origin updated'
} else {
    & git remote add origin $RepoUrl
    Info 'origin added'
}

# 5) stage + commit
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

# 6) push (with non-fast-forward handling)
Step 'push'
& git push -u origin $Branch
$pushOk = ($LASTEXITCODE -eq 0)

if (-not $pushOk) {
    $remoteHeads = ((& git ls-remote --heads origin $Branch 2>$null) -join '').Trim()
    if ($Force) {
        Write-Host '[force] overwriting remote branch (remote content will be discarded)...' -ForegroundColor Yellow
        & git push -u --force origin $Branch
        $pushOk = ($LASTEXITCODE -eq 0)
    } elseif ($remoteHeads -or $Rebase) {
        Step 'remote already has commits - rebase with unrelated histories'
        & git pull --rebase --allow-unrelated-histories origin $Branch
        if ($LASTEXITCODE -eq 0) {
            & git push -u origin $Branch
            $pushOk = ($LASTEXITCODE -eq 0)
        } else {
            & git rebase --abort 2>$null
            Write-Host '[WARN] rebase hit a conflict (usually README.md edited on GitHub).' -ForegroundColor Yellow
            Info 'Repository was just created, so the simplest fix is to overwrite the remote:'
            Info '    git push -u --force origin main'
            Info 'Or resolve the conflict, then:'
            Info '    git add -A; git rebase --continue; git push -u origin main'
            exit 3
        }
    }
}

if (-not $pushOk) {
    Write-Host '[WARN] push failed.' -ForegroundColor Yellow
    Info 'Connection reset / timeout (network):'
    Info '    git config http.proxy http://127.0.0.1:7890'
    Info '    git config https.proxy http://127.0.0.1:7890'
    Info '    then run: git push -u origin main'
    Info '   (replace 7890 with the port of your local proxy; -UseSystemProxy detects it)'
    Info 'Remote already has commits (e.g. README created on GitHub):'
    Info '    push again with -Force to overwrite, or -Rebase to integrate'
    Info 'Authentication failed: sign in via Git Credential Manager, or use a PAT (repo scope).'
    exit 3
}

Step 'done'
Info ('open: ' + $RepoUrl)
exit 0
