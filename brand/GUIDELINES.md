# reel2text — brand guidelines

One page. Everything here is generated — edit `build_approved.py` (production SVGs)
or `trace_tile.py` (silhouette) and re-run rather than editing `approved/` or `png/`
by hand.

> **Name not settled.** The mark is approved; the *wordmark* is deliberately absent,
> because the product name is still open — the mockup said "Transcript", the repo
> says "reel2text". Everything below about the mark is final. Type is covered at the
> end, once the name is chosen.

## The mark

A speech bubble whose waveform makes a U-turn and unwinds into three rules. Read
left to right it states the whole product: sound goes in, text comes out.

Three properties worth protecting:

- **It is one continuous gesture.** The U-turn carries the meaning — drop it and
  the mark becomes "audio next to text", two unrelated things side by side.
- **The tail is part of the silhouette**, not a shape stuck onto the bubble. It is
  traced from the approved artwork, so it curves the way the original does.
- **The marks are real holes**, cut with a mask rather than painted white. That is
  what lets the one-colour version work on grey, on colour and on photography.

## Colour

| Name | Hex | RGB | Use |
|---|---|---|---|
| Reel red | `#DA362C` | 218, 54, 44 | Primary. Measured off the approved artwork. |
| Ink | `#111418` | 17, 20, 24 | Text, and the mark in one-colour work. |
| Paper | `#FFFFFF` | 255, 255, 255 | Knockout inside the tile, reversed artwork. |

Two colours plus white. If a use needs a third, the shape is being asked to do too
much — cut something instead.

## Minimum sizes

| Version | Minimum | Use |
|---|---|---|
| App icon | 16 px | Favicons, notification tray. Holds on the size ladder. |
| Mark, standalone | 24 px | Anything with room. |
| Lockup | — | Not built. Pending the name. |

## Clear space

All sides: **half the mark's height**. Measure from the shape's edge, not from the
file's canvas — the standalone mark carries a 40-unit margin that is not part of
the artwork.

Nothing enters that space, including type, rules and image edges.

## Approved backgrounds

| Background | Artwork |
|---|---|
| White / light | `approved/symbol-mono.svg` or `approved/symbol-brand.svg` |
| Dark | `approved/symbol-white.svg` |
| Mid grey or photography | `approved/symbol-white.svg` |
| App tile | `approved/app-icon.svg` |

## Misuse

- Don't recolour outside the three values above.
- Don't add a gradient, shadow, bevel or outline.
- Don't rotate, skew, stretch or condense it.
- Don't put the mark inside another container shape, or add a container stroke.
- Don't rebuild the mark from the concept files — those are exploration history.
- Don't scale or trace the original raster. It was a means to an end; the vector
  files are the master.

## Files

| Path | What it is |
|---|---|
| `approved/app-icon.svg` | Mark on its tile — the app icon master |
| `approved/symbol-{brand,mono,white}.svg` | Standalone mark, three colours, real holes |
| `png/app-icon-*.png` | App icon 16 → 1024, transparent corners |
| `png/mark-{brand,mono,white}-1024.png` | Mark on transparency, three colours |
| `approved/favicon.ico`, `favicon.svg` | Browser icons |
| `approved/icon-192.png`, `icon-512.png`, `maskable-512.png` | PWA icons |
| `approved/head-snippet.html` | Drop-in `<head>` tags |
| `reel2text-icons.zip` | Everything above in one download |

## Typography

The approved mark has no wordmark yet. The superseded `assets/` set used DM Sans
Bold (SIL OFL 1.1, outlined to paths). Whether the final wordmark keeps that face
or moves to something less generic — **Inter Tight** is the free, OFL option worth
trying — is a decision to make alongside the name.

## Regenerating

```bash
python3 trace_tile.py      # silhouette from the approved raster (only if artwork changes)
python3 build_approved.py  # production SVGs from that silhouette
```

**Render proofs in a browser, never cairosvg.** cairosvg drops SVG masks, so the
one-colour files export as solid blobs with the marks missing — no error, just
wrong output.
