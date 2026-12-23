"""Shared QSS styles and widgets for settings dialog tabs.

Centralises repeated styling blocks and common widgets so individual tabs
don't duplicate them.
"""
import re
import weakref
import zlib
from typing import Callable

try:
    import shiboken6

    Shiboken = shiboken6.Shiboken
except Exception:  # pragma: no cover - PySide test/import fallback
    Shiboken = None  # type: ignore[assignment]

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Signal, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QGridLayout,
    QLabel,
    QSlider,
    QToolButton,
    QSizePolicy,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QStyle,
    QStyleOptionSlider,
)

from ui.settings_theme_runtime import (
    get_active_settings_theme,
    subscribe_settings_theme,
)
from ui.settings_theme_spec import SettingsThemeSpec
from ui.settings_theme_qss import render_qss_color, render_qss_rgba255

from ui.font_registration import ensure_custom_fonts

_LIVE_GROUP_BOXES: weakref.WeakSet = weakref.WeakSet()
_LIVE_RECOMMENDED_SLIDERS: weakref.WeakSet = weakref.WeakSet()
_LIVE_STYLED_LABELS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_LIVE_STYLE_BUNDLES: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_LIVE_BUCKET_TOGGLES: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


_SETTINGS_THEME = get_active_settings_theme()

_THEME_QSS_TOKEN_RE = re.compile(
    r"@@(?P<mode>fieldradius|solid|color|rgba|rgba255|gradient|radius):(?P<token>[a-zA-Z0-9_.:-]+)@@"
)


def wrapped_tooltip(text: str) -> str:
    """A long tooltip as rich text, so Qt wraps it to a readable block instead of one line that runs off the
    display (a plain-text tooltip never wraps)."""
    import html
    return f"<p style='white-space: normal;'>{html.escape(text)}</p>"


def _corner(radius: float, cap: float | None = None) -> str:
    """A corner radius in QSS (``8px``): unchanged bordered, rounder when Borderless Settings is on (one source:
    ``core.settings.surface_borders``). ``cap`` is half the surface's least height, which QSS cannot clamp."""
    from core.settings.surface_borders import settings_corner_px
    return settings_corner_px(radius, cap)


def _theme_qcolor(
    token: str,
    theme: SettingsThemeSpec | None = None,
) -> QColor:
    """Return one semantic theme colour as QColor for custom painters."""

    resolved_theme = theme or _SETTINGS_THEME
    value = resolved_theme.color(token)
    return QColor(*value.as_tuple())


def _theme_qss_color(token: str) -> str:
    """Render a semantic QSS colour without imposing an opacity restriction."""

    return render_qss_color(_SETTINGS_THEME.color(token))


def _unit_alpha_text(alpha: int) -> str:
    """Preserve familiar QSS alpha spellings without losing arbitrary 8-bit values."""

    # Existing shared_styles.py commonly used compact unit alpha values such as
    # 0.95, 0.45 and 0.6. Prefer that spelling when it round-trips to the exact
    # 8-bit alpha; otherwise retain precision for future user-authored themes.
    unit = alpha / 255.0
    compact = round(unit, 2)
    if int(compact * 255.0 + 0.5) == alpha:
        text = f"{compact:.2f}".rstrip("0").rstrip(".")
        return text if "." in text else f"{text}.0"
    return f"{unit:.6f}".rstrip("0").rstrip(".")


def _theme_rgba(token: str) -> str:
    """Render a semantic colour using the normalized-alpha QSS form."""

    value = _SETTINGS_THEME.color(token)
    return (
        f"rgba({value.r}, {value.g}, {value.b}, "
        f"{_unit_alpha_text(value.a)})"
    )


def _theme_rgba255(token: str) -> str:
    """Render a semantic colour using Qt's integer-alpha QSS form."""

    return render_qss_rgba255(_SETTINGS_THEME.color(token))


def _theme_gradient(token: str, theme: SettingsThemeSpec | None = None) -> str:
    """Render only gradient stops; direction and geometry remain component-owned."""

    parts: list[str] = []
    for stop in (theme or _SETTINGS_THEME).gradient(token).stops:
        position = f"{stop.position:g}"
        color = stop.color
        if color.a == 255:
            rendered = f"#{color.r:02x}{color.g:02x}{color.b:02x}"
        else:
            rendered = (
                f"rgba({color.r}, {color.g}, {color.b}, "
                f"{_unit_alpha_text(color.a)})"
            )
        parts.append(f"stop:{position} {rendered}")
    return ",\n        ".join(parts)


# The corner radius each field style sheet draws, by kind. The cast shadow of a field is cut to the same number
# (``field_radius_px``), so a field and its cast always have the same corners. They were written twice before
# (literals here, "fields are pills" in the cast), and the cast's corners disagreed with the field's (5 Dec).
FIELD_RADIUS_PX = {
    "spin": 20, "line": 20, "theme_filter": 14,
    "combo": 18, "combo.regular": 20, "combo.compact": 17,
}


def field_radius_px(widget) -> float | None:
    """The radius the shared style sheets draw ``widget``'s body with, or None for a widget they do not style."""
    from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit
    if isinstance(widget, QComboBox):
        if widget.property("customCombo") is not True:
            return None
        return float(FIELD_RADIUS_PX.get(f"combo.{widget.property('comboSize')}", FIELD_RADIUS_PX["combo"]))
    if isinstance(widget, QAbstractSpinBox):
        return float(FIELD_RADIUS_PX["spin"])
    if isinstance(widget, QLineEdit):
        return float(FIELD_RADIUS_PX["theme_filter" if widget.objectName() == "themeFilterInput" else "line"])
    return None


def _theme_qss(template: str, *, theme: SettingsThemeSpec | None = None) -> str:
    """Resolve semantic colour placeholders while leaving QSS structure untouched."""

    def replace(match: re.Match[str]) -> str:
        mode = match.group("mode")
        token = match.group("token")
        if mode == "color":
            return render_qss_color(theme.color(token)) if theme is not None else _theme_qss_color(token)
        if mode == "rgba":
            if theme is None:
                return _theme_rgba(token)
            value = theme.color(token)
            return f"rgba({value.r}, {value.g}, {value.b}, {_unit_alpha_text(value.a)})"
        if mode == "rgba255":
            return render_qss_rgba255(theme.color(token)) if theme is not None else _theme_rgba255(token)
        if mode == "fieldradius":     # ``@@fieldradius:combo.regular@@``: the one source, FIELD_RADIUS_PX
            return f"{FIELD_RADIUS_PX[token]}px"
        if mode == "solid":           # the colour itself, fully opaque
            value = theme.color(token) if theme is not None else _SETTINGS_THEME.color(token)
            return f"rgb({value.r}, {value.g}, {value.b})"
        if mode == "gradient":
            return _theme_gradient(token, theme)
        if mode == "radius":          # ``@@radius:14@@`` or ``@@radius:8:14@@`` (radius, then its cap)
            radius, _, cap = token.partition(":")
            return _corner(float(radius), float(cap) if cap else None)
        raise AssertionError(f"Unhandled theme QSS mode: {mode}")

    resolved = _THEME_QSS_TOKEN_RE.sub(replace, template)
    if "@@" in resolved:
        raise ValueError("Unresolved Settings theme QSS placeholder")
    return resolved




FORM_LABEL_HEIGHT = 34
#: The label column of every form row. The longest label, "Text Shadow Extra Offset:", takes 168 px in the wider
#: letters of the light themes; a label that does not fit wraps and makes its row taller than its neighbours.
LABEL_WIDTH = 170
#: Between two rows of a bucket or a box: one value for every page.
BUCKET_ROW_SPACING = 4
#: Between the bucket headers of one level, on every level: unlike rows they bring no air of their own.
BUCKET_HEADER_SPACING = 12
#: What a row keeps above and below its controls, which cast their shadows there.
ROW_MARGIN = 8
#: The first half of a pair (``add_pair_row``): what the deepest bucket of the narrowest window leaves for one of two.
#: Every fixed drop-down and every spin box with its unit fits behind a label in it; a font box grows with the family it
#: shows up to that place (``add_font_row``).
PAIR_FIRST_WIDTH = 400
PAIR_SPACING = 12
#: What a box needs free to its right for the shadow it casts there; the edge of its row cuts the rest.
FIELD_SHADOW_ROOM = 6
#: What is left for a field, and its shadow, behind a label in the first half.
PAIR_FIELD_WIDTH = PAIR_FIRST_WIDTH - LABEL_WIDTH - 12 - FIELD_SHADOW_ROOM
#: One of three columns of check boxes (``add_check_columns``) in the same space.
CHECK_COLUMN_WIDTH = 257
#: Inside a page's box (``fit_group_layout``): left, top, right, bottom.
GROUP_MARGINS = (9, 12, 9, 12)

_last_moved_slider: weakref.ref | None = None


def _is_live_qobject(obj) -> bool:
    """Return whether a PySide wrapper still owns a live C++ QObject."""

    if obj is None:
        return False
    if Shiboken is None:
        return True
    try:
        return bool(Shiboken.isValid(obj))
    except RuntimeError:
        return False


def _build_form_label_style() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 600;"
        "font-size: 14px;"
        "letter-spacing: 0.4px;"
        f"color: {_theme_qss_color('text.primary')};"
        f"min-height: {FORM_LABEL_HEIGHT}px;"
        "line-height: 34px;"
        "padding-top: 0px;"
        "padding-bottom: 1px;"
        "margin-top: -1px;"
        "margin-bottom: 0px;"
        "qproperty-alignment: AlignVCenter;"
        "qproperty-indent: 0;"   # the words start where the controls start, not half an x further in
    )


FORM_LABEL_STYLE = _build_form_label_style()

def _build_form_row_label_style() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 500;"
        "font-size: 14px;"
        "letter-spacing: 0.35px;"
        f"color: {_theme_qss_color('text.primary')};"
        f"min-height: {FORM_LABEL_HEIGHT}px;"
        "line-height: 34px;"
        "padding-top: 0px;"
        "padding-bottom: 1px;"
        "margin-top: -1px;"
        "margin-bottom: 0px;"
        "qproperty-alignment: AlignVCenter;"
        "qproperty-indent: 0;"   # the words start where the controls start, not half an x further in
    )


FORM_ROW_LABEL_STYLE = _build_form_row_label_style()

def _build_form_label_style_disabled() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 600;"
        "font-size: 14px;"
        "letter-spacing: 0.35px;"
        f"color: {_theme_qss_color('text.disabled')};"
        f"min-height: {FORM_LABEL_HEIGHT}px;"
        "line-height: 34px;"
        "padding-top: 0px;"
        "padding-bottom: 1px;"
        "margin-top: -1px;"
        "margin-bottom: 0px;"
        "qproperty-alignment: AlignVCenter;"
        "qproperty-indent: 0;"   # the words start where the controls start, not half an x further in
    )


FORM_LABEL_STYLE_DISABLED = _build_form_label_style_disabled()

