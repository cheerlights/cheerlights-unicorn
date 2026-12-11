# The grid as an array of 0xRRGGBB pixels, and the helpers every scene draws with.
# Runs on the board, and on a computer for tests and previews (where viper is a plain function).
import cheerlights_pixel as font
import micropython
from micropython import const

W = const(53)
H = const(11)
CELLS = const(583)


@micropython.viper
def fade(out: ptr32, keep: int, first: int, last: int):
    """Scale pixels first to last (not included) by keep of 256."""
    i = first
    while i < last:
        p = out[i]
        if p:
            r = ((p >> 16) & 255) * keep >> 8
            g = ((p >> 8) & 255) * keep >> 8
            b = (p & 255) * keep >> 8
            out[i] = (r << 16) | (g << 8) | b
        i += 1


@micropython.viper
def fill(out: ptr32, value: int):
    i = 0
    while i < 583:
        out[i] = value
        i += 1


def mix(a, b, t):
    """a to b by t of 256, for (r, g, b) tuples."""
    return tuple(p + (q - p) * t // 256 for p, q in zip(a, b))


def packed(rgb):
    return rgb[0] << 16 | rgb[1] << 8 | rgb[2]


def shade(rgb, t):
    """rgb at t of 256 of its brightness, packed."""
    return (rgb[0] * t >> 8) << 16 | (rgb[1] * t >> 8) << 8 | rgb[2] * t >> 8


def unpacked(p):
    return (p >> 16 & 255, p >> 8 & 255, p & 255)


def put(out, x, y, value):
    if 0 <= x < W and 0 <= y < H:
        out[y * W + x] = value


def draw_columns(out, columns, left, top, value):
    """Font columns (bit 0 the top row) at left, top; parts off the grid are skipped."""
    for i in range(max(0, -left), min(len(columns), W - left)):
        col = columns[i]
        at = left + i
        for y in range(top, min(H, top + 8)):
            if col & 1 and y >= 0:
                out[y * W + at] = value
            col >>= 1


def centered(text):
    """(columns, left) that center text on the grid."""
    columns = font.columns(text)
    return columns, (W - len(columns)) // 2


# How each CheerLights color looks right on LEDs: a screen's hex looks washed out on them. These follow
# the CheerLights firmware's LED palette, adjusted for the gamma Pimoroni's driver applies.
COLORS = {
    (255, 0, 0): ("red", (255, 0, 0)),
    (0, 128, 0): ("green", (0, 255, 0)),
    (0, 0, 255): ("blue", (0, 0, 255)),
    (0, 255, 255): ("cyan", (0, 255, 255)),
    (255, 255, 255): ("white", (255, 255, 255)),
    (253, 245, 230): ("oldlace", (255, 208, 155)),
    (128, 0, 128): ("purple", (180, 0, 230)),
    (255, 0, 255): ("magenta", (255, 0, 255)),
    (255, 255, 0): ("yellow", (255, 230, 0)),
    (255, 165, 0): ("orange", (255, 155, 0)),
    (255, 192, 203): ("pink", (255, 127, 171)),
}


class Color:
    """One CheerLights color: rgb as published, led as the grid shows it, and its name."""

    def __init__(self, rgb):
        self.rgb = tuple(rgb)
        self.name, self.led = COLORS.get(self.rgb) or ("#%02x%02x%02x" % self.rgb, self.rgb)
