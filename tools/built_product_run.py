"""Run a BUILT product (``release/screensaver``, ``release/diagnostic``, ``release/dashboard``) out of sight.

``tools/d1_run.py`` patches the engine inside a source process, which a compiled product does not allow. This tool drives
the product from outside only: a private desktop (``tools/private_desktop.py``), a home of its own on D:, posted window
messages, UI Automation names, and what the product writes in its own logs.

    python tools/built_product_run.py F:/.../release/diagnostic --scene probe
    python tools/built_product_run.py F:/.../release/diagnostic --scene saver | slots --mode bubble
    python tools/built_product_run.py F:/.../release/diagnostic --scene mode --mode concrete_rain --preset 2
    python tools/built_product_run.py F:/.../release/diagnostic --scene settings | guided | visualizer_studio | theme_studio

Pictures, reports and logs go through ``tools/artifact_paths.py`` and ``tools/evidence_media.py``: written in owner
scratch, published to the evidence folder when the run is sound, kept in scratch (the path is printed) when it is not.

One scene is one run. A second process of this file, the hand, runs ON the private desktop: only there can windows be
listed, clicked and read. The hand starts the product inside a job object, so nothing the product started outlives it.

Rules this file keeps (``tests/test_built_product_run.py``):

* **Pictures are read with ``PrintWindow(PW_RENDERFULLCONTENT)`` only, and only after that read returned a window of
  known colours exactly.** On a private desktop ``BitBlt`` and ``PrintWindow(0)`` return the user's REAL screen (23 Dec:
  a prototype saved the operator's browser that way), and so does ``QScreen.grabWindow(0)``: the product's own ``\\``
  capture is therefore never pressed. The saver's Vulkan windows read back blank; blank is reported as "no picture".
* What a mode drew is seen in the picture the product itself makes of a layout slot: read from its own window's frame
  (``rendering/quick/scene_picture.py``), never from a screen. So a mode's run loads a slot that holds its own layout.
* The sandbox is on D:, never an installed or shared folder. ``USERPROFILE`` moves with the other folders: the onefile
  extraction and Qt's caches follow it, not ``LOCALAPPDATA``.
* No sound: a profile with a sound setting on is refused; media and volume keys are refused.
* The Reddit helper: an ordinary Screensaver would run the INSTALLED scheduled task. A healthy heartbeat in the sandbox
  makes it reuse "the running helper"; no run starts without it, and the helper log is checked afterwards.

What else a report can show:

* ``left_behind``: NVIDIA's driver starts four or five ``nvngx_update.exe``, each with a console host, inside every start
  that asks for DLSS (Settings alone too); they can outlive a short run by ten seconds. The tool answers only for the
  product's own processes.
* ``automation_noise``: ``0x8001010d`` in a crash log is this tool's UI Automation question reaching Qt inside a sent
  message; a scene that asks nothing (``guided``, ``mode``) has none.
* ``first_draw_s``: from the mode's first second on screen to its first draw. On empty caches the old Dashboard's
  Shockwave Grid needed 12 s (GPU shared); a mode's run waits up to 90 s for that draw, and ``--seconds`` is only the
  most it may take.

It cannot prove an installer, the taskbar, a real lock or unlock, sound or cadence.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths, evidence_media  # noqa: E402

SANDBOX_PARENT = Path("D:/Temp/Scratch/SRPSS/built_product_run")
PRODUCTS = {"SRPSS_Screensaver.scr": "screensaver", "SRPSS_Screensaver_Diagnostic.scr": "diagnostic",
            "SRPSS_Dashboard.exe": "dashboard"}
OWNER = "built_product_run"
SCENES = ("probe", "saver", "slots", "mode", "settings", "guided", "visualizer_studio", "theme_studio")
#: The sandbox's two wallpapers: a picture of a display is kept only when it shows one of them.
WALLPAPERS = {"a_teal": (18, 92, 104), "b_rust": (140, 66, 38)}
SETTINGS_PAGES = ("Sources", "Display", "Transitions", "Widgets", "Layout", "Visualizers", "3D Quality", "Accessibility",
                  "Themes", "About", "Quick Start")
SOUND_KEYS = ("widget_glow_jedi_mode", "play_sound_on_new_mail", "sound", "sound_enabled")
#: Every folder variable that moves into the sandbox.
MOVED_FOLDERS = ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "TEMP", "TMP")
#: The scenes that start the saver itself; the others open Settings.
SAVER_SCENES = ("saver", "slots", "mode")
#: Both hold the sandbox's own layout: the first has a picture from before the start, the second none yet.
PICTURED_SLOT, BARE_SLOT = "1", "2"
#: The keys a scene may post: hide or show the widgets, leave (or close a slot's preview), the two layout slots.
KEYS = {"widgets": 0x5A, "exit": 0x1B, "slot_1": 0x31, "slot_2": 0x32}
PW_RENDERFULLCONTENT = 2
WM_CLOSE, WM_KEYDOWN, WM_KEYUP, WM_MOUSEMOVE = 0x0010, 0x0100, 0x0101, 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0201, 0x0202, 0x0204, 0x0205
READY = re.compile(r"first frame presented|\[STARTUP_REVEAL\] Display ready")
SLOT_SHOWN = (r"\[STARTUP_REVEAL\] Display ready|\[RENEWAL\] layout load: reveal complete"
              r"|\[LAYOUT_LOAD\] slot_load: this layout is on screen already")
DRAWS = re.compile(r"viz_mode=(?!none)\S+ viz_draw_fps=(?!0+(?:\.0+)?(?![\d.]))\d")
PICTURE_UNREADABLE = re.compile(r"Error decoding|Unsupported image format|Cannot open: file")
# The first line of a boxed record; the logger draws ERROR and CRITICAL with other lines than WARNING.
BOXED = re.compile(r"^[╔╭┏┌]\W*(WARNING|ERROR|CRITICAL)\b")
FAULT = re.compile(r"Windows fatal exception|access violation|BufferError|Traceback \(most recent call last\)", re.I)
FACTS = {
    "startup": r"\[STARTUP\] (entrypoint=.*)", "icon": r"\[ICON\] (.*)", "quick": r"Qt Quick bootstrap configured \((.*?), gl=",
    "backend": r"\[QUICK_BACKEND\] (.*)", "routing": r"\[VIS_ROUTING\] .*?(chosen_screen=.*)",
    "exit": r"Exiting \((code=-?\d+)\)", "qt_messages": r"\[QT_CAPTURE\] pre-exit snapshot .*?(warning=\d+ error=\d+ critical=\d+)",
    "settings_writes": r"\[SETTINGS_PERSIST\] (.*?failed=\d+)", "studio": r"\[STUDIO\] (presented .*|shown in full .*)",
    "slots": r"\[LAYOUT_SLOT\] (.*)", "transition": r"\[PERF_HUD\] .*?transition=T_(?!idle)(\w+?)_\d+/", "drawing": r"\[PERF_HUD\] .*?(viz_mode=\S+ viz_draw_fps=\d+)",
}
#: Logged when a UI Automation question reaches Qt inside a sent message: this tool's own doing, not the product's.
AUTOMATION_NOISE = "0x8001010d"
QML_MODULES = ("QtQuick", "QtQuick/Effects", "QtQuick/Shapes", "QtQuick/Controls/Basic", "QtQml")
PLUGINS = ("platforms/qwindows.dll", "imageformats/qsvg.dll", "iconengines/qsvgicon.dll", "imageformats/qjpeg.dll",
           "imageformats/qwebp.dll", "tls/qschannelbackend.dll")
#: What no product may hold: the music player's modules, Qt Multimedia and its FFmpeg (the app's sounds have a module of
#: their own), codec test files, secrets and somebody's settings.
UNWANTED = re.compile(r"_srpss_audio|audio_(?:core|listener|module)|client_secrets|settings_v\d"
                      r"|Qt6?Multimedia|ffmpeg|mediaplugin|(?:avcodec|avformat|avutil|swresample|swscale)-"
                      r"|\.(?:ape|apl|wv|flac|opus|m4a|aac|wav)$", re.I)
#: What NVIDIA's driver starts inside any program that asks for DLSS, and what ends by itself: not the product's own.
DRIVERS_OWN = frozenset({"nvngx_update.exe", "conhost.exe"})
HELPER_STARTED = re.compile(r"task-launched|task-launch-failed|launch attempt|launch accepted|scheduled task", re.I)


class Refusal(RuntimeError):
    """The run would break one of this file's rules, so nothing is started."""


