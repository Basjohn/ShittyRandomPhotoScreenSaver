"""Settings Dialog theme loading and QWidget QSS adapter.

The semantic Settings theme owns visual values. This module remains responsible
for translating the relevant values into the existing QWidget stylesheet while
preserving the current selector structure and geometry.
"""

from __future__ import annotations

from weakref import WeakSet

try:
    from shiboken6 import Shiboken
except ImportError:  # pragma: no cover - PySide runtime supplies shiboken6
    Shiboken = None

from core.logging.logger import get_logger
from core.settings.surface_borders import settings_borderless_only_corner_px, settings_corner_px
from ui.settings_theme_runtime import (
    get_active_settings_theme,
    subscribe_settings_theme,
)
from ui.settings_surface_composition import PLATE_STATE_STEP
from ui.settings_theme_spec import Rgba, SettingsThemeSpec
from ui.settings_theme_qss import render_qss_color, render_qss_rgba255
from ui.theme_semantics import contrast_ratio

logger = get_logger(__name__)

# Bucket header padding (vertical, horizontal): renderer geometry, read by this QSS and by
# BucketToggle's own label layout (ui/widgets/continuous_border.py).
BUCKET_PADDING = (3, 8)
BUCKET_LARGE_PADDING = (4, 12)

_THEMED_WIDGETS: WeakSet = WeakSet()


def _theme_rgba(theme: SettingsThemeSpec, token: str) -> str:
    """Render one semantic Settings colour as Qt's integer-alpha rgba syntax."""

    return render_qss_rgba255(theme.color(token))


def _theme_qss_color(theme: SettingsThemeSpec, token: str) -> str:
    """Render one semantic Settings colour without requiring opacity."""

    return render_qss_color(theme.color(token))


def _derived_rgba(theme: SettingsThemeSpec, name: str) -> str:
    """``_theme_rgba`` of a colour the composition derives (``ui/settings_surface_composition.py``)."""

    return render_qss_rgba255(theme.derived_color(name))


def _titlebar_button_border(theme: SettingsThemeSpec) -> str:
    border = theme.derived_color("titlebar.button.border")
    return f"1px solid {render_qss_rgba255(border)}" if border.a else "none"


def _titlebar_button_focus(theme: SettingsThemeSpec) -> str:
    """2 px; 3 where edge and strokes are one colour in the theme, so that its width alone has to show the focus."""
    edge, resting = theme.derived_color("titlebar.button.focus"), theme.derived_color("titlebar.button.border")
    alike = resting.a and contrast_ratio(*(Rgba(c.r, c.g, c.b) for c in (edge, resting))) < PLATE_STATE_STEP
    return f"{3 if alike else 2}px solid {render_qss_rgba255(edge)}"


def _theme_scaled_alpha(theme: SettingsThemeSpec, token: str, scale: float) -> str:
    """Render a semantic colour with bounded derived alpha for disabled chrome."""

    color = theme.color(token)
    alpha = max(0, min(255, int(round(color.a * float(scale)))))
    return f"rgba({color.r}, {color.g}, {color.b}, {alpha})"


def _build_base_structural_styles() -> str:
    """Render the small live structural base for the Settings shell.

    This deliberately contains no palette authority.  Caller-proof against the
    current Settings tree reduced the old monolith to a global fallback font and
    the typography/background structure still relied upon by plain QCheckBox
    instances plus the palette-free dialog-button-box ordering/margin.
    Component-specific structure remains with its owning renderer.
    """

    return """
                * {
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                }

                QCheckBox {
                    font-size: 14px;
                    background: transparent;
                }

                QDialogButtonBox {
                    button-layout: 1;
                    margin: 10px;
                }
    """


