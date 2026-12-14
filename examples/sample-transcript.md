# Sample output

A real, unedited run — not a mock-up. Source: a 59-second design Reel
(`instagram.com/reel/DMm0wR1Nyff`), 179 words, on a 1 vCPU machine with no GPU.

```console
$ reel2text https://www.instagram.com/reel/DMm0wR1Nyff/ --clean
  instagram-DMm0wR1Nyff  0s  Asim Antule
  downloading audio…
  transcribing with whisper small.en…
  cleaning transcript…

─── Video by uiux.asim (59.1s, took 138.7s), 179 words ───
```

---

## `instagram-DMm0wR1Nyff.md` — cleaned prose

# Video by uiux.asim

Most beginner websites fail not because of bad design, but because there’s no layout strategy. I’ve seen this a lot: elements just floating around the page, no alignment, no layout, just random placement. If that’s you, here’s a small tip that helped me get better.

Start inspecting real websites. Go to your favorite website or any website of your choice, right-click, and go to Inspect. Just observe how things are structured, how things are aligned, the spacing, and all the other things. I know things might be confusing after hearing some coding stuff, but that’s okay. You have to start analyzing the website. Where’s the header placed? Look at spacing, padding, containers, and how the sections are wrapped inside one another. This teaches you more than any tutorial sometimes.

Before jumping into design tools, study the structure. Understand the basics of layout, spacing, and alignment. It will make your websites feel tight, clean, and intentional. Trust me, once you start seeing the structure, you can’t unsee it. And that’s how you design great websites and landing pages.

---

## What the cleanup pass actually fixed

Worth seeing, because it is the difference between a transcript you skim and one you read.

| Whisper heard | Cleaned to |
|---|---|
| "confusing after **saying** some coding stuff" | "confusing after **hearing** some coding stuff" |
| "**Where's the header place?**" | "**Where's the header placed?**" |
| "great websites and **learning** pages" | "great websites and **landing** pages" |

---

## `instagram-DMm0wR1Nyff.json` — full record

```json
{
  "url": "https://www.instagram.com/reel/DMm0wR1Nyff/",
  "platform": "instagram",
  "id": "DMm0wR1Nyff",
  "title": "Video by uiux.asim",
  "uploader": "Asim Antule",
  "duration_s": 59.1,
  "model": "small.en",
  "quality": "ok",
  "elapsed_s": 138.7,
  "realtime_factor": 2.29,
  "word_count": 179
}
```

`segments` is trimmed above for readability; in the real file it carries every
line with its `start`, `end` and `logprob`, so you can jump to any moment in the
video or re-cut the text by timestamp.
