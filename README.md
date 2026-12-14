# CheerLights for the Galactic Unicorn

Turn a Pimoroni Galactic Unicorn (a Raspberry Pi Pico W with a 53 by 11 RGB LED matrix) into an animated [CheerLights](https://cheerlights.com/) display, from a terminal.

<img src="https://raw.githubusercontent.com/cheerlights/cheerlights-unicorn/main/docs/images/galactic-unicorn.jpg" width="640" alt="A Galactic Unicorn on a desk showing CheerLights fire in cyan, beside its box and a small LED board in the same color">

![Sixteen scenes on a 53 by 11 LED grid: fire, light bulbs on a wire, scrolling text, a train carrying presents, snow with trees, fireworks, waves of color, ripples, twinkling stars, comets, a slow glow, a night city with a cassette, and the color's name](https://raw.githubusercontent.com/cheerlights/cheerlights-unicorn/main/docs/images/scenes.gif)

[Watch the video](https://www.youtube.com/watch?v=y08YkPEK8hY): the setup, the buttons, and all sixteen scenes in three minutes.

## What you need

- A Pimoroni Galactic Unicorn.
- A USB cable that carries data.
- 2.4 GHz Wi-Fi, without a sign-in page.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) on Windows, macOS, or Linux.

## Set up your Unicorn

Plug the board into your computer and run:

```bash
uvx cheerlights-unicorn
```

The setup has six steps:

1. It finds the board on USB.
2. It copies the board's files to your computer, then puts Pimoroni's latest Galactic Unicorn firmware on the board if the board needs it.
3. It installs the CheerLights program.
4. It lists the Wi-Fi networks the board can see, asks for the password, and tests it from the board.
5. It shows the `fire` scene so you can set the brightness.
6. It shows each scene so you can pick one.

After setup, the board runs on its own from any USB power supply.
The display changes as soon as anyone sets a new CheerLights color.
If other software on a computer stops the program over USB, the display holds still, and the board restarts itself after about two minutes.

## Scenes

| Scene | What it shows |
|---|---|
| `fire` | Flames in the current color. A new color climbs them, then its name shows. |
| `bulbs` | Recent colors as bulbs on a wire, scrolling and twinkling. |
| `string` | The string of bulbs all in the current color, each twinkling at its own pace. |
| `lights` | Six bulbs in the current color that stay in place and twinkle. |
| `ticker` | Scrolling text with the current color, the ones before it, and your own message. |
| `train` | A train with a present on board for each recent color. |
| `snow` | Snow in the current color, settling in layers: the pile is the history. |
| `fireworks` | Bursts in the recent colors, and a volley for each new one. |
| `waves` | The latest four colors flowing into each other. |
| `ripple` | Rings spreading from raindrops. A new color spreads as a ring of its own. |
| `twinkle` | Every pixel a star with its own rhythm. |
| `comets` | Comets with fading tails, and a shower for each new color. |
| `breathe` | A glow that swells from the middle and sinks back. |
| `lofi` | A night city and a cassette, playing an 8-bit lo-fi tune that the recent colors write. |
| `name` | The current color's name over embers. |
| `plain` | The whole grid in the current color. |

## Buttons

| Button | What it does |
|---|---|
| A, B | Next scene, the scene before |
| C | Tour every scene, 20 seconds each; press again to stop |
| D | Show the current color's name |
| LUX + and - | Brightness |
| VOL + and - | Sound: a chime for each color, and the sounds in some scenes |
| ZZZ | Off and on |

The board saves the scene, brightness, sound, and tour you choose with the buttons.

## Change your settings

```bash
uvx cheerlights-unicorn set scene snow brightness 40
uvx cheerlights-unicorn set tour 30 volume 25
uvx cheerlights-unicorn say "Happy holidays"
```

Sound is off until you turn it up.
`uvx cheerlights-unicorn set` on its own lists every setting.

Other commands:

- `uvx cheerlights-unicorn preview` shows every scene, one at a time.
- `uvx cheerlights-unicorn wifi` changes the Wi-Fi network or password.
- `uvx cheerlights-unicorn status` shows the board, its settings, and what it is doing.
- `uvx cheerlights-unicorn logs` shows what the board is doing as it happens.
- `uvx cheerlights-unicorn flash` updates the board to Pimoroni's latest firmware.
- `uvx cheerlights-unicorn backup` copies the files on the board to your computer.

## Development

```bash
uv sync
uv run pytest
uv run tools/preview.py previews   # draws every scene on your computer
```

The program on the board is in `src/cheerlights_unicorn/device/`.
To add a scene, write a class in `scenes.py` and name it in `SCENES` there and in `settings.py`.

## License

MIT.
The [CheerLights Pixel font](https://github.com/cheerlights/cheerlights-pixel-font) in `device/cheerlights_pixel.py` is under the SIL Open Font License 1.1 ([LICENSE-FONT](https://github.com/cheerlights/cheerlights-unicorn/blob/main/LICENSE-FONT)).
