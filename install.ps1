# Instalare pe Windows (PowerShell), din folderul proiectului:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1          # CPU
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Cuda    # placă video NVIDIA
param([switch]$Cuda)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

Step "Python 3.11"
& py -3.11 --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "Python 3.11 lipsește. Instalează-l cu:  winget install Python.Python.3.11" -ForegroundColor Red
    exit 1
}

Step "Mediu virtual .venv"
if (-not (Test-Path ".venv\Scripts\python.exe")) { & py -3.11 -m venv .venv }
$py = ".venv\Scripts\python.exe"
$pip = ".venv\Scripts\pip.exe"
& $py -m pip install --upgrade pip --quiet

if ($Cuda) {
    Step "PyTorch cu CUDA 12.4"
    & $pip install torch==2.5.1 torchaudio==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu124
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

Step "Dependențe (torch, WhisperX, Pyannote, yt-dlp, python-magic-bin...)"
& $pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit 1 }

Step "ClipsAI (fără dependențe, ca să păstreze versiunile fixate)"
& $pip install --no-deps clipsai==0.2.1 facenet-pytorch
if ($LASTEXITCODE -ne 0) { exit 1 }

Step "Date NLTK"
& $py -c "import nltk; nltk.download('punkt', quiet=True); nltk.download('punkt_tab', quiet=True)"

Step "ffmpeg"
$ff = & $py -c "import shutil; print(shutil.which('ffmpeg') or '')"
if (-not $ff) {
    Write-Host "ffmpeg nu e în PATH. Instalează-l:  winget install Gyan.FFmpeg  apoi redeschide terminalul." -ForegroundColor Yellow
} else {
    Write-Host "ffmpeg: $ff"
}

if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }

Step "Verificare"
& $py -c "import magic, clipsai, yt_dlp, requests; print('OK')"
& ffmpeg -version | Select-Object -First 1
Write-Host "`nGata. Completează .env, apoi:  .venv\Scripts\python.exe pipeline.py --url `"LINK`" --dry-run" -ForegroundColor Green
