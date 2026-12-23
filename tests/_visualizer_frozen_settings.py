"""Frozen, complete Visualizer settings for tests (Current_Plan N2).

Curated presets and canonical defaults are authored content the operator changes at will; a test that needs a
realistic settings model loads one of these frozen copies instead (written by
``tools/freeze_visualizer_settings.py``). Keys added to the model later resolve to their defaults.
"""
from __future__ import annotations

import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "visualizer_frozen_settings"


def frozen_visualizer_settings(mode: str) -> dict:
    frozen = json.loads((FIXTURES / f"{mode}.json").read_text(encoding="utf-8"))
    from core.settings.defaults import get_default_settings

    # A key the model gained after the copy was frozen resolves to its canonical default: the mode's own, and those of
    # any other mode the copy holds (a group applied as one is read whole).
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS

    held = tuple(f"{name}_" for name in {mode, *VISUALIZER_MODE_IDS} if name == mode or any(key.startswith(f"{name}_") for key in frozen))
    defaults = get_default_settings()["widgets"]["spotify_visualizer"]
    later = {key: value for key, value in defaults.items() if key.startswith(held) and key not in frozen}
    # A frozen copy is old input like a stored profile: it is migrated where it is loaded, after the later keys join
    # it, as the normaliser migrated it on every pass before migrations moved to load (Settings_Architecture,
    # proposal 5).
    from core.settings.visualizer_migrations import migrate_visualizer_section

    return migrate_visualizer_section({**later, **frozen})
