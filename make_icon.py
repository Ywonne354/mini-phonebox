from pathlib import Path
from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).resolve().parent / "assets"
OUT_DIR.mkdir(exist_ok=True)
OUT_FILE = OUT_DIR / "icon.ico"

SIZE = 512
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Dasar squircle obsidian-navy
draw.rounded_rectangle(
    (20, 20, SIZE - 20, SIZE - 20),
    radius=116,
    fill=(5, 14, 36, 255),
    outline=(135, 192, 255, 225),
    width=16,
)

# Rim dalam tipis
draw.rounded_rectangle(
    (46, 46, SIZE - 46, SIZE - 46),
    radius=92,
    outline=(59, 130, 246, 120),
    width=8,
)

# Grid 2x2 tombol Mini Deck (kaca biru-es)
pads = [
    (124, 124, 240, 240, (96, 165, 250, 245)),
    (272, 124, 388, 240, (30, 64, 140, 235)),
    (124, 272, 240, 388, (30, 64, 140, 235)),
    (272, 272, 388, 388, (56, 189, 248, 240)),
]
for x1, y1, x2, y2, fill in pads:
    draw.rounded_rectangle(
        (x1, y1, x2, y2),
        radius=30,
        fill=fill,
        outline=(214, 236, 255, 220),
        width=6,
    )

img.save(
    OUT_FILE,
    format="ICO",
    sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
)
print(f"Ikon berhasil dibuat: {OUT_FILE}")