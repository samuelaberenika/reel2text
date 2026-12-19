#!/usr/bin/env python3
"""Build production SVGs for the approved mark from the traced silhouette.

Geometry source: tile-outer.txt (the traced bubble + tail) and the measured
stroke positions. Rerun trace_tile.py first if the source raster ever changes.

    python3 build_approved.py
"""
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "approved"
OUTER = (HERE / "tile-outer.txt").read_text().strip()

RED = "#DA362C"     # measured from the approved raster
INK = "#111418"
PAPER = "#FFFFFF"

VW, VH = 472, 474   # the traced silhouette's own coordinate space
SW = 23             # measured stroke width

# Measured mark geometry: bars on a 51-unit grid centred at y=199.5, rules on a
# 54-unit pitch, all from the approved artwork rather than by eye.
MARKS = (
    '<path d="M82.5 163.5V235.5"/>'
    '<path d="M133.5 105.5V293.5"/>'
    '<path d="M184.5 145.5V228A25.5 25.5 0 0 0 235.5 228V179.5A34 34 0 0 1 269.5 145.5H389"/>'
    '<path d="M287.5 200.5H388.5"/>'
    '<path d="M287.5 254.5H351.5"/>'
)


def marks_svg(colour: str) -> str:
    return (
        f'<g fill="none" stroke="{colour}" stroke-width="{SW}" '
        f'stroke-linecap="round" stroke-linejoin="round">{MARKS}</g>'
    )


def holes_mask() -> str:
    """A mask so the marks are real holes, not white paint.

    Real holes mean the one-colour mark works on ANY background — white paint
    would show as white blobs on coloured or photographic backgrounds.

    The mask is defined in the silhouette's own coordinate space, so the shape
    that references it must NOT be transformed. Insets are done with the
    viewBox instead: a `userSpaceOnUse` mask does not move with its target.
    """
    return (
        f'<mask id="cut" maskUnits="userSpaceOnUse" x="0" y="0" width="{VW}" height="{VH}">'
        f'<rect x="0" y="0" width="{VW}" height="{VH}" fill="#fff"/>'
        f'<g fill="none" stroke="#000" stroke-width="{SW}" stroke-linecap="round" '
        f'stroke-linejoin="round">{MARKS}</g></mask>'
    )


def wrap(body: str, title: str, w: float = VW, h: float = VH,
         minx: float = 0, miny: float = 0, vw: float = VW, vh: float = VH) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{minx:g} {miny:g} {vw:g} {vh:g}" '
        f'width="{round(w)}" height="{round(h)}" role="img" aria-label="{title}">\n'
        f"  <title>{title}</title>\n{body}</svg>\n"
    )


def app_icon() -> str:
    """Tile fills the canvas; the OS applies its own corner mask."""
    return wrap(
        f'  <path fill="{RED}" d="{OUTER}"/>\n  {marks_svg(PAPER)}\n',
        "reel2text app icon",
    )


def symbol(fill: str, title: str, margin: float = 40) -> str:
    """Standalone mark, inset by the viewBox. Marks are cut out, so it reads on
    any background instead of showing white blobs on colour or photography."""
    body = (
        f"  {holes_mask()}\n"
        f'  <path fill="{fill}" mask="url(#cut)" d="{OUTER}"/>\n'
    )
    return wrap(
        body, title,
        w=VW + margin * 2, h=VH + margin * 2,
        minx=-margin, miny=-margin, vw=VW + margin * 2, vh=VH + margin * 2,
    )


def main() -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / "app-icon.svg").write_text(app_icon(), encoding="utf-8")
    (OUT / "symbol-brand.svg").write_text(symbol(RED, "reel2text mark"), encoding="utf-8")
    (OUT / "symbol-mono.svg").write_text(symbol(INK, "reel2text mark, one colour"), encoding="utf-8")
    (OUT / "symbol-white.svg").write_text(
        symbol(PAPER, "reel2text mark, reversed"), encoding="utf-8"
    )
    print("wrote:", ", ".join(sorted(p.name for p in OUT.glob("*.svg"))))


if __name__ == "__main__":
    main()
