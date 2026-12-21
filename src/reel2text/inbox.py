"""Instagram DM inbox for reel2text.

Runs a webhook server that Meta posts to when someone DMs the dedicated
Instagram account. The message text is scanned for a Reel, TikTok or X video link,
the link is transcribed, and the transcript is sent back in the same thread.

    python -m reel2text.inbox --dry-run        # print replies instead of sending
    python -m reel2text.inbox                  # live

Environment:
    IG_APP_SECRET          Meta app secret, used to verify webhook signatures
    IG_WEBHOOK_VERIFY_TOKEN  any random string you also paste into Meta's dashboard
    IG_ACCESS_TOKEN        long-lived Instagram user access token
    IG_API_VERSION         defaults to v23.0

Design notes that matter:
  * Meta retries any webhook it doesn't see a 200 for within a few seconds, so
    the handler acknowledges immediately and transcribes on a worker thread.
  * Replies are capped at 1000 characters by the API — verified against the live
    API, not assumed. A transcript that fits goes as ONE message, broken into
    paragraphs rather than split across messages; only a transcript genuinely over
    the cap spills into a second.
  * One link returns three messages: an acknowledgement, the transcript, then the
    offer of a summary. Saying "summary" summarises the last transcript.
  * Duplicate message ids are dropped — Meta redelivers events.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

URL_RE = re.compile(
    r"https?://(?:(?:www|m|music)\.)?(?:"
    # Instagram: posts, reels, TV, and the /share/ form the app's own share sheet makes
    r"instagram\.com/(?:reel|reels|p|tv|share)/[A-Za-z0-9_/-]+"
    # TikTok: the vt. and vm. shorteners the app's share sheet produces
    r"|(?:vt|vm)\.tiktok\.com/[A-Za-z0-9]+"
    # TikTok: canonical /@user/video/ID and the /t/ short form
    r"|tiktok\.com/[A-Za-z0-9_@./-]+"
    # X / Twitter: a status link, where the video lives in the tweet
    r"|(?:x|twitter)\.com/(?:[A-Za-z0-9_]+|i)/status/[0-9]+"
    # YouTube: watch links, Shorts, live and embed forms, and the youtu.be shortener
    r"|youtube\.com/(?:watch\?[A-Za-z0-9_=&%.-]*v=|shorts/|live/|embed/)[A-Za-z0-9_-]+"
    r"|youtu\.be/[A-Za-z0-9_-]+"
    r")",
    re.IGNORECASE,
)

# Meta's cap is 1000 characters per message. Verified against the live API, which
# rejects 1100 with "(#100) The length of the message sent is over 1,000
# characters". There is no headroom to leave — and the old 950 silently split any
# transcript over 950 into two messages, which is exactly what happened to a
# 962-character one.
MAX_CHARS = 1000
# Sent the moment a link arrives so the wait is never silent — transcribing takes
# one to three minutes.
ACK = "Working on the transcript — I'll send it here shortly."
# Its own final message, so the transcript itself stays clean.
SUMMARY_OFFER = "Reply SUMMARY and I'll send you the key points."
SUMMARY_PHRASES = ("summary", "summarise", "summarize", "tldr", "tl;dr", "recap")
SEEN: dict[str, float] = {}
SEEN_LOCK = threading.Lock()
LEDGER = "_ledger.json"
DELETE_PHRASES = ("delete my data", "delete my info", "remove my data", "forget me")


def _load_ledger(outdir: str) -> dict:
    import json as _json
    from pathlib import Path

    p = Path(outdir) / LEDGER
    if not p.exists():
        return {}
    try:
        return _json.loads(p.read_text())
    except Exception:
        return {}


def _save_ledger(outdir: str, data: dict) -> None:
    import json as _json
    from pathlib import Path

    Path(outdir).mkdir(parents=True, exist_ok=True)
    (Path(outdir) / LEDGER).write_text(_json.dumps(data, indent=2))


def record_use(outdir: str, igsid: str, stems: list[str]) -> None:
    """Remember which transcripts came from whose message, so deletion can work.

    Without this the privacy page's promise is unkeepable: transcripts are saved
    by video id, which cannot be traced back to the person who asked.
    """
    led = _load_ledger(outdir)
    led.setdefault(igsid, [])
    for s in stems:
        if s and s not in led[igsid]:
            led[igsid].append(s)
    _save_ledger(outdir, led)


def delete_user_data(outdir: str, igsid: str) -> int:
    """Delete every stored transcript from this person. Returns files removed."""
    from pathlib import Path

    led = _load_ledger(outdir)
    stems = led.get(igsid, [])
    removed = 0
    for stem in stems:
        for ext in (".txt", ".md", ".json"):
            f = Path(outdir) / f"{stem}{ext}"
            if f.exists():
                f.unlink()
                removed += 1
    led.pop(igsid, None)
    _save_ledger(outdir, led)
    with SEEN_LOCK:
        for k in [k for k, _ in list(SEEN.items())]:
            SEEN.pop(k, None)
    return removed


def is_deletion_request(text: str | None) -> bool:
    t = (text or "").lower()
    return any(p in t for p in DELETE_PHRASES)


def is_summary_request(text: str | None) -> bool:
    """True when the message asks for a summary rather than carrying a link.

    Length-guarded: a real request is a word or two, so a long message that merely
    mentions the word "summary" in passing is not treated as one.
    """
    t = (text or "").strip().lower()
    if not t or len(t) > 60:
        return False
    return any(p in t for p in SUMMARY_PHRASES)


def last_transcript(outdir: str, igsid: str) -> tuple[str, str] | None:
    """(stem, text) of this person's most recent stored transcript, or None.

    Reads the ledger that deletion already maintains, so there is one record of
    what a person has stored rather than two that can drift apart.
    """
    from pathlib import Path

    led = _load_ledger(outdir)
    for stem in reversed(led.get(igsid) or []):
        for ext in (".md", ".txt"):  # .md holds the cleaned prose when there is any
            p = Path(outdir) / f"{stem}{ext}"
            if not p.exists():
                continue
            try:
                body = p.read_text().strip()
            except OSError:
                continue
            if body:
                return stem, body
    return None


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def find_urls(text: str | None) -> list[str]:
    """Every Reel / TikTok / X video link in a message, de-duplicated, order preserved."""
    out: list[str] = []
    for m in URL_RE.finditer(text or ""):
        # One canonical form. The resolver normalises away a trailing slash, so drop
        # it here too — otherwise the same link dedupes as two different URLs.
        url = m.group(0).rstrip("/.,)")
        if url not in out:
            out.append(url)
    return out


def canonical_key(url: str) -> str:
    """The video's identity, not the URL's text.

    The same Reel reaches us as `instagram.com/reel/X` in the message text and
    `instagram.com/share/reel/X` in the shared attachment — different strings for
    one video. Deduping on the string transcribed it twice; dedupe on the post id.
    """
    u = url.lower()
    m = re.search(r"instagram\.com/(?:share/)?(?:reel|reels|p|tv)/([a-z0-9_-]+)", u)
    if m:
        return "ig:" + m.group(1)
    m = re.search(r"tiktok\.com/@[^/]+/video/(\d+)", u)
    if m:
        return "tt:" + m.group(1)
    m = re.search(r"tiktok\.com/(?:t/)?([a-z0-9]+)", u)
    if m:
        return "tt:" + m.group(1)
    m = re.search(r"(?:x|twitter)\.com/(?:[a-z0-9_]+|i)/status/(\d+)", u)
    if m:
        return "x:" + m.group(1)
    m = re.search(
        r"(?:youtube\.com/(?:watch\?[^#]*v=|shorts/|live/|embed/)|youtu\.be/)([a-z0-9_-]+)", u
    )
    if m:
        return "yt:" + m.group(1)
    return "raw:" + u


def find_urls_in_message(msg: dict) -> list[str]:
    """URLs from the message text AND from shared attachments.

    Sharing a Reel into a DM sends an *attachment*, not a text URL — the link
    arrives in attachments[].payload.url. Reading only message.text misses the
    single most natural way someone sends a Reel to a bot, which is exactly how
    the first real attempt here failed.
    """
    candidates = [msg.get("text") or ""]
    for att in msg.get("attachments") or []:
        payload = att.get("payload") or {}
        for key in ("url", "story_url", "media_url", "target_url", "src"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                candidates.append(value)

    urls: list[str] = []
    seen: set[str] = set()
    for chunk in candidates:
        for url in find_urls(chunk):
            key = canonical_key(url)
            if key not in seen:  # same video under two different URLs counts once
                seen.add(key)
                urls.append(url)
    return urls


def seen_before(mid: str) -> bool:
    """Meta redelivers webhooks; never answer the same message twice."""
    if not mid:
        return False
    now = time.time()
    with SEEN_LOCK:
        for k in [k for k, t in SEEN.items() if now - t > 86400]:
            SEEN.pop(k, None)
        if mid in SEEN:
            return True
        SEEN[mid] = now
    return False


def verify_signature(secret: str, body: bytes, header: str | None) -> bool:
    if not secret:
        return True  # dev mode with no secret configured
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


def transcribe(urls: list[str], outdir: str) -> list[dict]:
    """Shell out to the same engine the CLI uses. One process per batch."""
    cmd = [sys.executable, "-m", "reel2text.cli", "--json", "--clean", "--out", outdir, *urls]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if p.returncode != 0:
        log(f"engine failed: {p.stderr.strip()[:300]}")
        return []
    records = []
    for block in re.findall(r"^\{(?:.|\n)*?^\}$", p.stdout, re.MULTILINE):
        try:
            records.append(json.loads(block))
        except json.JSONDecodeError:
            continue
    return records


def compose_replies(records: list[dict]) -> list[str]:
    """The transcript, then the summary offer as its own final message."""
    if not records:
        return ["Couldn't transcribe that one — the link may be private or the video has no speech."]

    messages: list[str] = []
    transcribed = False
    for rec in records:
        if rec.get("quality") == "no_speech":
            messages.append("That one has no speech in it — looks like music or text only, so there's nothing to transcribe.")
            continue
        body = rec.get("polished") or rec.get("text") or ""
        if not body:
            messages.append("That one came back empty — try it again and I'll re-run it.")
            continue
        prefix = "⚠️ low confidence, likely music — here's what it caught:\n\n" if rec.get("quality") == "low_confidence" else ""
        transcribed = True
        # Paragraphs, not extra messages: one transcript is one message unless it
        # genuinely cannot fit under the API's cap.
        messages.extend(chunk_text(prefix + to_paragraphs(body), MAX_CHARS))

    if transcribed:
        messages.append(SUMMARY_OFFER)  # its own final message
    return messages


def compose_summary(outdir: str, igsid: str) -> list[str]:
    """Summarise this person's most recent transcript, on request."""
    found = last_transcript(outdir, igsid)
    if not found:
        return ["I've not got a transcript from you yet — send me an Instagram Reel, TikTok, X or YouTube link first."]

    stem, body = found
    from reel2text.cli import summarise  # lazy: keeps server start-up off the engine

    log(f"summarising {stem} for {igsid}")
    summary = summarise(body, title=stem)
    if not summary:
        return ["I couldn't put a summary together just now — give it another go in a moment."]
    return chunk_text(summary, MAX_CHARS)


