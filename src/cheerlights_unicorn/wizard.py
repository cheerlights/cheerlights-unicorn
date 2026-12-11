"""The guided setup and the commands behind it."""

from __future__ import annotations

import ast
import contextlib
import getpass
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import platformdirs
from rich.console import Console
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.table import Table

from . import __version__, firmware
from . import board as boards
from .board import Board, BoardError, Info
from .device import settings as rules
from .device.colors import parse_hex

console = Console(highlight=False)
APP = "cheerlights-unicorn"
SAMPLE = ["#800080", "#ff0000", "#008000", "#0000ff", "#ffa500", "#00ffff", "#ffc0cb", "#ffff00", "#ffffff"]
SPINNER = "line"  # - \ | /


class Stop(Exception):
    """A step could not go on; the message says what to do."""


# --- small helpers


def say(text: str = "") -> None:
    console.print(text)


def working(text: str):
    """A spinner beside text while a step runs; rich's default spinner is missing from Consolas."""
    return console.status(text, spinner=SPINNER)


def step(title: str) -> None:
    console.print()
    console.rule(f"[bold]{title}", align="left", style="grey50")


def recent_colors() -> list[str]:
    """The latest CheerLights colors, newest first, for previews; a sample if they cannot be read."""
    try:
        req = urllib.request.Request(
            "https://api.thingspeak.com/channels/1417/feeds.json?results=12",
            headers={"User-Agent": f"{APP}/{__version__}"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            feeds = json.load(r)["feeds"]
        found = [(f.get("field2") or "").strip().lower() for f in reversed(feeds)]
        return [c for c in found if parse_hex(c)] or SAMPLE
    except (OSError, ValueError, KeyError):
        return SAMPLE


def shown(path: Path) -> str:
    """A path for the screen, with the home folder as ~."""
    try:
        return str(Path("~") / path.resolve().relative_to(Path.home().resolve()))
    except ValueError:
        return str(path)


def secrets_file(ssid: str, password: str) -> bytes:
    return f"WIFI_SSID = {ssid!r}\nWIFI_PASSWORD = {password!r}\n".encode()


def read_ssid(b: Board) -> str | None:
    data = b.read("secrets.py")
    if not data:
        return None
    for line in data.decode(errors="replace").splitlines():
        if line.strip().startswith("WIFI_SSID"):
            try:
                return ast.literal_eval(line.split("=", 1)[1].strip())
            except (ValueError, SyntaxError):
                return None
    return None


def read_config(b: Board) -> dict:
    data = b.read("config.json")
    try:
        return rules.clean(json.loads(data)) if data else dict(rules.DEFAULTS)
    except ValueError:
        return dict(rules.DEFAULTS)


def write_config(b: Board, cfg: dict) -> None:
    b.write("config.json", rules.dumps(cfg).encode())


def pick_port(port: str | None) -> str:
    if port:
        return port
    ports = boards.find_ports()
    if len(ports) > 1:
        return choose_board(ports)
    if ports:
        return ports[0]
    if firmware.boot_drives():
        raise Stop(
            "The board is in bootloader mode (a drive called RPI-RP2 or RP2350 is open). "
            f"Run [bold]{APP} flash[/] to put firmware on it."
        )
    say("Plug in your Galactic Unicorn with a USB cable that carries data (some only charge)...")
    found = boards.wait_for_port(120)
    if not found:
        raise Stop("No board found. Try another cable or USB port.")
    return found


def choose_board(ports: list[str]) -> str:
    """With several boards plugged in: the only Galactic Unicorn, or the one the person picks."""
    infos = {}
    for p in ports:
        with contextlib.suppress(BoardError), Board(p) as b:
            infos[p] = b.info()
    unicorns = [p for p, info in infos.items() if info.has_galactic]
    if len(unicorns) == 1:
        return unicorns[0]
    say("More than one board is plugged in:")
    for i, p in enumerate(ports, 1):
        say(f"  {i}  {p}  {infos[p].name if p in infos else 'no answer'}")
    answer = IntPrompt.ask("Which one is the Galactic Unicorn?", choices=[str(i) for i in range(1, len(ports) + 1)])
    return ports[answer - 1]


def show_info(info: Info, port: str) -> None:
    t = Table(show_header=False, box=None, padding=(0, 2))
    t.add_row("Board", info.name)
    t.add_row("Port", port)
    fw = f"MicroPython {info.micropython}"
    if info.firmware_date:
        fw += f", built {info.firmware_date}"
    t.add_row("Firmware", fw)
    t.add_row("CheerLights program", "installed" if info.has_program else "not installed")
    console.print(t)


# --- backup


def list_all_files(b: Board) -> list[str]:
    code = """
import os
def _walk(d):
    out = []
    for e in os.ilistdir(d):
        p = (d.rstrip('/') + '/' + e[0]) if d != '/' else '/' + e[0]
        out += _walk(p) if e[1] & 0x4000 else [p]
    return out
print(repr(_walk('/')))
"""
    return ast.literal_eval(b.run(code).strip())


def backup(b: Board, folder: Path | None = None) -> Path | None:
    files = list_all_files(b)
    if not files:
        return None
    if folder is None:
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        folder = Path(platformdirs.user_documents_dir()) / "CheerLights Unicorn backups" / stamp
    for path in files:
        data = b.read(path)
        if data is None:
            continue
        dest = folder / path.lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return folder


# --- firmware

KEEP_FILES = ("secrets.py", "config.json")


def check_board(info: Info) -> str:
    """The firmware name for this board; asks first when the board cannot say it is a Galactic Unicorn."""
    if "plasma" in (info.build or ""):
        raise Stop("This is a Pimoroni Plasma board. Use [bold]uvx cheerlights-plasma[/] for it.")
    if not info.has_galactic:
        say(f"This board's firmware has no driver for the grid ([italic]{info.machine}[/]).")
        if not Confirm.ask("Is it a Pimoroni Galactic Unicorn?", default=False):
            raise Stop("This tool is for the Galactic Unicorn (the 53 by 11 grid).")
    return info.firmware_build


def update_firmware(port: str, build: str, release: firmware.Release | None = None) -> str:
    """Download, check, and flash Pimoroni's firmware; returns the board's port afterwards.

    The board's Wi-Fi and program settings are put back if the new firmware starts with no files.
    """
    release = release or firmware.latest_release()
    asset = release.asset_for(build)
    with working(f"Downloading {asset['name']}..."):
        path = firmware.download(asset, Path(platformdirs.user_cache_dir(APP)))
    say(f"Downloaded and checked against GitHub's checksum: {path.name}")
    drives = firmware.boot_drives()
    keep = {}
    if not drives:
        with Board(port) as b:
            keep = {name: b.read(name) for name in KEEP_FILES}
            b.bootloader()
        with working("Restarting the board into its bootloader..."):
            end = time.monotonic() + 20
            while not drives and time.monotonic() < end:
                time.sleep(0.5)
                drives = firmware.boot_drives()
    if not drives:
        say(
            "The board did not open its bootloader drive. Unplug it, hold the [bold]BOOTSEL[/] button on the back while you plug it in, then let go."
        )
        with working("Waiting for the RPI-RP2 or RP2350 drive..."):
            end = time.monotonic() + 120
            while not drives and time.monotonic() < end:
                time.sleep(0.5)
                drives = firmware.boot_drives()
        if not drives:
            raise Stop("No bootloader drive appeared.")
    with working(f"Copying the firmware to {drives[0]}..."):
        firmware.flash(path, drives[0])
        new_port = boards.wait_for_port(60)
    if not new_port:
        raise Stop("The board did not come back after the update. Unplug it, plug it back in, and run setup again.")
    time.sleep(1)
    with Board(new_port) as b:
        for name, data in keep.items():
            if data and b.read(name) is None:
                b.write(name, data)
    say(f"Firmware {release.tag} is on the board.")
    return new_port


# --- Wi-Fi

SCAN_CODE = """
import network
w = network.WLAN(network.STA_IF)
w.active(True)
nets = {}
for n in w.scan():
    try:
        name = n[0].decode()
    except Exception:
        continue
    if name and (name not in nets or n[3] > nets[name]):
        nets[name] = n[3]
print(repr(sorted(nets.items(), key=lambda x: -x[1])))
"""

TEST_CODE = """
import network, time
w = network.WLAN(network.STA_IF)
w.active(True)
w.disconnect()
w.connect(%r, %r)
bad = (network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_CONNECT_FAIL)
# a failure only counts once it lasts 5 seconds: the chip reports one for a moment while joining
bad_since = None
for i in range(40):
    if w.isconnected():
        break
    if w.status() in bad:
        bad_since = time.ticks_ms() if bad_since is None else bad_since
        if time.ticks_diff(time.ticks_ms(), bad_since) >= 5000:
            break
    else:
        bad_since = None
    time.sleep(0.5)
ok = w.isconnected()
print(repr((ok, w.status(), w.ifconfig()[0] if ok else None)))
w.disconnect()
"""

WIFI_PROBLEMS = {
    -3: "the password was not accepted",
    -2: "the board could not see that network",
    -1: "the connection failed",
}


def signal_word(rssi: int) -> str:
    """How strong a network's signal is, in a word: block-element bars are missing from Consolas."""
    if rssi >= -60:
        return "strong signal"
    if rssi >= -70:
        return "good signal"
    if rssi >= -80:
        return "fair signal"
    return "weak signal"


def choose_network(b: Board) -> str:
    with working("Looking for Wi-Fi networks from the board..."):
        try:
            nets = ast.literal_eval(b.run(SCAN_CODE).strip())
        except (BoardError, ValueError, SyntaxError):
            nets = []
    if nets:
        say("Networks the board can see (it only uses 2.4 GHz Wi-Fi):")
        for i, (name, rssi) in enumerate(nets[:15], 1):
            say(f"  {i:>2}  {name}  [grey50]{signal_word(rssi)}[/]")
        answer = Prompt.ask("Pick a number, or type a network name", default="1")
        if answer.isdigit() and 1 <= int(answer) <= len(nets[:15]):
            return nets[int(answer) - 1][0]
        return answer
    return Prompt.ask("Wi-Fi network name (2.4 GHz)")


def can_hide_typing() -> bool:
    """False in a Windows terminal that is not a console, like Git Bash's own window (mintty):
    there, getpass writes its prompt to a hidden console and waits for keys that never come."""
    return sys.platform != "win32" or sys.stdin.isatty()


def check_hidden_typing() -> None:
    if not can_hide_typing():
        raise Stop(
            "This terminal cannot hide a password as you type it (Git Bash's own window cannot). "
            "Run the command again in PowerShell, Windows Terminal, or the VS Code terminal."
        )


def setup_wifi(b: Board, ask_keep: bool = True) -> None:
    ssid_now = read_ssid(b)
    if (
        ssid_now
        and ask_keep
        and Confirm.ask(f"The board is set up for Wi-Fi [bold]{ssid_now}[/]. Keep it?", default=True)
    ):
        return
    check_hidden_typing()
    while True:
        ssid = choose_network(b)
        password = getpass.getpass(f"Password for {ssid} (hidden as you type): ")
        b.fresh()
        with working(f"Testing {ssid} from the board..."):
            ok, status, ip = ast.literal_eval(b.run(TEST_CODE % (ssid, password)).strip())
        if ok:
            b.write("secrets.py", secrets_file(ssid, password))
            say(f"Connected to {ssid} (the board got {ip}). Saved on the board in secrets.py.")
            return
        problem = WIFI_PROBLEMS.get(status, f"it did not connect (status {status})")
        say(f"[bold red]That did not work:[/] {problem}.")
        if not Confirm.ask("Try again?", default=True):
            if Confirm.ask("Save these settings anyway?", default=False):
                b.write("secrets.py", secrets_file(ssid, password))
            return


# --- the scenes


def preview(b: Board, scene: str, colors: list[str], cfg: dict) -> None:
    b.start(
        f"import app\napp.preview({scene!r}, {' '.join(colors)!r}, brightness={cfg['brightness']}, "
        f"volume={cfg['volume']}, message={cfg['message']!r})"
    )


def setup_brightness(b: Board, cfg: dict, colors: list[str]) -> None:
    while True:
        preview(b, "fire", colors, cfg)
        value = Prompt.ask(
            f"Brightness from 1 to 100 (now {cfg['brightness']}; press Enter to keep it)",
            default=str(cfg["brightness"]),
        )
        try:
            new = rules.check("brightness", value)
        except ValueError as e:
            say(str(e))
            continue
        b.stop()
        if new == cfg["brightness"]:
            return
        cfg["brightness"] = new


def list_scenes() -> None:
    for i, (name, about) in enumerate(rules.SCENES.items(), 1):
        say(f"  {i}  [bold]{name:<10}[/] {about}")


def setup_scene(b: Board, cfg: dict, colors: list[str]) -> None:
    names = list(rules.SCENES)
    say("Pick a scene to see it on the grid. Press Enter to keep the one showing.")
    list_scenes()
    showing = cfg["scene"]
    preview(b, showing, colors, cfg)
    while True:
        answer = Prompt.ask(f"Scene (showing [bold]{showing}[/])", default="").strip().lower()
        if not answer:
            break
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            answer = names[int(answer) - 1]
        if answer not in rules.SCENES:
            say("Type a number from the list or a scene's name.")
            continue
        b.stop()
        showing = answer
        preview(b, showing, colors, cfg)
    b.stop()
    cfg["scene"] = showing


# --- running it


def run_and_watch(port: str, seconds: float = 60) -> str | None:
    """Restart the program and show its log until it shows a color; returns that color."""
    found: list[str] = []

    def on_line(line: str) -> bool:
        if line.startswith("[cheerlights]"):
            text = line[len("[cheerlights]") :].strip()
            console.print(f"  [grey50]{text}[/]")
            if text.startswith("color #"):
                found.append(text.split()[1])
                return True
            if text.startswith("Wi-Fi failed: wrong password"):
                return True
        elif "Traceback" in line or "Error" in line:
            console.print(f"  [red]{line}[/]")
        return False

    boards.watch(port, seconds, on_line, restart=True)
    return found[0] if found else None


BUTTONS_HELP = """Buttons on the board:
  A  next scene            LUX + and -  brightness
  B  the scene before      VOL + and -  sound
  C  tour every scene      ZZZ          off and on
  D  show the color's name"""


def finish(port: str) -> None:
    step("Starting CheerLights")
    color = run_and_watch(port)
    console.print()
    if color:
        say(f"Your Unicorn is showing the current CheerLights color: [on {color}]    [/] {color}")
        say("It changes the moment anyone sets a new color. Try it:")
        say("  - on Discord: type /cheerlights in the CheerLights server, choose Set Color, and pick a color")
        say("  - on Bluesky: post #cheerlights with a color, like #cheerlights red")
        say("")
        say(BUTTONS_HELP)
    else:
        say(
            "The board did not show a color within a minute. Watch what it is doing with "
            f"[bold]{APP} logs[/], or run [bold]{APP} wifi[/] to check the Wi-Fi settings."
        )


def back_up_other_program(port: str, info: Info) -> None:
    """Copy the board's files to this computer before this tool replaces someone else's main.py."""
    if info.files and not info.main_is_ours:
        with Board(port) as b:
            folder = backup(b)
        if folder:
            say(f"Backed up the board's files to [bold]{shown(folder)}[/].")
            say("The backup can include a Wi-Fi password.")


def setup(port: str | None) -> None:
    console.print(f"[bold]CheerLights for the Galactic Unicorn[/] {__version__}")
    say("This sets up your board to show the CheerLights color, the color everyone shares.")

    step("1. Find the board")
    port = pick_port(port)
    with Board(port) as b:
        info = b.info()
    show_info(info, port)

    step("2. Firmware")
    build = check_board(info)
    back_up_other_program(port, info)
    release = firmware.latest_release()
    if info.ready and not firmware.is_outdated(info.firmware_date, release):
        say(f"Up to date with Pimoroni's latest ({release.tag}, {release.published}).")
    else:
        why = "needs" if not info.ready else "can update to"
        say(f"The board {why} Pimoroni's firmware {release.tag} ({release.published}).")
        if not info.ready or Confirm.ask("Update it now?", default=True):
            port = update_firmware(port, build, release)
            with Board(port) as b:
                info = b.info()
            if not info.ready:
                raise Stop(
                    "The board still has no driver for the grid. Unplug it, plug it back in, and run setup again."
                )

    with Board(port) as b:
        step("3. Install the CheerLights program")
        changed = b.install_program()
        say("Installed." if changed else "Already installed and up to date.")
        cfg = read_config(b)

        step("4. Wi-Fi")
        setup_wifi(b)

        step("5. Brightness")
        colors = recent_colors()
        say("The previews use the latest CheerLights colors.")
        setup_brightness(b, cfg, colors)

        step("6. Scene")
        setup_scene(b, cfg, colors)
        write_config(b, cfg)
        say(f"Saved: scene {cfg['scene']}, brightness {cfg['brightness']}")
    finish(port)


# --- the other commands


def status(port: str | None) -> None:
    port = pick_port(port)
    with Board(port) as b:
        info = b.info()
        show_info(info, port)
        if info.has_program:
            cfg = read_config(b)
            say(f"Wi-Fi: {read_ssid(b) or 'not set'}")
            say("Settings: " + ", ".join(f"{k} {v}" for k, v in cfg.items() if v != ""))
    if info.ready:
        release = firmware.latest_release()
        if firmware.is_outdated(info.firmware_date, release):
            say(
                f"Pimoroni has newer firmware: {release.tag} ({release.published}). Run [bold]{APP} flash[/] to update."
            )
    run_and_watch(port, 30)


def set_values(port: str | None, pairs: list[str]) -> None:
    if not pairs or len(pairs) % 2:
        raise Stop(f"Give settings as name and value pairs, like: {APP} set scene snow brightness 40")
    changes = {}
    for key, value in zip(pairs[::2], pairs[1::2], strict=True):
        key = key.replace("-", "_")
        try:
            changes[key] = rules.check(key, value)
        except ValueError as e:
            raise Stop(str(e)) from e
    port = pick_port(port)
    with Board(port) as b:
        if not b.info().has_program:
            raise Stop(f"The CheerLights program is not on this board yet. Run [bold]{APP} setup[/] first.")
        if b.install_program():
            say("Updated the CheerLights program on the board to this version.")
        cfg = read_config(b)
        cfg.update(changes)
        write_config(b, cfg)
    say("Set " + ", ".join(f"{k} {v}" for k, v in changes.items()) + ". Restarting...")
    run_and_watch(port, 45)


def say_command(port: str | None, words: list[str]) -> None:
    """Put a message in the ticker and show it."""
    set_values(port, ["message", " ".join(words), "scene", "ticker"])


def preview_command(port: str | None, scene: str | None, color: str | None) -> None:
    if color and not parse_hex(color):
        raise Stop("Give the color as #rrggbb, like #ff0000.")
    names = [scene] if scene else list(rules.SCENES)
    for name in names:
        if name not in rules.SCENES:
            raise Stop(f"No scene called {name}. Scenes: {', '.join(rules.SCENES)}")
    port = pick_port(port)
    colors = recent_colors()
    if color:
        colors = [color, *colors]
    with Board(port) as b:
        info = b.info()
        if not info.has_program:
            raise Stop(f"The CheerLights program is not on this board yet. Run [bold]{APP} setup[/] first.")
        b.install_program()
        cfg = read_config(b)
        try:
            for k, name in enumerate(names):
                say(f"[bold]{name}[/]: {rules.SCENES[name]}")
                preview(b, name, colors, cfg)
                last = k == len(names) - 1
                Prompt.ask(
                    "Press Enter to stop" if last else "Press Enter for the next one", default="", show_default=False
                )
                b.stop()
        except KeyboardInterrupt:
            b.stop()
    say("Back to CheerLights...")
    run_and_watch(port, 45)


def wifi(port: str | None) -> None:
    port = pick_port(port)
    with Board(port) as b:
        setup_wifi(b, ask_keep=False)
        has_program = b.info().has_program
    if has_program:
        run_and_watch(port, 60)
    else:
        say(f"The CheerLights program is not on this board. Run [bold]{APP}[/] to install it.")


def flash_command(port: str | None, force: bool) -> None:
    if not boards.find_ports() and (drives := firmware.boot_drives()):
        if not Confirm.ask("A board is in bootloader mode. Is it a Pimoroni Galactic Unicorn?", default=False):
            raise Stop("This tool is for the Galactic Unicorn (the 53 by 11 grid).")
        build = "pico2_w_galactic" if "RP2350" in (drives[0] / "INFO_UF2.TXT").read_text() else "pico_w_galactic"
        release = firmware.latest_release()
        path = firmware.download(release.asset_for(build), Path(platformdirs.user_cache_dir(APP)))
        firmware.flash(path, drives[0])
        say(f"Firmware {release.tag} copied. The board restarts on its own.")
        return
    port = pick_port(port)
    with Board(port) as b:
        info = b.info()
    show_info(info, port)
    build = check_board(info)
    release = firmware.latest_release()
    if info.ready and not firmware.is_outdated(info.firmware_date, release) and not force:
        say(f"Already on Pimoroni's latest ({release.tag}). Use --force to flash it again.")
        return
    back_up_other_program(port, info)
    update_firmware(port, build, release)


def backup_command(port: str | None, folder: str | None) -> None:
    port = pick_port(port)
    with Board(port) as b:
        where = backup(b, Path(folder) if folder else None)
    say(
        f"Backed up to [bold]{shown(where)}[/] (secrets.py holds your Wi-Fi password)."
        if where
        else "The board has no files."
    )


def logs(port: str | None) -> None:
    port = pick_port(port)
    say("Showing what the board says. Press Ctrl+C to stop (the scenes keep running).")

    def show(line: str) -> bool:
        console.print(line, markup=False)
        return False

    with contextlib.suppress(KeyboardInterrupt):
        boards.watch(port, 10**9, show)
