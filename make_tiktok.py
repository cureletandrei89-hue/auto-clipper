#!/usr/bin/env python3
"""
Face un TikTok gata de postat dintr-un fragment al unui video:
tăiere exactă -> 9:16 -> subtitrare în română (3–4 cuvinte pe rând, cuvinte-cheie
evidențiate, în zona sigură TikTok) -> hook text în primele 3 secunde.

Implicit face Clipul #1 din podcastul cu Iulian Demeter (12:09–12:46).

  .venv\\Scripts\\python.exe make_tiktok.py                    # caută video-ul în D:\\Podcast
  .venv\\Scripts\\python.exe make_tiktok.py --input "D:\\Podcast\\podcast.mp4"
  .venv\\Scripts\\python.exe make_tiktok.py --reburn           # după ce corectezi subs.ass

Rezultat: output\\tiktok\\tiktok.mp4 + subs.ass (editabil) + descriere.txt
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"}

DEFAULT_HOOK = "Toți vor să fii bine.\\NDar nu mai bine ca ei."
DEFAULT_KEYWORDS = "bine,dureros,părinții,singurii,bucuria,reușita"
DEFAULT_CAPTION = ("Toți vor să fii bine, dar nu mai bine ca ei. Ai simțit asta? "
                   "#IulianDemeter #podcastromania #mentalitate #succes")
DEFAULT_PINNED = ("E realism sau prea dur? În afară de familie, cine s-a bucurat sincer "
                  "prima dată când ți-a ieșit ceva?")

# Zona sigură TikTok pe 1080x1920: dreapta ~150px (butoane), jos ~400px (descriere), sus ~200px.
ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Arial,82,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,70,160,640,1
Style: Hook,Arial,90,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,18,0,8,80,170,330,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
HIGHLIGHT = r"{\c&H00D7FF&}"   # galben (BGR)
RESET = r"{\c&HFFFFFF&}"


def hms(t: str) -> float:
    parts = [float(p) for p in t.split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def ass_time(s: float) -> str:
    s = max(0.0, s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=cwd)


def find_video(folder: Path) -> Path:
    vids = sorted((p for p in folder.glob("*") if p.suffix.lower() in VIDEO_EXT),
                  key=lambda p: p.stat().st_size, reverse=True)
    if not vids:
        sys.exit(f"Nu găsesc niciun video în {folder}. Folosește --input \"cale\\video.mp4\"")
    print(f"Folosesc video-ul: {vids[0]}")
    return vids[0]


def chunk_words(words, max_words: int = 4, max_gap: float = 0.6):
    """Grupează cuvintele în rânduri scurte; rupe la punctuație și la pauze."""
    chunk = []
    for w in words:
        if chunk and (len(chunk) >= max_words or w["start"] - chunk[-1]["end"] > max_gap):
            yield chunk
            chunk = []
        chunk.append(w)
        if re.search(r"[.!?,;:]$", w["text"]):
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def transcribe_words(clip: Path, lang: str, model: str) -> list[dict]:
    os.environ.setdefault("NLTK_ALLOW_PROXIED_URLOPEN", "1")
    from clipsai import Transcriber
    tr = Transcriber(model_size=model).transcribe(audio_file_path=str(clip), iso6391_lang_code=lang)
    words = []
    for w in tr.words:
        text = w.text.strip()
        if not text:
            continue
        start, end = w.start_time, w.end_time
        if start is None or end is None:          # cuvinte fără timp (rar): lipește-le de precedentul
            if words:
                words[-1]["text"] += " " + text
            continue
        words.append({"text": text, "start": float(start), "end": float(end)})
    return words


def write_ass(words: list[dict], path: Path, hook: str, hook_secs: float, keywords: set[str]) -> None:
    lines = [ASS_HEADER]
    if hook:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(hook_secs)},Hook,,0,0,0,,{hook}\n")
    chunks = list(chunk_words(words))
    for i, ch in enumerate(chunks):
        start = ch[0]["start"]
        # rândul rămâne pe ecran până începe următorul (fără pâlpâit), max +0.4s după ultimul cuvânt
        nxt = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else ch[-1]["end"] + 0.4
        end = min(nxt, ch[-1]["end"] + 0.4)
        parts = []
        for w in ch:
            bare = re.sub(r"[^\wăâîșțşţ-]", "", w["text"].lower())
            parts.append(f"{HIGHLIGHT}{w['text']}{RESET}" if bare in keywords else w["text"])
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Sub,,0,0,0,,{' '.join(parts)}\n")
    path.write_text("".join(lines), encoding="utf-8-sig")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", help="video-ul sursă (implicit: cel mai mare video din --folder)")
    p.add_argument("--folder", default=r"D:\Podcast", help="unde caută video-ul dacă lipsește --input")
    p.add_argument("--start", default="12:09", help="început fragment (mm:ss sau hh:mm:ss)")
    p.add_argument("--end", default="12:46", help="final fragment")
    p.add_argument("--hook", default=DEFAULT_HOOK, help=r"text hook; \N = rând nou")
    p.add_argument("--hook-secs", type=float, default=3.0)
    p.add_argument("--keywords", default=DEFAULT_KEYWORDS, help="cuvinte evidențiate, separate prin virgulă")
    p.add_argument("--lang", default="ro")
    p.add_argument("--model", default="small", help="Whisper: base, small, medium (mai bun pentru română)")
    p.add_argument("--out", default=str(ROOT / "output" / "tiktok"))
    p.add_argument("--reburn", action="store_true", help="refolosește subs.ass existent (după corecturi)")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg lipsește din PATH (winget install Gyan.FFmpeg)")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    raw, ass, final = out / "raw.mp4", out / "subs.ass", out / "tiktok.mp4"

    start, end = hms(args.start), hms(args.end)
    dur = end - start
    if not 20 <= dur <= 60:
        sys.exit(f"Durata e {dur:.0f}s; regula campaniei cere 20–60s.")

    if not (args.reburn and raw.exists() and ass.exists()):
        src = Path(args.input) if args.input else find_video(Path(args.folder))
        if not src.exists():
            sys.exit(f"Nu găsesc: {src}")
        print(f"\n== 1/3 Tai {args.start}–{args.end} ({dur:.0f}s)")
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src),
             "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
             "-c:a", "aac", "-b:a", "192k", str(raw)])
        print(f"\n== 2/3 Transcriu ({args.model}, {args.lang}) pentru subtitrare ...")
        words = transcribe_words(raw, args.lang, args.model)
        kw = {k.strip().lower() for k in args.keywords.split(",") if k.strip()}
        write_ass(words, ass, args.hook, args.hook_secs, kw)
        print(f"   {len(words)} cuvinte -> {ass}")

    print("\n== 3/3 Randare 9:16 cu subtitrare și hook")
    # calea relativă evită problemele de escaping ale filtrului subtitles cu „C:\\” pe Windows
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", raw.name,
         "-vf", "crop='min(iw,ih*9/16)':ih,scale=1080:1920:flags=lanczos,setsar=1,subtitles=subs.ass",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final.name], cwd=out)

    (out / "descriere.txt").write_text(
        f"DESCRIERE ({len(DEFAULT_CAPTION)} caractere):\n{DEFAULT_CAPTION}\n\n"
        f"PRIMUL COMENTARIU (pin):\n{DEFAULT_PINNED}\n", encoding="utf-8")
    print(f"\nGata: {final}\n"
          f"Verifică subtitrarea; dacă un cuvânt e greșit, corectează-l în {ass.name} (Notepad) "
          f"și rulează din nou cu --reburn.\nDescrierea și comentariul: {out / 'descriere.txt'}")


if __name__ == "__main__":
    main()
