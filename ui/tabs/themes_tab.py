"""The Themes page: one list of Appearance Themes, for the Settings window and the widgets together.

The list shows the catalogue the dialog opened (``ui/appearance_catalog.py``) and the working copy a colour edit under
Widgets makes. Choosing a row goes through ``ui/appearance_selection.py``, which draws the theme and stores it with one
write, so one click is one Undo step. The page owns the two Borderless switches and no theme rule of its own.
"""
from __future__ import annotations

from time import perf_counter_ns
from typing import Optional

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QScrollArea, QVBoxLayout,
                               QWidget)

from core.logging.logger import get_logger
from core.settings.default_contract import WIDGETS_BORDERLESS_KEY, resolve_widgets_borderless
from core.settings.notice_keys import notice_touches
from core.settings.settings_manager import SettingsManager
from core.settings.surface_borders import SETTINGS_BORDERLESS_KEY, resolve_settings_borderless
from ui.appearance_catalog import (
    CUSTOM_APPEARANCE_ID, AppearanceEntry, get_current_appearance_catalog,
)
from ui.appearance_conversion import ConversionReport, conversion_outcome
from ui.appearance_selection import (
    APPEARANCE_ROOT, custom_appearance, read_appearance_state, resolve_stored_appearance, select_appearance,
    toggle_favourite,
)
from ui.appearance_theme import AppearanceTheme
from ui.settings_theme_runtime import apply_settings_borderless
from ui.settings_undo import store_step
from ui.tabs import shared_styles
from ui.tabs.shared_styles import style_group_box
from ui.widgets.theme_filter import ThemeFilterField
from ui.widgets.theme_list import ThemeListWidget
from ui.widgets.two_line_button import TwoLineButton

logger = get_logger(__name__)


def _row_tip(entry: AppearanceEntry) -> str:
    if entry.is_builtin:
        return "Built into SRPSS: it is always here, whatever happens to the theme files."
    return f"{'Your own theme' if entry.user_owned else 'Comes with SRPSS'}: {entry.source_path.name}"


class ThemesTab(QWidget):
    def __init__(self, settings: SettingsManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._settings = settings
        self._loading = False
        self._setup_ui()
        self._populate()
        self.theme_list.currentItemChanged.connect(self._on_theme_chosen)
        self.theme_list.favouriteToggled.connect(self._on_favourite_toggled)
        settings.settings_changed.connect(self._on_store_changed)

    # The page -------------------------------------------------------------------------------------------------------

    def _setup_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        shared_styles.apply_scroll_area_style(scroll)
        self._scroll_area = scroll
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        title = QLabel("Themes")
        shared_styles.apply_shared_label_style(title, "PAGE_TITLE_STYLE")
        layout.addWidget(title)
        layout.addWidget(self._build_group())
        layout.addStretch()
        scroll.setWidget(content)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)

    def _build_group(self) -> QGroupBox:
        group = QGroupBox("Available Themes")
        style_group_box(group)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(10)
        layout.addWidget(self._note(
            "A theme sets the look of the Settings window and of every widget. It applies as soon as you choose it. "
            "Card Surface, Card Border and Header Fill are edited under Widgets → General → Style Overrides."))

        self.borderless_settings_btn = self._borderless_button(
            "Settings", "Removes the Settings window's decorative borders: window, panels, sidebar, bucket headers, "
            "buttons and controls. Input fields keep a readable fill and the connector rails stay. Applies at once.")
        self.borderless_btn = self._borderless_button(
            "Widgets", "Hides every widget border: card, header, Media and Steam outlines. The Card "
            "Border Width and colours are kept. Reset All Colours to Theme, editing the "
            "border width or changing a surface choice under Widgets > General > Style Overrides releases it.")
        self._sync_borderless_buttons()
        self.borderless_settings_btn.toggled.connect(self._on_borderless_settings_toggled)
        self.borderless_btn.toggled.connect(self._on_borderless_toggled)

        self.theme_list = ThemeListWidget()
        self.theme_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        # Root Settings QSS owns the list colours; typography and row geometry are the shared list style.
        shared_styles.apply_settings_list_style(self.theme_list)
        self.theme_list.setMinimumHeight(240)
        self.theme_filter = ThemeFilterField(self.theme_list, height_buddy=self.borderless_btn)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(self.borderless_settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.borderless_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.theme_filter, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(row)
        layout.addWidget(self.theme_list)
        self.theme_status = self._note("")
        layout.addWidget(self.theme_status)
        return group

    @staticmethod
    def _note(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        shared_styles.apply_shared_label_style(label, "INFO_LABEL_STYLE")
        return label

    @staticmethod
    def _borderless_button(target: str, tip: str) -> TwoLineButton:
        button = TwoLineButton("Borderless", target)
        button.setMinimumWidth(200)
        button.setToolTip(shared_styles.wrapped_tooltip(tip))
        return button

    # Borderless: this page's buttons are the one control of each key; every other writer reaches them through the
    # store's change signal ----------------------------------------------------------------------------------------------

    def _on_borderless_toggled(self, checked: bool) -> None:
        self._settings.set(WIDGETS_BORDERLESS_KEY, bool(checked))

    def _on_borderless_settings_toggled(self, checked: bool) -> None:
        self._settings.set(SETTINGS_BORDERLESS_KEY, bool(checked))
        apply_settings_borderless(bool(checked))      # live: re-projects the active theme, every renderer refreshes

    def _sync_borderless_buttons(self) -> None:
        stored = {self.borderless_settings_btn: resolve_settings_borderless(self._settings.get("ui")),
                  self.borderless_btn: resolve_widgets_borderless(
                      {"global": {"borderless": self._settings.get(WIDGETS_BORDERLESS_KEY)}})}
        for button, latched in stored.items():
            if button.isChecked() != latched:
                blocker = QSignalBlocker(button)
                button.setChecked(latched)
                del blocker

    # The list -------------------------------------------------------------------------------------------------------

    def _populate(self) -> None:
        self._catalog = get_current_appearance_catalog()
        self._loading = True
        try:
            self.theme_list.clear()
            for entry in self._catalog.entries:
                self._add_row(entry.theme_id, entry.theme, _row_tip(entry))
        finally:
            self._loading = False
        self._follow_store()

    def _add_row(self, theme_id: str, theme: AppearanceTheme, tip: str) -> None:
        item = QListWidgetItem(theme.name)
        item.setData(Qt.ItemDataRole.UserRole, theme_id)
        item.setToolTip(tip)
        self.theme_list.add_theme_item(item, theme)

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
            self._add_row(CUSTOM_APPEARANCE_ID, theme, "Your edited copy, kept in your settings.")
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

    # What others wrote ------------------------------------------------------------------------------------------------

    def _on_store_changed(self, key, _value) -> None:
        if notice_touches(key, WIDGETS_BORDERLESS_KEY) or notice_touches(key, SETTINGS_BORDERLESS_KEY):
            self._sync_borderless_buttons()
        if key == APPEARANCE_ROOT:                        # a colour edit on the Widgets page wrote the working copy
            self._follow_store()

    def load_from_settings(self) -> None:
        """The Reset, Import and Undo edge; the dialog has already made the active theme follow the store."""
        self._sync_borderless_buttons()
        if get_current_appearance_catalog() is not self._catalog:       # an import brought a theme file with it
            self._populate()
        else:
            self._follow_store()
