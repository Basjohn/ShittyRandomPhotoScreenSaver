from __future__ import annotations

from core.settings.defaults_snapshot_builder import build_defaults_snapshot

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_overlay_widget_has_one_scene_local_bidirectional_accessory_lane() -> None:
    qml = _text("rendering/quick/qml/OverlayWidget.qml")
    assert "property real accessoryExtent: 0.0" in qml
    assert 'property string accessorySide: "right"' in qml
    assert "property alias accessoryContent: accessoryLayer.data" in qml
    assert "authoredRoot.width - Math.max(0.0, accessoryExtent)" in qml
    assert 'objectName: "overlayAccessoryLayer"' in qml
    assert "authoredCardX" in qml
    assert "cardShadowVisualX" in qml


def test_media_volume_is_external_to_card_and_card_reclaims_old_width() -> None:
    qml = _text("rendering/quick/qml/MediaPresentation.qml")
    assert "readonly property real canonicalPreferredCardWidth" in qml
    assert "readonly property real volumeAccessoryExtent:" in qml
    assert "readonly property bool appVolumeOnLeft:" in qml
    assert 'accessorySide: appVolumeOnLeft ? "left" : "right"' in qml
    assert "accessoryExtent: volumeAccessoryExtent" in qml
    # The effective authored width adds the canonical accessory reservation;
    # the public lane alias must resolve to that SAME value. Keep the card
    # separate, not silently shortened when volume is enabled.
    assert "readonly property real volumeAccessoryExtent: canonicalVolumeAccessoryExtent" in qml
    assert "canonicalPreferredCardWidth + canonicalVolumeAccessoryExtent" in qml
    assert "preferredContentWidth: effectivePreferredWidth" in qml
    assert "accessoryContent:" in qml
    assert 'objectName: "mediaAppVolumeSlider"' in qml
    assert "anchors.rightMargin: appVolumeSlider.visible ? 48.0 : 0.0" not in qml


def test_media_whole_card_volume_wheel_yields_during_custom_edit() -> None:
    qml = _text("rendering/quick/qml/MediaPresentation.qml")
    assert "property bool volumeWheelEnabled: true" in qml
    assert "WheelHandler {" in qml
    assert "mediaRoot.appVolumeStepRequested" in qml
    assert "enabled: mediaRoot.volumeWheelEnabled" in qml

    controller = _text("rendering/quick/scene_controller.py")
    assert 'media_overlay.item.setProperty("volumeWheelEnabled", False)' in controller
    assert 'media_overlay.item.setProperty("volumeWheelEnabled", True)' in controller


def test_visualizer_volume_wheel_is_event_only_and_custom_gated() -> None:
    qml = _text("rendering/quick/qml/VisualizerPresentation.qml")
    assert "property bool volumeWheelEnabled: true" in qml
    assert "appVolumeStepRequested" in qml
    assert "visualizerPresentationRoot.volumeWheelEnabled" in qml

    controller = _text("rendering/quick/scene_controller.py")
    # The visualizer volume wheel is disabled while a CUSTOM Edit session owns the scene and re-enabled when it clears.
    assert controller.count("self._visualizer_surface.set_wheel_enabled(False)") == 3  # Edit, direct, Fullscreen Edit
    assert "self._visualizer_surface.set_wheel_enabled(True)" in controller

    # A card made while Edit has the wheel is told so at once, and a step that still arrives goes nowhere.
    from tests._visualizer_surface_doubles import RecordingShell, surface_over

    steps: list[int] = []
    surface = surface_over(RecordingShell())
    surface.admit_input(double_click=None, middle_click=None, volume_wheel=lambda step: steps.append(step) or True)
    surface.set_wheel_enabled(False)
    assert surface.shell.values["volumeWheelEnabled"] is False
    assert surface._on_volume_step(1) is False and steps == []
    surface.set_wheel_enabled(True)
    assert surface._on_volume_step(1) is True and steps == [1]


def test_media_settings_expose_collapsed_appearance_seek_and_volume_buckets() -> None:
    from core.settings.section_spec import Folded
    from core.settings.widget_settings import MEDIA

    # Bucket identity is the contract; that each one's state is kept: ``test_widget_specs.py``. Human-facing captions are
    # editable copy and must not become source-string oracles.
    assert {"appearance", "seek_bar", "volume_control"} <= {row.key for row in MEDIA.rows if isinstance(row, Folded)}
    assert {
        "spotify_volume_track_color",
        "spotify_volume_fill_color",
        "spotify_volume_border_color",
        "playback_progress_track_color",
        "playback_progress_fill_color",
        "playback_progress_shadow_color",
        "playback_progress_glow_color",
    } <= {control.key for control in MEDIA.page_controls}


def test_media_new_visual_role_defaults_are_persisted() -> None:
    from core.settings.default_contract import require_canonical_default

    payload = build_defaults_snapshot()
    media = payload["widgets"]["media"]
    for key in (
        "spotify_volume_track_color",
        "spotify_volume_fill_color",
        "spotify_volume_border_color",
        "playback_progress_track_color",
        "playback_progress_fill_color",
        "playback_progress_shadow_color",
    ):
        assert media[key] == require_canonical_default(f"widgets.media.{key}")


def test_steam_family_headers_use_alpha_cropped_logo_asset() -> None:
    from ui.resources.assets import resource_path
    from PySide6.QtCore import QFile
    from rendering.quick.widgets.logos import STEAM_LOGO        # one owner for the cards' headers and the layout slots

    cropped = "branding/logos/Steam_Logo_Cropped.png"
    assert QFile.exists(resource_path(cropped)) and STEAM_LOGO.endswith(cropped)
    for relative in (
        "rendering/quick/widgets/achievement_pulse.py",
        "rendering/quick/widgets/abandonment_issues.py",
    ):
        source = _text(relative)
        assert "return STEAM_LOGO" in source
        assert ' / "Steam_Logo.png"' not in source
