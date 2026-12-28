"""Shared scaffold helpers for visualizer mode UI builders."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.tabs import shared_styles
from ui.tabs.page_frame import CAST_ROOM

if TYPE_CHECKING:
    from ui.tabs.visualizer_settings_context import VisualizerSettingsContextMixin


@dataclass
class ModeBody:
    container: QWidget
    layout: QVBoxLayout
    preset_slider: object


def build_collapsible_bucket(
    tab: "VisualizerSettingsContextMixin",
    target_layout: QVBoxLayout,
    *,
    mode_key: str,
    bucket_key: str,
    title: str,
    helper_text: str,
) -> QVBoxLayout:
    """One persisted Visualizer bucket under the shared accordion contract; the layout of its body is returned."""
    _toggle, _body, body_layout = shared_styles.build_bucket_toggle(
        target_layout, title, bool(tab.get_visualizer_bucket_state(mode_key, bucket_key)),
        lambda checked: tab.set_visualizer_bucket_state(mode_key, bucket_key, checked),
        accordion_owner=tab, accordion_scope=("visualizer", mode_key), words=helper_text)
    return body_layout


def build_mode_body(
    tab: "VisualizerSettingsContextMixin",
    parent_layout: QVBoxLayout,
    *,
    mode_key: str,
    settings_container_attr: str,
    preset_slider_attr: str,
) -> ModeBody:
    """Build a mode's Settings body: its preset row and, where the mode has one, its 3D quality card.

    Nothing else is built here: every mode is edited in its Studio, and the body's values live in the mode's
    section-lazy value cache (``ui/tabs/media/spec_mode_builder.py``), never in hidden QWidgets.
    """
    from ui.tabs.media.preset_slider import VisualizerPresetSlider

    body_object_name = f"visualizer_mode_body_{mode_key}"
    # A failed lazy-body construction must never leave a visible orphan behind.
    # Normal construction is cached by VisualizerModeBodyHost, so finding an
    # existing direct child with this marker means a previous factory attempt
    # failed before it could be committed. Remove that stale presentation body
    # before trying again; authored settings/presets live outside the QWidget.
    stale_bodies = []
    for index in range(parent_layout.count()):
        item = parent_layout.itemAt(index)
        candidate = item.widget() if item is not None else None
        if candidate is not None and candidate.objectName() == body_object_name:
            stale_bodies.append(candidate)
    for stale in stale_bodies:
        parent_layout.removeWidget(stale)
        stale.hide()
        stale.deleteLater()

    container = QWidget()
    container.setObjectName(body_object_name)
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, CAST_ROOM, CAST_ROOM)
    layout.setSpacing(12)
    setattr(tab, settings_container_attr, container)

    preset_slider = VisualizerPresetSlider(mode_key)
    preset_slider.preset_changed.connect(lambda idx: tab._on_visualizer_preset_changed(mode_key, idx))
    setattr(tab, preset_slider_attr, preset_slider)
    layout.addWidget(preset_slider)

    # The mode's 3D quality card (its Quality and the features its descriptor admits): the one card the 3D Quality
    # page draws too, a second view of the same keys. The section already names the mode, so the card says what it is about.
    from ui.tabs.scene3d_quality_card import mode_card
    quality = mode_card(tab._settings, mode_key, title="3D Quality")
    if quality is not None:
        quality.setObjectName(f"{mode_key}_quality_controls")
        layout.addWidget(quality)
        setattr(tab, f"_{mode_key}_quality_controls", quality)

    parent_layout.addWidget(container)
    return ModeBody(container=container, layout=layout, preset_slider=preset_slider)
