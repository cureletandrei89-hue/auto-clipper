# clipper

Pipeline automat: video lung → clipuri verticale 9:16 → postări în Postiz (TikTok, Instagram, YouTube Shorts...).

```
[A] yt-dlp ─► downloads\<id>.mp4
[B] ClipsAI: Transcriber ─► ClipFinder ─► ffmpeg ─► resize 9:16 ─► output\<id>\clip_01.mp4 + metadata.json
[C] Postiz API: /upload ─► /posts (draft sau programat) pe POSTIZ_INTEGRATION_IDS
```

## Instalare (Windows, PowerShell)

Necesită Python 3.11 (`winget install Python.Python.3.11`) și ffmpeg (`winget install Gyan.FFmpeg`).

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1          # CPU
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Cuda    # placă video NVIDIA (mult mai rapid)
```

Linux/macOS: `./install.sh`.

## Configurare

Completează `.env` (vezi comentariile din `.env.example`), apoi află ID-urile canalelor:

```powershell
.venv\Scripts\python.exe list_channels.py
```

## Folosire

```powershell
.venv\Scripts\python.exe pipeline.py --url "https://www.youtube.com/watch?v=..." --dry-run
.venv\Scripts\python.exe pipeline.py --url "https://youtu.be/..." --lang ro --model small
.venv\Scripts\python.exe pipeline.py --url "https://youtu.be/..." --post-type schedule --every-hours 24
.venv\Scripts\python.exe pipeline.py --url "C:\Videos\podcast.mp4"
```

Din Claude Code: `/clip <URL>`.

### Un singur TikTok dintr-un fragment ales manual

```powershell
.venv\Scripts\python.exe make_tiktok.py --input "D:\Podcast\podcast.mp4" --start 12:09 --end 12:46
```

Rezultă `output\tiktok\tiktok.mp4` (9:16, subtitrare în română cu cuvinte-cheie evidențiate, hook în primele 3 secunde), `subs.ass` (editabil în Notepad; după corecturi rulezi din nou cu `--reburn`) și `descriere.txt`.

| Opțiune | Ce face | Implicit |
|---|---|---|
| `--dry-run` | oprește înainte de Postiz | — |
| `--model` | Whisper: `tiny`, `base`, `small`, `medium`, `large-v2` | `base` |
| `--lang` | limba audio (`ro`, `en`...) | auto |
| `--min` / `--max` | durata unui clip (s) | 15 / 90 |
| `--top` | numărul maxim de clipuri | 10 |
| `--post-type` | `draft` sau `schedule` | `draft` |
| `--first-in-hours` / `--every-hours` | programare: primul clip peste N ore, apoi la fiecare N ore | 1 / 24 |
| `--skip-clipping` | refolosește clipurile existente, rulează doar pasul C | — |

Rularea repetată nu trimite de două ori: clipurile deja trimise sunt marcate în `metadata.json`.

## Note

- ClipsAI nu mai e întreținut (ultimul commit: ianuarie 2024), de aceea `requirements.txt` fixează versiuni compatibile de torch, transformers, mediapipe și numpy.
- Pe Windows se folosește `python-magic-bin` (include libmagic); pe Linux/macOS, `python-magic`.
- Fără `HF_TOKEN`, varianta 9:16 e un crop pe centru. Cu token (și termenii [pyannote/speaker-diarization-3.0](https://huggingface.co/pyannote/speaker-diarization-3.0) acceptați), încadrarea urmărește vorbitorul.
- ClipsAI merge bine pe conținut cu multă vorbire (podcast, interviu), nu pe gaming sau muzică.
- Dacă YouTube cere „Sign in to confirm you're not a bot”, adaugă cookies în yt-dlp sau dă scriptului un fișier local.
