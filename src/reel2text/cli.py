"""reel2text CLI — URL in, transcript out."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

DEFAULT_OUT = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
OUT_DIR = Path(os.environ.get("REEL2TEXT_OUT", str(Path(DEFAULT_OUT) / "reel2text")))

# avg_logprob trust thresholds. Measured against real reels:
#   speech (59s, 179 words) -> -0.19
#   music-only (34s, 27 words) -> -0.66
LOW_CONFIDENCE = -0.45
NO_SPEECH = -1.00

DEFAULT_MODEL = os.environ.get("REEL2TEXT_WHISPER", "small.en")

POLISH_PROMPT = """You clean up speech-to-text transcripts of short design and web-development videos.

Rules:
- Fix words that were misheard, using the context of web/UI design to pick the right term.
- Remove filler ("um", "you know"), stutters, false starts and repeated phrases.
- Keep every substantive point the speaker makes. Do not add advice, examples or ideas of your own.
- Keep the speaker's voice and first-person perspective.
- Return flowing prose in short paragraphs. No headings, no bullet points, no preamble, no summary line.

Output only the cleaned transcript."""


def die(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    raise SystemExit(1)


def find_ytdlp() -> str:
    found = shutil.which("yt-dlp")
    if found:
        return found
    for cand in (
        Path.home() / ".local" / "bin" / "yt-dlp",
        Path("/opt/homebrew/bin/yt-dlp"),
        Path("/usr/local/bin/yt-dlp"),
    ):
        if cand.exists():
            return str(cand)
    die("yt-dlp not found. Install it: uv tool install yt-dlp   (or: brew install yt-dlp)")


def run(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def cookie_args(cookies_from: str | None) -> list[str]:
    """Browser cookies, or a cookies.txt path from $REEL2TEXT_COOKIES (needed for YouTube)."""
    args: list[str] = []
    if cookies_from:
        args += ["--cookies-from-browser", cookies_from]
    path = os.environ.get("REEL2TEXT_COOKIES", "").strip()
    if path:
        args += ["--cookies", path]
    return args


def probe(url: str, ytdlp: str) -> dict:
    """Metadata only — cheap, and fails fast on dead or private links."""
    p = run([ytdlp, "--no-warnings", "-J", "--no-playlist", url], timeout=120)
    if p.returncode != 0:
        lines = (p.stderr or "").strip().splitlines()
        hint = lines[-1] if lines else "unknown yt-dlp failure"
        low = hint.lower()
        if "bot" in low and "youtube" in low:
            die("YouTube is asking this machine to sign in (bot check). Export a cookies.txt from a "
                "signed-in browser and set REEL2TEXT_COOKIES=/path/cookies.txt, or pass "
                "--cookies-from-browser chrome")
        if "login" in low or "cookie" in low or "private" in low:
            die(f"this link needs a login ({hint}). Try --cookies-from-browser chrome")
        die(hint)
    return json.loads(p.stdout)


def download_audio(url: str, workdir: Path, ytdlp: str, cookies_from: str | None) -> Path:
    """Pull the best audio stream and convert it to 16 kHz mono WAV."""
    stem = workdir / "a"
    cmd = [ytdlp, "--no-warnings", "-f", "bestaudio/best", "-o", f"{stem}.%(ext)s"]
    cmd += cookie_args(cookies_from)
    p = run(cmd + [url])
    if p.returncode != 0:
        err = (p.stderr or "").strip().splitlines()
        die(f"audio download failed: {err[-1] if err else 'unknown'}")
    raw = next((f for f in workdir.glob("a.*") if f.suffix != ".wav"), None)
    if raw is None:
        die("yt-dlp reported success but produced no audio file")
    wav = workdir / "a16k.wav"
    p = run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-ar", "16000", "-ac", "1", str(wav)])
    if p.returncode != 0:
        die(f"ffmpeg failed: {p.stderr.strip()[:200]}")
    return wav


def read_wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as w:
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(audio, model_name: str, language: str | None = "en"):
    """Return (segments, info). Each segment carries its text and avg_logprob."""
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segs, info = model.transcribe(
        audio,
        beam_size=1,
        language=None if language in (None, "", "auto") else language,
        vad_filter=True,
        condition_on_previous_text=False,  # stops repetition loops on music-only audio
    )
    out = [
        {
            "start": round(s.start, 2),
            "end": round(s.end, 2),
            "text": s.text.strip(),
            "logprob": float(s.avg_logprob),
        }
        for s in segs
    ]
    return out, info


def platform_of(meta: dict, url: str = "") -> str:
    """Which platform a link belongs to, from the extractor and the host."""
    ext = str(meta.get("extractor_key") or meta.get("extractor") or "").lower()
    host = url.lower()
    if "instagram" in ext or "instagram.com" in host:
        return "instagram"
    if "tiktok" in ext or "tiktok.com" in host:
        return "tiktok"
    if "youtube" in ext or "youtu.be" in host or "youtube.com" in host:
        return "youtube"
    if "twitter" in ext or "x.com" in host or "twitter.com" in host:
        return "x"
    return "video"


def slug(meta: dict, url: str) -> str:
    platform = platform_of(meta, url)
    vid = meta.get("id") or re.sub(r"\W+", "", url)[-12:]
    return f"{platform}-{vid}"


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s([,.;:!?])", r"\1", text)


def judge_quality(segments: list[dict], info, duration: float) -> str:
    """Classify the decode as ok / low_confidence / no_speech.

    A music-only reel makes whisper invent words, and no_speech_prob does not
    fire when a decode is forced — so trust avg_logprob instead.
    """
    if not segments:
        return "no_speech"
    mean_logprob = sum(s["logprob"] for s in segments) / len(segments)
    after = float(getattr(info, "duration_after_vad", duration) or 0.0)
    vad_ratio = (after / duration) if duration else 1.0

    if mean_logprob < NO_SPEECH or vad_ratio < 0.15:
        return "no_speech"
    if mean_logprob < LOW_CONFIDENCE:
        return "low_confidence"
    return "ok"


def _llm_config():
    """Any OpenAI-compatible endpoint. Set REEL2TEXT_API_BASE / REEL2TEXT_API_KEY / REEL2TEXT_MODEL."""
    base = os.environ.get("REEL2TEXT_API_BASE", "").rstrip("/")
    key = os.environ.get("REEL2TEXT_API_KEY", "")
    model = os.environ.get("REEL2TEXT_MODEL", "")
    if base and key and model:
        return base, key, model
    cfg = Path(os.environ.get("REEL2TEXT_CONFIG", str(Path.home() / ".config" / "reel2text" / "config.json")))
    if cfg.exists():
        try:
            d = json.loads(cfg.read_text())
            if d.get("base_url") and d.get("api_key") and d.get("model"):
                return d["base_url"].rstrip("/"), d["api_key"], d["model"]
        except Exception:
            pass
    return None


def polish(text: str, title: str = "") -> str:
    """Rewrite a raw transcript as readable prose. Returns "" if unavailable."""
    cfg = _llm_config()
    if not cfg or not text.strip():
        return ""
    import urllib.request

    base, key, model = cfg
    user = f"Video title: {title}\n\nRaw transcript:\n{text}" if title else f"Raw transcript:\n{text}"
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": POLISH_PROMPT},
                {"role": "user", "content": user},
            ],
            "max_tokens": 1500,
            "temperature": 0.2,
        }
    ).encode()
    req = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read())
        return (data["choices"][0]["message"].get("content") or "").strip()
    except Exception as e:  # never lose the raw transcript over a polish failure
        print(f"  note: cleanup skipped ({type(e).__name__})", file=sys.stderr)
        return ""


SUMMARY_PROMPT = """You summarise transcripts of short design and web-development videos.

