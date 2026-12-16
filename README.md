<div align="center">
  <img src="assets/banner.svg" alt="reel2text — send a Reel or TikTok link, get the words back" width="100%">

  <br>

  [![License: MIT](https://img.shields.io/badge/license-MIT-3FB950?style=flat-square)](LICENSE)
  [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#requirements)
  [![No API key needed](https://img.shields.io/badge/API%20key-not%20needed-58A6FF?style=flat-square)](#requirements)
  [![Runs on CPU](https://img.shields.io/badge/GPU-not%20required-D2A8FF?style=flat-square)](#benchmarks)

  <br>

  **Send a Reel to your assistant. Get the words back in the chat.**
  <br>
  No transcript site, no copied links, no waiting room. The words come back
  where you sent the link.
</div>

---

## The problem

You save a Reel because it has something worth keeping. Then getting the words out of it turns into a five-step slog across three websites.

| | The usual way | With `reel2text` |
|---|---|---|
| **1** | Copy the Reel link | Copy the Reel link |
| **2** | Find a transcript site that supports Instagram | |
| **3** | Paste the link, hit *generate* | |
| **4** | Wait through a queue, dismiss an ad, hit the character cap | |
| **5** | Copy the text out and paste it wherever you actually wanted it | |
| **6** | | Run one command — text lands in a file |
| **Cost** | Free tier limits, then a subscription | £0 |

## Where it came from

> I had an issue this week which led me to build a tool called `reel2text`: I want to send Reels or TikToks to an account and get the transcript back, all in the chat, without needing another website tool. That's how most of my projects start. If something annoys me, I build the fix.

## Two ways to use it

**In a chat (what it's for).** Send the link to the assistant — Telegram, Discord, the desktop app, wherever it's reachable — and the transcript comes back in the same thread. No clipboard, no second site, no copy-paste into a chatbot. Works from a phone, which is where Reels are actually watched.

**On the command line (what's underneath).** The engine is one command, and it's what the chat is calling.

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
    A["Reel / TikTok URL"] --> B["yt-dlp<br/><small>audio track only</small>"]
    B --> C["ffmpeg<br/><small>16 kHz mono WAV</small>"]
    C --> D["faster-whisper<br/><small>small.en, CPU, int8</small>"]
    D --> E{"confidence<br/>check"}
    E -->|"avg_logprob &gt; -0.45"| F["Transcript"]
    E -->|"likely music only"| G["Flagged, not guessed"]
    F --> H["Optional LLM cleanup<br/><small>fixes misheard words</small>"]
    F --> I[".txt &nbsp; raw, words as spoken"]
    F --> J[".json &nbsp; timestamps + metadata"]
    H --> K[".md &nbsp; clean prose"]

    classDef step fill:#161B22,stroke:#30363D,color:#E6EDF3
    classDef out fill:#0D2818,stroke:#2EA043,color:#E6EDF3
    classDef warn fill:#2D1618,stroke:#F85149,color:#E6EDF3
    class A,B,C,D,H step
    class F,I,J,K out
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
| `--cookies-from-browser BROWSER` | For private or age-gated posts (`chrome`, `firefox`, `safari`, …) |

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
| **An LLM endpoint** | `--clean` only | Entirely optional — see below |
| **GPU** | Nothing | Runs on CPU |
| **API key** | Nothing | Transcription never leaves your machine |

### Optional: the cleanup pass

Transcription needs no key at all. `--clean` is the only part that talks to a model, and it accepts **any OpenAI-compatible endpoint** — your own GPU box, LM Studio, Ollama, OpenRouter, a work gateway, whatever you already have.

```bash
export REEL2TEXT_API_BASE="https://your-endpoint/v1"
export REEL2TEXT_API_KEY="..."
export REEL2TEXT_MODEL="your-model"
```

Or drop the same three values in `~/.config/reel2text/config.json` as `base_url`, `api_key`, `model`. Leave it unset and everything still works — you just get the raw transcript.

## Benchmarks

Measured on a **1 vCPU / 4 GB** box with no GPU — deliberately the worst case. Times are for a 59-second Reel and include download and conversion.

| Model | Speed | Quality |
|---|---|---|
| `base.en` | 0.41× realtime — 59s Reel in 24s | Good. Drops the odd phrase. |
| `small.en` | 1.2× realtime — 59s Reel in 61–71s | **Default.** Noticeably better on jargon. |
| `medium.en` | not measured here | Larger and slower; worth trying only on a multi-core machine. |

A faster machine scales this roughly linearly, so the bigger models become
practical as cores go up.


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
| Cleanup silently skipped | No endpoint configured — check the three env vars above |

## Limitations

Stated plainly, because knowing where a tool stops is part of using it.

- **English by default.** Set `--language`, or `auto` to detect.
- **Speech, not on-screen text.** If a Reel's content is text overlays with music, there is nothing to transcribe — the tool says so rather than inventing it.
- **One Reel at a time on a small box.** Whisper is CPU-bound here; budget roughly a minute per Reel on one core.
- **`--clean` can reword.** It fixes misheard terms and drops filler, and it is told not to add advice — but if you need the exact words, use the `.txt` and skip the pass.
- **Only what yt-dlp can reach.** Public posts work with no setup; private ones need cookies.

## Roadmap

The goal is a single inbox: send a link, receive the words, on the phone you were already holding.

- [x] **Engine** — URL in, transcript out, on CPU, no key
- [x] **Chat** — send a link to an assistant that has this installed and the transcript returns in the thread
- [ ] **A dedicated Instagram account** — DM a Reel or TikTok link to its own profile and get the reply there
- [ ] **TikTok share-sheet target**, so a link never touches the clipboard
- [ ] **Batch mode** over a saved-collection export

The dedicated Instagram inbox needs an Instagram **Business or Creator** account linked to a Facebook Page and a Meta developer app. In dev mode it needs no App Review for your own account — the setup is a few steps, not an approval slog. TikTok exposes **no DM API** to third parties, which is exactly why the Instagram account is the right home for both: paste the TikTok link into the same DM and the same resolver handles it.


## License

[MIT](LICENSE) — do what you like with it.