def to_paragraphs(text: str, per_para: int = 3) -> str:
    """Group sentences into short paragraphs.

    A transcript as one wall of text is hard to read, and the right fix is
    paragraphs — not extra DM messages.
    """
    text = (text or "").strip()
    if not text or "\n\n" in text:  # the clean-up step already paragraph-breaks it
        return text
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return "\n\n".join(
        " ".join(sentences[i:i + per_para]) for i in range(0, len(sentences), per_para)
    )


def _slice_block(block: str, limit: int) -> list[str]:
    """One paragraph too long to send whole: cut on sentences, hard-cutting a run
    that has no sentence break at all."""
    out: list[str] = []
    cur = ""
    for sentence in re.split(r"(?<=[.!?])\s+", block):
        while len(sentence) > limit:
            out.append(sentence[:limit])
            sentence = sentence[limit:]
        if not cur:
            cur = sentence
        elif len(cur) + 1 + len(sentence) <= limit:
            cur = f"{cur} {sentence}"
        else:
            out.append(cur)
            cur = sentence
    if cur:
        out.append(cur)
    return [piece for piece in out if piece]


def chunk_text(text: str, limit: int) -> list[str]:
    """Split under `limit`, preferring paragraph breaks, then sentence breaks.

    Only a transcript that genuinely cannot fit is ever split — see MAX_CHARS.
    """
    text = text or ""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    cur = ""
    for para in [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]:
        pieces = [para] if len(para) <= limit else _slice_block(para, limit)
        for piece in pieces:
            joined = f"{cur}\n\n{piece}" if cur else piece
            if len(joined) <= limit:
                cur = joined
            else:
                if cur:
                    chunks.append(cur)
                cur = piece
    if cur:
        chunks.append(cur)
    return chunks


