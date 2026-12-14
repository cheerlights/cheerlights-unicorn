# The CheerLights program for the Galactic Unicorn. main.py calls main(); the setup tool also calls
# preview() over USB.
#
# Buttons: A next scene, B the one before, C tour the scenes, D the color's name,
# LUX + and - brightness, VOL + and - sound, ZZZ lights off and on.
import gc
import sys
import time

from galactic import GalacticUnicorn

# The grid's driver needs one 10 KB piece of memory, so it goes first, before the other modules load.
unicorn = GalacticUnicorn()

try:
    import asyncio
except ImportError:  # MicroPython before 1.21
    import uasyncio as asyncio

    sys.modules["asyncio"] = asyncio

from array import array

import settings
import watch
from colors import parse_hex
from feed import Feed, log
from grid import CELLS, Color, centered, draw_columns, fill, shade
from picographics import DISPLAY_GALACTIC_UNICORN, PicoGraphics
from scenes import BULB, SCENES, SINE, Hello, overlay
from sound import EFFECTS, TUNE, Sound

FRAME_MS = 40
KEEP = 16  # how many recent colors the scenes can use
LABEL_FRAMES = 30  # how long a scene's name shows after a button press
NAME_FRAMES = 70
SAVE_AFTER = 75  # frames after the last button press before the settings are saved
TOUR_SECONDS = 20  # seconds on each scene when the C button starts a tour

BUTTONS = {
    "next": GalacticUnicorn.SWITCH_A,
    "back": GalacticUnicorn.SWITCH_B,
    "tour": GalacticUnicorn.SWITCH_C,
    "name": GalacticUnicorn.SWITCH_D,
    "sleep": GalacticUnicorn.SWITCH_SLEEP,
    "brighter": GalacticUnicorn.SWITCH_BRIGHTNESS_UP,
    "dimmer": GalacticUnicorn.SWITCH_BRIGHTNESS_DOWN,
    "louder": GalacticUnicorn.SWITCH_VOLUME_UP,
    "quieter": GalacticUnicorn.SWITCH_VOLUME_DOWN,
}
HELD = ("brighter", "dimmer", "louder", "quieter")  # these repeat while held