def _build_form_row_label_style_disabled() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 500;"
        "font-size: 14px;"
        "letter-spacing: 0.35px;"
        f"color: {_theme_qss_color('text.disabled')};"
        f"min-height: {FORM_LABEL_HEIGHT}px;"
        "line-height: 34px;"
        "padding-top: 0px;"
        "padding-bottom: 1px;"
        "margin-top: -1px;"
        "margin-bottom: 0px;"
        "qproperty-alignment: AlignVCenter;"
        "qproperty-indent: 0;"   # the words start where the controls start, not half an x further in
    )


FORM_ROW_LABEL_STYLE_DISABLED = _build_form_row_label_style_disabled()


_SHARED_LABEL_STYLE_ROLES = (
    "FORM_LABEL_STYLE",
    "FORM_ROW_LABEL_STYLE",
    "FORM_LABEL_STYLE_DISABLED",
    "FORM_ROW_LABEL_STYLE_DISABLED",
    "PAGE_TITLE_STYLE",
    "SECTION_HEADING_STYLE",
    "SECTION_HEADING_STYLE_DISABLED",
    "INFO_LABEL_STYLE",
    "INFO_LABEL_EMPHASIS_STYLE",
    "LIST_HEADING_STYLE",
    "ADV_HELPER_LABEL_STYLE",
    "INFO_LABEL_STYLE_DISABLED",
    "ACCESSIBILITY_TITLE_STYLE",
    "ACCESSIBILITY_DESC_STYLE",
    "ACCESSIBILITY_SECTION_DESC_STYLE",
)


_ANNOTATION_LABEL_STYLE_ROLES = frozenset((
    "INFO_LABEL_STYLE", "INFO_LABEL_EMPHASIS_STYLE", "INFO_LABEL_STYLE_DISABLED", "ADV_HELPER_LABEL_STYLE",
    "ACCESSIBILITY_DESC_STYLE", "ACCESSIBILITY_SECTION_DESC_STYLE",
))


def mark_label_annotation(label: QLabel, annotation: bool = True) -> None:
    """Keep explanatory/status copy out of the Settings control hierarchy.

    This semantic marker changes neither the label's style nor its geometry.
    Status owners with a contextual colour can use it independently of QSS.
    """
    label.setProperty("settingsAnnotation", bool(annotation))


def _shared_label_style_role(style_sheet: str) -> str | None:
    """Identify a current shared label style when the mapping is unambiguous."""

    matches = [
        name
        for name in _SHARED_LABEL_STYLE_ROLES
        if globals().get(name) == style_sheet
    ]
    return matches[0] if len(matches) == 1 else None


def _remember_live_label(label: QLabel, role: str | None) -> None:
    """Track only labels whose full style is owned by shared_styles.py."""

    mark_label_annotation(label, role in _ANNOTATION_LABEL_STYLE_ROLES)
    if role is None:
        _LIVE_STYLED_LABELS.pop(label, None)
        return
    _LIVE_STYLED_LABELS[label] = role


def apply_shared_label_style(label: QLabel, role: str) -> None:
    """Apply and live-bind one shared label style without changing geometry."""

    style_sheet = globals().get(role)
    if not isinstance(style_sheet, str) or role not in _SHARED_LABEL_STYLE_ROLES:
        raise KeyError(f"Unknown shared label style role: {role!r}")
    label.setStyleSheet(style_sheet)
    _remember_live_label(label, role)


class LinkNote(QLabel):
    """A note with a link in it. The link takes the theme's text colour: Qt's own is a dark grey nobody can read on a dark
    theme, and no style sheet reaches it."""

    def event(self, event) -> bool:  # type: ignore[override]
        handled = super().event(event)
        if event.type() in (QEvent.Type.Polish, QEvent.Type.StyleChange):
            palette, colour = self.palette(), _theme_qcolor("text.primary")
            if palette.color(QPalette.ColorRole.Link) != colour:
                palette.setColor(QPalette.ColorRole.Link, colour)
                self.setPalette(palette)
        return handled


def _render_shared_style_bundle(
    base_style: str,
    style_roles: tuple[str, ...],
    trailing_style: str | Callable[[], str] = "",
) -> str:
    """Compose current shared roles between stable local prefix/suffix QSS (the suffix may be a callable, called at
    every render, for a local override that follows a live setting such as the borderless corner)."""

    parts = [base_style]
    for role in style_roles:
        style_sheet = globals().get(role)
        if not isinstance(style_sheet, str):
            raise KeyError(f"Unknown shared style role: {role!r}")
        parts.append(style_sheet)
    parts.append(trailing_style() if callable(trailing_style) else trailing_style)
    return "".join(parts)


def bind_shared_styles(
    widget: QWidget,
    *style_roles: str,
    base_style: str | None = None,
    trailing_style: str | Callable[[], str] = "",
) -> None:
    """Apply shared style roles and keep the same widget bundle live.

    ``base_style`` defaults to the widget's stylesheet before the first shared
    bundle is attached. ``trailing_style`` is reapplied after the live shared
    roles so deliberate local overrides keep their historical precedence.
    Rebinding the same widget reuses the original base and cannot accumulate
    duplicate QSS. A callable ``trailing_style`` alone (no roles) is a local
    style that follows the theme, rendered again at every theme change.
    """

    if not style_roles and not callable(trailing_style):
        raise ValueError("At least one shared style role (or a callable trailing style) is required")
    existing = _LIVE_STYLE_BUNDLES.get(widget)
    if base_style is None:
        resolved_base = existing[0] if existing is not None else widget.styleSheet()
    else:
        resolved_base = str(base_style)
    roles = tuple(style_roles)
    resolved_trailing = trailing_style if callable(trailing_style) else str(trailing_style)
    rendered = _render_shared_style_bundle(
        resolved_base,
        roles,
        resolved_trailing,
    )
    _LIVE_STYLE_BUNDLES[widget] = (
        resolved_base,
        roles,
        resolved_trailing,
    )
    widget.setStyleSheet(rendered)


def apply_section_heading_style(
    label: QLabel,
    *,
    disabled: bool = False,
    style: str | None = None,
    height: int | None = None,
    lock_height: bool = True,
) -> None:
    """Normalize section heading labels so they align with adjacent controls."""

    ensure_custom_fonts()
    if style is None:
        style_role = (
            "FORM_LABEL_STYLE_DISABLED" if disabled else "FORM_LABEL_STYLE"
        )
        style_sheet = globals()[style_role]
    else:
        style_sheet = style
        style_role = _shared_label_style_role(style_sheet)
    label.setStyleSheet(style_sheet)
    _remember_live_label(label, style_role)
    target_height = height if height is not None else FORM_LABEL_HEIGHT
    if lock_height:
        label.setFixedHeight(target_height)
        label.setWordWrap(False)
        label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    else:
        label.setMinimumHeight(target_height)
        label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        label.setWordWrap(True)
    label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)


def create_section_label(
    text: str,
    width: int | None = None,
    *,
    disabled: bool = False,
    style: str | None = None,
    height: int | None = None,
    lock_height: bool = True,
) -> QLabel:
    label = QLabel(text)
    if width is not None:
        label.setFixedWidth(width)
    apply_section_heading_style(
        label,
        disabled=disabled,
        style=style,
        height=height,
        lock_height=lock_height,
    )
    return label


def add_section_label(
    layout,
    text: str,
    width: int | None = None,
    *,
    disabled: bool = False,
    style: str | None = None,
    height: int | None = None,
    wrap: bool = True,
) -> QLabel:
    if style is None:
        style = FORM_ROW_LABEL_STYLE_DISABLED if disabled else FORM_ROW_LABEL_STYLE
    label = create_section_label(
        text,
        width,
        disabled=disabled,
        style=style,
        height=height,
        lock_height=not wrap,
    )
    layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignVCenter)
    return label


def add_aligned_row_widget(
    parent_layout: QVBoxLayout,
    label_text: str,
    *,
    wrap: bool = True,
    margins: tuple[int, int, int, int] = (0, ROW_MARGIN, 0, ROW_MARGIN),
    spacing: int = 12,
    content_margins: tuple[int, int, int, int] = (0, 0, 0, 0),
    content_spacing: int = 12,
) -> tuple[QWidget, QHBoxLayout, QLabel]:
    """Add a form row widget with shared spacing + wrap-aware label."""

    row_widget = QWidget()
    row_layout = QHBoxLayout(row_widget)
    row_layout.setContentsMargins(*margins)
    row_layout.setSpacing(spacing)
    label = add_section_label(row_layout, label_text, LABEL_WIDTH, wrap=wrap)
    content_layout = QHBoxLayout()
    content_layout.setContentsMargins(*content_margins)
    content_layout.setSpacing(content_spacing)
    row_layout.addLayout(content_layout, 1)
    parent_layout.addWidget(row_widget)
    return row_widget, content_layout, label


def add_aligned_row(
    parent_layout: QVBoxLayout,
    label_text: str,
    *,
    wrap: bool = True,
    margins: tuple[int, int, int, int] = (0, ROW_MARGIN, 0, ROW_MARGIN),
    spacing: int = 12,
    content_margins: tuple[int, int, int, int] = (0, 0, 0, 0),
    content_spacing: int = 12,
) -> tuple[QHBoxLayout, QLabel]:
    """Convenience wrapper returning just the content row + label."""

    _, content_layout, label = add_aligned_row_widget(
        parent_layout,
        label_text,
        wrap=wrap,
        margins=margins,
        spacing=spacing,
        content_margins=content_margins,
        content_spacing=content_spacing,
    )
    return content_layout, label


def add_pair_row(parent_layout: QVBoxLayout) -> tuple[QVBoxLayout, QVBoxLayout]:
    """Two settings one sets together, side by side: rows go into the two halves as they would into ``parent_layout``.

    The second half starts at the same distance from the first on every page and in every window (``PAIR_FIRST_WIDTH``):
    in a wide window the two stay together instead of drifting apart. A hidden half keeps its place empty, so its
    partner never moves; with both hidden the row takes no height. ``settingsPairHalf`` tells the spin box columns
    (``ui/settings_control_columns.py``) that a half is part of a row."""
    pair = QGridLayout()
    pair.setContentsMargins(0, 0, 0, 0)
    pair.setSpacing(0)                    # a grid drops the space beside an empty column: the first half keeps it
    pair.setColumnMinimumWidth(0, PAIR_FIRST_WIDTH + PAIR_SPACING)
    pair.setColumnStretch(1, 1)
    parent_layout.addLayout(pair)
    halves = []
    for column in (0, 1):
        half = QVBoxLayout()
        # A field as wide as the half (a light theme's wider letters) casts its shadow into the space between the two.
        half.setContentsMargins(0, 0, 0 if column else PAIR_SPACING - FIELD_SHADOW_ROOM, 0)
        half.setSpacing(0)
        half.setProperty("settingsPairHalf", True)
        pair.addLayout(half, 0, column)
        halves.append(half)
    return halves[0], halves[1]


