"""Assemble the production SVG from the traced silhouette plus measured strokes."""
import re
from PIL import Image

RED = "#DA362C"          # measured from the raster
OUTER = open("tile-outer.txt").read().strip()

# Stroke geometry, in the traced tile's own 472 x 474 coordinate space.
# Stroke 23, round caps. Bars on a 51-unit grid, rules on a 54-unit pitch.
SW = 23
MARKS = f"""
  <path d="M82.5 163.5 V235.5" />
  <path d="M133.5 105.5 V293.5" />
  <path d="M184.5 145.5 V228 A25.5 25.5 0 0 0 235.5 228 V179.5 A34 34 0 0 1 269.5 145.5 H389" />
  <path d="M287.5 200.5 H388.5" />
  <path d="M287.5 254.5 H351.5" />
"""

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 472 474" width="472" height="474" role="img" aria-label="reel2text">
  <title>reel2text</title>
  <path fill="{RED}" d="{OUTER}"/>
  <g fill="none" stroke="#FFFFFF" stroke-width="{SW}" stroke-linecap="round" stroke-linejoin="round">{MARKS}</g>
</svg>
"""
open("candidate.svg", "w").write(svg)
print("wrote candidate.svg")

# Side by side against the source crop, at matched size.
SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")
orig = Image.open(SRC).convert("RGB").crop((104, 223, 104 + 472, 223 + 474))

import cairosvg, io
png = cairosvg.svg2png(url="candidate.svg", output_width=472, output_height=474, background_color="#EFEFEF")
mine = Image.open(io.BytesIO(png)).convert("RGB")

W, H = 472, 474
sheet = Image.new("RGB", (W * 2 + 30, H + 46), "#EFEFEF")
sheet.paste(orig, (10, 40))
sheet.paste(mine, (W + 20, 40))

from PIL import ImageDraw
d = ImageDraw.Draw(sheet)
d.text((12, 16), "APPROVED (raster)", fill="#111")
d.text((W + 22, 16), "REBUILT (vector)", fill="#111")
sheet.save("compare-final.png")
print("wrote compare-final.png")

# Anchor count, for the audit later.
print("outer contour tokens:", len(OUTER.split()))
