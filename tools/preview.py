# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==12.0.0"]
# ///
"""Draw what each scene shows, on this computer: a contact sheet and a GIF for each.

uv run tools/preview.py <out folder> [scene ...]
"""

import random
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src/cheerlights_unicorn/device")]
import fake_micropython  # noqa: E402, F401
from grid import CELLS, Color  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from scenes import SCENES, Hello, overlay  # noqa: E402

DOT = 10
RECENT = ["red", "green", "blue", "orange", "purple", "cyan", "pink", "yellow", "white", "magenta", "oldlace"]


def rgb_of(name):
    from grid import COLORS

    return next(rgb for rgb, (n, _) in COLORS.items() if n == name)


def picture(pixels, dot=DOT):
    im = Image.new("RGB", (53 * dot, 11 * dot), (14, 14, 16))
    d = ImageDraw.Draw(im)
    for i, p in enumerate(pixels):
        x, y = i % 53 * dot, i // 53 * dot
        # Pimoroni's driver applies its own gamma, which darkens the middle tones this much
        rgb = tuple(max(24, round(255 * (c / 255) ** 1.27)) for c in (p >> 16, p >> 8 & 255, p & 255))
        d.ellipse((x + 1, y + 1, x + dot - 2, y + dot - 2), fill=rgb)
    return im


def sheet(frames, columns, path):
    w, h = frames[0].size
    rows = -(-len(frames) // columns)
    im = Image.new("RGB", (columns * (w + 10) + 10, rows * (h + 10) + 10), (52, 52, 56))
    for i, f in enumerate(frames):
        im.paste(f, (10 + i % columns * (w + 10), 10 + i // columns * (h + 10)))
    im.save(path)


def film(name, frames=260, change_at=130, new="cyan"):
    """Every frame of a scene, with a new color part way through."""
    random.seed(4)
    colors = [Color(rgb_of(n)) for n in RECENT]
    out = array("I", [0] * CELLS)
    scene = SCENES[name](colors, out, message="")
    for n in range(frames):
        if n == change_at:
            colors.insert(0, Color(rgb_of(new)))
            scene.new_color()
        scene.frame()
        shown = array("I", out)
        since = n - change_at - scene.announce_after
        if scene.announce and 0 <= since < 70:
            overlay(shown, colors[0].name, colors[0].led, min(256, since * 25, (70 - since) * 25))
        yield shown


def hello_film(color="magenta"):
    """The power-up show, with the current color arriving while the name drifts."""
    out = array("I", [0] * CELLS)
    hello = Hello(out)
    while not hello.done:
        if hello.tick == 190:
            hello.settle(Color(rgb_of(color)).led)
        hello.draw()
        yield array("I", out)


def main():
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[2:] or ["hello", *SCENES]:
        if name == "hello":
            frames = [picture(f) for f in hello_film()]
            sheet(frames[2 :: len(frames) // 14][:14], 2, folder / "hello.png")
            small = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=64) for f in frames[::2]]
            small[0].save(folder / "hello.gif", save_all=True, append_images=small[1:], duration=80, loop=0)
            print(name)
            continue
        frames = [picture(f) for f in film(name)]
        sheet([frames[i] for i in (30, 60, 90, 120, 134, 140, 146, 154, 165, 185, 220, 250)], 2, folder / f"{name}.png")
        small = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=64) for f in frames[20:220:2]]
        small[0].save(folder / f"{name}.gif", save_all=True, append_images=small[1:], duration=80, loop=0)
        print(name)


if __name__ == "__main__":
    main()
