"""Settings surface for the experimental retained System Stats card."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.gpu_load import GPU_LOAD_EXPLAINED
from rendering.widget_descriptors import get_widget_position_option_labels
from ui.tabs.shared_styles import (
    STATUS_LABEL_STYLE,
    add_aligned_row,
    add_check_columns,
    add_font_row,
    add_pair_row,
    add_row_note,
    apply_shared_label_style,
    build_bucket_toggle,
    finalize_bucket_body,
    fit_group_layout,
    style_group_box,
)
from ui.widgets import StyledComboBox, StyledFontComboBox
from ui.tabs.widget_card_rows import page_around
from ui.tabs.widget_surface_material_row import add_surface_material_row

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab


def _set_controls_visible(tab: "WidgetsTab") -> None:
    controls = getattr(tab, "_system_stats_controls_container", None)
    enabled = getattr(tab, "system_stats_enabled", None)
    if controls is not None:
        controls.setVisible(bool(enabled and enabled.isChecked()))


def _sync_over_fullscreen(tab: "WidgetsTab") -> None:
    """The rows over the fullscreen Visualizer are this widget's: without it the switch is greyed and says why."""

    enabled = tab.system_stats_enabled.isChecked()
    tab.system_stats_show_over_fullscreen.setEnabled(enabled)
    tab.system_stats_over_fullscreen_reason.setVisible(not enabled)


