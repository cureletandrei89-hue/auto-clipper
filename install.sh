#!/usr/bin/env bash
# Instalare pe Linux/macOS (pentru Windows: install.ps1). Creează .venv în folderul proiectului.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || pip install -q uv
[ -x .venv/bin/python ] || uv venv -q --python 3.11 .venv
export VIRTUAL_ENV="$PWD/.venv"
uv pip install -q -r requirements.txt
uv pip install -q --no-deps clipsai==0.2.1 facenet-pytorch
NLTK_ALLOW_PROXIED_URLOPEN=1 .venv/bin/python -c \
  "import nltk; nltk.download('punkt', quiet=True); nltk.download('punkt_tab', quiet=True)"
[ -f .env ] || cp .env.example .env
.venv/bin/python -c "import magic, clipsai, yt_dlp, requests; print('OK')"
