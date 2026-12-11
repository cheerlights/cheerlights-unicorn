# The scenes. Each one draws a frame into an array of pixels from the recent CheerLights colors.
# No hardware and no network here, so they also run on a computer for tests and previews.
import math
from array import array
from random import getrandbits

import cheerlights_pixel as font
import micropython
from flames import Flames
from grid import CELLS, COLORS, H, W, centered, draw_columns, fade, fill, mix, packed, put, shade, unpacked
from lofi import MELODY, Tune

WHITE = (255, 255, 255)
GRAY = (170, 170, 170)
BULB = "\ue005"  # the CheerLights bulb in the pixel font
TREE = "\U0001f384"
SINE = bytes(int(127.5 + 127.5 * math.sin(i * math.pi / 128)) for i in range(256))


def chance(n):
    """True about once in n calls."""
    return getrandbits(16) % n == 0


def rand(n):
    return getrandbits(16) % n


class Scene:
    announce = False  # show a new color's name over the scene...
    announce_after = 15  # ...this many frames after it arrives
    due = None  # notes to play now, from a scene with music
    noise = None  # a sound for the app to play: the scene sets it, the app clears it

    def __init__(self, colors, out, message=""):
        self.colors = colors  # recent Colors, newest first; the app adds to it
        self.out = out
        self.message = message
        self.tick = 0
        fill(out, 0)
        self.start()

    def start(self):
        pass

    def new_color(self):
        """colors[0] just changed."""

    def frame(self):
        self.tick += 1
        self.draw()


# --- power-up