# ---------------------------------------------------------------------------------------------------- the sandbox

def _inside(path: Path, root: str | Path) -> bool:
    path, root = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
    return path == root or path.startswith(root.rstrip("\\") + "\\")


def _installed_roots() -> list[str]:
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "APPDATA", "LOCALAPPDATA")
    return [os.environ[name] for name in names if os.environ.get(name)]


def find_product(folder: Path) -> tuple[Path, str]:
    """The one product executable in a release folder, and which product it is."""
    folder = Path(folder)
    if any(_inside(folder, root) for root in _installed_roots()):
        raise Refusal(f"{folder} is an installed location; only a build's release folder is run")
    found = [folder / name for name in PRODUCTS if (folder / name).is_file()]
    if len(found) != 1:
        raise Refusal(f"{folder} holds {len(found)} known product executables, not one")
    return found[0], PRODUCTS[found[0].name]


def check_sandbox(path: Path) -> Path:
    """``path`` if a sandbox may be made there: on D:, inside this tool's own scratch folder."""
    path = Path(path)
    if not _inside(path, SANDBOX_PARENT) or os.path.normcase(os.path.abspath(path)) == os.path.normcase(
            os.path.abspath(SANDBOX_PARENT)):
        raise Refusal(f"the sandbox must be a folder inside {SANDBOX_PARENT}, not {path}")
    return path


def sandbox_environment(sandbox: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """``base`` with every folder variable a product reads moved into ``sandbox``; Python's and Qt's own are dropped."""
    home = sandbox / "home"
    environment = {name: value for name, value in dict(os.environ if base is None else base).items()
                   if not name.upper().startswith(("PYTHON", "QT_", "QML", "SRPSS", "VIRTUAL_ENV"))}
    moved = {"USERPROFILE": home, "APPDATA": home / "AppData" / "Roaming", "LOCALAPPDATA": home / "AppData" / "Local",
             "PROGRAMDATA": sandbox / "ProgramData", "ALLUSERSPROFILE": sandbox / "ProgramData",
             "TEMP": sandbox / "temp", "TMP": sandbox / "temp"}
    drive, tail = os.path.splitdrive(str(home))
    for name in [name for name in environment if name.upper() in {*moved, "HOMEDRIVE", "HOMEPATH"}]:
        del environment[name]
    environment.update({name: str(path) for name, path in moved.items()}, HOMEDRIVE=drive, HOMEPATH=tail)
    return environment


def sounds_on(document: object) -> list[str]:
    """The sound settings that are on anywhere in a settings document."""
    if isinstance(document, dict):
        own = [key for key, value in document.items() if key.rsplit(".", 1)[-1] in SOUND_KEYS and value not in (False, None)]
        return own + [name for value in document.values() for name in sounds_on(value)]
    return [name for value in document for name in sounds_on(value)] if isinstance(document, list) else []


def _write_wallpapers(folder: Path) -> None:
    """Two plain pictures: a wallpaper change needs a second one."""
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    for name, colour in WALLPAPERS.items():
        Image.new("RGB", (1920, 1080), colour).save(folder / f"{name}.png")


def _save_slots(manager, *, pictured: bool) -> None:
    """The sandbox's layout in both slots, and the first one's picture as an earlier session left it."""
    from core.settings.layout_slots import layout_slot_fingerprint, save_layout_slot, stored_layout_slot
    widgets = manager.get_widgets_map()
    for slot in (PICTURED_SLOT, BARE_SLOT):
        widgets = save_layout_slot(widgets, slot)
    manager.set_widgets_map(widgets, emit_change=False)
    if pictured:
        from PIL import Image
        fingerprint = layout_slot_fingerprint(stored_layout_slot(manager.get("widgets"), PICTURED_SLOT))
        picture = Path(manager.get_settings_dir()) / "layout_slots" / f"slot_{PICTURED_SLOT}_{fingerprint}.jpg"
        picture.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (640, 360), WALLPAPERS["b_rust"]).save(picture)


