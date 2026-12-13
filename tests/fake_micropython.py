"""Lets the board's drawing code run on a computer: viper becomes a plain function."""

import builtins
import sys
import types

module = types.ModuleType("micropython")
module.viper = lambda f: f
module.const = lambda value: value
sys.modules.setdefault("micropython", module)
builtins.ptr8 = builtins.ptr32 = object  # viper's types, used only in annotations

# machine: interrupts on and off, as the sound code uses them. irq_off says whether they are off right now.
machine = types.ModuleType("machine")
machine.irq_off = False


def _disable_irq():
    was = machine.irq_off
    machine.irq_off = True
    return was


def _enable_irq(state):
    machine.irq_off = state


machine.disable_irq = _disable_irq
machine.enable_irq = _enable_irq
sys.modules.setdefault("machine", machine)
