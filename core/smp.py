"""The gate of the music player in development (ShittyMusicPlayer, SMP).

Everything of the player lives in the package ``smp`` and is loaded only where this predicate says so. The gate is a
launch decision: no setting, no environment variable, and no Screensaver or Dashboard build can open it or even
contains the player (``tools/frozen_build_audit.py`` refuses a build that does). The SMP product's own entry point joins
the predicate when it exists (``Docs/Future_Work/ShittyMusicPlayer/Reentry.md``, 0A.2).
"""
from __future__ import annotations

import sys

from core.build_profile import is_compiled_runtime

SMP_FLAG = "--smp"


def is_smp_enabled() -> bool:
    """Whether this process may load the player: a run from source started with ``--smp``."""
    return SMP_FLAG in sys.argv[1:] and not is_compiled_runtime()
