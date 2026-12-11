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
    python -m venv (Join-Path $here ".venv")
}
# Every start, so a requirement added later (Pillow, for the look command) reaches existing installs.
& $py -m pip install -q --disable-pip-version-check -r (Join-Path $PSScriptRoot "requirements.txt")
Set-Location $here
$devArgs = @()
if ($Dev) { $devArgs = @("--dev") }
if ($Repo) { & $py -m aos @devArgs $Repo --port $Port } else { & $py -m aos @devArgs --port $Port }
