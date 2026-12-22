"""General widget section for WidgetsTab (internal section id: defaults)."""
from __future__ import annotations

import weakref
from pathlib import Path
from typing import TYPE_CHECKING, Mapping

from PySide6.QtCore import QPointF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.settings.shadow_direction import (
    DEFAULT_SHADOW_DIRECTION,
    ShadowDirection,
    resolve_shadow_direction,
)

from core.cache_maintenance import (
    CacheClearResult,
    CacheFamilyDescriptor,
    clear_cache_families,
    get_cache_family_descriptors,
)
from core.logging.logger import get_logger
from core.threading.manager import ThreadManager
from ui.settings_outside_effects import OUTSIDE_EFFECT_NOTE, with_outside_effect_note
from ui.styled_popup import StyledPopup
from ui.tabs import shared_styles
from ui.widgets.outlined_button import OutlinedButton
from ui.tabs.shared_styles import (
    add_aligned_row,
    build_bucket_toggle,
    finalize_bucket_body as _finalize_bucket_body,
    style_group_box,
)
from ui.settings_theme_runtime import get_active_settings_theme

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab

logger = get_logger(__name__)


def _cache_data_root(tab: WidgetsTab) -> Path:
    """Cache families live in the data root, not the per-profile settings folder.

    Under Dashboard the settings folder is ``SRPSS_Dashboard`` while every cache is in the
    shared ``SRPSS`` root; an isolated manager supplies its own root.
    """
    from core.settings.storage_paths import resolve_app_data_dir

    get_root = getattr(getattr(tab, "_settings", None), "get_storage_root", None)
    return resolve_app_data_dir(get_root() if callable(get_root) else None)


def _get_cache_thread_manager(tab: WidgetsTab) -> ThreadManager:
    """The app-shared manager: the runtime's, or Settings' own in a CONFIG session."""
    return ThreadManager.require_app_shared()


def _selected_cache_ids(tab: WidgetsTab) -> tuple[str, ...]:
    checks = getattr(tab, "cache_family_checks", {})
    return tuple(
        family_id
        for family_id, checkbox in checks.items()
        if checkbox is not None and checkbox.isChecked()
    )


def _set_cache_status(tab: WidgetsTab, message: str, *, state: str = "info") -> None:
    label = getattr(tab, "cache_clear_status_label", None)
    if label is None:
        return
    color = {
        "success": "#7fe0a3",
        "warning": "#ffbd70",
        "error": "#ff8585",
    }.get(state, "rgba(255, 255, 255, 175)")
    shared_styles.bind_shared_styles(
        label,
        "INFO_LABEL_STYLE",
        base_style="",
        trailing_style=f" color: {color};",
    )
    label.setText(message)


def _update_cache_clear_button_state(tab: WidgetsTab) -> None:
    button = getattr(tab, "clear_selected_caches_btn", None)
    if button is None:
        return
    running = bool(getattr(tab, "_general_cache_clear_running", False))
    button.setEnabled(bool(_selected_cache_ids(tab)) and not running)


def _format_byte_count(value: int) -> str:
    size = max(0.0, float(value))
    for suffix in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or suffix == "GB":
            return f"{size:.0f} {suffix}" if suffix == "B" else f"{size:.1f} {suffix}"
        size /= 1024.0
    return "0 B"


CLEAR_SELECTED_CACHES_TIP = with_outside_effect_note("Delete the disk files of the cache families ticked here.")


def clear_selected_caches_message(selected_labels) -> str:
    """The Clear Selected Caches confirmation (the shared outside-effect sentence closes it)."""
    return (
        "Clear these caches: " + ", ".join(selected_labels) + "?\n\n"
        "Cached content may be downloaded or rebuilt again when its widget refreshes.\n"
        "Live widgets can keep displaying already-loaded data or rewrite the cache; "
        "close the screensaver before a durable disk reset.\n\n"
        + OUTSIDE_EFFECT_NOTE
    )


