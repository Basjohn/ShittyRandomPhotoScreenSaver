"""The Themes page: one list of Appearance Themes, for the Settings window and the widgets together, and behind its
second pill the user's own look over every theme (``ui/tabs/style_overrides.py``).

The list shows the catalogue the dialog opened (``ui/appearance_catalog.py``) and the working copy a colour edit under
Style Overrides makes. Choosing a row goes through ``ui/appearance_selection.py``, which draws the theme and stores it with one
write, so one click is one Undo step. The page owns the two border choices (Settings, Widgets) and no theme rule of its
own.
"""
from __future__ import annotations

import html
from time import perf_counter_ns
from typing import Optional

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from core.logging.logger import get_logger
from core.settings.notice_keys import notice_touches
from core.settings.settings_manager import SettingsManager
from core.settings.surface_borders import (
    BORDERED, BORDERLESS, SETTINGS_BORDERS_KEY, THEME_BORDERS, WIDGETS_BORDERS_KEY, admit_border_choice,
)
from ui.appearance_active import get_active_appearance
from ui.appearance_catalog import (
    CUSTOM_APPEARANCE_ID, AppearanceEntry, get_current_appearance_catalog,
)
from ui.appearance_conversion import ConversionReport, conversion_outcome
from ui.appearance_selection import (
    APPEARANCE_ROOT, custom_appearance, read_appearance_state, resolve_stored_appearance, select_appearance,
    toggle_favourite,
)
from ui.appearance_theme import AppearanceTheme
from ui.appearance_user_files import list_chosen_again, take_off_the_list
from ui.settings_menu_style import build_settings_menu_stylesheet
from ui.settings_theme_runtime import apply_settings_border_choice
from ui.settings_undo import store_step
from ui.tabs import shared_styles
from ui.tabs.section_pills import SectionPills
from ui.tabs.shared_styles import style_group_box
from ui.tabs.style_overrides import StyleOverrides
from ui.widgets.outlined_button import OutlinedButton
from ui.widgets.theme_filter import ThemeFilterField
from ui.widgets.theme_list import ThemeListWidget
from ui.widgets.two_line_button import ThemeChoiceButton

logger = get_logger(__name__)


def _row_tip(entry: AppearanceEntry) -> str:
    if entry.is_builtin:
        return "Built into SRPSS: it is always here, whatever happens to the theme files."
    if entry.user_owned:
        return f"Your own theme: {entry.source_path.name}. Right-click it to take it off the list."
    return f"Comes with SRPSS: {entry.source_path.name}"


