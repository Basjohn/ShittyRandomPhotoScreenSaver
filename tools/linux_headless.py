"""Shared Linux headless launch environment for SRPSS development harnesses.

Linux only, development only. One owner for how a harness runs the unmodified
``main.py`` on Xvfb with Mesa software OpenGL:

* **Profile isolation.** Only the child process gets XDG base directories under
  the harness work directory, so ``core.platform_paths`` resolves settings,
  data, curated trees and diagnostic logs there. The launch command carries
  ``log_dir_arg(logs)`` (``--log-dir=<path>``, a product CLI argument) so the main log
  directory sits beside them. Nothing outside the work directory is touched.
* **OpenGL 4.6 Core floor.** Production refuses anything below 4.6 Core
  (``rendering/quick/bootstrap.py``). Mesa's llvmpipe implements the features
  SRPSS uses but advertises 4.5, so the child alone gets Mesa's version
  override. Real Linux GPU drivers (NVIDIA, radeonsi, iris) expose 4.6 natively;
  this override is a test-environment knob, never product configuration.
* **Software, always.** The child is pinned to llvmpipe and lavapipe
  (``MESA_SOFTWARE_RENDERING``) even where the shell selects a GPU route.

Evidence from this path covers lifecycle, correctness and rendered pixels.
It is never performance, frame pacing or Windows evidence.

Prerequisites (Ubuntu/Debian): see ``scripts/linux/setup.sh --headless``.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

PROFILE_SCRIPT = r"""
import sys
from PySide6.QtWidgets import QApplication
app = QApplication(["seed", "-platform", "xcb"])
from core.settings import SettingsManager
settings = SettingsManager(application=sys.argv[4])
settings.set("sources.folders", [sys.argv[1]])
settings.set("timing.interval", int(sys.argv[2]))
# The Dashboard default selects physical display 2. Xvfb starts only display 1;
# give this isolated test profile an explicit, present display so the
# actual production renderer can be exercised instead of admitting zero windows.
settings.set("display.show_on_monitors", "ALL")
for widget in sys.argv[3].split(",") if sys.argv[3] else ():
    settings.set(f"widgets.{widget}.enabled", False)
if len(sys.argv) > 5 and sys.argv[5] == "native-smoke":
    settings.set("transitions.type", "Crossfade")
    settings.set("transitions.random_always", False)
    settings.set("transitions.activation.Crossfade", True)
    settings.set("transitions.duration_ms", 800)
    settings.set("widgets.spotify_visualizer.enabled", True)
    settings.set("widgets.spotify_visualizer.mode", "spectrum")
    settings.set("widgets.spotify_visualizer.monitor", "1")
    settings.set("widgets.spotify_visualizer.position", "Bottom Center")
    settings.set("widgets.media.monitor", "1")  # Visualizer shares Media's display owner.
