"""The audio core for the music player: its two modules, behind the player's gate (``core.smp.is_smp_enabled``).
``_srpss_audio_core`` is what everything else of the player loads. ``_srpss_audio_listener`` is the test player's own
(``tools/smp_player.py``): the same core, and in it alone a press on Play opens a device. How a module is found, refused and
loaded is ``core/audio/core_module.py``'s.
"""
from __future__ import annotations

from pathlib import Path

from core.audio import core_module
from core.audio.core_module import AudioCore, AudioCoreUnavailable
from core.smp import SMP_FLAG, is_smp_enabled

MODULE_NAME = "_srpss_audio_core"
LISTENER_NAME = "_srpss_audio_listener"
#: Where an accepted build of each is placed.
FOLDERS = {MODULE_NAME: f"{core_module.RELEASE}/audio_module", LISTENER_NAME: f"{core_module.RELEASE}/audio_listener"}


def load(folder: Path | None = None, name: str = MODULE_NAME) -> AudioCore:
    """The checked audio core from ``folder`` (default: where an accepted build is placed). ``name``: which of the two."""
    if not is_smp_enabled():
        raise AudioCoreUnavailable(f"the music player is in development and closed in this process ({SMP_FLAG})")
    return core_module.load(name, core_module.ROOT / FOLDERS[name] if folder is None else folder)
