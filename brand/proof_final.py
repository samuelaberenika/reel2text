"""Final proof sheet: the approved raster's sizes recreated from vector."""
import io
from PIL import Image, ImageDraw
import cairosvg

SRC = ("/opt/data/cache/documents/native-inputs/b3b449b14d57e44b5a9c0317a0cfcb0ac892cd723e3c35d1ee5d5ce0ad208c0e/"
       "dashboard_20261219_192000_b62479e7_image_466664.png")

def render(path, w, bg=None):
    png = cairosvg.svg2png(url=path, output_width=w, background_color=bg)
    return Image.open(io.BytesIO(png)).convert("RGBA")

BG = (243, 243, 243)
W, H = 1180, 560
sheet = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(sheet)

# Row 1 — the hero icon at shipped sizes
d.text((28, 22), "APP ICON AT SHIPPED SIZES  (all cut from one vector file)", fill="#333")
lr = [(160, "160"), (120, "120"), (76, "76"), (60, "60"), (40, "40"), (32, "32"), (16, "16")]
x = 28
for size, label in lr:
    ic = render("approved/app-icon.svg", size)
    sheet.paste(ic, (x, 90), ic)
    d.text((x, 90 + size + 8), label + " px", fill="#666")
    x += size + 34

# Row 2 — one-colour. Each on its own background, so white-on-ink is visible.
d.text((28, 300), "ONE COLOUR — REAL HOLES, NOT WHITE PAINT", fill="#333")
light_box = Image.new("RGB", (250, 170), (255, 255, 255))
dark_box = Image.new("RGB", (250, 170), (17, 20, 24))
sheet.paste(light_box, (28, 330))
sheet.paste(dark_box, (300, 330))
mono_light = render("approved/symbol-mono.svg", 110)
sheet.paste(mono_light, (98, 360), mono_light)
white_on_dark = render("approved/symbol-white.svg", 110)
sheet.paste(white_on_dark, (370, 360), white_on_dark)
d.text((104, 508), "ink on white", fill="#666")
d.text((368, 508), "white on ink", fill="#666")

# Row 3 — source vs rebuild, side by side
d.text((640, 300), "APPROVED RASTER  vs  VECTOR REBUILD", fill="#333")
orig = Image.open(SRC).convert("RGB").crop((104, 223, 104 + 472, 223 + 474)).resize((250, 251))
mine = render("approved/app-icon.svg", 250).convert("RGB")
sheet.paste(orig, (640, 330))
sheet.paste(mine, (920, 330))

sheet.save("final-proof.png")
print("wrote final-proof.png")
