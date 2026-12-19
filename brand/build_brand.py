#!/usr/bin/env python3
"""Build every reel2text brand asset from one geometry source.

    python3 build_brand.py

Writes SVG into assets/ (mono mark, colour mark, app icon, wordmark, lockups,
small-size cut) plus palette.json. Wordmark glyphs are outlined from DM Sans
(SIL OFL 1.1 — logo use permitted), so no delivered file contains live <text>.
"""
from __future__ import annotations

import json
from pathlib import Path

from fontTools.misc.transform import Transform
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = Path(__file__).parent
OUT = HERE / "assets"
FONT = Path("/opt/data/home/.fonts/DMSans.ttf")

BRAND = "#D9342A"   # reel red
INK = "#111418"     # near-black
PAPER = "#FFFFFF"

VB = 256            # symbol canvas
# Ink bounds of the mark inside that canvas — used to place lockups by their
# real ink rather than the canvas box, which is what leaves lopsided margins.
MARK_INK = (26, 36, 230, 224)
MARK_W = MARK_INK[2] - MARK_INK[0]
MARK_H = MARK_INK[3] - MARK_INK[1]


def rrect(x, y, w, h, r) -> str:
    return (
        f"M{x + r} {y}H{x + w - r}A{r} {r} 0 0 1 {x + w} {y + r}"
        f"V{y + h - r}A{r} {r} 0 0 1 {x + w - r} {y + h}"
        f"H{x + r}A{r} {r} 0 0 1 {x} {y + h - r}"
        f"V{y + r}A{r} {r} 0 0 1 {x + r} {y}Z"
    )


def poly(points) -> str:
    (x0, y0), (x1, y1), (x2, y2) = points
    return f"M{x0} {y0}L{x1} {y1}L{x2} {y2}Z"


# --- the mark -----------------------------------------------------------------
# One filled path, fill-rule="evenodd". The bubble is the shape; the written
# half, the ruled lines and the audio bars are all real holes, so the mark works
# on any background and in a single colour.
#
# Two constraints worth keeping:
#   * The tail's top edge sits exactly ON the bubble's bottom edge. Overlapping
#     subpaths cancel under evenodd and would punch a hole through the join.
#   * The tail's edges are 90° and 135° exactly. A tail a few degrees off a clean
#     angle reads as a mistake rather than a decision.

def mark_path(small: bool = False) -> str:
    if small:
        # Small-size cut: fewer, chunkier details. The three-line rhythm below
        # is illegible under ~24 px, so it becomes two heavier lines.
        return " ".join([
            rrect(26, 36, 204, 144, 40),                 # bubble
            poly([(84, 180), (122, 180), (84, 218)]),    # tail
            rrect(128, 66, 82, 88, 24),                  # written half
            rrect(148, 86, 46, 16, 8),                   # line 1
            rrect(148, 116, 30, 16, 8),                  # line 2
            rrect(54, 96, 16, 24, 8),                    # bar 1
            rrect(78, 78, 16, 60, 8),                    # bar 2
        ])
    return " ".join([
        rrect(26, 36, 204, 144, 40),                     # bubble
        poly([(84, 180), (128, 180), (84, 224)]),        # tail
        rrect(130, 60, 78, 96, 22),                      # written half
        rrect(146, 80, 46, 12, 6),                       # line 1
        rrect(146, 102, 46, 12, 6),                      # line 2
        rrect(146, 124, 26, 12, 6),                      # line 3, short: reads as text
        rrect(52, 95, 13, 26, 6.5),                      # bar 1
        rrect(72, 77, 13, 62, 6.5),                      # bar 2
        rrect(92, 89, 13, 38, 6.5),                      # bar 3
    ])


def svg(body: str, title: str, w=VB, h=VB) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{title}">\n'
        f"  <title>{title}</title>\n{body}</svg>\n"
    )


def mark_group(scale: float, fill: str, small=False, extra: str = "") -> str:
    """Mark scaled so its ink starts at (0,0) of the group's coordinate system."""
    tx = -MARK_INK[0] * scale
    ty = -MARK_INK[1] * scale
    return (
        f'<g transform="translate({tx:.2f} {ty:.2f}) scale({scale:.6f})"{extra}>'
        f'<path fill="{fill}" fill-rule="evenodd" d="{mark_path(small)}"/></g>'
    )


def symbol(fill: str, title: str, small=False, scrim: str | None = None) -> str:
    body = ""
    if scrim:
        body += f'  <rect width="{VB}" height="{VB}" rx="56" fill="{scrim}"/>\n'
    body += f'  <path fill="{fill}" fill-rule="evenodd" d="{mark_path(small)}"/>\n'
    return svg(body, title)


# --- wordmark -----------------------------------------------------------------

