# Settings for the CheerLights program on the board, kept in config.json.
# This file runs on the board (MicroPython) and on the computer (the setup tool uses the same rules).
import json

SCENES = {
    "fire": "flames in the current color; a new color climbs them",
    "bulbs": "recent colors as bulbs on a wire, scrolling and twinkling",
    "string": "the string of bulbs all in the current color, twinkling",
    "lights": "six bulbs in the current color that stay in place and twinkle",
    "ticker": "scrolling text with the current color and the ones before it",
    "train": "a train with a present on board for each recent color",
    "snow": "snow in the current color, settling in layers of history",
    "fireworks": "bursts in the recent colors, and a volley for each new one",
    "waves": "the latest four colors flowing into each other",
    "ripple": "rings from raindrops; a new color spreads as a ring of its own",
    "twinkle": "every pixel a star with its own rhythm",
    "comets": "comets with fading tails, and a shower for each new color",
    "breathe": "a glow that swells from the middle and sinks back",
    "lofi": "a night city and a cassette, playing a lo-fi tune the recent colors write",
    "name": "the current color's name over embers",
    "plain": "the whole grid in the current color",
}

# The order the buttons and the tour go through them. MicroPython's dicts do not keep their order,
# so anything on the board that steps through the scenes uses this.
SCENE_ORDER = (
    "fire",
    "bulbs",
    "string",
    "lights",
    "ticker",
    "train",
    "snow",
    "fireworks",
    "waves",
    "ripple",
    "twinkle",
    "comets",
    "breathe",
    "lofi",
    "name",
    "plain",
)

DEFAULTS = {
    "scene": "fire",
    "brightness": 50,
    "auto_dim": "off",
    "tour": 0,
    "volume": 0,
    "message": "",
}

ABOUT = {
    "scene": ", ".join(SCENES),
    "brightness": "1 to 100",
    "auto_dim": "on or off: dim the grid in a dark room, using the light sensor",
    "tour": "seconds on each scene before the next one; 0 stays on one scene",
    "volume": "0 (silent) to 100: a chime for each new color, and sounds in some scenes",
    "message": "your own words in the ticker, up to 120 characters",
}

# key: (kind, low, high) for numbers, ("text", longest), or the allowed values for choices
RULES = {
    "scene": SCENE_ORDER,
    "brightness": ("int", 1, 100),
    "auto_dim": ("off", "on"),
    "tour": ("int", 0, 3600),
    "volume": ("int", 0, 100),
    "message": ("text", 120),
}


def check(key, value):
    """Return the value converted to its type, or raise ValueError saying what is allowed."""
    if key not in RULES:
        raise ValueError("unknown setting %r; settings are: %s" % (key, ", ".join(sorted(RULES))))
    rule = RULES[key]
    if rule[0] == "int":
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError("%s must be a whole number from %d to %d" % (key, rule[1], rule[2])) from None
        if not rule[1] <= number <= rule[2]:
            raise ValueError("%s must be from %d to %d" % (key, rule[1], rule[2]))
        return number
    if rule[0] == "text":
        text = " ".join(str(value).split())
        if len(text) > rule[1]:
            raise ValueError("%s must be %d characters or fewer" % (key, rule[1]))
        return text
    text = str(value).strip().lower()
    if text not in rule:
        raise ValueError("%s must be one of: %s" % (key, ", ".join(rule)))
    return text


def clean(raw):
    """Defaults plus every valid value from raw; invalid or unknown entries are dropped."""
    out = dict(DEFAULTS)
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                out[key] = check(key, value)
            except ValueError:
                pass
    return out


def load(path="config.json"):
    try:
        with open(path) as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def dumps(values):
    return json.dumps(clean(values))
