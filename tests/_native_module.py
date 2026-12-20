"""The built native module a test loads: the one the product's bootstrap loads on this platform.

The tests named the Windows payload (``release/native_module``, a ``.pyd``) and so loaded a second copy on Linux, or
skipped there (20 Dec, the suite on Vulkan in Debian): one process holds one image of the module. The bootstrap's own
choice is the one owner (``rendering/quick/bootstrap.py`` ``_native_module_dir``): the package when it carries the
module, else this checkout's platform GitHub payload (``release/native_module`` or ``release/linux/native_module``).
"""
from __future__ import annotations

import sys
from pathlib import Path

from rendering.native import loader
from rendering.quick.bootstrap import _native_module_dir

MODULE_DIR: Path = _native_module_dir() or Path(loader.__file__).resolve().parent
MODULE_FILE: Path = MODULE_DIR / (f"{loader.MODULE_NAME}.abi3.so" if sys.platform == "linux"
                                  else f"{loader.MODULE_NAME}.pyd")
BUILT: bool = MODULE_FILE.is_file()
NOT_BUILT = f"the native core is not built in this checkout: no {MODULE_FILE}"
