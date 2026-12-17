param(
    # Optional. You can also open repositories from the dashboard; open ones are remembered.
    [string]$Repo = "",
    [int]$Port = 8877,
    # Restart AOS when its code changes (aos/supervisor.py); running agent sessions carry on.
    [switch]$Dev
)
$here = $PSScriptRoot
# Started from a shortcut, this inherits Explorer's environment, which can predate PATH entries added
# since (agent CLIs such as claude and agy). Add the saved machine and user entries that are missing.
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
# Keep temp files and caches inside this folder.
$env:TEMP = Join-Path $here ".tmp"; $env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $here ".pipcache"
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$py = Join-Path $here ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    # A real Python 3.10 or later: the py launcher first, then python. The Microsoft Store's python
    # stub prints nothing and fails, so it is skipped.
    $base = $null
    foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        $v = & $c[0] @rest -c "import sys; print(int(sys.version_info >= (3, 10)))" 2>$null
        if ($LASTEXITCODE -eq 0 -and "$v".Trim() -eq '1') { $base = $c; break }
    }
    if (-not $base) {
        Write-Host "AOS needs Python 3.10 or later, and none was found on PATH." -ForegroundColor Yellow
        Write-Host "Double-click Setup.cmd to install it, or get it from https://www.python.org/downloads/windows/"
        exit 1
    }
    $rest = @($base | Select-Object -Skip 1)
    & $base[0] @rest -m venv (Join-Path $here ".venv")
    if (-not (Test-Path $py)) { Write-Host "Could not make .venv with $($base -join ' ')." -ForegroundColor Red; exit 1 }
}
# Every start, so a requirement added later (Pillow, for the look command) reaches existing installs.
& $py -m pip install -q --disable-pip-version-check -r (Join-Path $PSScriptRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { Write-Host "pip could not install AOS's packages; see above. Trying to start anyway." -ForegroundColor Yellow }
Set-Location $here
$devArgs = @()
if ($Dev) { $devArgs = @("--dev") }
if ($Repo) { & $py -m aos @devArgs $Repo --port $Port } else { & $py -m aos @devArgs --port $Port }
