"""The Media widget's page: its rows, their load and save."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel,
    QSpinBox, QDoubleSpinBox, QGroupBox, QCheckBox,
    QWidget,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

from core.logging.logger import get_logger
from core import platform_paths
from core.media.provider_registry import (
    iter_media_providers,
    normalize_provider_id,
    preserve_provider_setting,
    provider_supports_app_volume,
)
from rendering.widget_descriptors import get_widget_position_option_labels
from ui.color_utils import qcolor_to_list as _qcolor_to_list
from ui.styled_popup import ColorSwatchButton
from ui.tabs import shared_styles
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
from ui.widgets.outlined_button import OutlinedButton
from ui.tabs.widget_card_rows import add_card_colour_rows, add_frame_row, page_around

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab

logger = get_logger(__name__)


def _update_media_enabled_visibility(tab) -> None:
    """Show/hide all media controls based on media_enabled checkbox."""
    enabled = getattr(tab, 'media_enabled', None) and tab.media_enabled.isChecked()
    container = getattr(tab, '_media_controls_container', None)
    if container is not None:
        container.setVisible(bool(enabled))


def _update_media_bg_visibility(tab) -> None:
    """Show/hide media background styling controls based on show_background checkbox."""
    show = getattr(tab, 'media_show_background', None) and tab.media_show_background.isChecked()
    container = getattr(tab, '_media_bg_container', None)
    if container is not None:
        container.setVisible(bool(show))


def _update_media_progress_controls(tab) -> None:
    """Gate seek-bar styling behind the seek-bar toggle only."""

    progress_toggle = getattr(tab, "media_playback_progress_enabled", None)
    options = getattr(tab, "_media_progress_options_container", None)
    for gated in (options, getattr(tab, "media_playback_progress_height", None)):
        if gated is not None:
            gated.setEnabled(
                progress_toggle is not None
                and progress_toggle.isChecked()
            )
    shadow_color = getattr(tab, "media_playback_progress_shadow_color_btn", None)
    shadow_toggle = getattr(tab, "media_playback_progress_shadow_enabled", None)
    if shadow_color is not None:
        shadow_color.setEnabled(
            options is not None
            and options.isEnabled()
            and shadow_toggle is not None
            and shadow_toggle.isChecked()
        )
    glow_color = getattr(tab, "media_playback_progress_glow_color_btn", None)
    glow_toggle = getattr(tab, "media_playback_progress_glow_enabled", None)
    if glow_color is not None:
        glow_color.setEnabled(
            options is not None
            and options.isEnabled()
            and glow_toggle is not None
            and glow_toggle.isChecked()
        )


def _update_media_provider_controls(tab) -> None:
    """Apply provider-owned conditional controls without changing preferences."""

    btn = getattr(tab, '_musicbee_plugin_btn', None)
    combo = getattr(tab, 'media_provider_combo', None)
    if combo is None:
        return
    raw_provider = combo.currentData()
    provider = normalize_provider_id(raw_provider)
    if btn is not None:
        btn.setVisible(provider == "musicbee" and not platform_paths.IS_LINUX)

    browser_note = getattr(tab, '_spotify_browser_provider_note', None)
    if browser_note is not None:
        browser_note.setVisible(provider == "spotify_browser")

    unsupported_note = getattr(tab, '_unsupported_media_provider_note', None)
    if unsupported_note is not None:
        unsupported = provider is None and bool(str(raw_provider or '').strip())
        unsupported_note.setVisible(unsupported)
        if unsupported:
            unsupported_note.setText(
                f"Unsupported saved media provider: {raw_provider}. "
                "Media monitoring stays disabled until a supported provider is selected."
            )

    volume = getattr(tab, 'media_spotify_volume_enabled', None)
    if volume is not None:
        direct_app_volume = provider_supports_app_volume(provider)
        browser_volume_fallback = provider == "spotify_browser"
        volume.setEnabled(direct_app_volume or browser_volume_fallback)
        if direct_app_volume:
            volume.setToolTip(
                ("Show a slim vertical volume slider next to the media card when "
                 "PulseAudio or PipeWire volume control is available. It affects the "
                 "selected desktop application's audio session.") if platform_paths.IS_LINUX else
                "Show a slim vertical volume slider next to the media card when "
                "Core Audio/pycaw is available. It affects only the selected "
                "desktop application's audio session."
            )
        elif browser_volume_fallback:
            volume.setToolTip(
                ("Show the volume slider when MPRIS identifies a browser host. "
                 "Desktop Spotify is preferred when available; otherwise this adjusts "
                 "the selected browser's whole audio session, not only its Spotify tab.") if platform_paths.IS_LINUX else
                "Show the volume slider when Browser GSMTC identifies an exact "
                "browser host. Desktop Spotify is preferred when available; "
                "otherwise this adjusts the selected browser's whole audio session, "
                "not only its Spotify tab."
            )
        else:
            volume.setToolTip(
                "This provider has no registered application-volume contract. "
                "Your saved preference is preserved when you choose a supported provider."
            )


def build_media_ui(tab: WidgetsTab, layout: QVBoxLayout) -> QWidget:
    """Build the Media widget UI section.

    Returns the media container widget.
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

    # --- Media Widget Group ---
    media_group = QGroupBox("Media Widget")
    style_group_box(media_group)
    page = page_around(media_group)
    media_layout = fit_group_layout(QVBoxLayout(media_group))

    tab.media_enabled = QCheckBox("Enable Media Widget")
    tab.media_enabled.setProperty("circleIndicator", True)
    tab.media_enabled.setToolTip(
        "Shows current media playback using Linux MPRIS media controls." if platform_paths.IS_LINUX else
        "Shows current media playback using Windows media controls (GSMTC)."
    )
    tab.media_enabled.stateChanged.connect(tab._save_settings)
    tab.media_enabled.stateChanged.connect(tab._update_stack_status)
    media_layout.addWidget(tab.media_enabled)

    # Container for all media controls gated by enable checkbox
    tab._media_controls_container = QWidget()
    _media_ctrl_layout = QVBoxLayout(tab._media_controls_container)
    _media_ctrl_layout.setContentsMargins(0, 0, 0, 12)
    _media_ctrl_layout.setSpacing(12)

    provider_toggle, provider_body, provider_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Provider & Layout",
        expanded=tab.get_widget_bucket_state("media", "provider_layout"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "provider_layout", checked),
        defer_initial_visibility=True,
    )
    appearance_toggle, appearance_body, appearance_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Appearance",
        expanded=tab.get_widget_bucket_state("media", "appearance"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "appearance", checked),
        defer_initial_visibility=True,
    )
    artwork_toggle, artwork_body, artwork_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Artwork",
        expanded=tab.get_widget_bucket_state("media", "artwork_header"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "artwork_header", checked),
        defer_initial_visibility=True,
    )
    controls_toggle, controls_body, controls_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Transport Controls",
        expanded=tab.get_widget_bucket_state("media", "controls"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "controls", checked),
        defer_initial_visibility=True,
    )
    seek_toggle, seek_body, seek_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Seek Bar",
        expanded=tab.get_widget_bucket_state("media", "seek_bar"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "seek_bar", checked),
        defer_initial_visibility=True,
    )
    volume_toggle, volume_body, volume_layout = build_bucket_toggle(
        _media_ctrl_layout,
        "Volume Control",
        expanded=tab.get_widget_bucket_state("media", "volume_control"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("media", "volume_control", checked),
        defer_initial_visibility=True,
    )
    # Provider toggle row
    provider_row = _aligned_row(provider_layout, "Provider:")
    tab.media_provider_combo = StyledComboBox()
    for provider in iter_media_providers():
        label = "Browser Media (MPRIS)" if platform_paths.IS_LINUX and provider.provider_id == "spotify_browser" else provider.display_name
        tab.media_provider_combo.addItem(label, provider.provider_id)
    tab.media_provider_combo.setToolTip(
        ("Select which media player to monitor via MPRIS. Browser Media identifies "
         "the browser session, not a specific website or tab.") if platform_paths.IS_LINUX else
        "Select which media player to monitor via Windows GSMTC.\n"
        "Browser Media uses the active session exposed by a supported browser; "
        "Windows does not reveal the website or tab origin. "
        "YouTube Music requires a separately identified PWA session."
    )
    tab.media_provider_combo.currentIndexChanged.connect(tab._save_settings)
    tab.media_provider_combo.currentIndexChanged.connect(
        lambda: _update_media_provider_controls(tab)
    )
    provider_row.addWidget(tab.media_provider_combo)

    # GET PLUGIN button — visible only when MusicBee is selected
    tab._musicbee_plugin_btn = OutlinedButton("Get GSMTC Plugin", role="secondary")
    tab._musicbee_plugin_btn.setToolTip(
        "Opens the MusicBee Windows 10 Media Control Overlay plugin page.\n"
        "This plugin lets MusicBee register with Windows GSMTC for\n"
        "track info, artwork, and playback controls."
    )
    tab._musicbee_plugin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab._musicbee_plugin_btn.clicked.connect(
        lambda: __import__('webbrowser').open(
            "https://www.getmusicbee.com/addons/plugins/98/windows-10-media-control-overlay/"
        )
    )
    tab._musicbee_plugin_btn.setVisible(False)
    provider_row.addWidget(tab._musicbee_plugin_btn)
    provider_row.addStretch()

    tab._spotify_browser_provider_note = QLabel(
        ("Browser MPRIS identifies a browser, not a specific website. The browser's "
         "active media session is used; browser volume affects its whole audio session.") if platform_paths.IS_LINUX else
        "Browser GSMTC identifies Chrome, Edge, Firefox, Brave, Opera, or "
        "Vivaldi—not a specific website. The browser's active media session is used. "
        "A browser-wide fallback would affect that browser's whole audio session, not "
        "only one website or tab."
    )
    tab._spotify_browser_provider_note.setWordWrap(True)
    shared_styles.apply_shared_label_style(tab._spotify_browser_provider_note, "INFO_LABEL_STYLE")
    tab._spotify_browser_provider_note.setVisible(False)
    provider_layout.addWidget(tab._spotify_browser_provider_note)

    tab._unsupported_media_provider_note = QLabel("")
    tab._unsupported_media_provider_note.setWordWrap(True)
    shared_styles.apply_shared_label_style(tab._unsupported_media_provider_note, "INFO_LABEL_STYLE")
    tab._unsupported_media_provider_note.setVisible(False)
    provider_layout.addWidget(tab._unsupported_media_provider_note)

    position_half, display_half = add_pair_row(provider_layout)
    media_pos_row = _aligned_row(position_half, "Position:")
    tab.media_position = StyledComboBox()
    tab.media_position.addItems(list(get_widget_position_option_labels("media")))
    tab._set_combo_text(tab.media_position, tab._default_str('media', 'position'))
    tab.media_position.currentTextChanged.connect(tab._save_settings)
    tab.media_position.currentTextChanged.connect(tab._update_stack_status)
    media_pos_row.addWidget(tab.media_position)
    media_pos_row.addStretch()

    media_disp_row = _aligned_row(display_half, "Display:")
    tab.media_monitor_combo = StyledComboBox()
    tab.media_monitor_combo.addItems(["ALL", "1", "2", "3"])
    media_monitor_default = tab._widget_default('media', 'monitor')
    tab._set_combo_text(tab.media_monitor_combo, str(media_monitor_default))
    tab.media_monitor_combo.currentTextChanged.connect(tab._save_settings)
    tab.media_monitor_combo.currentTextChanged.connect(tab._update_stack_status)
    media_disp_row.addWidget(tab.media_monitor_combo)
    media_disp_row.addStretch()

    tab.media_stack_status = QLabel("")
    tab.media_stack_status.setStyleSheet(STATUS_LABEL_STYLE)
    add_row_note(provider_layout, tab.media_stack_status)

    tab.media_font_size = QSpinBox()
    tab.media_font_size.setRange(10, 72)
    tab.media_font_size.setSuffix(" px")
    tab.media_font_size.setValue(tab._default_int('media', 'font_size'))
    tab.media_font_size.setAccelerated(True)
    tab.media_font_size.valueChanged.connect(tab._save_settings)
    tab.media_font_size.valueChanged.connect(tab._update_stack_status)
    tab.media_font_combo = StyledFontComboBox()
    default_media_font = tab._default_str('media', 'font_family')
    tab.media_font_combo.setCurrentFont(QFont(default_media_font))
    tab.media_font_combo.currentFontChanged.connect(tab._save_settings)
    add_font_row(provider_layout, tab.media_font_combo, tab.media_font_size)

    media_margin_row = _aligned_row(provider_layout, "Margin:")
    tab.media_margin = QSpinBox()
    tab.media_margin.setRange(0, 100)
    tab.media_margin.setSuffix(" px")
    tab.media_margin.setValue(tab._default_int('media', 'margin'))
    tab.media_margin.setAccelerated(True)
    tab.media_margin.valueChanged.connect(tab._save_settings)
    media_margin_row.addWidget(tab.media_margin)
    media_margin_row.addStretch()

    media_color_row = _aligned_row(appearance_layout, "Text Colour:")
    tab.media_color_btn = ColorSwatchButton(title="Choose Spotify Text Colour")
    tab.media_color_btn.set_color(tab._media_color)
    tab.media_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_media_color', c), tab._save_settings())
    )
    media_color_row.addWidget(tab.media_color_btn)
    media_color_row.addStretch()

    # Header appearance is one shared Widget Theme semantic. Media no longer
    # exposes a higher-precedence family colour bucket; the explicit reset action
    # in Themes -> Style Overrides handles old persisted family colours.

    tab.media_show_album = QCheckBox("Show Album Line")
    tab.media_show_album.setProperty("circleIndicator", True)
    tab.media_show_album.setChecked(tab._default_bool('media', 'show_album'))
    tab.media_show_album.stateChanged.connect(tab._save_settings)
    shown_lines = add_check_columns(appearance_layout)
    shown_lines.addWidget(tab.media_show_album)

    tab.media_show_playback_state = QCheckBox("Show Playback State Line")
    tab.media_show_playback_state.setProperty("circleIndicator", True)
    tab.media_show_playback_state.setToolTip(
        "Shows the Playing/Paused state line beneath the track metadata."
    )
    tab.media_show_playback_state.setChecked(
        tab._default_bool('media', 'show_playback_state')
    )
    tab.media_show_playback_state.stateChanged.connect(tab._save_settings)
    shown_lines.addWidget(tab.media_show_playback_state)

    tab.media_show_header_frame = QCheckBox("Show Header Pill (Logo + Title)")
    tab.media_show_header_frame.setProperty("circleIndicator", True)
    tab.media_show_header_frame.setChecked(
        tab._default_bool('media', 'show_header_frame')
    )
    tab.media_show_header_frame.stateChanged.connect(tab._save_settings)
    shown_lines.addWidget(tab.media_show_header_frame)

    tab.media_show_background = QCheckBox("Show Background Frame")
    tab.media_show_background.setProperty("circleIndicator", True)
    tab.media_show_background.setChecked(tab._default_bool('media', 'show_background'))
    tab.media_show_background.stateChanged.connect(tab._save_settings)
    add_frame_row(tab, appearance_layout, tab.media_show_background, "media")

    # Background sub-controls container (shown only when show_background is checked)
    tab._media_bg_container = QWidget()
    _mbg_layout = fit_nested_rows(QVBoxLayout(tab._media_bg_container))

    add_card_colour_rows(tab, _mbg_layout, "media", title="Spotify")

    appearance_layout.addWidget(tab._media_bg_container)
    tab.media_show_background.stateChanged.connect(lambda: _update_media_bg_visibility(tab))
    _update_media_bg_visibility(tab)

    tab.media_spotify_volume_enabled = QCheckBox("Enable App Volume Slider")
    tab.media_spotify_volume_enabled.setProperty("circleIndicator", True)
    tab.media_spotify_volume_enabled.setToolTip(
        ("Show a slim vertical volume slider when PulseAudio or PipeWire control is available. "
         "It affects the selected application's audio session and is gated by Interaction Mode / Ctrl-held interaction modes.") if platform_paths.IS_LINUX else
        "Show a slim vertical volume slider next to the media card when Core Audio/pycaw is available. "
        "It affects only the selected desktop application's audio session and is gated by Interaction Mode / Ctrl-held interaction modes."
    )
    tab.media_spotify_volume_enabled.setChecked(
        tab._default_bool('media', 'spotify_volume_enabled')
    )
    tab.media_spotify_volume_enabled.stateChanged.connect(tab._save_settings)
    volume_layout.addWidget(tab.media_spotify_volume_enabled)

    volume_track_half, volume_fill_half = add_pair_row(volume_layout)
    media_volume_track_row = _aligned_row(volume_track_half, "Track Colour:")
    tab.media_volume_track_color_btn = ColorSwatchButton(
        title="Choose App Volume Track Colour", show_alpha=True
    )
    tab.media_volume_track_color_btn.set_color(
        getattr(tab, '_media_volume_track_color', tab._color_from_default('media', 'spotify_volume_track_color'))
    )
    tab.media_volume_track_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_media_volume_track_color', c), tab._save_settings())
    )
    media_volume_track_row.addWidget(tab.media_volume_track_color_btn)
    media_volume_track_row.addStretch()

    media_volume_fill_row = _aligned_row(volume_fill_half, "Fill Colour:")
    tab.media_volume_fill_color_btn = ColorSwatchButton(
        title="Choose Spotify Volume Fill Colour", show_alpha=True
    )
    tab.media_volume_fill_color_btn.set_color(getattr(tab, '_media_volume_fill_color', tab._color_from_default('media', 'spotify_volume_fill_color')))
    tab.media_volume_fill_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_media_volume_fill_color', c), tab._save_settings())
    )
    media_volume_fill_row.addWidget(tab.media_volume_fill_color_btn)
    media_volume_fill_row.addStretch()

    outline_colour_half, outline_width_half = add_pair_row(volume_layout)
    media_volume_border_row = _aligned_row(outline_colour_half, "Outline Colour:")
    tab.media_volume_border_color_btn = ColorSwatchButton(
        title="Choose Spotify Volume Outline Colour", show_alpha=True
    )
    tab.media_volume_border_color_btn.set_color(tab._media_volume_border_color)
    tab.media_volume_border_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_media_volume_border_color', c), tab._save_settings())
    )
    media_volume_border_row.addWidget(tab.media_volume_border_color_btn)
    media_volume_border_row.addStretch()

    volume_outline_width_row = _aligned_row(outline_width_half, "Outline Width:")
    tab.media_volume_outline_width = QDoubleSpinBox()
    tab.media_volume_outline_width.setRange(0.0, 8.0)
    tab.media_volume_outline_width.setDecimals(1)
    tab.media_volume_outline_width.setSingleStep(0.5)
    tab.media_volume_outline_width.setSuffix(" px")
    tab.media_volume_outline_width.setValue(
        float(tab._widget_default('media', 'spotify_volume_border_width_px'))
    )
    tab.media_volume_outline_width.valueChanged.connect(tab._save_settings)
    volume_outline_width_row.addWidget(tab.media_volume_outline_width)
    volume_outline_width_row.addStretch()

    artwork_half, rounded_half = add_pair_row(artwork_layout)
    media_artwork_row = _aligned_row(artwork_half, "Artwork Size:")
    tab.media_artwork_size = QSpinBox()
    tab.media_artwork_size.setRange(100, 300)
    tab.media_artwork_size.setSuffix(" px")
    tab.media_artwork_size.setValue(tab._default_int('media', 'artwork_size'))
    tab.media_artwork_size.setAccelerated(True)
    tab.media_artwork_size.valueChanged.connect(tab._save_settings)
    tab.media_artwork_size.valueChanged.connect(tab._update_stack_status)
    media_artwork_row.addWidget(tab.media_artwork_size)
    media_artwork_row.addStretch()

    tab.media_rounded_artwork = QCheckBox("Rounded Artwork Border")
    tab.media_rounded_artwork.setProperty("circleIndicator", True)
    tab.media_rounded_artwork.setChecked(
        tab._default_bool('media', 'rounded_artwork_border')
    )
    tab.media_rounded_artwork.stateChanged.connect(tab._save_settings)
    rounded_half.addWidget(tab.media_rounded_artwork)

    tab.media_show_controls = QCheckBox("Show Transport Controls")
    tab.media_show_controls.setProperty("circleIndicator", True)
    tab.media_show_controls.setChecked(
        tab._default_bool('media', 'show_controls')
    )
    tab.media_show_controls.stateChanged.connect(tab._save_settings)
    controls = add_check_columns(controls_layout)
    controls.addWidget(tab.media_show_controls)

    tab.media_mute_button_enabled = QCheckBox("Enable System Mute Button")
    tab.media_mute_button_enabled.setProperty("circleIndicator", True)
    tab.media_mute_button_enabled.setToolTip(
        ("Show a small mute toggle button near the media card. "
         "Single-click toggles system-wide mute on/off through PulseAudio or PipeWire.") if platform_paths.IS_LINUX else
        "Show a small mute toggle button near the media card. "
        "Single-click toggles system-wide mute on/off (requires pycaw/Core Audio)."
    )
    tab.media_mute_button_enabled.setChecked(
        tab._default_bool('media', 'mute_button_enabled')
    )
    tab.media_mute_button_enabled.stateChanged.connect(tab._save_settings)
    controls.addWidget(tab.media_mute_button_enabled)

    tab.media_playback_progress_enabled = QCheckBox("Show Playback Progress Bar")
    tab.media_playback_progress_enabled.setProperty("circleIndicator", True)
    tab.media_playback_progress_enabled.setChecked(
        tab._default_bool('media', 'playback_progress_enabled')
    )
    tab.media_playback_progress_enabled.setToolTip(
        "Draws the interactive playback/seek pill from the existing Media runtime snapshot. "
        "It adds no timer, polling cadence, or independent media request."
    )
    tab.media_playback_progress_enabled.stateChanged.connect(tab._save_settings)
    tab.media_playback_progress_enabled.stateChanged.connect(
        lambda: _update_media_progress_controls(tab)
    )
    progress_half, height_half = add_pair_row(seek_layout)
    progress_half.addWidget(tab.media_playback_progress_enabled)
    progress_height_row = _aligned_row(height_half, "Bar Height:")
    tab.media_playback_progress_height = QSpinBox()
    tab.media_playback_progress_height.setRange(3, 18)
    tab.media_playback_progress_height.setSuffix(" px")
    tab.media_playback_progress_height.setValue(
        tab._default_int('media', 'playback_progress_height')
    )
    tab.media_playback_progress_height.valueChanged.connect(tab._save_settings)
    progress_height_row.addWidget(tab.media_playback_progress_height)
    progress_height_row.addStretch()

    tab._media_progress_options_container = QWidget()
    progress_options_layout = fit_nested_rows(QVBoxLayout(tab._media_progress_options_container))

    progress_track_half, progress_fill_half = add_pair_row(progress_options_layout)
    progress_track_row = _aligned_row(progress_track_half, "Track Colour:")
    tab.media_playback_progress_track_color_btn = ColorSwatchButton(
        title="Choose Media Seek Track Colour", show_alpha=True
    )
    tab.media_playback_progress_track_color_btn.set_color(
        getattr(tab, '_media_progress_track_color', tab._color_from_default('media', 'playback_progress_track_color'))
    )
    tab.media_playback_progress_track_color_btn.color_changed.connect(
        lambda color: (
            setattr(tab, '_media_progress_track_color', color),
            tab._save_settings(),
        )
    )
    progress_track_row.addWidget(tab.media_playback_progress_track_color_btn)
    progress_track_row.addStretch()

    progress_fill_row = _aligned_row(progress_fill_half, "Fill Colour:")
    tab.media_playback_progress_fill_color_btn = ColorSwatchButton(
        title="Choose Media Playback Progress Fill Colour", show_alpha=True
    )
    tab.media_playback_progress_fill_color_btn.set_color(tab._media_progress_fill_color)
    tab.media_playback_progress_fill_color_btn.color_changed.connect(
        lambda color: (
            setattr(tab, '_media_progress_fill_color', color),
            tab._save_settings(),
        )
    )
    progress_fill_row.addWidget(tab.media_playback_progress_fill_color_btn)
    progress_fill_row.addStretch()

    tab.media_playback_progress_shadow_enabled = QCheckBox("Progress Bar Shadow")
    tab.media_playback_progress_shadow_enabled.setProperty("circleIndicator", True)
    tab.media_playback_progress_shadow_enabled.setChecked(
        tab._default_bool('media', 'playback_progress_shadow_enabled')
    )
    tab.media_playback_progress_shadow_enabled.stateChanged.connect(tab._save_settings)
    tab.media_playback_progress_shadow_enabled.stateChanged.connect(
        lambda: _update_media_progress_controls(tab)
    )
    shadow_half, shadow_colour_half = add_pair_row(progress_options_layout)
    shadow_half.addWidget(tab.media_playback_progress_shadow_enabled)

    progress_shadow_row = _aligned_row(shadow_colour_half, "Shadow Colour:")
    tab.media_playback_progress_shadow_color_btn = ColorSwatchButton(
        title="Choose Media Seek Shadow Colour", show_alpha=True
    )
    tab.media_playback_progress_shadow_color_btn.set_color(
        getattr(tab, '_media_progress_shadow_color', tab._color_from_default('media', 'playback_progress_shadow_color'))
    )
    tab.media_playback_progress_shadow_color_btn.color_changed.connect(
        lambda color: (
            setattr(tab, '_media_progress_shadow_color', color),
            tab._save_settings(),
        )
    )
    progress_shadow_row.addWidget(tab.media_playback_progress_shadow_color_btn)
    progress_shadow_row.addStretch()

    tab.media_playback_progress_glow_enabled = QCheckBox("Progress Bar Glow")
    tab.media_playback_progress_glow_enabled.setProperty("circleIndicator", True)
    tab.media_playback_progress_glow_enabled.setChecked(
        tab._default_bool('media', 'playback_progress_glow_enabled')
    )
    tab.media_playback_progress_glow_enabled.stateChanged.connect(tab._save_settings)
    tab.media_playback_progress_glow_enabled.stateChanged.connect(
        lambda: _update_media_progress_controls(tab)
    )
    glow_half, glow_colour_half = add_pair_row(progress_options_layout)
    glow_half.addWidget(tab.media_playback_progress_glow_enabled)

    progress_glow_row = _aligned_row(glow_colour_half, "Glow Colour:")
    tab.media_playback_progress_glow_color_btn = ColorSwatchButton(
        title="Choose Media Playback Progress Glow Colour", show_alpha=True
    )
    tab.media_playback_progress_glow_color_btn.set_color(tab._media_progress_glow_color)
    tab.media_playback_progress_glow_color_btn.color_changed.connect(
        lambda color: (
            setattr(tab, '_media_progress_glow_color', color),
            tab._save_settings(),
        )
    )
    progress_glow_row.addWidget(tab.media_playback_progress_glow_color_btn)
    progress_glow_row.addStretch()
    seek_layout.addWidget(tab._media_progress_options_container)
    _update_media_progress_controls(tab)

    for toggle, body in (
        (provider_toggle, provider_body),
        (appearance_toggle, appearance_body),
        (artwork_toggle, artwork_body),
        (controls_toggle, controls_body),
        (seek_toggle, seek_body),
        (volume_toggle, volume_body),
    ):
        _finalize_bucket_body(toggle, body)

    media_layout.addWidget(tab._media_controls_container)
    tab.media_enabled.stateChanged.connect(lambda: _update_media_enabled_visibility(tab))
    _update_media_enabled_visibility(tab)

    return page


