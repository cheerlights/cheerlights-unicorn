"""The board's scenes, sounds and settings, run on a computer."""

import random
from array import array
from pathlib import Path

import cheerlights_pixel as font
import pytest
import scenes
import settings
import sound
from grid import CELLS, COLORS, Color, H, W, centered, fade, fill
from lofi import CHORDS, MELODY, Tune
from scenes import SCENES, Hello, overlay

PALETTE = list(COLORS)


def grid():
    return array("I", [0] * CELLS)


def recent(n, seed=1):
    return [Color(random.Random(seed + k).choice(PALETTE)) for k in range(n)]


def lit(out):
    return sum(1 for p in out if p)


# --- every scene


def test_scene_names_match_the_settings():
    assert list(SCENES) == list(settings.SCENES)
    assert list(settings.SCENE_ORDER) == list(settings.SCENES)


def test_the_board_steps_through_scenes_in_a_fixed_order():
    # MicroPython's dicts do not keep their order, which a test on a computer cannot see by running
    app = (Path(settings.__file__).parent / "app.py").read_text(encoding="utf-8")
    assert "settings.SCENES" not in app
    assert "list(SCENES" not in app


@pytest.mark.parametrize("name", SCENES)
@pytest.mark.parametrize("known", [1, 3, 16])
def test_scene_draws_through_new_colors(name, known):
    random.seed(known)
    out, colors = grid(), recent(known)
    scene = SCENES[name](colors, out, "Zoë ♥ 🎄")
    seen = 0
    for n in range(700):
        if n % 90 == 89:
            colors.insert(0, Color(random.choice(PALETTE)))
            del colors[16:]
            scene.new_color()
        scene.frame()
        assert max(out) <= 0xFFFFFF
        seen = max(seen, lit(out))
    assert seen > 40


@pytest.mark.parametrize("name", SCENES)
def test_scene_takes_a_color_outside_the_palette(name):
    out, colors = grid(), [Color((18, 52, 86))]
    scene = SCENES[name](colors, out, "")
    for _ in range(60):
        scene.frame()
    assert lit(out)
    assert colors[0].name == "#123456"


@pytest.mark.parametrize(
    "name",
    ["fire", "name", "bulbs", "string", "ticker", "plain", "fireworks", "ripple", "twinkle", "comets", "breathe"],
)
def test_new_color_reaches_the_grid(name):
    # from red alone to blue: blue light has to show up
    out, colors = grid(), [Color((255, 0, 0))]
    scene = SCENES[name](colors, out, "")
    for _ in range(40):
        scene.frame()
    colors.insert(0, Color((0, 0, 255)))
    scene.new_color()
    blue = 0
    for _ in range(80):
        scene.frame()
        blue = max(blue, sum(1 for p in out if (p & 255) > 100 and (p >> 16) < 100))
    assert blue > 8


def test_snow_keeps_layers_of_history():
    random.seed(2)
    out, colors = grid(), recent(4)
    snow = scenes.Snow(colors, out)
    for _ in range(1500):
        snow.frame()
    rows = [sum(1 for x in range(W) if snow.pile[y * W + x]) for y in range(H)]
    assert rows[-1] > 40  # a deep bottom layer
    assert sum(rows[: H - snow.DEEPEST - 2]) == 0  # and it never climbs into the sky


def test_snow_survives_hundreds_of_colors():
    random.seed(3)
    out, colors = grid(), recent(4)
    snow = scenes.Snow(colors, out)
    for _ in range(400):
        colors.insert(0, Color(random.choice(PALETTE)))
        snow.new_color()
        snow.frame()
    assert snow.ink <= 250


def test_string_is_all_one_color_once_a_new_one_has_run_along_it():
    out, colors = grid(), [Color((255, 0, 0)), Color((0, 0, 255))]
    string = scenes.OneString(colors, out)
    for _ in range(30):
        string.frame()
    assert not any((p & 255) > 100 and (p >> 16) < 100 for p in out)  # the blue before it does not show
    colors.insert(0, Color((0, 0, 255)))
    string.new_color()
    for _ in range(string.FLASH + 5):
        string.frame()
    assert not any((p >> 16) > 100 and (p & 255) < 100 for p in out)  # no red bulb is left


