#!/usr/bin/env python3
"""
Clipping automat: video lung -> clipuri scurte verticale (9:16).

  clip.py SURSA [opțiuni]

SURSA poate fi un link (descărcat cu yt-dlp) sau un fișier video local.

Pași:
  1. descărcare (yt-dlp), dacă SURSA e link
  2. transcriere (ClipsAI / WhisperX)
  3. găsire clipuri (ClipsAI ClipFinder)
  4. tăiere (ffmpeg)
  5. reîncadrare 9:16: cu urmărirea vorbitorului (ClipsAI resize), dacă
     există token Hugging Face în HF_TOKEN; altfel crop centrat simplu
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def download(url, out_dir):
    out_tmpl = str(out_dir / "source.%(ext)s")
    run([
        sys.executable, "-m", "yt_dlp",
        "-f", "bv*[height<=1080]+ba/b",
        "--merge-output-format", "mp4",
        "-o", out_tmpl, url,
    ])
    return out_dir / "source.mp4"


def ffmpeg_trim(src, start, end, dst):
    # re-encodare: tăietură exactă, fără probleme de keyframe
    run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(src),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k", str(dst),
    ])


def center_crop_vertical(src, dst):
    run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
        "-vf", "crop='min(iw,ih*9/16)':ih,scale=1080:1920:force_original_aspect_ratio=decrease,"
               "pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy", str(dst),
    ])


def speaker_crop_vertical(src, dst, hf_token):
    from clipsai import MediaEditor, resize
    crops = resize(video_file_path=str(src), pyannote_auth_token=hf_token,
                   aspect_ratio=(9, 16))
    editor = MediaEditor()
    video = editor.instantiate_as_temporal_media_file(str(src))
    editor.resize_video(
        original_video_file=video,
        resized_video_file_path=str(dst),
        width=crops.crop_width,
        height=crops.crop_height,
        segments=crops.to_dict()["segments"],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", help="link sau fișier video local")
    p.add_argument("-o", "--out", default="clips", help="folder de ieșire (implicit: clips)")
    p.add_argument("--model", default="base",
                   help="model Whisper: tiny, base, small, medium, large-v2 (implicit: base)")
    p.add_argument("--lang", default=None, help="limba audio, ex. ro, en (implicit: auto)")
    p.add_argument("--min", type=int, default=15, help="durata minimă a unui clip, secunde")
    p.add_argument("--max", type=int, default=90, help="durata maximă a unui clip, secunde")
    p.add_argument("--top", type=int, default=10, help="câte clipuri să păstreze, maxim")
    p.add_argument("--no-vertical", action="store_true", help="nu reîncadra în 9:16")
    args = p.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    # 1. sursa
    if args.source.startswith(("http://", "https://")):
        src = download(args.source, out)
    else:
        src = Path(args.source).resolve()
    if not src.exists():
        sys.exit(f"Nu găsesc fișierul video: {src}")

    os.environ.setdefault("NLTK_ALLOW_PROXIED_URLOPEN", "1")
    from clipsai import ClipFinder, Transcriber

    # 2. transcriere
    print(f"\n== Transcriere ({args.model}) ...", flush=True)
    transcriber = Transcriber(model_size=args.model)
    transcription = transcriber.transcribe(audio_file_path=str(src),
                                           iso6391_lang_code=args.lang)

    # 3. găsire clipuri
    print("\n== Caut clipuri ...", flush=True)
    finder = ClipFinder(min_clip_duration=args.min, max_clip_duration=args.max)
    clips = finder.find_clips(transcription=transcription)[: args.top]
    if not clips:
        sys.exit("Nu am găsit niciun clip. Încearcă --min mai mic sau --max mai mare.")

    hf_token = os.environ.get("HF_TOKEN")
    summary = []
    for i, c in enumerate(clips, 1):
        base = out / f"clip_{i:02d}"
        horiz = base.with_suffix(".mp4")
        print(f"\n== Clip {i}: {c.start_time:.1f}s - {c.end_time:.1f}s", flush=True)
        # 4. tăiere
        ffmpeg_trim(src, c.start_time, c.end_time, horiz)
        final = horiz
        # 5. reîncadrare
        if not args.no_vertical:
            vert = out / f"clip_{i:02d}_vertical.mp4"
            if hf_token:
                try:
                    speaker_crop_vertical(horiz, vert, hf_token)
                except Exception as e:
                    print(f"   resize cu vorbitor a eșuat ({e}); folosesc crop centrat")
                    center_crop_vertical(horiz, vert)
            else:
                center_crop_vertical(horiz, vert)
            final = vert
        summary.append({
            "file": final.name,
            "start": round(c.start_time, 2),
            "end": round(c.end_time, 2),
            "text": transcription.text[c.start_char:c.end_char].strip(),
        })

    (out / "clips.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nGata: {len(summary)} clipuri în {out} (detalii în clips.json)")


if __name__ == "__main__":
    main()
