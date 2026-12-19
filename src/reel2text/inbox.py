"""Instagram DM inbox for reel2text.

Runs a webhook server that Meta posts to when someone DMs the dedicated
Instagram account. The message text is scanned for a Reel or TikTok link,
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
  * Replies are capped at 1000 characters by the API; long transcripts are
    chunked into consecutive messages.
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
    r"https?://(?:www\.)?(?:instagram\.com/(?:reel|reels|p)/[A-Za-z0-9_-]+|tiktok\.com/@[^\s/]+/video/\d+|vm\.tiktok\.com/[A-Za-z0-9]+)",
    re.IGNORECASE,
)

MAX_CHARS = 950  # API limit is 1000; leave headroom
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


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def find_urls(text: str | None) -> list[str]:
    """Every Reel / TikTok link in a message, de-duplicated, order preserved."""
    out: list[str] = []
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,)")
        if url not in out:
            out.append(url)
    return out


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
    """Turn engine records into chat messages, chunked under the API limit."""
    if not records:
        return ["Couldn't transcribe that one — the link may be private or the video has no speech."]

    messages: list[str] = []
    for rec in records:
        if rec.get("quality") == "no_speech":
            messages.append("That one has no speech in it — looks like music or text only, so there's nothing to transcribe.")
            continue
        body = rec.get("polished") or rec.get("text") or ""
        if not body:
            messages.append("That one came back empty — try it again and I'll re-run it.")
            continue
        prefix = "⚠️ low confidence, likely music — here's what it caught:\n\n" if rec.get("quality") == "low_confidence" else ""
        full = prefix + body
        for chunk in chunk_text(full, MAX_CHARS):
            messages.append(chunk)
    return messages


def chunk_text(text: str, limit: int) -> list[str]:
    """Split on sentence boundaries where possible, never mid-word."""
    if len(text) <= limit:
        return [text]
    chunks, cur = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > limit:
            head, sentence = sentence[:limit], sentence[limit:]
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(head)
        if len(cur) + len(sentence) + 1 > limit:
            chunks.append(cur)
            cur = sentence
        else:
            cur = f"{cur} {sentence}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def send_message(igsid: str, text: str, token: str, version: str) -> bool:
    body = json.dumps({"recipient": {"id": igsid}, "message": {"text": text}}).encode()
    url = f"https://graph.instagram.com/{version}/me/messages?access_token={urllib.parse.quote(token)}"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return 200 <= r.status < 300
    except Exception as e:
        log(f"send failed: {type(e).__name__}: {getattr(e, 'read', lambda: b'')()[:200]!r}")
        return False


def worker(jobs: "queue.Queue", cfg: dict) -> None:
    while True:
        igsid, urls, mid = jobs.get()
        try:
            log(f"transcribing {len(urls)} link(s) for {igsid}")
            started = time.time()
            records = transcribe(urls, cfg["outdir"])
            stems = [f"{r.get('platform')}-{r.get('id')}" for r in records if r.get("id")]
            if stems:
                record_use(cfg["outdir"], igsid, stems)
            replies = compose_replies(records)
            for msg in replies:
                if cfg["dry_run"]:
                    log(f"DRY RUN → {igsid}:\n{msg}\n")
                else:
                    send_message(igsid, msg, cfg["token"], cfg["version"])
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

            # Acknowledge first — Meta retries anything slow, and transcription is slow.
            self._reply(200, b"EVENT_RECEIVED")

            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                return

            for entry in payload.get("entry") or []:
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
                            send_message(igsid, done, cfg["token"], cfg["version"])
                        continue

                    urls = find_urls(text)
                    if not urls:
                        log(f"no link in message from {igsid}")
                        hello = "Send me an Instagram Reel or TikTok link and I'll send the transcript back here."
                        if cfg["dry_run"]:
                            log(f"DRY RUN → {igsid}: {hello}")
                        else:
                            send_message(igsid, hello, cfg["token"], cfg["version"])
                        continue
                    jobs.put((igsid, urls, mid))
                    ack = "On it — give me a minute."
                    if cfg["dry_run"]:
                        log(f"DRY RUN ack → {igsid}: {ack}")
                    else:
                        send_message(igsid, ack, cfg["token"], cfg["version"])

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Instagram DM inbox for reel2text")
    ap.add_argument("--port", type=int, default=int(os.environ.get("IG_PORT", "8089")))
    ap.add_argument("--out", default=os.environ.get("REEL2TEXT_OUT", "transcripts"))
    ap.add_argument("--dry-run", action="store_true", help="print replies instead of sending them")
    a = ap.parse_args()

    cfg = {
        "secret": os.environ.get("IG_APP_SECRET", ""),
        "verify_token": os.environ.get("IG_WEBHOOK_VERIFY_TOKEN", "reel2text"),
        "token": os.environ.get("IG_ACCESS_TOKEN", ""),
        "version": os.environ.get("IG_API_VERSION", "v23.0"),
        "outdir": a.out,
        "dry_run": a.dry_run,
    }
    if not cfg["dry_run"] and not cfg["token"]:
        print("error: IG_ACCESS_TOKEN is required unless --dry-run", file=sys.stderr)
        raise SystemExit(1)

    jobs: "queue.Queue" = queue.Queue()
    for _ in range(1):  # one worker: whisper already saturates the CPU
        threading.Thread(target=worker, args=(jobs, cfg), daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(cfg, jobs))
    log(f"listening on :{a.port}{' (dry run)' if cfg['dry_run'] else ''}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("stopping")


if __name__ == "__main__":
    main()
