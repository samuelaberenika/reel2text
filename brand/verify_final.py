"""Verify the rebuild numerically: run the identical measurement on both images."""
import io
from collections import deque

import cairosvg
import numpy as np
from PIL import Image

SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")


def marks_from(arr):
    R, G, B = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    red = (R > 140) & (G < 110) & (B < 110)
    white = (R > 210) & (G > 210) & (B > 210)
    ys, xs = np.nonzero(red)
    rx0, ry0, rx1, ry1 = xs.min(), ys.min(), xs.max(), ys.max()

    seen = np.zeros_like(white, dtype=bool)
    out = []
    H, W = white.shape
    for sy, sx in zip(*np.nonzero(white)):
        if seen[sy, sx]:
            continue
        q, pts = deque([(sy, sx)]), []
        seen[sy, sx] = True
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < H and 0 <= nx < W and white[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
        py = [p[0] for p in pts]
        px = [p[1] for p in pts]
        x0, x1, y0, y1 = min(px), max(px), min(py), max(py)
        if len(pts) < 80 or x0 < rx0 or x1 > rx1 or y0 < ry0 or y1 > ry1:
            continue
        out.append((x0 - rx0, y0 - ry0, x1 - rx0, y1 - ry0))
    out.sort()
    return (rx1 - rx0 + 1, ry1 - ry0 + 1), out


orig_img = Image.open(SRC).convert("RGB").crop((95, 215, 595, 720))
bg = tuple(int(v) for v in np.asarray(orig_img)[2, 2])
print("source background colour:", bg)

raw = Image.open(
    io.BytesIO(cairosvg.svg2png(url="candidate.svg", output_width=472, output_height=474))
).convert("RGBA")
flat = Image.new("RGB", raw.size, bg)
flat.paste(raw, mask=raw.split()[3])

# Pad both with the same background. The sheet's background is light enough to
# pass the "white" test, so without padding the exterior reads as mark
# components; padding pushes it outside the tile's bounds where it is excluded,
# which is exactly how the source behaves.
PAD = 40
def padded(img):
    out = Image.new("RGB", (img.width + PAD * 2, img.height + PAD * 2), bg)
    out.paste(img, (PAD, PAD))
    return np.asarray(out).astype(int)

orig, mine = padded(orig_img), padded(flat)

(ow, oh), om = marks_from(orig)
(mw, mh), mm = marks_from(mine)
print(f"tile: approved {ow}x{oh}   rebuilt {mw}x{mh}")

print(f"\n{'#':<3}{'approved (x0,y0,x1,y1)':<28}{'rebuilt (x0,y0,x1,y1)':<28}{'delta'}")
for i in range(max(len(om), len(mm))):
    o = om[i] if i < len(om) else None
    m = mm[i] if i < len(mm) else None
    if o and m:
        d = tuple(m[j] - o[j] for j in range(4))
        flag = "" if max(abs(v) for v in d) <= 2 else "   <-- off"
        print(f"{i:<3}{str(o):<28}{str(m):<28}{d}{flag}")
    else:
        print(f"{i:<3}{str(o):<28}{str(m):<28}missing")
