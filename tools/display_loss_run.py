"""A crash hunt around a real display loss (R-293): pytest with a time on every line, the TV lost for some seconds when a
named test appears, the native stack of a fault, and the thread that raises Qt's screen signals.

    PY tools/display_loss_run.py --lose-at test_name [--seconds 8] [--cdb] [--watch-screens] -- tests/test_a.py tests/test_b.py

* ``--lose-at``: the first line that contains this text starts ``tools/display_control.py lose <seconds>``. Disruptive:
  the lead's only, with the operator's leave, and never in a test. Without it the run only adds times, which is how the
  moment is found: compare them with the loss in the failing run's log, then aim at the test running then. A loss that
  lands inside a long GUI-thread block is heard late, as two changes at once; that is when a dead pointer bites.
* ``--cdb``: under Windows' console debugger (the WinDbg store app's ``cdbX64.exe``), with the debug heap. At an access
  violation or a heap break it prints the registers, the faulting stack, the stack's words with symbols, and every
  thread. Symbols go to ``D:/Temp/symbols``. Slower: a batch of 160 s takes about 300 s.
* ``--watch-screens``: ``logs/screen_signals_<pid>.txt`` gets each ``screenRemoved``/``screenAdded``: whether the GUI
  thread raised it, and for any other thread its name, the windows it owns and its native stack (module+offset).

The method that found R-293: (1) times, to see what ran at the loss; (2) the loss aimed at that moment, until the fault
repeats; (3) ``--cdb`` for the stack, which names the Qt call that fails; (4) ``--watch-screens``, which names the thread
that caused it. Windows only.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "tools.display_loss_run"
NO_WINDOW = 0x08000000
SYMBOLS = r"srv*D:\Temp\symbols*https://msdl.microsoft.com/download/symbols"
REPORT = ".echo ===FAULT; .lastevent; r; kc 80; .echo ===STACKWORDS; dps @rsp L200; .echo ===THREADS; ~*kc 14; q"
CDB_SCRIPT = (f'sxd -c2 "{REPORT}" av\nsxd eh\nsxe -c "{REPORT}" c0000374\nsxe -c "{REPORT}" bpe\nsxd ld\ng\n')


def command(tests: list[str], *, cdb: str | None, watch: bool, script: str = "") -> list[str]:
    """The child's command line. Under cdb the venv's launcher is skipped: it only starts the real interpreter, and
    cdb would be attached to the launcher."""
    pytest = ["-u", "-m", "pytest", "-v", "-p", "no:cacheprovider"]
    if watch:
        pytest += ["-p", PLUGIN]
    if cdb is None:
        return [sys.executable, *pytest, *tests]
    return [cdb, "-cf", script, getattr(sys, "_base_executable", sys.executable), *pytest, "-p", "no:faulthandler", *tests]


def run(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.private_desktop import on_the_users_desktop, rerun_on_the_test_desktop

    if on_the_users_desktop():          # where the suite runs (tests/conftest.py); a debugger must hold the tests there
        return rerun_on_the_test_desktop()
    if args.lose_at and subprocess.run([sys.executable, "tools/display_control.py", "check"], cwd=ROOT,
                                       creationflags=NO_WINDOW).returncode:
        print("the TV cannot be taken out now (tools/display_control.py check)")
        return 2
    env = dict(os.environ)
    cdb = script = None
    if args.cdb:
        cdb = str(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WindowsApps" / "cdbX64.exe")
        if not os.path.lexists(cdb):
            print(f"no debugger at {cdb}: install WinDbg from the Microsoft Store")
            return 2
        env.update(__PYVENV_LAUNCHER__=sys.executable, _NT_SYMBOL_PATH=SYMBOLS)
        handle, script = tempfile.mkstemp(suffix=".txt", prefix="cdb_")
        os.write(handle, CDB_SCRIPT.encode("ascii"))
        os.close(handle)
    loss, wanted = None, args.lose_at
    try:
        child = subprocess.Popen(command(args.tests, cdb=cdb, watch=args.watch_screens, script=script or ""), cwd=ROOT,
                                 env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        for line in child.stdout:
            print(f"{time.strftime('%H:%M:%S')}.{int(time.time() * 10) % 10} {line.rstrip()[:220]}", flush=True)
            if wanted and wanted in line:
                wanted = None
                loss = subprocess.Popen([sys.executable, "tools/display_control.py", "lose", str(args.seconds)], cwd=ROOT,
                                        creationflags=NO_WINDOW)
                print("=== loss started", flush=True)
        code = child.wait()
    finally:
        if loss is not None:
            loss.wait()                 # the TV is back before this returns
        if script:
            os.unlink(script)
    print(f"exit {code} ({code & 0xFFFFFFFF:#x})")
    return int(code != 0)


# ---- the pytest plugin (--watch-screens) ----------------------------------------------------------------------------

_connected: list = []


def pytest_runtest_setup(item) -> None:
    if not _connected:
        watch_screen_signals()


def watch_screen_signals() -> bool:
    """Connect once the application exists (the first test's setup), from the GUI thread."""
    from PySide6.QtCore import QCoreApplication, Qt

    app = QCoreApplication.instance()
    if app is None:
        return False
    gui = threading.get_native_id()
    log = open(ROOT / "logs" / f"screen_signals_{os.getpid()}.txt", "w", buffering=1, encoding="utf-8")
    for name in ("screenRemoved", "screenAdded"):
        def raised(_screen, name=name):
            log.write(describe(name, gui) + "\n")

        getattr(app, name).connect(raised, Qt.ConnectionType.DirectConnection)      # on the raising thread, at once
        _connected.append(raised)
    return True


def describe(name: str, gui: int) -> str:
    thread = threading.get_native_id()
    if thread == gui:
        return f"{time.strftime('%H:%M:%S')} {name} on the GUI thread"
    return "\n   ".join([f"{time.strftime('%H:%M:%S')} {name} on ANOTHER thread {thread} {thread_name()!r}, "
                         f"windows {windows_of(thread)}", *native_stack()])


def thread_name() -> str:
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentThread.restype = ctypes.c_void_p
    kernel.GetThreadDescription.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    name = ctypes.c_wchar_p()
    kernel.GetThreadDescription(kernel.GetCurrentThread(), ctypes.byref(name))
    return name.value or ""


def windows_of(thread: int) -> list[str]:
    """The class names of a thread's top-level windows: Windows sends a display change to each of their threads."""
    from ctypes import wintypes

    user, found = ctypes.WinDLL("user32"), []

    def seen(window, _):
        name = ctypes.create_unicode_buffer(256)
        user.GetClassNameW(wintypes.HWND(window), name, 256)
        found.append(name.value)
        return True

    user.EnumThreadWindows(int(thread), ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(seen), 0)
    return found


def native_stack(limit: int = 60) -> list[str]:
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.GetModuleHandleExW.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.HMODULE)]
    kernel.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    frames = (ctypes.c_void_p * limit)()
    lines = []
    for address in frames[:kernel.RtlCaptureStackBackTrace(0, limit, frames, None)]:
        module, path = wintypes.HMODULE(), ctypes.create_unicode_buffer(520)
        if address and kernel.GetModuleHandleExW(6, address, ctypes.byref(module)) and module.value:  # by address, no ref
            kernel.GetModuleFileNameW(module, path, 520)
            lines.append(f"{os.path.basename(path.value)}+{address - module.value:#x}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lose-at", default="", help="lose the TV when this text first appears")
    parser.add_argument("--seconds", type=int, default=8)
    parser.add_argument("--cdb", action="store_true")
    parser.add_argument("--watch-screens", action="store_true")
    parser.add_argument("tests", nargs="+")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
