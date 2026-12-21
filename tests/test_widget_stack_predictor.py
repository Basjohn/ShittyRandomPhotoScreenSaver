from __future__ import annotations

from core.settings.defaults import get_default_settings


def _widget_defaults() -> dict:
    return get_default_settings()["widgets"]


def test_clock_stack_predictor_reserves_weekday_and_date_rows():
    from ui.widget_stack_predictor import estimate_clock_size

    base = estimate_clock_size(48, show_tz=True, display_mode="digital")
    shared = estimate_clock_size(
        48,
        show_tz=True,
        display_mode="digital",
        show_day_of_week=True,
        show_date=True,
        calendar_layout="shared_line",
        calendar_font_size=24,
    )
    two_lines = estimate_clock_size(
        48,
        show_tz=True,
        display_mode="digital",
        show_day_of_week=True,
        show_date=True,
        calendar_layout="two_lines",
        calendar_font_size=24,
    )

    assert shared[0] >= base[0]
    assert shared[1] > base[1]
    assert two_lines[1] > shared[1]


def test_widget_stack_predictor_includes_gmail_and_modern_reddit2_limit():
    from ui.widget_stack_predictor import WidgetType, build_widget_estimates

    estimates = build_widget_estimates(
        {
            "weather": {"enabled": True, "position": "Top Left", "font_size": 18},
            "gmail": {"enabled": True, "position": "Middle Left", "font_size": 18, "limit": 25, "width": 600},
            "reddit2": {"enabled": True, "position": "Bottom Left", "limit": 4},
            "reddit": {"font_size": 18},
        },
        defaults=_widget_defaults(),
    )

    gmail = next(est for est in estimates if est.widget_type == WidgetType.GMAIL)
    reddit2 = next(est for est in estimates if est.widget_type == WidgetType.REDDIT2)

    assert gmail.estimated_width == 600
    assert gmail.estimated_height > 0
    assert reddit2.estimated_height > 0


def test_widget_stack_predictor_flags_same_column_conflict_across_top_middle_bottom():
    from ui.widget_stack_predictor import WidgetType, get_position_status_for_widget

    settings = {
        "global": {"stacking_enabled": True},
        "weather": {
            "enabled": True,
            "position": "Top Left",
            "monitor": "ALL",
            "font_size": 18,
        },
        "gmail": {
            "enabled": True,
            "position": "Middle Left",
            "monitor": "ALL",
            "font_size": 18,
            "limit": 25,
            "width": 600,
        },
        "reddit": {
            "enabled": True,
            "position": "Bottom Left",
            "monitor": "ALL",
            "font_size": 18,
            "limit": 25,
        },
    }

    can_stack, message = get_position_status_for_widget(
        settings,
        WidgetType.GMAIL,
        "Middle Left",
        "ALL",
        defaults=_widget_defaults(),
    )

    assert can_stack is False
    assert "Conflicts with" in message


def test_widget_stack_predictor_suppresses_status_when_stacking_disabled():
    from ui.widget_stack_predictor import WidgetType, get_position_status_for_widget

    settings = {
        "global": {"stacking_enabled": False},
        "weather": {
            "enabled": True,
            "position": "Top Left",
            "monitor": "ALL",
            "font_size": 18,
        },
        "gmail": {
            "enabled": True,
            "position": "Middle Left",
            "monitor": "ALL",
            "font_size": 18,
            "limit": 25,
            "width": 600,
        },
    }

    can_stack, message = get_position_status_for_widget(
        settings,
        WidgetType.GMAIL,
        "Middle Left",
        "ALL",
        defaults=_widget_defaults(),
    )

    assert can_stack is True
    assert message == ""


def test_widget_stack_predictor_reserves_spotify_visualizer_footprint_with_media():
    from ui.widget_stack_predictor import WidgetType, build_widget_estimates

    estimates = build_widget_estimates(
        {
            "media": {
                "enabled": True,
                "position": "Bottom Right",
                "monitor": "ALL",
                "font_size": 14,
                "artwork_size": 80,
            },
            "spotify_visualizer": {
                "enabled": True,
                "visualizers_enabled": True,
                "mode": "devcurve",
                "base_height": 80,
            },
        },
        defaults=_widget_defaults(),
    )

    media = next(est for est in estimates if est.widget_type == WidgetType.MEDIA)
    visualizer = next(est for est in estimates if est.widget_type == WidgetType.SPOTIFY_VIS)

    assert visualizer.position == media.position
    assert visualizer.monitor == media.monitor
    assert visualizer.estimated_width == media.estimated_width
    assert visualizer.estimated_height > 0


