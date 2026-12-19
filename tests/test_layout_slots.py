from __future__ import annotations

from copy import deepcopy

from core.settings.layout_slots import (
    apply_layout_slot,
    capture_layout_slot,
    get_layout_slot_payload,
    normalize_layout_slot_id,
    save_layout_slot,
)


def test_capture_layout_slot_includes_layout_state_and_excludes_sources():
    widgets = {
        "clock": {
            "enabled": True,
            "position": "Top Right",
            "monitor": "ALL",
            "font_size": 64,
            "timezone": "Europe/Paris",
        },
        "reddit": {
            "enabled": True,
            "position": "Bottom Left",
            "monitor": "2",
            "limit": 12,
            "font_size": 18,
            "subreddit": "CityPorn",
            "provider": "rss",
        },
        "gmail": {
            "enabled": False,
            "position": "Top Center",
            "limit": 5,
            "sender_subject_ratio": 42,
            "account_slot": "2",
            "filter_label": "Alerts",
        },
        "spotify_visualizer": {
            "enabled": True,
            "position": "Custom",
            "monitor": "1",
            "mode": "bubble",
            "bubble_big_count": 11,
        },
        "custom_layout": {"version": 2, "displays": {"screen:a": {"clock": {"digital": {"rect": {"x": 0.1}}}}}},
        "custom_layout_restore": {"widgets": {"clock": {"position": "Top Right", "monitor": "ALL"}}},
        "layout_slots": {"version": 1, "slots": {"1": {"bad": "recursive"}}},
    }

    payload = capture_layout_slot(widgets)

    assert payload["custom_layout"] == widgets["custom_layout"]
    assert payload["custom_layout_restore"] == widgets["custom_layout_restore"]
    assert payload["widgets"]["clock"] == {
        "enabled": True,
        "position": "Top Right",
        "monitor": "ALL",
        "font_size": 64,
    }
    assert payload["widgets"]["reddit"] == {
        "enabled": True,
        "position": "Bottom Left",
        "monitor": "2",
        "limit": 12,
        "font_size": 18,
    }
    assert payload["widgets"]["gmail"] == {
        "enabled": False,
        "position": "Top Center",
        "limit": 5,
        "sender_subject_ratio": 42,
    }
    assert payload["widgets"]["spotify_visualizer"] == {
        "enabled": True,
        "position": "Custom",
        "monitor": "1",
        "mode": "bubble",
    }
    assert "layout_slots" not in payload["widgets"]



def test_clock_layout_slot_v2_captures_face_state_separately_from_variant_geometry():
    widgets = {
        "clock": {
            "enabled": True,
            "position": "Custom",
            "display_mode": "digital",
            "display_mode_overrides": {
                "serial:A": "analog",
                "serial:B": "digital",
                "": "analog",
                "serial:bad": "sideways",
            },
        },
        "custom_layout": {
            "version": 2,
            "displays": {
                "serial:A": {
                    "clock": {
                        "digital": {"rect": {"x": 0.10, "y": 0.20, "w": 0.30, "h": 0.10}},
                        "analog": {"rect": {"x": 0.55, "y": 0.25, "w": 0.18, "h": 0.18}},
                    }
                }
            },
        },
    }

    payload = capture_layout_slot(widgets)

    assert payload["version"] == 2
    assert payload["widgets"]["clock"]["display_mode"] == "digital"
    assert payload["widgets"]["clock"]["display_mode_overrides"] == {
        "serial:A": "analog",
        "serial:B": "digital",
    }
    assert payload["custom_layout"] == widgets["custom_layout"]


