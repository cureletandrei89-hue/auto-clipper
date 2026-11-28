#!/usr/bin/env bash
# Instalează uneltele de clipping într-un mediu Python separat.
#   ./install.sh [FOLDER_MEDIU]     (implicit: ./clipenv)
# Necesită: ffmpeg, libmagic, acces la internet. uv se instalează automat dacă lipsește.
set -euo pipefail

ENV_DIR="${1:-clipenv}"

command -v uv >/dev/null || pip install -q uv
[ -x "$ENV_DIR/bin/python" ] || uv venv -q --python 3.11 "$ENV_DIR"
export VIRTUAL_ENV="$(cd "$ENV_DIR" && pwd)"

# Versiuni fixate: ClipsAI nu mai e întreținut (ultimul commit: ianuarie 2024)
# și nu merge cu versiunile noi de transformers, mediapipe sau numpy.
uv pip install -q \
  "torch==2.5.1" "torchaudio==2.5.1" "torchvision==0.20.1" \
  "whisperx==3.3.1" "pyannote.audio==3.3.2" "mediapipe==0.10.21" "numpy<2" \
  "transformers==4.46.3" "sentence-transformers==3.3.1" \
  "huggingface_hub<0.26" "tokenizers<0.21" \
  av matplotlib nltk opencv-python pandas psutil pynvml python-magic \
  scenedetect scikit-learn scipy "yt-dlp[default]" deno
uv pip install -q --no-deps facenet-pytorch \
  "clipsai @ git+https://github.com/ClipsAI/clipsai.git@8e73c8adc112c745b84ec240f11a91457bfd3141"

NLTK_ALLOW_PROXIED_URLOPEN=1 "$ENV_DIR/bin/python" -c \
  "import nltk; nltk.download('punkt', quiet=True); nltk.download('punkt_tab', quiet=True)"

echo "Gata. Rulează:  $ENV_DIR/bin/python clip.py VIDEO_SAU_LINK"
