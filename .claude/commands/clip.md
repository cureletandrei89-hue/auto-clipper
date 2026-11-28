---
description: Rulează pipeline-ul de clipping (download → clipuri 9:16 → Postiz) pentru un URL
argument-hint: <URL> [--dry-run] [--lang ro] [--post-type schedule]
allowed-tools: Bash(.venv\\Scripts\\python.exe pipeline.py:*), Bash(.venv/bin/python pipeline.py:*), Read
---

Rulează pipeline-ul de clipping pentru: $ARGUMENTS

1. Dacă `$ARGUMENTS` e gol, cere un URL și oprește-te.
2. Rulează din rădăcina proiectului (Windows / PowerShell):
   `.venv\Scripts\python.exe pipeline.py --url "<URL>" <restul opțiunilor din $ARGUMENTS>`
   Pe Linux/macOS: `.venv/bin/python pipeline.py --url "<URL>" ...`
   Comanda poate dura mult (transcriere); folosește un timeout mare.
3. Când se termină, citește `output/<video_id>/metadata.json` și raportează pe scurt:
   - câte clipuri au rezultat, cu durata și titlul fiecăruia;
   - dacă au fost trimise în Postiz (tip draft/schedule și data) sau de ce nu.
4. Dacă apare o eroare, identifică pasul ([A] download, [B] clipping, [C] Postiz) și cauza din log:
   - `Sign in to confirm you're not a bot` / HTTP 403 la download → YouTube blochează IP-ul; propune cookies (`--cookies-from-browser`) sau un fișier local;
   - `ffmpeg` lipsă → `winget install Gyan.FFmpeg`;
   - HTTP 401 de la Postiz → `POSTIZ_API_KEY` greșit; ID-uri inexistente → rulează `list_channels.py`;
   - erori de import → rulează din nou `install.ps1`.
   Propune remedierea, dar nu modifica `.env` fără să întrebi.
