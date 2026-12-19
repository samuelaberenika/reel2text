"""Measure the chosen mark from the raster so it can be rebuilt as clean geometry."""
import numpy as np
from PIL import Image
from collections import deque

SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")
CROP = (95, 215, 595, 720)  # hero icon region

im = Image.open(SRC).convert("RGB").crop(CROP)
a = np.asarray(im).astype(int)
H, W, _ = a.shape
R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]

red = (R > 140) & (G < 110) & (B < 110)
white = (R > 210) & (G > 210) & (B > 210)

print("crop", W, "x", H)
print("red px", red.sum(), "white px", white.sum())

# Sample the flat red colour: median of red pixels well inside the shape.
ys, xs = np.nonzero(red)
print("red bbox x", xs.min(), xs.max(), " y", ys.min(), ys.max())
sample = a[red]
print("red median RGB:", np.median(sample, axis=0).astype(int))

# White marks that are enclosed by red: keep white components whose bbox sits
# inside the red bbox (this drops the page background and the mockup).
def components(mask):
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for sy, sx in zip(*np.nonzero(mask)):
        if seen[sy, sx]:
            continue
        q = deque([(sy, sx)])
        seen[sy, sx] = True
        pts = []
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
        out.append(pts)
    return out

# Restrict white to inside the red hull: dilate red a little and intersect.
comp = components(white)
rx0, rx1, ry0, ry1 = xs.min(), xs.max(), ys.min(), ys.max()
inner = []
for pts in comp:
    py = [p[0] for p in pts]
    px = [p[1] for p in pts]
    x0, x1, y0, y1 = min(px), max(px), min(py), max(py)
    if len(pts) < 80:
        continue
    if x0 < rx0 or x1 > rx1 or y0 < ry0 or y1 > ry1:
        continue  # touches the outside: background, not a mark
    inner.append((x0, y0, x1, y1, len(pts)))

inner.sort(key=lambda t: (t[0], t[1]))
print(f"\n{len(inner)} enclosed white marks (coords relative to the red bbox origin):")
print(f"red origin = ({rx0},{ry0}), red size = {rx1-rx0+1} x {ry1-ry0+1}")
for x0, y0, x1, y1, n in inner:
    w, h = x1 - x0 + 1, y1 - y0 + 1
    orient = "vertical" if h > w else "horizontal"
    print(f"  {orient:10} x0={x0-rx0:4d} y0={y0-ry0:4d}  w={w:3d} h={h:3d}  "
          f"(right={x1-rx0:4d} bottom={y1-ry0:4d})  px={n}")