Output exactly two parts, in this order, and nothing else:

1. A short prose summary of 2 to 3 sentences: what the video is about and the
   single most useful thing it teaches.
2. Then 3 to 6 bullets, each one a concrete point, technique, tool name or number
   the speaker actually gave. Begin each bullet with "- ".

Rules:
- No headings, no preamble, no closing line, no offer to help further.
- Do not invent anything the speaker did not say.
- Plain text only, and keep the whole reply under 900 characters."""


def summarise(text: str, title: str = "") -> str:
    """A short takeaway summary of a transcript. Returns "" if unavailable."""
    cfg = _llm_config()
    if not cfg or not text.strip():
        return ""
    import urllib.request

    base, key, model = cfg
    user = f"Video title: {title}\n\nTranscript:\n{text}" if title else f"Transcript:\n{text}"
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SUMMARY_PROMPT},
                {"role": "user", "content": user},
            ],
            "max_tokens": 500,
            "temperature": 0.3,
        }
    ).encode()
    req = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
        return (data["choices"][0]["message"].get("content") or "").strip()
    except Exception as e:
        print(f"  note: summary skipped ({type(e).__name__})", file=sys.stderr)
        return ""


VIDEO_FORMAT = "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"


def video_cmd(ytdlp: str, url: str, stem: str, cookies_from: str | None) -> list[str]:
    """yt-dlp command for the video file: best mp4, up to 1080p."""
    cmd = [ytdlp, "--no-warnings", "--no-playlist",
           "-f", VIDEO_FORMAT, "-S", "res:1080", "--merge-output-format", "mp4",
           "-o", f"{stem}.%(ext)s"]
    cmd += cookie_args(cookies_from)
    return cmd + [url]


def audio_cmd(ytdlp: str, url: str, stem: str, cookies_from: str | None) -> list[str]:
    """yt-dlp command for the soundtrack only, as an mp3."""
    cmd = [ytdlp, "--no-warnings", "--no-playlist",
           "-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", "2",
           "-o", f"{stem}.%(ext)s"]
    cmd += cookie_args(cookies_from)
    return cmd + [url]


def thumbnail_cmd(ytdlp: str, url: str, stem: str, cookies_from: str | None) -> list[str]:
    """yt-dlp command for the cover image, converted to jpg."""
    cmd = [ytdlp, "--no-warnings", "--no-playlist", "--skip-download",
           "--write-thumbnail", "--convert-thumbnails", "jpg",
           "-o", f"{stem}.%(ext)s"]
    cmd += cookie_args(cookies_from)
    return cmd + [url]


YT_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?[^#]*v=|shorts/|live/|embed/)|youtu\.be/)([A-Za-z0-9_-]{6,})"
)


def youtube_id(url: str) -> str:
    m = YT_ID_RE.search(url or "")
    return m.group(1) if m else ""


def fetch_youtube_thumbnail(url: str, outdir: Path, name: str) -> str:
    """YouTube serves covers from i.ytimg.com with no login; try the sizes in order."""
    import urllib.request

    vid = youtube_id(url)
    if not vid:
        return ""
    for size in ("maxresdefault", "sddefault", "hqdefault", "mqdefault"):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/{size}.jpg", timeout=30) as r:
                data = r.read()
        except Exception:
            continue
        if data[:3] == b"\xff\xd8\xff" and len(data) > 3000:  # a real jpeg, not a stub
            out = outdir / f"{name}.jpg"
            out.write_bytes(data)
            return str(out)
    return ""


def download_media(url: str, outdir: Path, name: str, ytdlp: str,
                   cookies_from: str | None = None, want_video: bool = False,
                   want_audio: bool = False, want_thumbnail: bool = False) -> dict:
    """Save the video and/or the audio track. Returns the files written."""
    outdir.mkdir(parents=True, exist_ok=True)
    stem = str(outdir / name)
    files: dict[str, str] = {}
    if want_video:
        p = run(video_cmd(ytdlp, url, stem, cookies_from), timeout=900)
        got = outdir / f"{name}.mp4"
        if p.returncode != 0 or not got.exists():
            # some sites only serve webm/mkv; keep whatever yt-dlp actually wrote
            got = next((f for f in outdir.glob(f"{name}.*")
                        if f.suffix in (".mp4", ".webm", ".mkv", ".mov")), None)
        if p.returncode != 0 or got is None:
            err = (p.stderr or "").strip().splitlines()
            die(f"video download failed: {err[-1] if err else 'unknown'}")
        files["video"] = str(got)
    if want_audio:
        p = run(audio_cmd(ytdlp, url, stem, cookies_from), timeout=900)
        got = outdir / f"{name}.mp3"
        if p.returncode != 0 or not got.exists():
            err = (p.stderr or "").strip().splitlines()
            die(f"audio download failed: {err[-1] if err else 'unknown'}")
        files["audio"] = str(got)
    if want_thumbnail:
        got = fetch_youtube_thumbnail(url, outdir, name) if "youtu" in url else ""
        if not got:
            p = run(thumbnail_cmd(ytdlp, url, stem, cookies_from), timeout=180)
            f = next((x for x in outdir.glob(f"{name}.*")
                      if x.suffix in (".jpg", ".jpeg", ".webp")), None)
            if p.returncode != 0 or f is None:
                err = (p.stderr or "").strip().splitlines()
                die(f"thumbnail download failed: {err[-1] if err else 'unknown'}")
            got = str(f)
        files["thumbnail"] = got
    return files


def handle_media(url: str, outdir: Path, want_video: bool, want_audio: bool,
                 cookies_from: str | None = None, want_thumbnail: bool = False) -> dict:
    """Download the video and/or audio without transcribing anything."""
    ytdlp = find_ytdlp()
    try:
        meta = probe(url, ytdlp)
    except SystemExit:
        # YouTube's bot check blocks metadata, but its covers come from i.ytimg.com
        if not (want_thumbnail and "youtu" in url and youtube_id(url)):
            raise
        meta = {"id": youtube_id(url), "extractor_key": "Youtube"}
    name = slug(meta, url)
    title = (meta.get("title") or meta.get("description") or "").strip()
    uploader = meta.get("uploader") or meta.get("channel") or meta.get("uploader_id") or ""
    duration = float(meta.get("duration") or 0)
    kinds = [k for k, on in (("video", want_video), ("audio", want_audio),
                             ("thumbnail", want_thumbnail)) if on]
    print(f"  {name}  {duration:.0f}s  {uploader}", file=sys.stderr)
    print(f"  downloading {' and '.join(kinds)}…", file=sys.stderr)
    files = download_media(url, outdir, name, ytdlp, cookies_from, want_video, want_audio,
                           want_thumbnail)
    if duration <= 0 and files:
        # Instagram reports no duration in its metadata; ask the file itself.
        pr = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                  "-of", "csv=p=0", next(iter(files.values()))], timeout=60)
        try:
            duration = float((pr.stdout or "0").strip())
        except ValueError:
            duration = 0.0
    return {
        "url": url,
        "platform": platform_of(meta, url),
        "id": meta.get("id"),
        "title": title,
        "uploader": uploader,
        "duration_s": round(duration, 1),
        "files": files,
    }


def handle(url: str, model_name: str, outdir: Path, do_clean: bool, cookies_from: str | None, language: str = "en") -> dict:
    t0 = time.time()
    ytdlp = find_ytdlp()
    meta = probe(url, ytdlp)
    name = slug(meta, url)
    title = (meta.get("title") or meta.get("description") or "").strip()
    uploader = meta.get("uploader") or meta.get("channel") or meta.get("uploader_id") or ""
    duration = float(meta.get("duration") or 0)

    print(f"  {name}  {duration:.0f}s  {uploader}", file=sys.stderr)
    print("  downloading audio…", file=sys.stderr)
    with tempfile.TemporaryDirectory() as td:
        wav = download_audio(url, Path(td), ytdlp, cookies_from)
        audio = read_wav(wav)
        print(f"  transcribing with whisper {model_name}…", file=sys.stderr)
        segments, info = transcribe(audio, model_name, language)

    # Instagram does not report duration in its metadata; the decoded audio does.
    if duration <= 0 and getattr(info, "duration", None):
        duration = float(info.duration)

    # Whisper sometimes emits the same line twice on music-heavy reels.
    deduped, prev = [], None
    for s in segments:
        key = s["text"].lower()
        if s["text"] and key != prev:
            deduped.append(s)
            prev = key

    quality = judge_quality(segments, info, duration)
    text = "" if quality == "no_speech" else clean_text(" ".join(s["text"] for s in deduped))

    polished = ""
    if do_clean and text:
        print("  cleaning transcript…", file=sys.stderr)
        polished = polish(text, title)

    elapsed = time.time() - t0
    record = {
        "url": url,
        "platform": name.split("-")[0],
        "id": meta.get("id"),
        "title": title,
        "uploader": uploader,
        "duration_s": round(duration, 1),
        "model": model_name,
        "quality": quality,
        "elapsed_s": round(elapsed, 1),
        "realtime_factor": round(elapsed / duration, 2) if duration else None,
        "word_count": len(text.split()),
        "text": text,
        "polished": polished,
        "segments": deduped,
    }

    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / f"{name}.txt").write_text(text + "\n", encoding="utf-8")
    if polished:
        (outdir / f"{name}.md").write_text(f"# {title}\n\n{polished}\n", encoding="utf-8")
    (outdir / f"{name}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return record


def main() -> None:
    ap = argparse.ArgumentParser(
        prog="reel2text",
        description="Turn Instagram Reels, TikToks, X videos and YouTube videos or Shorts "
                    "into readable transcripts, or download the video, the audio or the thumbnail.",
    )
    ap.add_argument("urls", nargs="+",
                    help="one or more Instagram Reel, TikTok, X or YouTube video links")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"whisper model (default {DEFAULT_MODEL})")
    ap.add_argument("--out", default=str(OUT_DIR), help="output directory")
    ap.add_argument("--json", action="store_true", help="print JSON instead of the transcript")
    ap.add_argument("--clean", action="store_true", help="run the transcript through an LLM for clean prose")
    ap.add_argument("--video", action="store_true",
                    help="download the video file (mp4, up to 1080p) instead of transcribing")
    ap.add_argument("--audio", action="store_true",
                    help="download the audio track as an mp3 instead of transcribing")
    ap.add_argument("--thumbnail", action="store_true",
                    help="download the cover image as a jpg")
    ap.add_argument("--language", default="en", metavar="LANG",
                    help="spoken language, or 'auto' to detect (default en)")
    ap.add_argument("--cookies-from-browser", default=None, metavar="BROWSER",
                    help="read cookies from a browser for private or gated posts")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        die("ffmpeg not found. Install it: brew install ffmpeg   (or your package manager)")

    for i, url in enumerate(a.urls, 1):
        if len(a.urls) > 1:
            print(f"[{i}/{len(a.urls)}]", file=sys.stderr)

        if a.video or a.audio or a.thumbnail:
            rec = handle_media(url, Path(a.out), a.video, a.audio, a.cookies_from_browser,
                               a.thumbnail)
            if a.json:
                print(json.dumps(rec, indent=2, ensure_ascii=False))
                continue
            print(f"\n─── {rec['title'][:80]} ({rec['duration_s']:.0f}s) ───")
            for kind, path in rec["files"].items():
                size_mb = Path(path).stat().st_size / 1e6
                print(f"{kind}: {path}  ({size_mb:.1f} MB)")
            print()
            continue

        rec = handle(url, a.model, Path(a.out), a.clean, a.cookies_from_browser, a.language)

        if a.json:
            print(json.dumps(rec, indent=2, ensure_ascii=False))
            continue

        head = f"─── {rec['title'][:80]} ({rec['duration_s']}s, took {rec['elapsed_s']}s)"
        body = rec["polished"] or rec["text"]
        if rec["quality"] == "no_speech":
            print(f"\n{head} ───\n\n[no speech detected — music or silent reel]\n")
        elif rec["quality"] == "low_confidence":
            print(f"\n{head} ───\n\n[low confidence — probably music only, check the audio]\n{body}\n")
        else:
            print(f"\n{head}, {rec['word_count']} words ───\n\n{body}\n")


if __name__ == "__main__":
    main()
