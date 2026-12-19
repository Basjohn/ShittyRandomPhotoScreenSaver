"""The 3D Quality Settings tab: how much quality every 3D transition and 3D Visualizer draws with.

Three pills over one ``scene3d`` settings section, each level storing only its own choice:
**General** (the "All 3D" card: the quality for everything 3D; Auto follows the level recommended for the graphics
card), **3D Transitions** (the "All 3D Transitions" card) and **3D Visualizers** (the "All 3D Visualizers" card, then
one card per active 3D mode in a grid that is two columns where the page is wide and one where it is narrow). A card
holds its Quality as a segmented row and, for a mode, the features its descriptor admits, each drawn by its registry
kind (``ui/tabs/scene3d_quality_card.py``; ``core/settings/scene3d_quality_features.py``). The page grows by cards,
never by a screen-wide row per setting, and each mode's Visualizers section embeds the same card.
``core/settings/scene3d_quality.py`` is the one tier resolver.
A 3D transition's own Anti-aliasing, Bloom and Motion Blur stay on its Transitions page.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.logging.logger import get_logger
from core.settings.defaults import get_default_setting
from core.settings.scene3d_quality import SCENE3D_SECTION, scene3d_entry_key
from core.settings.scene3d_quality_features import QUALITY_FEATURES, mode_quality_features, scene3d_feature_key
from core.settings.settings_manager import SettingsManager
from ui.flow_layout import FlowContainer
from ui.tabs import shared_styles
from ui.tabs.scene3d_quality_card import Scene3DQualityCard, family_card, general_card, mode_card

logger = get_logger(__name__)

PAGES = (("general", "General"), ("transitions", "3D Transitions"), ("visualizers", "3D Visualizers"))
CARD_GAP = 16
MAX_COLUMNS = 2
SCROLLBAR_BAND = 32      # more than any Settings scrollbar's width plus its inset


def scene3d_visualizer_entries() -> tuple[tuple[str, str], ...]:
    """(mode id, display name) of each 3D Visualizer mode with its own tier, from the canonical
    ``scene3d`` section (the defaults own which entries exist)."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor, is_mode_active

    canonical = get_default_setting(SCENE3D_SECTION, missing=None) or {}
    return tuple((mode, get_visualizer_mode_descriptor(mode).display_name) for mode in VISUALIZER_MODE_IDS
                 if scene3d_entry_key(mode) in canonical and is_mode_active(mode))