"""

# Lets Mesa llvmpipe create the production OpenGL 4.6 Core context (see module docstring).
MESA_GL46_OVERRIDE = {"MESA_GL_VERSION_OVERRIDE": "4.6", "MESA_GLSL_VERSION_OVERRIDE": "460"}

#: The headless route stays software whatever the shell exports: the Debian WSL2 profile selects the d3d12 GPU
#: route (``GALLIUM_DRIVER=d3d12``) and dozen outranks lavapipe for Vulkan (Linux_Guide.md section 10).
MESA_SOFTWARE_RENDERING = {
    "GALLIUM_DRIVER": "llvmpipe",
    "VK_DRIVER_FILES": "/usr/share/vulkan/icd.d/lvp_icd.json",
}

#: The host desktop's compositor socket. Inherited (WSLg exports ``WAYLAND_DISPLAY=wayland-0``), Qt selects its
#: Wayland platform over the private Xvfb ``DISPLAY`` and every child window opens on the visible desktop. A Wayland
#: session type alone does the same: Qt then picks Wayland and libwayland connects to the default ``wayland-0``.
HOST_DESKTOP_VARIABLES = ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE")
#: The X display a desktop session (WSLg's included) owns; a private Xvfb display is any other.
HOST_DESKTOP_X_DISPLAYS = (":0", ":0.0")
#: Qt platforms that never reach a screen.
SCREENLESS_PLATFORMS = ("offscreen", "minimal")


def visible_desktop_reason(env) -> str | None:
    """Why a Qt process with environment ``env`` would open its windows on the visible desktop, or None when they
    stay on a private display (or no screen at all). ``tests/conftest.py`` refuses a Linux test run on a reason."""
    platform = (env.get("QT_QPA_PLATFORM") or "").split(":", 1)[0].strip().lower()
    if platform in SCREENLESS_PLATFORMS:
        return None
    if platform.startswith("wayland"):
        return f"QT_QPA_PLATFORM={env['QT_QPA_PLATFORM']} selects the desktop's Wayland compositor"
    for name in HOST_DESKTOP_VARIABLES:
        value = env.get(name)
        if value and (name != "XDG_SESSION_TYPE" or value.strip().lower() == "wayland"):
            return f"{name}={value} lets Qt select the desktop's Wayland compositor"
    display = (env.get("DISPLAY") or "").strip()
    if not display:
        return "no DISPLAY: there is no private X display for the windows"
    if display in HOST_DESKTOP_X_DISPLAYS:
        return f"DISPLAY={display} is the desktop's own X display, not a private one"
    return None

# Network/credential widgets have no meaning in an isolated headless profile.
DEFAULT_DISABLED_WIDGETS = ("gmail", "reddit", "reddit2", "weather", "media", "system_audio_osd")


def require_linux() -> None:
    if not sys.platform.startswith("linux"):
        raise SystemExit("Linux/Xvfb only")


def log_dir_arg(logs: Path) -> str:
    """Return the product CLI argument that redirects the main log directory to *logs*."""

    return f"--log-dir={logs}"


def child_env(display: str, profile: Path, logs: Path) -> dict[str, str]:
    """Return the isolated environment for one headless SRPSS child process.

    *logs* is accepted so every caller names its log root in one place; the child learns it
    from ``log_dir_arg(logs)`` on its command line, never from the environment.
    """

    env = {
        **os.environ,
        "DISPLAY": display,
        "XDG_CONFIG_HOME": str(profile / "config"),
        "XDG_DATA_HOME": str(profile / "data"),
        "XDG_STATE_HOME": str(profile / "state"),
        **MESA_GL46_OVERRIDE,
        **MESA_SOFTWARE_RENDERING,
    }
    # Windows-shaped variables must not leak in from a parent shell, nor the host desktop's display, nor the
    # older Vulkan driver-list variable (VK_DRIVER_FILES above names lavapipe).
    for name in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "QT_QPA_PLATFORM", "VK_ICD_FILENAMES",
                 *HOST_DESKTOP_VARIABLES):
        env.pop(name, None)
    return env


def start_xvfb(display: str, geometry: str = "1920x1080x24", *extra: str) -> subprocess.Popen:
    xvfb = subprocess.Popen(
        ["Xvfb", display, "-noreset", "-screen", "0", geometry, "+extension", "GLX", "+extension", "RANDR", *extra],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.0)
    if xvfb.poll() is not None:
        raise SystemExit(f"Xvfb failed to start on {display} (is it installed / is the display free?)")
    return xvfb


# Real repository artwork with authored detail and edges (transitions judged on these, not swatches).
REPO_IMAGES = (
    "ui/assets/onboarding/source/transition_source.png",
    "ui/assets/onboarding/source/transition_destination.png",
    "ui/assets/onboarding/source/SRPSSWitch.png",
    "Docs/Reference/Extruded_Bubble/Targets/Originals/Preset1Goal.png",
    "Docs/Reference/Extruded_Bubble/Targets/Originals/Preset5Goal.png",
    "Docs/Reference/Images/Waveform_Ribbon_Material_Baseline_20261103.png",
)


def copy_repo_images(folder: Path) -> None:
    """Fill *folder* with the real repository artwork listed in ``REPO_IMAGES``."""

    import shutil

    folder.mkdir(parents=True, exist_ok=True)
    for relative in REPO_IMAGES:
        source = REPO / relative
        if source.is_file():
            shutil.copy2(source, folder / source.name)


def generate_images(folder: Path, count: int) -> None:
    import numpy as np
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)
    if len(list(folder.iterdir())) >= count:
        return
    rng = np.random.default_rng(1)
    sizes = [(3840, 2160), (2560, 1440), (5000, 3000), (1920, 1080), (2880, 1620), (4000, 4000)]
    for index in range(count):
        width, height = sizes[index % len(sizes)]
        x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
        y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
        red = (np.sin(x * (3 + index) * 6.28) + 1) * 0.5 * np.ones_like(y)
        green = (np.cos(y * (2 + index % 5) * 6.28) + 1) * 0.5 * np.ones_like(x)
        pixels = np.stack([red, green, x * y], axis=-1)
        pixels = (pixels * 200 + rng.integers(0, 55, (height, width, 3))).clip(0, 255).astype(np.uint8)
        image = Image.fromarray(pixels)
        if index % 3 == 0:
            image.save(folder / f"img_{index:03d}.png")
        else:
            image.save(folder / f"img_{index:03d}.jpg", quality=88)


def seed_profile(env: dict[str, str], images: Path, interval: int,
                 disabled_widgets: tuple[str, ...] = DEFAULT_DISABLED_WIDGETS,
                 application: str = "Screensaver", *, native_smoke: bool = False) -> None:
    """Write the isolated profile's folder source, interval and disabled widgets.

    Runs on the harness's own (already started) display: saving Settings records
    per-widget monitor bindings to the current screens' identities, so seeding on
    another platform (e.g. ``offscreen``) would bind every widget to a screen the
    run never has and suppress them all.
    """

    subprocess.run(
        [sys.executable, "-c", PROFILE_SCRIPT, str(images), str(interval), ",".join(disabled_widgets), application,
         "native-smoke" if native_smoke else "ordinary"],
        cwd=REPO,
        env=env,
        capture_output=True,
        check=True,
    )


def grab_screen(display: str, target: Path) -> None:
    from PIL import ImageGrab

    ImageGrab.grab(xdisplay=display).save(target)
