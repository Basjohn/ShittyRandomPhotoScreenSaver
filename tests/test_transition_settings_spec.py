"""Every transition's Settings spec holds against the canonical defaults, the registry, the real
Settings tab and request admission, so a new transition's spec is checked end to end the moment it
is added (``rendering/transition_settings.py``)."""
from __future__ import annotations

import random
import uuid

import pytest
from PySide6.QtWidgets import QApplication

from core.settings.controls import Choice, Colour, Slider, Toggle
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from rendering.quick.transitions.parameter_resolution import (
    PARAMETERIZED_TRANSITION_IDS,
    resolve_parameterized_phase_c_inputs,
)
from rendering.transition_registry import get_transition_descriptor, iter_transition_descriptors
from rendering.transition_settings import (
    iter_transition_settings,
    widget_attr,
)

SPECS = iter_transition_settings()
CANONICAL = require_canonical_default("transitions")


def _different(control, value):
    """A valid value other than ``value`` for ``control``."""
    if isinstance(control, Slider):
        return control.high if value != control.high else control.low
    if isinstance(control, Toggle):
        return not value
    if isinstance(control, Choice):
        return next(choice for choice in control.choices if choice != value)
    return [255 - value[0], 255 - value[1], 255 - value[2], 255]


def test_every_transition_with_a_settings_section_has_a_spec_and_every_spec_a_transition():
    sectioned = {d.setting_name: d.settings_section for d in iter_transition_descriptors()
                 if isinstance(CANONICAL.get(d.settings_section), dict)}
    assert {spec.name: spec.section for spec in SPECS} == sectioned
    for spec in SPECS:
        assert get_transition_descriptor(spec.name).settings_section == spec.section


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec.section)
def test_a_spec_owns_exactly_its_defaults_section_and_admits_its_defaults(spec):
    defaults = CANONICAL[spec.section]
    assert len(spec.fields()) == len(set(spec.fields())), spec.fields()
    assert set(spec.fields()) == set(defaults), "declare every persisted field, and only those"
    for control in spec.all_controls:
        value = defaults[control.key]
        admitted = control.admit(value, value)
        if isinstance(control, Colour):
            assert admitted == list(value)
        else:
            assert admitted == value, (control.key, value)
        if isinstance(control, Slider):
            assert control.low < control.high
            assert isinstance(value, int) is control.integer or not control.integer
    if spec.directions is not None:
        assert defaults["direction"] in spec.directions.choices
        codes = set(spec.directions.codes.values()) | set(spec.directions.aliases.values())
        assert set(spec.directions.random_pool) <= codes
    attrs = [widget_attr(spec.section, control) for control in spec.all_controls]
    assert len(attrs) == len(set(attrs))


@pytest.mark.parametrize("spec", [s for s in SPECS if s.section in PARAMETERIZED_TRANSITION_IDS and not s.custom],
                         ids=lambda spec: spec.section)
def test_request_admission_clamps_page_numbers_to_the_spec_ranges(spec):
    """A page number persisted out of range reaches the renderer clamped to the range the page offers."""
    numbers = [c for c in spec.controls if isinstance(c, Slider)]
    for over, expect in ((1e6, "high"), (-1e6, "low")):
        settings = {spec.section: {c.key: over for c in numbers}}
        resolved = resolve_parameterized_phase_c_inputs(spec.section, settings,
                                                        random_source=random.Random(3)).parameter_dict()
        for control in numbers:
            assert resolved[control.key] == getattr(control, expect), (control.key, over)


def test_every_control_is_of_the_kinds_every_page_uses():
    """One set of kinds, so one reading of a stored value: a transition brings none of its own."""
    for spec in SPECS:
        for control in (*spec.all_controls, *spec.custom_controls):
            assert type(control) in (Slider, Toggle, Choice, Colour), (spec.section, control.key)