def _on_clear_selected_caches(tab: WidgetsTab) -> None:
    selected_ids = _selected_cache_ids(tab)
    if not selected_ids or bool(getattr(tab, "_general_cache_clear_running", False)):
        _set_cache_status(tab, "Choose one or more cache families first.", state="warning")
        return

    descriptor_map: dict[str, CacheFamilyDescriptor] = getattr(tab, "_cache_family_descriptors", {})
    selected_labels = [descriptor_map[item].label for item in selected_ids if item in descriptor_map]
    confirmed = StyledPopup.question(
        tab,
        "Clear Selected Caches",
        clear_selected_caches_message(selected_labels),
        yes_text="Clear Caches",
        no_text="Cancel",
        default_to_yes=False,
    )
    if not confirmed:
        return

    tab._general_cache_clear_running = True
    tab.clear_selected_caches_btn.setText("Clearing...")
    _update_cache_clear_button_state(tab)
    _set_cache_status(tab, "Clearing selected caches safely...")
    tab_ref = weakref.ref(tab)
    descriptors = tuple(descriptor_map.values())

    def _clear() -> CacheClearResult:
        return clear_cache_families(selected_ids, descriptors=descriptors)

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            target = tab_ref()
            if target is None:
                return
            try:
                target._general_cache_clear_running = False
                target.clear_selected_caches_btn.setText("Clear Selected Caches")
                _update_cache_clear_button_state(target)
                if not task_result.success or not isinstance(task_result.result, CacheClearResult):
                    _set_cache_status(target, "Cache clearing failed safely.", state="error")
                    return
                result = task_result.result
                if result.skipped_files:
                    _set_cache_status(
                        target,
                        f"Cleared {result.removed_files} disk files; {result.skipped_files} could not "
                        "be cleared. Live widgets can retain or recreate cached content.",
                        state="warning",
                    )
                elif result.removed_files:
                    _set_cache_status(
                        target,
                        f"Cleared {result.removed_files} disk files ({_format_byte_count(result.removed_bytes)}). "
                        "Live widgets can retain or recreate cached content.",
                        state="success",
                    )
                else:
                    inspected = tuple(str(item.path) for family in selected_ids
                                      if family in descriptor_map
                                      for item in descriptor_map[family].targets)
                    _set_cache_status(
                        target,
                        "No matching disk-cache files found in: "
                        + ("; ".join(inspected) if inspected else "selected cache targets")
                        + ". Visible widgets may still hold content in memory or rewrite cache files; "
                        "close the screensaver before resetting persisted content.",
                        state="warning",
                    )
            except RuntimeError:
                return

        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        _get_cache_thread_manager(tab).submit_io_task(
            _clear,
            task_id="general_clear_selected_caches",
            callback=_finished,
        )
    except Exception:
        tab._general_cache_clear_running = False
        tab.clear_selected_caches_btn.setText("Clear Selected Caches")
        _update_cache_clear_button_state(tab)
        _set_cache_status(tab, "Could not start cache clearing.", state="error")
        logger.debug("[GENERAL_TAB] Failed to submit cache-clear task", exc_info=True)


# Presentation-only layout for the compact 3x3 direction picker. The eight
# outer cells edit the canonical ``widgets.shadows.direction`` token via the
# single canonical ShadowDirection authority; the center is inert. This is not a
# second direction enum/mapping.
_SHADOW_DIRECTION_GRID: tuple[tuple[ShadowDirection, str] | None, ...] = (
    (ShadowDirection.NW, "↖"), (ShadowDirection.N, "↑"), (ShadowDirection.NE, "↗"),
    (ShadowDirection.W, "←"), None, (ShadowDirection.E, "→"),
    (ShadowDirection.SW, "↙"), (ShadowDirection.S, "↓"), (ShadowDirection.SE, "↘"),
)


class _ShadowDirectionButton(QPushButton):
    """Compass cell that paints a crisp vector arrow at the widget's real resolution."""

    def __init__(self, grid_row: int, grid_col: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid_row = int(grid_row)
        self._grid_col = int(grid_col)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)

        dx = float(self._grid_col - 1)
        dy = float(self._grid_row - 1)
        magnitude = (dx * dx + dy * dy) ** 0.5
        if magnitude <= 0.0:
            return

        vx = dx / magnitude
        vy = dy / magnitude
        cx = (self.width() - 1) * 0.5
        cy = (self.height() - 1) * 0.5

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(*get_active_settings_theme().color("control.button.text").as_tuple()))
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        shaft_start = QPointF(cx - vx * 5.2, cy - vy * 5.2)
        tip = QPointF(cx + vx * 5.8, cy + vy * 5.8)
        painter.drawLine(shaft_start, tip)

        base_x = tip.x() - vx * 4.0
        base_y = tip.y() - vy * 4.0
        px = -vy
        py = vx
        painter.drawLine(tip, QPointF(base_x + px * 2.7, base_y + py * 2.7))
        painter.drawLine(tip, QPointF(base_x - px * 2.7, base_y - py * 2.7))
        painter.end()