def add_check_columns(parent_layout: QVBoxLayout, columns: int = 2) -> QGridLayout:
    """A list of check boxes in columns, filled row by row with plain ``addWidget``.

    Two columns stand where a pair's halves stand; three share the narrowest page's width."""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(PAIR_SPACING)
    grid.setVerticalSpacing(BUCKET_ROW_SPACING)
    grid.setDefaultPositioning(columns, Qt.Orientation.Horizontal)
    width = PAIR_FIRST_WIDTH if columns == 2 else CHECK_COLUMN_WIDTH
    for column in range(columns - 1):
        grid.setColumnMinimumWidth(column, width)
    grid.setColumnStretch(columns - 1, 1)
    parent_layout.addLayout(grid)
    return grid


def add_switch_row(parent_layout: QVBoxLayout, check: QCheckBox) -> QHBoxLayout:
    """A switch and how much of it on one row: ``check`` stands where a row's label stands, the returned layout takes
    the slider or box behind it."""
    row_widget = QWidget()
    row = QHBoxLayout(row_widget)
    row.setContentsMargins(0, ROW_MARGIN, 0, ROW_MARGIN)
    row.setSpacing(12)
    check.setMinimumWidth(LABEL_WIDTH)
    row.addWidget(check)
    content = QHBoxLayout()
    content.setContentsMargins(0, 0, 0, 0)
    content.setSpacing(12)
    row.addLayout(content, 1)
    parent_layout.addWidget(row_widget)
    return content


def add_colour_strength_row(parent_layout: QVBoxLayout, name: str, swatch: QWidget, strength: QWidget, value: QWidget,
                            *, strength_name: str = "Opacity") -> QWidget:
    """A colour and how much of it on one row, which is returned. The label names the thing once; a screen reader
    hears which is which."""
    row_widget, row, _label = add_aligned_row_widget(parent_layout, f"{name}:")
    swatch.setAccessibleName(f"{name} Colour")
    strength.setAccessibleName(f"{name} {strength_name}")
    for widget in (swatch, strength, value):
        row.addWidget(widget)
    return row_widget


def end_with_column(field: QWidget) -> None:
    """A text field that ends where the boxes of its column end (``ui/settings_control_columns.py``)."""
    field.setProperty("settingsEndsWithColumn", True)
    field.setFixedWidth(PAIR_FIELD_WIDTH)


def add_font_row(parent_layout: QVBoxLayout, family: QWidget, size: QWidget) -> None:
    """A font as a pair: which one, then how large. A family name longer than the first half is shortened in its box
    (the tooltip says it whole), so that no family moves what stands beside it."""
    family.setAccessibleName("Font")
    size.setAccessibleName("Font Size")
    family.keep_within(PAIR_FIELD_WIDTH)
    for half, words, control in zip(add_pair_row(parent_layout), ("Font:", "Size:"), (family, size)):
        row, _label = add_aligned_row(half, words)
        row.addWidget(control)
        row.addStretch()


#: How far under a row's controls its note begins: just below the shadow they cast.
NOTE_GAP = 4
#: Before a section button that follows plain rows, on top of the space between rows.
SECTION_GAP = 8


class NotedRow(QVBoxLayout):
    """A row and its note, which reaches into the space the row leaves below its controls. The controls' shadows need that
    space, so it cannot shrink."""

    def setGeometry(self, rect) -> None:  # type: ignore[override]
        super().setGeometry(rect)
        row, note = self.itemAt(0), self.itemAt(1)
        place = note.geometry()
        place.moveTop(row.geometry().bottom() + 1 - (ROW_MARGIN - NOTE_GAP))
        note.setGeometry(place)


def add_row_note(parent_layout: QVBoxLayout, note: QLabel) -> None:
    """``note`` on its own line right under the row above, from the control's left edge, wrapped: words that come and go
    ("Conflicts with ...") belong to that row and never widen the page. Call it when the row is complete. While the note is
    hidden nothing changes."""
    row = parent_layout.takeAt(parent_layout.count() - 1)
    noted = NotedRow()
    noted.setContentsMargins(0, 0, 0, 0)
    noted.setSpacing(0)
    if row.widget() is not None:
        noted.addWidget(row.widget())
    else:
        noted.addLayout(row.layout())
    line = QHBoxLayout()
    line.setContentsMargins(LABEL_WIDTH + 12, 0, 0, 0)
    note.setWordWrap(True)
    note.hide()
    line.addWidget(note)
    noted.addLayout(line)
    parent_layout.addLayout(noted)


def fit_group_layout(layout: QVBoxLayout, *, spacing: int = BUCKET_HEADER_SPACING) -> QVBoxLayout:
    """The one inner margin of a page's box, so that nothing jumps when the pill above changes. ``spacing`` is that of
    a box of buckets; a box of plain rows takes ``BUCKET_ROW_SPACING``."""
    layout.setContentsMargins(*GROUP_MARGINS)
    layout.setSpacing(spacing)
    return layout


def fit_nested_rows(layout: QVBoxLayout) -> QVBoxLayout:
    """Rows inside a host that only shows and hides them: the same distances as the rows around it."""
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(BUCKET_ROW_SPACING)
    return layout


def create_inline_label(
    text: str,
    *,
    alignment: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft
    | Qt.AlignmentFlag.AlignVCenter,
    minimum_width: int | None = None,
) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(FORM_ROW_LABEL_STYLE)
    _remember_live_label(label, "FORM_ROW_LABEL_STYLE")
    if minimum_width is not None:
        label.setMinimumWidth(minimum_width)
    label.setAlignment(alignment)
    return label


class NoWheelSlider(QSlider):
    """Slider that ignores wheel changes and exposes a release-time commit signal.

    ``valueChanged`` remains the live presentation signal for labels/previews.
    ``valueCommitted`` is the persistence boundary: a mouse drag emits once when
    released, while discrete non-drag changes (keyboard/programmatic) emit once
    per accepted value change.  This keeps persistence out of the hot drag path
    without adding a timer/poller or changing SettingsManager semantics.

    The slider also tracks the most-recently-moved instance via a module-level
    weakref so the QSS ``QSlider[lastMoved="true"]`` selector highlights its
    handle.
    """

    valueCommitted = Signal(int)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._commit_drag_active = False
        self._commit_drag_changed = False
        self.setProperty("lastMoved", False)
        self.sliderPressed.connect(self._begin_commit_drag)
        self.sliderReleased.connect(self._finish_commit_drag)
        self.sliderPressed.connect(self._mark_last_moved)
        self.valueChanged.connect(self._observe_commit_value)
        self.valueChanged.connect(self._mark_last_moved)
        self.destroyed.connect(self._clear_last_moved_ref)

    def _begin_commit_drag(self) -> None:
        self._commit_drag_active = True
        self._commit_drag_changed = False

    def _observe_commit_value(self, value: int) -> None:
        if self._commit_drag_active or self.isSliderDown():
            self._commit_drag_changed = True
            return
        self.valueCommitted.emit(int(value))

    def _finish_commit_drag(self) -> None:
        changed = self._commit_drag_changed
        self._commit_drag_active = False
        self._commit_drag_changed = False
        if changed:
            self.valueCommitted.emit(int(self.value()))

    def _clear_last_moved_ref(self, *_args) -> None:
        global _last_moved_slider
        if _last_moved_slider is not None and _last_moved_slider() is self:
            _last_moved_slider = None

    @staticmethod
    def _set_last_moved_state(slider: "NoWheelSlider", value: bool) -> None:
        if not _is_live_qobject(slider):
            return
        slider.setProperty("lastMoved", value)
        slider.style().unpolish(slider)
        slider.style().polish(slider)

    def _mark_last_moved(self, *_args) -> None:
        mark_last_moved_control(self)

    def wheelEvent(self, event):  # type: ignore[override]
        event.ignore()

    def event(self, event):  # type: ignore[override]
        # A drag, click or key step is one undoable edit (Settings' Ctrl+Z); setValue from loading is not.
        from ui.settings_undo import gesture_event
        return gesture_event(self, event, super().event, self._undo_state, self._restore_undo_state)

    def _undo_state(self):
        return self.value()

    def _restore_undo_state(self, value):
        self.setValue(int(value))


def mark_last_moved_control(widget) -> None:
    """Give ``widget`` the page's single last-moved highlight (``lastMoved`` property), taking it from the
    previous holder: shared sliders and the shared visual controls (``ui/widgets/visual_controls.py``). None: nobody has
    it."""
    global _last_moved_slider
    prev = _last_moved_slider() if _last_moved_slider is not None else None
    if prev is not None and prev is widget and _is_live_qobject(widget):
        return
    _last_moved_slider = None
    NoWheelSlider._set_last_moved_state(prev, False)
    if _is_live_qobject(widget):
        NoWheelSlider._set_last_moved_state(widget, True)
        _last_moved_slider = weakref.ref(widget)


