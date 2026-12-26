"""The file name of the program that runs, as a graphics driver sees it: NVIDIA's keeps what it compiled by that name with
its ending, so a compile helps only a program of the same one (measured, ``Docs/Tasks/Design/Shader_Preparation.md``)."""
from __future__ import annotations

import os
import sys


def program_path() -> str:
    """The running file. Asked of the system, because a virtual environment's launcher and an unpacked build both name
    another."""
    if sys.platform == "win32":
        import ctypes

        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, len(buffer)):
            return buffer.value
        raise ctypes.WinError()
    return os.readlink("/proc/self/exe") if sys.platform.startswith("linux") else sys.executable


def program_name() -> str:
    """``SRPSS_Screensaver.exe`` for the unpacked saver, never its ``.scr``; ``python.exe`` from source."""
    return os.path.basename(program_path())
