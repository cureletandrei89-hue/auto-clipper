#!/usr/bin/env python3
"""
Pipeline de content clipping automat:

  A. Download   yt-dlp -> downloads/<video_id>.mp4
  B. Clipping   ClipsAI (Transcriber, ClipFinder, resize) -> output/<video_id>/clip_XX.mp4
                + output/<video_id>/metadata.json
  C. Postiz     upload fiecare clip + postare draft/programată pe POSTIZ_INTEGRATION_IDS

Exemple:
  python pipeline.py --url "https://www.youtube.com/watch?v=..." --dry-run
  python pipeline.py --url "https://youtu.be/..." --lang ro --post-type schedule --every-hours 24
  python pipeline.py --url "C:\\Videos\\podcast.mp4"        (fișier local, fără download)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOWNLOADS = ROOT / "downloads"
OUTPUT = ROOT / "output"

log = logging.getLogger("pipeline")


# --------------------------------------------------------------------------- utilitare

def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    # bibliotecile ML sunt foarte vorbărețe
    for noisy in ("urllib3", "speechbrain", "pytorch_lightning", "lightning",
                  "lightning_fabric", "matplotlib", "faster_whisper", "httpx"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def load_env() -> dict:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        log.warning("python-dotenv lipsește; folosesc doar variabilele de mediu")
    ids = [i.strip() for i in os.getenv("POSTIZ_INTEGRATION_IDS", "").split(",") if i.strip()]
    return {
        "HF_TOKEN": os.getenv("HF_TOKEN", "").strip(),
        "POSTIZ_API_URL": os.getenv("POSTIZ_API_URL", "https://api.postiz.com/public/v1").strip().rstrip("/"),
        "POSTIZ_API_KEY": os.getenv("POSTIZ_API_KEY", "").strip(),
        "POSTIZ_INTEGRATION_IDS": ids,
    }


def require_ffmpeg() -> None:
    missing = [b for b in ("ffmpeg", "ffprobe") if shutil.which(b) is None]
    if missing:
        sys.exit(f"Lipsește din PATH: {', '.join(missing)}. "
                 "Windows: winget install Gyan.FFmpeg, apoi redeschide terminalul.")


def ffmpeg(*args: str) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args]
    log.debug("ffmpeg %s", " ".join(args))
    subprocess.run(cmd, check=True)


def retry(fn, what: str, attempts: int = 4, base_delay: float = 2.0):
    """Rulează fn(); la eroare reîncearcă cu backoff exponențial."""
    for n in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if n == attempts or not _retryable(e):
                log.error("%s a eșuat definitiv: %s", what, e)
                raise
            delay = base_delay * 2 ** (n - 1)
            log.warning("%s a eșuat (încercarea %d/%d): %s — reîncerc în %.0fs",
                        what, n, attempts, e, delay)
            time.sleep(delay)


def _retryable(e: Exception) -> bool:
    import requests
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return e.response.status_code == 429 or e.response.status_code >= 500
    return isinstance(e, (requests.ConnectionError, requests.Timeout, OSError))


# --------------------------------------------------------------------------- A. download

def step_download(url: str) -> tuple[Path, dict]:
    local = Path(url)
    if local.exists():
        log.info("[A] Fișier local, fără download: %s", local)
        return local.resolve(), {"id": local.stem, "title": local.stem, "webpage_url": None}

    import yt_dlp
    DOWNLOADS.mkdir(exist_ok=True)
    opts = {
        "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(DOWNLOADS / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
    }
    log.info("[A] Descarc: %s", url)

    def _dl():
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return info, Path(ydl.prepare_filename(info)).with_suffix(".mp4")

    info, path = retry(_dl, "Download", attempts=3, base_delay=5)
    if not path.exists():
        sys.exit(f"[A] Download terminat, dar nu găsesc fișierul: {path}")
    log.info("[A] Gata: %s (%s)", path.name, info.get("title"))
    return path, {"id": info["id"], "title": info.get("title"), "webpage_url": info.get("webpage_url")}


# --------------------------------------------------------------------------- B. clipping + 9:16

def _title_from(text: str, limit: int = 90) -> str:
    first = text.strip().split(". ")[0].strip().rstrip(".")
    return first if len(first) <= limit else first[: limit - 1].rsplit(" ", 1)[0] + "…"


def _caption_from(text: str, limit: int = 300) -> str:
    body = text.strip()
    if len(body) > limit:
        body = body[: limit - 1].rsplit(" ", 1)[0] + "…"
    return body


def _reframe_speaker(src: Path, dst: Path, hf_token: str) -> None:
    from clipsai import MediaEditor, resize
    crops = resize(video_file_path=str(src), pyannote_auth_token=hf_token, aspect_ratio=(9, 16))
    editor = MediaEditor()
    editor.resize_video(
        original_video_file=editor.instantiate_as_temporal_media_file(str(src)),
        resized_video_file_path=str(dst),
        width=crops.crop_width,
        height=crops.crop_height,
        segments=crops.to_dict()["segments"],
    )


def _reframe_center(src: Path, dst: Path) -> None:
    ffmpeg("-i", str(src),
           "-vf", "crop='min(iw,ih*9/16)':ih,scale=1080:1920:force_original_aspect_ratio=decrease,"
                  "pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(dst))


def step_clip(video: Path, meta: dict, env: dict, args) -> Path:
    os.environ.setdefault("NLTK_ALLOW_PROXIED_URLOPEN", "1")
    from clipsai import ClipFinder, Transcriber

    out_dir = OUTPUT / meta["id"]
    out_dir.mkdir(parents=True, exist_ok=True)

    log.info("[B] Transcriere (model %s, limba %s) ...", args.model, args.lang or "auto")
    transcription = Transcriber(model_size=args.model).transcribe(
        audio_file_path=str(video), iso6391_lang_code=args.lang)

    log.info("[B] Caut clipuri (%d–%ds) ...", args.min, args.max)
    clips = ClipFinder(min_clip_duration=args.min, max_clip_duration=args.max).find_clips(
        transcription=transcription)[: args.top]
    if not clips:
        sys.exit("[B] Niciun clip găsit. Încearcă --min mai mic sau --max mai mare.")
    log.info("[B] %d clipuri găsite", len(clips))

    if env["HF_TOKEN"]:
        log.info("[B] Reframe 9:16 cu urmărirea vorbitorului (Pyannote)")
    else:
        log.warning("[B] HF_TOKEN gol: reframe 9:16 cu crop centrat")

    items = []
    for i, c in enumerate(clips, 1):
        final = out_dir / f"clip_{i:02d}.mp4"
        raw = out_dir / f"_raw_{i:02d}.mp4"
        log.info("[B] Clip %02d: %.1fs – %.1fs", i, c.start_time, c.end_time)
        ffmpeg("-ss", f"{c.start_time:.3f}", "-to", f"{c.end_time:.3f}", "-i", str(video),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "aac", "-b:a", "160k", str(raw))
        if env["HF_TOKEN"]:
            try:
                _reframe_speaker(raw, final, env["HF_TOKEN"])
            except Exception as e:  # noqa: BLE001
                log.warning("[B] Reframe cu vorbitor a eșuat (%s); folosesc crop centrat", e)
                _reframe_center(raw, final)
        else:
            _reframe_center(raw, final)
        raw.unlink(missing_ok=True)

        text = transcription.text[c.start_char:c.end_char].strip()
        title = _title_from(text)
        items.append({
            "file": final.name,
            "start": round(c.start_time, 2),
            "end": round(c.end_time, 2),
            "duration": round(c.end_time - c.start_time, 2),
            "title": title,
            "caption": _caption_from(text),
            "text": text,
        })

    metadata = {
        "video_id": meta["id"],
        "source_title": meta.get("title"),
        "source_url": meta.get("webpage_url"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "clips": items,
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    log.info("[B] Gata: %d clipuri în %s", len(items), out_dir)
    return out_dir


# --------------------------------------------------------------------------- C. Postiz

# Setări minime cerute de Postiz pentru publicare (draft-urile nu sunt validate).
def _provider_settings(identifier: str, title: str) -> dict:
    if identifier == "youtube":
        return {"title": title[:100], "type": "public", "selfDeclaredMadeForKids": "no"}
    if identifier == "tiktok":
        return {"title": title[:90], "privacy_level": "PUBLIC_TO_EVERYONE", "duet": False,
                "stitch": False, "comment": True, "autoAddMusic": "no",
                "brand_content_toggle": False, "brand_organic_toggle": False,
                "content_posting_method": "DIRECT_POST"}
    if identifier in ("instagram", "instagram-standalone"):
        return {"post_type": "post"}
    return {}


class Postiz:
    def __init__(self, base_url: str, api_key: str):
        import requests
        self.base = base_url
        self.s = requests.Session()
        self.s.headers["Authorization"] = api_key

    def _req(self, method: str, path: str, what: str, timeout: int = 60, **kw):
        def _do():
            files = kw.get("files_factory")
            extra = {k: v for k, v in kw.items() if k != "files_factory"}
            if files:  # fișierul se redeschide la fiecare încercare
                with files() as f:
                    r = self.s.request(method, self.base + path, files={"file": f},
                                       timeout=timeout, **extra)
            else:
                r = self.s.request(method, self.base + path, timeout=timeout, **extra)
            if r.status_code >= 400:
                log.debug("Răspuns Postiz %s: %s", r.status_code, r.text[:500])
                r.raise_for_status()
            return r.json() if r.content else {}
        try:
            return retry(_do, what)
        except Exception as e:
            resp = getattr(e, "response", None)
            if resp is not None:
                log.error("Postiz %s → HTTP %s: %s", what, resp.status_code, resp.text[:500])
            raise

    def integrations(self) -> list[dict]:
        return self._req("GET", "/integrations", "Listare integrări")

    def upload(self, path: Path) -> dict:
        class _Open:
            def __enter__(s):
                s.f = open(path, "rb")
                return (path.name, s.f, "video/mp4")
            def __exit__(s, *a):
                s.f.close()
        return self._req("POST", "/upload", f"Upload {path.name}", timeout=600,
                         files_factory=_Open)

    def create_post(self, payload: dict) -> dict:
        return self._req("POST", "/posts", "Creare postare", json=payload)


def step_postiz(out_dir: Path, env: dict, args) -> None:
    meta_path = out_dir / "metadata.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    ids = env["POSTIZ_INTEGRATION_IDS"]
    if not ids:
        log.error("[C] POSTIZ_INTEGRATION_IDS e gol; nu am unde publica")
        return

    api = Postiz(env["POSTIZ_API_URL"], env["POSTIZ_API_KEY"])
    log.info("[C] Conectare Postiz: %s", env["POSTIZ_API_URL"])
    known = {i["id"]: i for i in api.integrations()}
    unknown = [i for i in ids if i not in known]
    if unknown:
        log.error("[C] ID-uri inexistente în contul Postiz: %s", ", ".join(unknown))
        log.error("[C] ID-uri disponibile: %s",
                  ", ".join(f"{k} ({v.get('identifier')}: {v.get('name')})" for k, v in known.items()))
        sys.exit(1)
    for i in ids:
        log.info("[C] Canal: %s (%s)", known[i].get("name"), known[i].get("identifier"))

    start = datetime.now(timezone.utc) + timedelta(hours=args.first_in_hours)
    for n, clip in enumerate(metadata["clips"]):
        if clip.get("postiz", {}).get("post"):
            log.info("[C] %s e deja trimis în Postiz, sar peste", clip["file"])
            continue
        media = api.upload(out_dir / clip["file"])
        log.info("[C] Upload %s → %s", clip["file"], media.get("path"))

        date = start + timedelta(hours=args.every_hours * n)
        group = f"{metadata['video_id']}-{n + 1:02d}"
        payload = {
            "type": args.post_type,
            "shortLink": False,
            "date": date.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "tags": [],
            "posts": [{
                "integration": {"id": i},
                "group": group,
                "value": [{"content": clip["caption"],
                           "image": [{"id": media["id"], "path": media["path"]}]}],
                "settings": _provider_settings(known[i].get("identifier", ""), clip["title"]),
            } for i in ids],
        }
        result = api.create_post(payload)
        log.info("[C] Postare %s creată pentru %s (%s)", args.post_type, clip["file"],
                 date.strftime("%Y-%m-%d %H:%M UTC"))
        clip["postiz"] = {"media": media, "post": result, "date": payload["date"],
                          "type": args.post_type}
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("[C] Gata")


# --------------------------------------------------------------------------- CLI

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", required=True, help="link YouTube (sau alt site) ori cale către un fișier video local")
    p.add_argument("--dry-run", action="store_true", help="oprește înainte de upload-ul în Postiz")
    p.add_argument("--model", default="base", help="model Whisper: tiny, base, small, medium, large-v2")
    p.add_argument("--lang", default=None, help="limba audio (ro, en...); implicit detectare automată")
    p.add_argument("--min", type=int, default=15, help="durata minimă a unui clip (s)")
    p.add_argument("--max", type=int, default=90, help="durata maximă a unui clip (s)")
    p.add_argument("--top", type=int, default=10, help="numărul maxim de clipuri")
    p.add_argument("--post-type", choices=["draft", "schedule"], default="draft",
                   help="draft (implicit) sau schedule (publicare automată)")
    p.add_argument("--first-in-hours", type=float, default=1, help="primul clip peste N ore")
    p.add_argument("--every-hours", type=float, default=24, help="câte ore între clipuri")
    p.add_argument("--skip-clipping", action="store_true",
                   help="folosește clipurile existente din output/<video_id> (doar pasul C)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    setup_logging(args.verbose)
    env = load_env()
    require_ffmpeg()
    t0 = time.time()

    video, meta = step_download(args.url)
    out_dir = OUTPUT / meta["id"]
    if args.skip_clipping and (out_dir / "metadata.json").exists():
        log.info("[B] Sar peste clipping, folosesc %s", out_dir)
    else:
        out_dir = step_clip(video, meta, env, args)

    if args.dry_run:
        log.info("[C] --dry-run: nu trimit nimic în Postiz")
    elif not env["POSTIZ_API_KEY"]:
        log.warning("[C] POSTIZ_API_KEY gol în .env: sar peste Postiz")
    else:
        step_postiz(out_dir, env, args)

    log.info("Pipeline terminat în %.0fs. Rezultate: %s", time.time() - t0, out_dir)


if __name__ == "__main__":
    main()