class RecommendedMarkSlider(NoWheelSlider):
    """Slider with a subtle recommended-position marker painted on the groove."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._recommended_value: int | None = None
        self._recommended_color_uses_theme = True
        self._recommended_color = _theme_qcolor("slider.recommended_mark")
        _LIVE_RECOMMENDED_SLIDERS.add(self)

    def set_recommended_value(self, value: int | None) -> None:
        target = None if value is None else int(value)
        if self._recommended_value == target:
            return
        self._recommended_value = target
        self.update()

    def recommended_value(self) -> int | None:
        return self._recommended_value

    def set_recommended_color(self, color: QColor) -> None:
        next_color = QColor(color)
        self._recommended_color_uses_theme = False
        if next_color == self._recommended_color:
            return
        self._recommended_color = next_color
        self.update()

    def _refresh_theme_marker(self, theme: SettingsThemeSpec) -> None:
        if not self._recommended_color_uses_theme:
            return
        next_color = _theme_qcolor("slider.recommended_mark", theme)
        if next_color == self._recommended_color:
            return
        self._recommended_color = next_color
        self.update()

    def paintEvent(self, event):  # type: ignore[override]
        super().paintEvent(event)
        if self._recommended_value is None:
            return
        if self.orientation() != Qt.Orientation.Horizontal:
            return
        minimum = int(self.minimum())
        maximum = int(self.maximum())
        if maximum <= minimum:
            return

        option = QStyleOptionSlider()
        self.initStyleOption(option)
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderGroove,
            self,
        )
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self,
        )
        if groove.isNull() or handle.isNull():
            return

        span = max(1, groove.width() - handle.width())
        ratio = (self._recommended_value - minimum) / float(maximum - minimum)
        ratio = max(0.0, min(1.0, ratio))
        center_x = groove.left() + handle.width() * 0.5 + span * ratio
        groove_mid_y = groove.center().y()
        marker_height = max(5.0, groove.height() + 8.0)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._recommended_color)
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(
            int(round(center_x)),
            int(round(groove_mid_y - marker_height * 0.5)),
            int(round(center_x)),
            int(round(groove_mid_y + marker_height * 0.5)),
        )
        painter.end()

def _build_spinbox_style(theme: SettingsThemeSpec | None = None) -> str:
    return _theme_qss("""
    /* Rounded inputs with opaque borders + circular stepper controls. A spin box, a text field and a drop-down in one
       column are equally high and begin their text at the same place (a spin box's own editor adds 4 px to its padding). */
    QSpinBox, QDoubleSpinBox, QAbstractSpinBox {
        min-height: 34px;
        padding: 4px 48px 4px 12px;
        margin-bottom: 0px;
        color: @@color:control.input.text@@;
        font-family: 'Jost';
        font-weight: 600;
        background-color: @@color:control.input.surface@@;
        border: 2px solid @@color:control.input.border@@;
        border-radius: @@fieldradius:spin@@;
    }

    /* Standalone line edits share the rounded input skin (the right padding
       is narrowed below). A spinbox's own editor is restyled further down. */
    QLineEdit {
        min-height: 38px;
        padding: 4px 48px 4px 16px;
        margin-bottom: 0px;
        color: @@color:control.input.text@@;
        font-family: 'Jost';
        font-weight: 600;
        background-color: @@color:control.input.surface@@;
        border: 2px solid @@color:control.input.border@@;
        border-radius: @@fieldradius:line@@;
    }

    /* QAbstractSpinBox exposes a real alignment property. Qt's QSS text-align
       does not apply to spinboxes; the value starts at the left padding, like
       every other control's text, set via the owner so suffixes and editable
       selections agree too. */
    QSpinBox, QDoubleSpinBox, QAbstractSpinBox {
        qproperty-alignment: AlignLeft;
    }

    QSpinBox > QLineEdit,
    QDoubleSpinBox > QLineEdit,
    QAbstractSpinBox > QLineEdit {
        background-color: @@color:control.input.surface@@;
        border: none;
        min-height: 0px;
        padding: 0px;
        margin: 0px;
    }
    
    QLineEdit {
        padding-right: 16px;
    }
    
    QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover, QAbstractSpinBox:hover {
        border-color: @@color:control.input.border@@;
    }
    
    QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QAbstractSpinBox:focus {
        border-color: @@color:control.input.border@@;
    }
    
    QSpinBox:disabled, QDoubleSpinBox:disabled, QLineEdit:disabled, QAbstractSpinBox:disabled {
        color: @@rgba:control.input.disabled_text@@;
        border-color: @@color:control.input.disabled_border@@;
        background-color: @@color:control.input.surface@@;
    }
    
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button {
        subcontrol-origin: border;
        subcontrol-position: right;
        width: 10px;
        height: 10px;
        margin: 4px 14px 4px 0px;
        padding: 0px;
        border: none;
        border-radius: 5px;
        background-color: @@color:control.stepper.surface@@;
    }
    
    QSpinBox::up-button, QDoubleSpinBox::up-button {
        subcontrol-position: top right;
        margin-top: 7.5px;
        margin-bottom: -3.5px;
    }
    
    QSpinBox::down-button, QDoubleSpinBox::down-button {
        subcontrol-position: bottom right;
        margin-top: -3.5px;
        margin-bottom: 7.5px;
    }
    
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
        background-color: @@color:control.stepper.hover_surface@@;
    }
    
    QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
    QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {
        background-color: @@color:control.stepper.pressed_surface@@;
    }
    
    QSpinBox::up-button:disabled, QDoubleSpinBox::up-button:disabled,
    QSpinBox::down-button:disabled, QDoubleSpinBox::down-button:disabled {
        background-color: @@color:control.stepper.disabled_surface@@;
    }
    
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow,
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
        width: 0px;
        height: 0px;
        border: none;
    }
    """, theme=theme)


SPINBOX_STYLE = _build_spinbox_style()

_CIRCLE_INDICATORS = ("unchecked", "unchecked_hover", "unchecked_disabled", "checked", "checked_hover", "checked_disabled")


def _circle_indicator_urls(theme: SettingsThemeSpec | None = None) -> dict[str, str]:
    """Circle indicator images that contrast with the theme's checkbox text.

    The shipped SVGs are white rings (for light-on-dark text).  A theme with
    dark checkbox text gets the same drawings recoloured to that text colour,
    written once per colour into the app-data cache (theme activation only,
    never per frame).  Light-text themes keep the original resources.
    """

    text = (theme or _SETTINGS_THEME).color("control.checkbox.text")
    resources = {name: f":/srpss/ui/icons/circle_checkbox_{name}.svg" for name in _CIRCLE_INDICATORS}
    if QColor(text.r, text.g, text.b).lightnessF() >= 0.5:
        return resources
    colour = f"#{text.r:02x}{text.g:02x}{text.b:02x}"
    try:
        from PySide6.QtCore import QFile, QIODevice
        from core.settings.storage_paths import get_cache_dir
        directory = get_cache_dir() / "settings_indicators"
        directory.mkdir(parents=True, exist_ok=True)
        urls = {}
        for name, resource in resources.items():
            source = QFile(resource)
            if not source.open(QIODevice.OpenModeFlag.ReadOnly):
                return resources
            drawn = bytes(source.readAll())
            source.close()
            # Named by what was drawn: a drawing that changes is never served from an older version's copy.
            target = directory / f"circle_checkbox_{name}_{colour[1:]}_{zlib.crc32(drawn):08x}.svg"
            if not target.exists():
                svg = drawn.decode("utf-8")
                # Ring/dot take the text colour; the thin under-stroke inverts.
                svg = svg.replace("#000000", "@@under@@").replace("#ffffff", colour).replace("@@under@@", "#ffffff")
                from core.utils.atomic_files import atomic_write_text

                atomic_write_text(target, svg)
            urls[name] = target.as_posix()
        return urls
    except OSError:
        return resources


def _build_circle_checkbox_style(theme: SettingsThemeSpec | None = None) -> str:
    urls = _circle_indicator_urls(theme)
    style = """
/* The circle check box (`circleIndicator`). Its words are set like the labels beside it (FORM_ROW_LABEL_STYLE), its ring
   starts where a label starts. The dot tells the state, the ring answers the pointer: a dot that dimmed under the
   pointer read as switched off. */
QCheckBox[circleIndicator='true'] {
    font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';
    font-weight: 500;
    font-size: 14px;
    letter-spacing: 0.35px;
    spacing: 10px;
    padding: 4px 16px 4px 0px;
    min-height: 34px;
}

QCheckBox[circleIndicator='true'][tightSpacing='true'] {
    spacing: 6px;
    padding: 4px 12px 4px 0px;
    min-height: 34px;
}

QCheckBox[circleIndicator='true']::indicator {
    width: 22px;
    height: 22px;
    border-radius: 11px;
    margin: 6px 12px 6px 0px;
    border: none;
    background: transparent;
    image: none;
}

QCheckBox[circleIndicator='true'][tightSpacing='true']::indicator {
    margin: 5px 9px 5px 0px;
}

QCheckBox[circleIndicator='true']::indicator:unchecked {
    image: url(@@unchecked@@);
}

QCheckBox[circleIndicator='true']::indicator:unchecked:hover {
    image: url(@@unchecked_hover@@);
}

QCheckBox[circleIndicator='true']::indicator:checked {
    image: url(@@checked@@);
}

QCheckBox[circleIndicator='true']::indicator:checked:hover {
    image: url(@@checked_hover@@);
}

QCheckBox[circleIndicator='true']::indicator:disabled {
    image: url(@@unchecked_disabled@@);
}

