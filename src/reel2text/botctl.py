"""Start, stop and check the reel2text Instagram inbox.

    python -m reel2text.botctl start
    python -m reel2text.botctl stop
    python -m reel2text.botctl status

Stopping costs nothing but the messages sent while it is down — Meta retries for
a few minutes and then gives up on them for good.

The trap this exists to catch: a Cloudflare *quick* tunnel is handed a NEW random
hostname every time it starts. Meta carries on posting webhooks to the old one, so
the bot looks perfectly healthy while receiving nothing at all, with no error
anywhere. Every command here therefore compares the live hostname against the
callback URL Meta actually holds, and shouts when they differ.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_ENV = "/opt/data/.env.instagram"
DEFAULT_RUN_DIR = "/opt/data/logs/reel2text"
TUNNEL_RE = __import__("re").compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def log(msg: str) -> None:
    print(msg, flush=True)


def read_env() -> dict:
    """Credentials from the env file. Values are never printed."""
    path = Path(os.environ.get("IG_ENV", DEFAULT_ENV))
    out: dict = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    out.update({k: v for k, v in os.environ.items() if k.startswith(("IG_", "REEL2TEXT_"))})
    return out


def run_dir() -> Path:
    d = Path(os.environ.get("REEL2TEXT_RUN_DIR", DEFAULT_RUN_DIR))
    d.mkdir(parents=True, exist_ok=True)
    return d


def state_path() -> Path:
    return run_dir() / "bot_state.json"


def load_state() -> dict:
    p = state_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def save_state(state: dict) -> None:
    state_path().write_text(json.dumps(state, indent=2))


def alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (TypeError, ValueError, ProcessLookupError, PermissionError):
        return False


def tail(path: Path, lines: int = 12) -> str:
    try:
        return "\n".join(path.read_text().splitlines()[-lines:])
    except Exception:
        return "(no log)"


def wait_for_tunnel_url(logfile: Path, timeout: int = 60) -> str:
    """cloudflared prints its assigned hostname to the log; wait for it."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            m = TUNNEL_RE.search(logfile.read_text())
            if m:
                return m.group(0)
        except FileNotFoundError:
            pass
        time.sleep(1)
    return ""


def current_subscription(env: dict) -> tuple[str, list[str], str]:
    """(callback_url, field_names, note) that Meta holds for the instagram object."""
    app_id = env.get("IG_APP_ID", "")
    secret = env.get("IG_APP_SECRET", "")
    version = env.get("IG_API_VERSION", "v23.0")
    if not app_id or not secret or secret.upper().startswith("PASTE_"):
        return "", [], "app id or secret not set — cannot check what Meta holds"
    url = (
        f"https://graph.facebook.com/{version}/{app_id}/subscriptions"
        f"?access_token={urllib.parse.quote(f'{app_id}|{secret}', safe='')}"
    )
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
    except Exception as e:
        return "", [], f"could not read Meta's config ({type(e).__name__})"
    for entry in data.get("data") or []:
        if entry.get("object") == "instagram":
            fields = [f["name"] for f in (entry.get("fields") or []) if f.get("name")]
            return entry.get("callback_url") or "", fields, "ok"
    return "", [], "no instagram subscription on this app"