def _add_shadow_spin_row(
    tab: "WidgetsTab",
    layout: QVBoxLayout,
    label_text: str,
    attr: str,
    *,
    maximum: int,
    value: int,
    suffix: str,
    tooltip: str,
) -> None:
    """One shadow amount in the shared form row; the shared style pass gives the column its width."""

    row, _label = add_aligned_row(layout, label_text, label_width=150)
    spin = QSpinBox()
    spin.setRange(0, maximum)
    spin.setSuffix(suffix)
    spin.setToolTip(tooltip)
    spin.setValue(max(0, min(maximum, int(value))))
    spin.valueChanged.connect(tab._save_settings)
    setattr(tab, attr, spin)
    row.addWidget(spin)
    row.addStretch()


def _apply_shadow_direction(tab: "WidgetsTab", direction: ShadowDirection) -> None:
    """Reflect the selected direction on the tab state and the picker buttons."""

    tab._selected_shadow_direction = direction
    for cell_direction, button in getattr(tab, "_shadow_direction_buttons", {}).items():
        was_blocked = button.blockSignals(True)
        button.setChecked(cell_direction is direction)
        button.blockSignals(was_blocked)


def _on_shadow_direction_selected(tab: "WidgetsTab", direction: ShadowDirection) -> None:
    _apply_shadow_direction(tab, direction)
    tab._save_settings()


def _build_shadow_direction_picker(
    tab: "WidgetsTab",
    layout: QVBoxLayout,
    current: ShadowDirection,
) -> None:
    """Build the compact styled 3x3 eight-direction shadow picker (center inert)."""

    tab._selected_shadow_direction = current
    tab._shadow_direction_buttons = {}

    label = QLabel("Shadow Direction:")
    shared_styles.apply_shared_label_style(label, "FORM_ROW_LABEL_STYLE")
    label.setMinimumWidth(150)

    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(2)
    for index, cell in enumerate(_SHADOW_DIRECTION_GRID):
        grid_row, grid_col = divmod(index, 3)
        if cell is None:
            center = QLabel("·")
            center.setAlignment(Qt.AlignmentFlag.AlignCenter)
            center.setFixedSize(28, 28)
            center.setEnabled(False)
            grid.addWidget(center, grid_row, grid_col)
            continue
        direction, _glyph = cell
        button = _ShadowDirectionButton(grid_row, grid_col)
        button.setCheckable(True)
        button.setFixedSize(28, 28)
        button.setProperty("shadowDirectionCell", True)
        shared_styles.bind_shared_styles(
            button, "SHADOW_DIRECTION_CELL_STYLE", base_style=""
        )
        button.setToolTip(f"Shadow direction {direction.value}")
        button.setAccessibleName(f"Shadow direction {direction.value}")
        button.setChecked(direction is current)
        button.clicked.connect(
            lambda _checked=False, picked=direction: _on_shadow_direction_selected(tab, picked)
        )
        tab._shadow_direction_buttons[direction] = button
        grid.addWidget(button, grid_row, grid_col)

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    row.addWidget(label)
    row.addLayout(grid)
    row.addStretch()
    layout.addLayout(row)


