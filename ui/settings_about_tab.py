"""About tab UI builder for the Settings Dialog.

Extracted from settings_dialog.py (M-8 refactor) to reduce monolith size.
Contains the About tab layout, header image scaling, and external link buttons.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import weakref
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
)
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QPixmap

from core.logging.logger import get_logger
from core.settings.runtime_keys import RUNTIME_KEY_GROUPS, RUNTIME_KEYS_NOTE
from core.settings.surface_borders import settings_corner_px, settings_corner_radius
from ui.settings_theme_runtime import (
    get_active_settings_theme,
    subscribe_settings_theme,
)
from ui.settings_theme_spec import SettingsThemeSpec
from ui.settings_unseen import is_left, restyle_when_shown
from core.about_art_theme import themed_about_rgba
from core.windows.secure_url_launcher import open_url
from ui.settings_theme_qss import render_qss_color, render_qss_rgba255
from ui.settings_outside_effects import with_outside_effect_note
from ui.layout_reading import LayoutReading, Member
from ui.tabs.shared_styles import set_style_sheet
from ui.widgets.continuous_border import stroke_rounded_border, theme_color
from ui.widgets.material_relief import RaisedButton, lay_panel_relief, lay_raised
from ui.widgets.outlined_button import OutlinedButton
from ui.resources.assets import resource_path

if TYPE_CHECKING:
    from ui.settings_dialog import SettingsDialog

logger = get_logger(__name__)

_SETTINGS_THEME = get_active_settings_theme()
_LIVE_ABOUT_DIALOGS: weakref.WeakSet = weakref.WeakSet()


def _theme_qss_color(token: str) -> str:
    """Render one About theme role without requiring opacity."""

    return render_qss_color(_SETTINGS_THEME.color(token))


def _theme_rgba255(token: str) -> str:
    """Render one About theme role using Qt's integer-alpha rgba syntax."""

    return render_qss_rgba255(_SETTINGS_THEME.color(token))


class _ContentCard(QWidget):
    """The page's card: its style sheet's fill, and the theme's material where that fill covers for the words."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setProperty("settingsPanel", True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lay_panel_relief(painter, QRectF(self.rect()), settings_corner_radius(8.0), over=True)
        painter.end()


#: The least room between the logo and Shoogle: clear of the logo's shadow.
_ART_GAP = 24
#: The header pictures are scaled again only when their joint width steps by this much, and a step down from the room
#: there is, so that they always fit it.
_ART_STEP = 12

#: The keys' box is a surface of the card's links; how much of their outline its own line and the lines in it have.
_KEYS_FILL, _KEYS_LINE = "about.link.surface", "about.link.border"
_KEYS_EDGE, _KEYS_DIVIDER = .55, .4
#: Where the theme draws no such line (Borderless), the lines between the sets stay: in the sets' title ink, this faint.
_KEYS_QUIET = .4


class _KeysBox(QWidget):
    """The running saver's keys on one slightly raised piece of the theme's material, a line between each two sets."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("aboutKeysBox")              # ``control_shadow`` gives it its cast by this name
        self.setProperty("settingsPanel", True)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 10, 0, 11)
        self._row.setSpacing(0)
        self.sets: list[QLabel] = []
        for html in runtime_keys_html():
            words = QLabel(html)
            words.setTextFormat(Qt.TextFormat.RichText)
            words.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            self.sets.append(words)
            self._row.addStretch(1)                     # as much room on either side of every set, and so of every line
            self._row.addWidget(words)
            self._row.addStretch(1)
        self.restyle()

    def restyle(self) -> None:
        for words in self.sets:
            set_style_sheet(words, _about_hotkeys_style())
        for words, html in zip(self.sets, runtime_keys_html()):
            words.setText(html)                         # a set's title has a colour of its own
        self.update()

    def dividers(self) -> list[float]:
        """Where a line stands: in the middle between two sets."""
        return [(left.geometry().right() + 1 + right.geometry().left()) / 2 for left, right in zip(self.sets, self.sets[1:])]

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        body, radius, fill = QRectF(self.rect()), settings_corner_radius(8.0), theme_color(_KEYS_FILL)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(body, radius, radius)
        painter.fillPath(path, fill)
        lay_raised(painter, self, body, radius, fill)
        edge, divider, share = theme_color(_KEYS_LINE), theme_color(_KEYS_LINE), _KEYS_DIVIDER
        edge.setAlphaF(edge.alphaF() * _KEYS_EDGE)
        if not divider.alpha():
            divider, share = theme_color("about.link.text"), _KEYS_QUIET
        divider.setAlphaF(divider.alphaF() * share)
        stroke_rounded_border(self, edge, 1.0, radius, painter)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)          # upright and one pixel wide: never a blur
        painter.setPen(QPen(divider, 1.0))
        for x in self.dividers():
            painter.drawLine(QPointF(round(x), 12), QPointF(round(x), self.height() - 13))
        painter.end()


