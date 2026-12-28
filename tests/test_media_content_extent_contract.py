from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_media_direct_axis_floor_does_not_replace_uniform_resize_floor() -> None:
    size = _text("rendering/quick/custom_layout_size.py")
    owner = _text("rendering/quick/custom_layout_owner.py")
    assert "def quick_custom_content_extent_minimum_size(" in size
    assert "float(item.resize_scale)" in size
    assert "def quick_custom_minimum_size" in size
    assert "generic_floor = quick_custom_minimum_size(item)" in size
    assert "max(generic_floor.width()," in size
    assert "max(generic_floor.height()," in size
    assert "max(CUSTOM_LAYOUT_MIN_WIDGET_SIZE," not in size
    generic = size.split("def quick_custom_minimum_size", 1)[1].split(
        "def quick_custom_content_extent_minimum_size", 1
    )[0]
    assert "content_extent_minimum_size" not in generic
    edge = owner.split("def _resize_content_edge", 1)[1].split(
        "def _apply_content_extent_uniform_scale", 1
    )[0]
    assert "quick_custom_content_extent_minimum_size(item)" in edge
    # Corner/wheel scale of a content box (both editors) floors at the generic
    # minimum: it scales the box as a whole and never changes the box itself.
    owner_uniform = owner.split("def _apply_content_extent_uniform_scale", 1)[1].split(
        "def _peer_local_rects", 1
    )[0]
    assert "uniform_scale_geometry(" in owner_uniform
    shared_uniform = size.split("def uniform_scale_geometry", 1)[1].split("def settings_side_edges", 1)[0]
    assert "minimum = quick_custom_minimum_size(item)" in shared_uniform
    assert "quick_custom_content_extent_minimum_size" not in shared_uniform


def test_media_model_consumes_custom_extent_without_mutating_settings() -> None:
    source = _text("rendering/quick/widgets/media.py")
    assert "self._content_extent: tuple[int, int] | None = None" in source
    assert "def set_content_extent(" in source
    assert "resolved_width = max(520, min(4000, resolved_width))" in source
    assert "resolved_height = max(210, min(4000, resolved_height))" in source
    assert "def clear_content_extent" in source
    assert "def contentExtentActive" in source
    assert "def contentExtentWidth" in source
    assert "def contentExtentHeight" in source
    assert "class RetainedMediaPresentation(InteractiveCard[MediaPresentationModel])" in source


def test_media_authored_xy_reflow_survives_child_editor_and_visibility_gates() -> None:
    qml = _text("rendering/quick/qml/MediaPresentation.qml")
    # The pre-editor authored layout used available card width and remaining
    # vertical flow space. X/Y must still respond to parent content extent;
    # CUSTOM child geometry merely projects onto those existing rails.
    assert "mediaRoot.authoredCardWidth - mediaRoot.shellInset" in qml
    assert "canonicalProgressTrackWidth\n            + (authoredCardContentWidth - canonicalCardContentWidth) * progressTrackWidthShare" in qml
    # The line grows with the card through its authored width and a saved factor, and never past its band.
    seek = qml.split("id: progressTrack\n", 1)[1]
    assert ("requestedWidth: mediaRoot.authoredProgressTrackWidth\n"
            "                    * mediaRoot.mediaModel.customSeekWidthScale\n") in seek
    assert "\n                width: Math.max(1.0, Math.min(requestedWidth, progressBand.width))\n" in seek
    assert "width: mediaRoot.authoredCardContentWidth\n" in qml
    # The artwork's width share lives in the one Media artwork rule (plan 1C.3: Now Playing draws it too).
    assert "ArtworkRule.provisionalWidth(\n                    baseArtworkWidth, extraHorizontalRoom," in qml
    rule = _text("rendering/quick/qml/MediaArtworkRule.js")
    assert "var widthShare = 0.35" in rule and "baseWidth + extraWidth * widthShare" in rule
    # The Media card's own spec: its artwork is never wider than tall (Now Playing's spec may differ; one rule).
    assert "provisionalArtworkWidth, referenceHeight, 1.0\n" in qml
    assert "mediaRoot.authoredCardWidth - mediaRoot.canonicalPreferredCardWidth" in qml
    assert "readonly property real normalBottomInColumn: controlsBandSlot.visible" in qml
    assert "readonly property real bottomInColumn: seekWouldIntersectArtwork" in qml
    assert "readonly property real referenceHeight: Math.max(" in qml
    assert "width: visible\n                    ? authoredArtworkWidth" in qml
    assert "height: visible\n                    ? referenceHeight" in qml
    assert "mediaRoot.authoredCardContentWidth - authoredArtworkWidth" in qml
    # The semantic flip has an independent left-side authored rail; neither
    # orientation may derive its provisional seek overlap from final artwork.x.
    assert "mediaRoot.headerFlipped && mediaRoot.artworkOnAuthoredRail" in qml
    assert 'readonly property real unflippedAuthoredX:' in qml
    assert 'mediaRoot.authoredCardContentWidth - authoredArtworkWidth' in qml
    assert 'mediaRoot.headerFlipped && mediaRoot.artworkOnAuthoredRail' in qml
    # The authored reference cannot follow the edited seek target. That was a
    # child move/resize -> artwork reference -> child edit map feedback path.
    assert 'authoredSeekX + mediaRoot.authoredProgressTrackWidth' in qml
    artwork = qml.split('id: artworkFrame', 1)[1].split('id: progressBand', 1)[0]
    assert 'progressTrack.x' not in artwork and 'progressTrack.width' not in artwork
    # Visibility should not become a new persistence or parent-growth owner.
    assert "visible: mediaRoot.mediaModel.progressAvailable" in qml
    assert "visible: mediaRoot.mediaModel.controlsBandAvailable" in qml
    assert '"requirementTarget": null' in qml
    assert "customEditableChildRequirementTarget: null" in qml
    assert "roles[i].allowParentGrowth = false" not in qml


def test_media_custom_settings_lock_matches_child_geometry_authority() -> None:
    from rendering.widget_descriptors import get_widget_custom_resize_lock_descriptors

    locked = next(lock for lock in get_widget_custom_resize_lock_descriptors() if lock.section_id == "media")
    assert {"media_artwork_size", "media_playback_progress_height"} <= set(locked.control_attrs)