def test_lights_stay_in_place():
    out, colors = grid(), [Color((255, 0, 0))]
    lights = scenes.Lights(colors, out)
    caps = set()
    for n in range(400):
        if n == 200:
            colors.insert(0, Color((0, 0, 255)))
            lights.new_color()
        lights.frame()
        caps.add(tuple(x for x in range(W) if out[2 * W + x] == 0x46503C))
    assert len(caps) == 1  # the bulbs' caps never move, not even for a new color
    assert len(caps.pop()) == 6 * 3


# --- text


@pytest.mark.parametrize("name", [n for n, _ in COLORS.values()] + list(SCENES) + ["tour off", "vol 100", "VOL + ♪"])
def test_labels_fit_the_grid(name):
    columns, left = centered(name)
    assert left >= 0
    assert len(columns) <= W


def test_overlay_dims_the_scene_behind_it():
    out = grid()
    fill(out, 0xFFFFFF)
    overlay(out, "red", (255, 0, 0), 256)
    assert 0xFF0000 in out
    assert max(p & 255 for p in out) < 60


def test_fade_goes_to_black():
    out = grid()
    fill(out, 0xFFFFFF)
    for _ in range(80):
        fade(out, 205, 0, CELLS)
    assert lit(out) == 0


def test_ticker_shows_the_message():
    ticker = scenes.Ticker(recent(3), grid(), "Hello")
    assert bytes(font.columns("Hello")) in bytes(ticker.columns)


# --- the power-up show


def test_hello_runs_through_every_color_then_settles():
    out = grid()
    hello = Hello(out)
    bulbs = set()
    while not hello.ready:
        hello.draw()
        if hello.tick <= hello.EACH * len(hello.leds):
            bulbs.add(max(out))
    assert len(bulbs) == 11
    for _ in range(300):  # no color yet: it keeps going
        hello.draw()
        assert lit(out) > 40
    assert not hello.done
    hello.settle((0, 0, 255))
    for _ in range(hello.SETTLE):
        hello.draw()
    assert hello.done
    assert all(p >> 8 == 0 for p in out)  # everything in the current color


def test_hello_knows_every_palette_color():
    assert sorted(Hello.ORDER) == sorted(name for name, _ in COLORS.values())


# --- sound


def test_every_color_has_its_own_chime():
    names = [name for name, _ in COLORS.values()]
    assert sorted(sound.CHIMES) == sorted(names)
    assert len({tuple(sound.chime(n)) for n in names}) == len(names)
    assert len(sound.chime("#123456")) == 3


@pytest.mark.parametrize("voices", [sound.EFFECTS, sound.TUNE])
def test_voices_fit_the_synth(voices):
    channels = [v[0] for v in voices.values()]
    assert len(set(channels)) == len(channels)
    assert all(0 <= c <= 7 for c in channels)


def play(tune, seconds, start=0):
    return [(t, e) for t in range(start, start + seconds * 1000, 40) for e in tune.events(t)]


def test_tune_is_written_by_the_colors():
    red = [e[1] for _, e in play(Tune([Color((255, 0, 0))]), 12) if e[0] == "lead"]
    blue = [e[1] for _, e in play(Tune([Color((0, 0, 255))]), 12) if e[0] == "lead"]
    assert red and blue and red != blue
    assert set(red) <= set(MELODY)


def test_tune_keeps_time():
    # 75 beats a minute: the kick on each bar's first beat is 3.2 seconds after the last
    beats = [t for t, e in play(Tune(recent(8)), 33) if e[0] == "kick" and e[2] == 0.9]
    assert len(beats) >= 10
    assert all(abs(b - a - 3200) <= 40 for a, b in zip(beats, beats[1:], strict=False))


