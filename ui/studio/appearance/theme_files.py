"""What the Theme Studio's Save, Export and Import do with this profile's themes, and what they ask.

``ui/appearance_user_files.py`` does the work: files, choice and rollback. This is its Studio side: which document a draft
belongs to, the questions (Settings' own prompts and file dialogs, which stay over the Studio), and what the user is told
when something could not be done. A save is one Undo step in Settings.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import html
from pathlib import Path
import re

from PySide6.QtWidgets import QFileDialog, QLineEdit

from core.logging.logger import get_logger
from ui.appearance_catalog import (
    CUSTOM_APPEARANCE_ID, AppearanceEntry, appearance_folders, get_current_appearance_catalog, plain_name,
)
from ui.appearance_theme import APPEARANCE_FILE_EXTENSION, AppearanceTheme
from ui.appearance_user_files import export_appearance, keep_and_choose, keep_unchosen, read_appearance
from ui.settings_undo import store_step

logger = get_logger(__name__)

#: The ID of a draft that came out of a file: no theme here, so a save makes a new one of the user's own.
IMPORTED = "imported"
SAVE, DISCARD, KEEP_EDITING = "save", "discard", "keep"
_LONGEST_NAME = 60
_FILES = f"SRPSS Theme (*{APPEARANCE_FILE_EXTENSION})"
_NOT_IN_A_FILE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def _reason(exc: Exception) -> str:
    """What went wrong, for the user: the system's words for a file, the loader's own for what is in it."""
    if isinstance(exc, UnicodeDecodeError):
        return "it is not a text file"
    return (exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)).strip().rstrip(".")


class ThemeFiles:
    """The themes of the profile whose Settings page ``page`` is."""

    def __init__(self, page) -> None:
        self._page = page
        self._settings = page._settings

    # which theme a draft is of ---------------------------------------------------------------------------------------------
    @staticmethod
    def _entry(theme_id: str) -> AppearanceEntry | None:
        return get_current_appearance_catalog().entry_by_id(theme_id)

    def is_own(self, theme_id: str) -> bool:
        entry = self._entry(theme_id)
        return entry is not None and entry.user_owned

    def origin(self, theme_id: str) -> str:
        """What the theme is, in a few words, for the header."""
        if theme_id == CUSTOM_APPEARANCE_ID:
            return "Your Edited Copy"
        if theme_id == IMPORTED:
            return "From a File"
        entry = self._entry(theme_id)
        if entry is None:
            return ""
        return "Built Into SRPSS" if entry.is_builtin else "Your Own Theme" if entry.user_owned else "Comes With SRPSS"

    # names -----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _taken(name: str, but: str = "") -> bool:
        return any(entry.name.casefold() == name.casefold() for entry in get_current_appearance_catalog().entries
                   if entry.theme_id != but)

    def _free_name(self, theme: AppearanceTheme) -> str:
        """The theme's own name while no other has it, else one that says it is another version of it."""
        if not self._taken(theme.name):
            return theme.name
        base = theme.name if theme.theme_id == IMPORTED else f"{plain_name(theme.name)} (edited)"
        return base if not self._taken(base) else self._numbered(base)

    def _numbered(self, base: str) -> str:
        return next(name for number in range(2, 10_000) if not self._taken(name := f"{base} ({number})"))

    def _ask_name(self, theme: AppearanceTheme) -> str | None:
        name, question = self._free_name(theme), "What is your theme called?"
        while True:
            field = QLineEdit(name)
            field.setObjectName("themeNameInput")
            field.setMaxLength(_LONGEST_NAME)
            field.setMinimumWidth(320)
            field.setAccessibleName("Theme Name")
            field.selectAll()
            if self._popup("Save As Your Own Theme", question, "question", buttons=(("Save", SAVE), ("Cancel", "cancel")),
                           content=field) != SAVE:
                return None
            name = field.text().strip()
            if name and not self._taken(name):
                return name
            question = (f"There already is a theme called {html.escape(name)}. What is yours called?" if name
                        else "A theme needs a name. What is yours called?")
            name = name or self._free_name(theme)

    # save ------------------------------------------------------------------------------------------------------------------
    def save(self, theme: AppearanceTheme, *, as_new: bool = False) -> AppearanceTheme | None:
        """Save the draft and make it the chosen theme. The document as saved, or None when nothing was: the user thought
        better of it, or was told why it did not work. A theme that is not the user's own, and ``as_new``, ask for a name."""
        replaces = theme.theme_id if not as_new and (theme.theme_id == CUSTOM_APPEARANCE_ID or self.is_own(theme.theme_id)) else ""
        if not self.is_own(replaces) or self._taken(theme.name, but=replaces):
            name = self._ask_name(theme)
            if name is None:
                return None
            theme = replace(theme, name=name)
        try:
            return keep_and_choose(self._settings, theme, replaces=replaces, step=lambda: store_step(self._page, self._settings))
        except Exception as exc:
            logger.exception("[THEME_STUDIO] %s was not saved", theme.name)
            self._failed("Theme Not Saved", f"{html.escape(theme.name)} could not be saved: {html.escape(_reason(exc))}.<br><br>"
                                            "Your edits are still here and the theme you had is still on.")
            return None

    def ask_unsaved(self, name: str) -> str:
        """What to do with edits nobody saved: ``SAVE``, ``DISCARD`` or ``KEEP_EDITING`` (closing the question is that)."""
        return self._popup("Unsaved Theme", f"You changed {html.escape(name)} without saving it.", "question",
                           buttons=(("Save", SAVE), ("Discard", DISCARD), ("Keep Editing", KEEP_EDITING))) or KEEP_EDITING

    def keep_unsaved(self, theme: AppearanceTheme) -> None:
        """The Studio ends and nobody can be asked: the draft becomes a theme of its own in the list, not the chosen one."""
        base = f"{plain_name(theme.name)} (unsaved)"
        kept = keep_unchosen(self._settings, replace(theme, name=base if not self._taken(base) else self._numbered(base)))
        logger.info("[THEME_STUDIO] unsaved edits kept as %s (%s)", kept.name, kept.theme_id)

    # to and from a file ----------------------------------------------------------------------------------------------------
    @staticmethod
    def _documents() -> Path:
        folder = Path.home() / "Documents"
        return folder if folder.is_dir() else Path.home()

    def export(self, theme: AppearanceTheme) -> Path | None:
        """Write the draft to a file the user names. None: they named none, or were told why it did not work."""
        name = _NOT_IN_A_FILE_NAME.sub("_", theme.name).strip(" .") or "Theme"
        chosen, _filter = QFileDialog.getSaveFileName(
            self._page, "Export Theme", str(self._documents() / f"{name}{APPEARANCE_FILE_EXTENSION}"), _FILES)
        return self._with_file("Theme Not Exported", chosen,
                               lambda path: export_appearance(theme, path, appearance_folders(self._settings)), "was not written")

    def open_file(self) -> AppearanceTheme | None:
        """A theme out of a file the user names, as a draft that is no theme here yet. None: as ``export``."""
        chosen, _filter = QFileDialog.getOpenFileName(self._page, "Import Theme", str(self._documents()), _FILES)
        return self._with_file("Theme Not Imported", chosen, lambda path: replace(read_appearance(path), theme_id=IMPORTED),
                               "could not be opened", "is not a theme SRPSS can read")

    def _with_file(self, title: str, chosen: str, act: Callable, trouble: str, unreadable: str = ""):
        if not chosen:
            return None
        try:
            return act(Path(chosen))
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("[THEME_STUDIO] %s: %s: %s", title, chosen, exc)
            words = unreadable if unreadable and isinstance(exc, ValueError) else trouble
            self._failed(title, f"{html.escape(Path(chosen).name)} {words}: {html.escape(_reason(exc))}.")
            return None

    # what is asked and told -------------------------------------------------------------------------------------------------
    def _failed(self, title: str, text: str) -> None:
        self._popup(title, text, "error")

    def _popup(self, title: str, text: str, icon: str, *, buttons=(("OK", "ok"),), content=None) -> str | None:
        from ui.styled_popup import StyledPopup

        popup = StyledPopup(self._page, title, text, icon_type=icon, buttons=list(buttons), content=content)
        if content is not None:
            content.setFocus()
        popup.exec()
        popup.deleteLater()                                 # not kept until the page goes; what was typed is still read
        return popup.result_value


__all__ = ["DISCARD", "IMPORTED", "KEEP_EDITING", "SAVE", "ThemeFiles"]