def prepare_sandbox(sandbox: Path, kind: str, scene: str, mode: str, display: int, preset: int | None = None) -> dict[str, str]:
    """The home the product gets: folders, the frozen profile, the helper heartbeat. The extraction is kept.

    This process moves in first: the profile is written by the project's own settings code, which must not see the
    user's folders either."""
    environment = sandbox_environment(check_sandbox(sandbox))
    os.environ.update({name: environment[name] for name in MOVED_FOLDERS})
    from tools.visualizer_live_check import _prepare_profile
    home, roaming = sandbox / "home", Path(environment["APPDATA"])
    for stale in (roaming, sandbox / "logs", sandbox / "profile_work"):
        shutil.rmtree(stale, ignore_errors=True)
    for folder in ("Documents", "Pictures", "Desktop", "Downloads", "Music", "Videos", "AppData/Local"):
        (home / folder).mkdir(parents=True, exist_ok=True)
    for folder in (sandbox / "temp", sandbox / "logs", sandbox / "ProgramData" / "SRPSS" / "helper_signals"):
        folder.mkdir(parents=True, exist_ok=True)
    folder_name = "SRPSS_Dashboard" if kind == "dashboard" else "SRPSS"
    profile = _prepare_profile(sandbox / "profile_work", mode, preset, {}, settings_folder=folder_name)
    from core.settings import SettingsManager
    manager = SettingsManager(application="Dashboard" if kind == "dashboard" else "Screensaver", storage_base_dir=profile)
    _write_wallpapers(sandbox / "wallpapers")
    changes = {"widgets.spotify_visualizer.monitor": str(display + 1), "widgets.media.monitor": str(display + 1),
               "input.interaction_mode": True,
               "sources.folders": [] if scene == "guided" else [str(sandbox / "wallpapers")]}
    for key, value in changes.items():
        manager.set(key, value)
    if scene in ("mode", "slots"):
        _save_slots(manager, pictured=scene == "slots")
    if not manager.flush(timeout=10.0):
        raise Refusal("the sandbox's settings did not reach disk")
    shutil.move(str(profile), str(roaming))
    shutil.rmtree(sandbox / "profile_work", ignore_errors=True)
    heartbeat = {"updated_at": time.time() + 365 * 86400, "pid": 0, "owner_pid": 0, "persistent": True}
    heartbeat_file(sandbox).write_text(json.dumps(heartbeat), encoding="utf-8")
    return environment


def payload_folder(exe: Path, kind: str, sandbox: Path) -> Path | None:
    """The unpacked product: the Dashboard's own folder, or the onefile's extraction in the sandbox (None before the
    first run). An extraction of another build is removed."""
    if kind == "dashboard":
        return exe.parent
    extractions, stamp = sandbox / "home/AppData/Local/SRPSS/onefile", sandbox / "product.txt"
    state = exe.stat()
    identity = f"{exe} {state.st_size} {state.st_mtime_ns}"
    if not (stamp.is_file() and stamp.read_text(encoding="utf-8") == identity):
        shutil.rmtree(extractions, ignore_errors=True)
        stamp.write_text(identity, encoding="utf-8")
    found = [path for path in extractions.glob("*") if (path / "PySide6").is_dir()]
    return found[0] if len(found) == 1 else None


def install_shared_tree(payload: Path, sandbox: Path) -> None:
    """Themes, presets and sounds where an installer puts them, from the product's own packed copy."""
    shared = sandbox / "ProgramData" / "SRPSS"
    for source, target in (("themes", "themes"), ("presets/visualizer_modes", "presets/visualizer_modes"),
                           ("resources", "sounds")):
        shutil.rmtree(shared / target, ignore_errors=True)
        shutil.copytree(payload / source, shared / target)


def contents(payload: Path, exe: Path) -> dict:
    """What the unpacked product holds of what the source needs; ``missing`` names the rest, ``unwanted`` what it may
    not hold."""
    from hashlib import sha256
    needed = [*(f"PySide6/qt-plugins/{name}" for name in PLUGINS), *(f"PySide6/qml/{name}/qmldir" for name in QML_MODULES),
              "SRPSS.ico", "ui/resources/assets.rcc", "ui/resources/onboarding_assets.rcc", "rendering/quick/qml",
              "ui/studio/qml", "assets/production/studio_clips", "assets/textures/waveform_floor", "resources/tutuogg.ogg",
              "resources/jedimodeyall.mp3", "rendering/native/_srpss_native_core.pyd", "rendering/native/nvngx_dlss.dll"]
    core = payload / "rendering/native/_srpss_native_core.pyd"
    themes = payload / "themes"
    return {"missing": [name for name in needed if not (payload / name).exists()],
            "unwanted": sorted(str(path.relative_to(payload)) for path in payload.rglob("*") if UNWANTED.search(path.name)),
            "appearance_themes": len(list(themes.glob("*.srappearance"))),
            "older_themes": len([*themes.rglob("*.srtheme"), *themes.rglob("*.srwtheme")]),
            "presets": len(list((payload / "presets/visualizer_modes").rglob("*.json"))),
            "third_party_notices": len(list((exe.parent / "third_party_notices").glob("*"))),
            "native_core_sha256": sha256(core.read_bytes()).hexdigest() if core.is_file() else None,
            "exe_sha256": sha256(exe.read_bytes()).hexdigest()}


def heartbeat_file(sandbox: Path) -> Path:
    return sandbox / "ProgramData" / "SRPSS" / "helper_signals" / "reddit_helper_heartbeat.json"


def check_ready_to_start(sandbox: Path) -> None:
    """The last gate before a start: no sound setting on, and a heartbeat that keeps the installed helper out of it."""
    documents = sorted((sandbox / "home" / "AppData" / "Roaming").rglob("settings_v*.json"))
    if not documents:
        raise Refusal("the sandbox holds no settings: the product would look for older ones elsewhere")
    for path in documents:
        noisy = sounds_on(json.loads(path.read_text(encoding="utf-8")))
        if noisy:
            raise Refusal(f"{path.name} has a sound on: {', '.join(noisy)}")
    try:
        beat = json.loads(heartbeat_file(sandbox).read_text(encoding="utf-8"))
        healthy = float(beat["updated_at"]) > time.time() + 3600 and beat["pid"] == 0 and beat["owner_pid"] == 0
    except (OSError, ValueError, KeyError):
        healthy = False
    if not healthy:
        raise Refusal("no healthy helper heartbeat in the sandbox: the product would run the installed helper task")