QCheckBox[circleIndicator='true']::indicator:disabled:checked {
    image: url(@@checked_disabled@@);
}
"""
    for name, url in urls.items():
        style = style.replace("@@" + name + "@@", url)
    return style


def render_circle_checkbox_style(theme: SettingsThemeSpec) -> str:
    """Render the real shared circle indicator for a tool-local Settings theme.

    Does not mutate process-global Settings theme selection.
    """
    return _build_circle_checkbox_style(theme)


CIRCLE_CHECKBOX_STYLE = _build_circle_checkbox_style()


def _build_combobox_style(theme: SettingsThemeSpec | None = None) -> str:
    # Qt 6.11's Windows 11 menu-indicator metric reads pointSize(), even for a
    # pixel font. Equivalent point units keep the authored 14/13/12 logical-px
    # text at Windows' 96 logical DPI and give the native metric a valid size.
    return _theme_qss("""
    /* StyledComboBox base skin */
    QComboBox[customCombo='true'] {
        min-height: 34px;
        padding: 4px 56px 4px 18px;
        margin: 0px;
        font-family: 'Jost';
        font-weight: 700;
        font-size: 10.5pt;
        letter-spacing: 0.4px;
        color: @@color:control.input.text@@;
        border: 2px solid @@color:control.input.border@@;
        border-radius: @@fieldradius:combo@@;
        background-color: @@color:control.input.surface@@;
        /* Always the list popup (what the Windows styles use): menu-style popups (Fusion on
           Linux) add opaque scroller strips outside the rounded popup view. */
        combobox-popup: 0;
    }
    
    QComboBox[customCombo='true']:hover {
        background-color: @@color:control.input.hover_surface@@;
    }
    
    QComboBox[customCombo='true']:focus,
    QComboBox[customCombo='true']:on {
        background-color: @@color:control.input.focus_surface@@;
        border-color: @@color:control.input.border@@;
        outline: none;
    }
    
    QComboBox[customCombo='true']:disabled {
        color: @@rgba:control.input.disabled_text@@;
        border-color: @@color:control.input.disabled_border@@;
        background-color: @@color:control.input.surface@@;
    }
    
    QComboBox[customCombo='true']::drop-down,
    QComboBox[customCombo='true']::down-arrow {
        width: 0px;
        border: none;
        background: transparent;
        image: none;
        margin: 0px;
        padding: 0px;
    }
    
    QComboBox[customCombo='true'][comboSize='regular'] {
        min-height: 38px;
        padding: 4px 60px 4px 18px;
        border-radius: @@fieldradius:combo.regular@@;
    }
    
    QComboBox[customCombo='true'][comboSize='compact'] {
        min-height: 34px;
        padding: 3px 52px 3px 16px;
        border-radius: @@fieldradius:combo.compact@@;
        font-size: 9.75pt;
    }
    
    
    """, theme=theme)


COMBOBOX_STYLE = _build_combobox_style()

def _settings_scrollbar_qss(owner: str, theme: SettingsThemeSpec | None = None, *, end_inset: int = 4) -> str:
    """The one themed scrollbar of Settings' lists and popups, scoped under the selector ``owner``.

    Without it Qt paints the native bar of the platform style (black and white under Fusion, the system's own
    scheme under Windows 11), which ignores the Settings theme. The track is a subtle strip of the list's own
    input surface; the handle is a capsule (radius half its thickness, like the slider handles) in the list accent,
    inset 3 px from the track on every side so it never touches the frame. ``end_inset`` keeps the whole bar clear
    of the owner's rounded corners (a popup's 14 px radius needs more than a list's 8 px). The arrow buttons are
    dropped, as Guided Setup's list bar does.
    """
    thickness_px, side_margin, handle_inset = 16, 2, 3
    track = thickness_px - side_margin  # the bar's width includes its margin
    handle_radius = (track - 2 * handle_inset) // 2
    parts = []
    for orientation, thickness, span, margin in (
        ("vertical", "width", "height", f"{end_inset}px {side_margin}px {end_inset}px 0px"),
        ("horizontal", "height", "width", f"0px {end_inset}px {side_margin}px {end_inset}px"),
    ):
        bar = f"{owner} QScrollBar:{orientation}"
        handle = f"{owner} QScrollBar::handle:{orientation}"
        parts.append(f"""
    {bar} {{
        {thickness}: {thickness_px}px;
        margin: {margin};
        border: none;
        border-radius: {track // 2}px;
        background: @@rgba:control.input.surface@@;
    }}
    {handle} {{
        min-{span}: {40 + 2 * handle_inset}px;
        margin: {handle_inset}px;
        border: none;
        border-radius: {handle_radius}px;
        background: @@rgba:control.list.selected_accent@@;
    }}
    {handle}:hover, {handle}:pressed {{
        background: @@color:control.list.selected_accent@@;
    }}
    {owner} QScrollBar::add-line:{orientation}, {owner} QScrollBar::sub-line:{orientation} {{
        {span}: 0px;
    }}
    {owner} QScrollBar::add-page:{orientation}, {owner} QScrollBar::sub-page:{orientation} {{
        background: transparent;
    }}
    """)
    return _theme_qss("".join(parts), theme=theme)


# The combo field's border width (the ``border: Npx`` of the combo styles above) and the width its popup's outline
# is painted at (``ComboPopupOutline``, which strokes ``combo.popup.border`` over the view's transparent style-sheet
# border of the same width). One number, so the list outline is as thick as the field's; the field style sheets
# and the popup view's are checked against it in ``tests/test_combo_popup_single_outline.py``.
COMBOBOX_BORDER_PX = 2


def _build_combobox_popup_view_style(theme: SettingsThemeSpec | None = None) -> str:
    return _settings_scrollbar_qss("QListView[customComboPopup='true']", theme, end_inset=10) + _theme_qss("""
    QListView[customComboPopup='true'],
    QListWidget[customComboPopup='true'] {
        /* Solid: the list window is see-through outside its rounded shape, so nothing backs a translucent surface.
           The colour itself, not as it would read over black: that made a cream list grey. */
        background-color: @@solid:combo.popup.surface@@;
        border: 2px solid transparent;
        border-radius: @@radius:14@@;
        padding: 8px 8px 12px 8px;
        outline: none;
        selection-background-color: @@rgba:combo.popup.selection_surface@@;
        selection-color: @@color:combo.popup.selection_text@@;
        color: @@color:combo.popup.text@@;
        font-family: 'Jost';
        font-weight: 600;
        font-size: 10.5pt;
        letter-spacing: 0.4px;
    }
    
    QListView[customComboPopup='true']::item,
    QListWidget[customComboPopup='true']::item {
        padding: 4px 6px;
        min-height: 22px;
        margin: 0px 2px;
        border-radius: @@radius:8:14@@;
        background: transparent;
    }
    /* The row under the pointer or the keys: Qt moves the list's selection to it. An item's own background (above) hides
       the view's selection colour, so the row says it itself. */
    QListView[customComboPopup='true']::item:selected,
    QListWidget[customComboPopup='true']::item:selected {
        background: @@rgba:combo.popup.selection_surface@@;
        color: @@color:combo.popup.selection_text@@;
    }
    QListView[customComboPopup='true']::item:disabled,
    QListWidget[customComboPopup='true']::item:disabled {
        color: @@rgba:control.input.disabled_text@@;
    }
    """, theme=theme)


COMBOBOX_POPUP_VIEW_STYLE = _build_combobox_popup_view_style()

# The popup view above owns the popup's one rounded outline and surface. Qt's
# private popup container (a QFrame the native style frames and fills, e.g. the
# Windows 11 style's StyledPanel) must contribute neither, or its rectangle
# shows around the rounded view as a second, nested outline.
COMBOBOX_POPUP_CONTAINER_STYLE = (
    "QComboBoxPrivateContainer { background: transparent; border: none; margin: 0px; padding: 0px; }"
)

def _build_tooltip_style() -> str:
    return _theme_qss("""
    QToolTip {
        background-color: @@rgba:tooltip.surface@@;
        color: @@rgba:tooltip.text@@;
        border: 1px solid @@rgba:tooltip.border@@;
        border-radius: @@radius:4:10@@;
        padding: 5px 10px;
        font-size: 12px;
    }
    """)


TOOLTIP_STYLE = _build_tooltip_style()

def _build_page_title_style() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 700;"
        "font-size: 18px;"
        "letter-spacing: 0.5px;"
        f"color: {_theme_qss_color('text.primary')};"
    )


PAGE_TITLE_STYLE = _build_page_title_style()

def _build_section_heading_style() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 800;"
        "font-size: 15px;"
        "letter-spacing: 0.6px;"
        f"color: {_theme_qss_color('text.primary')};"
        f"min-height: {FORM_LABEL_HEIGHT + 6}px;"
        "line-height: 36px;"
        "padding-top: 0px;"
        "padding-bottom: 2px;"
        "margin-top: -6px;"
        "margin-bottom: 12px;"
        "qproperty-alignment: AlignVCenter;"
    )


SECTION_HEADING_STYLE = _build_section_heading_style()

def _build_section_heading_style_disabled() -> str:
    return (
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 800;"
        "font-size: 15px;"
        "letter-spacing: 0.6px;"
        f"color: {_theme_qss_color('text.disabled')};"
        f"min-height: {FORM_LABEL_HEIGHT + 6}px;"
        "line-height: 36px;"
        "padding-top: 0px;"
        "padding-bottom: 2px;"
        "margin-top: -6px;"
        "margin-bottom: 12px;"
        "qproperty-alignment: AlignVCenter;"
    )


SECTION_HEADING_STYLE_DISABLED = _build_section_heading_style_disabled()

def _build_subsection_divider_style() -> str:
    return (
        f"background-color: {_theme_rgba255('panel.subsection.surface')};"
        f"border: 2px solid {_theme_qss_color('panel.border')};"
        f"border-radius: {_corner(19)};"
    )


SUBSECTION_DIVIDER_STYLE = _build_subsection_divider_style()


def set_style_sheet(widget, sheet: str) -> None:
    """Give ``widget`` this sheet, if it has another. Qt restyles the widget and everything in it even for the same
    one, and most of a theme's sheets are the same after one of its colours changed."""
    if widget.styleSheet() != sheet:
        widget.setStyleSheet(sheet)


def style_group_box(box) -> None:
    """Apply the subsection border + title style to a QGroupBox."""

    _LIVE_GROUP_BOXES.add(box)
    set_style_sheet(
        box,
        (
            f"QGroupBox {{{SUBSECTION_DIVIDER_STYLE}}}"
            "QGroupBox::title {"
            "  subcontrol-origin: margin;"
            "  subcontrol-position: top left;"
            "  padding: 2px 10px;"
            "  margin-top: 5px;"
            f"  color: {_theme_qss_color('text.primary')};"
            "  font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
            "  font-weight: 800;"
            "  font-size: 16px;"
            "  letter-spacing: 0.6px;"
            "}"
        )
    )

NAV_TAB_FONT_STYLE = (
    "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
    "font-weight: 600;"
    "font-size: 13px;"
    "letter-spacing: 0.4px;"
)

NAV_TAB_FONT_STYLE_ACTIVE = (
    "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
    "font-weight: 700;"
    "font-size: 13px;"
    "letter-spacing: 0.5px;"
)


def _build_nav_pill_style() -> str:
    """Theme-aware checkable pill used for Settings sub-navigation."""

    return (
        "QPushButton {"
        f" {NAV_TAB_FONT_STYLE}"
        f" background-color: {_theme_rgba255('control.button.surface')};"
        f" color: {_theme_qss_color('control.button.text')};"
        f" border: 1px solid {_theme_qss_color('control.button.border')};"
        f" border-radius: {_corner(8, 15)};"
        " padding: 6px 18px;"
        " min-width: 70px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('control.button.hover_surface')};"
        f" border: 1px solid {_theme_qss_color('control.button.border')};"
        " }"
        "QPushButton:checked {"
        f" {NAV_TAB_FONT_STYLE_ACTIVE}"
        f" background-color: {_theme_rgba255('control.button.hover_surface')};"
        f" color: {_theme_qss_color('control.button.text')};"
        f" border: 1px solid {_theme_qss_color('control.button.border')};"
        " }"
    )


NAV_PILL_STYLE = _build_nav_pill_style()


def _build_widget_nav_pill_style() -> str:
    return (
        "QPushButton {"
        f" {NAV_TAB_FONT_STYLE}"
        f" background-color: {_theme_rgba255('navigation.subtab.surface')};"
        f" color: {_theme_qss_color('navigation.subtab.text')};"
        f" border-radius: {_corner(8, 15)}; padding: 6px 18px; min-width: 70px;"
        f" border: 1px solid {_theme_qss_color('navigation.subtab.border')};"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('navigation.subtab.hover_surface')};"
        " }"
        "QPushButton:checked {"
        f" {NAV_TAB_FONT_STYLE_ACTIVE}"
        f" background-color: {_theme_rgba255('navigation.subtab.selected_surface')};"
        f" border: 1px solid {_theme_qss_color('navigation.subtab.border')};"
        " }"
    )


WIDGET_NAV_PILL_STYLE = _build_widget_nav_pill_style()


def _build_transition_nav_pill_style() -> str:
    return (
        "QPushButton {"
        f" background-color: {_theme_rgba255('navigation.subtab.surface')};"
        f" color: {_theme_qss_color('navigation.subtab.text')};"
        f" border: 1px solid {_theme_qss_color('navigation.subtab.border')};"
        f" border-radius: {_corner(8, 14)}; padding: 5px 14px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('navigation.subtab.hover_surface')};"
        " }"
        "QPushButton:checked {"
        f" background-color: {_theme_rgba255('navigation.subtab.selected_surface')};"
        " }"
    )


TRANSITION_NAV_PILL_STYLE = _build_transition_nav_pill_style()


def _build_transition_setup_action_style() -> str:
    return (
        "QPushButton {"
        f" background-color: {_theme_rgba255('control.setup_action.surface')};"
        f" color: {_theme_qss_color('control.setup_action.text')};"
        f" border: 1px solid {_theme_qss_color('control.setup_action.border')};"
        f" border-radius: {_corner(8, 15)}; padding: 6px 18px; min-width: 90px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('control.setup_action.hover_surface')};"
        " }"
    )


TRANSITION_SETUP_ACTION_STYLE = _build_transition_setup_action_style()


def _build_widget_setup_action_style() -> str:
    return (
        _build_transition_setup_action_style()
        + "QPushButton:pressed {"
        f" background-color: {_theme_rgba255('control.setup_action.pressed_surface')};"
        " }"
    )


WIDGET_SETUP_ACTION_STYLE = _build_widget_setup_action_style()


