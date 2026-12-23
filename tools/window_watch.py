"""Which windows a run puts where someone could see them: names, sizes and opacity, never a pixel (Windows).

    PY tools/window_watch.py PY -m pytest tests/test_x.py -q

Runs the command and, some thirty times a second, asks Windows for the windows of every process under it: on the user's
desktop, where nothing of a test may ever show, and on the test desktop (``tools/private_desktop.py``), where the same
windows are the proof that the run had some to show. One line for each test and class of window: the largest it was, the
most opaque, and from when to when it stood there. A window left open is named under each test that ran meanwhile.

A window counts as shown when it is visible, reaches into a monitor, has pixels (no empty region), is not cloaked and is
not known to be transparent. A layered window that states no alpha of its own (Qt's translucent windows bring it in
their pixels) counts as shown: nothing here can say that it is empty.

Exit: 3 when a window was shown on the user's desktop, else the command's own.
"""
from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import NamedTuple

import psutil

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.private_desktop import TEST_DESKTOP, USER_DESKTOP  # noqa: E402

SEEN_BY_THE_USER = 3
_EVERY_SECONDS = 0.03
_READ_AND_ENUMERATE = 0x0001 | 0x0040
_GWL_EXSTYLE, _WS_EX_LAYERED = -20, 0x00080000
_LWA_ALPHA = 0x2
_NULLREGION = 1
_DWMWA_CLOAKED = 14
_NOT_SAID = "not said"


class Window(NamedTuple):
    pid: int
    hwnd: int
    name: str                   # its class
    size: tuple[int, int]
    alpha: int | str            # 255 for an ordinary window; "not said" for a layered one that states none


def _libraries():
    user32, gdi32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
    user32.OpenDesktopW.restype = wintypes.HANDLE
    user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.LPARAM]
    user32.MonitorFromRect.restype = wintypes.HANDLE
    user32.GetWindowRgnBox.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetLayeredWindowAttributes.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.POINTER(wintypes.BYTE),
                                                  ctypes.POINTER(wintypes.DWORD)]
    for name in ("IsWindowVisible", "GetWindowRect", "GetClassNameW", "GetWindowLongW", "GetWindowThreadProcessId"):
        getattr(user32, name).argtypes = [wintypes.HWND, *{"GetWindowRect": [ctypes.POINTER(wintypes.RECT)],
                                                           "GetClassNameW": [wintypes.LPWSTR, ctypes.c_int],
                                                           "GetWindowLongW": [ctypes.c_int],
                                                           "GetWindowThreadProcessId": [ctypes.POINTER(wintypes.DWORD)],
                                                           }.get(name, [])]
    return user32, gdi32, ctypes.WinDLL("dwmapi")


def _alpha(user32, hwnd: int) -> int | str:
    if not user32.GetWindowLongW(hwnd, _GWL_EXSTYLE) & _WS_EX_LAYERED:
        return 255
    alpha, flags = wintypes.BYTE(), wintypes.DWORD()
    if not user32.GetLayeredWindowAttributes(hwnd, None, ctypes.byref(alpha), ctypes.byref(flags)):
        return _NOT_SAID
    return alpha.value if flags.value & _LWA_ALPHA else 255


def shown_windows(desktop: str) -> list[Window]:
    """Every top-level window someone looking at ``desktop`` would see; none when there is no such desktop."""
    user32, _gdi32, dwmapi = _libraries()
    handle = user32.OpenDesktopW(desktop, 0, False, _READ_AND_ENUMERATE)
    if not handle:
        return []
    found: list[Window] = []

    def look(hwnd, _parameter):
        area, pid, cloaked = wintypes.RECT(), wintypes.DWORD(), wintypes.DWORD()
        if not user32.IsWindowVisible(hwnd) or not user32.GetWindowRect(hwnd, ctypes.byref(area)):
            return True
        width, height = area.right - area.left, area.bottom - area.top
        if width <= 0 or height <= 0 or not user32.MonitorFromRect(ctypes.byref(area), 0):
            return True
        if user32.GetWindowRgnBox(hwnd, ctypes.byref(wintypes.RECT())) == _NULLREGION:
            return True
        if dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), _DWMWA_CLOAKED, ctypes.byref(cloaked), 4) == 0 and cloaked.value:
            return True
        alpha = _alpha(user32, hwnd)
        if alpha == 0:
            return True
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, name, 256)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        found.append(Window(int(pid.value), int(hwnd), name.value, (width, height), alpha))
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(look)
    try:
        user32.EnumDesktopWindows(handle, callback, 0)
    finally:
        user32.CloseDesktop(handle)
    return found