class Panel:
    def __init__(self, cfg, save=True, hello=True):
        self.cfg = cfg
        self.save = save
        self.out = array("I", [0] * CELLS)
        self.graphics = PicoGraphics(DISPLAY_GALACTIC_UNICORN, buffer=self.out)
        self.sound = Sound(unicorn, cfg["volume"], FRAME_MS)
        self.colors = []
        self.hello = Hello(self.out) if hello else None  # the power-up show, until the first color is in
        self.scene = None
        self.status = lambda: "connecting"
        self.down = {}
        self.label = None  # (text, rgb, frames so far, frames in all, frames to wait)
        self.asleep = False
        self.unsaved = 0
        self.tour_frames = 0
        self.tick = 0
        self.room = None  # a slow average of the light sensor
        self.set_brightness()

    # --- colors

    def set_color(self, rgb, fresh, history=()):
        if not self.colors:
            self.colors = [Color(c) for c in history][:KEEP]
            if not self.colors or self.colors[0].rgb != tuple(rgb):
                self.colors.insert(0, Color(rgb))
            if self.hello:
                return  # its frames go on to the scene
            self.open(self.cfg["scene"])
        elif fresh or self.colors[0].rgb != tuple(rgb):
            self.colors.insert(0, Color(rgb))
            del self.colors[KEEP:]
            if self.scene is None:
                return
            self.scene.new_color()
            if self.scene.announce:
                self.show_label(self.colors[0].name, self.colors[0].led, NAME_FRAMES, self.scene.announce_after)
        else:
            return
        if not self.asleep:
            self.sound.color(self.colors[0].name)

    # --- scenes

    def open(self, name):
        self.cfg["scene"] = name
        self.scene = None  # free the old scene before making the new one
        gc.collect()
        self.scene = SCENES[name](self.colors, self.out, self.cfg["message"])
        self.scene.clock = time.ticks_ms
        self.sound.use(EFFECTS if self.scene.due is None else TUNE)
        self.tour_frames = 0

    def step_scene(self, by):
        names = settings.SCENE_ORDER
        name = names[(names.index(self.cfg["scene"]) + by) % len(names)]
        self.open(name)
        if self.scene.due is not None and not self.cfg["volume"]:
            name = "VOL + \u266a"  # this one is for listening
        self.show_label(name, (200, 200, 200), LABEL_FRAMES)
        log("scene", name)

    def show_label(self, text, rgb, frames, wait=0):
        self.label = [text, rgb, 0, frames, wait]

    # --- brightness

    def set_brightness(self):
        level = self.cfg["brightness"] / 100
        if self.cfg["auto_dim"] == "on" and self.room is not None:
            level *= max(0.2, min(1.0, self.room / 400))
        unicorn.set_brightness(max(0.02, level))

    def read_room(self):
        light = unicorn.light()
        self.room = light if self.room is None else self.room + (light - self.room) * 0.05
        if self.cfg["auto_dim"] == "on":
            self.set_brightness()

    # --- buttons

    def press(self, what):
        cfg = self.cfg
        if what == "sleep":
            self.asleep = not self.asleep
            fill(self.out, 0)
            log("asleep" if self.asleep else "awake")
            return
        if self.asleep:  # any other button wakes it
            self.asleep = False
            return
        if what in ("brighter", "dimmer"):
            cfg["brightness"] = max(1, min(100, cfg["brightness"] + (2 if what == "brighter" else -2)))
            self.set_brightness()
        elif what in ("louder", "quieter"):
            cfg["volume"] = max(0, min(100, cfg["volume"] + (4 if what == "louder" else -4)))
            self.sound.set_volume(cfg["volume"])
            self.show_label("vol %d" % cfg["volume"], (200, 200, 200), LABEL_FRAMES)
        elif self.scene is None:
            return
        elif what == "next":
            self.step_scene(1)
        elif what == "back":
            self.step_scene(-1)
        elif what == "tour":
            cfg["tour"] = 0 if cfg["tour"] else TOUR_SECONDS
            self.tour_frames = 0
            self.show_label("tour on" if cfg["tour"] else "tour off", (200, 200, 200), LABEL_FRAMES)
            log("tour", cfg["tour"])
        elif what == "name":
            self.show_label(self.colors[0].name, self.colors[0].led, NAME_FRAMES)
            self.sound.color(self.colors[0].name)
            log("name", self.colors[0].name)
            return
        self.unsaved = SAVE_AFTER

    def read_buttons(self):
        for what, switch in BUTTONS.items():
            if unicorn.is_pressed(switch):
                held = self.down[what] = self.down.get(what, 0) + 1
                if held == 1 or (what in HELD and held > 10 and held % 3 == 0):
                    self.press(what)
            else:
                self.down[what] = 0

    def save_settings(self):
        if self.unsaved:
            self.unsaved -= 1
            if not self.unsaved and self.save:
                with open("config.json", "w") as f:
                    f.write(settings.dumps(self.cfg))
                log("settings saved")

    # --- drawing

    def hello_frame(self):
        hello = self.hello
        if not self.colors and hello.ready and self.status() == "no-wifi":
            self.no_wifi_frame()
            return
        if self.colors and hello.ready and not hello.settled:
            hello.settle(self.colors[0].led)
            self.sound.color(self.colors[0].name)
        hello.draw()
        if hello.done:
            self.hello = None
            self.open(self.cfg["scene"])

    def no_wifi_frame(self):
        out = self.out
        fill(out, 0)
        columns, left = centered(BULB + " no wi-fi")
        draw_columns(out, columns, left, 1, shade((255, 0, 0), 90 + (SINE[(self.tick * 4) & 255] * 5 >> 3)))

    def frame(self):
        self.tick += 1
        watch.frames += 1
        self.read_buttons()
        self.save_settings()
        if self.tick % 5 == 0:
            self.read_room()
        if self.asleep:
            unicorn.update(self.graphics)
            return
        scene = self.scene
        if scene is None:
            self.hello_frame()
        else:
            if self.cfg["tour"]:
                self.tour_frames += 1
                if self.tour_frames > self.cfg["tour"] * 1000 // FRAME_MS:
                    self.step_scene(1)
                    scene = self.scene
            scene.frame()
            for voice, hz, loud, _ in scene.due or ():
                self.sound.play(voice, hz, loud)
            if scene.noise:
                self.sound.effect(scene.noise)
                scene.noise = None
        label = self.label
        if label:
            if label[4]:
                label[4] -= 1
            else:
                label[2] += 1
                overlay(self.out, label[0], label[1], min(256, label[2] * 40, (label[3] - label[2]) * 30))
                if label[2] >= label[3]:
                    self.label = None
        self.sound.frame()
        unicorn.update(self.graphics)

    async def run(self, seconds=0):
        frames = worst = 0
        begin = since = time.ticks_ms()
        while not seconds or time.ticks_diff(time.ticks_ms(), begin) < seconds * 1000:
            start = time.ticks_ms()
            self.frame()
            took = time.ticks_diff(time.ticks_ms(), start)
            frames, worst = frames + 1, max(worst, took)
            if frames == 1500:
                log(
                    "%s: %.1f frames a second, slowest %d ms, light %d, memory free %d"
                    % (
                        self.cfg["scene"],
                        frames * 1000 / time.ticks_diff(time.ticks_ms(), since),
                        worst,
                        self.room or 0,
                        gc.mem_free(),
                    )
                )
                frames, worst, since = 0, 0, time.ticks_ms()
            await asyncio.sleep_ms(max(1, FRAME_MS - took))
        return frames, worst