def _build_source_action_button_style() -> str:
    return (
        "QPushButton {"
        " font-family: 'Jost'; font-size: 12px; font-weight: 500;"
        f" background-color: {_theme_rgba255('control.button.surface')};"
        f" color: {_theme_qss_color('control.button.text')};"
        f" border-radius: {_corner(8, 15)}; padding: 7px 18px; min-width: 90px;"
        f" border: 1px solid {_theme_qss_color('control.button.border')};"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('control.button.hover_surface')};"
        " }"
        "QPushButton:pressed {"
        f" background-color: {_theme_rgba255('control.button.pressed_surface')};"
        f" border: 1px solid {_theme_rgba255('control.button.pressed_border')};"
        " }"
    )


SOURCE_ACTION_BUTTON_STYLE = _build_source_action_button_style()


def _build_compact_action_button_style() -> str:
    """Compact canonical Settings action button for dense builder rows."""
    return (
        "QPushButton {"
        " font-family: 'Jost'; font-size: 12px; font-weight: 500;"
        f" background-color: {_theme_rgba255('control.button.surface')};"
        f" color: {_theme_qss_color('control.button.text')};"
        f" border: 1px solid {_theme_qss_color('control.button.border')};"
        f" border-radius: {_corner(7, 14)}; padding: 3px 10px; min-height: 22px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('control.button.hover_surface')};"
        " }"
        "QPushButton:pressed {"
        f" background-color: {_theme_rgba255('control.button.pressed_surface')};"
        f" border: 1px solid {_theme_rgba255('control.button.pressed_border')};"
        " }"
        # A latched (checkable) compact button reads as pressed IN: a clearly darker fill than
        # the resting surface in every theme; OutlinedButton paints the inner shadow.
        "QPushButton:checked {"
        f" background-color: {_inset_rgba255('control.button.surface')};"
        " }"
    )


def _inset_rgba255(token: str, factor: float = 0.55) -> str:
    """A semantic colour with its channels darkened (alpha kept): the fill of an inset control."""

    from ui.settings_theme_spec import Rgba

    base = _SETTINGS_THEME.color(token)
    darker = Rgba(*(int(channel * factor) for channel in (base.r, base.g, base.b)), base.a)
    return render_qss_rgba255(darker)


COMPACT_ACTION_BUTTON_STYLE = _build_compact_action_button_style()


def _build_source_ratio_active_style() -> str:
    return (
        "#ratioFrame {"
        f" background-color: {_theme_qss_color('sources.ratio.surface')};"
        f" border: 2px solid {_theme_qss_color('sources.ratio.border')};"
        f" border-radius: {_corner(6)}; padding: 8px;"
        " }"
    )


SOURCE_RATIO_ACTIVE_STYLE = _build_source_ratio_active_style()


def _build_source_ratio_disabled_style() -> str:
    return (
        "#ratioFrame {"
        f" background-color: {_theme_qss_color('sources.ratio.disabled_surface')};"
        f" border: 2px solid {_theme_qss_color('sources.ratio.disabled_border')};"
        f" border-radius: {_corner(6)}; padding: 8px;"
        " }"
    )


SOURCE_RATIO_DISABLED_STYLE = _build_source_ratio_disabled_style()


def _build_rss_input_style() -> str:
    return (
        "QLineEdit#rssFeedInput {"
        f" border: 1px solid {_theme_rgba255('sources.rss_input.border')};"
        " border-radius: 8px; padding: 8px 12px;"
        f" background-color: {_theme_rgba255('sources.rss_input.surface')};"
        " }"
        "QLineEdit#rssFeedInput:focus {"
        f" border-color: {_theme_rgba255('sources.rss_input.focus_border')};"
        " }"
    )


RSS_INPUT_STYLE = _build_rss_input_style()


def _build_shadow_direction_cell_style() -> str:
    return (
        "QPushButton {"
        f" background-color: {_theme_rgba255('shadow.direction.surface')};"
        f" border: 1px solid {_theme_rgba255('shadow.direction.border')};"
        " border-radius: 6px; padding: 0px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_rgba255('shadow.direction.hover_surface')};"
        f" border-color: {_theme_qss_color('shadow.direction.hover_border')};"
        " }"
        "QPushButton:pressed {"
        f" background-color: {_theme_rgba255('shadow.direction.pressed_surface')};"
        " }"
        "QPushButton:checked {"
        f" background-color: {_theme_rgba255('shadow.direction.checked_surface')};"
        f" border: 2px solid {_theme_qss_color('shadow.direction.checked_border')};"
        " }"
    )


SHADOW_DIRECTION_CELL_STYLE = _build_shadow_direction_cell_style()


def _build_mode_toggle_button_style() -> str:
    return (
        "QPushButton {"
        f" background-color: {_theme_qss_color('control.mode.surface')};"
        f" color: {_theme_qss_color('control.mode.text')};"
        f" border: 2px solid {_theme_qss_color('control.mode.border')};"
        f" border-radius: {_corner(18, 21)}; padding: 10px 20px;"
        " font-weight: 600; min-height: 18px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_qss_color('control.mode.hover_surface')};"
        f" color: {render_qss_color(_SETTINGS_THEME.mode_state_ink('hover'))};"
        " }"
        "QPushButton:checked {"
        f" background-color: {_theme_qss_color('control.mode.checked_surface')};"
        f" color: {render_qss_color(_SETTINGS_THEME.mode_state_ink('checked'))};"
        f" border-color: {_theme_qss_color('control.mode.checked_border')};"
        " }"
        "QPushButton:disabled {"
        f" color: {_theme_qss_color('control.mode.disabled_text')};"
        f" border-color: {_theme_qss_color('control.mode.disabled_border')};"
        " }"
    )


MODE_TOGGLE_BUTTON_STYLE = _build_mode_toggle_button_style()


TWO_LINE_PAD_X = 18
TWO_LINE_PAD_Y = 4
TWO_LINE_RADIUS = 18
THEME_BUTTON_BORDER_PX = 2


def _build_theme_two_line_button_style() -> str:
    """The Themes page's two-line border choices ("Borderless" over "Settings", "Theme: Bordered" over "Widgets"): the mode
    toggle's colours, smaller, with the vertical padding and radius that suit two centred lines."""

    return (
        "QPushButton {"
        f" background-color: {_theme_qss_color('control.mode.surface')};"
        f" color: {_theme_qss_color('control.mode.text')};"
        f" border: {THEME_BUTTON_BORDER_PX}px solid {_theme_qss_color('control.mode.border')};"
        f" border-radius: {_corner(TWO_LINE_RADIUS, TWO_LINE_RADIUS + 2)};"
        f" padding: {TWO_LINE_PAD_Y}px {TWO_LINE_PAD_X}px;"
        " font-weight: 600; min-height: 14px;"
        " }"
        "QPushButton:hover {"
        f" background-color: {_theme_qss_color('control.mode.hover_surface')};"
        f" color: {render_qss_color(_SETTINGS_THEME.mode_state_ink('hover'))};"
        " }"
        "QPushButton:checked {"
        f" background-color: {_theme_qss_color('control.mode.checked_surface')};"
        f" color: {render_qss_color(_SETTINGS_THEME.mode_state_ink('checked'))};"
        f" border-color: {_theme_qss_color('control.mode.checked_border')};"
        " }"
        "QPushButton:disabled {"
        f" color: {_theme_qss_color('control.mode.disabled_text')};"
        f" border-color: {_theme_qss_color('control.mode.disabled_border')};"
        " }"
    )


THEME_TWO_LINE_BUTTON_STYLE = _build_theme_two_line_button_style()


def _build_theme_filter_input_style() -> str:
    """The Themes tab's type-in filter: the shared input roles at the two-line buttons' height.

    The stylesheet border stays transparent at the painted width; ``ThemeFilterField`` strokes the
    ``control.input.border`` outline itself as one continuous path (no seams on translucent borders).
    """

    return _theme_qss("""
    QLineEdit#themeFilterInput {
        color: @@color:control.input.text@@;
        background-color: @@color:control.input.surface@@;
        border: 2px solid transparent;
        border-radius: @@fieldradius:theme_filter@@;
        padding: 0px 8px 0px 14px;
        font-family: 'Jost';
        font-weight: 600;
        font-size: 14px;
    }
    QLineEdit#themeFilterInput:hover {
        background-color: @@color:control.input.hover_surface@@;
    }
    QLineEdit#themeFilterInput:focus {
        background-color: @@color:control.input.focus_surface@@;
    }
    QLineEdit#themeFilterInput:disabled {
        color: @@rgba:control.input.disabled_text@@;
    }
    """)


THEME_FILTER_INPUT_STYLE = _build_theme_filter_input_style()


# Row height of a Settings content list: the Themes rows' palette square (24) and its margins fit it.
SETTINGS_LIST_ROW_HEIGHT = 32


def _build_settings_list_style() -> str:
    """The one list style of Settings' content lists (the Themes catalogues, Sources' Folders and online rows).

    Typography and row geometry live here; the surface, text, hover and selection colours, padding and radius are
    the root ``QListWidget`` rule (``ui/settings_theme.py``) and the frame is painted seam-free by
    ``OutlinedListWidget``. Delegates draw with the font this style gives the list and never set one themselves.
    """
    return (
        "QListWidget {"
        " font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        " font-size: 12pt;"
        "}"
        f"QListWidget::item {{ min-height: {SETTINGS_LIST_ROW_HEIGHT}px; }}"
        + _settings_scrollbar_qss("QListWidget")
    )


SETTINGS_LIST_STYLE = _build_settings_list_style()


def _build_scroll_area_style() -> str:
    """A Settings tab's scroll area: frameless and transparent, with the one themed bar of `_settings_scrollbar_qss`."""
    return (
        "QScrollArea { border: none; background: transparent; }"
        "QScrollArea > QWidget > QWidget { background: transparent; }"
        + _settings_scrollbar_qss("QScrollArea")
    )


SCROLL_AREA_STYLE = _build_scroll_area_style()


def apply_scroll_area_style(scroll: QWidget, *extra_roles: str) -> None:
    """Give a scroll area the shared scroll-area style (kept live across theme changes), plus any extra shared roles."""
    bind_shared_styles(scroll, "SCROLL_AREA_STYLE", *extra_roles, base_style="")


def apply_settings_list_style(list_widget: QWidget) -> None:
    """Give one Settings content list the shared list style, kept live across theme changes."""
    bind_shared_styles(list_widget, "SETTINGS_LIST_STYLE", base_style="")


def _build_text_secondary_color_style() -> str:
    return f"color: {_theme_qss_color('text.secondary')};"


TEXT_SECONDARY_COLOR_STYLE = _build_text_secondary_color_style()


STATUS_LABEL_STYLE = (
    "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
    "font-weight: 600;"
    "font-size: 11px;"
    "letter-spacing: 0.3px;"
)


def _build_status_success_label_style() -> str:
    """Status text that confirms something good (a free service, a working link): the theme's success role."""
    return f"{STATUS_LABEL_STYLE} color: {render_qss_color(_SETTINGS_THEME.status_text('success'))};"


STATUS_SUCCESS_LABEL_STYLE = _build_status_success_label_style()


