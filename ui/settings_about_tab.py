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
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap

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
from ui.tabs.shared_styles import set_style_sheet
from ui.widgets.material_relief import RaisedButton, lay_panel_relief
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


def runtime_keys_html() -> str:
    """Every key of the running saver (``core/settings/runtime_keys.py``) in columns, one table: the keys line up."""

    placed = {title for column in _KEY_COLUMNS for title in column}
    columns = (*_KEY_COLUMNS, tuple(group.title for group in RUNTIME_KEY_GROUPS if group.title not in placed))
    groups = {group.title: group for group in RUNTIME_KEY_GROUPS}
    cells = []
    for number, column in enumerate(columns):
        rows = []
        for title in column:
            above = ' style="padding-top: 7px;"' if rows else ""
            rows.append(f'<tr><td colspan="2"{above}>{_strong(title)}</td></tr>')
            rows += (f'<tr><td style="padding-right: 8px; white-space: nowrap;">{_strong(row.shown)}</td>'
                     f'<td style="white-space: nowrap;">{row.does}</td></tr>' for row in groups[title].rows)
        apart = "" if number == len(columns) - 1 else ' style="padding-right: 28px;"'
        cells.append(f'<td{apart}><table cellspacing="0" cellpadding="0">{"".join(rows)}</table></td>')
    return (f'<div>{_strong("Hotkeys While Running")} ({RUNTIME_KEYS_NOTE})</div>'
            f'<table cellspacing="0" cellpadding="0" style="margin-top: 4px;"><tr>{"".join(cells)}</tr></table>')


def _about_more_style() -> str:
    return f"""
        QPushButton {{
            font-size: 14px;
            font-weight: bold;
            padding: 0;
            border: 1px solid {_theme_rgba255('about.more.border')};
            border-radius: {settings_corner_px(4, 8)};
            background-color: {_theme_rgba255('about.more.surface')};
            color: {_theme_rgba255('about.more.text')};
        }}
        QPushButton:hover {{
            background-color: {_theme_rgba255('about.more.hover_surface')};
        }}
    """


def _about_notice_style() -> str:
    return (
        f"color: {_theme_qss_color('about.notice.text')}; "
        "font-size: 11px; padding: 4px 10px; "
        f"background-color: {_theme_rgba255('about.notice.surface')}; "
        f"border-radius: {settings_corner_px(6, 10)};"
    )


def _theme_about_art_pixmap(source_path: str, mask_path: str) -> QPixmap:
    """Build one themed About pixmap from explicit liquid-mask assets."""

    target = _SETTINGS_THEME.color("about.art.liquid")
    rgba = themed_about_rgba(
        source_path,
        mask_path,
        (target.r, target.g, target.b),
    )
    height, width, _channels = rgba.shape
    image = QImage(
        rgba.data,
        width,
        height,
        int(rgba.strides[0]),
        QImage.Format.Format_RGBA8888,
    ).copy()
    return QPixmap.fromImage(image)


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
        dialog._about_last_card_size = None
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

    more = getattr(dialog, "more_options_btn", None)
    if more is not None:
        set_style_sheet(more, _about_more_style())

    notice = getattr(dialog, "reset_notice_label", None)
    if notice is not None:
        set_style_sheet(notice, _about_notice_style())


class _AboutPage(QWidget):
    """The page itself: its header pictures are sized to it, each time it is shown or changes size."""

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.window()._about_last_card_size = None          # the display it is shown on may have another scale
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
    card_layout.setContentsMargins(24, 12, 24, 24)
    card_layout.setSpacing(12)

    # Header with logo and Shoogle artwork
    header_layout = QHBoxLayout()
    header_layout.setSpacing(16)

    # Store references on dialog for responsive rescaling
    dialog._about_content_card = content_card
    dialog._about_header_layout = header_layout
    dialog._about_logo_label = None
    dialog._about_shoogle_label = None
    dialog._about_logo_source = None
    dialog._about_shoogle_source = None
    dialog._about_last_card_size = None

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
    header_layout.addStretch()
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
    hotkeys_label = QLabel(runtime_keys_html())
    hotkeys_label.setTextFormat(Qt.TextFormat.RichText)
    hotkeys_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    hotkeys_label.setStyleSheet(_about_hotkeys_style())
    dialog._about_hotkeys_label = hotkeys_label
    hotkeys_label.setOpenExternalLinks(False)
    card_layout.addWidget(hotkeys_label)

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
    dialog.more_options_btn = RaisedButton("⋮", "about.more", (4.0, 8.0))
    # Square, as tall as the row's buttons.
    side = dialog.export_settings_btn.sizeHint().height()
    dialog.more_options_btn.setFixedSize(side, side)
    dialog.more_options_btn.setStyleSheet(_about_more_style())
    dialog.more_options_btn.setToolTip("More options")
    dialog.more_options_btn.clicked.connect(dialog._show_more_options_menu)
    button_row.addWidget(dialog.more_options_btn)
    layout.addLayout(button_row)

    _LIVE_ABOUT_DIALOGS.add(dialog)
    return widget