def load_secrets():
    try:
        import secrets

        return secrets.WIFI_SSID, secrets.WIFI_PASSWORD
    except (ImportError, AttributeError):
        return None, None


async def _main(cfg):
    panel = Panel(cfg)
    ssid, password = load_secrets()
    if not ssid:
        log("no Wi-Fi settings: run the setup tool on your computer (cheerlights-unicorn wifi)")
        panel.status = lambda: "no-wifi"
        await panel.run()
        return
    feed = Feed(ssid, password, None, KEEP)
    feed.on_color = lambda rgb, fresh: panel.set_color(rgb, fresh, feed.history)
    panel.status = lambda: feed.state
    await asyncio.gather(panel.run(), feed.run())


def main():
    cfg = settings.load()
    log("starting:", cfg["scene"], "scene, brightness", cfg["brightness"], "volume", cfg["volume"])
    try:
        asyncio.run(_main(cfg))
    except Exception as e:  # anything unexpected: say what, then start over in a few seconds
        sys.print_exception(e)
        log("stopped by an error:", repr(e))
        time.sleep(5)
        import machine

        machine.reset()


# --- used by the setup tool over USB

SAMPLE = "#008000 #0000ff #ffa500 #800080 #00ffff #ffc0cb #ffff00 #ffffff #ff00ff #fdf5e6 #ff0000"


def preview(scene="fire", colors=SAMPLE, change="", seconds=0, change_at=0, **changes):
    """Show a scene with no network. colors: newest first. change: a new color part way through."""
    cfg = settings.load()
    changes["scene"] = scene
    changes["tour"] = 0
    for key, value in changes.items():
        cfg[key] = settings.check(key, value)
    panel = Panel(cfg, save=False, hello=False)
    known = [parse_hex(c) for c in colors.split()]
    panel.set_color(known[0], True, known)
    print("previewing", scene)

    async def go():
        if not change:
            return await panel.run(seconds)
        a = await panel.run(change_at)
        panel.set_color(parse_hex(change), True)
        b = await panel.run(seconds - change_at)
        return a[0] + b[0], max(a[1], b[1])

    frames, worst = asyncio.run(go())
    print("%s: %d frames, slowest %d ms, memory free %d" % (scene, frames, worst, gc.mem_free()))
    return panel
