"""Which file-system calls the settings package makes on the GUI thread (Settings_Architecture_For_Growth.md,
proposal 8: no disk on the GUI thread).

``watch(monkeypatch)`` patches the file-system entry points every read, check, listing, path resolution and write goes
through (``os`` and ``os.path``'s, ``io.open``, ``nt._getfinalpathname``) and records each call made on the main thread
(the GUI thread: the process's first thread, where Qt runs) from inside ``core/settings``: the call, and the settings
package's innermost frame that led to it. Calls on any other thread, and calls no settings frame led to, pass
unrecorded.
"""
from __future__ import annotations

import io
import logging
import os
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

_SETTINGS_DIR = os.path.normcase(str(Path(__file__).resolve().parents[1] / "core" / "settings")) + os.sep
_LOGGING_DIR = os.path.normcase(os.path.dirname(logging.__file__)) + os.sep
_OS_CALLS = ("stat", "lstat", "scandir", "listdir", "open", "replace", "rename", "remove", "unlink", "mkdir",
             "makedirs", "rmdir", "fsync", "utime", "access")
_PATH_CALLS = ("exists", "lexists", "isfile", "isdir", "islink", "realpath", "getsize", "getmtime")


@dataclass
class DiskTouches:
    touches: list[tuple[str, str]] = field(default_factory=list)
    _inside: threading.local = field(default_factory=threading.local)

    def sites(self) -> list[str]:
        """Each distinct settings frame that touched the disk, with the calls it made."""
        calls: dict[str, set[str]] = {}
        for call, site in self.touches:
            calls.setdefault(site, set()).add(call)
        return [f"{site}: {', '.join(sorted(names))}" for site, names in sorted(calls.items())]


def _settings_site(also: tuple[str, ...] = ()) -> str | None:
    frame = sys._getframe(2)
    while frame is not None:
        filename = os.path.normcase(frame.f_code.co_filename)
        if filename.startswith(_LOGGING_DIR) or filename.startswith("<frozen") or "shibokensupport" in filename:
            return None     # a log record's own file writes (the log owner's), or a module's first import
        if filename.startswith(_SETTINGS_DIR) or filename in also:
            return f"{Path(filename).name}:{frame.f_code.co_name}"
        frame = frame.f_back
    return None


def watch(monkeypatch, also=()) -> DiskTouches:
    """``also``: modules outside the settings package whose own file actions are watched as well (repository paths,
    e.g. the preset row's Save Preset As in ``ui/tabs/media/preset_slider.py``)."""
    root = Path(__file__).resolve().parents[1]
    also = tuple(os.path.normcase(str(root / path)) for path in also)
    touches = DiskTouches()
    main = threading.main_thread()

    def wrap(name: str, original):
        def watched(*args, **kwargs):
            # One record per outermost call: an entry point that calls another (realpath -> lstat) counts once.
            if threading.current_thread() is main and not getattr(touches._inside, "busy", False):
                site = _settings_site(also)
                if site is not None:
                    touches.touches.append((name, site))
                    if os.environ.get("DISKWATCH_STACKS"):
                        import traceback
                        touches._inside.busy = True
                        stack = [line.split("\n")[0].replace(str(Path(__file__).resolve().parents[1]), "")
                                 for line in traceback.format_stack(limit=int(os.environ["DISKWATCH_STACKS"]))]
                        print("----", name, site, " <- ".join(reversed(stack[:-1])))
                        touches._inside.busy = False
            busy = getattr(touches._inside, "busy", False)
            touches._inside.busy = True
            try:
                return original(*args, **kwargs)
            finally:
                touches._inside.busy = busy
        return watched

    for name in _OS_CALLS:
        original = getattr(os, name, None)
        if original is not None:
            monkeypatch.setattr(os, name, wrap(f"os.{name}", original))
    for name in _PATH_CALLS:
        original = getattr(os.path, name, None)
        if original is not None:
            monkeypatch.setattr(os.path, name, wrap(f"os.path.{name}", original))
    monkeypatch.setattr(io, "open", wrap("open", io.open))
    import builtins
    monkeypatch.setattr(builtins, "open", wrap("open", builtins.open))
    if os.name == "nt":
        import nt
        monkeypatch.setattr(nt, "_getfinalpathname", wrap("nt._getfinalpathname", nt._getfinalpathname))
    return touches
