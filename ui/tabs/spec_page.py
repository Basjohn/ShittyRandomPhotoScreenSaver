"""A widget's Settings page out of its spec (``core/settings/widget_settings.py``): the rows, what they show, and which
values the user changed. The tab stores those, each under its own key (``WidgetsTab._save_settings_now``).

A section that stands among another one's rows (``WidgetSettings.sections``) is a ``SpecPage`` too, without a box and a
heading of its own: it shows, remembers and stores its own values, and knows nothing of the page around it.

A control stands on the tab under ``WidgetSettings.control_attr`` too: the owners of what every page has (the note while
Edit owns a size, the display assignment) find it there.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib import import_module
from typing import Any, NamedTuple, TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, Qt, SignalInstance
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGroupBox, QLabel, QLineEdit, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from core.settings.controls import Choice, Colour, FontFamily, Slider, Text, Toggle, control_condition
from core.settings.widget_settings import (
    Checks, Control, Explained, Folded, Game, Kept, Line, Margin, Note, Own, Place, Rows, Strength, WhileOff, WidgetSettings,
    words_of,
)
from rendering.widget_descriptors import (
    CUSTOM_POSITION_OPTION_LABEL, get_widget_position_option_labels, get_widget_runtime_descriptor,
)
from ui.tabs.shared_styles import (
    BUCKET_HEADER_SPACING, FIELD_SHADOW_ROOM, STATUS_LABEL_STYLE, NoWheelSlider, add_aligned_row, add_beside_swatch, add_check_columns, add_colour_strength_row, add_font_row, add_pair_row, add_row_note, add_switch_row, apply_shared_label_style,
    bind_shared_styles, build_bucket_toggle, create_inline_label, end_with_column, finalize_bucket_body, fit_group_layout, fit_nested_rows, mark_label_annotation, style_group_box,
)
from ui.settings_reading_order import goes_by
from ui.styled_popup import ColorSwatchButton
from ui.tabs.page_frame import page_around
from ui.widgets import StyledComboBox, StyledFontComboBox

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab


#: How a ``Note`` looks: a shared label style, and what it has besides.
_NOTE_LOOKS = {
    "info": ("INFO_LABEL_STYLE", ""),
    "good": ("STATUS_SUCCESS_LABEL_STYLE", ""),
    "aside": ("TEXT_SECONDARY_COLOR_STYLE", " font-size: 11px; margin-top: 8px;"),
}


@dataclass(frozen=True)
class Field:
    """A control as it stands. ``show`` puts a value on it; ``said`` is the value it stands for."""

    widget: QWidget
    changed: SignalInstance
    show: Callable[[Any], object]
    said: Callable[[], Any]
    value: QLabel | None = None        # the words beside a slider
    fills: bool = False                # it takes the whole of its row
    typed: bool = False                # it changes with every letter


def _field(control: Control) -> Field:
    """The control's widget. A kind no widget's page has needed yet has none, and a rule none has needed is refused: a
    control that ought to go away would only stand there (``Rows`` hides)."""
    if ruled := [rule for rule in ("when", "needs", "bucket") if getattr(control, rule, None)]:
        raise TypeError(f"no widget's page knows {', '.join(ruled)} yet: {control.key!r}")
    if isinstance(control, Toggle):
        check = QCheckBox(control.text)
        check.setProperty("circleIndicator", True)
        field = Field(check, check.toggled, check.setChecked, check.isChecked)
    elif isinstance(control, Slider) and control.integer and control.scale == 1 and not control.tick:
        box = QSpinBox()
        box.setRange(int(control.low), int(control.high))
        box.setSingleStep(control.step)
        box.setSuffix(control.suffix)
        box.setAccelerated(control.accelerated)
        box.setSpecialValueText(control.lowest)
        field = Field(box, box.valueChanged, box.setValue, box.value)
    elif isinstance(control, Slider) and (control.percent or control.tick):
        slider, value = NoWheelSlider(Qt.Orientation.Horizontal), QLabel()
        slider.setRange(control.position(control.low), control.position(control.high))
        slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        slider.setTickInterval(control.tick)
        value.setMinimumWidth(50)
        slider.valueChanged.connect(lambda position: value.setText(control.text(position)))

        def show(number: float) -> None:
            slider.setValue(control.position(number))
            value.setText(control.text(slider.value()))         # a page loads with its signals silent
        field = Field(slider, slider.valueChanged, show, lambda: control.coerce(slider.value() / control.scale), value)
    elif isinstance(control, Slider) and not control.integer:
        number = QDoubleSpinBox()
        number.setRange(control.low, control.high)
        number.setDecimals(control.decimals)
        number.setSingleStep(control.step / control.scale)
        number.setSuffix(control.suffix)
        field = Field(number, number.valueChanged, number.setValue, number.value)
    elif isinstance(control, Colour):
        swatch = ColorSwatchButton(title=control.title, show_alpha=control.alpha)
        field = Field(swatch, swatch.color_changed, lambda value: swatch.set_color(QColor(*value)),
                      lambda: list(swatch.color().getRgb()))
    elif isinstance(control, Choice):
        combo = StyledComboBox()
        for label, value in zip(control.labels or control.choices, control.choices, strict=True):
            combo.addItem(label, value)
        field = Field(combo, combo.currentIndexChanged, lambda value: combo.setCurrentIndex(combo.findData(value)),
                       combo.currentData)
    elif isinstance(control, Kept) and control.offered_by:
        module, _, name = control.offered_by.partition(":")
        names = StyledComboBox()
        for words, value in getattr(import_module(module), name)():
            names.addItem(words, value)

        def show_name(value: str) -> None:
            if names.findData(value) < 0:                       # not one of the list: it is what is stored all the same
                names.addItem(value, value)
            names.setCurrentIndex(names.findData(value))
        field = Field(names, names.currentIndexChanged, show_name, names.currentData)
    elif isinstance(control, Game) and not control.several:
        number = QSpinBox()
        number.setRange(0, 2_147_483_647)
        number.setSpecialValueText("Not set")
        field = Field(number, number.valueChanged, lambda game: number.setValue(min(game or 0, number.maximum())),
                      lambda: number.value() or None)
    elif isinstance(control, FontFamily):
        fonts = StyledFontComboBox()
        field = Field(fonts, fonts.currentFontChanged, lambda name: fonts.setCurrentFont(QFont(name)),
                       lambda: fonts.currentFont().family())
    elif isinstance(control, Text):
        line = QLineEdit()
        line.setPlaceholderText(control.placeholder)
        if control.longest:
            line.setMaxLength(control.longest)
        if control.helped_by:
            module, _, name = control.helped_by.partition(":")
            getattr(import_module(module), name)(line)          # it belongs to the field
        field = Field(line, line.textChanged, line.setText, lambda: line.text().strip(), fills=control.wide, typed=True)
    else:
        raise TypeError(f"no row for {type(control).__name__} {control.key!r}")
    if control.label:                                           # for who hears the page: the label is a widget beside it
        field.widget.setAccessibleName(control.label.rstrip(":"))
    if control.tooltip:
        field.widget.setToolTip(control.tooltip)
    return field


def _has_headings(rows: tuple) -> bool:
    """Whether headings stand among them: those stand further apart than rows."""
    return any(isinstance(row, Folded) or isinstance(row, WidgetSettings) and _has_headings(row.rows) for row in rows)


class _Ruled(NamedTuple):
    """What another control hides or greys, with the terms of each (``control_condition``)."""

    widget: QWidget
    when: tuple = ()
    or_when: tuple = ()
    enabled_when: tuple = ()
    or_enabled_when: tuple = ()


class SpecPage:
    """The rows of one section. ``changed``: what the user changed and the tab has not stored yet. ``among``: the rows of
    the page it stands on, where it is not a page itself, and ``page_id`` is that page's: its headings are remembered
    under it."""

    def __init__(self, spec: WidgetSettings, tab: "WidgetsTab", among: QVBoxLayout | None = None, page_id: str = "") -> None:
        self.spec = spec
        self._page_id = page_id or spec.widget_id
        self.changed: dict[str, Any] = {}
        self._tab = tab
        self._fields: dict[str, Field] = {}
        self._ruled: list[_Ruled] = []
        self._sections: list[SpecPage] = []
        self._shown: list[Callable[[], None]] = []          # what is no setting and is asked anew when the page is
        self._rows: QWidget | None = None
        self._kept: list[tuple[QWidget, QWidget | None, tuple[str, ...]]] = []  # a heading and its rows, or rows; who keeps it
        self._reasons: list[tuple[QWidget, QLabel]] = []
        setattr(tab, spec.page_attr, self)
        if among is None:
            self._build_page()
        else:
            if spec.line is None:
                among.addWidget(self._add(spec.switch.key, _field(spec.switch)))
            if _has_headings(spec.rows) and not all(isinstance(row, Folded) and row.while_on == () for row in spec.rows):
                self._add_rows(among)
            else:
                for row in spec.rows:
                    self._add_row(among, row)
        self._show({})
        for section in (self, *self._sections):
            if switch := section.spec.switch:
                section.field(switch.key).widget.toggled.connect(self._switched)
        for key, field in self._fields.items():
            field.changed.connect(lambda *_said, key=key: self._changed(key))

    def _build_page(self) -> None:
        spec = self.spec
        group = QGroupBox(spec.title)
        style_group_box(group)
        self.widget = page_around(group)
        root = fit_group_layout(QVBoxLayout(group))
        if spec.switch:
            root.addWidget(self._add(spec.switch.key, _field(spec.switch)))
            self._reasons = [self._add_while_off(root, row) for row in spec.while_off]
            self._add_rows(root)
        else:
            for row in spec.rows:
                self._add_row(root, row)

    def _add_rows(self, around: QVBoxLayout) -> None:
        """All of them in a host that goes and comes with the switch."""
        self._rows = QWidget()
        rows = fit_nested_rows(QVBoxLayout(self._rows))
        if _has_headings(self.spec.rows):
            rows.setContentsMargins(0, 0, 0, self.spec.foot)
            rows.setSpacing(BUCKET_HEADER_SPACING)
        for row in self.spec.rows:
            self._add_row(rows, row)
        around.addWidget(self._rows)
        self._go_by_switch(self._rows)

    def _go_by_switch(self, *widgets: QWidget) -> None:
        if self.spec.switch:
            goes_by(widgets, self._fields[self.spec.switch.key].widget)

    def make(self, control: Control) -> Field:
        """The control's widget, greyed as its spec says."""
        field = _field(control)
        self.grey(field.widget, control)
        return field

    def grey(self, widget: QWidget, control: Control) -> None:
        """Grey ``widget`` as the control's spec says; for the widget's own code, whose box is not this page's making."""
        if terms := control_condition(control, "enabled_when"):
            self._ruled.append(_Ruled(widget, enabled_when=terms, or_enabled_when=control_condition(control, "or_enabled_when")))

    def field(self, key: str) -> Field:
        """The control of ``key``, for the widget's own code."""
        return self._fields[key]

    def _follow_rules(self) -> None:
        """What another control hides or greys, by what the controls say now, stored or not."""
        def holds(terms: tuple) -> bool:
            return all(any(self._fields[one].said() in accepted for one in ((key,) if isinstance(key, str) else key))
                       for key, accepted in terms)

        for widget, when, or_when, enabled_when, or_enabled_when in self._ruled:
            if when:
                widget.setVisible(holds(when) or bool(or_when) and holds(or_when))
            if enabled_when:                                    # Edit greys a size too, and neither undoes the other
                self._tab._set_custom_lock_aware_enabled(
                    widget, holds(enabled_when) or bool(or_enabled_when) and holds(or_enabled_when))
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

    def _add(self, key: str, field: Field) -> QWidget:
        self._fields[key] = field
        setattr(self._tab, self.spec.control_attr(key), field.widget)
        return field.widget

    def add_labelled(self, layout: QVBoxLayout, label: str, key: str, field: Field) -> None:
        line, _label = add_aligned_row(layout, label)
        line.addWidget(self._add(key, field), int(field.fills))
        if field.value:
            line.addWidget(field.value)
        elif field.fills:
            line.addSpacing(FIELD_SHADOW_ROOM)
        else:
            line.addStretch()

    def _add_while_off(self, root: QVBoxLayout, row: WhileOff) -> tuple[QWidget, QLabel]:
        switch = self._add(row.toggle.key, _field(row.toggle))
        reason = QLabel(row.reason)
        apply_shared_label_style(reason, "INFO_LABEL_STYLE")
        root.addWidget(switch)
        root.addWidget(reason)
        return switch, reason

    def _add_folded(self, rows: QVBoxLayout, folded: Folded) -> None:
        page_id, tab = self._page_id, self._tab
        toggle, body, inner = build_bucket_toggle(
            rows, folded.title, expanded=tab.get_widget_bucket_state(page_id, folded.key),
            on_toggle=lambda is_open: tab.set_widget_bucket_state(page_id, folded.key, is_open),
            defer_initial_visibility=True, words=words_of(folded))
        if _has_headings(folded.rows):
            inner.setSpacing(BUCKET_HEADER_SPACING)
        for row in folded.rows:
            self._add_row(inner, row)
        finalize_bucket_body(toggle, body)
        self._go_by_switch(toggle, body)
        self._kept.append((toggle, body, (self.spec.widget_id,) if folded.while_on is None else folded.while_on))

    def _add_half(self, half: QVBoxLayout, control: Control | Margin) -> None:
        """A switch has its words itself; anything else stands behind a label."""
        if isinstance(control, Margin):
            self.add_labelled(half, control.box.label, "margin", self.make(control.box))
        elif isinstance(control, Toggle):
            half.addWidget(self._add(control.key, self.make(control)))
        else:
            self.add_labelled(half, control.label, control.key, self.make(control))

    def _add_row(self, rows: QVBoxLayout, row) -> None:
        if isinstance(row, Folded):
            self._add_folded(rows, row)
        elif isinstance(row, Rows):
            host = QWidget()
            inner = fit_nested_rows(QVBoxLayout(host))
            for one in row.rows:
                self._add_row(inner, one)
            rows.addWidget(host)
            self._ruled.append(_Ruled(host, control_condition(row), control_condition(row, "or_when"),
                                      control_condition(row, "enabled_when")))
            if row.while_on:
                self._kept.append((host, None, row.while_on))
        elif isinstance(row, WidgetSettings):
            self._sections.append(SpecPage(row, self._tab, rows, self._page_id))
        elif isinstance(row, Line):
            line, _label = add_aligned_row(rows, row.label)
            line.addWidget(self._add(self.spec.switch.key, _field(self.spec.switch)))
            for label, key, field in (("Position:", "position", self._position()), ("Display:", "monitor", self._monitor())):
                line.addWidget(create_inline_label(label))
                line.addWidget(self._add(key, field))
            line.addStretch()
            self.add_labelled(rows, row.control.label, row.control.key, self.make(row.control))
        elif isinstance(row, Note):
            words, (style, besides) = QLabel(row.words), _NOTE_LOOKS[row.look]
            words.setWordWrap(row.wraps)
            bind_shared_styles(words, style, base_style="", trailing_style=besides)
            mark_label_annotation(words, row.look == "info")                    # it hangs on no branch of the fold
            rows.addWidget(words)
        elif isinstance(row, Explained):
            line, _label = add_aligned_row(rows, row.control.label)
            line.addWidget(self._add(row.control.key, self.make(row.control)))
            words = create_inline_label(row.words)
            apply_shared_label_style(words, "INFO_LABEL_STYLE")
            line.addWidget(words)
            line.addStretch()
        elif isinstance(row, Own):
            module, _, name = row.built_by.partition(":")
            made = getattr(import_module(module), name)(self, rows, row.control)
            if row.control is None:
                self._shown.append(made)
                return
            widget = self._add(row.control.key, made)
            if not widget.accessibleName():
                widget.setAccessibleName(row.control.label.rstrip(":"))
        elif isinstance(row, Strength):
            colour, opacity = self.make(row.colour), self.make(row.opacity)
            add_colour_strength_row(rows, row.label, self._add(row.colour.key, colour),
                                    self._add(row.opacity.key, opacity), opacity.value)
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
        elif isinstance(row, Checks):
            if row.says:
                says = QLabel(row.says)
                apply_shared_label_style(says, "INFO_LABEL_STYLE")
                rows.addWidget(says)
            columns = add_check_columns(rows, row.columns)
            for toggle in row.toggles:
                columns.addWidget(self._add(toggle.key, self.make(toggle)))
        elif not isinstance(row, tuple):
            self._add_half(rows, row)
        elif isinstance(row[0], FontFamily):
            add_font_row(rows, *(self._add(control.key, self.make(control)) for control in row))
        elif isinstance(row[0], Colour):
            line, _label = add_aligned_row(rows, row[0].label)
            line.addWidget(self._add(row[0].key, self.make(row[0])))
            thing = row[0].label.partition(" ")[0] + " "
            for control in row[1:]:                          # the row names its thing once: "Boundary Colour", "Thickness"
                widget = self._add(control.key, self.make(control))
                widget.setAccessibleName(control.label.rstrip(":"))
                add_beside_swatch(line, control.label.removeprefix(thing), widget)
            line.addStretch()
        elif isinstance(row[0], Toggle) and isinstance(row[1], Colour):
            line = add_switch_row(rows, self._add(row[0].key, self.make(row[0])))       # the switch names its colour too
            swatch = self._add(row[1].key, self.make(row[1]))
            swatch.setAccessibleName(row[1].label.rstrip(":"))
            line.addWidget(swatch)
            line.addStretch()
        else:
            for half, control in zip(add_pair_row(rows), row, strict=True):
                self._add_half(half, control)
                if isinstance(control, Text):
                    end_with_column(self._fields[control.key].widget)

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

    def load(self, widgets: Mapping[str, Any]) -> None:
        """Show what ``widgets`` holds, each value admitted. What was changed and not stored is given up."""
        for section in self._sections:                          # first: what the page keeps goes by their switches too
            section.load(widgets)
        self._show(widgets)

    def _show(self, widgets: Mapping[str, Any]) -> None:
        widget_id = self.spec.widget_id
        stored = widgets.get(widget_id)
        stored = stored if isinstance(stored, Mapping) else {}
        values = self.spec.read(widgets)
        if self.spec.margin is not None:
            default = self._tab._widget_default(widget_id, "margin")
            values["margin"] = self.spec.margin.box.admit(stored.get("margin", default), default)
        if self.spec.line is not None:                      # where Custom is stored for it, by whatever hand
            self._corner = self._tab._widget_default(widget_id, "position")
        for key, field in self._fields.items():
            field.show(values[key] if key in values else stored.get(key, self._tab._widget_default(widget_id, key)))
        self._switched()
        self._follow_rules()
        self.changed.clear()
        for ask in self._shown:
            ask()

    @property
    def on(self) -> bool:
        """Its switch, as it stands on the page; what has none is always on."""
        return self.spec.switch is None or self._fields[self.spec.switch.key].said()

    def _switched(self, *_said) -> None:
        on = self.on
        if self._rows is not None:
            sections = {page.spec.widget_id: page.on for page in (self, *self._sections)}
            kept = [not names or any(sections[name] for name in names) for _host, _body, names in self._kept]
            if any(kept):
                for (host, body, _names), shown in zip(self._kept, kept, strict=True):
                    host.setVisible(shown)
                    if body is not None:
                        body.setVisible(shown and host.isChecked())
            self._rows.setVisible(on or any(kept))
        for switch, reason in self._reasons:
            switch.setEnabled(on)
            reason.setVisible(not on)

    def said(self) -> dict[str, Any]:
        """What every control says now, stored or not."""
        return {key: field.said() for key, field in self._fields.items()}

    def _changed(self, key: str) -> None:
        self._follow_rules()
        if self._tab._loading:
            return
        self.changed[key] = self._fields[key].said()
        self._tab._save_settings()
        if key in self.spec.stack_keys and not self._fields[key].typed:
            self._tab._update_stack_status()

    def stored(self, values: Mapping[str, Any]) -> None:
        """``values`` are in the store now; what was changed again meanwhile still is not."""
        for key, value in values.items():
            if key in self.changed and self.changed[key] == value:
                del self.changed[key]
        if any(self._fields[key].typed for key in self.spec.stack_keys & values.keys()):
            self._tab._update_stack_status()                    # every card is estimated: once it is typed, not at each letter


def build_spec_page(spec: WidgetSettings, tab: "WidgetsTab") -> QWidget:
    return SpecPage(spec, tab).widget


def load_spec_page(spec: WidgetSettings, tab: "WidgetsTab", widgets: Mapping[str, Any]) -> None:
    getattr(tab, spec.page_attr).load(widgets)


__all__ = ["Field", "SpecPage", "build_spec_page", "load_spec_page"]
