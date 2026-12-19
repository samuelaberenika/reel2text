"""Second probe: the U-turn component's row profile, the tile radius, and the tail."""
import numpy as np
from PIL import Image

SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")
CROP = (95, 215, 595, 720)

im = Image.open(SRC).convert("RGB").crop(CROP)
a = np.asarray(im).astype(int)
R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
red = (R > 140) & (G < 110) & (B < 110)
white = (R > 210) & (G > 210) & (B > 210)

ys, xs = np.nonzero(red)
RX0, RY0 = xs.min(), ys.min()
RX1, RY1 = xs.max(), ys.max()
print(f"red bbox {RX1-RX0+1} x {RY1-RY0+1}")

# --- the U component: x 173..400, y 134..265 in red-relative coords ---
x0, x1, y0, y1 = RX0 + 173, RX0 + 400, RY0 + 134, RY0 + 265
sub = white[y0:y1 + 1, x0:x1 + 1]
print("\nU-turn component row profile (x-runs relative to component left):")
for r in range(0, sub.shape[0], 6):
    row = sub[r]
    runs, start = [], None
    for i, v in enumerate(row):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(row) - 1))
    if runs:
        print(f"  y={r:4d}  " + "  ".join(f"[{s}-{e}]" for s, e in runs))

# --- tile corner radius: top-left corner profile ---
print("\ntile top-left corner (first red x per row):")
for r in range(0, 70, 4):
    row = np.nonzero(red[RY0 + r])[0]
    if len(row):
        print(f"  y={r:3d}  first x = {row.min()-RX0}")

# --- tail: red extents on the lower rows ---
print("\ntail profile (red x-extent per row, lower half):")
for r in range(330, 480, 8):
    row = np.nonzero(red[RY0 + r])[0]
    if len(row):
        print(f"  y={r:3d}  x {row.min()-RX0}..{row.max()-RX0}")

# --- where does the bubble body end and the tail begin? widest straight edge ---
print("\nleft edge x per row (lower region):")
for r in range(300, 480, 8):
    row = np.nonzero(red[RY0 + r])[0]
    if len(row):
        print(f"  y={r:3d}  left = {row.min()-RX0}")
