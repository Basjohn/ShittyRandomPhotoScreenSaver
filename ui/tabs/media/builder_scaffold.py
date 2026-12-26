"""Shared scaffold helpers for visualizer mode UI builders."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from ui.tabs import shared_styles
from ui.widgets.continuous_border import BucketToggle
from ui.widgets.bucket_tree import BUCKET_CHILD_INDENT, BucketTreeBody

if TYPE_CHECKING:
    from ui.tabs.visualizer_settings_context import VisualizerSettingsContextMixin


@dataclass
class ModeBody:
    container: QWidget
    layout: QVBoxLayout
    preset_slider: object


def bind_setting_signal(
    tab: "VisualizerSettingsContextMixin",
    signal: Any,
    *,
    updater: Callable[..., None] | None = None,
    auto_switch: bool = False,
) -> None:
    """Wire a control signal into the shared visualizer save flow."""
    if updater is not None:
        signal.connect(updater)
    if auto_switch:
        signal.connect(lambda *_args: tab._force_visualizer_preset_to_custom())
    signal.connect(tab._save_settings)


def bind_color_button(
    tab: "VisualizerSettingsContextMixin",
    button: Any,
    attr_name: str,
    *,
    auto_switch: bool = False,
    initial_color: Any = None,
) -> None:
    """Bind a color swatch button to a tab attribute and save flow."""
    if initial_color is not None:
        button.set_color(initial_color)

    def _on_color(color: Any) -> None:
        setattr(tab, attr_name, color)
        if auto_switch:
            tab._force_visualizer_preset_to_custom()
        tab._save_settings()

    button.color_changed.connect(_on_color)


def build_collapsible_bucket(
    tab: "VisualizerSettingsContextMixin",
    target_layout: QVBoxLayout,
    *,
    mode_key: str,
    bucket_key: str,
    title: str,
    helper_text: str,
) -> QVBoxLayout:
    """One persisted Visualizer bucket under the shared accordion contract; the layout of its body is returned.

    Its rows stand in ``target_layout``'s own widget, never in one that is only as high as they are: Qt cuts what a widget
    draws at its parent's edge, and a closed bucket then lost the shadow below it."""

    rows = QVBoxLayout()
    rows.setSpacing(8)
    target_layout.addLayout(rows)
    expanded = bool(tab.get_visualizer_bucket_state(mode_key, bucket_key))

    toggle_row = QHBoxLayout()
    toggle_row.setSpacing(8)
    rows.addLayout(toggle_row)

    toggle = BucketToggle()
    toggle.setText(title)
    toggle.setCheckable(True)
    toggle.setChecked(expanded)
    toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
    toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    toggle.setAutoRaise(True)
    toggle_row.addWidget(toggle)
    helper = QLabel(helper_text)              # beside its button: below it, it read as the next bucket's
    helper.setProperty("class", "adv-helper")
    shared_styles.apply_shared_label_style(helper, "ADV_HELPER_LABEL_STYLE")
    helper.setWordWrap(True)
    toggle_row.addWidget(helper, 1)
    toggle_row.addStretch()

    body = BucketTreeBody()
    toggle._srpss_bucket_body = body
    body_layout = QVBoxLayout(body)
    body_layout.setContentsMargins(BUCKET_CHILD_INDENT, 0, 0, 8)
    body_layout.setSpacing(shared_styles.BUCKET_ROW_SPACING)
    rows.addWidget(body)

    def _apply_visual_state(checked: bool) -> None:
        toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        body.setVisible(checked)
        helper.setVisible(not checked)

    shared_styles.bind_bucket_accordion(
        toggle,
        scope_owner=tab,
        apply_visual_state=_apply_visual_state,
        scope_key=("visualizer", mode_key),
    )

    def _apply_state(checked: bool) -> None:
        if checked:
            shared_styles.close_bucket_accordion_peers(toggle)
            shared_styles.close_unrelated_settings_buckets(toggle)
        _apply_visual_state(checked)
        setter = getattr(tab, "set_visualizer_bucket_state", None)
        if callable(setter):
            setter(mode_key, bucket_key, checked)

    toggle.toggled.connect(_apply_state)
    _apply_visual_state(expanded)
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
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    setattr(tab, settings_container_attr, container)

    preset_slider = VisualizerPresetSlider(mode_key)
    preset_slider.preset_changed.connect(lambda idx: tab._on_visualizer_preset_changed(mode_key, idx))
    setattr(tab, preset_slider_attr, preset_slider)
    layout.addWidget(preset_slider)

    # The mode's 3D quality card (its Quality and the features its descriptor admits): the one card the 3D Quality
    # page draws too, a second view of the same keys. The section already names the mode, so the card shows no title.
    from ui.tabs.scene3d_quality_card import mode_card
    quality = mode_card(tab._settings, mode_key, show_title=False)
    if quality is not None:
        quality.setObjectName(f"{mode_key}_quality_controls")
        layout.addWidget(quality)
        setattr(tab, f"_{mode_key}_quality_controls", quality)

    parent_layout.addWidget(container)
    return ModeBody(container=container, layout=layout, preset_slider=preset_slider)
