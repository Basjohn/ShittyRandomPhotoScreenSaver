"""A Settings tab whose sections are pills over one page at a time (Display, Accessibility).

The pages are cheap controls with no workers or timers, so they are built together with their tab: the tab's whole load
and save stays atomic, and choosing a pill only shows its page. The pills wear the shared Settings sub-navigation skin,
so every stored theme styles them.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QButtonGroup, QGroupBox, QScrollArea, QVBoxLayout, QWidget

from ui.settings_unseen import show_page
from ui.tabs.page_frame import page_around, pill_row
from ui.widgets.nav_pill import NavPill


class SectionPills:
    """Mixed into the tab's QWidget. The tab calls ``_build_section_pills`` while it builds its content."""

    _section_group: QButtonGroup
    _section_buttons: list[NavPill]
    _section_pages: list[QWidget]
    _section_keys: tuple[str, ...] = ()
    _active_section_index = 0
    _section_scroll: QScrollArea | None = None

    def _build_section_pills(self, layout: QVBoxLayout, scroll: QScrollArea,
                             sections: Sequence[tuple[str, str, Callable[[], QWidget]]]) -> None:
        """Add the pills and then every section's page to ``layout``; the first section shows. ``sections``: each one's
        key (its remembered name), pill label and page builder."""
        nav = pill_row()
        self._section_scroll = scroll
        self._section_group = QButtonGroup(self)
        self._section_group.setExclusive(True)
        self._section_buttons, self._section_pages = [], []
        self._section_keys = tuple(key for key, _label, _builder in sections)
        for index, (_key, label, builder) in enumerate(sections):
            button = NavPill(label)
            self._section_group.addButton(button, index)
            self._section_buttons.append(button)
            nav.addWidget(button)
            built = builder()
            self._section_pages.append(page_around(built) if isinstance(built, QGroupBox) else built)

        layout.addWidget(nav)
        for page in self._section_pages:
            layout.addWidget(page)
        self._section_group.idClicked.connect(self._on_section_changed)
        self._section_buttons[0].setChecked(True)
        self._on_section_changed(0, reset_scroll=False)

    def _on_section_changed(self, index: int, *, reset_scroll: bool = True) -> None:
        """Show exactly one section without rebuilding its controls."""
        if not 0 <= index < len(self._section_pages):
            return
        for page_index, page in enumerate(self._section_pages):
            show_page(page, page_index == index)
        self._active_section_index = index
        if reset_scroll and self._section_scroll is not None:
            self._section_scroll.verticalScrollBar().setValue(0)

    def settings_pages(self) -> dict[QWidget, tuple[str, dict[str, str]]]:
        """Its pages: each one's name and view state (``ui/settings_search_index.py``)."""
        return {page: (button.text(), {"section": key}) for page, button, key in
                zip(self._section_pages, self._section_buttons, self._section_keys)}

    def get_view_state(self) -> dict[str, str]:
        """The selected section, for the dialog's remembered view."""
        return {"section": self._section_keys[self._active_section_index]}

    def restore_view_state(self, state: dict) -> None:
        """Show a previously selected section when it still exists."""
        key = state.get("section") if isinstance(state, dict) else None
        if key not in self._section_keys:
            return
        index = self._section_keys.index(key)
        self._section_buttons[index].setChecked(True)
        self._on_section_changed(index, reset_scroll=False)


__all__ = ["SectionPills"]
