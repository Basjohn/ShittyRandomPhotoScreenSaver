"""A widget's Settings page out of its spec (``core/settings/widget_settings.py``): a ``SpecPage`` with what only cards
have, their place, their margin and the sizes that Edit takes over.

The Widgets tab keeps the values. It stores what the user changed, each value under its own key
(``WidgetsTab._save_settings_now``). A page stands on the tab under ``WidgetSettings.page_attr`` and each of its controls
under ``control_attr``: the owners of what every page has (the note while Edit owns a size, the display assignment) find
them there.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QLabel, QSpinBox, QVBoxLayout, QWidget

from core.settings.section_spec import Control
from core.settings.widget_settings import Game, Line, Margin, Place, WidgetSettings
from rendering.widget_descriptors import (
    CUSTOM_POSITION_OPTION_LABEL, get_widget_position_option_labels, get_widget_runtime_descriptor,
)
from ui.tabs.shared_styles import STATUS_LABEL_STYLE, add_aligned_row, add_pair_row, add_row_note, create_inline_label
from ui.tabs.spec_page import Field, SpecPage
from ui.widgets import StyledComboBox

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab


class TabStore:
    """The Widgets tab as a page's store (``PageStore``): what it loaded last, and its save a moment after the last
    change. ``page_id``: under it the tab remembers which headings are open."""

    def __init__(self, tab: "WidgetsTab", page_id: str) -> None:
        self._tab, self._page_id = tab, page_id
        self.widgets: Mapping[str, Any] = {}
        #: What the user changed and the tab has not stored yet, for each section.
        self.changed: defaultdict[str, dict[str, Any]] = defaultdict(dict)

    def values(self, section: str) -> Mapping[str, Any]:
        stored = self.widgets.get(section)
        return stored if isinstance(stored, Mapping) else {}

    def defaults(self, section: str) -> Mapping[str, Any]:
        return self._tab._widget_defaults[section]

    def done(self, section: str, key: str, before: Any, after: Any) -> None:
        if not self._tab._loading:
            self.changed[section][key] = after
            self._tab._save_settings()

    def heading_open(self, heading: str) -> bool:
        return self._tab.get_widget_bucket_state(self._page_id, heading)

    def set_heading(self, heading: str, is_open: bool) -> None:
        self._tab.set_widget_bucket_state(self._page_id, heading, is_open)


def _game(control: Game) -> Field | None:
    """One game, by its number."""
    if control.several:
        return None
    number = QSpinBox()
    number.setRange(0, 2_147_483_647)
    number.setSpecialValueText("Not set")
    return Field(number, number.valueChanged, lambda game: number.setValue(min(game or 0, number.maximum())),
                 lambda: number.value() or None)


class WidgetPage(SpecPage):
    """The rows of one widget's section."""

    own_kinds = MappingProxyType({Game: _game})
    spec: WidgetSettings

    def __init__(self, spec: WidgetSettings, tab: "WidgetsTab", among: QVBoxLayout | None = None,
                 store: TabStore | None = None) -> None:
        self._tab = tab
        setattr(tab, spec.page_attr, self)
        super().__init__(spec, store or TabStore(tab, spec.widget_id), among)

    @property
    def changed(self) -> dict[str, Any]:
        """What the user changed here and the tab has not stored yet."""
        return self._store.changed[self.spec.widget_id]

    def _page_of(self, section: WidgetSettings, rows: QVBoxLayout) -> SpecPage:
        return WidgetPage(section, self._tab, rows, self._store)

    def _add_switch(self, rows: QVBoxLayout) -> None:
        if self.spec.line is None:                          # the line has it
            super()._add_switch(rows)

    def _add(self, key: str, field: Field) -> QWidget:
        setattr(self._tab, self.spec.control_attr(key), field.widget)
        return super()._add(key, field)

    def _add_half(self, half: QVBoxLayout, control: Control | Margin) -> None:
        if isinstance(control, Margin):
            self.add_labelled(half, control.box.label, "margin", self.make(control.box))
        else:
            super()._add_half(half, control)

    def _add_row(self, rows: QVBoxLayout, row) -> None:
        if isinstance(row, Line):
            line, _label = add_aligned_row(rows, row.label)
            line.addWidget(self._add(self.spec.switch.key, self.make(self.spec.switch)))
            for label, key, field in (("Position:", "position", self._position()), ("Display:", "monitor", self._monitor())):
                line.addWidget(create_inline_label(label))
                line.addWidget(self._add(key, field))
            line.addStretch()
            self.add_labelled(rows, row.control.label, row.control.key, self.make(row.control))
        elif isinstance(row, Place):
            position_half, display_half = add_pair_row(rows)
            position, display = self._position(), self._monitor()
            position.widget.setToolTip(row.position_tip)
            display.widget.setToolTip(row.display_tip)
            self.add_labelled(position_half, "Position:", "position", position)
            self.add_labelled(display_half, "Display:", "monitor", display)
            if row.stacks is not None:
                status = QLabel("")
                status.setStyleSheet(STATUS_LABEL_STYLE)
                add_row_note(rows, status)
                setattr(self._tab, self.spec.stack_status_attr, status)
        else:
            super()._add_row(rows, row)

    def _position(self) -> Field:
        combo = StyledComboBox()
        combo.addItems(list(get_widget_position_option_labels(self.spec.widget_id)))
        if get_widget_runtime_descriptor(self.spec.widget_id).position_settings_key:     # Custom is the other card's to choose
            self._tab._set_combo_item_enabled(combo, CUSTOM_POSITION_OPTION_LABEL, False)
        return Field(combo, combo.currentTextChanged, lambda value: self._tab._set_combo_text(combo, str(value)),
                     combo.currentText)

    def _monitor(self) -> Field:
        combo = StyledComboBox()
        combo.addItems(["ALL", "1", "2", "3"])
        return Field(combo, combo.currentTextChanged, lambda value: self._tab._set_combo_text(combo, str(value)),
                     lambda: self._tab._monitor_value_from_combo(self.spec.widget_id, combo))

    def _enable(self, widget: QWidget, on: bool) -> None:
        self._tab._set_custom_lock_aware_enabled(widget, on)            # Edit greys a size too, and neither undoes the other

    def _follow_rules(self) -> None:
        super()._follow_rules()
        for section in self._sections:
            if get_widget_runtime_descriptor(section.spec.widget_id).position_settings_key == self.spec.widget_id:
                section._placed_by_edit(self._fields["position"].said() == CUSTOM_POSITION_OPTION_LABEL)

    def _placed_by_edit(self, by_edit: bool) -> None:
        """Edit places this card together with the page's own. While it does, the box here says so and the page's has the
        way back; else it shows this card's corner. It never offers Custom (``_position``)."""
        position = self._fields["position"]
        if position.said() != CUSTOM_POSITION_OPTION_LABEL:
            self._corner = position.said()
        with QSignalBlocker(position.widget):
            position.show(CUSTOM_POSITION_OPTION_LABEL if by_edit else self._corner)
        position.widget.setEnabled(not by_edit)
        position.widget.setToolTip("Edit placed it together with the first one. Give the first one a corner again, then "
                                   "choose this one's." if by_edit else "")

    def load(self, widgets: Mapping[str, Any]) -> None:
        """Show what ``widgets`` holds. What was changed and not stored is given up."""
        self._store.widgets = widgets
        self.show()

    def _show(self) -> None:
        if self.spec.line is not None:                      # where Custom is stored for it, by whatever hand
            self._corner = self._store.defaults(self.spec.widget_id)["position"]
        super()._show()
        self.changed.clear()

    def _values(self, stored: Mapping[str, Any], defaults: Mapping[str, Any]) -> Mapping[str, Any]:
        """The place as it is stored: its owners admit it. The margin is a number like any other."""
        values = {key: stored.get(key, defaults[key]) for key in ("position", "monitor") if key in self._fields}
        if self.spec.margin is not None:
            values["margin"] = self.spec.margin.box.admit(stored.get("margin", defaults["margin"]), defaults["margin"])
        return {**super()._values(stored, defaults), **values}

    def _changed(self, key: str) -> None:
        super()._changed(key)
        if key in self.spec.stack_keys and not self._tab._loading and not self._fields[key].typed:
            self._tab._update_stack_status()

    def stored(self, values: Mapping[str, Any]) -> None:
        """``values`` are in the store now; what was changed again meanwhile still is not."""
        for key, value in values.items():
            if key in self.changed and self.changed[key] == value:
                del self.changed[key]
        if any(self._fields[key].typed for key in self.spec.stack_keys & values.keys()):
            self._tab._update_stack_status()                    # every card is estimated: once it is typed, not at each letter


def build_widget_page(spec: WidgetSettings, tab: "WidgetsTab") -> QWidget:
    return WidgetPage(spec, tab).widget


def load_widget_page(spec: WidgetSettings, tab: "WidgetsTab", widgets: Mapping[str, Any]) -> None:
    getattr(tab, spec.page_attr).load(widgets)


__all__ = ["TabStore", "WidgetPage", "build_widget_page", "load_widget_page"]