def send_message(igsid: str, text: str, cfg: dict) -> bool:
    """Send a DM.

    Host and recipient differ by API setup. On the Instagram API with Unified
    Login (what this app uses) the host is graph.facebook.com and you address the
    Instagram professional account by its numeric ID — `/me` there means the
    business integration system user, not the Instagram account, so it will not
    work. On the legacy Instagram Login route it is graph.instagram.com with /me.
    """
    body = json.dumps({"recipient": {"id": igsid}, "message": {"text": text}}).encode()
    url = (
        f"https://{cfg['host']}/{cfg['version']}/{cfg['user_id']}/messages"
        f"?access_token={urllib.parse.quote(cfg['token'])}"
    )
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return 200 <= r.status < 300
    except Exception as e:
        detail = ""
        reader = getattr(e, "read", None)  # HTTPError carries the API's own message
        if callable(reader):
            try:
                detail = reader()[:300].decode()
            except Exception:
                pass
        log(f"send failed: {type(e).__name__}: {e} {detail}")
        return False


def worker(jobs: "queue.Queue", cfg: dict) -> None:
    while True:
        igsid, urls, mid = jobs.get()
        try:
            started = time.time()
            if urls is None:
                replies = compose_summary(cfg["outdir"], igsid)
            else:
                log(f"transcribing {len(urls)} link(s) for {igsid}")
                records = transcribe(urls, cfg["outdir"])
                stems = [f"{r.get('platform')}-{r.get('id')}" for r in records if r.get("id")]
                if stems:
                    record_use(cfg["outdir"], igsid, stems)
                replies = compose_replies(records)
            for msg in replies:
                if cfg["dry_run"]:
                    log(f"DRY RUN → {igsid}:\n{msg}\n")
                else:
                    send_message(igsid, msg, cfg)
            log(f"done in {time.time() - started:.0f}s ({len(replies)} message(s))")
        except Exception as e:
            log(f"job failed: {type(e).__name__}: {e}")
        finally:
            jobs.task_done()


