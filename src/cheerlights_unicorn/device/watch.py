# Starts the program again after something on a computer stops it over USB.
#
# Ctrl-C (byte 3) stops a MicroPython program, and some software sends bytes like it to every serial
# port while it looks for a device of its own. The program then stays stopped, with its last frame still on the grid.
# A timer goes on running when the program stops, so it can tell, and restart the board.
#
# It leaves the board alone while someone is using it: Thonny and mpremote add names to the board's
# Python session, and a stray Ctrl-C does not. A soft reset, as the setup tool does, ends the timer.
import time

import machine

import __main__

CHECK_MS = 10000
STOPPED_MS = 120000  # longer than any wait for the network, which also holds up the frames

frames = 0  # the program adds 1 for every frame it draws

_seen = 0
_since = 0  # when frames was last seen to change
_names = ()
_timer = None  # kept here so it is not cleaned up


def start():
    """main.py calls this before it loads anything else, so a stop during loading counts too."""
    global _seen, _since, _names, _timer
    _seen = frames
    _since = time.ticks_ms()
    _names = set(__main__.__dict__)
    _names.add("app")  # main.py's next import
    _timer = machine.Timer(period=CHECK_MS, callback=_check)


def _check(_):
    global _seen, _since
    now = time.ticks_ms()
    if frames != _seen:
        _seen = frames
        _since = now
    elif time.ticks_diff(now, _since) >= STOPPED_MS and not set(__main__.__dict__) - _names:
        machine.reset()
