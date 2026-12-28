"""Static guardrails for shared Widget Theme style authority and explicit colour reset."""
from __future__ import annotations

from core.settings.defaults_snapshot_builder import build_defaults_snapshot

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_media_show_header_returns_to_normal_appearance_bucket() -> None:
    from core.settings.widget_settings import MEDIA, Checks, Folded

    folds = {row.key: row for row in MEDIA.rows if isinstance(row, Folded)}
    assert "header_appearance" not in folds
    ticks = [toggle.key for row in folds["appearance"].rows if isinstance(row, Checks) for toggle in row.toggles]
    assert "show_header_frame" in ticks


def test_retired_header_swatches_have_no_phantom_runtime_expectations() -> None:
    # Persistence colour *values* intentionally survive the compatibility horizon;
    # GUI button/control names do not. A stale descriptor/finalize/load reference
    # previously crashed Settings after the header controls were rehosted.
    retired_button_names = (
        "media_header_fill_color_btn",
        "media_header_text_color_btn",
        "media_header_border_color_btn",
        "reddit_header_fill_color_btn",
        "reddit_header_text_color_btn",
        "reddit_header_border_color_btn",
        "gmail_header_fill_color_btn",
        "gmail_header_text_color_btn",
        "gmail_header_border_color_btn",
        "achievement_pulse_header_fill_color_btn",
        "achievement_pulse_header_text_color_btn",
        "achievement_pulse_header_border_color_btn",
        "abandonment_issues_header_fill_color_btn",
        "abandonment_issues_header_text_color_btn",
        "abandonment_issues_header_border_color_btn",
    )
    audited = {
        "rendering/widget_descriptors.py": _text("rendering/widget_descriptors.py"),
        "core/settings/widget_settings.py": _text("core/settings/widget_settings.py"),
        "ui/tabs/widgets_tab_reddit.py": _text("ui/tabs/widgets_tab_reddit.py"),
        "ui/tabs/widgets_tab_gmail.py": _text("ui/tabs/widgets_tab_gmail.py"),
        "ui/tabs/widgets_tab_steam.py": _text("ui/tabs/widgets_tab_steam.py"),
    }
    for relative, source in audited.items():
        for name in retired_button_names:
            assert name not in source, (relative, name)


def test_reset_scope_covers_every_ordinary_theme_family_but_not_visualizer() -> None:
    from ui.tabs.style_overrides import _COLOUR_SECTIONS, _is_theme_colour

    required = {"clock", "clock2", "clock3", "weather", "reddit", "reddit2", "gmail", "media",
                "achievement_pulse", "abandonment_issues", "friend_pulse", "steam_progress", "system_stats",
                "system_audio_osd", "feeds_custom_1", "feeds_news_world"}
    assert required <= set(_COLOUR_SECTIONS)
    assert "spotify_visualizer" not in _COLOUR_SECTIONS
    assert _is_theme_colour("bg_opacity") and _is_theme_colour("border_opacity")
    assert not _is_theme_colour("font_size") and not _is_theme_colour("opacity")

    defaults = build_defaults_snapshot()["widgets"]
    # All current ordinary-family colour keys are representable by the reset rule.
    for section in _COLOUR_SECTIONS:
        for key in defaults.get(section, {}):
            if key == "color" or key.endswith("_color"):
                assert _is_theme_colour(key)


