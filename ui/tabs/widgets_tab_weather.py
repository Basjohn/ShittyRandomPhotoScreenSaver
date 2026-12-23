"""Weather widget section for widgets tab.

Extracted from widgets_tab.py to reduce monolith size.
Contains UI building, settings loading/saving for Weather widget.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QWidget,
    QCheckBox, QSpinBox, QGroupBox,
    QLineEdit,
)
from PySide6.QtGui import QColor, QFont

from core.logging.logger import get_logger
from rendering.widget_descriptors import get_widget_position_option_labels
from ui.styled_popup import ColorSwatchButton
from ui.tabs.shared_styles import (
    STATUS_LABEL_STYLE,
    style_group_box,
    add_aligned_row,
    add_check_columns,
    add_font_row,
    add_pair_row,
    add_row_note,
    build_bucket_toggle,
    fit_group_layout,
    fit_nested_rows,
    finalize_bucket_body as _finalize_bucket_body,
)
from ui.widgets import StyledComboBox, StyledFontComboBox
from ui.tabs.widget_card_rows import add_card_colour_rows, add_frame_row, page_around

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab

logger = get_logger(__name__)


def _update_weather_enabled_visibility(tab: WidgetsTab) -> None:
    """Show/hide all weather controls based on weather_enabled checkbox."""
    enabled = getattr(tab, 'weather_enabled', None) and tab.weather_enabled.isChecked()
    container = getattr(tab, '_weather_controls_container', None)
    if container is not None:
        container.setVisible(bool(enabled))


def _update_weather_icon_visibility(tab: WidgetsTab) -> None:
    """Show/hide icon alignment/size controls based on show_icon checkbox."""
    show = getattr(tab, 'weather_show_icon', None) and tab.weather_show_icon.isChecked()
    container = getattr(tab, '_weather_icon_container', None)
    if container is not None:
        container.setVisible(bool(show))


def _sync_weather_swatch(tab: WidgetsTab, btn_attr: str, color_attr: str) -> None:
    btn = getattr(tab, btn_attr, None)
    color = getattr(tab, color_attr, None)
    if btn is None or color is None or not hasattr(btn, "set_color"):
        return
    try:
        btn.set_color(color)
    except Exception:  # pragma: no cover
        logger.debug(
            "[WEATHER_TAB] Failed to sync %s with %s", btn_attr, color_attr, exc_info=True
        )


def _update_weather_bg_visibility(tab: WidgetsTab) -> None:
    """Show/hide background styling controls based on show_background checkbox."""
    show = getattr(tab, 'weather_show_background', None) and tab.weather_show_background.isChecked()
    container = getattr(tab, '_weather_bg_container', None)
    if container is not None:
        container.setVisible(bool(show))


def build_weather_ui(tab: WidgetsTab, layout: QVBoxLayout) -> QWidget:
    """Build weather section UI and attach widgets to tab instance.

    Returns the weather container widget.
    """
    def _aligned_row(
        parent: QVBoxLayout,
        label_text: str,
        *,
        wrap: bool = True,
    ) -> QHBoxLayout:
        row, _ = add_aligned_row(
            parent,
            label_text,
            wrap=wrap,
        )
        return row

    weather_group = QGroupBox("Weather Widget")
    style_group_box(weather_group)
    page = page_around(weather_group)
    weather_layout = fit_group_layout(QVBoxLayout(weather_group))

    # Enable weather
    tab.weather_enabled = QCheckBox("Enable Weather Widget")
    tab.weather_enabled.setProperty("circleIndicator", True)
    tab.weather_enabled.setChecked(tab._default_bool('weather', 'enabled'))
    tab.weather_enabled.stateChanged.connect(tab._save_settings)
    tab.weather_enabled.stateChanged.connect(tab._update_stack_status)
    weather_layout.addWidget(tab.weather_enabled)

    # Container for all weather controls gated by enable checkbox
    tab._weather_controls_container = QWidget()
    _weather_ctrl_layout = QVBoxLayout(tab._weather_controls_container)
    _weather_ctrl_layout.setContentsMargins(0, 0, 0, 12)
    _weather_ctrl_layout.setSpacing(12)

    source_toggle, source_body, source_layout = build_bucket_toggle(
        _weather_ctrl_layout,
        "Location & Layout",
        expanded=tab.get_widget_bucket_state("weather", "source_layout"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("weather", "source_layout", checked),
        defer_initial_visibility=True,
    )
    content_toggle, content_body, content_layout = build_bucket_toggle(
        _weather_ctrl_layout,
        "Forecast Content",
        expanded=tab.get_widget_bucket_state("weather", "content"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("weather", "content", checked),
        defer_initial_visibility=True,
    )
    appearance_toggle, appearance_body, appearance_layout = build_bucket_toggle(
        _weather_ctrl_layout,
        "Appearance",
        expanded=tab.get_widget_bucket_state("weather", "appearance"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("weather", "appearance", checked),
        defer_initial_visibility=True,
    )

    # Info label
    info_label = QLabel("\u2713 Uses Open-Meteo API (Free, No API Key Required)")
    info_label.setObjectName("weatherServiceNote")
    from ui.tabs import shared_styles
    shared_styles.bind_shared_styles(info_label, "STATUS_SUCCESS_LABEL_STYLE", base_style="")
    source_layout.addWidget(info_label)

    # Location with live geocode autocomplete
    location_row = _aligned_row(source_layout, "Location:")
    tab.weather_location = QLineEdit()
    default_city = tab._default_str('weather', 'location')
    tab.weather_location.setText(default_city)
    tab.weather_location.setPlaceholderText("City name...")
    tab.weather_location.textChanged.connect(tab._save_settings)

    # Live geocode completer — queries Open-Meteo as user types,
    # falls back to a static city list when offline.
    from ui.widgets.geocode_completer import GeocodeCompleter
    tab._geocode_completer = GeocodeCompleter(tab.weather_location)

    location_row.addWidget(tab.weather_location)
    location_row.addStretch()

    # Position, and on which display
    position_half, display_half = add_pair_row(source_layout)
    weather_pos_row = _aligned_row(position_half, "Position:")
    tab.weather_position = StyledComboBox()
    tab.weather_position.addItems(list(get_widget_position_option_labels("weather")))
    tab._set_combo_text(tab.weather_position, tab._default_str('weather', 'position'))
    tab.weather_position.currentTextChanged.connect(tab._save_settings)
    tab.weather_position.currentTextChanged.connect(tab._update_stack_status)
    weather_pos_row.addWidget(tab.weather_position)
    weather_pos_row.addStretch()

    weather_disp_row = _aligned_row(display_half, "Display:")
    tab.weather_monitor_combo = StyledComboBox()
    tab.weather_monitor_combo.addItems(["ALL", "1", "2", "3"])
    monitor_default = tab._widget_default('weather', 'monitor')
    tab._set_combo_text(tab.weather_monitor_combo, str(monitor_default))
    tab.weather_monitor_combo.currentTextChanged.connect(tab._save_settings)
    tab.weather_monitor_combo.currentTextChanged.connect(tab._update_stack_status)
    weather_disp_row.addWidget(tab.weather_monitor_combo)
    weather_disp_row.addStretch()

    tab.weather_stack_status = QLabel("")
    tab.weather_stack_status.setStyleSheet(STATUS_LABEL_STYLE)
    add_row_note(source_layout, tab.weather_stack_status)

    # Font: which, and how large
    tab.weather_font_size = QSpinBox()
    tab.weather_font_size.setRange(12, 72)
    tab.weather_font_size.setSuffix(" px")
    tab.weather_font_size.setValue(tab._default_int('weather', 'font_size'))
    tab.weather_font_size.setAccelerated(True)
    tab.weather_font_size.valueChanged.connect(tab._save_settings)
    tab.weather_font_size.valueChanged.connect(tab._update_stack_status)
    tab.weather_font_combo = StyledFontComboBox()
    default_weather_font = tab._default_str('weather', 'font_family')
    tab.weather_font_combo.setCurrentFont(QFont(default_weather_font))
    tab.weather_font_combo.currentFontChanged.connect(tab._save_settings)
    add_font_row(source_layout, tab.weather_font_combo, tab.weather_font_size)

    # Text color
    weather_color_row = _aligned_row(appearance_layout, "Text Colour:")
    tab.weather_color_btn = ColorSwatchButton(title="Choose Weather Text Colour")
    tab.weather_color_btn.set_color(tab._weather_color)
    tab.weather_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_weather_color', c), tab._save_settings())
    )
    weather_color_row.addWidget(tab.weather_color_btn)
    weather_color_row.addStretch()

    # Show forecast line
    tab.weather_show_forecast = QCheckBox("Show Forecast Line")
    tab.weather_show_forecast.setProperty("circleIndicator", True)
    tab.weather_show_forecast.setChecked(tab._default_bool('weather', 'show_forecast'))
    tab.weather_show_forecast.setToolTip("Display tomorrow's forecast below current weather")
    tab.weather_show_forecast.stateChanged.connect(tab._save_settings)
    tab.weather_show_forecast.stateChanged.connect(tab._update_stack_status)
    shown_parts = add_check_columns(content_layout)
    shown_parts.addWidget(tab.weather_show_forecast)

    # Separate from the compact Tomorrow line. Height admission is owned by QML.
    tab.weather_show_five_day_forecast = QCheckBox("Show 5-Day Forecast")
    tab.weather_show_five_day_forecast.setProperty("circleIndicator", True)
    tab.weather_show_five_day_forecast.setChecked(tab._default_bool('weather', 'show_five_day_forecast'))
    tab.weather_show_five_day_forecast.setToolTip(
        "Show five daily icons and short weekday labels when the card has vertical room"
    )
    tab.weather_show_five_day_forecast.stateChanged.connect(tab._save_settings)
    shown_parts.addWidget(tab.weather_show_five_day_forecast)

    # Show details row
    tab.weather_show_details = QCheckBox("Show Details (Rain/Humidity/Wind)")
    tab.weather_show_details.setProperty("circleIndicator", True)
    tab.weather_show_details.setChecked(tab._default_bool('weather', 'show_details_row'))
    tab.weather_show_details.setToolTip("Display weather detail metrics with icons")
    tab.weather_show_details.stateChanged.connect(tab._save_settings)
    shown_parts.addWidget(tab.weather_show_details)

    # Show condition icon
    tab.weather_show_icon = QCheckBox("Show Weather Icon")
    tab.weather_show_icon.setProperty("circleIndicator", True)
    tab.weather_show_icon.setChecked(tab._default_bool('weather', 'show_condition_icon'))
    tab.weather_show_icon.setToolTip("Display weather condition icon (clear, cloudy, rain, etc.)")
    tab.weather_show_icon.stateChanged.connect(tab._save_settings)
    shown_parts.addWidget(tab.weather_show_icon)

    # Icon sub-controls container (shown only when show_icon is checked)
    tab._weather_icon_container = QWidget()
    icon_place_half, icon_size_half = add_pair_row(fit_nested_rows(QVBoxLayout(tab._weather_icon_container)))

    icon_align_row = _aligned_row(icon_place_half, "Icon Position:")
    tab.weather_icon_alignment = StyledComboBox()
    for words, side in (("Left", "LEFT"), ("Right", "RIGHT")):
        tab.weather_icon_alignment.addItem(words, side)
    tab._set_combo_text(tab.weather_icon_alignment, tab._default_str('weather', 'icon_alignment'))
    tab.weather_icon_alignment.currentTextChanged.connect(tab._save_settings)
    icon_align_row.addWidget(tab.weather_icon_alignment)
    icon_align_row.addStretch()

    icon_size_row = _aligned_row(icon_size_half, "Icon Size:")
    tab.weather_icon_size = QSpinBox()
    tab.weather_icon_size.setRange(32, 192)
    tab.weather_icon_size.setSuffix(" px")
    tab.weather_icon_size.setValue(tab._default_int('weather', 'icon_size'))
    tab.weather_icon_size.valueChanged.connect(tab._save_settings)
    icon_size_row.addWidget(tab.weather_icon_size)
    icon_size_row.addStretch()

    content_layout.addWidget(tab._weather_icon_container)
    tab.weather_show_icon.stateChanged.connect(lambda: _update_weather_icon_visibility(tab))
    _update_weather_icon_visibility(tab)

    # Background frame
    tab.weather_show_background = QCheckBox("Show Background Frame")
    tab.weather_show_background.setProperty("circleIndicator", True)
    tab.weather_show_background.setChecked(tab._default_bool('weather', 'show_background'))
    tab.weather_show_background.stateChanged.connect(tab._save_settings)
    add_frame_row(tab, appearance_layout, tab.weather_show_background, "weather")

    # Background sub-controls container (shown only when show_background is checked)
    tab._weather_bg_container = QWidget()
    _bg_layout = fit_nested_rows(QVBoxLayout(tab._weather_bg_container))

    add_card_colour_rows(tab, _bg_layout, "weather", title="Weather")

    appearance_layout.addWidget(tab._weather_bg_container)
    tab.weather_show_background.stateChanged.connect(lambda: _update_weather_bg_visibility(tab))
    _update_weather_bg_visibility(tab)

    # Margin
    weather_margin_row = _aligned_row(source_layout, "Margin:")
    tab.weather_margin = QSpinBox()
    tab.weather_margin.setRange(0, 200)
    tab.weather_margin.setSuffix(" px")
    tab.weather_margin.setValue(tab._default_int('weather', 'margin'))
    tab.weather_margin.setToolTip("Distance from screen edge in pixels")
    tab.weather_margin.valueChanged.connect(tab._save_settings)
    weather_margin_row.addWidget(tab.weather_margin)
    weather_margin_row.addStretch()

    for toggle, body in (
        (source_toggle, source_body),
        (content_toggle, content_body),
        (appearance_toggle, appearance_body),
    ):
        _finalize_bucket_body(toggle, body)

    weather_layout.addWidget(tab._weather_controls_container)
    tab.weather_enabled.stateChanged.connect(lambda: _update_weather_enabled_visibility(tab))
    _update_weather_enabled_visibility(tab)

    return page


def load_weather_settings(tab: WidgetsTab, widgets: dict) -> None:
    """Load weather settings from widgets config dict."""
    weather_config = widgets.get('weather', {})

    tab.weather_enabled.setChecked(tab._config_bool('weather', weather_config, 'enabled'))
    tab.weather_location.setText(tab._config_str('weather', weather_config, 'location'))

    weather_pos = tab._config_str('weather', weather_config, 'position')
    index = tab.weather_position.findText(weather_pos)
    if index >= 0:
        tab.weather_position.setCurrentIndex(index)

    tab.weather_font_combo.setCurrentFont(QFont(tab._config_str('weather', weather_config, 'font_family')))
    tab.weather_font_size.setValue(tab._config_int('weather', weather_config, 'font_size'))
    tab.weather_show_forecast.setChecked(tab._config_bool('weather', weather_config, 'show_forecast'))
    tab.weather_show_five_day_forecast.setChecked(tab._config_bool('weather', weather_config, 'show_five_day_forecast'))
    tab.weather_show_details.setChecked(tab._config_bool('weather', weather_config, 'show_details_row'))
    tab.weather_show_icon.setChecked(tab._config_bool('weather', weather_config, 'show_condition_icon'))
    tab._set_combo_text(tab.weather_icon_alignment, tab._config_str('weather', weather_config, 'icon_alignment'))
    tab.weather_icon_size.setValue(tab._config_int('weather', weather_config, 'icon_size'))
    tab.weather_show_background.setChecked(tab._config_bool('weather', weather_config, 'show_background'))
    weather_opacity_pct = int(round(tab._config_float('weather', weather_config, 'bg_opacity') * 100))
    tab.weather_bg_opacity.setValue(weather_opacity_pct)
    tab.weather_bg_opacity_label.setText(f"{weather_opacity_pct}%")

    weather_color_data = weather_config.get('color', tab._widget_default('weather', 'color'))
    tab._weather_color = QColor(*weather_color_data)
    weather_bg_color_data = weather_config.get('bg_color', tab._widget_default('weather', 'bg_color'))
    try:
        tab._weather_bg_color = QColor(*weather_bg_color_data)
    except Exception:
        tab._weather_bg_color = tab._color_from_default('weather', 'bg_color')
    weather_border_color_data = weather_config.get('border_color', tab._widget_default('weather', 'border_color'))
    try:
        tab._weather_border_color = QColor(*weather_border_color_data)
    except Exception:
        tab._weather_border_color = tab._color_from_default('weather', 'border_color')
    _sync_weather_swatch(tab, 'weather_color_btn', '_weather_color')
    _sync_weather_swatch(tab, 'weather_bg_color_btn', '_weather_bg_color')
    _sync_weather_swatch(tab, 'weather_border_color_btn', '_weather_border_color')
    weather_border_opacity_pct = int(round(tab._config_float('weather', weather_config, 'border_opacity') * 100))
    tab.weather_border_opacity.setValue(weather_border_opacity_pct)
    tab.weather_border_opacity_label.setText(f"{weather_border_opacity_pct}%")

    wmon_sel = weather_config.get('monitor', tab._widget_default('weather', 'monitor'))
    wmon_text = tab._monitor_text_from_value('weather', wmon_sel)
    wmon_idx = tab.weather_monitor_combo.findText(wmon_text)
    if wmon_idx >= 0:
        tab.weather_monitor_combo.setCurrentIndex(wmon_idx)

    _update_weather_icon_visibility(tab)
    _update_weather_bg_visibility(tab)
    _update_weather_enabled_visibility(tab)


def save_weather_settings(tab: WidgetsTab) -> dict:
    """Return weather config dict from current UI state."""
    weather_config = {
        'enabled': tab.weather_enabled.isChecked(),
        'location': tab.weather_location.text(),
        'position': tab.weather_position.currentText(),
        'font_family': tab.weather_font_combo.currentFont().family(),
        'font_size': tab.weather_font_size.value(),
        'margin': tab.weather_margin.value(),
        'show_forecast': tab.weather_show_forecast.isChecked(),
        'show_five_day_forecast': tab.weather_show_five_day_forecast.isChecked(),
        'show_details_row': tab.weather_show_details.isChecked(),
        'show_condition_icon': tab.weather_show_icon.isChecked(),
        'icon_alignment': tab.weather_icon_alignment.currentData(),
        'icon_size': tab.weather_icon_size.value(),
        'show_background': tab.weather_show_background.isChecked(),
        'bg_opacity': tab.weather_bg_opacity.value() / 100.0,
        'color': [tab._weather_color.red(), tab._weather_color.green(),
                 tab._weather_color.blue(), tab._weather_color.alpha()],
        'bg_color': [tab._weather_bg_color.red(), tab._weather_bg_color.green(),
                    tab._weather_bg_color.blue(), tab._weather_bg_color.alpha()],
        'border_color': [tab._weather_border_color.red(), tab._weather_border_color.green(),
                         tab._weather_border_color.blue(), tab._weather_border_color.alpha()],
        'border_opacity': tab.weather_border_opacity.value() / 100.0,
    }
    weather_config['monitor'] = tab._monitor_value_from_combo('weather', tab.weather_monitor_combo)
    return weather_config