def _about_content_card_style() -> str:
    return (
        "#aboutContentCard {"
        f"  background-color: {_theme_rgba255('about.card.surface')};"
        f"  border: 1px solid {_theme_qss_color('about.card.border')};"
        f"  border-radius: {settings_corner_px(8)};"
        "}"
    )


def _about_blurb_style() -> str:
    return f"color: {_theme_qss_color('about.blurb.text')}; font-size: 12pt;"


def _about_link_button_style() -> str:
    return (
        "QPushButton {"
        "  padding: 6px 18px;"
        "  font-weight: bold;"
        f"  border-radius: {settings_corner_px(16, 16)};"
        f"  background-color: {_theme_rgba255('about.link.surface')};"
        f"  color: {_theme_qss_color('about.link.text')};"
        f"  border: 1px solid {_theme_qss_color('about.link.border')};"
        "}"
        "QPushButton:hover {"
        f"  background-color: {_theme_rgba255('about.link.hover_surface')};"
        "}"
        "QPushButton:pressed {"
        f"  background-color: {_theme_rgba255('about.link.pressed_surface')};"
        f"  border: 1px solid {_theme_rgba255('about.link.pressed_border')};"
        "}"
    )


def _about_hotkeys_style() -> str:
    return f"color: {_theme_qss_color('about.hotkeys.text')}; font-size: 12px; margin-top: 0px;"


#: The groups of keys that stand under one another, from the left; what is left over is a column of its own.
_KEY_COLUMNS = (("Widgets", "Leaving"), ("Music",), ("Visualizer",))


def _strong(words: str) -> str:
    """Bold by name: the face light themes read in has no bold that ``<b>`` would find."""
    return f'<span style="font-family: Jost; font-weight: 700;">{words}</span>'


def runtime_keys_html() -> list[str]:
    """Every key of the running saver (``core/settings/runtime_keys.py``) in sets, from the left: a table each, in which
    the keys line up."""

    placed = {title for column in _KEY_COLUMNS for title in column}
    columns = (*_KEY_COLUMNS, tuple(group.title for group in RUNTIME_KEY_GROUPS if group.title not in placed))
    groups = {group.title: group for group in RUNTIME_KEY_GROUPS}
    named = _theme_qss_color("about.link.text")         # told from the keys under it, which are as bold
    sets = []
    for column in columns:
        rows = []
        for title in column:
            above = 8 if rows else 0
            rows.append(f'<tr><td colspan="2" style="padding-top: {above}px; padding-bottom: 2px;">'
                        f'<span style="font-size: 13px; color: {named};">{_strong(title)}</span></td></tr>')
            rows += (f'<tr><td style="padding-right: 10px; white-space: nowrap;">{_strong(row.shown)}</td>'
                     f'<td style="white-space: nowrap;">{row.does}</td></tr>' for row in groups[title].rows)
        sets.append(f'<table cellspacing="0" cellpadding="0">{"".join(rows)}</table>')
    return sets


def _about_notice_style() -> str:
    return (
        f"color: {_theme_qss_color('about.notice.text')}; "
        "font-size: 11px; padding: 4px 10px; "
        f"background-color: {_theme_rgba255('about.notice.surface')}; "
        f"border-radius: {settings_corner_px(6, 10)};"
    )


