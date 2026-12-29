"""The Themes page's Style Overrides: what the user says themselves about every card, over whatever theme is chosen.

One row for each surface, one column for each thing it can be given. Surface, opacity and border width are the user's
own and stand over every theme (``widgets.global``; "Theme" and 0 leave a surface to the theme). A colour belongs to the
theme: changing one makes the edited working copy of the selected theme (``edit_widget_color``). These are the only
controls of those keys. Each writes its own key when it is changed and is one Undo step.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
import weakref

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from core.logging.logger import get_logger
from core.settings.default_contract import (
    CARD_BORDER_WIDTH_MAX_PX, CARD_BORDER_WIDTH_MIN_PX, resolve_card_border_width_setting_px,
)
from core.settings.settings_manager import SettingsManager
from core.settings.surface_borders import (
    BORDERED, BORDERLESS, THEME_BORDERS, WIDGETS_BORDERS_KEY, widgets_border_choice,
)
from core.settings.surface_opacity import resolve_opacity_adjust
from core.settings.widget_family_catalog import WIDGET_FAMILY_DESCRIPTORS
from ui.appearance_selection import edit_widget_color
from ui.settings_theme_spec import Rgba
from ui.settings_undo import store_step
from ui.styled_popup import ColorSwatchButton, StyledPopup
from ui.tabs import shared_styles
from ui.tabs.shared_styles import NoWheelSlider, create_inline_label, style_group_box
from ui.widget_theme_active import get_active_widget_theme, subscribe_widget_theme
from ui.widget_visual_roles import resolve_widget_visual_color
from ui.widgets import StyledComboBox
from ui.widgets.outlined_button import OutlinedButton

logger = get_logger(__name__)

_GLOBAL = "widgets.global."
_NO_FILL = Rgba(0, 0, 0, 0)

# Per-widget colours that stand over the theme's: the widgets that take their colours from it at all.
_COLOUR_SECTIONS = tuple(dict.fromkeys(
    widget_id for family in WIDGET_FAMILY_DESCRIPTORS if family.family_id != "visualizers"
    for widget_id in family.member_widget_ids))
_COLOUR_OPACITIES = frozenset({"bg_opacity", "border_opacity"})


@dataclass(frozen=True, slots=True)
class _Surface:
    """One row. ``colour``: the theme's colour of it (token, the picker's title, tooltip). ``material``: its key in
    ``widgets.global`` (key, tooltip). ``opacity``: whose opacity (``<target>_opacity_adjust``)."""

    label: str
    opacity: str
    colour: tuple[str, str, str] | None = None
    material: tuple[str, str] | None = None


_SURFACES = (
    _Surface("Cards", "widget",
             ("card.background", "Choose Shared Widget Card Surface",
              "The theme's card surface. Changing it makes an edited copy of the selected theme; a widget's own card colour "
              "still wins."),
             ("surface_material",
              "Card and Context Menu surface. Theme uses the material the theme was made for (Normal if it names none). "
              "Normal is the plain fill; Acrylic, Glass, Frosted, Mica and Smoked show a softened view of the wallpaper "
              "behind each card, tinted with the theme's card colour. A widget's own Surface Material wins over this.")),
    _Surface("Card Borders", "border_surface",
             ("card.border", "Choose Shared Widget Card Border",
              "The theme's card border. Changing it makes an edited copy of the selected theme; a widget's own border colour "
              "still wins."),
             ("border_surface_mode",
              "Theme gives each border its own card's surface, also where a widget has one of its own. Normal is the flat "
              "border. The others style the border on their own.")),
    _Surface("Headers", "header_surface",
             ("header.fill", "Choose Shared Widget Header Fill",
              "The theme's shared header fill. Changing it makes an edited copy of the selected theme."),
             ("header_surface_mode",
              "Theme follows the widget's own surface. Normal is the header's flat fill. The others style the header on its "
              "own; the card behind it stays as it is.")),
    _Surface("Media Bar", "media_controls", None,
             ("media_controls_surface_mode",
              "The transport bar of Media and of fullscreen Now Playing. Theme follows Media's own surface. Normal is the "
              "bar's flat fill. The Media card itself stays as it is.")),
    _Surface("Settings Window", "settings"),
)


def _is_theme_colour(key: str) -> bool:
    """Whether a widget's ``key`` stands over a colour of the theme (an opacity makes that colour the widget's own)."""
    return key == "color" or key.endswith("_color") or key in _COLOUR_OPACITIES


def reset_widget_colours(settings: SettingsManager) -> tuple[str, ...]:
    """Give every widget the theme's colours again, in one write; the keys that changed.

    A widget's colour at its default is the stored form of "the theme's". The borders a Borderless hid are colours too,
    so it ends. The selected theme, Visualizer colours and everything that is no colour stay."""
    widgets = dict(settings.get("widgets"))                   # its sections are the stored ones; only what changes is made anew
    changed = []
    for section in _COLOUR_SECTIONS:
        stored, defaults = widgets.get(section), settings.get_widget_defaults(section)
        if not isinstance(stored, Mapping) or not defaults:
            continue
        own = [key for key, default in defaults.items() if _is_theme_colour(key) and key in stored and stored[key] != default]
        if own:
            widgets[section] = {**stored, **{key: deepcopy(defaults[key]) for key in own}}
            changed += [f"widgets.{section}.{key}" for key in own]
    if widgets_border_choice(widgets) == BORDERLESS:
        widgets["global"] = {**widgets["global"], "borders": THEME_BORDERS}
        changed.append(WIDGETS_BORDERS_KEY)
    if changed:
        settings.set_widgets_map(widgets)
    return tuple(changed)


class StyleOverrides(QGroupBox):
    """The page. It holds nothing of its own: its controls show the store (``load_from_settings``) and the active theme's
    colours."""

    #: Colours of single widgets were written: whoever shows them reads them again.
    widgetsWritten = Signal()

    def __init__(self, settings: SettingsManager, parent: QWidget | None = None) -> None:
        super().__init__("Style Overrides", parent)
        self._settings = settings
        self.swatches: dict[str, ColorSwatchButton] = {}
        self.materials: dict[str, StyledComboBox] = {}
        self.opacities: dict[str, NoWheelSlider] = {}
        self._opacity_values: dict[str, QLabel] = {}
        style_group_box(self)
        self._build()
        self.load_from_settings()

        page = weakref.ref(self)

        def show_colours(theme) -> None:
            owner = page()
            if owner is not None:
                owner._show_colours(theme)

        unsubscribe = subscribe_widget_theme(show_colours, call_immediately=True)
        self.destroyed.connect(lambda _gone=None: unsubscribe())

    # The page -------------------------------------------------------------------------------------------------------------

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(10)
        note = QLabel("Your own look over every theme. Theme, and an opacity of 0, keep what the theme says. Changing a colour "
                      "makes an edited copy of the theme.")
        note.setWordWrap(True)
        shared_styles.apply_shared_label_style(note, "INFO_LABEL_STYLE")
        layout.addWidget(note)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(3, 1)
        for column, words in enumerate(("Colour", "Surface", "Opacity"), start=1):
            grid.addWidget(create_inline_label(words), 0, column)
        for row, surface in enumerate(_SURFACES, start=1):
            grid.addWidget(create_inline_label(surface.label), row, 0)
            if surface.colour is not None:
                swatch = self._swatch(*surface.colour)
                swatch.setAccessibleName(f"{surface.label} Colour")
                grid.addWidget(swatch, row, 1, Qt.AlignmentFlag.AlignVCenter)
            if surface.material is not None:
                grid.addWidget(self._material(surface.label, *surface.material), row, 2, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(self._opacity(surface), row, 3)
            grid.addWidget(self._opacity_values[surface.opacity], row, 4)
        width_row = len(_SURFACES) + 1
        grid.addWidget(create_inline_label("Card Border Width"), width_row, 0)
        grid.addWidget(self._border_width(), width_row, 1, 1, 2, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.reset_colours_btn = OutlinedButton("Reset All Colours to Theme", role="secondary")
        self.reset_colours_btn.setToolTip(shared_styles.wrapped_tooltip(
            "Give every widget the theme's colours again: each colour chosen for one widget goes. The selected theme and the "
            "choices above stay; Borderless Widgets ends."))
        self.reset_colours_btn.clicked.connect(self._ask_reset)
        grid.addWidget(self.reset_colours_btn, width_row, 3, 1, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(grid)

    def _swatch(self, token: str, title: str, tip: str) -> ColorSwatchButton:
        swatch = self.swatches[token] = ColorSwatchButton(title=title, show_alpha=True)
        swatch.setObjectName(token)
        swatch.setToolTip(shared_styles.wrapped_tooltip(tip))
        swatch.color_changed.connect(self._on_colour)
        return swatch

    def _material(self, label: str, key: str, tip: str) -> StyledComboBox:
        from core.settings.surface_materials import INHERIT, SURFACE_MATERIAL_LABELS, SURFACE_MATERIALS, THEME

        combo = self.materials[key] = StyledComboBox()
        combo.addItem(SURFACE_MATERIAL_LABELS[THEME], THEME if key == "surface_material" else INHERIT)
        for material in SURFACE_MATERIALS:
            combo.addItem(SURFACE_MATERIAL_LABELS[material], material)
        combo.setObjectName(key)
        combo.setStyleSheet("QComboBox { margin-top: 0px; margin-bottom: 0px; }")       # the row centres it by its outline
        combo.setAccessibleName(f"{label} Surface")
        combo.setToolTip(shared_styles.wrapped_tooltip(tip))
        combo.currentIndexChanged.connect(self._on_material)
        return combo

    def _opacity(self, surface: _Surface) -> NoWheelSlider:
        slider = self.opacities[surface.opacity] = NoWheelSlider(Qt.Orientation.Horizontal)
        slider.setRange(-100, 100)
        slider.setObjectName(surface.opacity)
        slider.setMinimumWidth(120)
        slider.setAccessibleName(f"{surface.label} Opacity")
        slider.setToolTip(shared_styles.wrapped_tooltip(
            "-1 is the most see-through, 0 is as the theme made it, +1 is solid. It changes this surface only: text, "
            "shadows and everything around it stay."))
        self._opacity_values[surface.opacity] = create_inline_label("", minimum_width=44)
        slider.valueChanged.connect(self._on_opacity_moved)
        slider.valueCommitted.connect(self._on_opacity)
        return slider

    def _border_width(self) -> QSpinBox:
        spin = self.border_width_spin = QSpinBox()
        spin.setRange(CARD_BORDER_WIDTH_MIN_PX, CARD_BORDER_WIDTH_MAX_PX)
        spin.setSuffix(" px")
        spin.setKeyboardTracking(False)                                      # a typed width counts when it is finished
        spin.setAccessibleName("Card Border Width")
        spin.setToolTip("How thick every card's border is, over every theme.")
        spin.valueChanged.connect(self._on_border_width)
        return spin

    # What the user does ---------------------------------------------------------------------------------------------------

    # Each control's object name is the key it writes; the handlers are one for each kind.

    def _on_colour(self, colour: QColor) -> None:
        token = self.sender().objectName()
        edited = edit_widget_color(self._settings, token, Rgba(*colour.getRgb()))
        self.swatches[token].set_color(QColor(*edited.widgets.colors[token].as_tuple()))        # what was stored

    def _on_material(self, _index: int) -> None:
        key = self.sender().objectName()
        self._store(key, self.materials[key].currentData(), shows_borders=key != "media_controls_surface_mode")

    def _on_border_width(self, width: int) -> None:
        self._store("card_border_width_px", width, shows_borders=True)

    def _on_opacity_moved(self, amount: int) -> None:
        self._opacity_values[self.sender().objectName()].setText(_signed(amount))

    def _on_opacity(self, amount: int) -> None:
        """A drag's end or a key step; the slider records its own Undo step."""
        self._settings.set(f"{_GLOBAL}{self.sender().objectName()}_opacity_adjust", amount / 100)

    def _store(self, key: str, value: object, *, shows_borders: bool) -> None:
        """Write one choice. ``shows_borders``: the user edits something a border is part of, so their Borderless ends: back
        to the theme, or to Bordered over a theme that hides its own."""
        values = {_GLOBAL + key: value}
        if shows_borders and widgets_border_choice(self._settings.get("widgets")) == BORDERLESS:
            values[WIDGETS_BORDERS_KEY] = THEME_BORDERS if get_active_widget_theme().value("border.shown") else BORDERED
        with store_step(self, self._settings):
            self._settings.set_many(values)

    def _ask_reset(self) -> None:
        if not StyledPopup.question(
                self, "Reset Widget Colours to Theme",
                "Give every widget the selected theme's colours again? Card, header, text, separator, Media and Steam colours "
                "chosen for one widget go, and so do its own card opacities. Visualizer colours, layout, shadows and the theme "
                "itself stay.", yes_text="Reset Colours", no_text="Cancel", default_to_yes=False):
            return
        with store_step(self, self._settings):
            changed = reset_widget_colours(self._settings)
        logger.info("[WIDGET_THEME] The user gave %d widget colours back to the theme", len(changed))
        if changed:
            self.widgetsWritten.emit()

    # What is stored -------------------------------------------------------------------------------------------------------

    def load_from_settings(self) -> None:
        from core.settings.surface_materials import NORMAL, THEME, normalize_surface_material
        from rendering.quick.widgets.surface_material import (
            resolve_border_surface_mode, resolve_header_surface_mode, resolve_media_controls_surface_mode,
        )

        widgets = self._settings.get("widgets")
        stored = widgets.get("global") if isinstance(widgets, Mapping) else None
        material = stored.get("surface_material", THEME) if isinstance(stored, Mapping) else THEME
        shown = {"surface_material": normalize_surface_material(material, allow_theme=True) or NORMAL,
                 "border_surface_mode": resolve_border_surface_mode(widgets),
                 "header_surface_mode": resolve_header_surface_mode(widgets),
                 "media_controls_surface_mode": resolve_media_controls_surface_mode(widgets)}
        for key, combo in self.materials.items():
            with QSignalBlocker(combo):
                combo.setCurrentIndex(max(0, combo.findData(shown[key])))
        for target, slider in self.opacities.items():
            with QSignalBlocker(slider):
                slider.setValue(round(resolve_opacity_adjust(widgets, target) * 100))
            self._opacity_values[target].setText(_signed(slider.value()))
        with QSignalBlocker(self.border_width_spin):
            self.border_width_spin.setValue(resolve_card_border_width_setting_px(widgets))

    def _show_colours(self, theme) -> None:
        for token, swatch in self.swatches.items():
            # A theme may leave the header fill to each widget: that shows as no colour until the user gives it one.
            colour = resolve_widget_visual_color(
                theme, token, local_roles={"local.header.fill": _NO_FILL}, fallback=_NO_FILL).color
            swatch.set_color(QColor(*colour.as_tuple()))


def _signed(amount: int) -> str:
    return f"{amount / 100:+.2f}"


__all__ = ["StyleOverrides", "reset_widget_colours"]
