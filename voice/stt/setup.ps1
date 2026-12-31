# Installs the optional speech-to-text engine for voice playtests in its own environment (voice\stt\.venv):
# faster-whisper on the CPU, and its model in voice\stt\models. About 2 GB. No graphics card is needed.
# Settings > Read aloud voice > Speech to text > Install runs this; you can also run it yourself:
#   powershell -ExecutionPolicy Bypass -File voice\stt\setup.ps1
$ErrorActionPreference = "Continue"
$here = $PSScriptRoot
$root = Split-Path (Split-Path $here -Parent) -Parent
# Keep temp files, caches and the downloaded model inside this project.
$env:TEMP = Join-Path $root ".tmp"; $env:TMP = $env:TEMP
$env:UV_CACHE_DIR = Join-Path $root ".pipcache\uv"
$env:PIP_CACHE_DIR = Join-Path $root ".pipcache"
$env:HF_HOME = Join-Path $here "models"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
New-Item -ItemType Directory -Force $env:TEMP, $env:HF_HOME | Out-Null

$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$mark = Join-Path $venv "aos-stt-ready"
Remove-Item $mark -ErrorAction SilentlyContinue
function Fail($msg) { Write-Output "speech to text setup failed: $msg"; exit 1 }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not (Test-Path $py)) {
    if ($uv) {
        & $uv venv --python 3.11 $venv
    } else {
        $made = $false
        foreach ($v in "3.11", "3.12", "3.10") {
            & py "-$v" -c "import sys" 2>$null
            if ($LASTEXITCODE -eq 0) { & py "-$v" -m venv $venv; $made = $LASTEXITCODE -eq 0; break }
        }
        if (-not $made) { Fail "needs Python 3.10, 3.11 or 3.12 (python.org), or uv. Install one and try again." }
    }
    if (-not (Test-Path $py)) { Fail "could not make the speech to text environment." }
}
$req = Join-Path $here "requirements.txt"
if ($uv) { & $uv pip install --python $py -r $req } else { & $py -m pip install --disable-pip-version-check -r $req }
if ($LASTEXITCODE -ne 0) { Fail "faster-whisper install failed." }
# Download the model now rather than at the first playtest.
& $py (Join-Path $here "transcribe.py") --download
if ($LASTEXITCODE -ne 0) { Fail "the model did not download or load." }
Set-Content $mark (Get-Date -Format o)
Write-Output "speech to text setup finished"