def make_handler(cfg: dict, jobs: "queue.Queue"):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):  # keep the log clean
            pass

        def _reply(self, code: int, body: bytes = b"", ctype: str = "text/plain") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self):
            """Meta's one-time webhook verification handshake."""
            parsed = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(parsed.query)
            mode = (q.get("hub.mode") or [""])[0]
            token = (q.get("hub.verify_token") or [""])[0]
            challenge = (q.get("hub.challenge") or [""])[0]
            if mode == "subscribe" and token == cfg["verify_token"] and challenge:
                log("webhook verified")
                self._reply(200, challenge.encode())
            else:
                log("webhook verification failed")
                self._reply(403)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length)
            if not verify_signature(cfg["secret"], body, self.headers.get("X-Hub-Signature-256")):
                log("bad signature")
                self._reply(403)
                return

            # Log every authenticated arrival. Without this, a payload we cannot
            # parse leaves no trace at all and "arrived and was ignored" is
            # indistinguishable from "never arrived" — which is exactly the
            # ambiguity Meta's own Test button creates, since a test payload uses
            # a different envelope ({"sample": {...}}) from a real event.
            log(f"webhook POST received ({len(body)} bytes)")

            # Acknowledge first — Meta retries anything slow, and transcription is slow.
            self._reply(200, b"EVENT_RECEIVED")

            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                log("  payload was not valid JSON")
                return

            entries = payload.get("entry") or []
            msg_count = sum(len(e.get("messaging") or []) for e in entries)
            log(f"  shape: keys={list(payload)} entries={len(entries)} messaging_events={msg_count}")
            if not entries:
                log("  no 'entry' key — Meta's Test button sends a different envelope "
                    "from a real message event. Nothing to do.")
                return

            for entry in entries:
                for event in entry.get("messaging") or []:
                    msg = event.get("message") or {}
                    if msg.get("is_echo"):
                        continue
                    igsid = (event.get("sender") or {}).get("id")
                    mid = msg.get("mid") or ""
                    text = msg.get("text") or ""
                    if not igsid:
                        continue
                    if seen_before(mid):
                        log(f"duplicate mid {mid}, ignoring")
                        continue

                    # Deletion request — handles the promise on the data-deletion page.
                    if is_deletion_request(text):
                        n = delete_user_data(cfg["outdir"], igsid)
                        log(f"deletion request from {igsid}: {n} file(s) removed")
                        done = (
                            "Done — everything stored from you has been deleted."
                            if n
                            else "Nothing was stored for you, so there was nothing to delete."
                        )
                        if cfg["dry_run"]:
                            log(f"DRY RUN → {igsid}: {done}")
                        else:
                            send_message(igsid, done, cfg)
                        continue

                    urls = find_urls_in_message(msg)
                    if not urls:
                        # A link and a summary request are mutually exclusive — a
                        # message carrying a link is a transcribe request.
                        if is_summary_request(text):
                            jobs.put((igsid, None, mid))
                            continue
                        atts = [a.get("type") for a in (msg.get("attachments") or [])]
                        detail = f" (attachments: {atts})" if atts else " (text only)"
                        log(f"no link in message from {igsid}{detail}")
                        if atts and not text:
                            log("  unhandled attachment type — if this is a shared Reel, the URL "
                                "is under a payload key we do not read yet")
                        hello = ("Send me an Instagram Reel, TikTok, X or YouTube link and I'll send the transcript "
                                 "back here. Say SUMMARY afterwards for the key points.")
                        if cfg["dry_run"]:
                            log(f"DRY RUN → {igsid}: {hello}")
                        else:
                            send_message(igsid, hello, cfg)
                        continue
                    # Acknowledge straight away — transcribing takes one to three
                    # minutes, and silence reads as broken. One link returns three
                    # messages: this, the transcript, then the summary offer.
                    if cfg["dry_run"]:
                        log(f"DRY RUN ack → {igsid}: {ACK}")
                    else:
                        send_message(igsid, ACK, cfg)
                    jobs.put((igsid, urls, mid))

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Instagram DM inbox for reel2text")
    ap.add_argument("--port", type=int, default=int(os.environ.get("IG_PORT", "8089")))
    ap.add_argument("--out", default=os.environ.get("REEL2TEXT_OUT", "transcripts"))
    ap.add_argument("--dry-run", action="store_true", help="print replies instead of sending them")
    a = ap.parse_args()

    # A placeholder is not a secret. The template ships with PASTE_..._HERE in
    # this slot, and treating that as a real value made the server HMAC every
    # incoming webhook against the literal placeholder text — rejecting all of
    # them with 403 while looking configured. Anything PASTE_* is "unset".
    raw_secret = os.environ.get("IG_APP_SECRET", "")
    secret = "" if (not raw_secret or raw_secret.upper().startswith("PASTE_")) else raw_secret

    cfg = {
        "secret": secret,
        "verify_token": os.environ.get("IG_WEBHOOK_VERIFY_TOKEN", "reel2text"),
        "token": os.environ.get("IG_ACCESS_TOKEN", ""),
        "version": os.environ.get("IG_API_VERSION", "v23.0"),
        # Unified Login: graph.facebook.com + the numeric Instagram account ID.
        # Legacy Instagram Login would be graph.instagram.com + "me".
        "host": os.environ.get("IG_API_HOST", "graph.facebook.com"),
        "user_id": os.environ.get("IG_USER_ID", ""),
        "outdir": a.out,
        "dry_run": a.dry_run,
    }
    if not cfg["dry_run"]:
        missing = [k for k in ("token", "user_id") if not cfg[k]]
        if missing:
            names = {"token": "IG_ACCESS_TOKEN", "user_id": "IG_USER_ID"}
            print(
                "error: missing " + ", ".join(names[m] for m in missing)
                + " (or pass --dry-run)",
                file=sys.stderr,
            )
            raise SystemExit(1)

    jobs: "queue.Queue" = queue.Queue()
    for _ in range(1):  # one worker: whisper already saturates the CPU
        threading.Thread(target=worker, args=(jobs, cfg), daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(cfg, jobs))
    log(f"listening on :{a.port}{' (dry run)' if cfg['dry_run'] else ''}")
    if cfg["secret"]:
        log("webhook signatures: verified against the configured app secret")
    else:
        log("WARNING: no app secret set — webhook signatures are NOT verified. "
            "Any request to this URL will be processed. Set IG_APP_SECRET.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("stopping")


if __name__ == "__main__":
    main()