def load_media_settings(tab: "WidgetsTab", widgets: dict | None) -> None:
    """Load media widget settings from the widgets config dict."""

    def _apply_color_to_button(btn_attr: str, color_attr: str) -> None:
        btn = getattr(tab, btn_attr, None)
        color = getattr(tab, color_attr, None)
        if btn is not None and color is not None and hasattr(btn, "set_color"):
            try:
                btn.set_color(color)
            except Exception:
                logger.debug(
                    "[MEDIA_TAB] Failed to sync %s with %s", btn_attr, color_attr, exc_info=True
                )

    widgets = widgets or {}

    media_config = widgets.get('media', {}) if isinstance(widgets, dict) else {}
    tab.media_enabled.setChecked(tab._config_bool('media', media_config, 'enabled'))

    # Registered GSMTC provider.
    provider = preserve_provider_setting(
        tab._config_str('media', media_config, 'provider')
    )
    combo = getattr(tab, 'media_provider_combo', None)
    if combo is not None:
        for item_index in range(combo.count() - 1, -1, -1):
            if normalize_provider_id(combo.itemData(item_index)) is None:
                combo.removeItem(item_index)
        idx = combo.findData(provider)
        if idx < 0:
            combo.addItem(f"Unsupported ({provider})", provider)
            idx = combo.findData(provider)
        combo.setCurrentIndex(idx)

    media_pos = tab._config_str('media', media_config, 'position')
    index = tab.media_position.findText(media_pos)
    if index >= 0:
        tab.media_position.setCurrentIndex(index)

    tab.media_font_combo.setCurrentFont(QFont(tab._config_str('media', media_config, 'font_family')))
    tab.media_font_size.setValue(tab._config_int('media', media_config, 'font_size'))
    tab.media_margin.setValue(tab._config_int('media', media_config, 'margin'))
    tab.media_show_background.setChecked(tab._config_bool('media', media_config, 'show_background'))
    media_opacity_pct = int(round(tab._config_float('media', media_config, 'bg_opacity') * 100))
    tab.media_bg_opacity.setValue(media_opacity_pct)
    tab.media_bg_opacity_label.setText(f"{media_opacity_pct}%")

    tab._media_artwork_size = tab._config_int('media', media_config, 'artwork_size')
    tab.media_artwork_size.setValue(tab._media_artwork_size)
    tab.media_rounded_artwork.setChecked(tab._config_bool('media', media_config, 'rounded_artwork_border'))
    tab.media_show_header_frame.setChecked(tab._config_bool('media', media_config, 'show_header_frame'))
    tab.media_show_album.setChecked(tab._config_bool('media', media_config, 'show_album'))
    tab.media_show_playback_state.setChecked(
        tab._config_bool('media', media_config, 'show_playback_state')
    )
    tab.media_show_controls.setChecked(tab._config_bool('media', media_config, 'show_controls'))
    tab.media_playback_progress_enabled.setChecked(
        tab._config_bool('media', media_config, 'playback_progress_enabled')
    )
    tab.media_playback_progress_height.setValue(
        tab._config_int('media', media_config, 'playback_progress_height')
    )
    tab.media_playback_progress_shadow_enabled.setChecked(
        tab._config_bool('media', media_config, 'playback_progress_shadow_enabled')
    )
    tab.media_playback_progress_glow_enabled.setChecked(
        tab._config_bool('media', media_config, 'playback_progress_glow_enabled')
    )
    tab.media_spotify_volume_enabled.setChecked(
        tab._config_bool('media', media_config, 'spotify_volume_enabled')
    )
    _update_media_provider_controls(tab)
    tab.media_mute_button_enabled.setChecked(
        tab._config_bool('media', media_config, 'mute_button_enabled')
    )

    # Colors
    media_color_data = media_config.get('color', tab._widget_default('media', 'color'))
    tab._media_color = QColor(*media_color_data)
    media_bg_color_data = media_config.get('bg_color', tab._widget_default('media', 'bg_color'))
    try:
        tab._media_bg_color = QColor(*media_bg_color_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set media bg_color=%s", media_bg_color_data, exc_info=True)
        tab._media_bg_color = tab._color_from_default('media', 'bg_color')
    media_border_color_data = media_config.get('border_color', tab._widget_default('media', 'border_color'))
    try:
        tab._media_border_color = QColor(*media_border_color_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set media border_color=%s", media_border_color_data, exc_info=True)
        tab._media_border_color = tab._color_from_default('media', 'border_color')
    media_border_opacity_pct = int(round(tab._config_float('media', media_config, 'border_opacity') * 100))
    tab.media_border_opacity.setValue(media_border_opacity_pct)
    tab.media_border_opacity_label.setText(f"{media_border_opacity_pct}%")

    header_fill_data = media_config.get(
        'header_fill_color', tab._widget_default('media', 'header_fill_color')
    )
    tab._media_header_fill_color = QColor(*header_fill_data)
    header_text_data = media_config.get(
        'header_text_color', tab._widget_default('media', 'header_text_color')
    )
    tab._media_header_text_color = QColor(*header_text_data)
    header_border_data = media_config.get(
        'header_border_color', tab._widget_default('media', 'header_border_color')
    )
    tab._media_header_border_color = QColor(*header_border_data)

    volume_track_data = media_config.get(
        'spotify_volume_track_color',
        tab._widget_default('media', 'spotify_volume_track_color'),
    )
    try:
        tab._media_volume_track_color = QColor(*volume_track_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set volume_track_color=%s", volume_track_data, exc_info=True)
        tab._media_volume_track_color = tab._color_from_default('media', 'spotify_volume_track_color')
    volume_fill_data = media_config.get(
        'spotify_volume_fill_color',
        tab._widget_default('media', 'spotify_volume_fill_color'),
    )
    try:
        tab._media_volume_fill_color = QColor(*volume_fill_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set volume_fill_color=%s", volume_fill_data, exc_info=True)
        tab._media_volume_fill_color = tab._color_from_default('media', 'spotify_volume_fill_color')
    volume_border_data = media_config.get(
        'spotify_volume_border_color',
        tab._widget_default('media', 'spotify_volume_border_color'),
    )
    try:
        tab._media_volume_border_color = QColor(*volume_border_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set volume_border_color=%s", volume_border_data, exc_info=True)
        tab._media_volume_border_color = tab._color_from_default('media', 'spotify_volume_border_color')
    progress_track_data = media_config.get(
        'playback_progress_track_color',
        tab._widget_default('media', 'playback_progress_track_color'),
    )
    try:
        tab._media_progress_track_color = QColor(*progress_track_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set progress track color=%s", progress_track_data, exc_info=True)
        tab._media_progress_track_color = tab._color_from_default('media', 'playback_progress_track_color')
    progress_fill_data = media_config.get(
        'playback_progress_fill_color',
        tab._widget_default('media', 'playback_progress_fill_color'),
    )
    try:
        tab._media_progress_fill_color = QColor(*progress_fill_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set progress fill color=%s", progress_fill_data, exc_info=True)
        tab._media_progress_fill_color = tab._color_from_default('media', 'playback_progress_fill_color')
    progress_shadow_data = media_config.get(
        'playback_progress_shadow_color',
        tab._widget_default('media', 'playback_progress_shadow_color'),
    )
    try:
        tab._media_progress_shadow_color = QColor(*progress_shadow_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set progress shadow color=%s", progress_shadow_data, exc_info=True)
        tab._media_progress_shadow_color = tab._color_from_default('media', 'playback_progress_shadow_color')
    progress_glow_data = media_config.get(
        'playback_progress_glow_color',
        tab._widget_default('media', 'playback_progress_glow_color'),
    )
    try:
        tab._media_progress_glow_color = QColor(*progress_glow_data)
    except Exception:
        logger.debug("[MEDIA_TAB] Failed to set progress glow color=%s", progress_glow_data, exc_info=True)
        tab._media_progress_glow_color = tab._color_from_default('media', 'playback_progress_glow_color')
    _apply_color_to_button('media_color_btn', '_media_color')
    _apply_color_to_button('media_bg_color_btn', '_media_bg_color')
    _apply_color_to_button('media_border_color_btn', '_media_border_color')
    _apply_color_to_button('media_volume_track_color_btn', '_media_volume_track_color')
    _apply_color_to_button('media_volume_fill_color_btn', '_media_volume_fill_color')
    _apply_color_to_button('media_volume_border_color_btn', '_media_volume_border_color')
    tab.media_volume_outline_width.setValue(
        max(0.0, min(8.0, tab._config_float('media', media_config, 'spotify_volume_border_width_px')))
    )
    _apply_color_to_button('media_playback_progress_track_color_btn', '_media_progress_track_color')
    _apply_color_to_button('media_playback_progress_fill_color_btn', '_media_progress_fill_color')
    _apply_color_to_button('media_playback_progress_shadow_color_btn', '_media_progress_shadow_color')
    _apply_color_to_button('media_playback_progress_glow_color_btn', '_media_progress_glow_color')

    m_monitor_sel = media_config.get('monitor', tab._widget_default('media', 'monitor'))
    m_mon_text = tab._monitor_text_from_value('media', m_monitor_sel)
    midx = tab.media_monitor_combo.findText(m_mon_text)
    if midx >= 0:
        tab.media_monitor_combo.setCurrentIndex(midx)

    _update_media_bg_visibility(tab)
    _update_media_progress_controls(tab)
    _update_media_enabled_visibility(tab)


def save_media_settings(tab: WidgetsTab) -> dict:
    """Return media_config from current UI state."""
    _provider_combo = getattr(tab, 'media_provider_combo', None)
    _provider_default = tab._default_str('media', 'provider')
    _provider_val = _provider_combo.currentData() if _provider_combo is not None else _provider_default
    media_config = {
        'enabled': tab.media_enabled.isChecked(),
        'provider': _provider_val or _provider_default,
        'position': tab.media_position.currentText(),
        'font_family': tab.media_font_combo.currentFont().family(),
        'font_size': tab.media_font_size.value(),
        'margin': tab.media_margin.value(),
        'show_background': tab.media_show_background.isChecked(),
        'bg_opacity': tab.media_bg_opacity.value() / 100.0,
        'color': [tab._media_color.red(), tab._media_color.green(),
                  tab._media_color.blue(), tab._media_color.alpha()],
        'bg_color': [tab._media_bg_color.red(), tab._media_bg_color.green(),
                     tab._media_bg_color.blue(), tab._media_bg_color.alpha()],
        'border_color': [tab._media_border_color.red(), tab._media_border_color.green(),
                         tab._media_border_color.blue(), tab._media_border_color.alpha()],
        'border_opacity': tab.media_border_opacity.value() / 100.0,
        'header_fill_color': _qcolor_to_list(tab._media_header_fill_color),
        'header_text_color': _qcolor_to_list(tab._media_header_text_color),
        'header_border_color': _qcolor_to_list(tab._media_header_border_color),
        'spotify_volume_track_color': _qcolor_to_list(tab._media_volume_track_color),
        'spotify_volume_fill_color': [
            tab._media_volume_fill_color.red(),
            tab._media_volume_fill_color.green(),
            tab._media_volume_fill_color.blue(),
            tab._media_volume_fill_color.alpha(),
        ],
        'spotify_volume_border_color': _qcolor_to_list(tab._media_volume_border_color),
        'spotify_volume_border_width_px': tab.media_volume_outline_width.value(),
        'artwork_size': tab.media_artwork_size.value(),
        'rounded_artwork_border': tab.media_rounded_artwork.isChecked(),
        'show_header_frame': tab.media_show_header_frame.isChecked(),
        'show_album': tab.media_show_album.isChecked(),
        'show_playback_state': tab.media_show_playback_state.isChecked(),
        'show_controls': tab.media_show_controls.isChecked(),
        'playback_progress_enabled': tab.media_playback_progress_enabled.isChecked(),
        'playback_progress_height': tab.media_playback_progress_height.value(),
        'playback_progress_track_color': _qcolor_to_list(tab._media_progress_track_color),
        'playback_progress_fill_color': _qcolor_to_list(tab._media_progress_fill_color),
        'playback_progress_shadow_color': _qcolor_to_list(tab._media_progress_shadow_color),
        'playback_progress_shadow_enabled': tab.media_playback_progress_shadow_enabled.isChecked(),
        'playback_progress_glow_enabled': tab.media_playback_progress_glow_enabled.isChecked(),
        'playback_progress_glow_color': _qcolor_to_list(tab._media_progress_glow_color),
        'spotify_volume_enabled': tab.media_spotify_volume_enabled.isChecked(),
        'mute_button_enabled': tab.media_mute_button_enabled.isChecked(),
    }
    media_config['monitor'] = tab._monitor_value_from_combo('media', tab.media_monitor_combo)

    return media_config
