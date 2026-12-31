# Checks what AOS needs on this PC and helps install what is missing. Nothing is installed without
# asking first. Safe to run again at any time: it only offers what is still missing.
# Double-click Setup.cmd to run it, or: powershell -ExecutionPolicy Bypass -File .\setup.ps1
param(
    # Check and report only; install nothing and start nothing.
    [switch]$CheckOnly,
    # Do not offer to start AOS at the end.
    [switch]$NoStart
)
$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
Set-Location $here
$MinPython = [version]'3.10'

function Write-Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Write-Ok($text) { Write-Host "  [ok]      $text" -ForegroundColor Green }
function Write-Missing($text) { Write-Host "  [missing] $text" -ForegroundColor Yellow }
function Write-Note($text) { Write-Host "            $text" }

function Ask-YesNo($question, $default = 'y') {
    if ($CheckOnly) { return $false }
    $hint = if ($default -eq 'y') { '[Y/n]' } else { '[y/N]' }
    $a = Read-Host "  $question $hint"
    if (-not $a) { $a = $default }
    return $a -match '^(y|yes)$'
}

# Installers add to the saved PATH, not to this window's. Pick up entries added since it opened.
function Update-SessionPath {
    $have = @{}
    foreach ($p in ($env:Path -split ';')) { if ($p) { $have[$p.TrimEnd('\').ToLower()] = $true } }
    foreach ($scope in 'Machine', 'User') {
        foreach ($p in ([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
            if (-not $p) { continue }
            $p = [Environment]::ExpandEnvironmentVariables($p)
            $k = $p.TrimEnd('\').ToLower()
            if (-not $have[$k]) { $env:Path = "$env:Path;$p"; $have[$k] = $true }
        }
    }
}

function Test-Command($name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

$HasWinget = $false
function Install-WithWinget($id, $label) {
    if (-not $HasWinget) { return $false }
    Write-Host "  Running: winget install --id $id -e" -ForegroundColor DarkGray
    winget install --id $id -e
    Update-SessionPath
    return $LASTEXITCODE -eq 0
}

# Opens the official download page and waits while the user installs by hand.
function Install-ByHand($label, $url) {
    Write-Note "Opening the download page for ${label}: $url"
    Start-Process $url
    Read-Host "  Install $label, then press Enter here to check again"
    Update-SessionPath
}

# A real Python, not the Microsoft Store stub that only opens the Store. Returns a command (array) or $null.
function Find-Python {
    $candidates = @(@('py', '-3'), @('python'), @('python3'))
    foreach ($c in $candidates) {
        if (-not (Test-Command $c[0])) { continue }
        $exe = $c[0]; $rest = @($c | Select-Object -Skip 1)
        $out = & $exe @rest -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { continue }
        try { $v = [version]("$out".Trim()) } catch { continue }
        if ($v -ge $MinPython) { return [pscustomobject]@{ Cmd = $c; Version = $v } }
    }
    return $null
}

Write-Host "Agent Orchestration Station setup" -ForegroundColor White
Write-Host "This checks what AOS needs and offers to install anything missing. It asks before each install."

# Files from a downloaded ZIP are marked as coming from the internet, which can block the scripts.
Get-ChildItem -Path $here -Recurse -File -Include *.ps1, *.cmd -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue

Update-SessionPath
$HasWinget = Test-Command 'winget'
$problems = @()

# ---------------------------------------------------------------- Windows
Write-Step "Windows"
$os = [Environment]::OSVersion.Version
$winName = if ($os.Build -ge 22000) { "Windows 11" } else { "Windows $($os.Major)" }
if ($os.Major -ge 10) { Write-Ok "$winName (build $($os.Build))" }
else { Write-Missing "Windows 10 or 11 is needed; this is $os"; $problems += 'Windows 10 or 11' }
if ($HasWinget) { Write-Ok "winget (used to install the programs below)" }
else {
    Write-Missing "winget, the Windows package manager. Without it, setup opens download pages instead."
    Write-Note "Get it as 'App Installer' from the Microsoft Store: https://apps.microsoft.com/detail/9NBLGGH4NNS1"
}

# ---------------------------------------------------------------- Python
Write-Step "Python $MinPython or later (3.13 recommended)"
$python = Find-Python
while (-not $python) {
    Write-Missing "Python. AOS itself is a Python program."
    Write-Note "Download: https://www.python.org/downloads/windows/"
    Write-Note "If you install by hand, tick 'Add python.exe to PATH' on the first installer screen."
    if (-not (Ask-YesNo "Install Python 3.13 now?")) { $problems += 'Python'; break }
    if (-not (Install-WithWinget 'Python.Python.3.13' 'Python')) { Install-ByHand 'Python' 'https://www.python.org/downloads/windows/' }
    $python = Find-Python
}
if ($python) { Write-Ok "Python $($python.Version) ($($python.Cmd -join ' '))" }

# ---------------------------------------------------------------- Git
Write-Step "Git"
while (-not (Test-Command 'git')) {
    Write-Missing "Git. AOS gives each agent its own git branch and worktree."
    Write-Note "Download: https://git-scm.com/downloads/win"
    if (-not (Ask-YesNo "Install Git now?")) { $problems += 'Git'; break }
    if (-not (Install-WithWinget 'Git.Git' 'Git')) { Install-ByHand 'Git' 'https://git-scm.com/downloads/win' }
}
if (Test-Command 'git') {
    Write-Ok ((git --version) -join ' ')
    $gitName = git config --global user.name
    $gitMail = git config --global user.email
    if (-not $gitName -or -not $gitMail) {
        Write-Missing "Git has no user name or email, so AOS cannot make merge commits."
        if (-not $CheckOnly) {
            if (-not $gitName) { $n = Read-Host "  Your name for git commits (Enter to skip)"; if ($n) { git config --global user.name "$n" } }
            if (-not $gitMail) { $m = Read-Host "  Your email for git commits (Enter to skip)"; if ($m) { git config --global user.email "$m" } }
        }
        if (-not (git config --global user.name) -or -not (git config --global user.email)) {
            Write-Note 'Set them later with: git config --global user.name "Your Name"'
            Write-Note '                     git config --global user.email "you@example.com"'
        }
    }
}

# ---------------------------------------------------------------- Agent CLIs
# Command, sign-in check and sign-in command match aos/providers.py (AUTH).
$agents = @(
    [pscustomobject]@{ Key = '1'; Name = 'Claude Code'; Exe = 'claude'; Note = 'used for every role by default'
        Link = 'https://code.claude.com/docs/en/setup'; Status = @('auth', 'status'); Login = @('auth', 'login') },
    [pscustomobject]@{ Key = '2'; Name = 'Codex CLI (ChatGPT)'; Exe = 'codex'; Note = 'optional'
        Link = 'https://github.com/openai/codex'; Status = @('login', 'status'); Login = @('login') },
    [pscustomobject]@{ Key = '3'; Name = 'Antigravity'; Exe = 'agy'; Note = 'optional'
        Link = 'https://antigravity.google/download/'; Status = @('login', '--status'); Login = @('login') },
    [pscustomobject]@{ Key = '4'; Name = 'Ollama (free local models)'; Exe = 'ollama'; Note = 'optional'
        Link = 'https://ollama.com/download'; Status = $null; Login = $null }
)

function Install-Agent($a) {
    switch ($a.Exe) {
        'claude' {
            Write-Note "Runs Anthropic's official installer: irm https://claude.ai/install.ps1 | iex"
            try { Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression } catch { Write-Host "  $_" -ForegroundColor Red }
            Update-SessionPath
            # The native installer puts claude in %USERPROFILE%\.local\bin.
            $bin = Join-Path $env:USERPROFILE '.local\bin'
            if (-not (Test-Command 'claude') -and (Test-Path (Join-Path $bin 'claude.exe'))) { $env:Path = "$env:Path;$bin" }
        }
        'codex' {
            Write-Note "Runs OpenAI's official installer: irm https://chatgpt.com/codex/install.ps1 | iex"
            try { Invoke-RestMethod https://chatgpt.com/codex/install.ps1 | Invoke-Expression } catch { Write-Host "  $_" -ForegroundColor Red }
            Update-SessionPath
        }
        'ollama' { if (-not (Install-WithWinget 'Ollama.Ollama' 'Ollama')) { Install-ByHand $a.Name $a.Link } }
        default { Install-ByHand $a.Name $a.Link }
    }
}

function Test-SignedIn($a) {
    if (-not $a.Status) { return $true }
    & $a.Exe @($a.Status) *> $null
    return $LASTEXITCODE -eq 0
}

Write-Step "Coding agents (at least one, installed and signed in)"
$found = @($agents | Where-Object { Test-Command $_.Exe })
foreach ($a in $agents) {
    if (Test-Command $a.Exe) { Write-Ok "$($a.Name) ($($a.Exe))" } else { Write-Note "not found: $($a.Name), $($a.Note). $($a.Link)" }
}
if (-not $found -and -not $CheckOnly) {
    Write-Missing "No coding agent CLI is installed. AOS needs at least one to do any work."
    Write-Host "  Which would you like to install? AOS's default settings use Claude Code."
    foreach ($a in $agents) { Write-Host "    $($a.Key). $($a.Name)" }
    Write-Host "    5. None for now"
    $pick = Read-Host "  Choose 1-5 [1]"
    if (-not $pick) { $pick = '1' }
    $a = $agents | Where-Object { $_.Key -eq $pick }
    if ($a) {
        Install-Agent $a
        if (Test-Command $a.Exe) { Write-Ok "$($a.Name) installed" } else { Write-Missing "$($a.Name) is still not on PATH. Open a new window and run setup again." }
    }
    $found = @($agents | Where-Object { Test-Command $_.Exe })
}
if (-not $found) { $problems += 'a coding agent CLI' }

foreach ($a in $found) {
    if (-not $a.Status) { continue }
    if (Test-SignedIn $a) { Write-Ok "$($a.Name) is signed in"; continue }
    Write-Missing "$($a.Name) is not signed in."
    if (Ask-YesNo "Sign in to $($a.Name) now? (it opens its own sign-in)") {
        & $a.Exe @($a.Login)
        if (Test-SignedIn $a) { Write-Ok "$($a.Name) is signed in" } else { Write-Note "Still signed out. Later, run: $($a.Exe) $($a.Login -join ' ')" }
    } else { Write-Note "Later, run: $($a.Exe) $($a.Login -join ' ')" }
}
if ($found | Where-Object { $_.Exe -eq 'claude' } | Where-Object { -not (Test-SignedIn $_) }) {
    Write-Note "If 'claude auth login' is not available in your version, run 'claude' once and type /login."
}

# ---------------------------------------------------------------- AOS's own environment
Write-Step "AOS's Python environment (.venv)"
$venvPy = Join-Path $here '.venv\Scripts\python.exe'
if ($python -and -not $CheckOnly) {
    $env:TEMP = Join-Path $here '.tmp'; $env:TMP = $env:TEMP
    $env:PIP_CACHE_DIR = Join-Path $here '.pipcache'
    New-Item -ItemType Directory -Force $env:TEMP | Out-Null
    if (-not (Test-Path $venvPy)) {
        $exe = $python.Cmd[0]; $rest = @($python.Cmd | Select-Object -Skip 1)
        & $exe @rest -m venv (Join-Path $here '.venv')
    }
    if (Test-Path $venvPy) {
        & $venvPy -m pip install -q --disable-pip-version-check -r (Join-Path $here 'requirements.txt')
        if ($LASTEXITCODE -eq 0) { Write-Ok "packages installed (psutil, Pillow, yt-dlp)" }
        else { Write-Missing "pip could not install the packages. See the lines above."; $problems += 'AOS packages' }
    } else { Write-Missing "Could not make .venv"; $problems += 'AOS .venv' }
} elseif (Test-Path $venvPy) { Write-Ok ".venv exists" }
else { Write-Note "made on first start" }

# ---------------------------------------------------------------- Summary
Write-Step "Summary"
if ($problems) {
    Write-Host "  Still missing: $($problems -join ', ')." -ForegroundColor Yellow
    Write-Host "  Install them (links above), then run Setup.cmd again."
    exit 1
}
Write-Host "  Everything AOS needs is here." -ForegroundColor Green
Write-Host "  Project packs (web, Unity, Blender and so on) list their own extra programs in the dashboard,"
Write-Host "  under Settings, Requirements, once you open a repository."
if ($CheckOnly -or $NoStart) { exit 0 }
if (Ask-YesNo "Start AOS now? The dashboard opens at http://127.0.0.1:8877") {
    Start-Process -FilePath (Join-Path $here 'AOS.cmd') -WorkingDirectory $here
} else {
    Write-Host "  Start it any time by double-clicking AOS.cmd."
}
exit 0
