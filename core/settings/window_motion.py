"""Window Motion: the keys of Settings' and the Studio's motion and their repair (Spec.md, "Window Motion").

The canonical literal in ``core/settings/default_settings.py`` (``ui.window_motion``) is the only default; a stored
value of the wrong type, or an edge outside :data:`SLIDE_EDGES`, reads as that default. Read at each open, swap and
close edge (no live apply). The motion itself belongs to its owners (``Current_Plan.md`` step 7, rungs 3-5).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

FADE_KEY = "ui.window_motion.fade"
SLIDE_KEY = "ui.window_motion.slide"
SLIDE_FROM_KEY = "ui.window_motion.slide_from"
WINDOW_MOTION_KEYS = (FADE_KEY, SLIDE_KEY, SLIDE_FROM_KEY)

#: (stored value, label) in the order the combo offers them.
SLIDE_EDGES: tuple[tuple[str, str], ...] = (("left", "Left"), ("right", "Right"), ("top", "Top"), ("bottom", "Bottom"))
_EDGE_VALUES = frozenset(value for value, _label in SLIDE_EDGES)


@dataclass(frozen=True)
class WindowMotion:
    fade: bool
    slide: bool
    slide_from: str


def _default(key: str, application: str | None):
    from core.settings.default_contract import require_canonical_default
    return require_canonical_default(key, application)


def _flag(value: Any, key: str, application: str | None) -> bool:
    return value if isinstance(value, bool) else bool(_default(key, application))


def resolve_slide_from(value: Any, application: str | None = None) -> str:
    edge = value.strip().lower() if isinstance(value, str) else ""
    return edge if edge in _EDGE_VALUES else str(_default(SLIDE_FROM_KEY, application))


def read_window_motion(settings) -> WindowMotion:
    """The three choices as stored, repaired to the canonical default where unusable."""
    application = None
    name = getattr(settings, "get_application_name", None)
    if callable(name):
        application = name()
    return WindowMotion(
        fade=_flag(settings.get(FADE_KEY), FADE_KEY, application),
        slide=_flag(settings.get(SLIDE_KEY), SLIDE_KEY, application),
        slide_from=resolve_slide_from(settings.get(SLIDE_FROM_KEY), application),
    )


__all__ = ["FADE_KEY", "SLIDE_EDGES", "SLIDE_FROM_KEY", "SLIDE_KEY", "WINDOW_MOTION_KEYS", "WindowMotion",
           "read_window_motion", "resolve_slide_from"]