def _round(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _glyph_paths(text: str, wght: int = 700, opsz: int = 40, tracking: float = -0.01):
    """Outline `text` and measure its true ink box.

    Returns (path_data, (minx, miny, maxx, maxy)). Bounds come from a BoundsPen,
    never from scanning the path text: SVGPathPen emits H/V with a single
    coordinate, so a naive number scan mis-pairs x and y and the scale comes out
    wrong.
    """
    font = TTFont(FONT)
    if "fvar" in font:
        font = instancer.instantiateVariableFont(
            font, {"wght": wght, "opsz": opsz}, inplace=False, updateFontNames=False
        )
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    upem = font["head"].unitsPerEm

    bounds_pen = BoundsPen(gs)
    placed: list[tuple[str, float]] = []
    x = 0.0
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            continue
        placed.append((gname, x))
        # y is flipped: the font's baseline runs up, SVG runs down.
        gs[gname].draw(TransformPen(bounds_pen, Transform(1, 0, 0, -1, x, 0)))
        x += hmtx[gname][0] + tracking * upem

    if bounds_pen.bounds is None:
        raise ValueError(f"no outline data for {text!r}")

    svg_pen = SVGPathPen(gs, ntos=_round)
    for gname, gx in placed:
        gs[gname].draw(TransformPen(svg_pen, Transform(1, 0, 0, -1, gx, 0)))
    return svg_pen.getCommands(), bounds_pen.bounds


def wordmark(text: str, target_height: float, fill: str, wght: int = 700):
    """Outlined wordmark, normalised so its ink starts at (0,0)."""
    d, (minx, miny, maxx, maxy) = _glyph_paths(text, wght=wght)
    w, h = maxx - minx, maxy - miny
    scale = target_height / h
    tx, ty = -minx * scale, -miny * scale
    return (
        f'<g transform="translate({tx:.2f} {ty:.2f}) scale({scale:.6f})">'
        f'<path fill="{fill}" d="{d}"/></g>',
        w * scale,
        h * scale,
    )


PAD = 12


def lockup_horizontal():
    """Symbol left, wordmark right, aligned on their optical centres."""
    sym_h = 150.0
    scale = sym_h / MARK_H
    sym_w = MARK_W * scale
    gap = 32
    wm, ww, wh = wordmark("reel2text", 44, INK)

    content_h = max(sym_h, wh)
    total_w = PAD * 2 + sym_w + gap + ww
    total_h = PAD * 2 + content_h
    title = "reel2text — horizontal lockup"
    body = (
        f'  <g transform="translate({PAD:.2f} {PAD + (content_h - sym_h) / 2:.2f})">'
        f"{mark_group(scale, BRAND)}</g>\n"
        f'  <g transform="translate({PAD + sym_w + gap:.2f} '
        f'{PAD + (content_h - wh) / 2:.2f})">{wm}</g>\n'
    )
    return svg(body, title, round(total_w), round(total_h))


def lockup_stacked():
    sym_w = 176.0
    scale = sym_w / MARK_W
    sym_h = MARK_H * scale
    gap = 28
    wm, ww, wh = wordmark("reel2text", 42, INK)

    content_w = max(sym_w, ww)
    total_w = PAD * 2 + content_w
    total_h = PAD * 2 + sym_h + gap + wh
    title = "reel2text — stacked lockup"
    body = (
        f'  <g transform="translate({PAD + (content_w - sym_w) / 2:.2f} {PAD:.2f})">'
        f"{mark_group(scale, BRAND)}</g>\n"
        f'  <g transform="translate({PAD + (content_w - ww) / 2:.2f} '
        f'{PAD + sym_h + gap:.2f})">{wm}</g>\n'
    )
    return svg(body, title, round(total_w), round(total_h))


def wordmark_only():
    wm, ww, wh = wordmark("reel2text", 64, INK)
    return svg(f'  <g transform="translate(6 6)">{wm}</g>\n', "reel2text — wordmark",
               round(ww) + 12, round(wh) + 12)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    write = lambda name, content: (OUT / name).write_text(content, encoding="utf-8")

    write("symbol-mono.svg", symbol(INK, "reel2text mark"))
    write("symbol-white.svg", symbol(PAPER, "reel2text mark, reversed"))
    write("symbol-brand.svg", symbol(BRAND, "reel2text mark, brand colour"))
    write("symbol-small.svg", symbol(INK, "reel2text mark, small-size cut", small=True))
    write("symbol-small-brand.svg", symbol(BRAND, "reel2text mark, small-size cut", small=True))

    write(
        "app-icon.svg",
        svg(
            f'  <rect width="{VB}" height="{VB}" rx="56" fill="{BRAND}"/>\n'
            f'  <path fill="{PAPER}" fill-rule="evenodd" d="{mark_path()}"/>\n',
            "reel2text app icon",
        ),
    )
    write(
        "app-icon-light.svg",
        svg(
            f'  <rect width="{VB}" height="{VB}" rx="56" fill="{PAPER}"/>\n'
            f'  <path fill="{BRAND}" fill-rule="evenodd" d="{mark_path()}"/>\n',
            "reel2text app icon, light",
        ),
    )

    write("wordmark.svg", wordmark_only())
    write("lockup-horizontal.svg", lockup_horizontal())
    write("lockup-stacked.svg", lockup_stacked())

    (OUT.parent / "palette.json").write_text(
        json.dumps(
            {
                "reel-red": {"hex": BRAND, "rgb": [217, 52, 42], "role": "primary"},
                "ink": {"hex": INK, "rgb": [17, 20, 24], "role": "text, one-colour mark"},
                "paper": {"hex": PAPER, "rgb": [255, 255, 255], "role": "knockout"},
                "typeface": {
                    "family": "DM Sans",
                    "weight": 700,
                    "licence": "SIL Open Font License 1.1 (logo use permitted)",
                    "note": "outlined to paths in every delivered file",
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("wrote:", ", ".join(sorted(p.name for p in OUT.glob("*.svg"))))
    print("wrote: palette.json")


if __name__ == "__main__":
    main()