def product_command(exe: Path, scene: str, sandbox: Path, seconds: float, display: int, backend: str = "") -> list[str]:
    if scene == "probe":
        return [str(exe), "--native-core-probe", str(sandbox / "logs" / "native_core_probe.json"), "--platform", "offscreen"]
    common = ["--noupdates", "--app-sounds=off", f"--log-dir={sandbox / 'logs'}", "--viz", "--life", "--studio", "--perf"]
    if backend:
        common.append(f"--graphics-backend={backend}")
    if scene not in SAVER_SCENES:
        return [str(exe), "/c", *common]
    return [str(exe), "/s", "--only-display", str(display), "--exit-after", f"{seconds:g}", *common]


# ------------------------------------------------------------------------------- the hand, on the private desktop

def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    user32.GetWindowDC.restype, user32.GetWindowDC.argtypes = wintypes.HDC, [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    return user32


def read_window(hwnd: int):
    """A window's own pixels, or None when it is blank (a GPU window reads back as one flat backdrop). The only read
    of pixels in this file."""
    user32, gdi32 = _user32(), ctypes.WinDLL("gdi32")
    gdi32.CreateCompatibleDC.restype, gdi32.CreateCompatibleDC.argtypes = wintypes.HDC, [wintypes.HDC]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype, gdi32.SelectObject.argtypes = wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, wintypes.UINT]
    gdi32.DeleteObject.argtypes, gdi32.DeleteDC.argtypes = [wintypes.HGDIOBJ], [wintypes.HDC]
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    window_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    held = gdi32.SelectObject(memory_dc, bitmap)
    data = (ctypes.c_ubyte * (width * height * 4))()
    try:
        if not user32.PrintWindow(hwnd, memory_dc, PW_RENDERFULLCONTENT):
            return None
        header = (ctypes.c_byte * 40)()
        ctypes.memmove(header, (wintypes.DWORD * 4)(40, width, ctypes.c_uint32(-height).value, 1 | (32 << 16)), 16)
        gdi32.GetDIBits(memory_dc, bitmap, 0, height, data, header, 0)
    finally:
        gdi32.SelectObject(memory_dc, held)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, window_dc)
    from PIL import Image
    image = Image.frombuffer("RGB", (width, height), bytes(data), "raw", "BGRX", 0, 1)
    return None if is_blank(image) else image


def is_blank(image) -> bool:
    return all(high - low <= 24 for low, high in image.getextrema())


def shows_a_wallpaper(image) -> bool:
    """At least a quarter of the picture is one of the sandbox's own flat wallpapers: it cannot be the user's screen."""
    small = list(image.convert("RGB").resize((96, 54)).getdata())
    return any(sum(max(abs(a - b) for a, b in zip(pixel, colour)) <= 12 for pixel in small) >= len(small) / 4
               for colour in WALLPAPERS.values())


def reads_only_its_own_window() -> bool:
    """The read returns exactly the two colours of a window of this process, 400 x 200, drawn by GDI."""
    import tkinter
    from collections import Counter
    root = tkinter.Tk()
    root.overrideredirect(True)
    root.geometry("400x200+80+80")
    canvas = tkinter.Canvas(root, width=400, height=200, highlightthickness=0, bd=0, bg="#c921bb")
    canvas.create_rectangle(200, 0, 400, 200, fill="#118f47", outline="")
    canvas.pack()
    for _ in range(20):
        root.update()
        time.sleep(0.02)
    user32 = _user32()
    user32.GetAncestor.restype, user32.GetAncestor.argtypes = wintypes.HWND, [wintypes.HWND, wintypes.UINT]
    image = read_window(user32.GetAncestor(root.winfo_id(), 2))
    root.destroy()
    if image is None:
        return False
    counts = Counter(image.getdata())
    return counts[(201, 33, 187)] + counts[(17, 143, 71)] >= 0.99 * image.width * image.height


class Job:
    """A job object this process puts itself in: whatever it starts is a member, and dies with it."""

    def __init__(self) -> None:
        kernel32 = self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                       ctypes.c_void_p]
        self._handle = kernel32.CreateJobObjectW(None, None)
        limits = (ctypes.c_byte * 144)()                                # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, x64
        ctypes.memmove(ctypes.byref(limits, 16), ctypes.byref(wintypes.DWORD(0x2000)), 4)    # KILL_ON_JOB_CLOSE
        if not (self._handle and kernel32.SetInformationJobObject(self._handle, 9, limits, 144)
                and kernel32.AssignProcessToJobObject(self._handle, kernel32.GetCurrentProcess())):
            raise ctypes.WinError(ctypes.get_last_error())

    def others(self) -> list[int]:
        """The live members that are not this process."""
        listed = (ctypes.c_size_t * 257)()                              # two DWORD counts, then the pids
        self._kernel32.QueryInformationJobObject(self._handle, 3, listed, ctypes.sizeof(listed), None)
        return [int(pid) for pid in listed[1:] if pid and pid != os.getpid()]

    def names(self) -> dict[int, str]:
        """The live members that are not this process, by the file name of their program ("?" when Windows won't say)."""
        kernel32, found = self._kernel32, {}
        kernel32.OpenProcess.restype = wintypes.HANDLE
        for pid in self.others():
            handle = kernel32.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
            name, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            known = handle and kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, name, ctypes.byref(size))
            found[pid] = Path(name.value).name if known else "?"
            if handle:
                kernel32.CloseHandle(wintypes.HANDLE(handle))
        return found


def left_behind(names: dict[int, str]) -> dict[int, str]:
    """Of the processes still alive after the product's end, those the product itself must answer for."""
    return {pid: name for pid, name in names.items() if name.lower() not in DRIVERS_OWN}


