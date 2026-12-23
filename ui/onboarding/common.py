"""Small Settings controls shared by Guided Setup and Quick Start."""
from pathlib import Path

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QLabel, QPushButton, QCheckBox, QListWidget,
    QScrollArea, QStyle, QStyleOptionButton, QStyledItemDelegate, QStyleOptionViewItem, QSizePolicy, QVBoxLayout, QWidget)

from ui.tabs import shared_styles
from ui.widgets.continuous_border import OutlinedListWidget
from ui.widgets.dpr_pixmap import scale_pixmap_for_dpr
from utils.text_utils import title_case  # noqa: F401  (the one SRPSS Title Case rule, re-exported)

SILENCE_TEXT = (
    "When SRPSS has no image sources, show the simple No Image Sources popup "
    "instead of opening Guided Setup automatically."
)

# The running saver's number keys, for the pages that save and load slots.
SLOT_KEYS_HELP = (
    "On the saver, 1–9 and 0 show a slot; the same number again loads it. "
    "Shift with a number saves to it; a used slot asks for the same press again first."
)


def font_with_point_delta(widget: QWidget, delta: float, *, minimum_points: float = 1.0) -> QFont:
    """Adjust a painted label without converting a QSS pixel font into -1 pt."""

    font = widget.font()
    if font.pixelSize() > 0:
        pixels_per_point = widget.logicalDpiY() / 72.0
        font.setPixelSize(max(1, round(minimum_points * pixels_per_point),
                              round(font.pixelSize() + delta * pixels_per_point)))
    else:
        font.setPointSizeF(max(minimum_points, font.pointSizeF() + delta))
    return font


def asset_path(name: str) -> str:
    """Return one lazy Guided Setup QRC path without filesystem extraction."""

    from ui.resources.onboarding_assets import onboarding_resource_path

    return onboarding_resource_path(name)


def asset_bytes(name: str) -> bytes:
    """Read a non-image Guided Setup resource from the lazy QRC pack."""

    from ui.resources.onboarding_assets import onboarding_resource_bytes

    return onboarding_resource_bytes(name)