class ThemesTab(SectionPills, QWidget):
    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._settings = settings
        self._loading = False
        self._setup_ui()
        self._populate()
        self.theme_list.currentItemChanged.connect(self._on_theme_chosen)
        self.theme_list.favouriteToggled.connect(self._on_favourite_toggled)
        self.theme_list.menuRequested.connect(self._show_row_menu)
        settings.settings_changed.connect(self._on_store_changed)

    # The page -------------------------------------------------------------------------------------------------------

    def _setup_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll, "SLIDER_STYLE")
        self._scroll_area = scroll
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 12)               # both sections fit the smallest window
        layout.setSpacing(16)
        title = QLabel("Themes")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)
        self._build_section_pills(layout, scroll, (
            ("themes", "Themes", self._build_group),
            ("overrides", "Style Overrides", self._build_overrides),
        ))
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(content)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)
        shared_styles.bind_shared_styles(self, "COMBOBOX_STYLE", "SPINBOX_STYLE")      # Style Overrides' controls

    def _build_group(self) -> QGroupBox:
        group = QGroupBox("Available Themes")
        style_group_box(group)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(10)
        layout.addWidget(self._note(
            "A theme sets the look of the Settings window and of every widget. It applies as soon as you choose it. "
            "Your own surfaces, opacities and card colours are under Style Overrides."))

        self.settings_borders_btn = self._borders_button(
            "Settings", "The Settings window's decorative borders: window, panels, sidebar, bucket headers, buttons and "
            "controls. Theme draws them as the theme was made. Bordered and Borderless are your own choice over every "
            "theme. Without borders input fields keep a readable fill and the connector rails stay.")
        self.widget_borders_btn = self._borders_button(
            "Widgets", "Every widget border: card, header, Media and Steam outlines. Theme draws them as the theme was "
            "made. Bordered and Borderless are your own choice over every theme; your Card Border Width and colours are "
            "kept. Under Style Overrides, Reset All Colours to Theme, a new Card Border Width or another surface for cards, "
            "borders or headers shows the borders again.")
        self._sync_border_buttons()
        self.settings_borders_btn.chosen.connect(self._on_settings_borders_chosen)
        self.widget_borders_btn.chosen.connect(self._on_widget_borders_chosen)

        self.theme_list = ThemeListWidget()
        self.theme_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        # Root Settings QSS owns the list colours; typography and row geometry are the shared list style.
        shared_styles.apply_settings_list_style(self.theme_list)
        self.theme_list.setMinimumHeight(240)
        self.theme_filter = ThemeFilterField(self.theme_list, height_buddy=self.widget_borders_btn)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(self.settings_borders_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.widget_borders_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.theme_filter, 1, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self._studio_launcher())
        layout.addLayout(row)
        layout.addWidget(self.theme_list)
        self.theme_status = self._note("")
        layout.addWidget(self.theme_status)
        return group

    def _build_overrides(self) -> StyleOverrides:
        self.style_overrides = StyleOverrides(self._settings)
        return self.style_overrides

    def _studio_launcher(self) -> OutlinedButton:
        """The page's entry to the Theme Studio, as every Visualizer has one to its own."""
        self.studio_btn = OutlinedButton("OPEN STUDIO", role="themes", font_px=14)
        self.studio_btn.setObjectName("themes_open_studio")
        self.studio_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)      # as tall as its row
        self.studio_btn.setToolTip(shared_styles.wrapped_tooltip(
            "Edit the selected theme in the Theme Studio, on the real Settings window and the real widgets. Settings hides "
            "while the Studio is open and returns when it closes."))
        self.studio_btn.clicked.connect(self._open_studio)
        return self.studio_btn

    def _open_studio(self) -> None:
        from ui.studio.appearance.settings_link import open_theme_studio

        open_theme_studio(self)

    @staticmethod
    def _note(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        shared_styles.apply_shared_label_style(label, "INFO_LABEL_STYLE")
        return label

    @staticmethod
    def _borders_button(target: str, tip: str) -> ThemeChoiceButton:
        button = ThemeChoiceButton(target, THEME_BORDERS, ((BORDERED, "Bordered"), (BORDERLESS, "Borderless")))
        button.setMinimumWidth(200)
        button.setToolTip(shared_styles.wrapped_tooltip(tip))
        return button

    # Borders: this page's buttons are the one control of each key; every other writer reaches them through the store's
    # change signal ------------------------------------------------------------------------------------------------------

    def _on_widget_borders_chosen(self, choice: str) -> None:
        with store_step(self, self._settings):
            self._settings.set(WIDGETS_BORDERS_KEY, choice)

    def _on_settings_borders_chosen(self, choice: str) -> None:
        with store_step(self, self._settings):
            self._settings.set(SETTINGS_BORDERS_KEY, choice)
        apply_settings_border_choice(choice)          # live: re-projects the active theme, every renderer refreshes

    def _sync_border_buttons(self) -> None:
        theme = get_active_appearance()
        for button, key, roles in ((self.settings_borders_btn, SETTINGS_BORDERS_KEY, theme.settings.roles),
                                   (self.widget_borders_btn, WIDGETS_BORDERS_KEY, theme.widgets.roles)):
            button.show_choice(admit_border_choice(self._settings.get(key)),
                               BORDERED if roles.get("border.shown", True) else BORDERLESS)

    # The list -------------------------------------------------------------------------------------------------------

    def _populate(self) -> None:
        self._catalog = get_current_appearance_catalog()
        self._loading = True
        try:
            self.theme_list.clear()
            for entry in (*self._catalog.entries, *self._chosen_set_aside()):
                self._add_row(entry.theme_id, entry.theme, _row_tip(entry))
        finally:
            self._loading = False
        self._follow_store()

    def _chosen_set_aside(self) -> list[AppearanceEntry]:
        """The version of a theme that was replaced elsewhere and is still the choice here: it has a row like any other."""
        chosen = read_appearance_state(self._settings).selected_id
        return [entry for entry in self._catalog.set_aside if entry.theme_id == chosen]

    def _add_row(self, theme_id: str, theme: AppearanceTheme, tip: str, order: float | None = None) -> None:
        item = QListWidgetItem(theme.name)
        item.setData(Qt.ItemDataRole.UserRole, theme_id)
        item.setToolTip(tip)
        self.theme_list.add_theme_item(item, theme, order)

    def _row_of(self, theme_id: str) -> int:
        return next((row for row in range(self.theme_list.count())
                     if self.theme_list.item(row).data(Qt.ItemDataRole.UserRole) == theme_id), -1)

    def _sync_working_copy(self, theme: AppearanceTheme | None) -> None:
        """The working copy has a row while there is one, with its own name and colours."""
        row = self._row_of(CUSTOM_APPEARANCE_ID)
        if theme is None:
            if row >= 0:
                self.theme_list.remove_theme_item(row)
        elif row < 0:
            # Above the user's own, under Default Dark.
            self._add_row(CUSTOM_APPEARANCE_ID, theme, "Your edited copy, kept in your settings.", order=0.5)
        else:
            self.theme_list.item(row).setText(theme.name)
            self.theme_list.update_theme_item(self.theme_list.item(row), theme)

    def _follow_store(self) -> None:
        """Show what is stored: the working copy's row, the stars, the selected row and the status line."""
        state = read_appearance_state(self._settings)
        resolution = resolve_stored_appearance(self._settings)
        self._loading = True
        try:
            self._sync_working_copy(custom_appearance(state))
            self.theme_list.set_favourites(set(state.favourites))
            # A theme that is only standing in is not the choice, so no row is: every row can still be chosen.
            self.theme_list.setCurrentRow(-1 if resolution.error else self._row_of(resolution.selected_id))
        finally:
            self._loading = False
        self._sync_border_buttons()                       # the theme's own part of each choice
        self._show_status(resolution.theme, resolution.error)

    def _show_status(self, theme: AppearanceTheme, error: str = "") -> None:
        parts = [error or f"Using {theme.name}."]
        converted = conversion_outcome(self._settings)
        if isinstance(converted, ConversionReport) and (converted.carried or converted.saved):
            parts.append(f"Your earlier theme{' choice was carried over' if converted.carried else 's were kept'}, "
                         "with a backup beside your settings.")
            if converted.lost:
                parts.append(f"Not all of it could be found ({converted.lost}); this is how it looked without that.")
            parts += [f"Kept as your own: {', '.join(saved.name for saved in converted.saved)}."] if converted.saved else []
        issues = self._catalog.issues
        if issues:
            parts.append(f"{len(issues)} theme file{'' if len(issues) == 1 else 's'} could not be read.")
        self.theme_status.setText(" ".join(parts))
        self.theme_status.setToolTip("\n".join(f"{issue.source_path.name}: {issue.error}" for issue in issues))

    # What the user does ---------------------------------------------------------------------------------------------

    def _on_theme_chosen(self, current, previous) -> None:
        if self._loading or current is None:
            return
        started = perf_counter_ns()
        try:
            with store_step(self, self._settings):
                theme = select_appearance(self._settings, str(current.data(Qt.ItemDataRole.UserRole))).theme
        except Exception as exc:
            logger.warning("Theme selection failed for %s: %s", current.text(), exc, exc_info=True)
            self._loading = True
            try:
                self.theme_list.setCurrentItem(previous)
            finally:
                self._loading = False
            self.theme_status.setText(f"Could not apply {current.text()}; the theme you had is still on.")
            return
        self._show_status(theme)
        logger.info("[PERF][THEME_SELECT] theme=%s total=%.2fms", theme.name, (perf_counter_ns() - started) / 1e6)

    def _on_favourite_toggled(self, theme_id: str) -> None:
        self.theme_list.set_favourites(toggle_favourite(self._settings, theme_id))

    def make_row_menu(self, theme_id: str) -> QMenu | None:
        """The menu of a theme of the user's own, not opened; the others have none."""
        entry = self._catalog.entry_by_id(theme_id)
        if entry is None or not entry.user_owned:
            return None
        in_use = theme_id == read_appearance_state(self._settings).selected_id
        menu = QMenu(self)
        menu.setStyleSheet(build_settings_menu_stylesheet())
        action = menu.addAction("In Use: Choose Another Theme to Remove This One" if in_use else f"Remove {entry.name}...")
        action.setEnabled(not in_use)
        return menu

    def _show_row_menu(self, theme_id: str, at: QPoint) -> None:
        menu = self.make_row_menu(theme_id)
        if menu is None:
            return
        chosen = menu.exec(at)
        menu.deleteLater()
        if chosen is not None:
            self._remove_theme(theme_id)

    def _remove_theme(self, theme_id: str) -> None:
        from ui.styled_popup import StyledPopup

        name = self._catalog.entry_by_id(theme_id).name
        if not StyledPopup.question(
                self, "Remove Theme", f"Take {html.escape(name)} off your themes?<br><br>Its file moves to the folder set_aside "
                "beside your themes. Import From a File in the Theme Studio brings it back.", yes_text="Remove", no_text="Cancel"):
            return
        if take_off_the_list(self._settings, theme_id):
            self.follow_catalogue()
        else:
            self.theme_status.setText(f"{name} could not be moved, so it is still here.")

    # What others wrote ------------------------------------------------------------------------------------------------

    def _on_store_changed(self, key, _value) -> None:
        if notice_touches(key, WIDGETS_BORDERS_KEY) or notice_touches(key, SETTINGS_BORDERS_KEY):
            self._sync_border_buttons()
        if key == APPEARANCE_ROOT:          # a colour edit under Style Overrides wrote the working copy, or the Studio saved
            if not self.follow_catalogue():
                self._follow_store()

    def load_from_settings(self) -> None:
        """The Reset, Import and Undo edge; the dialog has already made the active theme follow the store."""
        self._sync_border_buttons()
        self.style_overrides.load_from_settings()
        list_chosen_again(self._settings)                 # back to the version before a save in the Theme Studio
        if not self.follow_catalogue():
            self._follow_store()

    def follow_catalogue(self) -> bool:
        """Show the themes there are now, if an import or the Theme Studio brought or replaced one; whether it did."""
        if get_current_appearance_catalog() is self._catalog:
            return False
        self._populate()
        return True