def _theme_about_art_pixmap(source_path: str, mask_path: str) -> QPixmap:
    """Build one themed About pixmap from explicit liquid-mask assets, cut to what is drawn: the header sets its gaps
    from edge to edge of the pictures, and clear room inside them would make those uneven."""

    target = _SETTINGS_THEME.color("about.art.liquid")
    rgba = themed_about_rgba(
        source_path,
        mask_path,
        (target.r, target.g, target.b),
    )
    height, width, _channels = rgba.shape
    drawn = rgba[..., 3] > 8
    columns, lines = drawn.any(axis=0).nonzero()[0], drawn.any(axis=1).nonzero()[0]
    image = QImage(
        rgba.data,
        width,
        height,
        int(rgba.strides[0]),
        QImage.Format.Format_RGBA8888,
    )
    ink = QRect(int(columns[0]), int(lines[0]), int(columns[-1] - columns[0]) + 1, int(lines[-1] - lines[0]) + 1)
    return QPixmap.fromImage(image.copy(ink))


def _refresh_about_art_sources(dialog: "SettingsDialog") -> None:
    """Rebuild themed About artwork from original images + explicit masks."""

    liquid = _SETTINGS_THEME.color("about.art.liquid")
    if liquid == getattr(dialog, "_about_art_liquid", None):
        return                                  # the only colour in them
    try:
        logo_path = resource_path("branding/about/Logo.png")
        logo_mask = resource_path("branding/about/Logo_LiquidMask.png")
        shoogle_path = resource_path("branding/about/Shoogle300W.png")
        shoogle_mask = resource_path("branding/about/Shoogle300W_LiquidMask.png")
        dialog._about_logo_source = _theme_about_art_pixmap(logo_path, logo_mask)
        dialog._about_shoogle_source = _theme_about_art_pixmap(shoogle_path, shoogle_mask)
        dialog._about_art_scaled = None
        dialog._about_art_liquid = liquid
    except Exception:
        logger.debug("[ABOUT] Failed to theme About artwork", exc_info=True)


def _apply_about_theme(dialog: "SettingsDialog") -> None:
    """Reapply semantic About styles to one already-built tab."""

    content_card = getattr(dialog, "_about_content_card", None)
    if content_card is not None:
        set_style_sheet(content_card, _about_content_card_style())

    blurb = getattr(dialog, "_about_blurb_label", None)
    if blurb is not None:
        set_style_sheet(blurb, _about_blurb_style())

    for button in getattr(dialog, "_about_link_buttons", ()):
        set_style_sheet(button, _about_link_button_style())

    hotkeys = getattr(dialog, "_about_hotkeys_label", None)
    if hotkeys is not None:
        set_style_sheet(hotkeys, _about_hotkeys_style())
        dialog._about_keys_box.restyle()

    notice = getattr(dialog, "reset_notice_label", None)
    if notice is not None:
        set_style_sheet(notice, _about_notice_style())


class _AboutPage(QWidget):
    """The page itself: its header pictures are sized to it, each time it is shown or changes size."""

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        """Not for the window: asked for a width, Qt counted the pictures at the size they have and held it that high."""
        return False

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        update_about_header_images(self.window())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        update_about_header_images(self.window())


