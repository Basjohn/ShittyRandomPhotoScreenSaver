"""Loading the audio core, ``_srpss_audio_core``: the only code that imports it.

Whatever keeps it from loading fails here, with one reason (``AudioCoreUnavailable.reason``):

- the player's gate is closed (``core.smp.is_smp_enabled``);
- the module's file is missing, or there are two, or the system cannot load it;
- it speaks another ABI than this package (``EXPECTED_ABI``; ``native/audio/src/abi.h``), needs a newer Python, or is
  not the file that was asked for.

The module has no Qt and, on Windows, carries its own C++ runtime, so nothing of the process it is loaded into has to be
checked. What it may depend on is checked once, when a build is accepted (``tools/audio_module_build.py``).
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping

from core.smp import SMP_FLAG, is_smp_enabled

MODULE_NAME = "_srpss_audio_core"
#: The number Python and the module agree on: every change of what this package calls or reads raises both.
EXPECTED_ABI = 1

_ROOT = Path(__file__).resolve().parents[2]
#: Where an accepted build is placed (``tools/github_remote_build.py``), and the file's ending on this system.
_FOLDER, _SUFFIX = (("release/audio_module", ".pyd") if sys.platform == "win32"
                    else ("release/linux/audio_module", ".so"))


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


def module_file(folder: Path) -> Path:
    """The one module file in ``folder``."""
    found = sorted(path for path in folder.glob(f"{MODULE_NAME}*{_SUFFIX}") if path.is_file())
    if not found:
        raise AudioCoreUnavailable(f"there is no {MODULE_NAME}{_SUFFIX} in {folder}")
    if len(found) > 1:
        raise AudioCoreUnavailable(f"{folder} holds more than one audio core: {', '.join(p.name for p in found)}")
    return found[0]


def refusal(info: Mapping[str, Any], file: Path, expected_abi: int = EXPECTED_ABI) -> str | None:
    """Why this package cannot use a module that reports ``info`` and was loaded from ``file`` (None: it can)."""
    if info.get("module") != MODULE_NAME:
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


def load(folder: str | Path | None = None) -> AudioCore:
    """The checked audio core from ``folder`` (default: where an accepted build is placed)."""
    if not is_smp_enabled():
        raise AudioCoreUnavailable(f"the music player is in development and closed in this process ({SMP_FLAG})")
    file = module_file(Path(folder) if folder is not None else _ROOT / _FOLDER)
    module = sys.modules.get(MODULE_NAME)
    if module is None:
        spec = importlib.util.spec_from_file_location(MODULE_NAME, file)
        if spec is None or spec.loader is None:
            raise AudioCoreUnavailable(f"Python has no loader for {file}")
        try:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except ImportError as exc:
            raise AudioCoreUnavailable(f"{file} cannot be loaded: {exc}") from exc
        sys.modules[MODULE_NAME] = module
    info = module.runtime_info()
    problem = refusal(info, file)
    if problem:
        raise AudioCoreUnavailable(problem)
    return AudioCore(module, info)