def build_defaults_ui(tab: WidgetsTab, layout: QVBoxLayout) -> QWidget:
    """Build the user-facing General section and attach controls to the tab instance."""

    group = QGroupBox("General Widget Settings")
    style_group_box(group)
    content_layout = QVBoxLayout(group)
    content_layout.setContentsMargins(18, 16, 18, 16)
    content_layout.setSpacing(12)

    appearance_toggle, appearance_body, appearance_layout = build_bucket_toggle(
        content_layout,
        "Appearance",
        expanded=tab.get_widget_bucket_state("defaults", "appearance"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("defaults", "appearance", checked),
        defer_initial_visibility=True,
    )
    layout_toggle, layout_body, layout_settings_layout = build_bucket_toggle(
        content_layout,
        "Layout",
        expanded=tab.get_widget_bucket_state("defaults", "layout"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("defaults", "layout", checked),
        defer_initial_visibility=True,
    )
    cache_toggle, cache_body, cache_layout = build_bucket_toggle(
        content_layout,
        "Cache Maintenance",
        expanded=tab.get_widget_bucket_state("defaults", "cache"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("defaults", "cache", checked),
        defer_initial_visibility=True,
    )
    tab._general_appearance_toggle = appearance_toggle
    tab._general_layout_toggle = layout_toggle
    tab._general_cache_toggle = cache_toggle

    glyph_row = QHBoxLayout()
    glyph_row.setContentsMargins(0, 8, 0, 8)
    glyph_row.setSpacing(18)
    tab.always_show_glyphs_check = QCheckBox("Show Glyphs")
    tab.always_show_glyphs_check.setToolTip(
        "In Interaction Mode or while Ctrl is held, gently reveal eligible widget action glyphs on hover. "
        "Independent of Widget Glow on Hover; Edit-only actions still require Edit."
    )
    tab.show_3d_control_hints_check = QCheckBox("Show 3D Control Hints")
    tab.show_3d_control_hints_check.setToolTip(
        "Briefly show keyboard and mouse artwork at the top right of bordered 3D visualizers on hover. "
        "Fades away after five seconds; leave and re-enter to show it again. Hidden during Edit and menus."
    )
    for control in (tab.always_show_glyphs_check, tab.show_3d_control_hints_check):
        control.setProperty("circleIndicator", True)
        control.stateChanged.connect(tab._save_settings)
        glyph_row.addWidget(control)
    glyph_row.addStretch()
    appearance_layout.addLayout(glyph_row)

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    tab.widget_shadows_enabled = QCheckBox("Enable Widget Drop Shadows")
    tab.widget_shadows_enabled.setProperty("circleIndicator", True)
    tab.widget_shadows_enabled.setToolTip(
        "Applies a subtle drop shadow to every widget card when enabled."
    )
    tab.widget_shadows_enabled.setChecked(tab._default_bool("shadows", "enabled"))
    tab.widget_shadows_enabled.stateChanged.connect(tab._save_settings)
    row.addWidget(tab.widget_shadows_enabled)
    row.addStretch()
    appearance_layout.addLayout(row)

    _add_shadow_spin_row(
        tab,
        appearance_layout,
        "Shadow Darkness:",
        "widget_shadow_darkness_spin",
        maximum=100,
        value=int(round(tab._default_float("shadows", "frame_opacity") * 100)),
        suffix="%",
        tooltip="Card/frame drop-shadow darkness (opacity).",
    )
    _add_shadow_spin_row(
        tab,
        appearance_layout,
        "Shadow Blur:",
        "widget_shadow_blur_spin",
        maximum=40,
        value=tab._default_int("shadows", "blur_radius"),
        suffix=" px",
        tooltip="Card/frame drop-shadow blur radius.",
    )
    _add_shadow_spin_row(
        tab,
        appearance_layout,
        "Shadow Extra Offset:",
        "widget_shadow_extra_offset_spin",
        maximum=40,
        value=tab._default_int("shadows", "frame_extra_offset"),
        suffix=" px",
        tooltip=(
            "Grow the card/frame shadow farther only in the selected global "
            "direction without pulling shadow coverage away from the opposite edge. "
            "0 keeps the authored footprint."
        ),
    )

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    tab.widget_text_shadows_enabled = QCheckBox("Enable Widget Text Shadows")
    tab.widget_text_shadows_enabled.setProperty("circleIndicator", True)
    tab.widget_text_shadows_enabled.setToolTip(
        "Paints widget text shadows without Qt graphics effects."
    )
    tab.widget_text_shadows_enabled.setChecked(tab._default_bool("shadows", "text_enabled"))
    tab.widget_text_shadows_enabled.stateChanged.connect(tab._save_settings)
    row.addWidget(tab.widget_text_shadows_enabled)
    tab.widget_soft_text_shadows_on_light_themes = QCheckBox("Soft Text Shadows on Light Themes")
    tab.widget_soft_text_shadows_on_light_themes.setProperty("circleIndicator", True)
    tab.widget_soft_text_shadows_on_light_themes.setToolTip(
        "Use soft text and header-logo shadows on light Widget Themes.\n"
        "Disable for the original hard shadow. Requires Text Shadows.\n"
        "Direction, darkness and extra offset still apply."
    )
    tab.widget_soft_text_shadows_on_light_themes.setChecked(tab._default_bool("shadows", "soft_text_on_light_themes"))
    tab.widget_soft_text_shadows_on_light_themes.stateChanged.connect(tab._save_settings)
    row.addWidget(tab.widget_soft_text_shadows_on_light_themes)
    row.addStretch()
    appearance_layout.addLayout(row)

    _add_shadow_spin_row(
        tab,
        appearance_layout,
        "Text Shadow Darkness:",
        "widget_text_shadow_darkness_spin",
        maximum=100,
        value=int(round(tab._default_float("shadows", "text_opacity") * 100)),
        suffix="%",
        tooltip="Text drop-shadow darkness (opacity). There is no text blur.",
    )
    _add_shadow_spin_row(
        tab,
        appearance_layout,
        "Text Shadow Extra Offset:",
        "widget_text_shadow_extra_offset_spin",
        maximum=40,
        value=tab._default_int("shadows", "text_extra_offset"),
        suffix=" px",
        tooltip=(
            "Additional text-shadow glyph displacement in the selected global "
            "direction. 0 keeps the authored distance."
        ),
    )

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    tab.widget_header_shadows_enabled = QCheckBox("Enable Widget Header Drop Shadows")
    tab.widget_header_shadows_enabled.setProperty("circleIndicator", True)
    tab.widget_header_shadows_enabled.setToolTip(
        "Paints header-frame drop shadows without Qt graphics effects."
    )
    tab.widget_header_shadows_enabled.setChecked(tab._default_bool("shadows", "header_enabled"))
    tab.widget_header_shadows_enabled.stateChanged.connect(tab._save_settings)
    row.addWidget(tab.widget_header_shadows_enabled)
    row.addStretch()
    appearance_layout.addLayout(row)

    _build_shadow_direction_picker(
        tab,
        appearance_layout,
        resolve_shadow_direction(tab._default_str("shadows", "direction")),
    )

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    tab.widget_stacking_enabled = QCheckBox("Enable Authored Widget Stacking")
    tab.widget_stacking_enabled.setProperty("circleIndicator", True)
    tab.widget_stacking_enabled.setToolTip(
        "Opt-in only. When enabled, non-Custom authored widgets may be packed to reduce overlap, "
        "but this can shift them away from their exact authored spacing."
    )
    tab.widget_stacking_enabled.setChecked(tab._default_bool("global", "stacking_enabled"))
    tab.widget_stacking_enabled.stateChanged.connect(tab._save_settings)
    tab.widget_stacking_enabled.stateChanged.connect(tab._update_stack_status)
    row.addWidget(tab.widget_stacking_enabled)
    row.addStretch()
    layout_settings_layout.addLayout(row)

    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    tab.widget_child_collision_enabled = QCheckBox("Enable Child Widget Collisions")
    tab.widget_child_collision_enabled.setProperty("circleIndicator", True)
    tab.widget_child_collision_enabled.setToolTip(
        "Global CUSTOM Edit preference. When enabled, editable child elements resist "
        "and cannot settle overlapping one another. Turn it off to allow child elements "
        "to overlap and pass through each other; snapping, alignment guides, parent "
        "containment and fixed obstacles remain active."
    )
    tab.widget_child_collision_enabled.setChecked(
        tab._default_bool("global", "child_collision_enabled")
    )
    tab.widget_child_collision_enabled.stateChanged.connect(tab._save_settings)
    row.addWidget(tab.widget_child_collision_enabled)
    row.addStretch()
    layout_settings_layout.addLayout(row)

    button_row = QHBoxLayout()
    button_row.setContentsMargins(0, 6, 0, 0)
    button_row.setSpacing(12)
    button_row.addStretch()

    tab.reset_widget_positions_btn = OutlinedButton("Reset Widget Positions", role="secondary")
    tab.reset_widget_positions_btn.setToolTip(
        "Restore all widget positions and monitor routes to the application defaults for this profile."
    )
    tab.reset_widget_positions_btn.clicked.connect(tab._on_reset_widget_positions_to_defaults_clicked)
    button_row.addWidget(tab.reset_widget_positions_btn)
    layout_settings_layout.addLayout(button_row)

    cache_intro = QLabel(
        "Choose only the cached content you want removed. Settings, credentials, layouts, and defaults are never included."
    )
    cache_intro.setWordWrap(True)
    shared_styles.apply_shared_label_style(cache_intro, "INFO_LABEL_STYLE")
    cache_layout.addWidget(cache_intro)

    descriptors = get_cache_family_descriptors(app_data_dir=_cache_data_root(tab))
    tab._cache_family_descriptors = {descriptor.family_id: descriptor for descriptor in descriptors}
    tab.cache_family_checks = {}
    cache_grid = QGridLayout()
    cache_grid.setContentsMargins(0, 4, 0, 4)
    cache_grid.setHorizontalSpacing(18)
    cache_grid.setVerticalSpacing(10)
    for index, descriptor in enumerate(descriptors):
        checkbox = QCheckBox(descriptor.label)
        checkbox.setProperty("circleIndicator", True)
        checkbox.setToolTip(descriptor.description + "\nDisk targets: "
                           + "; ".join(str(target.path) for target in descriptor.targets))
        checkbox.toggled.connect(lambda _checked, owner=tab: _update_cache_clear_button_state(owner))
        tab.cache_family_checks[descriptor.family_id] = checkbox
        cache_grid.addWidget(checkbox, index // 2, index % 2)
    cache_layout.addLayout(cache_grid)

    cache_button_row = QHBoxLayout()
    cache_button_row.setContentsMargins(0, 6, 0, 0)
    cache_button_row.setSpacing(12)
    tab.cache_clear_status_label = QLabel("Choose One or More Cache Families.")
    tab.cache_clear_status_label.setWordWrap(True)
    shared_styles.apply_shared_label_style(tab.cache_clear_status_label, "INFO_LABEL_STYLE")
    cache_button_row.addWidget(tab.cache_clear_status_label, 1)
    tab.clear_selected_caches_btn = OutlinedButton("Clear Selected Caches", role="secondary")
    tab.clear_selected_caches_btn.setToolTip(CLEAR_SELECTED_CACHES_TIP)
    tab.clear_selected_caches_btn.clicked.connect(lambda: _on_clear_selected_caches(tab))
    cache_button_row.addWidget(tab.clear_selected_caches_btn)
    cache_layout.addLayout(cache_button_row)
    _update_cache_clear_button_state(tab)

    for toggle, body in (
        (appearance_toggle, appearance_body),
        (layout_toggle, layout_body),
        (cache_toggle, cache_body),
    ):
        _finalize_bucket_body(toggle, body)

    return group


def load_defaults_settings(tab: WidgetsTab, widgets_config: Mapping[str, object]) -> None:
    """Load General-section controls from the widgets config mapping."""

    from core.settings.models import InputSettings
    options = InputSettings.from_settings(tab._settings)
    for control, value in (
        (tab.always_show_glyphs_check, options.always_show_glyphs),
        (tab.show_3d_control_hints_check, options.show_3d_control_hints),
    ):
        with QSignalBlocker(control):
            control.setChecked(value)

    shadows_config = widgets_config.get("shadows", {}) if isinstance(widgets_config, Mapping) else {}
    if isinstance(shadows_config, Mapping):
        tab.widget_shadows_enabled.setChecked(tab._config_bool("shadows", shadows_config, "enabled"))
        tab.widget_text_shadows_enabled.setChecked(tab._config_bool("shadows", shadows_config, "text_enabled"))
        tab.widget_soft_text_shadows_on_light_themes.setChecked(tab._config_bool("shadows", shadows_config, "soft_text_on_light_themes"))
        tab.widget_header_shadows_enabled.setChecked(tab._config_bool("shadows", shadows_config, "header_enabled"))
    else:
        shadows_config = {}
        tab.widget_shadows_enabled.setChecked(tab._default_bool("shadows", "enabled"))
        tab.widget_text_shadows_enabled.setChecked(
            tab._default_bool("shadows", "text_enabled")
        )
        tab.widget_soft_text_shadows_on_light_themes.setChecked(tab._default_bool("shadows", "soft_text_on_light_themes"))
        tab.widget_header_shadows_enabled.setChecked(
            tab._default_bool("shadows", "header_enabled")
        )

    if hasattr(tab, "widget_shadow_darkness_spin"):
        tab.widget_shadow_darkness_spin.setValue(
            int(round(tab._config_float("shadows", shadows_config, "frame_opacity") * 100))
        )
    if hasattr(tab, "widget_shadow_blur_spin"):
        tab.widget_shadow_blur_spin.setValue(
            max(0, min(40, tab._config_int("shadows", shadows_config, "blur_radius")))
        )
    if hasattr(tab, "widget_shadow_extra_offset_spin"):
        tab.widget_shadow_extra_offset_spin.setValue(
            max(0, min(40, tab._config_int("shadows", shadows_config, "frame_extra_offset")))
        )
    if hasattr(tab, "widget_text_shadow_darkness_spin"):
        tab.widget_text_shadow_darkness_spin.setValue(
            int(round(tab._config_float("shadows", shadows_config, "text_opacity") * 100))
        )
    if hasattr(tab, "widget_text_shadow_extra_offset_spin"):
        tab.widget_text_shadow_extra_offset_spin.setValue(
            max(0, min(40, tab._config_int("shadows", shadows_config, "text_extra_offset")))
        )
    if hasattr(tab, "_shadow_direction_buttons"):
        _apply_shadow_direction(
            tab,
            resolve_shadow_direction(
                tab._config_str("shadows", shadows_config, "direction")
            ),
        )

    global_cfg = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    stacking_enabled = tab._config_bool("global", global_cfg, "stacking_enabled")
    child_collision_enabled = tab._config_bool(
        "global", global_cfg, "child_collision_enabled"
    )
    tab.widget_stacking_enabled.setChecked(stacking_enabled)
    if hasattr(tab, "widget_child_collision_enabled"):
        tab.widget_child_collision_enabled.setChecked(child_collision_enabled)


def collect_general_input_settings(tab: WidgetsTab) -> dict[str, bool]:
    """Pure General input edits, consumed by WidgetsTab's existing save/flush."""
    return {
        "input.always_show_glyphs": tab.always_show_glyphs_check.isChecked(),
        "input.show_3d_control_hints": tab.show_3d_control_hints_check.isChecked(),
    }


def save_defaults_settings(tab: WidgetsTab) -> tuple[dict[str, object], dict[str, object]]:
    """Build General-section persistence payloads for shadows/global settings.

    The General page owns only the enable toggles, darkness/blur/extra-offset and
    the global direction. It must never erase other canonical or unknown-future
    ``widgets.shadows`` keys, so it merges its edits onto the existing persisted
    mapping rather than returning a partial one. The retired ``offset`` pair is
    dropped here and never re-persisted.
    """

    existing_widgets = tab._settings.get("widgets")
    existing_shadows = (
        existing_widgets.get("shadows", {}) if isinstance(existing_widgets, Mapping) else {}
    )
    shadows_config: dict[str, object] = (
        dict(existing_shadows) if isinstance(existing_shadows, Mapping) else {}
    )

    shadows_config["enabled"] = tab.widget_shadows_enabled.isChecked()
    shadows_config["text_enabled"] = tab.widget_text_shadows_enabled.isChecked()
    shadows_config["soft_text_on_light_themes"] = tab.widget_soft_text_shadows_on_light_themes.isChecked()
    shadows_config["header_enabled"] = tab.widget_header_shadows_enabled.isChecked()
    if hasattr(tab, "widget_shadow_darkness_spin"):
        shadows_config["frame_opacity"] = round(
            tab.widget_shadow_darkness_spin.value() / 100.0, 2
        )
    if hasattr(tab, "widget_shadow_blur_spin"):
        shadows_config["blur_radius"] = int(tab.widget_shadow_blur_spin.value())
    if hasattr(tab, "widget_shadow_extra_offset_spin"):
        shadows_config["frame_extra_offset"] = int(tab.widget_shadow_extra_offset_spin.value())
    if hasattr(tab, "widget_text_shadow_darkness_spin"):
        shadows_config["text_opacity"] = round(
            tab.widget_text_shadow_darkness_spin.value() / 100.0, 2
        )
    if hasattr(tab, "widget_text_shadow_extra_offset_spin"):
        shadows_config["text_extra_offset"] = int(tab.widget_text_shadow_extra_offset_spin.value())
    selected_direction = getattr(tab, "_selected_shadow_direction", DEFAULT_SHADOW_DIRECTION)
    shadows_config["direction"] = resolve_shadow_direction(selected_direction).value

    # The rest of the section is Style Overrides' (the Themes page): kept as it is stored.
    existing_global = existing_widgets.get("global", {}) if isinstance(existing_widgets, Mapping) else {}
    global_config: dict[str, object] = dict(existing_global) if isinstance(existing_global, Mapping) else {}
    global_config["child_collision_enabled"] = (
        tab.widget_child_collision_enabled.isChecked()
        if hasattr(tab, "widget_child_collision_enabled")
        else tab._default_bool("global", "child_collision_enabled")
    )
    global_config["stacking_enabled"] = tab.widget_stacking_enabled.isChecked()
    return shadows_config, global_config
