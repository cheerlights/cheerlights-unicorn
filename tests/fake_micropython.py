"""Lets the board's drawing code run on a computer: viper becomes a plain function."""

import builtins
import sys
import types

module = types.ModuleType("micropython")
module.viper = lambda f: f
module.const = lambda value: value
sys.modules.setdefault("micropython", module)
builtins.ptr8 = builtins.ptr32 = object  # viper's types, used only in annotations