def test_widget_stack_predictor_treats_media_visualizer_as_fixed_block_for_right_lane_conflicts():
    from ui.widget_stack_predictor import WidgetType, get_position_status_for_widget

    settings = {
        "global": {"stacking_enabled": True},
        "clock": {
            "enabled": True,
            "position": "Top Right",
            "monitor": "ALL",
            "font_size": 48,
            "display_mode": "analogue",
        },
        "gmail": {
            "enabled": True,
            "position": "Bottom Right",
            "monitor": "ALL",
            "font_size": 18,
            "limit": 25,
            "width": 600,
        },
        "media": {
            "enabled": True,
            "position": "Bottom Right",
            "monitor": "ALL",
            "font_size": 14,
            "artwork_size": 80,
        },
        "spotify_visualizer": {
            "enabled": True,
            "visualizers_enabled": True,
            "mode": "devcurve",
            "base_height": 80,
        },
    }

    can_stack, message = get_position_status_for_widget(
        settings,
        WidgetType.GMAIL,
        "Bottom Right",
        "ALL",
        defaults=_widget_defaults(),
    )

    assert can_stack is False
    assert "Media" in message


def test_widget_stack_predictor_includes_presented_feed_cards_only():
    """Feed cards stack at runtime like every ordinary card, so the Settings hint
    counts them; a card that would not present (disabled, no address, no
    publisher, CUSTOM position) is not an obstacle."""
    from ui.widget_stack_predictor import WidgetType, build_widget_estimates, get_position_status_for_widget

    settings = {
        "feeds_custom_1": {"enabled": True, "feed_url": "https://example.test/rss",
                           "position": "Bottom Left", "preferred_width": 600, "preferred_height": 300},
        "feeds_custom_2": {"enabled": True, "feed_url": "", "position": "Bottom Left"},
        "feeds_custom_3": {"enabled": True, "feed_url": "https://example.test/rss", "position": "Custom"},
        "feeds_news_world": {"enabled": True, "position": "Bottom Left"},
        "feeds_news_us": {"enabled": True, "providers": [], "position": "Bottom Left"},
        "feeds_news_tech": {"enabled": False, "position": "Bottom Left"},
    }
    estimates = build_widget_estimates(settings, defaults=_widget_defaults())
    feeds = {est.widget_type: est for est in estimates if est.widget_type.value.startswith("feeds_")}
    assert set(feeds) == {WidgetType.FEEDS_CUSTOM_1, WidgetType.FEEDS_NEWS_WORLD}
    assert (feeds[WidgetType.FEEDS_CUSTOM_1].estimated_width,
            feeds[WidgetType.FEEDS_CUSTOM_1].estimated_height) == (600, 300)

    _can_stack, message = get_position_status_for_widget(
        settings, WidgetType.FEEDS_NEWS_WORLD, "Bottom Left", "1", defaults=_widget_defaults())
    assert "Custom 1" in message


def test_predicting_leaves_the_settings_and_the_defaults_as_they_were():
    """The estimates read both maps without copying them, so nothing on the way may write to either."""
    from copy import deepcopy

    from ui.widget_stack_predictor import WidgetType, get_position_status_for_widget

    defaults = _widget_defaults()
    settings = {
        "global": {"stacking_enabled": True},
        "weather": {"enabled": True, "position": "Top Left", "font_size": 18},
        "gmail": {"enabled": True, "position": "Top Left", "limit": 25, "width": 600},
    }
    before = deepcopy(settings), deepcopy(defaults)
    _, message = get_position_status_for_widget(settings, WidgetType.WEATHER, "Top Left", "ALL", defaults=defaults)
    assert message
    assert (settings, defaults) == before