def _header_room(dialog: "SettingsDialog", page: QWidget) -> int:
    """The height the header pictures can have on ``page`` with everything else at its own height."""
    card = dialog._about_content_card
    inside = card.layout()
    width = card.width() - inside.contentsMargins().left() - inside.contentsMargins().right()

    def height(item) -> int:
        if (words := item.widget()) is not None and words.hasHeightForWidth():
            return words.heightForWidth(width)
        return item.sizeHint().height()

    rows = [inside.itemAt(index) for index in range(inside.count())]
    taken = sum(height(item) for item in rows if item.layout() is not dialog._about_header_layout)
    taken += inside.spacing() * (len(rows) - 1) + inside.contentsMargins().top() + inside.contentsMargins().bottom()
    outside = page.layout()
    under = [outside.itemAt(index) for index in range(outside.count())]
    under = [item for item in under if item.widget() is not card and not item.isEmpty()]
    taken += sum(item.sizeHint().height() for item in under) + outside.spacing() * len(under)
    return page.height() - taken - outside.contentsMargins().top() - outside.contentsMargins().bottom()


def update_about_header_images(dialog: "SettingsDialog") -> None:
    """Scale About header images responsively based on dialog width.

    The logo and fish artwork are always scaled down from their source
    resolution using smooth, high-DPI aware transforms and never
    upscaled beyond 100% size. When the settings dialog is narrow the
    images shrink together so they never clip or overlap.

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

    page = card.parentWidget()
    last = getattr(dialog, "_about_last_card_size", None)
    if last and abs(current_width - last[0]) < 12 and abs(page.height() - last[1]) < 12:
        return
    dialog._about_last_card_size = (current_width, page.height())

    available = current_width - card.contentsMargins().left() - card.contentsMargins().right()
    if available <= 0:
        return

    spacing = header_layout.spacing()
    total_w = logo_src.width() + shoogle_src.width()
    if total_w <= 0 or available <= spacing + 10:
        scale = 1.0
    else:
        scale = max(0.5, min(2.0, (available - spacing) / float(total_w)))
    # Nor higher than leaves the words under it their place: squeezed, the page drew them up into the pictures.
    room = _header_room(dialog, page) / float(max(logo_src.height(), shoogle_src.height()))
    scale = min(scale, max(0.4, room))

    try:
        dpr = float(dialog.devicePixelRatioF())
    except Exception:
        logger.debug("[SETTINGS] Exception suppressed")
        dpr = 1.0
    if dpr < 1.0:
        dpr = 1.0

    def _apply(src: QPixmap, label: QLabel, *, y_offset: int = 0) -> None:
        if src is None or src.isNull():
            return

        from ui.widgets.dpr_pixmap import scale_pixmap_for_dpr
        scaled = scale_pixmap_for_dpr(src, src.width() * scale, src.height() * scale, dpr)

        label.setPixmap(scaled)

        logical_w = max(1, int(round(scaled.width() / dpr)))
        logical_h = max(1, int(round(scaled.height() / dpr)))
        label.setMinimumSize(logical_w, logical_h)
        label.setMaximumSize(logical_w, logical_h)
        label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        if y_offset != 0:
            label.setContentsMargins(0, max(0, y_offset), 0, 0)
        else:
            label.setContentsMargins(0, 0, 0, 0)

    _apply(logo_src, logo_label, y_offset=5)
    _apply(shoogle_src, shoogle_label, y_offset=0)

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