class Hello:
    """The power-up show: the CheerLights bulb runs through every color, then the name glides in
    with its letters changing color. It keeps going until settle() gives it the current color."""

    ORDER = ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta", "pink", "oldlace", "white")
    EACH = 5  # frames the bulb stays on each color
    SHORTEST = 135  # frames before it may settle
    SETTLE = 28  # frames the name holds in the current color

    def __init__(self, out):
        self.out = out
        self.tick = 0
        self.settled = None
        self.left_to_go = self.SETTLE
        led_of = {name: led for name, led in COLORS.values()}
        self.leds = [led_of[n] for n in self.ORDER]
        self.letters = []  # (columns, place from the bulb's left edge)
        at = 0
        for c in BULB + " CheerLights":
            columns = font.columns(c)
            if c != " ":
                self.letters.append((columns, at))
            at += len(columns) + (1 if c != " " else 0)
        self.width = at - 1

    @property
    def ready(self):
        return self.tick >= self.SHORTEST

    @property
    def done(self):
        return self.left_to_go <= 0

    def settle(self, led):
        self.settled = led

    def draw(self):
        out, leds = self.out, self.leds
        self.tick += 1
        show = self.EACH * len(leds)
        fill(out, 0)
        middle = (W - 5) // 2
        far = W - self.width  # where the name's last letter is on the grid
        if self.tick <= show:
            left = middle
        else:
            left = middle - (self.tick - show)
            if left < far:  # then drift between the two ends of the name
                swing = (far - left) // 3 % (-2 * far)
                left = far + (swing if swing < -far else -2 * far - swing)
        step = self.tick // self.EACH
        bulb = self.settled or leds[min(step, len(leds) - 1) if self.tick <= show else step % len(leds)]
        for x in range(max(0, left - 13), min(W, left + 18)):  # light around the bulb
            glow = 13 - abs(x - left - 2)
            if glow > 0:
                value = shade(bulb, 40 + glow * 5)
                for y in range(abs(x - left - 2) // 3, H - abs(x - left - 2) // 3):
                    out[y * W + x] = value
        late = max(0, 30 - 2 * (self.tick - show)) if self.tick > show else W  # the name waits, then catches up
        for i, (columns, at) in enumerate(self.letters):
            if i:
                at += late
            if left + at >= W or left + at + len(columns) <= 0:
                continue
            led = bulb if i == 0 else self.settled or leds[(i - step) % len(leds)]
            draw_columns(out, columns, left + at, 1, packed(led))
        if self.settled:
            self.left_to_go -= 1


# --- fire


class Fire(Scene):
    """Flames in the current color; a new color climbs them, then its name shows."""

    NAME_FRAMES = 110
    FADE = 12  # frames for the name to come and go
    EMBERS = 120  # how hot the fire stays under a name
    always_named = False

    def start(self):
        self.flames = Flames(self.colors[0].led, getrandbits(16))
        self.power = 0
        self.name_left = 0
        self.level = 0
        self.text = self.next_text = centered(self.colors[0].name)

    def new_color(self):
        self.flames.recolor(self.colors[0].led)
        self.next_text = centered(self.colors[0].name)
        self.name_left = self.NAME_FRAMES

    def draw(self):
        flames, out = self.flames, self.out
        named = self.always_named or (self.name_left and not flames.climbing)
        self.power += max(-12, min(8, (self.EMBERS if named else 255) - self.power))
        flames.step(self.power)
        if flames.climbing:
            flames.climb()
        elif self.name_left:
            self.name_left -= 1
        if self.next_text is not self.text:
            named = False  # the old name goes first
            if not self.level:
                self.text = self.next_text
        if flames.climbing:
            named = False
        self.level = min(self.FADE, self.level + 1) if named else max(0, self.level - 1)
        flames.paint(out)
        if self.level:
            # quiet the fire behind the name, then bring the name up to the full color
            fade(out, 256 - 220 * self.level // self.FADE, 0, W * 9)
            columns, left = self.text
            led, t = self.colors[0].led, 256 * self.level // self.FADE
            if t == 256:
                draw_columns(out, columns, left, 1, packed(led))
                return
            for i, col in enumerate(columns):
                for y in range(8):
                    at = (1 + y) * W + left + i
                    if col >> y & 1 and 0 <= left + i < W:
                        out[at] = packed(mix(unpacked(out[at]), led, t))


class Name(Fire):
    """The current color's name over embers."""

    always_named = True


# --- plain


class Plain(Scene):
    """The whole grid in the current color."""

    announce = True

    def start(self):
        self.was = self.now = self.colors[0].led
        self.blend = 256

    def new_color(self):
        self.was, self.now, self.blend = mix(self.was, self.now, self.blend), self.colors[0].led, 0

    def draw(self):
        self.blend = min(256, self.blend + 8)
        fill(self.out, packed(mix(self.was, self.now, self.blend)))


# --- bulbs


class Bulbs(Scene):
    """Recent colors as CheerLights bulbs on a wire, newest first, scrolling and twinkling."""

    PITCH = 9
    FLASH = 60
    SCROLL = 70  # 256ths of a pixel a frame: about 7 pixels a second

    def start(self):
        self.shape = font.glyph(BULB)
        self.offset = -24 * 256  # 256ths of a pixel; puts the newest bulb in the middle
        self.flash = 0
        self.glint = (-1, 0)
        self.inside = []  # for each column, the rows between the bulb's outline
        for col in self.shape:
            rows = [y for y in range(2, 8) if col >> y & 1]
            self.inside.append([y for y in range(rows[0], rows[-1]) if not col >> y & 1] if rows else [])

    def new_color(self):
        self.offset = -24 * 256
        self.flash = self.FLASH

    def light(self, k, left):
        """Bulb k's color and how bright it is, from 0 to 256; left is where it is on the grid."""
        glow = 120 + (SINE[(self.tick * 4 + k * 89) & 255] * 136 >> 8)
        if self.flash:
            # the new color runs out along the string from the middle, then each bulb returns to its own
            wave = (self.FLASH - self.flash) - abs(left - 24) // 2
            if 0 <= wave < 26:
                return self.colors[0].led, 256 - wave * 4
        return self.colors[k % len(self.colors)].led, glow

    def draw(self):
        out = self.out
        fill(out, 0)
        if self.flash:
            self.flash -= 1
        else:
            self.offset += self.SCROLL
        offset = self.offset >> 8
        first = offset // self.PITCH
        if self.glint[1]:
            self.glint = (self.glint[0], self.glint[1] - 1)
        elif chance(12):
            self.glint = (first + rand(7), 5)
        for x in range(W):  # the wire dips to each bulb
            d = (x + offset) % self.PITCH
            out[(1 if 1 <= d <= 3 else 0) * W + x] = 0x2C4A2C
        for k in range(first, first + W // self.PITCH + 2):
            left = k * self.PITCH - offset
            led, glow = self.light(k, left)
            for i, col in enumerate(self.shape):
                x = left + i
                if not 0 <= x < W:
                    continue
                for y in range(8):
                    if col >> y & 1:
                        out[(2 + y) * W + x] = 0x46503C if y < 2 else shade(led, glow)
                for y in self.inside[i]:
                    out[(2 + y) * W + x] = shade(led, glow * 5 >> 3)
            if self.glint[0] == k and self.glint[1]:
                for dx, dy in ((1, 5), (2, 4)):
                    put(out, left + dx, dy + 1, 0xFFFFFF)


class OneString(Bulbs):
    """The string of bulbs all in the current color, each twinkling at its own pace."""

    def start(self):
        super().start()
        self.old = self.colors[0].led
        self.now = self.old

    def new_color(self):
        self.old, self.now = self.now, self.colors[0].led
        self.flash = self.FLASH

    def light(self, k, left):
        glow = 60 + (SINE[(self.tick * (3 + k * 5 % 4) + k * 89) & 255] * 196 >> 8)
        if self.flash:
            # the new color runs out along the string from the middle, and stays
            wave = (self.FLASH - self.flash) - abs(left - 24) // 2
            if wave < 0:
                return self.old, glow
            glow = max(glow, 256 - wave * 6)
        return self.now, glow


class Lights(OneString):
    """Six bulbs in the current color that stay where they hang and twinkle."""

    SCROLL = 0

    def start(self):
        super().start()
        self.offset = -1 * 256  # six bulbs, evenly across the grid


# --- ticker


class Ticker(Scene):
    """Scrolling text: the current color and the ones before it, each name in its own color."""

    def start(self):
        self.offset = -W
        self.compose()

    def new_color(self):
        self.offset = -20
        self.compose()

    def compose(self):
        colors = self.colors
        parts = [(BULB + " ", colors[0].led), ("CheerLights is ", GRAY), (colors[0].name, colors[0].led)]
        if self.message:
            parts += [("   ♥ ", colors[0].led), (self.message, WHITE)]
        before = colors[1:9]
        if before:
            parts.append(("   ★ before that ", GRAY))
            for c in before:
                parts.append((c.name + "  ", c.led))
        self.columns = bytearray()
        self.paint = bytearray()
        self.inks = []
        for text, led in parts:
            columns = font.columns(text)
            columns.append(0)
            self.inks.append(packed(led))
            self.columns.extend(columns)
            self.paint.extend(bytes([len(self.inks) - 1]) * len(columns))

    def draw(self):
        out = self.out
        fill(out, 0)
        if self.tick & 1:
            self.offset += 1
            if self.offset >= len(self.columns):
                self.offset = -W
        step = self.tick // 5
        for x in range(W):  # marching lights above and below
            if (x + step) % 4 == 0:
                out[x] = shade(self.colors[(x + step) // 4 % len(self.colors)].led, 170)
            if (x - step) % 4 == 0:
                out[10 * W + x] = shade(self.colors[(x - step) // 4 % len(self.colors)].led, 170)
        start = self.offset
        for x in range(max(0, -start), min(W, len(self.columns) - start)):
            col = self.columns[start + x]
            if col:
                ink = self.inks[self.paint[start + x]]
                at = 2 * W + x
                while col:
                    if col & 1:
                        out[at] = ink
                    col >>= 1
                    at += W


# --- train

ENGINE = (
    "######...gg.",
    ".ww#.....gg.",
    ".ww#..##.gg.",
    ".###########",
    ".###########",
    ".##########l",
    "gggggggggggg",
    ".kK..kK..kK.",
)
CAR = (
    "..........",
    "..b...b...",
    "...b.b....",
    ".###b###..",
    ".bbbbbbb..",
    ".###b###..",
    "gggggggggg",
    ".kK...kK..",
)
CAR_W = 10


class Train(Scene):
    """The CheerLights Express: a present on board for each recent color."""

    announce = True
    STARS = ((4, 1), (13, 0), (21, 2), (30, 0), (38, 1), (46, 0), (51, 3), (9, 3))

    def start(self):
        self.smoke = []
        self.load()

    def load(self):
        self.x = -2 * 256  # the front of the engine, in 256ths of a pixel
        self.cars = [c.led for c in self.colors[:8]]

    def new_color(self):
        x = self.x >> 8
        self.noise = "whistle"
        for _ in range(10):  # a blast of smoke in the new color
            self.puff(x - 3 + rand(3))

    def puff(self, x):
        if -4 < x < W and len(self.smoke) < 26:
            self.smoke.append([x << 8, 256, -60 - rand(70), -14 - rand(22), 40 + rand(14)])

    def sprite(self, shape, left, led, trim):
        wheel = self.x >> 9 & 1
        ink = {
            "#": packed(led),
            "g": 0x50505A,
            "w": 0xFFB428,
            "l": 0xFFFFDC,
            "b": packed(trim),
            "k": 0x8C8C96 if wheel else 0x3C3C46,
            "K": 0x3C3C46 if wheel else 0x8C8C96,
        }
        for y, row in enumerate(shape):
            at = (2 + y) * W
            for i in range(max(0, -left), min(len(row), W - left)):
                c = row[i]
                if c != ".":
                    self.out[at + left + i] = ink[c]

    def draw(self):
        out = self.out
        fill(out, 0)
        for i, (x, y) in enumerate(self.STARS):
            out[y * W + x] = shade(WHITE, 60 + (SINE[(self.tick * 3 + i * 71) & 255] >> 1))
        for x in range(W):
            out[10 * W + x] = 0x5A3C1E if x % 3 == 0 else 0x32323A
        self.x += 130  # about 13 pixels a second
        front = self.x >> 8
        if self.tick % 5 == 0:
            self.puff(front - 2)
        led = self.colors[0].led
        for s in self.smoke:
            s[0] += s[2]
            s[1] += s[3]
            s[4] -= 1
            t = min(256, s[4] * 7)
            put(out, s[0] >> 8, s[1] >> 8, shade(mix(GRAY, led, 190), t))
        self.smoke = [s for s in self.smoke if s[4] > 0 and s[1] >= 0]
        self.sprite(ENGINE, front - 11, led, WHITE)
        left = front - 12 - CAR_W
        for car in self.cars:
            if left > W:
                left -= CAR_W
                continue
            if left < -CAR_W:
                break
            trim = (255, 0, 0) if min(car) > 100 else (255, 235, 190)
            self.sprite(CAR, left, car, trim)
            left -= CAR_W
        if front - 12 - CAR_W * len(self.cars) > W + 6:
            self.load()


# --- snow


class Snow(Scene):
    """Snow in the current color, settling in layers: the pile is the history."""

    announce = True
    DEEPEST = 4  # rows
    LAYER = 2 * W  # flakes a color may settle before its snow melts on landing

    def start(self):
        self.pile = bytearray(CELLS)  # 0 empty, else an index into inks
        self.inks = [0]
        self.flakes = [self.flake(rand(H)) for _ in range(16)]
        old = self.colors[1:4]
        for k, c in enumerate(reversed(old)):  # a row of snow for each of the last few colors
            self.inks.append(packed(mix((0, 0, 0), c.led, 200)))
            row = H - 1 - k
            for x in range(W):
                self.pile[row * W + x] = k + 1
        for i in range(W):  # an uneven top
            if old and rand(3) == 0:
                self.pile[(H - len(old)) * W + i] = 0
        self.settled = 0
        self.ink = 0
        self.layer()

    def layer(self):
        self.inks.append(packed(mix((0, 0, 0), self.colors[0].led, 215)))
        self.ink = len(self.inks) - 1
        self.settled = 0
        if self.ink > 250:  # long runs: start the numbering again with an even pile
            self.start()

    def new_color(self):
        self.layer()

    def flake(self, y=0):
        return [rand(W) << 8, y << 8, 30 + rand(50), rand(256)]

    def sink(self):
        self.pile[W:] = self.pile[:-W]
        self.pile[:W] = bytes(W)

    def land(self, x, y):
        pile = self.pile
        if self.settled < self.LAYER:
            for _ in range(3):  # roll downhill
                for dx in (-1, 1) if getrandbits(1) else (1, -1):
                    if 0 <= x + dx < W and y + 1 < H and not pile[(y + 1) * W + x + dx]:
                        x, y = x + dx, y + 1
                        while y + 1 < H and not pile[(y + 1) * W + x]:
                            y += 1
                        break
                else:
                    break
            pile[y * W + x] = self.ink
            self.settled += 1
            if y < H - self.DEEPEST:
                self.sink()

    def draw(self):
        out, pile, inks = self.out, self.pile, self.inks
        fill(out, 0)
        tree = font.glyph(TREE)
        for n, left in enumerate((6, 37)):
            draw_columns(out, tree, left, 1, 0x0A8C28)
            for k in range(4):  # lights on the trees, in the recent colors
                x, y = ((3, 1), (2, 3), (4, 5), (1, 6))[k]
                glow = SINE[(self.tick * 5 + k * 64 + n * 32) & 255]
                put(out, left + x, y, shade(self.colors[(k + n) % len(self.colors)].led, 90 + (glow * 5 >> 3)))
        led = self.colors[0].led
        for i in range(W * 4, CELLS):
            if pile[i]:
                out[i] = inks[pile[i]]
        bright = packed(mix(led, WHITE, 60))
        for f in self.flakes:
            f[1] += f[2]
            f[3] += 5
            x, y = (f[0] + SINE[f[3] & 255]) >> 8, f[1] >> 8
            x = min(W - 1, x)
            if y >= H or pile[y * W + x]:
                self.land(x, max(0, y - 1))
                f[:] = self.flake()
                continue
            out[y * W + x] = bright
        if chance(5):  # a sparkle on the snow
            i = W * 4 + rand(W * 7)
            if pile[i]:
                out[i] = 0xFFFFFF


# --- fireworks


class Fireworks(Scene):
    """Bursts in the recent colors, and a volley for each new one."""

    announce = True
    announce_after = 95  # the volley first

    def start(self):
        self.rockets = []
        self.sparks = []
        self.volley = 2
        self.wait = 5

    def new_color(self):
        self.volley = 6
        self.wait = 0

    def draw(self):
        out = self.out
        fade(out, 205, 0, CELLS)
        self.wait -= 1
        if self.wait <= 0 and len(self.rockets) < 4:
            color = self.colors[0] if self.volley else self.colors[rand(len(self.colors))]
            self.rockets.append([(4 + rand(W - 8)) << 8, (H - 1) << 8, -110 - rand(50), 1 + rand(4), color.led])
            self.wait = 5 + rand(6) if self.volley else 8 + rand(22)
            self.volley = max(0, self.volley - 1)
        for r in self.rockets:
            r[1] += r[2]
            put(out, r[0] >> 8, r[1] >> 8, 0xC8A064)
            if r[1] >> 8 <= r[3]:
                self.burst(r)
        self.rockets = [r for r in self.rockets if r[1] >> 8 > r[3]]
        for s in self.sparks:
            s[0] += s[2]
            s[1] += s[3]
            s[2] = s[2] * 15 >> 4
            s[3] += 5
            s[4] -= 1
            t = min(256, s[4] * 18)
            rgb = mix(s[5], WHITE, 150) if s[4] > s[6] - 4 else s[5]
            if s[4] > 8 or getrandbits(1):  # crackle at the end
                put(out, s[0] >> 8, s[1] >> 8, shade(rgb, t))
        self.sparks = [s for s in self.sparks if s[4] > 0 and s[1] >> 8 < H]

    def burst(self, r):
        self.noise = "pop"
        count = 24 if len(self.sparks) < 60 else 10
        reach = 150 + rand(130)
        for k in range(count):
            a = (k + rand(100) / 100) * 2 * math.pi / count
            push = reach * (35 + rand(66)) // 100
            life = 20 + rand(16)
            self.sparks.append([r[0], r[1], int(math.cos(a) * push), int(math.sin(a) * push * 0.6), life, r[4], life])


# --- waves


@micropython.viper
def _waves(out: ptr32, ramp: ptr32, sine: ptr8, t: int):
    i = 0
    y = 0
    while y < 11:
        x = 0
        while x < 53:
            a = int(sine[(x * 4 + t) & 255])
            b = int(sine[(x * 3 + y * 13 - t * 2) & 255])
            c = int(sine[(y * 17 - x * 2 + t) & 255])
            out[i] = ramp[((a + b + c) // 3 + (t >> 1)) & 255]
            i += 1
            x += 1
        y += 1


class Waves(Scene):
    """The latest four colors flowing into each other."""

    announce = True

    def start(self):
        self.ramp = array("I", [0] * 256)
        self.target = self.four()
        self.shown = list(self.target)
        self.stale = 0  # frames of blending left to do
        for k in range(4):
            self.shade_quarter(k)

    def four(self):
        return [self.colors[k % len(self.colors)].led for k in range(4)]

    def new_color(self):
        self.target = self.four()
        self.stale = 1

    def shade_quarter(self, k):
        """The shades from color k to the next one."""
        a, b = self.shown[k], self.shown[(k + 1) & 3]
        for i in range(64):
            t = i * 4
            # a little darker where two colors meet
            self.ramp[k * 64 + i] = shade(mix(a, b, t), min(256, abs(t - 128) + 128))

    def draw(self):
        if self.stale:
            # one quarter of the shades a frame: all of them at once takes longer than a frame
            k = self.tick & 3
            now, want = self.shown[k], self.target[k]
            self.shown[k] = tuple(p + (q - p) // 4 if abs(q - p) > 6 else q for p, q in zip(now, want))
            self.shade_quarter(k)
            self.stale = 5 if self.shown != self.target else self.stale - 1
        _waves(self.out, self.ramp, SINE, self.tick)


# --- one color: ripple, twinkle, breathe

LEVELS = 64  # shades in a ramp, dark to bright


class Shades:
    """Two ramps of one color each, the old color's and then the new one's, for the scenes below."""

    def __init__(self, led):
        self.ramps = array("I", [0] * (2 * LEVELS))
        self.next(led)
        self.next(led)

    def next(self, led):
        ramps = self.ramps
        ramps[0:LEVELS] = ramps[LEVELS:]
        for i in range(LEVELS):
            rgb = mix((0, 0, 0), led, i * 256 // 52) if i < 52 else mix(led, WHITE, (i - 52) * 14)
            ramps[LEVELS + i] = packed(rgb)


@micropython.viper
def _ripple(out: ptr32, ramps: ptr32, drops: ptr32):
    # drops: (x, y, radius, strength) for four rings, then the ring a new color rides in on
    i = 0
    y = 0
    while y < 11:
        x = 0
        while x < 53:
            level = 12
            n = 0
            new = 0
            while n < 5:
                at = n * 4
                dx = x - int(drops[at])
                dy = y - int(drops[at + 1])
                if dx < 0:
                    dx = 0 - dx
                if dy < 0:
                    dy = 0 - dy
                if dx > dy:
                    far = dx * 246 + dy * 102  # close to the true distance, in 256ths of a pixel
                else:
                    far = dy * 246 + dx * 102
                off = far - int(drops[at + 2])
                if n == 4 and off < 0:
                    new = 64
                if off < 0:
                    off = 0 - off
                if off < 640:
                    level += int(drops[at + 3]) * (640 - off) // 640
                n += 1
            if level > 63:
                level = 63
            out[i] = ramps[new + level]
            i += 1
            x += 1
        y += 1


class Ripple(Scene):
    """Rings spreading from raindrops; a new color spreads as a ring of its own."""

    announce = True
    announce_after = 75

    def start(self):
        self.shades = Shades(self.colors[0].led)
        self.drops = array("I", [0] * 20)
        self.drops[18] = 99 << 8  # the last new color has already covered the grid
        self.wait = 0

    def new_color(self):
        self.shades.next(self.colors[0].led)
        self.drops[16], self.drops[17] = 12 + rand(29), 3 + rand(5)
        self.drops[18], self.drops[19] = 0, 60

    def draw(self):
        drops = self.drops
        self.wait -= 1
        for at in (0, 4, 8, 12):
            if drops[at + 3]:
                drops[at + 2] += 110
                if self.tick & 1:
                    drops[at + 3] -= 1
            elif self.wait <= 0:
                drops[at], drops[at + 1], drops[at + 2], drops[at + 3] = rand(W), rand(H), 0, 34 + rand(16)
                self.wait = 14 + rand(26)
        if drops[18] < 60 << 8:
            drops[18] += 170
        else:
            drops[19] = 0
        _ripple(self.out, self.shades.ramps, drops)


@micropython.viper
def _twinkle(out: ptr32, ramps: ptr32, stars: ptr8, t: int):
    # stars: each pixel's place in its cycle, its speed, and whether it has the new color; then the glow curve
    i = 0
    while i < 583:
        level = int(stars[1749 + ((int(stars[i]) + t * int(stars[583 + i])) & 255)])
        if level == 0:
            stars[1166 + i] = 1  # a star takes the new color while it is dark
        out[i] = ramps[(64 if stars[1166 + i] else 0) + level]
        i += 1


class Twinkle(Scene):
    """Every pixel a star with its own rhythm; each takes a new color the next time it goes dark."""

    def start(self):
        self.shades = Shades(self.colors[0].led)
        self.stars = bytearray(3 * CELLS + 256)
        for i in range(CELLS):
            self.stars[i] = rand(256)
            self.stars[CELLS + i] = 1 + rand(3)
            self.stars[2 * CELLS + i] = 1
        for i in range(256):
            glow = SINE[i] * SINE[i] >> 8
            self.stars[3 * CELLS + i] = glow * glow * 63 // (254 * 254)

    def new_color(self):
        self.shades.next(self.colors[0].led)
        for i in range(2 * CELLS, 3 * CELLS):
            self.stars[i] = 0

    def draw(self):
        _twinkle(self.out, self.shades.ramps, self.stars, self.tick)


@micropython.viper
def _glow(out: ptr32, ramps: ptr32, depth: ptr8, level: int):
    i = 0
    while i < 583:
        v = level - int(depth[i])
        if v < 0:
            v = 0
        if v > 63:
            v = 63
        out[i] = ramps[64 + v]
        i += 1


class Breathe(Scene):
    """A glow that swells from the middle and sinks back; a new color comes in on the next breath."""

    def start(self):
        self.shades = Shades(self.colors[0].led)
        self.phase = 64 * 8
        self.waiting = False
        self.depth = bytearray(CELLS)  # how much darker each pixel is than the middle
        for y in range(H):
            for x in range(W):
                dx, dy = (x - 26) / 26, (y - 5) / 5
                self.depth[y * W + x] = int(34 * min(1.6, dx * dx + dy * dy * 0.45))

    def new_color(self):
        self.waiting = True

    def draw(self):
        self.phase += 60 if self.waiting else 16  # a breath is about five seconds
        place = self.phase >> 3 & 255
        if self.waiting and 184 < place < 200:  # the bottom of the breath
            self.shades.next(self.colors[0].led)
            self.waiting = False
        _glow(self.out, self.shades.ramps, self.depth, 12 + (SINE[place] * 46 >> 8))


# --- comets


class Comets(Scene):
    """Comets with fading tails, most in the current color; a new color arrives as a shower."""

    announce = True
    announce_after = 60

    def start(self):
        self.comets = []
        self.wait = 0
        self.shower = 0

    def new_color(self):
        self.shower = 9
        self.wait = 0

    def draw(self):
        out = self.out
        fade(out, 212, 0, CELLS)
        self.wait -= 1
        if self.wait <= 0 and len(self.comets) < 9:
            color = self.colors[0] if self.shower or rand(3) else self.colors[rand(len(self.colors))]
            self.comets.append([-rand(6) << 8, rand(H) << 8, 150 + rand(220), rand(50) - 25, color.led])
            self.wait = 4 if self.shower else 7 + rand(14)
            self.shower = max(0, self.shower - 1)
        for c in self.comets:
            before = c[0] >> 8
            c[0] += c[2]
            c[1] += c[3]
            x, y = c[0] >> 8, c[1] >> 8
            for step in range(before, x):  # no gaps in a fast comet's tail
                put(out, step, y, packed(c[4]))
            put(out, x, y, packed(mix(c[4], WHITE, 150)))
        self.comets = [c for c in self.comets if c[0] >> 8 < W + 2]


# --- lo-fi

TAPE = (
    "#################",
    "#ooooooooooooooo#",
    "#ooooooooooooooo#",
    "#...............#",
    "#...............#",
    "#.....-----.....#",
    "#...............#",
    "#...............#",
    "###..#######..###",
)
REEL = ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))


class LoFi(Scene):
    """A night city and a cassette, playing a lo-fi tune the recent colors write."""

    CITY = 34  # columns of skyline
    clock = None  # milliseconds; the app sets it, and without it the frames keep time

    def start(self):
        self.tune = Tune(self.colors)
        self.notes = []  # (x in 256ths, y, color) drifting across the sky
        self.beat = 0
        self.due = []  # notes for the app to play
        self.drops = [[rand(self.CITY), rand(H)] for _ in range(7)]
        self.roofs = []
        self.walls = []
        self.windows = []  # (pixel, which color)
        x = 0
        while x < self.CITY:
            wide, top = 4 + rand(4), 4 + rand(4)
            if self.roofs and top == self.roofs[-1]:
                top = 4 + (top - 3) % 4  # never level with its neighbor
            wall = (0x343450, 0x28283E)[len(self.walls) and self.walls[-1] == 0x343450]
            for dx in range(min(wide, self.CITY - x)):
                self.roofs.append(top)
                self.walls.append(wall)
                if dx & 1 and dx < wide - 1:
                    for y in range(top + 1, H, 2):
                        if rand(5):
                            self.windows.append(((y * W) + x + dx, rand(8)))
            x += wide

    def draw(self):
        out, colors = self.out, self.colors
        now = self.clock() if self.clock else self.tick * 40
        self.due = self.tune.events(now)
        for voice, hz, _, k in self.due:
            if voice == "kick":
                self.beat = 256
            elif voice == "lead":
                self.notes.append([(self.CITY - 1) << 8, 4 - MELODY.index(hz) // 2, colors[k].led])
        self.beat = self.beat * 225 >> 8
        fill(out, 0)
        led = colors[0].led
        roof = shade(led, 110 + (self.beat >> 1))  # rooflines pulse with the kick
        for x in range(self.CITY):
            top = self.roofs[x]
            at = top * W + x
            out[at] = roof
            at += W
            while at < CELLS:
                out[at] = self.walls[x]
                at += W
        for drop in self.drops:
            drop[1] += 1
            if drop[1] >= H or drop[1] >= self.roofs[drop[0]]:
                drop[0], drop[1] = rand(self.CITY), 0
            out[drop[1] * W + drop[0]] = shade(led, 130)
        for n, (i, k) in enumerate(self.windows):
            out[i] = shade(
                colors[k % len(colors)].led, 170 + (SINE[(self.tick + n * 47) & 255] >> 2) + (self.beat >> 4)
            )
        for note in self.notes:
            note[0] -= 110
            x = note[0] >> 8
            put(out, x, note[1], packed(mix(note[2], WHITE, 40)))
            put(out, x + 1, note[1], shade(note[2], 190))
        self.notes = [n for n in self.notes if n[0] > 0]
        self.tape(led)

    def tape(self, led):
        out, colors, left = self.out, self.colors, 35
        ink = {"#": shade(led, 190), "-": 0x46321E}
        for y, row in enumerate(TAPE):
            at = (1 + y) * W + left
            for i, c in enumerate(row):
                if c == "o":  # the label: a stripe for each recent color
                    out[at + i] = shade(colors[(i - 1) // 2 % len(colors)].led, 200)
                elif c != ".":
                    out[at + i] = ink[c]
        turn = self.tick // 4
        for cx in (left + 4, left + 12):
            for n, (dx, dy) in enumerate(REEL):
                out[(6 + dy) * W + cx + dx] = 0xE6DCC8 if (n + turn) % 4 == 0 else 0x50483C


SCENES = {
    "fire": Fire,
    "bulbs": Bulbs,
    "string": OneString,
    "lights": Lights,
    "ticker": Ticker,
    "train": Train,
    "snow": Snow,
    "fireworks": Fireworks,
    "waves": Waves,
    "ripple": Ripple,
    "twinkle": Twinkle,
    "comets": Comets,
    "breathe": Breathe,
    "lofi": LoFi,
    "name": Name,
    "plain": Plain,
}


def overlay(out, text, rgb, level):
    """text across the middle of a scene, which dims behind it; level is 0 to 256."""
    fade(out, 256 - (level * 215 >> 8), 0, CELLS)
    columns, left = centered(text)
    if level > 100:
        draw_columns(out, columns, left, 2, shade(rgb, level))