def test_what_an_older_or_a_hand_edited_profile_holds_reads_as_it_always_did():
    """The whole part of a fraction, a switch written as a word, a retired label; what is no value gives the default."""
    kept = {"number": 0, "switch": 0}
    for spec in SPECS:
        for control in spec.controls:
            default = CANONICAL[spec.section][control.key]
            if isinstance(control, Slider) and control.integer:
                assert control.admit(control.low + 0.9, default) == control.low
                kept["number"] += 1
            elif isinstance(control, Toggle):
                assert control.admit("enabled", False) is True and control.admit(" Disabled", True) is False
                kept["switch"] += 1
            if not isinstance(control, Colour):
                for nothing in (None, float("nan"), [], "no such thing"):
                    if not (isinstance(control, Toggle) and nothing != nothing):      # a switch reads any number
                        assert control.admit(nothing, default) == default, (spec.section, control.key, nothing)
    assert all(kept.values())
    weighting = next(spec for spec in SPECS if spec.section == "crumble").control("weighting")
    assert {weighting.admit(old, "Random Choice") for old in ("Bias Old Image", "Bias New Image")} == {"Top Weighted"}


@pytest.fixture
def qapp():
    yield QApplication.instance() or QApplication([])


@pytest.mark.parametrize("spec", [s for s in SPECS if s.has_page], ids=lambda spec: spec.section)
def test_the_tab_builds_saves_and_reloads_every_declared_control(qapp, qtbot, tmp_path, spec):
    from ui.tabs.transitions_tab import TransitionsTab

    manager = SettingsManager(organization="Test", application=f"SpecTab_{uuid.uuid4().hex}", storage_base_dir=tmp_path)
    manager.reset_to_defaults()
    tab = TransitionsTab(manager)
    qtbot.addWidget(tab)
    tab._activation_checkboxes[spec.name].setChecked(True)
    tab._on_nav_selected(spec.name)
    assert hasattr(tab, f"{spec.section}_group")

    wanted = {}
    for control in spec.all_controls:
        widget = getattr(tab, widget_attr(spec.section, control))
        if isinstance(control, Slider):
            assert (widget.minimum(), widget.maximum()) == (control.low, control.high)
            wanted[control.key] = _different(control, widget.value())
            widget.setValue(wanted[control.key])
        elif isinstance(control, Toggle):
            wanted[control.key] = _different(control, widget.isChecked())
            widget.setChecked(wanted[control.key])
        elif isinstance(control, Choice):
            assert [widget.itemText(i) for i in range(widget.count())] == list(control.choices)
            wanted[control.key] = _different(control, widget.currentText())
            widget.setCurrentText(wanted[control.key])
        else:
            from PySide6.QtGui import QColor
            color = widget.color()
            wanted[control.key] = _different(control, [color.red(), color.green(), color.blue()])
            widget.set_color(QColor(*wanted[control.key][:3]))
    if spec.directions is not None:
        assert [tab.direction_combo.itemText(i) for i in range(tab.direction_combo.count())] == list(
            spec.directions.choices)
        wanted["direction"] = next(label for label in spec.directions.choices if label != tab.direction_combo.currentText())
        tab.direction_combo.setCurrentText(wanted["direction"])
    else:
        assert tab.direction_row.isHidden()
    tab._save_settings()

    persisted = manager.get("transitions", {})[spec.section]
    assert set(persisted) == set(CANONICAL[spec.section])
    for name, value in wanted.items():
        assert persisted[name] == pytest.approx(value), name

    reloaded = TransitionsTab(manager)
    qtbot.addWidget(reloaded)
    reloaded._on_nav_selected(spec.name)
    for control in spec.all_controls:
        widget = getattr(reloaded, widget_attr(spec.section, control))
        shown = {Slider: lambda: widget.value(), Toggle: lambda: widget.isChecked(),
                 Choice: lambda: widget.currentText(),
                 Colour: lambda: [*widget.color().getRgb()[:3], 255]}[type(control)]()
        assert shown == pytest.approx(wanted[control.key]), control.key
    if spec.directions is not None:
        assert reloaded.direction_combo.currentText() == wanted["direction"]


def test_a_colour_without_an_alpha_of_its_own_keeps_its_ink_when_only_the_fourth_number_is_broken():
    plain, seen = (Colour("ink", "Ink", "Ink", alpha=alpha) for alpha in (False, True))
    for broken in (None, "x", float("nan")):
        assert plain.admit([10, 20, 30, broken], [1, 2, 3, 4]) == [10, 20, 30, 255]
        assert seen.admit([10, 20, 30, broken], [1, 2, 3, 4]) == [1, 2, 3, 4]
    assert plain.admit([10, None, 30, 40], [1, 2, 3, 4]) == [1, 2, 3, 4]
