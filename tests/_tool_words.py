"""How far the words of a switched-off button stand from a live one's in the two helper tools that wear the Settings
theme. Their own tests call this with their own windows."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QPalette

from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import composite_over, contrast_ratio

#: A little under the least that live and switched-off button words stand apart in Settings itself.
APART = 2.5


def words_apart(window, live, off, fill_role: str) -> None:
    from tools.shipped_themes import shipped_themes

    before = get_active_settings_theme()
    try:
        for entry in shipped_themes(Path(__file__).resolve().parents[1] / "themes", builtin=True):
            set_active_settings_theme(entry.theme, force_refresh=True)
            window._apply_style()
            inks = []
            for button in (live, off):
                button.ensurePolished()
                group = QPalette.ColorGroup.Active if button.isEnabled() else QPalette.ColorGroup.Disabled
                ink = button.palette().color(group, QPalette.ColorRole.ButtonText)
                inks.append(Rgba(ink.red(), ink.green(), ink.blue(), ink.alpha()))
            fill = Rgba(*entry.theme.color(fill_role).as_tuple()[:3])          # the tools' fills are solid
            one, two = (composite_over(ink, fill) for ink in inks)
            assert contrast_ratio(one, two) >= APART, entry.name
    finally:
        set_active_settings_theme(before)
