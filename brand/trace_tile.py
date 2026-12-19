"""Trace the bubble silhouette (tail included) from the approved raster.

The tile and its organic tail are traced, because hand-guessing that curve would
be worse than the real thing. The white marks are NOT traced: they are rebuilt
as clean round-capped strokes from the measurements, so they stay crisp when
scaled instead of inheriting the raster's ragged edges.
"""
import re
import numpy as np
from PIL import Image
import vtracer

SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")
CROP = (95, 215, 595, 720)
OUT = "trace"

im = Image.open(SRC).convert("RGB").crop(CROP)
a = np.asarray(im).astype(int)
R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
red = (R > 140) & (G < 110) & (B < 110)

ys, xs = np.nonzero(red)
X0, Y0, X1, Y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
print(f"red bbox: {X1-X0} x {Y1-Y0} at ({X0},{Y0})")

# Mask: the tile's outer silhouette in black, everything else white.
# The white marks are filled in first. If they stay as holes, the trace emits one
# complex contour per mark, and picking "the longest subpath" grabs a mark rather
# than the silhouette. With the holes filled there is exactly one contour.
free = ~red
outside = np.zeros_like(free)
stack = [(y, x) for y in range(free.shape[0]) for x in (0, free.shape[1] - 1) if free[y, x]]
stack += [(y, x) for x in range(free.shape[1]) for y in (0, free.shape[0] - 1) if free[y, x]]
for sy, sx in stack:
    outside[sy, sx] = True
while stack:
    y, x = stack.pop()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = y + dy, x + dx
        if 0 <= ny < free.shape[0] and 0 <= nx < free.shape[1] and free[ny, nx] and not outside[ny, nx]:
            outside[ny, nx] = True
            stack.append((ny, nx))

holes = free & ~outside
filled = red | holes
print(f"filled {holes.sum()} enclosed pixels so the silhouette traces as one contour")

mask = np.where(filled, 0, 255).astype(np.uint8)[Y0:Y1, X0:X1]
Image.fromarray(mask, mode="L").save("tile-mask.png")

vtracer.convert_file(
    "tile-mask.png",
    "tile-traced.svg",
    vtracer.Config(
        hierarchical="cutout",
        mode="spline",
        filter_speckle=30,
        corner_threshold=60,
        length_threshold=8.0,
        splice_threshold=45,
        simplify=2.0,
        path_precision=2,
        binary_threshold=128,
    ),
)
print("traced -> tile-traced.svg")

svg = open("tile-traced.svg").read()
subpaths = re.findall(r'<path[^>]*\sd="([^"]+)"', svg)
print(f"{len(subpaths)} path element(s)")
for i, d in enumerate(subpaths):
    segs = d.count("M")
    print(f"  path[{i}]: {len(d)} chars, {segs} subpath(s)")

# With the holes filled there should be one contour; take the largest anyway.
best = max(subpaths, key=len)
parts = [p for p in best.split("M") if p.strip()]
parts.sort(key=len, reverse=True)
outer = "M" + parts[0]
open("tile-outer.txt", "w").write(outer)
print(f"\nouter contour: {len(outer)} chars, {len(parts)} subpath(s) available")
print("starts:", outer[:100])
print("ends:  ", outer[-80:])