class Hand:
    """What can be done to the product's windows from outside."""

    def __init__(self, job: Job, logs: list[Path], pictures: Path) -> None:
        self.job, self.logs, self.pictures = job, logs, pictures
        self.began, self.events, self._automation = time.monotonic(), [], None

    def say(self, what: str, **facts) -> None:
        self.events.append({"t": round(time.monotonic() - self.began, 2), "what": what, **facts})
        print(json.dumps(self.events[-1], ensure_ascii=False), flush=True)

    def windows(self) -> list[tuple[int, str, tuple[int, int, int, int]]]:
        """The product's visible windows of a real size, front first."""
        user32, members, found = _user32(), set(self.job.others()), []

        def visit(hwnd, _unused):
            pid, rect = wintypes.DWORD(), wintypes.RECT()
            user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
            if pid.value in members and user32.IsWindowVisible(wintypes.HWND(hwnd)):
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                if rect.right - rect.left > 200 and rect.bottom - rect.top > 120:
                    title = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(wintypes.HWND(hwnd), title, 256)
                    found.append((int(hwnd), title.value, (rect.left, rect.top, rect.right, rect.bottom)))
            return True
        user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit), 0)
        return found

    def log_text(self) -> str:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace")
                         for folder in self.logs if folder.is_dir() for path in sorted(folder.glob("*.log")))

    def wait(self, condition, seconds: float):
        """The first true answer of ``condition`` within ``seconds``, else its last one."""
        until = time.monotonic() + seconds
        while not (answer := condition()) and time.monotonic() < until:
            time.sleep(0.2)
        return answer

    def key(self, hwnd: int, name: str) -> None:
        for message, extra in ((WM_KEYDOWN, 1), (WM_KEYUP, 0xC0000001)):
            _user32().PostMessageW(hwnd, message, KEYS[name], extra)
        self.say("key", name=name)

    def click(self, hwnd: int, x: int, y: int, *, right: bool = False) -> None:
        """A click at a client position, in physical pixels."""
        where = (y << 16) | (x & 0xFFFF)
        down, up, held = (WM_RBUTTONDOWN, WM_RBUTTONUP, 2) if right else (WM_LBUTTONDOWN, WM_LBUTTONUP, 1)
        for message, buttons in ((WM_MOUSEMOVE, 0), (down, held), (up, 0)):
            _user32().PostMessageW(hwnd, message, buttons, where)
            time.sleep(0.05)

    def element(self, hwnd: int, name: str):
        """The first UI Automation element called ``name`` in a window, or None."""
        import comtypes.client
        if self._automation is None:
            comtypes.client.gen_dir = None                # made in memory: nothing is written to the shared .venv
            module = comtypes.client.GetModule("UIAutomationCore.dll")
            self._automation = module, comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}",
                                                                    interface=module.IUIAutomation)
        module, automation = self._automation
        try:
            wanted = automation.CreatePropertyCondition(module.UIA_NamePropertyId, name)
            found = automation.ElementFromHandle(hwnd).FindFirst(module.TreeScope_Descendants, wanted)
            return found if found else None
        except Exception as error:
            self.say("automation failed", name=name, error=repr(error))
            return None

    def press(self, hwnd: int, name: str) -> bool:
        """Click the middle of the control called ``name``."""
        element = self.element(hwnd, name)
        if element is None:
            self.say("not found", name=name)
            return False
        rect = element.CurrentBoundingRectangle
        point = wintypes.POINT((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        _user32().ScreenToClient(hwnd, ctypes.byref(point))
        self.click(hwnd, point.x, point.y)
        return True

    def names(self, hwnd: int) -> list[str]:
        """The distinct control names a window tells UI Automation."""
        self.element(hwnd, "")
        module, automation = self._automation
        try:
            found = automation.ElementFromHandle(hwnd).FindAll(module.TreeScope_Descendants, automation.CreateTrueCondition())
            return [name for name in dict.fromkeys(found.GetElement(i).CurrentName for i in range(found.Length)) if name]
        except Exception as error:
            self.say("automation failed", name="*", error=repr(error))
            return []

    def picture(self, hwnd: int, name: str, *, display: bool = False) -> bool:
        image = read_window(hwnd)
        if image is not None and display and not shows_a_wallpaper(image):
            self.say("picture DISCARDED unseen: it does not show the sandbox's wallpaper", name=name)
            return False
        if image is not None:
            image.save(self.pictures / f"{name}.png")
        self.say("picture" if image is not None else "no picture (the window reads back blank)", name=name)
        return image is not None

    def close(self, hwnd: int) -> None:
        _user32().PostMessageW(hwnd, WM_CLOSE, 0, 0)


def _play_saver(hand: Hand, scene: str) -> None:
    shown = hand.wait(hand.windows, 60)
    ready = hand.wait(lambda: READY.search(hand.log_text()), 60)
    hand.say("first frame" if ready else "NO first frame", windows=[w[1:] for w in shown])
    if not (shown and ready):
        return
    display = shown[0][0]
    if scene != "saver":
        drawn = hand.wait(lambda: DRAWS.search(hand.log_text()), 90)      # shaders of a first start may take that long
        hand.say("the Visualizer draws" if drawn else "the Visualizer does NOT draw")
        time.sleep(3)
        if drawn:
            (_play_slots if scene == "slots" else _picture_of_the_mode)(hand)
        hand.key(hand.windows()[0][0], "exit")
        return
    time.sleep(6)
    hand.picture(display, "saver", display=True)
    for word in ("Hiding", "Showing"):                # Z twice: every widget fades out and in again
        hand.key(display, "widgets")
        done = hand.wait(lambda: f"[WIDGETS] {word}" in hand.log_text(), 5)
        hand.say(f"Z: {word}" if done else f"Z did NOT answer ({word})")
        time.sleep(1.5)
        if word == "Hiding":
            hand.picture(display, "saver_without_widgets", display=True)
    hand.click(display, 300, 200)                    # a double click: the next picture, so a transition
    hand.click(display, 300, 200)
    hand.say("double click for the next picture")
    time.sleep(5)
    # The Context Menu, proved by its Settings row: the menu itself is drawn by the saver's own window.
    scale = _user32().GetDpiForWindow(wintypes.HWND(display)) / 96.0
    for row in (193, 155, 231):                       # Settings' middle with, without and with one more row above it
        hand.click(display, 300, 200, right=True)
        time.sleep(1.2)
        hand.click(display, int(300 + 60 * scale), int(200 + row * scale))
        opened = hand.wait(lambda: [w for w in hand.windows() if w[0] != display], 6)
        if opened:
            break
    hand.say("Context Menu opened Settings" if opened else "Context Menu: Settings did NOT open", windows=[w[1:] for w in opened])
    if opened:
        time.sleep(3)
        hand.picture(opened[0][0], "settings_from_menu")
        hand.close(opened[0][0])


def _load_slot(hand: Hand, slot: str) -> bool:
    """A slot's two presses: the first only shows it, the second loads it. The saver shows it once the renewal in place
    has faded in, at once when it is the layout on screen, or, where the load needs a new display, once that is ready."""
    def said(what) -> int:
        return len(re.findall(what, hand.log_text()))
    loaded, ready = rf"\[LAYOUT_SLOT\] Loaded Quick layout slot {slot}\b", SLOT_SHOWN
    loads, reveals = said(loaded), said(ready)
    hand.key(hand.windows()[0][0], f"slot_{slot}")
    time.sleep(2)                                       # the preview waits four seconds for the second press
    if said(loaded) != loads:
        hand.say(f"slot {slot}'s first press loaded it: NOT a preview")
    hand.key(hand.windows()[0][0], f"slot_{slot}")
    done = hand.wait(lambda: said(loaded) > loads, 10) and hand.wait(lambda: said(ready) > reveals and hand.windows(), 60)
    hand.say(f"slot {slot} loaded, and the saver shows it" if done else f"slot {slot} did NOT load")
    return bool(done)


def _slot_picture(hand: Hand, name: str) -> Path | None:
    """The picture the product made of the slot that had none, once it is written; a copy is kept."""
    from PIL import Image
    folder = Path(os.environ["APPDATA"])
    made = hand.wait(lambda: rf"Slot {BARE_SLOT}'s picture written" in hand.log_text()
                     and next(iter(folder.glob(f"*/layout_slots/slot_{BARE_SLOT}_*.jpg")), None), 40)
    if made:
        with Image.open(made) as picture:
            picture.convert("RGB").save(hand.pictures / f"{name}.png")
    hand.say("the product's own picture of the slot" if made else "NO picture of the slot was written", name=name)
    return made or None


def _picture_of_the_mode(hand: Hand) -> None:
    if _load_slot(hand, BARE_SLOT):
        _slot_picture(hand, "drawn")


def _play_slots(hand: Hand) -> None:
    if not _load_slot(hand, PICTURED_SLOT):
        return
    time.sleep(10)                                      # a slot loaded without a picture gets one after 2.5 s
    again = f"Slot {PICTURED_SLOT}'s picture written" in hand.log_text()
    hand.say("a slot's picture from before the start was NOT found" if again else "a slot's picture from before the start was found")
    made = _slot_picture(hand, "slot") if _load_slot(hand, BARE_SLOT) else None
    if not made:
        return
    time.sleep(3)
    for what, damaged in (("both pictures were read", False), ("control: a damaged picture is reported", True)):
        if damaged:
            made.write_bytes(b"this is no picture" * 40)
        hand.key(hand.windows()[0][0], f"slot_{BARE_SLOT}")
        time.sleep(3)
        reported = bool(PICTURE_UNREADABLE.search(hand.log_text()))
        hand.say(what if reported is damaged else f"{what}: NOT so", said=reported)
        hand.key(hand.windows()[0][0], "exit")          # closes the preview, and nothing else
        time.sleep(1.5)
        if not hand.windows():
            hand.say("the Esc that closes a preview did NOT leave the saver open")
            return


def _play_settings(hand: Hand, scene: str) -> None:
    shown = hand.wait(hand.windows, 60)
    hand.say("Settings window" if shown else "NO Settings window", windows=[w[1:] for w in shown])
    if not shown:
        return
    settings = shown[0][0]
    time.sleep(4)
    if scene == "guided":
        hand.picture(settings, "guided_setup")
    elif scene == "settings":
        for page in SETTINGS_PAGES:
            if hand.press(settings, page):
                time.sleep(3)
                hand.picture(settings, f"settings_{page.lower().replace(' ', '_')}")
    else:
        hand.press(settings, "Visualizers" if scene == "visualizer_studio" else "Themes")
        time.sleep(4)
        hand.picture(settings, f"{scene}_page")
        if hand.press(settings, "OPEN STUDIO"):
            hand.wait(lambda: "shown in full" in hand.log_text(), 40)
            time.sleep(4)
            for index, window in enumerate(w for w in hand.windows() if w[0] != settings):
                names = hand.names(window[0])
                hand.say("Studio window", title=window[1], controls=len(names), some=names[:12])
                hand.picture(window[0], f"{scene}_{index}")
                hand.close(window[0])
            time.sleep(4)
    for _round in range(6):                             # Guided Setup asks first ("Skip The Rest?"): its question too
        for window in hand.windows():
            hand.close(window[0])
        time.sleep(2)
        if not hand.windows():
            break


def hand_main(plan: dict) -> int:
    """On the private desktop: start the product, do the scene, wait for its end, and say what was left."""
    from tools.private_desktop import USER_DESKTOP, active_desktop_name
    _user32().SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    sandbox, job = Path(plan["sandbox"]), Job()
    extracted = [path / "logs" for path in (sandbox / "home/AppData/Local/SRPSS/onefile").glob("*")]
    hand = Hand(job, [sandbox / "logs", *extracted], Path(plan["pictures"]))
    if plan["scene"] != "probe" and not reads_only_its_own_window():
        hand.say("REFUSED: the picture read did not return this process's own window")
        return 3
    began_wall = time.time()
    product = subprocess.Popen(plan["command"], env=plan["environment"], cwd=str(sandbox))
    hand.began = time.monotonic()
    hand.say("started", pid=product.pid, user_desktop=active_desktop_name() == USER_DESKTOP)
    try:
        if plan["scene"] in SAVER_SCENES:
            _play_saver(hand, plan["scene"])
        elif plan["scene"] != "probe":
            _play_settings(hand, plan["scene"])
        try:
            hand.say("ended", exit_code=product.wait(plan["seconds"] + 60))
        except subprocess.TimeoutExpired:
            hand.say("did NOT end by itself", exit_code=None)
        ended = hand.wait(lambda: not left_behind(job.names()), 10)
        hand.say("nothing left running" if ended else "LEFT RUNNING", processes=sorted(job.names().values()))
    finally:
        (sandbox / "hand.json").write_text(json.dumps({"events": hand.events, "began": began_wall}), encoding="utf-8")
    return 0                                            # the job closes with this process and ends anything left


# ------------------------------------------------------------------------------------------------------ the report

def first_draw_seconds(perf_log: str) -> int | None:
    """Whole seconds from the Visualizer's first second on screen to its first second with a draw; None: it never drew."""
    from datetime import datetime
    began = None
    for stamp, rate in re.findall(r"^(\S+ \S+) .*?\[PERF_HUD\].*? viz_mode=(?!none)\S+ viz_draw_fps=(\S+)", perf_log, re.M):
        now = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")
        began = began or now
        if float(rate) > 0:
            return int((now - began).total_seconds())
    return None


def read_logs(folders: list[Path], since: float) -> dict:
    """What the product said of itself: the facts above, its warnings and errors, native faults."""
    facts: dict[str, list[str]] = {name: [] for name in FACTS}
    warnings, faults, noise, first_draw = [], [], [], None
    for path in sorted(p for folder in folders if folder.is_dir() for p in folder.glob("*.log") if p.stat().st_mtime >= since):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if path.name == "screensaver_perf.log":
            first_draw = first_draw_seconds("\n".join(lines))
        for index, line in enumerate(lines):
            if FAULT.search(line):
                (noise if AUTOMATION_NOISE in line else faults).append(f"{path.name}: {line.strip()}")
            if path.name not in ("screensaver.log", "screensaver_perf.log", "screensaver_studio.log"):
                continue
            for name, pattern in FACTS.items():
                match = re.search(pattern, line)
                if match and match.group(1) not in facts[name]:
                    facts[name].append(match.group(1))
            if boxed := BOXED.match(line):
                body = [text.lstrip("│ ").strip() for text in lines[index + 1:index + 6] if text.startswith("│")]
                warnings.append(f"{boxed.group(1)} " + " / ".join(body[:2]))
    rates = [text.split("viz_draw_fps=") for text in facts["drawing"]]
    facts["drawing"] = [f"{name.strip()} up to {max(int(rate) for other, rate in rates if other == name)} draws/s"
                        for name in dict.fromkeys(name for name, _rate in rates)]
    return {"facts": facts, "warnings": warnings, "faults": faults, "automation_noise": noise,
            "first_draw_s": first_draw}


@contextmanager
def alone_in(sandbox: Path) -> Iterator[None]:
    """Hold ``sandbox`` for one run. A second one empties the folder under the first, and both fail as if the product had
    (24 Dec), so it is refused before it touches anything. The system lets go of the lock when a run ends in any way."""
    import msvcrt
    sandbox.parent.mkdir(parents=True, exist_ok=True)
    with open(sandbox.parent / f"{sandbox.name}.lock", "a+b") as held:
        held.seek(0)
        try:
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise Refusal(f"another run is using {sandbox}: wait for its end, or give this one a --sandbox of its own") from None
        try:
            yield
        finally:
            held.seek(0)
            msvcrt.locking(held.fileno(), msvcrt.LK_UNLCK, 1)


def run_scene(args, exe: Path, kind: str) -> dict:
    sandbox = check_sandbox(args.sandbox or SANDBOX_PARENT / kind)
    with alone_in(sandbox):
        return _run_in(sandbox, args, exe, kind)


def _run_in(sandbox: Path, args, exe: Path, kind: str) -> dict:
    environment = prepare_sandbox(sandbox, kind, args.scene, args.mode, args.display, args.preset)
    payload = payload_folder(exe, kind, sandbox)
    if payload is None and args.scene != "probe":
        raise Refusal("this build is not unpacked yet: run --scene probe first")
    for log in (sandbox / "home/AppData/Local/SRPSS/onefile").glob("*/logs"):
        shutil.rmtree(log)                              # the Diagnostic writes its logs there and appends
    shutil.rmtree(sandbox / "ProgramData" / "SRPSS" / "logs", ignore_errors=True)
    if payload is not None:
        install_shared_tree(payload, sandbox)
    check_ready_to_start(sandbox)
    from tools.private_desktop import PrivateDesktop
    from tools.visualizer_live_check import displays_off_reason
    reason = displays_off_reason()
    if reason:
        raise Refusal(reason)
    pictures = evidence_media.redirect_output(args, "out", OWNER)    # after the last refusal: a refused run leaves nothing
    pictures.mkdir(parents=True, exist_ok=True)
    plan = {"scene": args.scene, "sandbox": str(sandbox), "pictures": str(pictures.resolve()), "seconds": args.seconds,
            "command": product_command(exe, args.scene, sandbox, args.seconds, args.display, args.backend), "environment": environment}
    plan_path = sandbox / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    (sandbox / "hand.json").unlink(missing_ok=True)
    since, violations = time.time() - 1, []
    with PrivateDesktop() as desktop, open(sandbox / "hand.txt", "w", encoding="utf-8") as output:
        hand = desktop.start([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--hand", str(plan_path)],
                             cwd=str(sandbox), stdout=output)
        until = time.monotonic() + args.seconds + 240
        while hand.poll() is None:
            violations += desktop.violation()
            if violations or time.monotonic() > until:
                hand.kill()                             # the job ends the product with it
                violations = violations or ["time limit"]
                break
            time.sleep(0.5)
    plan_path.unlink()                                  # it holds this process's whole environment
    folders = [sandbox / "logs", *(p / "logs" for p in (sandbox / "home/AppData/Local/SRPSS/onefile").glob("*"))]
    result = {"product": kind, "scene": args.scene, "mode": args.mode, "preset": args.preset, "violations": violations, **read_logs(folders, since)}
    said = sandbox / "hand.json"
    result["events"] = json.loads(said.read_text(encoding="utf-8"))["events"] if said.is_file() else []
    helper = sandbox / "ProgramData" / "SRPSS" / "logs" / "scr_helper.log"
    text = helper.read_text(encoding="utf-8", errors="replace") if helper.is_file() else ""
    result["helper"] = [line for line in text.splitlines() if line.strip()][-3:]
    result["helper_task_started"] = bool(HELPER_STARTED.search(text))
    probe = sandbox / "logs" / "native_core_probe.json"
    if args.scene == "probe" and probe.is_file():
        report = json.loads(probe.read_text(encoding="utf-8"))
        result["native_core"] = {"checks": report.get("checks"), **{key: report.get("runtime_info", {}).get(key)
                                                                   for key in ("abi", "qt_runtime", "module_path")}}
        payload = payload_folder(exe, kind, sandbox)
        result["contents"] = contents(payload, exe) if payload else {"missing": ["the unpacked product"]}
    run = f"{args.scene}_{args.mode}" + (f"_preset_{args.preset}" if args.preset else "")
    (pictures / f"{kind}_{run}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    for name in ("drawn", "slot"):                          # a set of runs shares the folder
        if (pictures / f"{name}.png").is_file():
            (pictures / f"{name}.png").replace(pictures / f"{kind}_{run}.png")
    keep_logs(folders, pictures / f"logs_{run}")
    return result


def keep_logs(folders: list[Path], kept: Path) -> None:
    """The product's own logs beside the report, sound run or not: the next run cleans them out of the sandbox."""
    for index, folder in enumerate(folders):                # the sandbox's, then the unpacked product's own: same names
        for log in (log for log in folder.glob("*.log") if log.stat().st_size):
            target = kept / "unpacked" / log.name if index else kept / log.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(log, target)


def frozen_modes() -> list[str]:
    return sorted(path.stem for path in (ROOT / "tests/fixtures/visualizer_frozen_settings").glob("*.json"))


def run_all(args) -> int:
    """Every scene, then every frozen mode, each as its own process of this file; one line per run. The slots' and the
    modes' runs leave by Esc when they are done; their seconds are only the most they may take."""
    runs = [("probe", args.mode, 0), ("saver", args.mode, 45), ("slots", args.mode, 240), ("settings", args.mode, 0), ("guided", args.mode, 0),
            ("visualizer_studio", args.mode, 0), ("theme_studio", args.mode, 0)]
    failed, together = 0, evidence_media.redirect_output(args, "out", OWNER)        # one folder for the whole set
    for scene, mode, seconds in [*runs, *(("mode", mode, 240) for mode in frozen_modes())]:
        command = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), str(args.folder), "--scene", scene, "--mode", mode,
                   "--seconds", str(seconds), "--display", str(args.display), "--backend", args.backend]
        command += ["--out", str(together), *(["--sandbox", str(args.sandbox)] if args.sandbox else [])]
        ended = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
        failed += ended.returncode != 0
        print(f"{'ok  ' if ended.returncode == 0 else 'FAIL'} {scene} {mode}", flush=True)
        if ended.returncode not in (0, 1):
            print(ended.stdout[-600:], ended.stderr[-600:], flush=True)
    return 1 if failed else 0


def one_that_is_on(display: int) -> int:
    """``display``, or Display 0 while that one is off (operator, 28 Dec): on the private desktop nobody sees either."""
    return display if display < ctypes.windll.user32.GetSystemMetrics(80) else 0        # SM_CMONITORS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, nargs="?", help="a build's release folder")
    parser.add_argument("--scene", choices=(*SCENES, "all"), default="saver", help="all: every scene, and every frozen mode")
    parser.add_argument("--backend", choices=("", "vulkan", "opengl"), default="", help="the product's own --graphics-backend")
    parser.add_argument("--mode", default="bubble", help="the frozen set's Visualizer mode (default: bubble)")
    parser.add_argument("--preset", type=int, help="one of the mode's presets, from 1 (default: its frozen settings)")
    parser.add_argument("--seconds", type=float, default=35.0, help="the saver's own --exit-after")
    parser.add_argument("--display", type=int, default=1, help="never 0; while this one is off, 0 stands in, unseen")
    parser.add_argument("--sandbox", type=Path, help=f"a folder inside {SANDBOX_PARENT}")
    parser.add_argument("--out", type=artifact_paths.evidence_arg,
                        help="where pictures, reports and logs go, inside the evidence layout (default: "
                             "evidence/build/built_product_run/<date>_<product>_<scene>_<time>)")
    parser.add_argument("--hand", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.hand:
        return hand_main(json.loads(args.hand.read_text(encoding="utf-8")))
    try:
        if args.folder is None:
            raise Refusal("name a release folder")
        if args.display == 0:
            raise Refusal("display 0 is the operator's")
        exe, kind = find_product(args.folder.resolve())          # it starts from the sandbox, not from here
        args.out = artifact_paths.output_dir(args.out, "build", OWNER, artifact_paths.run_label(kind, args.scene), create=False)
        if args.scene == "all":
            return run_all(args)
        args.display = one_that_is_on(args.display)         # after ``all``: its runs are asked for the same one
        result = run_scene(args, exe, kind)
    except Refusal as refusal:
        print(f"REFUSED: {refusal}")
        return 5
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))
    ended = any(e["what"] == "ended" and e["exit_code"] == 0 for e in result["events"])
    clean = any(e["what"] == "nothing left running" for e in result["events"])
    broken = (result["violations"] or result["faults"] or result["helper_task_started"]
              or any(said.startswith("CRITICAL") for said in result["warnings"])
              or result.get("contents", {}).get("missing") or result.get("contents", {}).get("unwanted"))
    if args.scene in SAVER_SCENES:
        broken = broken or not any(fact.startswith(f"viz_mode={args.mode} ") and " up to 0 " not in fact
                                   for fact in result["facts"]["drawing"])
    said = " ".join(event["what"] for event in result["events"])
    broken = broken or re.search(r"\bNOT\b|\bNO\b|not found|DISCARDED|REFUSED|LEFT", said)
    return 0 if ended and clean and not broken else 1


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