def scene3d_feature_entries() -> tuple[tuple[str, str, str, str, str], ...]:
    """(key, mode id, display name, feature id, the mode's recipe) for each 3D quality feature an active mode
    admits (its descriptor's membership) that the page shows."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_visualizer_mode_descriptor, is_mode_active

    return tuple((scene3d_feature_key(mode, feature), mode, get_visualizer_mode_descriptor(mode).display_name, feature,
                  recipe)
                 for mode in VISUALIZER_MODE_IDS if is_mode_active(mode)
                 for feature, recipe in mode_quality_features(mode) if QUALITY_FEATURES[feature].shown)


def scene3d_card_modes() -> tuple[str, ...]:
    """The active 3D modes with a card: those with a quality of their own or a feature the page shows, in registry
    order."""
    own = {mode for mode, _name in scene3d_visualizer_entries()}
    featured = {mode for _key, mode, _name, _feature, _recipe in scene3d_feature_entries()}
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS

    return tuple(mode for mode in VISUALIZER_MODE_IDS if mode in own | featured)


class CardGrid(QWidget):
    """Cards in a grid of two columns where the width holds two of them side by side, else one.

    The columns follow the width (and the widest card's least width) on every resize; a reflow happens only when the
    column count changes, so it never loops with the layout it feeds."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: list[QWidget] = []
        self._columns = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(CARD_GAP)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def add_card(self, card: QWidget) -> None:
        card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._cards.append(card)
        self._reflow(force=True)

    def cards(self) -> tuple[QWidget, ...]:
        return tuple(self._cards)

    def columns(self) -> int:
        return self._columns

    def _card_least_width(self) -> int:
        return max((card.minimumSizeHint().width() for card in self._cards), default=0)

    def _fit(self, width: int) -> int:
        least = max(1, self._card_least_width())
        return max(1, min(MAX_COLUMNS, (width + CARD_GAP) // (least + CARD_GAP), len(self._cards) or 1))

    def columns_for(self, width: int, current: int = 0) -> int:
        """The columns ``width`` holds. ``current`` (the columns now drawn) adds a hysteresis band: a scrollbar that
        appears because a column was dropped, or goes because one was added, narrows or widens the page by up to
        ``SCROLLBAR_BAND`` and must not flip the layout back; fewer columns are taken only once the width is that
        much short of holding the current ones."""
        wanted = self._fit(width)
        if current and wanted < current and self._fit(width + SCROLLBAR_BAND) >= current:
            return current
        return wanted

    def _reflow(self, force: bool = False) -> None:
        columns = self.columns_for(self.width(), self._columns)
        if columns == self._columns and not force:
            return
        self._columns = columns
        for card in self._cards:
            self._grid.removeWidget(card)
        for index, card in enumerate(self._cards):
            self._grid.addWidget(card, index // columns, index % columns)
        for column in range(MAX_COLUMNS):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._reflow()

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(self._card_least_width(), 0)      # one column is always possible: never force the page wider


class Scene3DTab(QWidget):
    """General / 3D Transitions / 3D Visualizers quality cards."""

    scene3d_changed = Signal()

    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._cards: list[Scene3DQualityCard] = []
        self._pages: dict[str, QWidget] = {}
        self._mode_grid: CardGrid | None = None
        self._setup_ui()

    # ---- construction -------------------------------------------------------------------

    def _setup_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)
        title = QLabel("3D Quality")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)
        intro = QLabel("How much quality 3D transitions and 3D Visualizers draw with, for this computer.")
        intro.setWordWrap(True)
        shared_styles.apply_shared_label_style(intro, "ACCESSIBILITY_DESC_STYLE")
        layout.addWidget(intro)

        nav = FlowContainer(h_spacing=8, v_spacing=8)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in PAGES:
            button = QPushButton(label)          # the Visualizers page's own tab control (mode pills)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            shared_styles.bind_shared_styles(button, "MODE_TOGGLE_BUTTON_STYLE", base_style="")
            button.clicked.connect(lambda _checked=False, k=key: self.show_page(k))
            self._nav_group.addButton(button)
            self._nav_buttons[key] = button
            nav.addWidget(button)
        layout.addWidget(nav)

        self._pages["general"] = self._page(layout, general_card(self._settings))
        self._pages["transitions"] = self._page(layout, family_card(self._settings, "transitions"))
        visualizers = self._page(layout, family_card(self._settings, "visualizers"))
        grid = CardGrid()
        for mode in scene3d_card_modes():
            card = mode_card(self._settings, mode)
            if card is not None:
                self._track(card)
                grid.add_card(card)
        visualizers.layout().addWidget(grid)
        self._mode_grid = grid
        self._pages["visualizers"] = visualizers

        layout.addStretch(1)
        scroll.setWidget(content)
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.addWidget(scroll)
        self.show_page("general")

    def _track(self, card: Scene3DQualityCard) -> None:
        card.scene3d_changed.connect(self.scene3d_changed.emit)
        self._cards.append(card)

    def _page(self, layout: QVBoxLayout, *cards: Scene3DQualityCard) -> QWidget:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(CARD_GAP)
        for card in cards:
            self._track(card)
            page_layout.addWidget(card)
        layout.addWidget(page)
        return page

    # ---- navigation ---------------------------------------------------------------------

    def show_page(self, key: str) -> None:
        if key not in self._pages:
            raise KeyError(f"unknown 3D Quality page: {key!r}")
        for page_key, page in self._pages.items():
            page.setVisible(page_key == key)
        button = self._nav_buttons[key]
        if not button.isChecked():
            button.setChecked(True)

    def load_from_settings(self) -> None:
        for card in self._cards:
            card.load_from_settings()

    def mode_card(self, mode: str) -> Scene3DQualityCard | None:
        return next((card for card in self._cards if card.objectName() == f"scene3d_card_{mode}"), None)


__all__ = ["CardGrid", "PAGES", "Scene3DTab", "scene3d_card_modes", "scene3d_feature_entries",
           "scene3d_visualizer_entries"]