def _build_status_warning_label_style() -> str:
    """Status text that warns (a clash the user should resolve): the theme's warning role."""
    return f"{STATUS_LABEL_STYLE} color: {render_qss_color(_SETTINGS_THEME.status_text('warning'))};"


STATUS_WARNING_LABEL_STYLE = _build_status_warning_label_style()


def _build_status_error_label_style() -> str:
    """Status text that says something failed: the theme's error role."""
    return f"{STATUS_LABEL_STYLE} color: {render_qss_color(_SETTINGS_THEME.status_text('error'))};"


STATUS_ERROR_LABEL_STYLE = _build_status_error_label_style()


def _build_status_pending_label_style() -> str:
    """Status text that is neither good nor bad yet."""
    return f"{STATUS_LABEL_STYLE} color: {_theme_qss_color('text.secondary')};"


STATUS_PENDING_LABEL_STYLE = _build_status_pending_label_style()


def show_status(label: QLabel, kind: str) -> None:
    """Colour a status line ``success``, ``warning``, ``error`` or ``pending``, live across theme changes."""
    bind_shared_styles(label, f"STATUS_{kind.upper()}_LABEL_STYLE", base_style="")


def _build_info_label_style() -> str:
    return (
        f"color: {_theme_qss_color('text.secondary')};"
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 500;"
        "font-size: 11px;"
        "letter-spacing: 0.3px;"
    )


INFO_LABEL_STYLE = _build_info_label_style()


def _build_info_label_emphasis_style() -> str:
    """Explanatory copy that must stand out (a cost or caution note): the info role, bold.

    The weight lives in the role itself; a ``QFont.setBold`` on a styled label is
    overridden by the role's own ``font-weight`` when the style sheet polishes it.
    """
    return (
        f"color: {_theme_qss_color('text.secondary')};"
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 700;"
        "font-size: 11px;"
        "letter-spacing: 0.3px;"
    )


INFO_LABEL_EMPHASIS_STYLE = _build_info_label_emphasis_style()


def _build_list_heading_style() -> str:
    """The small heading over a list of explanatory rows: the page heading's ink and face, a step over the rows."""
    return (
        f"color: {_theme_qss_color('text.primary')};"
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 700;"
        "font-size: 13px;"
        "letter-spacing: 0.8px;"
    )


LIST_HEADING_STYLE = _build_list_heading_style()

def _build_adv_helper_label_style() -> str:
    return (
        f"color: {_theme_rgba('text.helper')};"
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 500;"
        "font-size: 11px;"
        "letter-spacing: 0.3px;"
    )


ADV_HELPER_LABEL_STYLE = _build_adv_helper_label_style()

def _build_info_label_style_disabled() -> str:
    return (
        f"color: {_theme_qss_color('text.helper_disabled')};"
        "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
        "font-weight: 500;"
        "font-size: 11px;"
        "letter-spacing: 0.3px;"
    )


INFO_LABEL_STYLE_DISABLED = _build_info_label_style_disabled()

def _build_slider_style(theme: SettingsThemeSpec | None = None) -> str:
    return _theme_qss("""
    /* Dark glass indented slider with pill-shaped notch handle */
    QSlider {
        min-height: 34px;
        margin: 2px 0px 0px 0px;
    }
    
    QSlider::groove:horizontal {
        height: 4px;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.groove.surface@@);
        border: 1px solid @@rgba:slider.groove.border@@;
        border-top-color: @@rgba:slider.groove.top_border@@;
        border-bottom-color: @@rgba:slider.groove.bottom_border@@;
        border-radius: 2px;
        margin: 0px 0;
    }
    
    QSlider::sub-page:horizontal {
        height: 4px;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.fill.surface@@);
        border: 1px solid @@rgba:slider.fill.border@@;
        border-top-color: @@rgba:slider.fill.top_border@@;
        border-bottom-color: @@rgba:slider.fill.bottom_border@@;
        border-radius: 2px;
    }
    
    QSlider::handle:horizontal {
        width: 16px;
        height: 10px;
        margin: -4px 0;
        border-radius: 5px;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.handle.surface@@);
        border: 1px solid @@color:slider.handle.border@@;
        
    }
    
    QSlider::handle:horizontal:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.handle.hover_surface@@);
        border: 1px solid @@color:slider.handle.hover_border@@;
        
    }
    
    QSlider::handle:horizontal:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.handle.pressed_surface@@);
        border: 1px solid @@color:slider.handle.pressed_border@@;
    }
    
    QSlider::handle:horizontal:disabled {
        background: @@color:slider.handle.disabled_surface@@;
    }
    
    QSlider#presetModeSlider {
        margin: 3px 0 0 0;
    }
    
    QSlider#presetModeSlider::groove:horizontal {
        margin: 1px 0 0 0;
    }
    
    QSlider::add-page:horizontal {
        background: transparent;
    }
    
    NoWheelSlider#sourcesRatioSlider {
        min-height: 22px;
        margin: 0px;
    }
    
    NoWheelSlider#sourcesRatioSlider::handle:horizontal {
        margin-top: -2px;
        margin-bottom: -2px;
    }
    
    /* Active indicator on the most-recently-moved slider handle */
    QSlider[lastMoved="true"]::handle:horizontal {
        width: 12px;
        height: 6px;
        margin: -4px 0;
        border-radius: 5px;
        border: 1.5px solid @@color:slider.handle.active_border@@;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            @@gradient:slider.handle.active_surface@@);
    }
    """, theme=theme)


SLIDER_STYLE = _build_slider_style()


def render_settings_preview_control_styles(theme: SettingsThemeSpec) -> str:
    """Render the *real* Settings control skins against a tool-local theme.

    Unlike ``set_active_settings_theme``, this pure renderer does not change the
    product Settings theme, subscribers, authored values or process-global QSS.
    Keep these templates shared with the actual Settings implementation: the
    Sorter must not drift into approximated generic Qt widgets again.
    """
    return "\n".join((
        f"QCheckBox[circleIndicator='true'] {{ color: {render_qss_color(theme.color('control.checkbox.text'))}; }}",
        _build_spinbox_style(theme),
        _build_combobox_style(theme),
        _build_combobox_popup_view_style(theme),
        _build_slider_style(theme),
        _build_circle_checkbox_style(theme),
    ))



def _build_accessibility_title_style() -> str:
    return (
        "font-size: 18px; font-weight: bold; "
        f"color: {_theme_qss_color('text.primary')};"
    )


ACCESSIBILITY_TITLE_STYLE = _build_accessibility_title_style()


def _build_accessibility_desc_style() -> str:
    return (
        f"color: {_theme_qss_color('text.secondary')};"
        " font-size: 11px; margin-bottom: 10px; qproperty-indent: 0;"
    )


ACCESSIBILITY_DESC_STYLE = _build_accessibility_desc_style()


def _build_accessibility_section_desc_style() -> str:
    return (
        f"color: {_theme_qss_color('text.tertiary')};"
        " font-size: 10px; margin-top: 5px; qproperty-indent: 0;"
    )


ACCESSIBILITY_SECTION_DESC_STYLE = _build_accessibility_section_desc_style()


_THEME_STYLE_BUILDERS = {
    "FORM_LABEL_STYLE": _build_form_label_style,
    "FORM_ROW_LABEL_STYLE": _build_form_row_label_style,
    "FORM_LABEL_STYLE_DISABLED": _build_form_label_style_disabled,
    "FORM_ROW_LABEL_STYLE_DISABLED": _build_form_row_label_style_disabled,
    "SPINBOX_STYLE": _build_spinbox_style,
    "COMBOBOX_STYLE": _build_combobox_style,
    "COMBOBOX_POPUP_VIEW_STYLE": _build_combobox_popup_view_style,
    "TOOLTIP_STYLE": _build_tooltip_style,
    "PAGE_TITLE_STYLE": _build_page_title_style,
    "SECTION_HEADING_STYLE": _build_section_heading_style,
    "SECTION_HEADING_STYLE_DISABLED": _build_section_heading_style_disabled,
    "SUBSECTION_DIVIDER_STYLE": _build_subsection_divider_style,
    "INFO_LABEL_STYLE": _build_info_label_style,
    "INFO_LABEL_EMPHASIS_STYLE": _build_info_label_emphasis_style,
    "LIST_HEADING_STYLE": _build_list_heading_style,
    "ADV_HELPER_LABEL_STYLE": _build_adv_helper_label_style,
    "INFO_LABEL_STYLE_DISABLED": _build_info_label_style_disabled,
    "NAV_PILL_STYLE": _build_nav_pill_style,
    "WIDGET_NAV_PILL_STYLE": _build_widget_nav_pill_style,
    "TRANSITION_NAV_PILL_STYLE": _build_transition_nav_pill_style,
    "TRANSITION_SETUP_ACTION_STYLE": _build_transition_setup_action_style,
    "WIDGET_SETUP_ACTION_STYLE": _build_widget_setup_action_style,
    "SOURCE_ACTION_BUTTON_STYLE": _build_source_action_button_style,
    "COMPACT_ACTION_BUTTON_STYLE": _build_compact_action_button_style,
    "SOURCE_RATIO_ACTIVE_STYLE": _build_source_ratio_active_style,
    "SOURCE_RATIO_DISABLED_STYLE": _build_source_ratio_disabled_style,
    "RSS_INPUT_STYLE": _build_rss_input_style,
    "SHADOW_DIRECTION_CELL_STYLE": _build_shadow_direction_cell_style,
    "MODE_TOGGLE_BUTTON_STYLE": _build_mode_toggle_button_style,
    "THEME_TWO_LINE_BUTTON_STYLE": _build_theme_two_line_button_style,
    "THEME_FILTER_INPUT_STYLE": _build_theme_filter_input_style,
    "SETTINGS_LIST_STYLE": _build_settings_list_style,
    "SCROLL_AREA_STYLE": _build_scroll_area_style,
    "TEXT_SECONDARY_COLOR_STYLE": _build_text_secondary_color_style,
    "STATUS_SUCCESS_LABEL_STYLE": _build_status_success_label_style,
    "STATUS_WARNING_LABEL_STYLE": _build_status_warning_label_style,
    "STATUS_ERROR_LABEL_STYLE": _build_status_error_label_style,
    "STATUS_PENDING_LABEL_STYLE": _build_status_pending_label_style,
    "SLIDER_STYLE": _build_slider_style,
    "CIRCLE_CHECKBOX_STYLE": _build_circle_checkbox_style,
    "ACCESSIBILITY_TITLE_STYLE": _build_accessibility_title_style,
    "ACCESSIBILITY_DESC_STYLE": _build_accessibility_desc_style,
    "ACCESSIBILITY_SECTION_DESC_STYLE": _build_accessibility_section_desc_style,
}


def _install_theme_styles(theme: SettingsThemeSpec) -> None:
    """Rebuild shared style vocabulary from one resolved active ThemeSpec."""

    global _SETTINGS_THEME
    _SETTINGS_THEME = theme
    namespace = globals()
    from ui.theme_typography import settings_typography_qss
    for name, builder in _THEME_STYLE_BUILDERS.items():
        namespace[name] = settings_typography_qss(builder(), theme)


