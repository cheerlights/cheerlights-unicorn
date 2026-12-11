"""cheerlights-unicorn: set up a Pimoroni Galactic Unicorn as a CheerLights display, from a terminal."""

from __future__ import annotations

import argparse
import sys

from . import __version__, wizard
from .board import BoardError
from .device import settings as rules
from .firmware import FirmwareError

EPILOG = """examples:
  cheerlights-unicorn                        guided setup, start to finish
  cheerlights-unicorn set scene snow         change one setting
  cheerlights-unicorn set tour 30 volume 40  every scene for 30 seconds each, with sound
  cheerlights-unicorn say "Happy holidays"   put your own words in the ticker
  cheerlights-unicorn preview                see every scene on the grid
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cheerlights-unicorn",
        description="Set up a Pimoroni Galactic Unicorn to show the CheerLights color.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--port", help="the board's serial port, like COM11 or /dev/ttyACM0 (found on its own if left out)")
    sub = p.add_subparsers(dest="command", metavar="command")
    sub.add_parser("setup", help="guided setup: firmware, Wi-Fi, brightness, a scene (the default)")
    sub.add_parser("status", help="show the board, its settings, and what it is doing")
    s = sub.add_parser("set", help="change settings, like: set scene snow brightness 40")
    s.add_argument("pairs", nargs="*", metavar="name value")
    sy = sub.add_parser("say", help="put your own words in the ticker")
    sy.add_argument("words", nargs="+")
    sub.add_parser("scenes", help="list the scenes")
    pv = sub.add_parser("preview", help="show the scenes on the grid, one after another")
    pv.add_argument("scene", nargs="?", help="just this scene")
    pv.add_argument("--color", help="preview with this color (#rrggbb) as the current one")
    sub.add_parser("wifi", help="change the Wi-Fi network or password")
    f = sub.add_parser("flash", help="put Pimoroni's latest firmware on the board")
    f.add_argument("--force", action="store_true", help="flash even if it is already up to date")
    bk = sub.add_parser("backup", help="copy every file on the board to this computer")
    bk.add_argument("folder", nargs="?", help="where to put them (a new dated folder in Documents if left out)")
    sub.add_parser("logs", help="watch what the board is doing (Ctrl+C to stop)")
    return p


def show_settings_help() -> None:
    wizard.say("Settings:")
    for name, about in rules.ABOUT.items():
        wizard.say(f"  {name:<12} {about}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        match args.command:
            case None | "setup":
                wizard.setup(args.port)
            case "status":
                wizard.status(args.port)
            case "set":
                if not args.pairs:
                    show_settings_help()
                    return 0
                wizard.set_values(args.port, args.pairs)
            case "say":
                wizard.say_command(args.port, args.words)
            case "scenes":
                wizard.list_scenes()
            case "preview":
                wizard.preview_command(args.port, args.scene, args.color)
            case "wifi":
                wizard.wifi(args.port)
            case "flash":
                wizard.flash_command(args.port, args.force)
            case "backup":
                wizard.backup_command(args.port, args.folder)
            case "logs":
                wizard.logs(args.port)
    except KeyboardInterrupt:
        wizard.say("\nStopped.")
        return 130
    except EOFError:
        wizard.say("\nStopped: the setup needs answers typed in a terminal.")
        return 1
    except (wizard.Stop, BoardError, FirmwareError) as e:
        wizard.console.print(f"[bold red]Stopped:[/] {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