class Watch:
    """The windows of ``root`` and of everything under it, sample by sample."""

    def __init__(self, root: int) -> None:
        self._ours: dict[int, bool] = {root: True}
        self.kinds: dict[tuple, dict] = {}

    def _belongs(self, pid: int) -> bool:
        if pid not in self._ours:
            try:
                parent = psutil.Process(pid).ppid()
                self._ours[pid] = parent != 0 and parent != pid and self._belongs(parent)
            except (psutil.Error, RecursionError):
                self._ours[pid] = False
        return self._ours[pid]

    @staticmethod
    def _what_runs(pid: int) -> str:
        """The test under way: pytest keeps its name in its own environment, and a child started by it holds a copy."""
        try:
            process = psutil.Process(pid)
            test = process.environ().get("PYTEST_CURRENT_TEST", "").rsplit(" (", 1)[0]
            command = process.cmdline()
        except (psutil.Error, OSError):
            return "?"
        if "pytest" in command:
            return test
        script = next((Path(part).name for part in command[1:] if part.endswith(".py")), "")
        module = command[command.index("-m") + 1] if "-m" in command[:-1] else ""
        return f"{test} > child {script or module or Path(command[0]).name}"

    def look(self) -> None:
        for desktop in (USER_DESKTOP, TEST_DESKTOP):
            for window in shown_windows(desktop):
                if not self._belongs(window.pid):
                    continue
                kind = self.kinds.setdefault((desktop, self._what_runs(window.pid), window.name), {
                    "size": window.size, "alpha": window.alpha, "samples": 0, "first": time.monotonic(), "last": 0.0})
                kind["size"] = max(kind["size"], window.size, key=lambda size: size[0] * size[1])
                kind["alpha"] = max(kind["alpha"], window.alpha, key=lambda alpha: 0.5 if alpha == _NOT_SAID else alpha)
                kind["samples"] += 1
                kind["last"] = time.monotonic()

    def rows(self) -> list[dict]:
        return [{"desktop": desktop, "test": test, "class": name, "size": list(kind["size"]), "alpha": kind["alpha"],
                 "samples": kind["samples"], "seconds": round(kind["last"] - kind["first"], 1)}
                for (desktop, test, name), kind in self.kinds.items()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs=argparse.REMAINDER, help="the run to watch, with all its arguments")
    command = parser.parse_args(argv).command
    if not command:
        parser.error("no command to watch")
    ctypes.WinDLL("user32").SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))       # real sizes on a scaled display
    run = subprocess.Popen(command)
    watch, looks = Watch(run.pid), 0
    while run.poll() is None:
        watch.look()
        looks += 1
        time.sleep(_EVERY_SECONDS)
    rows = watch.rows()
    for row in rows:
        print(f"[WINDOW_WATCH] {row['desktop']}: {row['class']} {row['size'][0]}x{row['size'][1]} alpha {row['alpha']}, "
              f"{row['seconds']} s, {row['test']}")
    seen = [row for row in rows if row["desktop"] == USER_DESKTOP]
    print(f"[WINDOW_WATCH] {looks} looks: {len(seen)} kinds of window on the user's desktop, "
          f"{len(rows) - len(seen)} on the test desktop")
    return SEEN_BY_THE_USER if seen else run.returncode


if __name__ == "__main__":
    raise SystemExit(main())
