"""A Settings page out of its spec (``core/settings/section_spec.py``): the rows, what they show, and what a hand changes.

It knows nobody's store. Who keeps the values is a ``PageStore``: it gives what is stored and the defaults, and is told of
each change. What only a widget's page has is in ``ui/tabs/widget_page.py``.

A section that stands among another one's rows (``Section.sections``) is a ``SpecPage`` too, without a box and a heading
of its own: it shows its own values and knows nothing of the page around it.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib import import_module
from types import MappingProxyType
from typing import Any, NamedTuple, Protocol

from PySide6.QtCore import Qt, SignalInstance
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGroupBox, QLabel, QLineEdit, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from core.settings.controls import Choice, Colour, FontFamily, Slider, Text, Toggle, control_condition
from core.settings.section_spec import (
    Checks, Control, Explained, Folded, Kept, Note, Own, Rows, Section, Strength, WhileOff, words_of,
)
from ui.tabs.shared_styles import (
    BUCKET_HEADER_SPACING, FIELD_SHADOW_ROOM, NoWheelSlider, add_aligned_row, add_beside_swatch, add_check_columns,
    add_colour_strength_row, add_font_row, add_pair_row, add_switch_row, apply_shared_label_style, bind_shared_styles,
    build_bucket_toggle, create_inline_label, end_with_column, finalize_bucket_body, fit_group_layout, fit_nested_rows,
    mark_label_annotation, style_group_box,
)
from ui.settings_reading_order import goes_by
from ui.styled_popup import ColorSwatchButton
from ui.tabs.page_frame import page_around
from ui.widgets import StyledComboBox, StyledFontComboBox


class PageStore(Protocol):
    """What a page asks of who keeps its values. One store serves the page and every section among its rows, and a section
    and its keys are always told apart: a name may hold a dot."""

    def values(self, section: str) -> Mapping[str, Any]:
        """What is stored of it. A key that is not there has its default."""

    def defaults(self, section: str) -> Mapping[str, Any]: ...

    def done(self, section: str, key: str, before: Any, after: Any) -> None:
        """A hand has changed it; ``before`` is what the control said until then."""

    def heading_open(self, heading: str) -> bool: ...

    def set_heading(self, heading: str, is_open: bool) -> None: ...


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


#: What makes the widget of a kind that only one owner's pages have; None: not of this control.
OwnKinds = Mapping[type, Callable[[Any], Field | None]]


def _field(control: Control, own_kinds: OwnKinds = MappingProxyType({})) -> Field:
    """The control's widget. A kind no page has needed yet has none, and a rule none has needed is refused: a
    control that ought to go away would only stand there (``Rows`` hides)."""
    if ruled := [rule for rule in ("when", "needs", "bucket") if getattr(control, rule, None)]:
        raise TypeError(f"no page knows {', '.join(ruled)} yet: {control.key!r}")
    if type(control) in own_kinds and (made := own_kinds[type(control)](control)) is not None:
        field = made
    elif isinstance(control, Toggle):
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
    return any(isinstance(row, Folded) or isinstance(row, Section) and _has_headings(row.rows) for row in rows)


class _Ruled(NamedTuple):
    """What another control hides or greys, with the terms of each (``control_condition``)."""

    widget: QWidget
    when: tuple = ()
    or_when: tuple = ()
    enabled_when: tuple = ()
    or_enabled_when: tuple = ()


class SpecPage:
    """The rows of one section. ``among``: the rows of the page it stands on, where it is not a page itself."""

    own_kinds: OwnKinds = MappingProxyType({})

    def __init__(self, spec: Section, store: PageStore, among: QVBoxLayout | None = None) -> None:
        self.spec = spec
        self._store = store
        self._fields: dict[str, Field] = {}
        self._stands: dict[str, Any] = {}                   # what each control said last
        self._showing = False
        self._ruled: list[_Ruled] = []
        self._sections: list[SpecPage] = []
        self._shown: list[Callable[[], None]] = []          # what is no setting and is asked anew when the page is
        self._rows: QWidget | None = None
        self._kept: list[tuple[QWidget, QWidget | None, tuple[str, ...]]] = []  # a heading and its rows, or rows; who keeps it
        self._reasons: list[tuple[QWidget, QLabel]] = []
        if among is None:
            self._build_page()
        else:
            self._add_switch(among)
            if _has_headings(spec.rows) and not all(isinstance(row, Folded) and row.while_on == () for row in spec.rows):
                self._add_rows(among)
            else:
                for row in spec.rows:
                    self._add_row(among, row)
        self._show()
        for section in (self, *self._sections):
            if switch := section.spec.switch:
                section.field(switch.key).widget.toggled.connect(self._switched)
        for key, field in self._fields.items():
            field.changed.connect(lambda *_said, key=key: self._changed(key))

    def _page_of(self, section: Section, rows: QVBoxLayout) -> SpecPage:
        """A section that stands among this one's rows."""
        return type(self)(section, self._store, rows)

    def _add_switch(self, rows: QVBoxLayout) -> None:
        if self.spec.switch:
            rows.addWidget(self._add(self.spec.switch.key, _field(self.spec.switch)))

    def _build_page(self) -> None:
        spec = self.spec
        group = QGroupBox(spec.title)
        style_group_box(group)
        self.widget = page_around(group)
        root = fit_group_layout(QVBoxLayout(group))
        if spec.switch:
            self._add_switch(root)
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
        field = _field(control, self.own_kinds)
        self.grey(field.widget, control)
        return field

    def grey(self, widget: QWidget, control: Control) -> None:
        """Grey ``widget`` as the control's spec says; for a row's own code (``Own``), whose box is not this page's making."""
        if terms := control_condition(control, "enabled_when"):
            self._ruled.append(_Ruled(widget, enabled_when=terms, or_enabled_when=control_condition(control, "or_enabled_when")))

    def field(self, key: str) -> Field:
        """The control of ``key``, for a row's own code."""
        return self._fields[key]

    def _follow_rules(self) -> None:
        """What another control hides or greys, by what the controls say now, stored or not."""
        def holds(terms: tuple) -> bool:
            return all(any(self._fields[one].said() in accepted for one in ((key,) if isinstance(key, str) else key))
                       for key, accepted in terms)

        for widget, when, or_when, enabled_when, or_enabled_when in self._ruled:
            if when:
                widget.setVisible(holds(when) or bool(or_when) and holds(or_when))
            if enabled_when:
                self._enable(widget, holds(enabled_when) or bool(or_enabled_when) and holds(or_enabled_when))

    def _enable(self, widget: QWidget, on: bool) -> None:
        widget.setEnabled(on)

    def _add(self, key: str, field: Field) -> QWidget:
        self._fields[key] = field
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
        store = self._store
        toggle, body, inner = build_bucket_toggle(
            rows, folded.title, expanded=store.heading_open(folded.key),
            on_toggle=lambda is_open: store.set_heading(folded.key, is_open),
            defer_initial_visibility=True, words=words_of(folded))
        if _has_headings(folded.rows):
            inner.setSpacing(BUCKET_HEADER_SPACING)
        for row in folded.rows:
            self._add_row(inner, row)
        finalize_bucket_body(toggle, body)
        self._go_by_switch(toggle, body)
        self._kept.append((toggle, body, (self.spec.section_id,) if folded.while_on is None else folded.while_on))

    def _add_half(self, half: QVBoxLayout, control: Control) -> None:
        """A switch has its words itself; anything else stands behind a label."""
        if isinstance(control, Toggle):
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
        elif isinstance(row, Section):
            self._sections.append(self._page_of(row, rows))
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

    def show(self) -> None:
        """Show what is stored now, each value admitted."""
        for section in self._sections:                          # first: what the page keeps goes by their switches too
            section.show()
        self._show()

    def _show(self) -> None:
        section = self.spec.section_id
        values = self._values(self._store.values(section), self._store.defaults(section))
        self._showing = True
        try:
            for key, field in self._fields.items():
                field.show(values[key])
        finally:                                                # or what a hand does from then on would be told to nobody
            self._showing = False
        self._stands = self.said()
        self._switched()
        self._follow_rules()
        for ask in self._shown:
            ask()

    def _values(self, stored: Mapping[str, Any], defaults: Mapping[str, Any]) -> Mapping[str, Any]:
        """What each control is to show."""
        return self.spec.admitted(stored, defaults)

    @property
    def on(self) -> bool:
        """Its switch, as it stands on the page; what has none is always on."""
        return self.spec.switch is None or self._fields[self.spec.switch.key].said()

    def _switched(self, *_said) -> None:
        on = self.on
        if self._rows is not None:
            sections = {page.spec.section_id: page.on for page in (self, *self._sections)}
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
        if self._showing:                                   # by the page itself, not by a hand
            return
        self._follow_rules()
        before, after = self._stands[key], self._fields[key].said()
        self._stands[key] = after
        self._store.done(self.spec.section_id, key, before, after)


__all__ = ["Field", "PageStore", "SpecPage"]
