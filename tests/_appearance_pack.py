"""A small theme root made for a test: older pairs, the documents made from them, and the store that chose them.

Generated, never the shipped files: a test of the conversion or the catalogue must not depend on what SRPSS ships.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ui.appearance_older_files import SHIPPED_OLDER_THEMES, file_mark, read_shipped_marks
from ui.appearance_older_themes import OLDER_DEFAULT_SETTINGS_ID, shipped_appearance_id
from ui.appearance_catalog import appearance_filename
from ui.appearance_projection import appearance_from_projections
from ui.appearance_theme import save_appearance_file
from ui.settings_theme_io import save_settings_theme_file
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.widget_theme_io import save_widget_theme_file, widget_theme_to_payload
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

DEFAULT_STEM = OLDER_DEFAULT_SETTINGS_ID.removeprefix("file:").removesuffix(".srtheme")


def settings_theme(name: str, shade: int):
    return replace(DEFAULT_DARK_SETTINGS_THEME, name=name,
                   colors={**DEFAULT_DARK_SETTINGS_THEME.colors, "panel.group.surface": Rgba(shade, 20, 60, 200)})


def widget_theme(name: str, shade: int, *, theme_id: str, link: str | None):
    return replace(DEFAULT_DARK_WIDGET_THEME, name=name, theme_id=theme_id, linked_settings_theme_id=link,
                   surface_material="glass",
                   colors={**DEFAULT_DARK_WIDGET_THEME.colors, "card.background": Rgba(shade, 40, 10, 180)})


class Pack:
    """``themes/`` of a test, and what the older settings called its themes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "widgets").mkdir(parents=True)
        self.pairs = {}
        for number, stem in enumerate((DEFAULT_STEM, "Alpha [Duo] [Glass]", "Beta [Mica]"), 1):
            self.add_pair(stem, number * 40)

    def add_pair(self, stem: str, shade: int, *, shipped: bool = True, once: bool = False):
        """The older files of one theme. ``shipped``: SRPSS ships it now. ``once``: it shipped these files earlier.
        Neither: its user made them."""
        window = settings_theme(stem, shade)
        cards = widget_theme(stem, shade, theme_id=self.widget_id(stem), link=self.settings_id(stem))
        save_settings_theme_file(window, self.root / f"{stem}.srtheme")
        save_widget_theme_file(cards, self.root / "widgets" / f"{stem}.srwtheme")
        self.pairs[stem] = (window, cards)
        if shipped or once:
            self.mark_as_shipped(f"{stem}.srtheme", f"widgets/{stem}.srwtheme")
        if shipped:
            theme_id = shipped_appearance_id(stem)
            save_appearance_file(appearance_from_projections(window, cards, theme_id=theme_id, name=stem),
                                 self.root / appearance_filename(theme_id))
        return window, cards

    def mark_as_shipped(self, *names: str) -> None:
        marks = read_shipped_marks(self.root).union(file_mark(name, (self.root / name).read_bytes()) for name in names)
        (self.root / SHIPPED_OLDER_THEMES).write_text("\n".join(sorted(marks)), encoding="utf-8")

    @staticmethod
    def settings_id(stem: str) -> str:
        return f"file:{stem}.srtheme"

    @staticmethod
    def widget_id(stem: str) -> str:
        return f"mirror:file:{stem}.srtheme"

    def older_settings(self, stem: str, widgets: str | None = None, *, custom=None, favourites=None) -> dict:
        """The two older roots: ``stem`` linked, or with the Widget theme ``widgets`` ("custom" for the Custom one)."""
        ui = {"settings_theme_selection": self.settings_id(stem)}
        if favourites is not None:
            ui["theme_favourites"] = favourites
        widget = {"keep_synced": widgets is None, "custom": custom,
                  "selected_id": widgets if widgets == "custom" else self.widget_id(widgets or stem)}
        return {"ui": ui, "widget_theme": widget}

    def custom_payload(self, stem: str, shade: int) -> dict:
        """The Custom an edit of ``stem``'s Card Border made."""
        cards = self.pairs[stem][1]
        return widget_theme_to_payload(replace(
            cards, theme_id="custom", name="Custom", colors={**cards.colors, "card.border": Rgba(shade, shade, 9, 255)}))
