"""The gate of the music player in development (ShittyMusicPlayer, SMP).

Everything of the player lives in the package ``smp`` and is loaded only where this predicate says so. The gate is a
launch decision: no setting, no environment variable, and no Screensaver or Dashboard build can open it or even
contains the player (``tools/frozen_build_audit.py`` refuses a build that does). The player's own entry point
(``main_player.py``) asks it before anything else (``Docs/Future_Work/ShittyMusicPlayer/Reentry.md``, 0A.2).
"""
from __future__ import annotations

import sys
from importlib import import_module

from core.build_profile import is_compiled_runtime

SMP_FLAG = "--smp"


def is_smp_enabled() -> bool:
    """Whether this process may load the player: a run from source started with ``--smp``."""
    return SMP_FLAG in sys.argv[1:] and not is_compiled_runtime()


def player_sound(ring: str):
    """The player's own sound for the Visualizers (``utils.audio_capture.SoundSource``), from the name of its ring. The
    products reach the player through this door only, by a name that no build follows (``--nofollow-import-to=smp`` in
    ``tools/build_layout.ps1``)."""
    if not is_smp_enabled():
        raise RuntimeError(f"the player's sound can only be heard in a run from source with {SMP_FLAG}")
    return import_module("smp.audio.visualizer_sound").player_sound(ring)
