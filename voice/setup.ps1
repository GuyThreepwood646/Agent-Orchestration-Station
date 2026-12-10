# Installs the optional cloned-voice engine for Read aloud in its own environment (voice\.venv), so
# the large speech model and PyTorch stay apart from AOS's own small requirements. About 8 GB:
# PyTorch with CUDA (4.3 GB), the Chatterbox model (3 GB) and its packages.
# Settings > Read aloud voice > Install runs this; you can also run it yourself:
#   powershell -ExecutionPolicy Bypass -File voice\setup.ps1
$ErrorActionPreference = "Continue"
$here = $PSScriptRoot
$root = Split-Path $here -Parent
# Keep temp files, caches and the downloaded model inside this project.
$env:TEMP = Join-Path $root ".tmp"; $env:TMP = $env:TEMP
$env:UV_CACHE_DIR = Join-Path $root ".pipcache\uv"
$env:PIP_CACHE_DIR = Join-Path $root ".pipcache"
$env:HF_HOME = Join-Path $here "models"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
New-Item -ItemType Directory -Force $env:TEMP, $env:HF_HOME | Out-Null

$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$mark = Join-Path $venv "aos-voice-ready"
Remove-Item $mark -ErrorAction SilentlyContinue
function Fail($msg) { Write-Output "voice setup failed: $msg"; exit 1 }

# uv is quickest; without it, plain venv and pip with Python 3.10 to 3.12 (the speech package
# does not support newer ones yet).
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
    if (-not (Test-Path $py)) { Fail "could not make the voice environment." }
}
function Install([string[]]$pkgs) {
    if ($uv) { & $uv pip install --python $py @pkgs } else { & $py -m pip install --disable-pip-version-check @pkgs }
    return $LASTEXITCODE -eq 0
}
# PyTorch with CUDA first, so the speech package does not pull in a CPU-only build. Without an
# NVIDIA GPU it still works, on the CPU, but slowly.
if (-not (Install @("torch==2.6.0", "torchaudio==2.6.0", "--index-url", "https://download.pytorch.org/whl/cu124"))) { Fail "PyTorch install failed." }
# Its watermark library (resemble-perth) still imports pkg_resources, which setuptools 81 removed.
if (-not (Install @("chatterbox-tts", "setuptools<81"))) { Fail "chatterbox-tts install failed." }
# Download the model now rather than on the first question.
& $py -c "from chatterbox.tts import ChatterboxTTS; import torch; ChatterboxTTS.from_pretrained(device='cuda' if torch.cuda.is_available() else 'cpu'); print('voice model ready, GPU =', torch.cuda.is_available())"
if ($LASTEXITCODE -ne 0) { Fail "the model did not download or load." }
Set-Content $mark (Get-Date -Format o)
Write-Output "voice setup finished"