def register_callback(env: dict, base_url: str, fields: list[str]) -> tuple[bool, str]:
    """Point Meta's webhook at this tunnel.

    A quick tunnel is given a new random hostname on every start, so without this
    the bot would come up healthy and receive nothing until someone pasted the new
    URL into Meta's dashboard by hand. The field list is read back from Meta first
    and posted back unchanged, so re-pointing the URL never disturbs which events
    are subscribed.
    """
    app_id = env.get("IG_APP_ID", "")
    secret = env.get("IG_APP_SECRET", "")
    version = env.get("IG_API_VERSION", "v23.0")
    verify = env.get("IG_WEBHOOK_VERIFY_TOKEN", "")
    if not (app_id and secret and verify):
        return False, "app id, secret or verify token missing"
    payload = urllib.parse.urlencode(
        {
            "object": "instagram",
            "callback_url": f"{base_url}/webhook",
            "verify_token": verify,
            "fields": ",".join(fields or ["messages"]),
            "access_token": f"{app_id}|{secret}",
        }
    ).encode()
    req = urllib.request.Request(
        f"https://graph.facebook.com/{version}/{app_id}/subscriptions", data=payload
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return 200 <= r.status < 300, r.read()[:200].decode() or "ok"
    except Exception as e:
        detail = ""
        reader = getattr(e, "read", None)
        if callable(reader):
            try:
                detail = reader()[:250].decode()
            except Exception:
                pass
        return False, f"{type(e).__name__}: {e} {detail}"


def endpoint_ok(env: dict, base_url: str) -> bool:
    verify = env.get("IG_WEBHOOK_VERIFY_TOKEN", "")
    url = f"{base_url}/webhook?hub.mode=subscribe&hub.verify_token={urllib.parse.quote(verify)}&hub.challenge=ping"
    try:
        with urllib.request.urlopen(url, timeout=25) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def wait_for_endpoint(env: dict, base_url: str, timeout: int = 60) -> bool:
    """Retry the endpoint check.

    cloudflared prints its assigned hostname before the tunnel is actually serving
    traffic, so a single immediate check races and fails — which then aborts the
    start before Meta is re-pointed, leaving the bot aimed at a dead address.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if endpoint_ok(env, base_url):
            return True
        time.sleep(2)
    return False


def cmd_start(env: dict) -> int:
    state = load_state()
    if alive(state.get("inbox_pid")) and alive(state.get("tunnel_pid")):
        log(f"already running (inbox {state['inbox_pid']}, tunnel {state['tunnel_pid']})")
        # Re-point Meta anyway. The URL is the thing that goes stale, so re-running
        # start has to be a safe way to repair that, not a no-op.
        if state.get("url"):
            _, fields, _ = current_subscription(env)
            ok, note = register_callback(env, state["url"], fields)
            log(f"meta:    {'re-pointed to this tunnel' if ok else 'could NOT re-point — ' + note}")
        return cmd_status(env)

    rd, src = run_dir(), Path(__file__).resolve().parent.parent
    port = os.environ.get("IG_PORT", "8089")
    out = os.environ.get("REEL2TEXT_OUT", "/opt/data/transcripts")
    inbox_log, tunnel_log = rd / "inbox.log", rd / "tunnel.log"

    log("starting inbox...")
    with inbox_log.open("w") as fh:
        inbox = subprocess.Popen(
            [sys.executable, "-m", "reel2text.inbox", "--port", port, "--out", out],
            stdout=fh, stderr=subprocess.STDOUT,
            cwd=str(src.parent), env={**os.environ, "PYTHONPATH": str(src)},
            start_new_session=True,
        )

    log("starting tunnel...")
    with tunnel_log.open("w") as fh:
        tunnel = subprocess.Popen(
            ["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
            stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
        )

    url = wait_for_tunnel_url(tunnel_log)
    if not url:
        log("tunnel did not report a hostname within 60s:")
        log(tail(tunnel_log))
        return 1

    state = {"inbox_pid": inbox.pid, "tunnel_pid": tunnel.pid, "url": url,
             "port": port, "out": out, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    save_state(state)
    log(f"inbox pid {inbox.pid}, tunnel pid {tunnel.pid}")
    log(f"public URL {url}")

    if not wait_for_endpoint(env, url, timeout=180):
        log("")
        log("note: the tunnel is not serving yet. A brand-new trycloudflare hostname")
        log("      can take a couple of minutes to become reachable — this is normal.")
        log("      Pointing Meta here regardless; it retries, and `status` will confirm.")

    # Re-point Meta at this hostname. Every start is given a new one, and this is
    # what stops the bot from coming up healthy and silently listening to nobody.
    _, fields, _ = current_subscription(env)
    ok, note = register_callback(env, url, fields)
    log(f"meta:    {'re-pointed to this tunnel automatically' if ok else 'could NOT re-point — ' + note}")
    return cmd_status(env)


def cmd_stop(env: dict) -> int:
    state = load_state()
    if not state:
        log("not running (no state file)")
        return 0
    for key in ("inbox_pid", "tunnel_pid"):
        label = key.replace("_pid", "")
        raw = state.get(key)
        if not isinstance(raw, int):
            log(f"{label} was not running")
            continue
        pid = raw
        if not alive(pid):
            log(f"{label} was not running")
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            log(f"stopped {label} (pid {pid})")
        except Exception as e:
            log(f"could not stop {label}: {e}")
    state_path().unlink(missing_ok=True)
    log("bot is down. Messages sent while it is down are lost for good.")
    log("Run `reel2text-bot start` when you want it again.")
    return 0


def cmd_status(env: dict) -> int:
    state = load_state()
    inbox_up = alive(state.get("inbox_pid"))
    tunnel_up = alive(state.get("tunnel_pid"))
    log(f"inbox:   {'RUNNING' if inbox_up else 'stopped'}  pid {state.get('inbox_pid', '-')}")
    log(f"tunnel:  {'RUNNING' if tunnel_up else 'stopped'}  pid {state.get('tunnel_pid', '-')}")
    if not (inbox_up and tunnel_up):
        log("state:   DOWN — no messages will arrive")
        return 1

    url = state.get("url", "")
    log(f"url:     {url}")
    log(f"endpoint: {'reachable' if endpoint_ok(env, url) else 'NOT REACHABLE'}")

    configured, fields, note = current_subscription(env)
    if configured:
        log(f"meta:    {configured}")
        log(f"fields:  {', '.join(fields) if fields else '(none)'}")
        if configured.rstrip("/") != f"{url}/webhook".rstrip("/"):
            log("")
            log("  !! MISMATCH — Meta is posting to a different address, so the bot")
            log("     will look healthy and receive nothing. Restart gave this tunnel a")
            log("     new hostname. Update Meta's webhook callback URL to:")
            log(f"       {url}/webhook")
            return 2
        log("state:   UP — Meta's callback matches this tunnel")
    else:
        log(f"meta:    unchecked — {note}")
        log("state:   UP (could not verify Meta's side)")
    return 0


def main() -> int:
    action = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()
    env = read_env()
    if action == "start":
        return cmd_start(env)
    if action == "stop":
        return cmd_stop(env)
    if action == "status":
        return cmd_status(env)
    log(f"unknown action '{action}' — use start, stop or status")
    return 64


if __name__ == "__main__":
    raise SystemExit(main())