def build_system_stats_ui(tab: "WidgetsTab", layout: QVBoxLayout) -> QWidget:
    """Build the small, intentionally knob-light System Stats section."""

    group = QGroupBox("System Stats")
    style_group_box(group)
    page = page_around(group)
    root = fit_group_layout(QVBoxLayout(group))

    tab.system_stats_enabled = QCheckBox("Enable System Stats")
    tab.system_stats_enabled.setProperty("circleIndicator", True)
    tab.system_stats_enabled.setChecked(tab._default_bool("system_stats", "enabled"))
    tab.system_stats_enabled.setToolTip(
        "Show CPU, memory, uptime, network throughput and GPU load."
    )
    tab.system_stats_enabled.stateChanged.connect(tab._save_settings)
    tab.system_stats_enabled.stateChanged.connect(tab._update_stack_status)
    root.addWidget(tab.system_stats_enabled)

    # Outside the controls below, which are away while the widget is off: the switch stays, greyed, with its reason.
    tab.system_stats_show_over_fullscreen = QCheckBox("Show Over Fullscreen Visualizer")
    tab.system_stats_show_over_fullscreen.setProperty("circleIndicator", True)
    tab.system_stats_show_over_fullscreen.setChecked(tab._default_bool("system_stats", "show_over_fullscreen"))
    tab.system_stats_show_over_fullscreen.setToolTip(
        "Show the same rows over the Visualizer while it fills the display. Their corner, card and size are under "
        "Visualizers, Fullscreen Mode; Edit moves and sizes them there too."
    )
    tab.system_stats_show_over_fullscreen.stateChanged.connect(tab._save_settings)
    root.addWidget(tab.system_stats_show_over_fullscreen)
    tab.system_stats_over_fullscreen_reason = QLabel("Needs System Stats turned on.")
    apply_shared_label_style(tab.system_stats_over_fullscreen_reason, "INFO_LABEL_STYLE")
    root.addWidget(tab.system_stats_over_fullscreen_reason)

    tab._system_stats_controls_container = QWidget()
    controls = QVBoxLayout(tab._system_stats_controls_container)
    controls.setContentsMargins(0, 0, 0, 8)
    controls.setSpacing(12)

    sampling_toggle, sampling_body, sampling_controls = build_bucket_toggle(
        controls,
        "Sampling",
        expanded=tab.get_widget_bucket_state("system_stats", "sampling"),
        on_toggle=lambda checked: tab.set_widget_bucket_state(
            "system_stats", "sampling", checked
        ),
        defer_initial_visibility=True,
    )
    sampling_row, _sampling_label = add_aligned_row(sampling_controls, "Update Interval:")
    tab.system_stats_sample_interval_seconds = QSpinBox()
    tab.system_stats_sample_interval_seconds.setRange(10, 3600)
    tab.system_stats_sample_interval_seconds.setSuffix(" sec")
    tab.system_stats_sample_interval_seconds.setValue(
        tab._default_int("system_stats", "sample_interval_seconds")
    )
    tab.system_stats_sample_interval_seconds.setToolTip(
        "How often System Stats updates. Minimum 10 seconds."
    )
    tab.system_stats_sample_interval_seconds.valueChanged.connect(tab._save_settings)
    sampling_row.addWidget(tab.system_stats_sample_interval_seconds)
    sampling_row.addStretch()
    finalize_bucket_body(sampling_toggle, sampling_body)

    metrics_toggle, metrics_body, metrics_controls = build_bucket_toggle(
        controls,
        "Metrics",
        expanded=tab.get_widget_bucket_state("system_stats", "metrics"),
        on_toggle=lambda checked: tab.set_widget_bucket_state(
            "system_stats", "metrics", checked
        ),
        defer_initial_visibility=True,
    )
    metrics_intro = QLabel("Choose Which Metrics Appear on the Card.")
    apply_shared_label_style(metrics_intro, "INFO_LABEL_STYLE")
    metrics_controls.addWidget(metrics_intro)
    metrics = add_check_columns(metrics_controls)
    tab.system_stats_show_cpu = QCheckBox("CPU Load")
    tab.system_stats_show_memory = QCheckBox("Memory")
    tab.system_stats_show_uptime = QCheckBox("Uptime")
    tab.system_stats_show_network = QCheckBox("Network Throughput")
    tab.system_stats_show_gpu = QCheckBox("GPU Load")
    tab.system_stats_show_gpu.setToolTip(f"{GPU_LOAD_EXPLAINED}\nShown on NVIDIA cards. On others the row stays away.")
    for checkbox, key in (
        (tab.system_stats_show_cpu, "show_cpu"),
        (tab.system_stats_show_gpu, "show_gpu"),
        (tab.system_stats_show_memory, "show_memory"),
        (tab.system_stats_show_uptime, "show_uptime"),
        (tab.system_stats_show_network, "show_network"),
    ):
        checkbox.setProperty("circleIndicator", True)
        checkbox.setChecked(tab._default_bool("system_stats", key))
        checkbox.stateChanged.connect(tab._save_settings)
        checkbox.stateChanged.connect(tab._update_stack_status)
        metrics.addWidget(checkbox)
    finalize_bucket_body(metrics_toggle, metrics_body)

    layout_toggle, layout_body, layout_controls = build_bucket_toggle(
        controls,
        "Layout",
        expanded=tab.get_widget_bucket_state("system_stats", "layout"),
        on_toggle=lambda checked: tab.set_widget_bucket_state(
            "system_stats", "layout", checked
        ),
        defer_initial_visibility=True,
    )

    position_half, display_half = add_pair_row(layout_controls)
    position_row, _label = add_aligned_row(position_half, "Position:")
    tab.system_stats_position = StyledComboBox()
    tab.system_stats_position.addItems(
        list(get_widget_position_option_labels("system_stats"))
    )
    tab._set_combo_text(
        tab.system_stats_position, tab._default_str("system_stats", "position")
    )
    tab.system_stats_position.currentTextChanged.connect(tab._save_settings)
    tab.system_stats_position.currentTextChanged.connect(tab._update_stack_status)
    position_row.addWidget(tab.system_stats_position)
    position_row.addStretch()

    monitor_row, _label = add_aligned_row(display_half, "Display:")
    tab.system_stats_monitor_combo = StyledComboBox()
    tab.system_stats_monitor_combo.addItems(["ALL", "1", "2", "3"])
    tab._set_combo_text(
        tab.system_stats_monitor_combo,
        str(tab._widget_default("system_stats", "monitor")),
    )
    tab.system_stats_monitor_combo.currentTextChanged.connect(tab._save_settings)
    tab.system_stats_monitor_combo.currentTextChanged.connect(tab._update_stack_status)
    monitor_row.addWidget(tab.system_stats_monitor_combo)
    monitor_row.addStretch()

    tab.system_stats_stack_status = QLabel("")
    tab.system_stats_stack_status.setStyleSheet(STATUS_LABEL_STYLE)
    add_row_note(layout_controls, tab.system_stats_stack_status)

    tab.system_stats_font_size = QSpinBox()
    tab.system_stats_font_size.setRange(10, 72)
    tab.system_stats_font_size.setSuffix(" px")
    tab.system_stats_font_size.setValue(tab._default_int("system_stats", "font_size"))
    tab.system_stats_font_size.valueChanged.connect(tab._save_settings)
    tab.system_stats_font_size.valueChanged.connect(tab._update_stack_status)
    tab.system_stats_font_family = StyledFontComboBox()
    tab.system_stats_font_family.setCurrentFont(
        QFont(tab._default_str("system_stats", "font_family"))
    )
    tab.system_stats_font_family.currentFontChanged.connect(tab._save_settings)
    add_font_row(layout_controls, tab.system_stats_font_family, tab.system_stats_font_size)

    finalize_bucket_body(layout_toggle, layout_body)

    appearance_toggle, appearance_body, appearance_controls = build_bucket_toggle(
        controls,
        "Appearance",
        expanded=tab.get_widget_bucket_state("system_stats", "appearance"),
        on_toggle=lambda checked: tab.set_widget_bucket_state(
            "system_stats", "appearance", checked
        ),
        defer_initial_visibility=True,
    )
    material_row, _label = add_aligned_row(appearance_controls, "Surface Material:")
    add_surface_material_row(tab, material_row, "system_stats")
    finalize_bucket_body(appearance_toggle, appearance_body)

    root.addWidget(tab._system_stats_controls_container)
    tab.system_stats_enabled.stateChanged.connect(lambda: _set_controls_visible(tab))
    tab.system_stats_enabled.stateChanged.connect(lambda: _sync_over_fullscreen(tab))
    _set_controls_visible(tab)
    _sync_over_fullscreen(tab)

    return page


