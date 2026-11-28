# clipper

Transformă un video lung (podcast, interviu, discurs) în clipuri scurte verticale (9:16), automat.

```
video lung ─► transcriere (WhisperX) ─► găsire clipuri (ClipsAI) ─► tăiere (ffmpeg) ─► 9:16
```

## Instalare

Ai nevoie de: Python 3.9+, [ffmpeg](https://ffmpeg.org/download.html) și libmagic
(Linux: `apt install libmagic1`, macOS: `brew install libmagic`).

```bash
./install.sh            # creează mediul în ./clipenv (câțiva GB: torch, modele)
```

## Folosire

```bash
clipenv/bin/python clip.py video.mp4 -o clipuri --lang ro --model small
clipenv/bin/python clip.py "https://www.youtube.com/watch?v=..." -o clipuri
```

| Opțiune | Ce face | Implicit |
|---|---|---|
| `-o` | folderul de ieșire | `clips` |
| `--model` | modelul Whisper: `tiny`, `base`, `small`, `medium`, `large-v2` | `base` |
| `--lang` | limba audio (`ro`, `en`...) | detectare automată |
| `--min` / `--max` | durata unui clip, în secunde | 15 / 90 |
| `--top` | câte clipuri să păstreze, maxim | 10 |
| `--no-vertical` | păstrează formatul original | — |

Rezultat: `clip_01.mp4`, `clip_01_vertical.mp4`, ... și `clips.json` cu timpii și textul fiecărui clip.

### Încadrare care urmărește vorbitorul

Fără setări, varianta verticală e un crop pe centru. Pentru încadrare după cine vorbește:
1. acceptă termenii modelului [pyannote/speaker-diarization-3.0](https://huggingface.co/pyannote/speaker-diarization-3.0) pe Hugging Face;
2. creează un token la https://huggingface.co/settings/tokens;
3. `export HF_TOKEN=...` înainte de a rula scriptul.

## Note

- ClipsAI funcționează bine pe conținut cu multă vorbire, nu pe gaming sau muzică.
- ClipsAI nu mai e întreținut (ultimul commit: ianuarie 2024), de aceea `install.sh` fixează versiuni vechi, compatibile, de torch, transformers și mediapipe.
- YouTube blochează descărcările de pe servere cloud. Rulează local, sau descarcă video-ul separat și dă scriptului fișierul.
- Pe CPU transcrierea e lentă; cu o placă video NVIDIA e mult mai rapidă.
