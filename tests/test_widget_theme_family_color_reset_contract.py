"""Static guardrails for shared Widget Theme style authority and explicit colour reset."""
from __future__ import annotations

from core.settings.defaults_snapshot_builder import build_defaults_snapshot, build_sst_defaults_document  # canonical defaults, in memory

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_media_show_header_returns_to_normal_appearance_bucket() -> None:
    source = _text("ui/tabs/widgets_tab_media.py")
    assert '"Header Appearance"' not in source
    assert '"header_appearance"' not in source
    assert 'tab.media_show_header_frame = QCheckBox("Show Header Pill (Logo + Title)")' in source
    assert 'shown_lines = add_check_columns(appearance_layout)' in source
    assert 'shown_lines.addWidget(tab.media_show_header_frame)' in source
    assert 'header_layout.insertWidget' not in source


def test_header_family_swatch_controls_are_retired() -> None:
    for relative in (
        "ui/tabs/widgets_tab_media.py",
        "ui/tabs/widgets_tab_gmail.py",
        "ui/tabs/widgets_tab_reddit.py",
        "ui/tabs/widgets_tab_steam.py",
    ):
        source = _text(relative)
        assert '_header_fill_color_btn = ColorSwatchButton' not in source, relative
        assert '_header_text_color_btn = ColorSwatchButton' not in source, relative
        assert '_header_border_color_btn = ColorSwatchButton' not in source, relative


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
        "ui/tabs/widgets_tab_media.py": _text("ui/tabs/widgets_tab_media.py"),
        "ui/tabs/widgets_tab_reddit.py": _text("ui/tabs/widgets_tab_reddit.py"),
        "ui/tabs/widgets_tab_gmail.py": _text("ui/tabs/widgets_tab_gmail.py"),
        "ui/tabs/widgets_tab_steam.py": _text("ui/tabs/widgets_tab_steam.py"),
    }
    for relative, source in audited.items():
        for name in retired_button_names:
            assert name not in source, (relative, name)

    media = audited["ui/tabs/widgets_tab_media.py"]
    assert "header_toggle" not in media
    assert "header_body" not in media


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