class CopyLabel(QLabel):
    """A wrapped Settings label whose text always follows the Title Case rule."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setText(text)

    def setText(self, text):  # type: ignore[override]
        super().setText(title_case(text))


def text_label(text: str, *, heading=False, emphasis=False) -> QLabel:
    """A wrapped page label: a page heading, ordinary info copy, or emphasised (bold) info copy."""
    label = CopyLabel(text)
    label.setWordWrap(True)
    role = "PAGE_TITLE_STYLE" if heading else "INFO_LABEL_EMPHASIS_STYLE" if emphasis else "INFO_LABEL_STYLE"
    shared_styles.apply_shared_label_style(label, role)
    return label


def action(text: str, callback) -> QPushButton:
    # Settings' ordinary button semantics: theme surface at rest, hover surface
    # on hover. No wizard button is permanently emphasized (a filled accent pill
    # reads as a stuck hover).
    from ui.widgets.outlined_button import OutlinedButton
    button = OutlinedButton(title_case(text), role="secondary")
    button.setMinimumHeight(36)
    button.clicked.connect(lambda _checked=False: callback())
    return button


class _RowCheck(QCheckBox):
    """A list row's circle: only the indicator toggles. A press on the name is ignored here, so it reaches the list,
    which selects the row (and shows its preview), as a press beside the name does."""

    def hitButton(self, pos) -> bool:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        return self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self).contains(pos)


def checkbox(text: str, parent=None, *, cls=QCheckBox) -> QCheckBox:
    check = cls(title_case(text), parent)
    check.setProperty("circleIndicator", True)
    shared_styles.bind_shared_styles(check, "CIRCLE_CHECKBOX_STYLE")
    return check


class _CheckRowDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        cell = self.parent().gridSize()                        # in columns a row fills its cell
        return cell if cell.isValid() else super().sizeHint(option, index)

    def paint(self, painter, option, index):
        # The real shared QCheckBox owns the label and indicator. Keep the
        # native list selection/keyboard surface without painting them twice.
        style_option = QStyleOptionViewItem(option)
        self.initStyleOption(style_option, index)
        style_option.text = ""
        style_option.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, style_option, painter, option.widget)


class CheckList(OutlinedListWidget):
    """Selectable preview rows using Settings' actual circular checkboxes; ``columns`` of them, read line by line."""
    def __init__(self, parent=None, *, columns: int = 1, row_height: int = 46):
        super().__init__(parent)
        self._columns, self._row_height = columns, row_height
        if columns > 1:
            self.setFlow(OutlinedListWidget.Flow.LeftToRight)
            self.setWrapping(True)
            self.setResizeMode(OutlinedListWidget.ResizeMode.Adjust)
        self.setItemDelegate(_CheckRowDelegate(self))
        self.itemChanged.connect(self._sync_check)

    def resizeEvent(self, event):
        if self._columns > 1:
            cell = QSize(self.viewport().width() // self._columns, self.whole_rows(self._row_height))
            if cell != self.gridSize():
                self.setGridSize(cell)
                self.scheduleDelayedItemsLayout()
        super().resizeEvent(event)

    def addItem(self, item):
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        super().addItem(item)
        check = checkbox(item.text(), self, cls=_RowCheck)
        # Row checkboxes never take focus: inside Settings a focusable row was
        # focused by merely hovering it, which made it current and scrolled the
        # list under the cursor. The list keeps focus; Space toggles the row.
        check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        check.setToolTip(item.toolTip())
        check.setChecked(item.checkState() == Qt.CheckState.Checked)
        item.setSizeHint(QSize(0, max(self._row_height, check.sizeHint().height())))
        self.setItemWidget(item, check)
        check.toggled.connect(lambda value: self._toggle_item(item, value))

    def _toggle_item(self, item, checked):
        control = self.itemWidget(item)
        if control is not None and not control.isEnabled():
            return
        self.setCurrentItem(item)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def _sync_check(self, item):
        check = self.itemWidget(item)
        if check is not None:
            with QSignalBlocker(check):
                check.setChecked(item.checkState() == Qt.CheckState.Checked)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and self.currentItem() is not None:
            item = self.currentItem()
            self._toggle_item(item, item.checkState() != Qt.CheckState.Checked)
            event.accept()
        else:
            super().keyPressEvent(event)


def silence_check(settings, label: str = "Hide This From Now On") -> QCheckBox:
    check = checkbox(label)
    check.setToolTip(SILENCE_TEXT)
    check.setChecked(bool(settings.get("sources.guided_setup_silenced")))
    check.toggled.connect(lambda checked: settings.set("sources.guided_setup_silenced", checked))
    return check


class ImagePanel(QLabel):
    """Decode once; rescale on geometry/DPR changes, never from paintEvent.

    ``upscale=False`` (previews) never draws more than one source pixel per
    physical pixel: a small preview stays sharp at its true size instead of
    being stretched blurry on a high-DPI display.

    ``frame_at``: how far in from the label's left edge the picture itself starts, whatever its size. The files carry
    a soft shadow all round, so left to itself a picture stands to the right of the words above and below it.
    """
    def __init__(self, path: str | Path, parent=None, *, upscale=True, frame_at: int | None = None):
        super().__init__(parent)
        self._upscale, self._frame_at = upscale, frame_at
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(160, 120)
        self._source = QPixmap(str(path))
        if self._source.isNull():
            raise FileNotFoundError(f"Guided Setup image missing or unreadable: {path}")
        self._last_scale = self._shadow = None

    def set_source(self, path: str | Path):
        source = QPixmap(str(path))
        if source.isNull():
            raise FileNotFoundError(f"Guided Setup image missing or unreadable: {path}")
        self._source = source
        self._last_scale = self._shadow = None
        self._rescale()

    def minimumSizeHint(self):
        return QSize(160, 120)

    def sizeHint(self):
        return QSize(400, 240)

    def _rescale(self):
        if not hasattr(self, "_source"):
            return
        key = (self.width(), self.height(), self.devicePixelRatioF())
        if key != self._last_scale:
            self._last_scale = key
            width, height, dpr = key
            if not self._upscale:
                dpr = max(1.0, dpr)
                width = min(width, self._source.width() / dpr)
                height = min(height, self._source.height() / dpr)
            shown = scale_pixmap_for_dpr(self._source, width, height, key[2])
            if self._frame_at is not None:
                ratio = shown.devicePixelRatio()
                surplus = round(self._shadow_width() * shown.width() / self._source.width() - self._frame_at * ratio)
                if surplus > 0:                                  # the shadow's faint outer rim
                    shown = shown.copy(surplus, 0, shown.width() - surplus, shown.height())
                self.setContentsMargins(max(0, round(-surplus / ratio)), 0, 0, 0)
            self.setPixmap(shown)

    def _shadow_width(self) -> int:
        """Pixels of shadow left of the picture in its file, read once on its middle line."""
        if self._shadow is None:
            line = self._source.copy(0, self._source.height() // 2, self._source.width(), 1).toImage()
            self._shadow = next((x for x in range(line.width()) if line.pixelColor(x, 0).alpha() >= 250), 0)
        return self._shadow

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._rescale()
        return result


class Page(QWidget):
    def __init__(self, settings, parent=None, *, scrollable=False):
        super().__init__(parent)
        self.settings = settings
        content = QWidget(self) if scrollable else self
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(16, 12, 16, 12)
        self.body.setSpacing(16)
        shared_styles.bind_shared_styles(self, "CIRCLE_CHECKBOX_STYLE", "SPINBOX_STYLE", "COMBOBOX_STYLE", "SLIDER_STYLE")
        if scrollable:
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            shared_styles.apply_scroll_area_style(scroll)
            scroll.setWidget(content)
            self.scroll_area = scroll
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(scroll)

    def refresh(self):
        """Called on page entry; construction must never write settings."""

    def can_continue(self):
        return True

    def leave(self):
        return True

    def resolve_leave(self):
        """Before navigating away (Back or Next): False keeps this page in view."""
        return True