def test_tune_avoids_notes_that_clash():
    tune = Tune(recent(16))
    for bar in range(64):
        for step in range(16):
            for voice, hz, _, _ in tune.play(step, bar):
                assert voice != "lead" or hz not in CHORDS[bar % 4][2]


def test_tune_goes_on_after_a_pause_and_a_clock_that_wraps():
    tune = Tune(recent(4))
    play(tune, 5)
    assert len(tune.events(600_000)) < 12  # no pile of late notes
    assert play(tune, 5, start=0)  # the board's clock starts again from zero


# --- settings


def test_defaults_are_valid():
    for key, value in settings.DEFAULTS.items():
        assert settings.check(key, value) == value
    assert set(settings.DEFAULTS) == set(settings.RULES) == set(settings.ABOUT)


@pytest.mark.parametrize(
    "key, value, expected",
    [
        ("brightness", "40", 40),
        ("scene", " LoFi ", "lofi"),
        ("tour", 0, 0),
        ("auto_dim", "ON", "on"),
        ("message", "  hi   there ", "hi there"),
    ],
)
def test_check_accepts(key, value, expected):
    assert settings.check(key, value) == expected


@pytest.mark.parametrize(
    "key, value",
    [
        ("brightness", 0),
        ("brightness", 101),
        ("scene", "disco"),
        ("tour", -1),
        ("volume", "loud"),
        ("message", "x" * 121),
        ("nope", 1),
    ],
)
def test_check_refuses(key, value):
    with pytest.raises(ValueError):
        settings.check(key, value)


def test_clean_keeps_good_values_and_drops_bad_ones():
    got = settings.clean({"scene": "snow", "brightness": 900, "extra": True})
    assert got == {**settings.DEFAULTS, "scene": "snow"}


class FakeChannel:
    """A synth channel that records each call and whether interrupts were off when it came."""

    SINE = TRIANGLE = SQUARE = NOISE = SAW = 1

    def __init__(self, number, calls):
        self.number, self.calls = number, calls

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((self.number, name, sound.machine.irq_off))


class FakeUnicorn:
    def __init__(self):
        self.calls = []

    def set_volume(self, volume):
        pass

    def synth_channel(self, number):
        return FakeChannel(number, self.calls)

    def play_synth(self):
        pass


def test_notes_start_and_stop_with_interrupts_off():
    # The audio interrupt reads a channel while trigger_attack writes it; landing between the writes can hold a
    # note at full volume. Every change to a channel happens with interrupts off.
    board = FakeUnicorn()
    s = sound.Sound(board, 30, frame_ms=40)
    board.calls.clear()
    s.color("red")
    for _ in range(40):
        s.frame()
    starts = [c for c in board.calls if c[1] == "trigger_attack"]
    stops = [c for c in board.calls if c[1] == "trigger_release"]
    assert [c[0] for c in starts] == [0, 1, 2]
    assert sorted(c[0] for c in stops) == [0, 1, 2]
    assert all(irq_off for _, _, irq_off in starts + stops)
    assert not sound.machine.irq_off


def test_each_note_is_released_once_it_has_rung_out():
    board = FakeUnicorn()
    s = sound.Sound(board, 30, frame_ms=40)
    board.calls.clear()
    s.play("bell0", 523)
    attack, decay = sound.EFFECTS["bell0"][2:4]
    rung = int((attack + decay) * 1000 // 40)
    for frame in range(1, rung + 4):
        s.frame()
        released = any(c[1] == "trigger_release" for c in board.calls)
        assert released == (frame >= rung + 2), frame
    # a note played again before its release starts the wait over
    board.calls.clear()
    s.play("bell0", 523)
    for _ in range(rung):
        s.frame()
    s.play("bell0", 587)
    for _ in range(rung):
        s.frame()
    assert not any(c[1] == "trigger_release" for c in board.calls)