def build_about_tab(dialog: "SettingsDialog") -> QWidget:
    """Create the About tab widget.

    Args:
        dialog: The parent SettingsDialog instance. State attributes
            (``_about_logo_source``, ``_about_shoogle_source``, etc.)
            are stored on the dialog so ``update_about_header_images``
            can rescale them responsively.

    Returns:
        The constructed QWidget for the About tab.
    """
    widget = _AboutPage()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.setSpacing(15)

    # Main content card (matches ABOUTExample mockup)
    content_card = _ContentCard(widget)
    content_card.setObjectName("aboutContentCard")
    content_card.setStyleSheet(_about_content_card_style())
    card_layout = QVBoxLayout(content_card)
    card_layout.setContentsMargins(24, 12, 24, 18)
    card_layout.setSpacing(12)

    # Header: the logo at the card's left, Shoogle at its right, and the room that is left between them (operator, 2 Jan)
    header_layout = QHBoxLayout()
    header_layout.setSpacing(0)

    # Store references on dialog for responsive rescaling
    dialog._about_content_card = content_card
    dialog._about_header_layout = header_layout
    dialog._about_logo_label = None
    dialog._about_shoogle_label = None
    dialog._about_logo_source = None
    dialog._about_shoogle_source = None
    dialog._about_art_scaled = None

    logo_label = QLabel()
    logo_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    dialog._about_logo_label = logo_label
    try:
        logo_path = resource_path("branding/about/Logo.png")
        logo_pm = QPixmap(logo_path)
        logger.debug("[ABOUT] Loading logo pixmap from %s (null=%s)", logo_path, logo_pm.isNull())
        if not logo_pm.isNull():
            dialog._about_logo_source = logo_pm
    except Exception:
        logger.debug("[ABOUT] Failed to load Logo.png", exc_info=True)
    header_layout.addWidget(logo_label, 0, Qt.AlignmentFlag.AlignTop)
    header_layout.addSpacing(_ART_GAP)
    header_layout.addStretch(1)

    shoogle_label = QLabel()
    shoogle_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    dialog._about_shoogle_label = shoogle_label
    try:
        shoogle_path = resource_path("branding/about/Shoogle300W.png")
        shoogle_pm = QPixmap(shoogle_path)
        logger.debug("[ABOUT] Loading Shoogle pixmap from %s (null=%s)", shoogle_path, shoogle_pm.isNull())
        if not shoogle_pm.isNull():
            dialog._about_shoogle_source = shoogle_pm
    except Exception:
        logger.debug("[ABOUT] Failed to load Shoogle300W.png", exc_info=True)
    header_layout.addWidget(shoogle_label, 0, Qt.AlignmentFlag.AlignTop)
    _refresh_about_art_sources(dialog)
    card_layout.addLayout(header_layout)

    # Blurb loaded from external text file when available
    blurb_label = QLabel()
    blurb_label.setWordWrap(True)
    blurb_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    blurb_label.setStyleSheet(_about_blurb_style())
    dialog._about_blurb_label = blurb_label
    blurb_label.setTextFormat(Qt.TextFormat.RichText)

    default_blurb = (
        "Made for my own weird niche, shared freely for yours.<br>"
        "You can always donate to my dumbass though or buy my shitty literature."
    )
    blurb_text = default_blurb
    try:
        about_path = Path.home() / "Documents" / "AboutBlurb.txt"
        if about_path.exists():
            raw = about_path.read_text(encoding="utf-8").splitlines()
            blurb_lines: list[str] = []
            for line in raw:
                stripped = line.strip()
                if not stripped:
                    continue
                lower = stripped.lower()
                if lower.startswith("http://") or lower.startswith("https://"):
                    continue
                if "centre-aligned" in lower or "center-aligned" in lower:
                    continue
                if "then the following" in lower and "links" in lower:
                    continue
                if (stripped.startswith('"') and stripped.endswith('"')) or (
                    stripped.startswith("'") and stripped.endswith("'")
                ):
                    stripped = stripped[1:-1].strip()
                if stripped:
                    blurb_lines.append(stripped)
            if blurb_lines:
                blurb_text = "<br>".join(blurb_lines)
    except Exception as e:
        logger.debug("[SETTINGS] Exception suppressed: %s", e)

    if "You can always" in blurb_text:
        blurb_text = blurb_text.replace("You can", "You <i>can</i>", 1)

    blurb_label.setText(blurb_text)
    card_layout.addWidget(blurb_label)

    # External links row (PayPal, Goodreads, Amazon, GitHub)
    buttons_row = QHBoxLayout()
    buttons_row.setSpacing(16)
    buttons_row.setAlignment(Qt.AlignmentFlag.AlignLeft)
    dialog._about_link_buttons = []

    def _make_link_button(text: str, url: str) -> QPushButton:
        btn = RaisedButton(text, "about.link", (16.0, 16.0))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedHeight(32)
        btn.setStyleSheet(_about_link_button_style())
        dialog._about_link_buttons.append(btn)

        def _open() -> None:
            open_url(url, prefer_direct=True, source="settings_about")

        btn.clicked.connect(_open)
        return btn

    buttons_row.addWidget(_make_link_button("PAYPAL", "https://www.paypal.com/donate/?business=UBZJY8KHKKLGC&no_recurring=0&item_name=Why+are+you+doing+this?+Are+you+drunk?+&currency_code=USD"))
    buttons_row.addWidget(_make_link_button("GOODREADS", "https://www.goodreads.com/book/show/25006763-usu"))
    buttons_row.addWidget(_make_link_button("AMAZON", "https://www.amazon.com/Usu-Jayde-Ver-Elst-ebook/dp/B00V8A5K7Y"))
    buttons_row.addWidget(_make_link_button("GITHUB", "https://github.com/Basjohn?tab=repositories"))
    card_layout.addLayout(buttons_row)

    # What every key does while the saver runs, beneath the links
    hotkeys_label = QLabel(f'{_strong("Hotkeys While Running")} ({RUNTIME_KEYS_NOTE})')
    hotkeys_label.setTextFormat(Qt.TextFormat.RichText)
    hotkeys_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    hotkeys_label.setStyleSheet(_about_hotkeys_style())
    dialog._about_hotkeys_label = hotkeys_label
    hotkeys_label.setOpenExternalLinks(False)
    dialog._about_keys_box = _KeysBox()
    keys_column = QVBoxLayout()
    keys_column.setSpacing(5)                   # the heading belongs to its box
    keys_column.addWidget(hotkeys_label)
    keys_column.addWidget(dialog._about_keys_box)
    card_layout.addLayout(keys_column)

    layout.addWidget(content_card)
    layout.addStretch()

    # Reset / Import / Export buttons (bottom row)
    button_row = QHBoxLayout()
    dialog.reset_defaults_btn = OutlinedButton("Reset to Defaults", role="secondary")
    dialog.reset_defaults_btn.setObjectName("resetDefaultsButton")
    dialog.reset_defaults_btn.clicked.connect(dialog._on_reset_to_defaults_clicked)
    button_row.addWidget(dialog.reset_defaults_btn)

    dialog.export_visualizers_btn = OutlinedButton("Export Visualizers", role="secondary")
    dialog.export_visualizers_btn.setObjectName("exportVisualizersButton")
    dialog.export_visualizers_btn.setToolTip(
        with_outside_effect_note("Write the curated visualizer presets to a zip archive."))
    dialog.export_visualizers_btn.clicked.connect(dialog._on_export_visualizers_clicked)
    button_row.addWidget(dialog.export_visualizers_btn)

    dialog.import_visualizers_btn = OutlinedButton("Import Visualizers", role="secondary")
    dialog.import_visualizers_btn.setObjectName("importVisualizersButton")
    dialog.import_visualizers_btn.setToolTip(
        with_outside_effect_note("Copy visualizer presets from a zip, JSON files or a folder into your presets."))
    dialog.import_visualizers_btn.clicked.connect(dialog._show_import_visualizers_menu)
    button_row.addWidget(dialog.import_visualizers_btn)

    # In the row's own gap: under it, it took height from the page and moved the card while it showed.
    dialog.reset_notice_label = QLabel("Settings Reverted to Defaults!")
    dialog.reset_notice_label.setStyleSheet(_about_notice_style())
    dialog.reset_notice_label.setVisible(False)
    button_row.addStretch()
    button_row.addWidget(dialog.reset_notice_label)
    button_row.addStretch()

    dialog.import_settings_btn = OutlinedButton("Import Settings…", role="secondary")
    dialog.import_settings_btn.clicked.connect(dialog._on_import_settings_clicked)
    button_row.addWidget(dialog.import_settings_btn)

    dialog.export_settings_btn = OutlinedButton("Export Settings…", role="secondary")
    dialog.export_settings_btn.setToolTip(with_outside_effect_note("Write your settings to a file."))
    dialog.export_settings_btn.clicked.connect(dialog._on_export_settings_clicked)
    button_row.addWidget(dialog.export_settings_btn)

    # More options button (context menu)
    dialog.more_options_btn = OutlinedButton("⋮", role="secondary", font_px=18, font_weight=700)
    # Square, as tall as the row's buttons.
    side = dialog.export_settings_btn.sizeHint().height()
    dialog.more_options_btn.setFixedSize(side, side)
    dialog.more_options_btn.setToolTip("More options")
    dialog.more_options_btn.clicked.connect(dialog._show_more_options_menu)
    button_row.addWidget(dialog.more_options_btn)
    layout.addLayout(button_row)

    _LIVE_ABOUT_DIALOGS.add(dialog)
    return widget


