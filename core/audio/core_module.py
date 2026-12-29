"""The audio core's modules: finding one, refusing a wrong one, loading it. This is the only code that imports them. They are
built from the same sources and differ in what may open a device (``native/audio/src/device/road.h``). The one here plays the
app's own short sounds and is the only one a product carries; the player's two are named by ``smp/audio/loader.py``.

Whatever keeps a module from loading fails here, with one reason (``AudioCoreUnavailable.reason``):

- its file is missing, or there are two, or the system cannot load it;
- it speaks another ABI than this checkout (``EXPECTED_ABI``; ``native/audio/src/abi.h``), needs a newer Python, or is
  not the file that was asked for.

No module of these has Qt, and on Windows each carries its own C++ runtime, so nothing of the process it is loaded into has
to be checked. What it may depend on is checked once, when a build is accepted (``tools/audio_module_build.py``).
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping

from core.build_profile import is_compiled_runtime

#: The number Python and the modules agree on: every change of what is called or read raises both.
EXPECTED_ABI = 20
APP_SOUND = "_srpss_app_sound"

ROOT = Path(__file__).resolve().parents[2]
#: Where an accepted build is placed (``tools/github_remote_build.py``), and what a module's file ends with.
RELEASE, SUFFIX = ("release", ".pyd") if sys.platform == "win32" else ("release/linux", ".so")


class AudioCoreUnavailable(RuntimeError):
    """The audio core cannot be used here; ``reason`` says why in one sentence."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class AudioCore:
    """The loaded, checked module and what it reported about itself."""

    module: ModuleType = field(repr=False)
    info: Mapping[str, Any]

    @property
    def version(self) -> str:
        return str(self.info["version"])

    @property
    def abi(self) -> int:
        return int(self.info["abi"])

    @property
    def path(self) -> Path:
        return Path(str(self.info["module_path"]))


def app_sound_folder() -> Path:
    """Where the app's own module lies: in a product beside this package, from source where an accepted build is placed."""
    return Path(__file__).resolve().parent if is_compiled_runtime() else ROOT / RELEASE / "app_sound"


def module_file(folder: Path, name: str) -> Path:
    """The one file of this module in ``folder``."""
    found = sorted(path for path in folder.glob(f"{name}*{SUFFIX}") if path.is_file())
    if not found:
        raise AudioCoreUnavailable(f"there is no {name}{SUFFIX} in {folder}")
    if len(found) > 1:
        raise AudioCoreUnavailable(f"{folder} holds more than one audio core: {', '.join(p.name for p in found)}")
    return found[0]


def refusal(info: Mapping[str, Any], file: Path, name: str, expected_abi: int = EXPECTED_ABI) -> str | None:
    """Why this checkout cannot use a module that reports ``info`` and was loaded from ``file`` (None: it can)."""
    if info.get("module") != name:
        return f"{file} is not the audio core: it calls itself {info.get('module')!r}"
    if info.get("abi") != expected_abi:
        return (f"the audio core speaks ABI {info.get('abi')!r} and this version needs {expected_abi}: build the module "
                "of this commit")
    if int(info.get("py_limited_api") or 0) > sys.hexversion:
        return "the audio core was built for a newer Python than this one"
    try:
        same = Path(str(info.get("module_path"))).samefile(file)
    except OSError:
        same = False
    return None if same else f"the process holds another audio core already: {info.get('module_path')}"


def load(name: str = APP_SOUND, folder: Path | None = None) -> AudioCore:
    """The checked module of this name from ``folder``, by default the app's own."""
    file = module_file(app_sound_folder() if folder is None else folder, name)
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, file)
        if spec is None or spec.loader is None:
            raise AudioCoreUnavailable(f"Python has no loader for {file}")
        try:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except ImportError as exc:
            raise AudioCoreUnavailable(f"{file} cannot be loaded: {exc}") from exc
        sys.modules[name] = module
    info = module.runtime_info()
    problem = refusal(info, file, name)
    if problem:
        raise AudioCoreUnavailable(problem)
    return AudioCore(module, info)