def _refresh_live_shared_widgets(theme: SettingsThemeSpec) -> None:
    """Refresh widget families whose styling is owned directly in this module."""

    _install_theme_styles(theme)
    if _PAGES_APART:
        _restyle_live_widgets(theme, lambda widget: widget.window() not in _PAGES_APART)
    else:
        _restyle_live_widgets(theme, lambda _widget: True)


#: Pages that were taken out of their window, each now a window of its own that nobody sees.
_PAGES_APART: "weakref.WeakSet[QWidget]" = weakref.WeakSet()


def set_page_apart(page: QWidget) -> None:
    """``page`` was taken out of its window: a theme change costs nothing for it until ``bring_page_back``."""
    _PAGES_APART.add(page)


def bring_page_back(page: QWidget) -> None:
    """Style a page that was set apart for the theme that is active now; call it before it is in a window again."""
    if page in _PAGES_APART:
        _PAGES_APART.discard(page)
        _restyle_live_widgets(_SETTINGS_THEME, lambda widget: widget.window() is page)


def _restyle_live_widgets(theme: SettingsThemeSpec, wanted: Callable[[QWidget], bool]) -> None:
    for label, role in tuple(_LIVE_STYLED_LABELS.items()):
        if _is_live_qobject(label) and wanted(label):
            style_sheet = globals().get(role)
            if isinstance(style_sheet, str):
                set_style_sheet(label, style_sheet)

    for widget, binding in tuple(_LIVE_STYLE_BUNDLES.items()):
        if _is_live_qobject(widget) and wanted(widget):
            base_style, style_roles, trailing_style = binding
            set_style_sheet(widget, _render_shared_style_bundle(base_style, style_roles, trailing_style))

    for box in tuple(_LIVE_GROUP_BOXES):
        if _is_live_qobject(box) and wanted(box):
            style_group_box(box)

    for slider in tuple(_LIVE_RECOMMENDED_SLIDERS):
        if _is_live_qobject(slider) and wanted(slider):
            slider._refresh_theme_marker(theme)

    # Shared visual controls (range slider, triangle and direction mappers) paint from the theme's tokens.
    from ui.widgets.visual_controls import LIVE_THEMED_PAINTERS
    for painter in tuple(LIVE_THEMED_PAINTERS):
        if _is_live_qobject(painter):
            painter.update()


# Future tab/component migration should consume current module attributes or
# shared apply helpers rather than importing rendered style strings by value.
# Existing by-value consumers are deliberately migrated in focused checkpoints
# instead of being patched through module-global or application-wide scans.
_install_theme_styles(_SETTINGS_THEME)
_THEME_UNSUBSCRIBE = subscribe_settings_theme(_refresh_live_shared_widgets)


def bind_bucket_accordion(
    toggle: QToolButton,
    *,
    scope_owner: QWidget,
    apply_visual_state: Callable[[bool], None],
    scope_key: object | Callable[[], object] | None = None,
) -> None:
    """Register one collapsible bucket in a synchronous local accordion scope.

    The scope owner controls lifetime only; ``scope_key`` lets callers share one
    logical scope across several nested layouts (Visualizer Custom uses this).
    Ordinary Widget buckets omit it and naturally coordinate only with siblings
    created under the same parent widget.  Peers are closed synchronously before
    the newly opened body is shown, so no timer/animation/intermediate paint is
    introduced.
    """

    if not _is_live_qobject(scope_owner):
        return
    registry = _LIVE_BUCKET_TOGGLES.get(scope_owner)
    if registry is None:
        registry = weakref.WeakSet()
        _LIVE_BUCKET_TOGGLES[scope_owner] = registry
    registry.add(toggle)

    if callable(scope_key):
        provider = scope_key
    else:
        provider = lambda _scope=scope_key: _scope

    toggle._srpss_bucket_scope_owner = scope_owner  # type: ignore[attr-defined]
    toggle._srpss_bucket_scope_provider = provider  # type: ignore[attr-defined]
    toggle._srpss_bucket_apply_visual_state = apply_visual_state  # type: ignore[attr-defined]


def _set_bucket_quietly(toggle: QToolButton, checked: bool) -> None:
    """Open or close a bucket with everything that shows it, and nothing that stores it: its signals say nothing, so its
    shadow, which follows them, is told."""

    from ui.widgets.control_shadow import follow_checked_state

    blocker = QSignalBlocker(toggle)
    toggle.setChecked(checked)
    follow_checked_state(toggle)
    apply_state = getattr(toggle, "_srpss_bucket_apply_visual_state", None)
    if callable(apply_state):
        apply_state(checked)
    del blocker


def close_bucket_accordion_peers(toggle: QToolButton) -> None:
    """Close checked peers in ``toggle``'s current local accordion scope."""

    owner = getattr(toggle, "_srpss_bucket_scope_owner", None)
    provider = getattr(toggle, "_srpss_bucket_scope_provider", None)
    if owner is None or not callable(provider) or not _is_live_qobject(owner):
        return
    registry = _LIVE_BUCKET_TOGGLES.get(owner)
    if registry is None:
        return
    current_scope = provider()
    for peer in tuple(registry):
        if peer is toggle or not _is_live_qobject(peer):
            continue
        peer_provider = getattr(peer, "_srpss_bucket_scope_provider", None)
        if not callable(peer_provider) or peer_provider() != current_scope:
            continue
        try:
            if peer.isChecked():
                _set_bucket_quietly(peer, False)
        except RuntimeError:
            continue


def set_bucket_toggle_checked(
    toggle: QToolButton,
    checked: bool,
    *,
    coordinate: bool = True,
) -> None:
    """Apply a bucket's checked presentation without firing persistence callbacks."""

    if not _is_live_qobject(toggle):
        return
    target = bool(checked)
    if target and coordinate:
        close_bucket_accordion_peers(toggle)
    _set_bucket_quietly(toggle, target)


def close_unrelated_settings_buckets(opened: QToolButton) -> None:
    """Keep one live open disclosure path, even across different accordion owners.

    Scope registries prevent sibling overlap locally; this second layer ensures
    cached/lazily nested buckets elsewhere in the same Settings dialog do not
    remain checked invisibly. Actual QWidget ancestry (not name prefixes)
    identifies the required parent disclosures of the newly opened bucket.
    """
    if not _is_live_qobject(opened):
        return
    ancestors: set[QWidget] = set()
    owner = opened.parentWidget()
    while owner is not None:
        ancestors.add(owner)
        owner = owner.parentWidget()
    root = opened.window()
    for peer in root.findChildren(QToolButton):
        if peer is opened or not peer.isChecked():
            continue
        peer_body = getattr(peer, "_srpss_bucket_body", None)
        if peer_body is None or peer_body in ancestors:
            continue
        if getattr(peer, "_srpss_bucket_apply_visual_state", None) is not None:
            set_bucket_toggle_checked(peer, False, coordinate=False)


def collapse_settings_bucket_tree(root: QWidget) -> None:
    """Silently close every constructed disclosure inside one retiring context.

    Persisted state is retired separately by the tab owner. Blocking toggle
    signals here prevents visual cleanup from saving presets or re-opening peers.
    Children are visited first so nested rails/bodies cannot retain open state.
    """
    if not _is_live_qobject(root):
        return
    for toggle in reversed(root.findChildren(QToolButton)):
        if getattr(toggle, "_srpss_bucket_apply_visual_state", None) is not None:
            set_bucket_toggle_checked(toggle, False, coordinate=False)


def finalize_bucket_body(toggle: QToolButton, body: QWidget) -> None:
    """Reveal one deferred bucket body only after its controls are fully built.

    Widget builders use deferred initial visibility so an initially closed body
    cannot flash while child controls are being constructed.  Keep that final
    reveal/hide step centralized with the shared bucket owner instead of copying
    the same helper into every Widget page.
    """

    if not _is_live_qobject(toggle) or not _is_live_qobject(body):
        return
    expanded = bool(toggle.isChecked())
    if body.isHidden() == expanded:
        body.setVisible(expanded)


def build_bucket_toggle(
    host_layout: QVBoxLayout,
    title: str,
    expanded: bool = False,
    on_toggle: Callable[[bool], None] | None = None,
    defer_initial_visibility: bool = False,
    *,
    accordion_owner: QWidget | None = None,
    accordion_scope: object | Callable[[], object] | None = None,
    large: bool = False,
) -> tuple[QToolButton, QWidget, QVBoxLayout]:
    """Create one shared collapsible Settings bucket.

    ``large`` is the 25%-larger feature bucket used by Guided Setup pages; the
    theme QSS keys its geometry on the ``bucketSize`` property.

    Buckets under the same local scope form a synchronous accordion: opening one
    closes its checked peers before revealing the new body.  Persistence remains
    owned by the caller's ``on_toggle`` callback; programmatic peer closure does
    not emit another persistence write.
    """
    from ui.widgets.continuous_border import BucketToggle
    toggle = BucketToggle()
    toggle.setText(title)
    toggle.setCheckable(True)
    toggle.setChecked(expanded)
    toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
    toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    toggle.setAutoRaise(True)
    if large:
        toggle.setProperty("bucketSize", "large")
        toggle.setIconSize(QSize(11, 11))

    toggle_row = QHBoxLayout()
    toggle_row.addWidget(toggle)
    toggle_row.addStretch()
    host_layout.addLayout(toggle_row)

    from ui.widgets.bucket_tree import BUCKET_CHILD_INDENT, BucketTreeBody
    # Never make an unparented QWidget visible. On Windows that can create a
    # short-lived native top-level window during Settings construction (the
    # historical Settings flash/ghost family). Hide first, let Qt's layout
    # assign the actual QWidget parent, then reveal only parented children.
    body = BucketTreeBody()
    body.hide()
    toggle._srpss_bucket_body = body
    body_layout = QVBoxLayout(body)
    body_layout.setContentsMargins(BUCKET_CHILD_INDENT, 0, 0, 8)
    body_layout.setSpacing(BUCKET_ROW_SPACING)
    host_layout.addWidget(body)
    if expanded and not defer_initial_visibility and body.parentWidget() is not None:
        body.show()

    def _apply_visual_state(checked: bool) -> None:
        toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
        if not checked:
            collapse_settings_bucket_tree(body)
        if body.isHidden() == bool(checked):
            body.setVisible(checked)

    scope_owner = accordion_owner or host_layout.parentWidget()
    if scope_owner is not None:
        bind_bucket_accordion(
            toggle,
            scope_owner=scope_owner,
            apply_visual_state=_apply_visual_state,
            scope_key=accordion_scope,
        )

    def _apply_state(checked: bool) -> None:
        if checked:
            close_bucket_accordion_peers(toggle)
            close_unrelated_settings_buckets(toggle)
        _apply_visual_state(checked)
        if on_toggle is not None:
            on_toggle(checked)

    toggle.toggled.connect(_apply_state)
    return toggle, body, body_layout
