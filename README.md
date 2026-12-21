<div align="center">
  <img src="brand/approved/app-icon.svg" alt="reel2text icon" width="112">
  <br><br>
  <img src="assets/banner.svg" alt="reel2text — send a Reel to your account, the words come back in the chat" width="100%">

  <br>

  [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#requirements)
  [![No API key needed](https://img.shields.io/badge/API%20key-not%20needed-58A6FF?style=flat-square)](#requirements)
  [![Runs on CPU](https://img.shields.io/badge/GPU-not%20required-D2A8FF?style=flat-square)](#benchmarks)
  [![No signup](https://img.shields.io/badge/signup-not%20needed-D29922?style=flat-square)](#requirements)
  [![Release](https://img.shields.io/github/v/release/samuelaberenika/reel2text?style=flat-square&color=2EA043)](https://github.com/samuelaberenika/reel2text/releases)

  <br>

  **Send a Reel to your account. The words come back in the chat.**
  <br>
  No transcript site, no copied links, no waiting room, no signup.
</div>

---

## Send it a Reel. Get the words back.

You have a dedicated Instagram account for this. You **share a Reel to it** — Instagram's share
button, no link to copy — and the words come back in the same thread:

> **you** · *[shared a Reel]*
>
> **the account** · Working on the transcript — I'll send it here shortly.
>
> **the account** · Most beginner websites fail not because of bad design, but because there's no
> layout strategy. I've seen this a lot: elements just floating around the page, no alignment, no
> layout, just random placement…
>
> **the account** · Reply SUMMARY and I'll send you the key points.

Reply `SUMMARY` when you want the short version, and you get the gist followed by the specifics:

> **you** · summary
>
> **the account** · The video argues that layout — not visual polish — is what separates amateur
> sites from professional ones, and that reading real sites beats watching tutorials.
>
> - Elements floating with no alignment usually means there is no underlying grid.
> - Right-click → **Inspect** on a site you admire, and read its structure rather than copying it.
> - Study spacing, padding and containers; notice how sections wrap inside one another.
> - Learn the layout basics *before* opening a design tool.

Three messages: an acknowledgement, one transcript, one offer. Nothing else.

### What makes it painless

- **Share, don't copy.** The share sheet is enough — a Reel arrives as an attachment rather than a
  URL, and that is read properly. Pasting a link works too.
- **One message, not five.** The transcript comes back as a **single** message broken into
  paragraphs. Only a transcript longer than the platform's 1000-character cap continues into a
  second message, and it does that on paragraph boundaries.
- **A summary on request.** `SUMMARY` returns a short prose gist plus bullets — the tool names,
  techniques and numbers the speaker actually gave.
- **Works on TikTok links too.** Paste a TikTok link into the same DM; the account is one inbox for
  both (see [On TikTok DMs](#on-tiktok-dms) for why that has to be the arrangement).
- **Nothing leaves your machine** except the optional cleanup pass. Transcription is local.

---

## The problem

You save a Reel because it has something worth keeping. Then getting the words out of it turns into a five-step slog across three websites.

| | The usual way | With `reel2text` |
|---|---|---|
| **1** | Copy the Reel link | Share the Reel to your account |
| **2** | Find a transcript site that supports Instagram | |
| **3** | Paste the link, hit *generate* | |
| **4** | Wait through a queue, dismiss an ad, hit the character cap | |
| **5** | Copy the text out and paste it wherever you actually wanted it | |
| **6** | | The transcript lands in the thread you sent it from |
| **Cost** | Free tier limits, then a subscription | £0 |

## Where it came from

> I had an issue this week which led me to build a tool called `reel2text`: I want to send Reels or TikToks to an account and get the transcript back, all in the chat, without needing another website tool. That's how most of my projects start. If something annoys me, I build the fix.

## Three ways in

**The dedicated Instagram account (what it's for).** Share a Reel to it from your phone and the words come back in the thread. No clipboard, no second site, no copying anything into a chatbot.

**Any chat the assistant is in.** Send the link to an assistant that has this installed — Telegram, Discord, the desktop app — and the transcript returns in the same thread.

**The command line (what's underneath).** The engine is one command, and it's what both of the above are calling.

```console
$ reel2text https://www.instagram.com/reel/DMm0wR1Nyff/ --clean
```

## Real output

Transcribed from a 59-second design Reel, 179 words, on a 1-core CPU. Cleanup pass applied:

> Most beginner websites fail not because of bad design, but because there's no layout strategy. I've seen this a lot: elements just floating around the page, no alignment, no layout, just random placement. If that's you, here's a small tip that helped me get better.
>
> Start inspecting real websites. Go to your favorite website, right-click, and go to Inspect. Just observe how things are structured, how things are aligned, the spacing, and all the other things. Where's the header placed? Look at spacing, padding, containers, and how the sections are wrapped inside one another. This teaches you more than any tutorial sometimes.
>
> Before jumping into design tools, study the structure. Understand the basics of layout, spacing, and alignment. It will make your websites feel tight, clean, and intentional.

Full file: [`examples/sample-transcript.md`](examples/sample-transcript.md)

## How it works

```mermaid
flowchart LR
    A["Reel shared to your account<br/><small>or a link pasted into any chat</small>"] --> W["webhook server<br/><small>HMAC signature verified</small>"]
    W --> B["yt-dlp<br/><small>audio track only</small>"]
    B --> C["ffmpeg<br/><small>16 kHz mono WAV</small>"]
    C --> D["faster-whisper<br/><small>small.en, CPU, int8</small>"]
    D --> E{"confidence<br/>check"}
    E -->|"avg_logprob &gt; -0.45"| F["Transcript"]
    E -->|"likely music only"| G["Flagged, not guessed"]
    F --> H["Optional LLM cleanup<br/><small>fixes misheard words</small>"]
    H --> I["Back in the same thread<br/><small>one message, in paragraphs</small>"]
    I --> J["Reply SUMMARY<br/><small>gist, then bullets</small>"]
    F --> K[".txt &nbsp; raw, words as spoken"]
    F --> L[".json &nbsp; timestamps + metadata"]
    H --> M[".md &nbsp; clean prose"]

    classDef step fill:#161B22,stroke:#30363D,color:#E6EDF3
    classDef out fill:#0D2818,stroke:#2EA043,color:#E6EDF3
    classDef warn fill:#2D1618,stroke:#F85149,color:#E6EDF3
    class A,W,B,C,D,H step
    class F,I,J,K,L,M out
    class G warn
```

## Install

Two dependencies, then the tool itself.

```bash
# 1. ffmpeg + yt-dlp
brew install ffmpeg yt-dlp          # macOS
# sudo apt install ffmpeg && pipx install yt-dlp   # Debian / Ubuntu

# 2. reel2text
uv tool install git+https://github.com/samuelaberenika/reel2text
# or: pipx install git+https://github.com/samuelaberenika/reel2text
```

From a clone instead:

```bash
git clone https://github.com/samuelaberenika/reel2text
cd reel2text
uv venv && uv pip install -e .
```

## Usage

```bash
reel2text <url> [more urls...] [options]
```

| Flag | What it does |
|---|---|
| `--clean` | Send the transcript through an LLM to fix misheard words and return clean prose |
| `--model NAME` | Whisper model — `base.en` (fastest), `small.en` (default), `medium.en`, `large-v3` |
| `--language LANG` | Spoken language, or `auto` to detect (default `en`) |
| `--out DIR` | Where transcripts are written (default `~/.local/share/reel2text`) |
| `--json` | Print the full record — timestamps, confidence, metadata — instead of the text |
| `--video` | Download the video file (mp4, up to 1080p) instead of transcribing |
| `--audio` | Download the audio track as an mp3 instead of transcribing |
| `--thumbnail` | Download the cover image as a jpg |
| `--cookies-from-browser BROWSER` | For private or age-gated posts (`chrome`, `firefox`, `safari`, …) |

### Download the video, the audio or the thumbnail

The same link can give you the media instead of the words: `--video` saves the mp4,
`--audio` saves an mp3, `--thumbnail` saves the cover image, and the flags combine freely
(`--video --audio --thumbnail`). No transcription runs, so it takes seconds rather than a
minute. Works on Instagram Reels, TikToks, X videos and YouTube videos or Shorts.

```console
$ reel2text https://www.instagram.com/reel/DMm0wR1Nyff/ --video
$ reel2text https://www.tiktok.com/@uiux.with.rasindu/video/7568143614887382279 --audio
$ reel2text https://x.com/ycombinator/status/2113284245657735464 --video
$ reel2text https://www.youtube.com/watch?v=dQw4w9WgXcQ --audio
$ reel2text https://www.youtube.com/shorts/dQw4w9WgXcQ --thumbnail
```

YouTube covers are fetched straight from `i.ytimg.com` at the best size that exists
(1280×720, 640×480, 480×360, 320×180), so `--thumbnail` works even when YouTube's bot check
blocks metadata. Other platforms' covers come through yt-dlp.

```
─── Video by uiux.asim (0s) ───
video: ~/.local/share/reel2text/instagram-DMm0wR1Nyff.mp4  (7.5 MB)
```

Files use the same `<platform>-<id>` name as transcripts (`instagram-…`, `tiktok-…`,
`x-…`, `youtube-…`), so `--video --audio --thumbnail` gives you a matched set. With `--json`
the record carries a `files` object: `{"video": "/path/x-1.mp4", "audio": "/path/x-1.mp3", "thumbnail": "/path/x-1.jpg"}`.

Transcripts save three ways, so nothing is lost and nothing is guessed at:

| File | Contents |
|---|---|
| `<platform>-<id>.txt` | The transcript, exactly as spoken |
| `<platform>-<id>.md` | Cleaned prose — written only when `--clean` succeeds |
| `<platform>-<id>.json` | Full record: title, uploader, duration, confidence, per-segment timestamps |

## Requirements

| | Needed for | Notes |
|---|---|---|
| **ffmpeg** | Audio conversion | Required |
| **yt-dlp** | Fetching the video | Required |
| **Python 3.9+** | The tool | Brings its own `faster-whisper` and `numpy` |
| **An LLM endpoint** | `--clean` and `SUMMARY` only | Entirely optional — see below |
| **GPU** | Nothing | Runs on CPU |
| **API key** | Nothing | Transcription never leaves your machine |

### Optional: the cleanup pass and summaries

Transcription needs no key at all. Cleanup and summaries are the only parts that talk to a model,
and they accept **any OpenAI-compatible endpoint** — your own GPU box, LM Studio, Ollama,
OpenRouter, a work gateway, whatever you already have.

```bash
export REEL2TEXT_API_BASE="https://your-endpoint/v1"
export REEL2TEXT_API_KEY="..."
export REEL2TEXT_MODEL="your-model"
```

Or drop the same three values in `~/.config/reel2text/config.json` as `base_url`, `api_key`, `model`.
Leave it unset and everything still works — you just get the raw transcript, and `SUMMARY` says it
couldn't build one rather than failing quietly.

---

## Running the dedicated account

`reel2text-inbox` is the DM server. A message containing a Reel or TikTok link comes in, the
transcript goes back in the same thread.

```bash
reel2text-bot start     # bring the bot and its tunnel up, and point Meta at it
reel2text-bot status    # is it up, and is Meta posting to the right place?
reel2text-bot stop      # take it down
```

`start` is idempotent, and `status` is the one to trust: it compares the address your bot is
actually reachable at against the callback URL Meta holds, and says so plainly when they disagree.
That check exists because of the failure described below — the bot can look perfectly healthy while
receiving nothing at all.

Under the hood, or to run it yourself:

```bash
export IG_APP_SECRET="..."             # Meta app secret — verifies incoming webhooks
export IG_WEBHOOK_VERIFY_TOKEN="..."   # any random string, pasted into Meta too
export IG_ACCESS_TOKEN="..."           # long-lived Instagram user access token
reel2text-inbox --port 8089
# or, with no credentials at all, to see the replies printed instead of sent:
reel2text-inbox --dry-run
```

### Setting up the account

1. **Make a new Instagram account** for this — don't use your personal one. It needs no followers and no posts.
2. **Switch it to a professional account** (Settings → Account type). Creator or Business both work.
3. **Allow connected tools**: Settings → *Messages and story replies* → *Connected tools* → turn on access. Skip this and the API silently receives nothing.
4. **Create a Meta app** at [developers.facebook.com](https://developers.facebook.com) — type **Business**, then add the **Instagram** product.
5. **Grant the two scopes** `instagram_business_basic` and `instagram_business_manage_messages`, and take a long-lived access token.
6. **Point the webhook** at your server: `https://your-host/webhook`, with your verify token.
7. **Subscribe the `messages` field**, and check the field list is actually ticked. Fields only appear *after* the callback URL is saved, so it is easy to save and walk away with nothing subscribed — the bot then receives nothing, and no error appears anywhere.
8. **Confirm the account is subscribed**, not just the app: `GET /{ig-id}/subscribed_apps` should list `messages`.
9. **Set the app live.** Meta only delivers webhooks to a published app. With no App Review, deliveries reach only people with a role on the app, which for a personal tool is just you.

A **Facebook Page is not required** if you use the Instagram API with Instagram Login
(`graph.instagram.com`) — requiring one is the older, Messenger-mediated path.

**The trap worth knowing about.** A Cloudflare *quick* tunnel — the free one — is handed a **new
random hostname every time it starts**. Meta carries on posting to the old one, so the bot comes
back looking healthy and receives nothing, with no error on either side. `reel2text-bot start`
therefore re-points Meta at the new hostname itself, reading the current field list back first and
posting it unchanged, so re-pointing never disturbs which events are subscribed.

## On TikTok DMs

This is worth stating plainly, because it's the one part of the plan that TikTok blocks.

**TikTok exposes no DM API to third parties.** Its general developer API covers content, analytics and commerce, and explicitly excludes private messages for privacy reasons. There is a Business Messaging API, but it is only getting *wider*, and it is **not available in the UK, the EEA or Switzerland** — so for a UK account there is no official inbound path at all.

That leaves three honest options:

| Option | Reality |
|---|---|
| Paste the TikTok link into the Instagram DM | **Works today.** One inbox, both platforms — the resolver already handles TikTok URLs. |
| A share-sheet shortcut that posts straight to the bot | Works, one tap, no clipboard. Worth building next. |
| Unofficial account automation | Exists, violates TikTok's terms, and risks the dedicated account being banned. Not worth it for a tool that's meant to be quiet and reliable. |

So a dedicated TikTok account can exist as a presence, but it cannot be a mailbox. The Instagram account is the mailbox, and TikTok links arrive through it.

## Benchmarks

Measured on a **1 vCPU / 4 GB** box with no GPU — deliberately the worst case. Times are for a 59-second Reel and include download and conversion.

| Model | Speed | Quality |
|---|---|---|
| `base.en` | 0.41× realtime — 59s Reel in 24s | Good. Drops the odd phrase. |
| `small.en` | 1.2× realtime — 59s Reel in 61–71s | **Default.** Noticeably better on jargon. |
| `medium.en` | not measured here | Larger and slower; worth trying only on a multi-core machine. |

A faster machine scales this roughly linearly, so the bigger models become
practical as cores go up.

Idle, the DM server costs about **36 MB of RAM and zero tokens** — nothing calls a model until a
link arrives, and the Whisper model is loaded per message rather than held.

## When it says no

Two failure modes are handled honestly rather than papered over.

Music-only Reels are the classic trap: force a speech model onto a music track and it invents plausible-looking words. `reel2text` gates on the model's own `avg_logprob` — measured **-0.19** for real speech, **-0.66** for music — and tells you instead of guessing.

```console
─── Learn how to design a modern 3D interactive cursor website... (33.0s) ───

[low confidence — probably music only, check the audio]
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `yt-dlp not found` | `uv tool install yt-dlp`, or `brew install yt-dlp` |
| `ffmpeg not found` | `brew install ffmpeg` |
| `this link needs a login` | Private or age-gated post — add `--cookies-from-browser chrome` |
| `low confidence` on a talky Reel | Try `--model medium.en`, or `--language` for a non-English Reel |
| `YouTube is asking this machine to sign in (bot check)` | Export `cookies.txt` from a signed-in browser and set `REEL2TEXT_COOKIES=/path/cookies.txt`; or `--cookies-from-browser chrome` |
| Cleanup silently skipped, raw text returned | No endpoint configured, or the key is stale — check the three env vars above |
| The bot is running but nothing arrives | Run `reel2text-bot status`. It compares the bot's live address against the callback URL Meta holds and tells you if they disagree |
| Nothing arrives at all, and the URL matches | Check the `messages` field is subscribed in Meta's dashboard, and that the Instagram account has *Connected tools* switched on |

## Limitations

Stated plainly, because knowing where a tool stops is part of using it.

- **The platform caps a DM at 1000 characters.** That is Meta's limit, not a setting. A transcript
  that fits arrives as one message; past roughly 970 characters it has to continue in a second. The
  split is made on paragraph boundaries, so it reads as a continuation rather than a cut.
- **English by default.** Set `--language`, or `auto` to detect.
- **Speech, not on-screen text.** If a Reel's content is text overlays with music, there is nothing to transcribe — the tool says so rather than inventing it.
- **One Reel at a time on a small box.** Whisper is CPU-bound here; budget roughly a minute per Reel on one core.
- **`--clean` can reword.** It fixes misheard terms and drops filler, and it is told not to add advice — but if you need the exact words, use the `.txt` and skip the pass.
- **Only what yt-dlp can reach.** Public posts work with no setup; private ones need cookies.
- **Nothing restarts itself.** If the machine reboots, run `reel2text-bot start`.

## Roadmap

The goal is a single inbox: send a link, receive the words, on the phone you were already holding.

- [x] **Engine** — URL in, transcript out, on CPU, no key
- [x] **Chat** — send a link to an assistant that has this installed and the transcript returns in the thread
- [x] **Instagram DM server** — webhook, signature verification, dedupe, one-message replies (`reel2text-inbox`)
- [x] **Download the media** — `--video`, `--audio` and `--thumbnail` for Instagram, TikTok, X and YouTube (watch, Shorts, live)
- [x] **Dedicated account live** — a real account receiving shares, replying in the thread
- [x] **Share, don't copy** — a Reel shared as an attachment is read, not just a pasted URL
- [x] **One message, in paragraphs** — and a summary on request, with bullets
- [x] **Bot control** — `reel2text-bot start | stop | status`, with Meta re-pointed automatically
- [ ] **Share-sheet shortcut**, so a link never touches the clipboard at all
- [ ] **Batch mode** over a saved-collection export