def load_system_stats_settings(tab: "WidgetsTab", widgets: Mapping[str, Any]) -> None:
    values = widgets.get("system_stats", {})
    if not isinstance(values, Mapping):
        values = {}
    tab.system_stats_enabled.setChecked(
        tab._config_bool("system_stats", values, "enabled")
    )
    tab.system_stats_show_over_fullscreen.setChecked(
        tab._config_bool("system_stats", values, "show_over_fullscreen")
    )
    tab._set_combo_text(
        tab.system_stats_position,
        tab._config_str("system_stats", values, "position"),
    )
    tab._set_combo_text(
        tab.system_stats_monitor_combo,
        str(values.get("monitor", tab._widget_default("system_stats", "monitor"))),
    )
    tab.system_stats_font_family.setCurrentFont(
        QFont(tab._config_str("system_stats", values, "font_family"))
    )
    tab.system_stats_font_size.setValue(
        tab._config_int("system_stats", values, "font_size")
    )
    tab.system_stats_sample_interval_seconds.setValue(
        max(10, tab._config_int("system_stats", values, "sample_interval_seconds"))
    )
    tab.system_stats_show_cpu.setChecked(
        tab._config_bool("system_stats", values, "show_cpu")
    )
    tab.system_stats_show_memory.setChecked(
        tab._config_bool("system_stats", values, "show_memory")
    )
    tab.system_stats_show_uptime.setChecked(
        tab._config_bool("system_stats", values, "show_uptime")
    )
    tab.system_stats_show_network.setChecked(
        tab._config_bool("system_stats", values, "show_network")
    )
    tab.system_stats_show_gpu.setChecked(
        tab._config_bool("system_stats", values, "show_gpu")
    )
    _set_controls_visible(tab)
    _sync_over_fullscreen(tab)


def save_system_stats_settings(tab: "WidgetsTab") -> dict[str, Any]:
    payload = tab._widget_save_base("system_stats")
    payload.update(
        {
            "enabled": bool(tab.system_stats_enabled.isChecked()),
            "show_over_fullscreen": bool(tab.system_stats_show_over_fullscreen.isChecked()),
            "position": tab.system_stats_position.currentText(),
            "monitor": tab._monitor_value_from_combo(
                "system_stats", tab.system_stats_monitor_combo
            ),
            "font_family": tab.system_stats_font_family.currentFont().family(),
            "font_size": int(tab.system_stats_font_size.value()),
            "sample_interval_seconds": int(
                tab.system_stats_sample_interval_seconds.value()
            ),
            "show_cpu": bool(tab.system_stats_show_cpu.isChecked()),
            "show_memory": bool(tab.system_stats_show_memory.isChecked()),
            "show_uptime": bool(tab.system_stats_show_uptime.isChecked()),
            "show_network": bool(tab.system_stats_show_network.isChecked()),
            "show_gpu": bool(tab.system_stats_show_gpu.isChecked()),
        }
    )
    return payload


__all__ = [
    "build_system_stats_ui",
    "load_system_stats_settings",
    "save_system_stats_settings",
]
