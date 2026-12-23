from __future__ import annotations

from core.settings.defaults_snapshot_builder import build_defaults_snapshot, build_sst_defaults_document  # canonical defaults, in memory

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
    # The visualizer volume wheel is disabled while a CUSTOM Edit session owns the
    # scene and re-enabled when it clears. The enable path now assigns through a
    # local ``root`` alias of ``self._visualizer_root`` and, at root creation,
    # gates directly on the custom-layout session, which is the precise
    # "custom_gated" contract this test guards.
    assert 'self._visualizer_root.setProperty("volumeWheelEnabled", False)' in controller
    assert 'root.setProperty("volumeWheelEnabled", self._custom_layout_session is None)' in controller
    assert 'root.setProperty("volumeWheelEnabled", True)' in controller


def test_media_settings_expose_collapsed_appearance_seek_and_volume_buckets() -> None:
    source = _text("ui/tabs/widgets_tab_media.py")
    # Bucket identity/state is the behavior contract. Human-facing captions are
    # editable copy and must not become source-string oracles.
    for state_key in ("appearance", "seek_bar", "volume_control"):
        assert f'get_widget_bucket_state("media", "{state_key}")' in source
        assert f'set_widget_bucket_state("media", "{state_key}", checked)' in source
    for attr in (
        "media_volume_track_color_btn",
        "media_volume_fill_color_btn",
        "media_volume_border_color_btn",
        "media_playback_progress_track_color_btn",
        "media_playback_progress_fill_color_btn",
        "media_playback_progress_shadow_color_btn",
        "media_playback_progress_glow_color_btn",
    ):
        assert attr in source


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