def _build_custom_styles(theme: SettingsThemeSpec) -> str:
    """Render the Settings-specific QSS for one resolved ThemeSpec."""

    # Preserve the existing QSS selector/geometry architecture. Semantic
    # visual values come from SettingsThemeSpec; selector, typography, spacing,
    # radii and control dimensions remain renderer-owned here.
    return """
                /* Settings Dialog Custom Styles
                   NOTE: Qt QSS rgba() alpha MUST be integer 0-255.
                   Float values (e.g. 0.8) are truncated to 0! */
                QDialog {
                    background-color: transparent;
                    border: none;
                }

                #dialogContainer {
                    background-color: %(dialog_glass)s;
                    border: none;
                }

                #customTitleBar {
                    background-color: %(titlebar_surface)s;
                }

                #titleBarLabel {
                    color: %(titlebar_text)s;
                    padding-left: 10px;
                    padding-top: 3px;
                }

                #titleBarButton, #titleBarCloseButton {
                    background-color: %(titlebar_button_surface)s;
                    color: %(titlebar_button_text)s;
                    border: %(titlebar_button_border)s;
                    border-radius: %(r_titlebar_button)s;
                    padding: 0px;
                    margin: 0px;
                    font-weight: bold;
                }

                #titleBarButton {
                    font-size: 16px;
                }

                #titleBarCloseButton {
                    font-size: 18px;
                }

                #titleBarButton:focus, #titleBarCloseButton:focus {
                    border: %(titlebar_button_focus)s;
                }

                #titleBarButton:hover {
                    background-color: %(titlebar_button_hover)s;
                    color: %(titlebar_button_hover_text)s;
                }

                #titleBarButton:pressed {
                    background-color: %(titlebar_button_pressed)s;
                    color: %(titlebar_button_pressed_text)s;
                }

                #titleBarCloseButton:hover {
                    background-color: %(titlebar_close_hover)s;
                    color: %(titlebar_close_hover_text)s;
                }

                #sidebar {
                    background-color: %(sidebar_surface)s;
                    border: 1.75px solid %(panel_border)s;
                    border-radius: %(r_sidebar)s;
                }

                #tabButton {
                    background-color: %(tab_surface)s;
                    color: %(tab_text)s;
                    text-align: left;
                    padding: 10px 20px;
                    margin: 3px 5px 5px 3px;
                    border-radius: %(r_tab)s;
                    border: 1.5px solid %(panel_border)s;
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                    font-weight: 600;
                    font-size: 15px;
                }

                #tabButton:hover {
                    background-color: %(tab_hover_surface)s;
                    color: %(tab_hover_text)s;
                    border: 1.5px solid %(panel_border)s;
                }

                #tabButton:checked {
                    background-color: %(tab_selected_surface)s;
                    color: %(tab_selected_text)s;
                    font-weight: 700;
                    border: 1.5px solid %(panel_border)s;
                }

                #tabButton:disabled {
                    background-color: %(tab_disabled_surface)s;
                    color: %(tab_disabled_text)s;
                    border: 1.5px solid %(tab_disabled_border)s;
                }

                /* Border painted seam-free by the owners (continuous_border.py). */
                #contentArea {
                    background-color: %(content_surface)s;
                    border: 1.75px solid transparent;
                    border-radius: %(r_content)s;
                    padding: 20px;
                }

                #contentArea > QWidget {
                    background: transparent;
                }

                /* Lists are OutlinedListWidget: the frame is painted as one
                   seam-free path (ui/widgets/continuous_border.py). */
                QListWidget {
                    background-color: %(list_surface)s;
                    color: %(list_text)s;
                    border: 2px solid transparent;
                    border-radius: %(r_list)s;
                    padding: 4px;
                }

                QListWidget::item:selected {
                    background-color: %(list_selected_surface)s;
                    color: %(list_text)s;
                    border-left: 3px solid %(list_selected_accent)s;
                    border-radius: %(r_row)s;
                    /* The accent line is the row's left border: it stays a straight line, so the left corners
                       are square while Borderless rounds the rest of the row. */
                    border-top-left-radius: 0px;
                    border-bottom-left-radius: 0px;
                }

                QListWidget::item:hover {
                    background-color: %(list_hover_surface)s;
                    border-radius: %(r_row)s;
                }

                /* Plain inputs need semantic text too; native placeholder
                   palettes can stay white after a light theme is selected. */
                QLineEdit, QAbstractSpinBox, QComboBox {
                    color: %(input_text)s;
                    placeholder-text-color: %(input_placeholder)s;
                }

                QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {
                    color: %(input_disabled_text)s;
                    placeholder-text-color: %(input_disabled_text)s;
                }

                QPushButton {
                    background-color: %(button_surface)s;
                    color: %(button_text)s;
                    border-radius: %(r_button)s;
                    padding: 7px 18px;
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                    font-weight: 500;
                    font-size: 14px;
                    border: 1.25px solid %(button_border)s;
                }

                QPushButton:hover {
                    background-color: %(button_hover_surface)s;
                    border: 1.25px solid %(button_border)s;
                }

                QPushButton:pressed {
                    background-color: %(button_pressed_surface)s;
                    border: 1.25px solid %(button_pressed_border)s;
                }

                QPushButton:disabled {
                    color: %(button_disabled_text)s;
                }

                QGroupBox {
                    background-color: %(group_surface)s;
                    border: 1px solid %(panel_border)s;
                    border-radius: %(r_group)s;
                    margin-top: 20px;
                    margin-bottom: 12px;
                    padding: 18px 24px 18px 24px;
                    color: %(group_text)s;
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                    font-weight: 800;
                }

                /* The title and the box it is drawn in end above the frame, which begins at QGroupBox's margin-top. Qt
                   leaves the border out wherever that box reaches, and the fill ran on there without it. */
                QGroupBox::title {
                    subcontrol-origin: margin;
                    subcontrol-position: top left;
                    padding: 0px 10px;
                    top: -4px;
                    color: %(group_title_text)s;
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                    font-weight: 800;
                    font-size: 15px;
                    letter-spacing: 0.5px;
                }

                QCheckBox {
                    color: %(checkbox_text)s;
                    spacing: 8px;
                }

                QCheckBox:disabled {
                    color: %(label_disabled_text)s;
                }

                QCheckBox::indicator {
                    width: 18px;
                    height: 18px;
                    background-color: %(checkbox_surface)s;
                    border-radius: 3px;
                    border-top: 1px solid %(checkbox_highlight_border)s;
                    border-left: 1px solid %(checkbox_highlight_border)s;
                    border-right: 2px solid %(checkbox_right_shadow_border)s;
                    border-bottom: 2px solid %(checkbox_bottom_shadow_border)s;
                }

                QCheckBox::indicator:checked {
                    background-color: %(checkbox_checked_surface)s;
                    border-top: 1px solid %(checkbox_checked_highlight_border)s;
                    border-left: 1px solid %(checkbox_checked_highlight_border)s;
                    border-right: 2px solid %(checkbox_checked_right_shadow_border)s;
                    border-bottom: 2px solid %(checkbox_checked_bottom_shadow_border)s;
                }

                /* Collapsible Settings buckets. Geometry remains renderer-owned;
                   ThemeSpec owns the palette. The border is painted seam-free by
                   BucketToggle (ui/widgets/continuous_border.py). */
                QToolButton[autoRaise="true"] {
                    background-color: %(bucket_closed_surface)s;
                    color: %(bucket_closed_text)s;
                    border: 1.5px solid transparent;
                    border-radius: %(r_bucket)s;
                    padding: %(bucket_padding)s;
                    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
                    font-size: 11px;
                    font-weight: 500;
                }
                /* Guided Setup feature buckets: a quarter larger than the norm. */
                QToolButton[autoRaise="true"][bucketSize="large"] {
                    padding: %(bucket_large_padding)s;
                    font-size: 15px;
                    border-radius: %(r_bucket_large)s;
                }
                QToolButton[autoRaise="true"]:hover {
                    background-color: %(bucket_closed_hover_surface)s;
                }
                QToolButton[autoRaise="true"]:checked {
                    background-color: %(bucket_open_surface)s;
                    color: %(bucket_open_text)s;
                }
                QToolButton[autoRaise="true"]:checked:hover {
                    background-color: %(bucket_open_hover_surface)s;
                }

                /* Tooltip geometry is renderer-owned; ThemeSpec owns its palette. */
                QToolTip {
                    background-color: %(tooltip_surface)s;
                    color: %(tooltip_text)s;
                    border: 1px solid %(tooltip_border)s;
                    border-radius: %(r_tooltip)s;
                    padding: 5px 10px;
                    font-size: 12px;
                }

                QLabel {
                    color: %(label_text)s;
                    background-color: rgba(0, 0, 0, 0);
                }

                QLabel:disabled {
                    color: %(label_disabled_text)s;
                }
    """ % {
        "dialog_glass": render_qss_rgba255(theme.window_surface()),
        "titlebar_surface": _theme_rgba(theme, "window.titlebar.surface"),
        "titlebar_text": _theme_rgba(theme, "window.titlebar.text"),
        "titlebar_button_surface": _derived_rgba(theme, "titlebar.button.surface"),
        "titlebar_button_border": _titlebar_button_border(theme),
        "titlebar_button_focus": _titlebar_button_focus(theme),
        "titlebar_button_text": _derived_rgba(theme, "titlebar.button.text"),
        "titlebar_button_hover": _derived_rgba(theme, "titlebar.button.hover"),
        "titlebar_button_hover_text": _derived_rgba(theme, "titlebar.button.hover_text"),
        "titlebar_button_pressed": _derived_rgba(theme, "titlebar.button.pressed"),
        "titlebar_button_pressed_text": _derived_rgba(theme, "titlebar.button.pressed_text"),
        "titlebar_close_hover": _derived_rgba(theme, "titlebar.button.close_hover"),
        "titlebar_close_hover_text": _derived_rgba(theme, "titlebar.button.close_hover_text"),
        "sidebar_surface": _theme_rgba(theme, "navigation.sidebar.surface"),
        "tab_surface": _theme_rgba(theme, "navigation.tab.surface"),
        "tab_text": _theme_rgba(theme, "navigation.tab.text"),
        "tab_hover_surface": _theme_rgba(
            theme,
            "navigation.tab.hover_surface",
        ),
        "tab_hover_text": _theme_rgba(theme, "navigation.tab.hover_text"),
        "tab_selected_surface": _theme_rgba(
            theme,
            "navigation.tab.selected_surface",
        ),
        "tab_selected_text": _theme_rgba(
            theme,
            "navigation.tab.selected_text",
        ),
        "tab_disabled_surface": _theme_scaled_alpha(
            theme, "navigation.tab.surface", 0.45
        ),
        "tab_disabled_text": _theme_rgba(theme, "text.disabled"),
        "tab_disabled_border": _theme_scaled_alpha(theme, "panel.border", 0.55),
        "content_surface": _theme_rgba(theme, "content.surface"),
        "group_surface": _theme_rgba(theme, "panel.group.surface"),
        "panel_border": _theme_rgba(theme, "panel.border"),
        "group_text": _theme_qss_color(theme, "panel.group.text"),
        "group_title_text": _theme_qss_color(theme, "panel.group.title_text"),
        "list_surface": _theme_rgba(theme, "control.list.surface"),
        "list_text": _theme_qss_color(theme, "control.list.text"),
        "list_border": _theme_rgba(theme, "control.list.border"),
        "list_selected_surface": _theme_rgba(
            theme,
            "control.list.selected_surface",
        ),
        "list_selected_accent": _theme_rgba(
            theme,
            "control.list.selected_accent",
        ),
        "list_hover_surface": _theme_rgba(
            theme,
            "control.list.hover_surface",
        ),
        "button_surface": _theme_rgba(theme, "control.button.surface"),
        "button_text": _theme_qss_color(theme, "control.button.text"),
        # A disabled button without a colour rule of its own (the standard OutlinedButton role, plain buttons, popup
        # buttons) takes the disabled action text the styled roles use, held at 3:1 by the theme's projection
        # (``ui.settings_surface_composition.DISABLED_TEXT_FLOOR``); before 7 Dec it kept the enabled colour.
        "button_disabled_text": _theme_qss_color(theme, "control.ghost_action.disabled_text"),
        "button_border": _theme_qss_color(theme, "control.button.border"),
        "button_hover_surface": _theme_rgba(
            theme,
            "control.button.hover_surface",
        ),
        "button_pressed_surface": _theme_rgba(
            theme,
            "control.button.pressed_surface",
        ),
        "button_pressed_border": _theme_rgba(
            theme,
            "control.button.pressed_border",
        ),
        "checkbox_text": _theme_qss_color(theme, "control.checkbox.text"),
        "checkbox_surface": _theme_rgba(
            theme,
            "control.checkbox.indicator.surface",
        ),
        "checkbox_highlight_border": _theme_rgba(
            theme,
            "control.checkbox.indicator.highlight_border",
        ),
        "checkbox_right_shadow_border": _theme_rgba(
            theme,
            "control.checkbox.indicator.right_shadow_border",
        ),
        "checkbox_bottom_shadow_border": _theme_rgba(
            theme,
            "control.checkbox.indicator.bottom_shadow_border",
        ),
        "checkbox_checked_surface": _theme_rgba(
            theme,
            "control.checkbox.checked.surface",
        ),
        "checkbox_checked_highlight_border": _theme_rgba(
            theme,
            "control.checkbox.checked.highlight_border",
        ),
        "checkbox_checked_right_shadow_border": _theme_rgba(
            theme,
            "control.checkbox.checked.right_shadow_border",
        ),
        "checkbox_checked_bottom_shadow_border": _theme_rgba(
            theme,
            "control.checkbox.checked.bottom_shadow_border",
        ),
        # Geometry shared with BucketToggle's own content layout.
        "bucket_padding": "%dpx %dpx" % BUCKET_PADDING,
        "bucket_large_padding": "%dpx %dpx" % BUCKET_LARGE_PADDING,
        "bucket_closed_surface": _theme_rgba(theme, "bucket.closed.surface"),
        "bucket_closed_text": _theme_rgba(theme, "bucket.closed.text"),
        "bucket_closed_border": _theme_rgba(theme, "bucket.closed.border"),
        "bucket_closed_hover_surface": _theme_rgba(
            theme, "bucket.closed.hover_surface"
        ),
        "bucket_closed_hover_border": _theme_rgba(
            theme, "bucket.closed.hover_border"
        ),
        "bucket_open_surface": _theme_rgba(theme, "bucket.open.surface"),
        "bucket_open_text": _theme_rgba(theme, "bucket.open.text"),
        "bucket_open_border": _theme_rgba(theme, "bucket.open.border"),
        "bucket_open_hover_surface": _theme_rgba(
            theme, "bucket.open.hover_surface"
        ),
        "tooltip_surface": _theme_rgba(theme, "tooltip.surface"),
        "tooltip_text": _theme_rgba(theme, "tooltip.text"),
        "tooltip_border": _theme_rgba(theme, "tooltip.border"),
        "label_text": _theme_qss_color(theme, "text.primary"),
        "label_disabled_text": _theme_qss_color(theme, "text.disabled"),
        "input_text": _theme_rgba(theme, "control.input.text"),
        "input_placeholder": _theme_scaled_alpha(theme, "control.input.text", 0.5),
        "input_disabled_text": _theme_rgba(theme, "control.input.disabled_text"),
        # Corners: Borderless Settings rounds them, from the one source (core.settings.surface_borders). The caps
        # are half the least height of the control (a stylesheet cannot clamp a radius itself).
        "r_titlebar_button": settings_corner_px(4, 10),
        "r_sidebar": settings_corner_px(8),
        "r_tab": settings_corner_px(6),
        "r_content": settings_corner_px(8),
        "r_list": settings_corner_px(8),
        "r_row": settings_borderless_only_corner_px(6),
        "r_button": settings_corner_px(8, 15),
        "r_group": settings_corner_px(18),
        "r_bucket": settings_corner_px(3, 10),
        "r_bucket_large": settings_corner_px(4, 12),
        "r_tooltip": settings_corner_px(4, 10),
    }


