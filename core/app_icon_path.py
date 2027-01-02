"""Where the application's icon is, for whoever wants its file: the windows (``ui/app_icon.py``) and the music's process, which
tells Windows' list of volumes of it (``smp/host/sound.py``). Standard library only: that process loads nothing of a screen."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ICON_FILE_NAME = "SRPSS.ico"

#: The repository root in source, the distribution root in a compiled build (this module is ``core/app_icon_path.py``).
_PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def process_executable() -> str:
    """The running process's own image (the extracted executable of a onefile build); ``sys.executable`` elsewhere."""
    if sys.platform == "win32":
        try:
            import ctypes
            buffer = ctypes.create_unicode_buffer(32768)
            length = ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, len(buffer))
            if length:
                return buffer.value
        except Exception:
            pass
    return str(getattr(sys, "executable", "") or "")


def icon_path_candidates(*, package_root: Path | str | None = None, executable: str | None = None,
                         launcher: str | None = None) -> list[Path]:
    """The places ``SRPSS.ico`` can be, in order: the package root, the running executable's folder, the launcher's
    folder (``sys.argv[0]``). The keyword arguments replace the live values (tests simulate frozen layouts)."""
    root = Path(package_root) if package_root is not None else _PACKAGE_ROOT
    executable = process_executable() if executable is None else executable
    if launcher is None:
        launcher = sys.argv[0] if sys.argv else ""
    folders: list[Path] = [root]
    for value in (executable, launcher):
        if value:
            folders.append(Path(os.path.abspath(value)).parent)
    seen: set[str] = set()
    result: list[Path] = []
    for folder in folders:
        key = os.path.normcase(os.path.abspath(str(folder)))
        if key not in seen:
            seen.add(key)
            result.append(folder / ICON_FILE_NAME)
    return result
