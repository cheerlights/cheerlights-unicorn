# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==12.0.0"]
# ///
"""Build docs/images/scenes.gif: every scene moving at once. `uv run tools/readme_image.py`"""

from pathlib import Path

from PIL import Image
from preview import ROOT, film, picture
from scenes import SCENES

COLUMNS, GAP, DOT = 2, 8, 7
FRAMES = range(10, 170, 2)

films = {name: list(film(name, 180, change_at=70)) for name in SCENES}
w, h = 53 * DOT, 11 * DOT
rows = -(-len(films) // COLUMNS)
pages = []
for n in FRAMES:
    page = Image.new("RGB", (COLUMNS * (w + GAP) + GAP, rows * (h + GAP) + GAP), (40, 40, 44))
    for i, frames in enumerate(films.values()):
        page.paste(picture(frames[n], DOT), (GAP + i % COLUMNS * (w + GAP), GAP + i // COLUMNS * (h + GAP)))
    pages.append(page)
palette = pages[20].quantize(96)
small = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pages]
out = Path(ROOT) / "docs/images/scenes.gif"
small[0].save(out, save_all=True, append_images=small[1:], duration=80, loop=0, optimize=True)
pages[25].save(out.with_suffix(".png"))
print(out, out.stat().st_size // 1024, "KB")