def test_clock_layout_slot_v2_replays_override_maps_and_clears_saved_empty_state():
    widgets = {
        "clock": {
            "display_mode": "analog",
            "display_mode_overrides": {"serial:A": "digital"},
        },
        "clock2": {
            "display_mode": "digital",
            "display_mode_overrides": {"serial:B": "analog"},
        },
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 2,
                    "widgets": {
                        "clock": {
                            "display_mode": "digital",
                            "display_mode_overrides": {"serial:A": "analog"},
                        },
                        "clock2": {
                            "display_mode": "analog",
                            "display_mode_overrides": {},
                        },
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["clock"]["display_mode"] == "digital"
    assert widgets["clock"]["display_mode_overrides"] == {"serial:A": "analog"}
    assert widgets["clock2"]["display_mode"] == "analog"
    assert widgets["clock2"]["display_mode_overrides"] == {}


def test_clock_layout_slot_v1_clears_newer_overrides_and_uses_saved_baseline():
    widgets = {
        "clock": {
            "display_mode": "analog",
            "display_mode_overrides": {"serial:A": "analog"},
        },
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {"clock": {"display_mode": "digital"}},
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["clock"]["display_mode"] == "digital"
    assert "display_mode_overrides" not in widgets["clock"]

def test_apply_layout_slot_preserves_sources_and_replaces_layout_fields():
    widgets = {
        "clock": {
            "position": "Bottom Right",
            "font_size": 30,
            "timezone": "local",
        },
        "reddit": {
            "position": "Top Left",
            "limit": 3,
            "subreddit": "Games",
            "provider": "public_json",
        },
        "custom_layout": {"version": 2, "displays": {"screen:stale": {"clock": {"digital": {}}}}},
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {
                        "clock": {"position": "Top Right", "font_size": 64},
                        "reddit": {
                            "position": "Bottom Left",
                            "limit": 12,
                            "subreddit": "ShouldNotApply",
                        },
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["clock"]["position"] == "Top Right"
    assert widgets["clock"]["font_size"] == 64
    assert widgets["clock"]["timezone"] == "local"
    assert widgets["reddit"]["position"] == "Bottom Left"
    assert widgets["reddit"]["limit"] == 12
    assert widgets["reddit"]["subreddit"] == "Games"
    assert widgets["reddit"]["provider"] == "public_json"
    assert widgets["custom_layout"] == {"version": 2, "displays": {}}
    assert widgets["custom_layout_restore"] == {"widgets": {}}


def test_layout_slot_replays_ordinary_enabled_state_both_directions():
    widgets = {
        "clock": {"enabled": False, "position": "Top Left"},
        "weather": {"enabled": True, "position": "Top Right"},
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {
                        "clock": {"enabled": True, "position": "Bottom Right"},
                        "weather": {"enabled": False, "position": "Bottom Left"},
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["clock"]["enabled"] is True
    assert widgets["clock"]["position"] == "Bottom Right"
    assert widgets["weather"]["enabled"] is False
    assert widgets["weather"]["position"] == "Bottom Left"


def test_layout_slot_saved_on_cannot_reactivate_deactivated_family():
    widgets = {
        "family_activation": {"clocks": False},
        "clock": {"enabled": False, "position": "Top Left"},
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {
                        "clock": {"enabled": True, "position": "Bottom Right"},
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["family_activation"] == {"clocks": False}
    assert widgets["clock"]["enabled"] is False
    assert widgets["clock"]["position"] == "Bottom Right"


def test_layout_slot_saved_on_cannot_bypass_deactivated_family_dependency():
    widgets = {
        "family_activation": {"media": False, "visualizers": True},
        "spotify_visualizer": {"enabled": False, "position": "Top Left"},
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {
                        "spotify_visualizer": {
                            "enabled": True,
                            "position": "Bottom Right",
                        },
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["family_activation"] == {
        "media": False,
        "visualizers": True,
    }
    assert widgets["spotify_visualizer"]["enabled"] is False
    assert widgets["spotify_visualizer"]["position"] == "Bottom Right"


def test_layout_slot_enabled_replay_preserves_provider_account_and_source_settings():
    widgets = {
        "reddit": {
            "enabled": False,
            "provider": "public_json",
            "subreddit": "Games",
        },
        "gmail": {
            "enabled": True,
            "account_slot": "2",
            "filter_label": "Alerts",
        },
        "layout_slots": {
            "version": 1,
            "slots": {
                "1": {
                    "version": 1,
                    "widgets": {
                        "reddit": {
                            "enabled": True,
                            "provider": "rss",
                            "subreddit": "CityPorn",
                        },
                        "gmail": {
                            "enabled": False,
                            "account_slot": "1",
                            "filter_label": "Inbox",
                        },
                    },
                    "custom_layout": {"version": 2, "displays": {}},
                    "custom_layout_restore": {"widgets": {}},
                }
            },
        },
    }

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    assert widgets["reddit"] == {
        "enabled": True,
        "provider": "public_json",
        "subreddit": "Games",
    }
    assert widgets["gmail"] == {
        "enabled": False,
        "account_slot": "2",
        "filter_label": "Alerts",
    }


def test_slot_zero_round_trips_and_invalid_slots_do_not_mutate():
    widgets = {
        "clock": {"position": "Top Left", "font_size": 24},
        "reddit": {"subreddit": "All", "limit": 5},
    }

    widgets = save_layout_slot(widgets, "0")

    assert widgets is not None
    assert normalize_layout_slot_id("0") == "0"
    assert get_layout_slot_payload(widgets, "0") is not None

    widgets["clock"]["position"] = "Bottom Right"
    widgets["reddit"]["limit"] = 2
    before_invalid = deepcopy(widgets)

    assert apply_layout_slot(widgets, "bad") is None
    assert widgets == before_invalid

    widgets = apply_layout_slot(widgets, "0")

    assert widgets is not None
    assert widgets["clock"]["position"] == "Top Left"
    assert widgets["reddit"]["limit"] == 5


def test_save_layout_slot_never_recursively_captures_slots():
    widgets = {
        "clock": {"position": "Top Left", "font_size": 24},
        "layout_slots": {"version": 1, "slots": {"1": {"old": "payload"}}},
    }

    widgets = save_layout_slot(widgets, "2")

    assert widgets is not None
    payload = get_layout_slot_payload(widgets, "2")

    assert payload is not None
    assert "layout_slots" not in payload["widgets"]


def test_visualizer_layout_slot_round_trips_active_mode_without_copying_mode_tuning():
    widgets = {
        "spotify_visualizer": {
            "enabled": True,
            "position": "Custom",
            "monitor": "2",
            "mode": "sphere",
            "sphere_deformation": 4.25,
            "bubble_big_count": 17,
        },
    }

    widgets = save_layout_slot(widgets, "3")

    assert widgets is not None
    payload = get_layout_slot_payload(widgets, "3")
    assert payload is not None
    assert payload["widgets"]["spotify_visualizer"] == {
        "enabled": True,
        "position": "Custom",
        "monitor": "2",
        "mode": "sphere",
    }

    widgets["spotify_visualizer"].update(
        mode="bubble", sphere_deformation=1.25, bubble_big_count=4
    )
    widgets = apply_layout_slot(widgets, "3")
    assert widgets is not None
    assert widgets["spotify_visualizer"]["mode"] == "sphere"
    # A geometry slot selects the visible mode, but does not become a second
    # authority for per-mode presets/tuning.
    assert widgets["spotify_visualizer"]["sphere_deformation"] == 1.25
    assert widgets["spotify_visualizer"]["bubble_big_count"] == 4


def test_layout_slot_round_trips_custom_child_size_and_placement_without_aliasing():
    """Nested child_geometry stays inside the existing CUSTOM layout carrier."""

    child_geometry = {
        "artwork": {
            "width_scale": 1.35,
            "height_scale": 0.82,
            "x_offset": 0.17,
            "y_offset": -0.08,
        },
        "game_name": {
            "width_scale": 0.76,
            "height_scale": 1.28,
            "x_offset": -0.11,
            "y_offset": 0.14,
        },
    }
    widgets = {
        "abandonment_issues": {"enabled": True, "position": "Custom"},
        "custom_layout": {
            "version": 2,
            "displays": {
                "serial:A": {
                    "abandonment_issues": {
                        "default": {
                            "rect": {"x": 0.1, "y": 0.2, "w": 0.4, "h": 0.5},
                            "size_payload": {"child_geometry": deepcopy(child_geometry)},
                        }
                    }
                }
            },
        },
        "custom_layout_restore": {"widgets": {}},
    }

    widgets = save_layout_slot(widgets, "1")

    assert widgets is not None

    # Mutate both the live carrier and the original fixture after capture. The
    # saved slot must be a deep snapshot rather than a nested alias.
    live_geometry = widgets["custom_layout"]["displays"]["serial:A"][
        "abandonment_issues"
    ]["default"]["size_payload"]["child_geometry"]
    live_geometry["artwork"]["x_offset"] = 0.91
    child_geometry["game_name"]["width_scale"] = 2.0

    widgets = apply_layout_slot(widgets, "1")

    assert widgets is not None
    restored = widgets["custom_layout"]["displays"]["serial:A"][
        "abandonment_issues"
    ]["default"]["size_payload"]["child_geometry"]
    assert restored == {
        "artwork": {
            "width_scale": 1.35,
            "height_scale": 0.82,
            "x_offset": 0.17,
            "y_offset": -0.08,
        },
        "game_name": {
            "width_scale": 0.76,
            "height_scale": 1.28,
            "x_offset": -0.11,
            "y_offset": 0.14,
        },
    }

    restored["artwork"]["y_offset"] = 0.77
    saved = get_layout_slot_payload(widgets, "1")
    assert saved is not None
    assert saved["custom_layout"]["displays"]["serial:A"][
        "abandonment_issues"
    ]["default"]["size_payload"]["child_geometry"]["artwork"]["y_offset"] == -0.08


def test_widget_absent_from_the_slot_loads_disabled():
    """Operator repro 2026-09-26: GAMING NEWS on, load a slot saved before it existed."""
    from core.settings.default_contract import require_canonical_default

    widgets = deepcopy(require_canonical_default("widgets"))
    del widgets["feeds_news_gaming"]  # the card did not exist when slot 1 was saved
    widgets["weather"]["enabled"] = True
    widgets = save_layout_slot(widgets, "1")
    assert widgets is not None

    widgets["feeds_news_gaming"] = deepcopy(require_canonical_default("widgets.feeds_news_gaming"))
    widgets["feeds_news_gaming"]["enabled"] = True
    widgets["family_activation"]["feeds"] = True
    widgets = apply_layout_slot(widgets, "1")
    assert widgets is not None
    assert widgets["feeds_news_gaming"]["enabled"] is False
    assert widgets["weather"]["enabled"] is True  # captured widgets keep their saved state
    assert widgets["family_activation"]["feeds"] is True  # families are not slot state
