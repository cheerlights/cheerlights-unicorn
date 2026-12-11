# Fire for a 53 by 11 LED grid, in any color. Heat starts in two hidden rows under the grid and
# rises: each cell takes the average of the cells below it, less a random loss that grows with
# height, so the flames narrow to tips with dark gaps between them.
# Runs on the board, and on a computer for previews (where viper is a plain function).
from array import array

import micropython
from grid import H, W, mix, packed

CELLS = 53 * 13  # the grid and the two hidden rows
COOL = 24  # heat lost on the way up: higher is shorter flames


@micropython.viper
def _rise(heat: ptr8, cool: int, seed: int) -> int:
    i = 0
    y = 0
    while y < 11:
        loss = cool * (20 - y) >> 4
        x = 0
        while x < 53:
            below = i + 53
            left = int(heat[below - 1]) if x > 0 else int(heat[below])
            right = int(heat[below + 1]) if x < 52 else int(heat[below])
            h = (left + 2 * int(heat[below]) + right + 2 * int(heat[below + 53])) // 6
            seed = (seed * 214013 + 2531011) & 0x3FFFFFFF
            h -= (64 + ((seed >> 14) & 0xFF)) * loss >> 8
            heat[i] = h if h > 0 else 0
            i += 1
            x += 1
        y += 1
    return seed


@micropython.viper
def _paint(heat: ptr8, ramps: ptr32, out: ptr32, fronts: ptr8):
    # in each column, rows from its front down use the second ramp, so a new color climbs the flames
    i = 0
    y = 0
    while y < 11:
        x = 0
        while x < 53:
            ramp = 256 if y >= int(fronts[x]) else 0
            out[i] = ramps[ramp + int(heat[i])]
            i += 1
            x += 1
        y += 1


class Flames:
    def __init__(self, rgb, seed=1):
        self.heat = bytearray(CELLS)
        self.fuel = bytearray(W)
        self.ramps = array("I", [0] * 512)
        self.seed = seed & 0x3FFFFFFF
        self.fronts = bytearray(W)
        self.climbing = False
        self._ramp(0, rgb)
        self._ramp(256, rgb)

    def _ramp(self, at, rgb):
        # dark, up to the full color at half heat, then toward white at the hottest
        for h in range(256):
            if h < 16:
                c = (0, 0, 0)
            elif h < 130:
                c = mix((0, 0, 0), rgb, 60 + (h - 16) * 196 // 114)
            elif h < 190:
                c = rgb
            else:
                c = mix(rgb, (255, 255, 255), (h - 190) * 150 // 66)
            self.ramps[at + h] = packed(c)

    def recolor(self, rgb):
        """Burn in a new color, starting at the bottom row."""
        self.ramps[0:256] = self.ramps[256:512]
        self._ramp(256, rgb)
        for x in range(W):
            self.fronts[x] = H + self._random(4)
        self.climbing = True

    def climb(self):
        left = 0
        for x in range(W):
            f = self.fronts[x]
            if f and self._random(3):
                f -= 1
                self.fronts[x] = f
            left |= f
        self.climbing = left > 0

    def _random(self, n):
        self.seed = (self.seed * 214013 + 2531011) & 0x3FFFFFFF
        return (self.seed >> 14) % n

    def step(self, power):
        """One frame of fire; power 0 (out) to 255 (the flames reach the top)."""
        fuel = self.fuel
        for x in range(W):
            f = fuel[x]
            fuel[x] = f - (f >> 3) - (f > 0)
        for _ in range(1 + power // 100):
            x = self._random(W)
            hot = power * 3 // 5 + self._random(power * 2 // 5 + 1)
            for dx, part in ((-2, 1), (-1, 3), (0, 4), (1, 3), (2, 1)):
                if 0 <= x + dx < W:
                    h = hot * part // 4
                    if h > fuel[x + dx]:
                        fuel[x + dx] = h
        self.heat[W * H : W * H + W] = fuel
        self.heat[W * H + W :] = fuel
        self.seed = _rise(self.heat, COOL, self.seed)

    def paint(self, out):
        _paint(self.heat, self.ramps, out, self.fronts)