def _header_room(dialog: "SettingsDialog", page: QWidget) -> int:
    """The height the header pictures can have on ``page`` with everything else at its own height."""
    card = dialog._about_content_card
    inside, outside, reading = card.layout(), page.layout(), LayoutReading()
    width = card.width() - inside.contentsMargins().left() - inside.contentsMargins().right()

    def height(member: Member) -> int:
        if isinstance(member, QWidget) and member.hasHeightForWidth():
            return member.heightForWidth(width)
        return member.sizeHint().height()

    rows = reading.members(inside)
    taken = sum(height(row) for row in rows if row is not dialog._about_header_layout)
    taken += inside.spacing() * (len(rows) - 1) + inside.contentsMargins().top() + inside.contentsMargins().bottom()
    # ``None`` is the page's stretch, which takes what is left.
    under = [member for member in reading.members(outside) if member is not None and member is not card]
    taken += sum(member.sizeHint().height() for member in under) + outside.spacing() * len(under)
    return page.height() - taken - outside.contentsMargins().top() - outside.contentsMargins().bottom()


def update_about_header_images(dialog: "SettingsDialog") -> None:
    """Scale the About header pictures to the room the page has.

    Both are scaled from their source resolution by one factor, with smooth,
    high-DPI aware transforms: as large as the card's width and the height left
    over the words allow, at most twice their size.

    Args:
        dialog: The SettingsDialog instance holding the source pixmaps.
    """
    card = getattr(dialog, "_about_content_card", None)
    header_layout = getattr(dialog, "_about_header_layout", None)
    logo_label = getattr(dialog, "_about_logo_label", None)
    shoogle_label = getattr(dialog, "_about_shoogle_label", None)
    logo_src = getattr(dialog, "_about_logo_source", None)
    shoogle_src = getattr(dialog, "_about_shoogle_source", None)

    if (
        card is None
        or header_layout is None
        or logo_label is None
        or shoogle_label is None
        or logo_src is None
        or logo_src.isNull()
        or shoogle_src is None
        or shoogle_src.isNull()
    ):
        return

    current_width = card.width()
    if current_width <= 0:
        return

    inside = card.layout().contentsMargins()
    available = current_width - inside.left() - inside.right()
    if available <= 0:
        return

    logo_drop = 5
    total_w = logo_src.width() + shoogle_src.width()
    if total_w <= 0 or available <= _ART_GAP + 10:
        scale = 1.0
    else:
        scale = max(0.5, min(2.0, (available - _ART_GAP - 1) / float(total_w)))     # each picture may round up
    # Nor higher than leaves the words under it their place: squeezed, the page drew them up into the pictures.
    # The logo hangs ``logo_drop`` under the row's top.
    tall = _header_room(dialog, card.parentWidget())
    room = min((tall - logo_drop) / float(logo_src.height()), tall / float(shoogle_src.height()))
    scale = min(scale, max(0.4, room))
    scale = max(0.4, int(scale * total_w) // _ART_STEP * _ART_STEP / float(total_w))

    try:
        dpr = float(dialog.devicePixelRatioF())
    except Exception:
        logger.debug("[SETTINGS] Exception suppressed")
        dpr = 1.0
    if dpr < 1.0:
        dpr = 1.0
    if getattr(dialog, "_about_art_scaled", None) == (scale, dpr):
        return
    dialog._about_art_scaled = (scale, dpr)

    def _apply(src: QPixmap, label: QLabel, *, y_offset: int = 0) -> None:
        if src is None or src.isNull():
            return

        from ui.widgets.dpr_pixmap import scale_pixmap_for_dpr
        scaled = scale_pixmap_for_dpr(src, src.width() * scale, src.height() * scale, dpr)

        label.setPixmap(scaled)

        logical_w = max(1, int(round(scaled.width() / dpr)))
        logical_h = max(1, int(round(scaled.height() / dpr)))
        label.setFixedSize(logical_w, logical_h + y_offset)
        label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        label.setContentsMargins(0, y_offset, 0, 0)

    _apply(logo_src, logo_label, y_offset=logo_drop)
    _apply(shoogle_src, shoogle_label)

def _refresh_live_about_tabs(theme: SettingsThemeSpec) -> None:
    """Refresh every currently built About tab after a theme switch."""

    global _SETTINGS_THEME
    _SETTINGS_THEME = theme
    _refresh_about_tabs(lambda card: not is_left(card))


def _refresh_about_tabs(wanted: Callable[[QWidget], bool]) -> None:
    for dialog in tuple(_LIVE_ABOUT_DIALOGS):
        try:
            if not wanted(dialog._about_content_card):
                continue
            _apply_about_theme(dialog)
            _refresh_about_art_sources(dialog)
            update_about_header_images(dialog)
        except RuntimeError:
            continue


_THEME_UNSUBSCRIBE = subscribe_settings_theme(_refresh_live_about_tabs)
restyle_when_shown(lambda part: _refresh_about_tabs(part.isAncestorOf))