def _build_settings_root_stylesheet(theme: SettingsThemeSpec) -> str:
    """Return the complete Settings-root stylesheet from permanent owners."""

    from ui.theme_typography import settings_typography_qss
    return settings_typography_qss(_build_base_structural_styles() + _build_custom_styles(theme), theme)


def _is_live_qobject(widget) -> bool:
    """Return whether a PySide wrapper still owns a live C++ QObject.

    ``WeakSet`` only tracks Python-wrapper lifetime. PySide can keep that wrapper
    alive briefly after Qt has already deleted the underlying ``SettingsDialog``.
    Theme activation is transactional, so a stale wrapper must be removed before
    it can abort an otherwise-valid live theme change.
    """

    if widget is None:
        return False
    if Shiboken is None:
        return True
    try:
        return bool(Shiboken.isValid(widget))
    except RuntimeError:
        return False


def _apply_theme_to_widget(widget, theme: SettingsThemeSpec) -> bool:
    """Apply one resolved theme to a registered Settings root."""

    if not _is_live_qobject(widget):
        return False

    sheet = _build_settings_root_stylesheet(theme)
    if widget.styleSheet() != sheet:            # the same one would restyle the whole window for nothing
        widget.setStyleSheet(sheet)
    from ui.theme_typography import apply_settings_typography, apply_settings_tooltip_typography
    apply_settings_typography(widget, theme)
    apply_settings_tooltip_typography(theme)
    logger.debug("Theme loaded successfully: %s", theme.name)
    return True


def _refresh_registered_widgets(theme: SettingsThemeSpec) -> None:
    """Re-render every live Settings root after an active-theme change.

    Dead PySide wrappers are pruned as an ownership cleanup, not treated as a
    renderer failure. A RuntimeError from a still-valid QWidget remains fatal so
    the runtime transaction can correctly roll the theme back.
    """

    for widget in tuple(_THEMED_WIDGETS):
        if not _is_live_qobject(widget):
            _THEMED_WIDGETS.discard(widget)
            continue
        try:
            _apply_theme_to_widget(widget, theme)
        except RuntimeError:
            if not _is_live_qobject(widget):
                _THEMED_WIDGETS.discard(widget)
                continue
            raise


def load_theme(widget) -> None:
    """Register a Settings root and apply the currently active ThemeSpec."""

    try:
        _THEMED_WIDGETS.add(widget)
        _apply_theme_to_widget(widget, get_active_settings_theme())
    except Exception as e:
        logger.exception(f"Failed to load theme: {e}")


# Keep the subscription module-level and stable; the runtime authority retains
# this renderer callback for the process lifetime.
_THEME_UNSUBSCRIBE = subscribe_settings_theme(_refresh_registered_widgets)
