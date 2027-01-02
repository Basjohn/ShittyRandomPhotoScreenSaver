"""A widget's Settings, declared once (``core/settings/widget_settings.py``; Docs/Tasks/DeadCode.md, 5b step 2): its page, the
card's reading and what the close of Settings renews all come from the one spec. Held for every widget that has one."""
from __future__ import annotations

from itertools import combinations

import pytest
from PySide6.QtWidgets import QComboBox, QSlider, QToolButton

from core.media.provider_registry import iter_media_providers
from core.settings.controls import Choice, Colour, FontFamily, Range, Slider, Text, Toggle
from core.settings.default_contract import require_canonical_default
from core.settings.feed_settings import FEEDS, NEWS_FEEDS, OWN_FEEDS
from core.settings.section_spec import Folded, Several
from core.settings.widget_settings import (
    ABANDONMENT_ISSUES, ACHIEVEMENT_PULSE, CLOCK, FRIEND_PULSE, MEDIA, PLACE_KEYS, REDDIT, STEAM, STEAM_PROGRESS,
    SYSTEM_STATS, WEATHER, WIDGET_SETTINGS, Game,
)
from rendering.widget_descriptors import (
    CUSTOM_POSITION_OPTION_LABEL, get_widget_family_descriptors, get_widget_position_option_labels,
)
from ui.tabs.widget_page import WidgetPage
from ui.tabs.widgets_tab import WidgetsTab

#: All of them, but of the Feed cards, which one function makes, one of each kind.
SPECS = [spec for spec in WIDGET_SETTINGS.values() if spec not in (*OWN_FEEDS[1:], *NEWS_FEEDS[1:])]
SWITCHED = [spec for spec in SPECS if spec.switch]              # what the Feed cards share has nothing to turn on
#: Those with a page: Clocks 2 and 3 stand among the first clock's rows.
PAGES = [spec for spec in SPECS if not any(spec in page.sections[1:] for page in SPECS)]
ROWS = [(spec, control) for spec in SPECS for control in spec.page_controls]
NAMES = [f"{spec.widget_id}.{control.key}" for spec, control in ROWS]


def _another(control, value):
    """A value of the control that is not ``value``."""
    if isinstance(control, Toggle):
        return not value
    if isinstance(control, Choice):
        return next(choice for choice in control.choices if choice != value)
    if isinstance(control, FontFamily):
        return "Consolas" if value != "Consolas" else "Arial"
    if isinstance(control, Colour):
        return [10, 20, 30, 40] if value != [10, 20, 30, 40] else [9, 9, 9, 9]
    if isinstance(control, Several):
        return list(control.choices[:2] if value != list(control.choices[:2]) else control.choices[1:3])
    if isinstance(control, Game):
        return [440, 570] if control.several else 570 if value == 440 else 440
    if isinstance(control, Text):
        return "Lima" if value != "Lima" else "Oslo"
    if control.key == "timezone":
        return "Asia/Tokyo" if value != "Asia/Tokyo" else "UTC"
    if control.key == "provider":
        return next(player.provider_id for player in iter_media_providers() if player.provider_id != value)
    return control.low if value != control.low else control.high


def _hand(page, control, value):
    """What a hand on the control does: the value stands on it and the page is told."""
    field = page._fields[control.key]
    field.show(value)
    if isinstance(control, Colour):                         # the picker tells it; setting a swatch does not
        field.widget.color_changed.emit(field.widget.color())


@pytest.fixture
def store(qt_app, tmp_path):
    from core.settings.settings_manager import SettingsManager

    manager = SettingsManager(organization="SRPSSFocusedTests", application="WidgetSpecs", storage_base_dir=tmp_path / "p")
    for family in get_widget_family_descriptors():
        manager.set(f"widgets.family_activation.{family.family_id}", True)
    yield manager
    assert manager.flush(timeout=5.0)


def _widgets_page(store, *cards):
    """Settings' Widgets page with these cards' parts of it built, or with all: each costs a tenth of a second."""
    made = WidgetsTab(store, lazy_sections=True)
    for card in cards:
        made._build_lazy_subtab_content(made._widget_section_index(card))
    if not cards:
        for page in made.unbuilt_pages():
            made.build_page(page)
    yield made
    made.deleteLater()


@pytest.fixture
def tab(store, request):
    """The page with the card a case is about; for a case about none, with them all."""
    spec = getattr(request.node, "callspec", None) and request.node.callspec.params.get("spec")
    yield from _widgets_page(store, *(page.widget_id for page in PAGES if spec in page.sections))


@pytest.fixture
def media_tab(store):
    yield from _widgets_page(store, "media")


@pytest.fixture
def weather_tab(store):
    yield from _widgets_page(store, "weather")


def _page(tab, spec) -> WidgetPage:
    return getattr(tab, spec.page_attr)


@pytest.mark.parametrize("spec, control", ROWS, ids=NAMES)
def test_a_row_stores_its_one_key_and_shows_what_is_stored(tab, store, spec, control):
    key, page, field = f"widgets.{spec.widget_id}.{control.key}", _page(tab, spec), _page(tab, spec)._fields[control.key]
    first = store.get(key)
    assert field.said() == control.admit(first, first)
    told: dict = {}
    store.settings_changed.connect(lambda changed, value: told.__setitem__(changed, value))
    wanted = _another(control, field.said())
    _hand(page, control, wanted)
    assert page.changed == {control.key: wanted}
    tab.flush_pending_changes()
    assert told == {key: wanted} and store.get(key) == wanted and page.changed == {}

    store.set(key, first)                                   # from elsewhere: the page follows and owes nothing
    tab.load_from_settings()
    assert field.said() == control.admit(first, first) and page.changed == {}


@pytest.mark.parametrize("spec", [spec for spec in SWITCHED if spec in PAGES or spec in FEEDS.sections], ids=lambda spec: spec.widget_id)
def test_the_rows_are_there_while_the_widget_is_on(tab, store, spec):
    page = _page(tab, spec)
    switch = getattr(tab, spec.control_attr(spec.switch.key))
    if any(isinstance(row, Folded) and row.while_on is not None for row in spec.rows):
        pytest.skip("headings by a rule of its own: test_what_two_cards_share_..., test_a_cards_rows_stay_while_it_is_off_...")
    for on in (False, True):
        switch.setChecked(on)
        assert page._rows.isHidden() is not on
        store.set(f"widgets.{spec.widget_id}.{spec.switch.key}", not on)
        tab.load_from_settings()                            # signals are silent there
        assert page._rows.isHidden() is on


def test_a_write_that_failed_is_tried_again_and_a_later_change_is_not_lost(tab, store, monkeypatch):
    spec = SPECS[0]
    page = _page(tab, spec)
    control = next(control for control in spec.page_controls if isinstance(control, Slider))
    field, key = page._fields[control.key], f"widgets.{spec.widget_id}.{control.key}"
    field.show(control.low)
    real = store.set

    def full(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(store, "set", full)
    with pytest.raises(OSError):
        tab._save_settings_now()
    assert page.changed == {control.key: control.low}

    def changed_meanwhile(name, value):
        real(name, value)
        if value == control.low:
            field.show(control.high)

    monkeypatch.setattr(store, "set", changed_meanwhile)
    tab._save_settings_now()
    assert store.get(key) == control.low and page.changed == {control.key: control.high}
    tab._save_settings_now()
    assert store.get(key) == control.high and page.changed == {}


def test_a_refused_revert_gives_back_the_dropped_change(tab, store):
    spec = SPECS[0]
    switch, key = getattr(tab, spec.control_attr("enabled")), f"widgets.{spec.widget_id}.enabled"
    before = store.get(key)
    switch.setChecked(not before)
    assert tab.cancel_pending_changes() and store.get(key) is before
    tab.flush_pending_changes(force=True)
    assert store.get(key) is not before


@pytest.mark.parametrize("spec", SWITCHED, ids=lambda spec: spec.widget_id)
def test_an_accepted_revert_leaves_nothing_owed(tab, store, spec):
    page, key = _page(tab, spec), f"widgets.{spec.widget_id}.{spec.switch.key}"
    before = store.get(key)
    page._fields[spec.switch.key].show(not before)
    assert tab.cancel_pending_changes()
    tab.load_from_settings()                                # Revert has written the store back and the page reads it
    assert page.changed == {}
    tab.flush_pending_changes(force=True)
    assert store.get(key) is before


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec.widget_id)
def test_what_the_page_shows_while_it_loads_is_no_change(tab, spec):
    page = _page(tab, spec)
    tab._loading = True
    try:
        for control in spec.page_controls:
            _hand(page, control, _another(control, page._fields[control.key].said()))
    finally:
        tab._loading = False
    assert page.changed == {}


@pytest.mark.parametrize("spec", [spec for spec in SPECS if spec.sizes], ids=lambda spec: spec.widget_id)
def test_the_sizes_are_edits_while_the_card_stands_where_edit_put_it(tab, spec):
    page = _page(tab, spec)
    place, sizes = page._fields["position"], [page._fields[key].widget for key in spec.sizes]
    free = next(label for label in get_widget_position_option_labels(spec.widget_id) if label != CUSTOM_POSITION_OPTION_LABEL)
    for label, enabled in ((free, True), (CUSTOM_POSITION_OPTION_LABEL, False), (free, True)):
        place.show(label)
        tab._refresh_custom_resize_lock_state()             # before it is stored: the place on the page counts
        assert [box.isEnabledTo(page._rows or tab) for box in sizes] == [enabled] * len(sizes)


def _clocks(store):
    return store.get("widgets.clock.position"), store.get("widgets.clock2.position"), store.get("widgets.clock3.position")


@pytest.mark.parametrize("spec", [CLOCK], ids=["clock"])
def test_while_edit_places_the_clocks_every_box_says_so_and_the_first_one_leads_back(tab, store, spec):
    """28 Dec: the boxes of Clocks 2 and 3 said a corner that did nothing, and with Clock 1 off no box led back."""
    page = _page(tab, spec)
    first, *others = (section.field("position") for section in (page, *page._sections))
    row = next(rule.widget for rule in page._ruled if rule.or_when)
    assert row.isAncestorOf(first.widget)
    assert len(others) == 2
    others[0].show("Top Center")
    tab._save_settings_now()
    before = _clocks(store)
    first.show("Custom")
    page.field("enabled").show(False)
    page._sections[0].field("enabled").show(True)
    tab._save_settings_now()
    assert _clocks(store) == ("Custom", *before[1:])         # what is said of 2 and 3 is not theirs to store
    tab.load_from_settings()
    assert [one.said() for one in others] == ["Custom", "Custom"]
    assert not any(one.widget.isEnabled() for one in others) and all(one.widget.toolTip() for one in others)
    assert not row.isHidden() and first.widget.isEnabled()
    first.show("Top Left")
    assert row.isHidden()                                    # its clock is off, and nothing is left to undo here
    assert [one.said() for one in others] == list(before[1:])
    assert all(one.widget.isEnabled() and not one.widget.toolTip() for one in others)


@pytest.mark.parametrize("spec", [CLOCK], ids=["clock"])
def test_the_further_clocks_never_offer_custom_and_show_a_corner_where_it_is_stored(tab, store, spec):
    store.set("widgets.clock2.position", "Custom")
    tab.load_from_settings()
    for section in _page(tab, spec)._sections:
        combo = section.field("position").widget
        assert not combo.model().item(combo.findText("Custom")).isEnabled()
        assert combo.currentText() == require_canonical_default(f"widgets.{section.spec.widget_id}.position")


@pytest.mark.parametrize("spec", [REDDIT], ids=["reddit"])
def test_the_sizes_are_edits_while_any_card_of_the_page_stands_where_edit_put_it(tab, spec):
    for section in (_page(tab, spec), *_page(tab, spec)._sections):
        place = section.field("position")
        before = place.said()
        place.show("Custom")
        tab._refresh_custom_resize_lock_state()
        assert not getattr(tab, spec.control_attr(spec.sizes[0])).isEnabled(), section.spec.widget_id
        place.show(before)
        tab._refresh_custom_resize_lock_state()
        assert getattr(tab, spec.control_attr(spec.sizes[0])).isEnabled()


@pytest.mark.parametrize("spec", PAGES, ids=lambda spec: spec.widget_id)
def test_a_page_says_each_control_and_explains_what_its_spec_explains(tab, spec):
    for section in spec.sections:
        for control in section.page_controls:
            widget = getattr(tab, section.control_attr(control.key))
            if getattr(control, "label", ""):               # a swatch says "Colour" after it
                assert widget.accessibleName().startswith(control.label.rstrip(":")), control.key
    if spec.place is not None:
        assert getattr(tab, spec.control_attr("position")).toolTip() == spec.place.position_tip
        assert getattr(tab, spec.control_attr("monitor")).toolTip() == spec.place.display_tip


@pytest.mark.parametrize("spec", [spec for spec in SWITCHED if spec.place or spec.line], ids=lambda spec: spec.widget_id)
def test_the_display_can_be_any_and_its_control_is_known_to_who_assigns_it(tab, store, spec):
    combo = getattr(tab, f"{spec.widget_id}_monitor_combo")
    assert [combo.itemText(row) for row in range(combo.count())] == ["ALL", "1", "2", "3"]
    assert combo.property("physicalAssignmentWidgetId") == spec.widget_id
    for said, stored in (("3", 3), ("ALL", "ALL")):
        combo.setCurrentText(said)
        tab.flush_pending_changes()
        assert store.get(f"widgets.{spec.widget_id}.monitor") == stored


@pytest.mark.parametrize("spec, control", ROWS, ids=NAMES)
def test_a_control_says_what_the_spec_says(tab, spec, control):
    widget = _page(tab, spec)._fields[control.key].widget
    if spec.own is None or control.key not in spec.own.words:
        assert widget.toolTip() == control.tooltip
    if isinstance(control, Slider) and isinstance(widget, QSlider):
        assert (widget.minimum(), widget.maximum()) == (control.position(control.low), control.position(control.high))
    elif isinstance(control, Slider):
        assert (widget.minimum(), widget.maximum(), widget.singleStep(), widget.suffix()) == (
            control.low, control.high, control.step / control.scale, control.suffix)
    elif isinstance(control, Choice) and isinstance(widget, QComboBox):       # Clock's face is a tick
        assert [widget.itemText(row) for row in range(widget.count())] == list(control.labels or control.choices)


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec.widget_id)
def test_every_stored_key_has_its_row_or_is_named_as_without_one(tab, spec):
    rows, without = set(_page(tab, spec)._fields), {*(control.key for control in spec.offpage), *spec.markers}
    if (spec.place or spec.line) and not spec.margin:
        without.add("margin")
    assert rows | without == set(spec.keys) == set(require_canonical_default(f"widgets.{spec.widget_id}")) and not rows & without


def test_the_osd_card_has_its_own_width_and_height_and_can_be_without_a_card():
    from rendering.quick.widgets.system_audio_osd import SystemAudioOSDConfig

    said = {"preferred_width": 640, "preferred_height": 96, "bar_thickness": 9, "show_background": False}
    config = SystemAudioOSDConfig.from_widgets_mapping({"system_audio_osd": said})
    assert (config.preferred_width, config.preferred_height, config.bar_thickness) == (640.0, 96.0, 9.0)
    assert config.card_style.shell_enabled is False
    assert SystemAudioOSDConfig.from_widgets_mapping(
        {"system_audio_osd": {**said, "show_background": True}}).card_style.shell_enabled is True


def test_a_page_that_went_with_its_family_owes_nothing_and_stands_anew(store):
    spec = SPECS[0]
    tab = WidgetsTab(store, lazy_sections=True, initial_view_state={"subtab_id": spec.widget_id})
    try:
        getattr(tab, spec.control_attr("enabled")).setChecked(not store.get(f"widgets.{spec.widget_id}.enabled"))
        assert _page(tab, spec).changed
        tab._retire_widget_section(spec.widget_id)
        assert not hasattr(tab, spec.page_attr) and not any(hasattr(tab, name) for name in spec.control_attrs)
        assert tab._spec_pages() == []
        tab._build_lazy_subtab_content(tab._widget_section_index(spec.widget_id))
        assert _page(tab, spec).changed == {}
    finally:
        tab.deleteLater()


FOLDS = [(spec, row) for spec in PAGES for row in spec.rows if isinstance(row, Folded)]


@pytest.mark.parametrize("spec, fold", FOLDS, ids=[f"{spec.widget_id}.{fold.key}" for spec, fold in FOLDS])
def test_an_open_heading_is_open_again_when_the_page_is_made_anew(store, spec, fold):
    tab = WidgetsTab(store, lazy_sections=True, initial_view_state={"subtab_id": spec.widget_id})

    def headings():
        return {button.text(): button for button in _page(tab, spec).widget.findChildren(QToolButton) if button.isCheckable()}

    try:
        assert not any(button.isChecked() for button in headings().values())
        headings()[fold.title].click()
        tab._retire_widget_section(spec.widget_id)
        tab._build_lazy_subtab_content(tab._widget_section_index(spec.widget_id))
        assert [title for title, button in headings().items() if button.isChecked()] == [fold.title]
    finally:
        tab.deleteLater()


@pytest.mark.parametrize("spec", WIDGET_SETTINGS.values(), ids=lambda spec: spec.widget_id)
def test_anything_a_file_can_hold_is_read_as_a_value_of_its_kind(spec):
    good = spec.read({})
    assert good == {key: value for key, value in require_canonical_default(f"widgets.{spec.widget_id}").items()
                    if key not in (*PLACE_KEYS, *spec.markers)}
    assert spec.read({spec.widget_id: "broken"}) == good
    games = {control.key for control in (*spec.page_controls, *spec.offpage) if isinstance(control, Game) and not control.several}
    for broken in (None, "", "rubbish", [], [1], {"a": 1}, float("nan"), float("inf")):
        for key, value in spec.read({spec.widget_id: dict.fromkeys(good, broken)}).items():
            assert (value is None or type(value) is int) if key in games else type(value) is type(good[key]), key
    for control in (*spec.page_controls, *spec.offpage):
        if isinstance(control, Slider):
            low = control.low if control.admission_low is None else control.admission_low
            high = control.high if control.admission_high is None else control.admission_high
            for far, end in ((low - 1000, low), (high + 1000, high)):
                assert spec.read({spec.widget_id: {control.key: far}})[control.key] == end
        elif isinstance(control, Colour):
            assert spec.read({spec.widget_id: {control.key: [300, -4, 7, 9]}})[control.key] == [255, 0, 7, 9]


def test_a_kind_no_page_has_a_row_for_is_refused_and_not_drawn_wrongly(qt_app):
    from ui.tabs.spec_page import _field

    for control in (Range("r", "R", 0.0, 1.0), Toggle("t", "", "T", when=("other", True)),
                    Toggle("t", "", "T", bucket="more")):
        with pytest.raises(TypeError):
            _field(control)


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec.widget_id)
def test_the_close_of_settings_renews_the_card_for_what_it_reads(spec):
    from engine.settings_live_apply import (
        APPEARANCE_TABLE, FAMILY, FAMILY_INSTANCES, FAMILY_LEAVES, FAMILY_PRESENCE, FAMILY_RUNTIME_LEAVES, GEOMETRY,
        RENEWED_FAMILY_READ,
    )

    table = APPEARANCE_TABLE[f"widgets.{spec.widget_id}"]
    others = {row.toggle.key for row in spec.while_off}                       # a switch that is not the card's own
    live = FAMILY_LEAVES | FAMILY_RUNTIME_LEAVES.get(spec.widget_id, frozenset())      # a running card takes these
    live = live if spec.widget_id in FAMILY_INSTANCES else frozenset()
    groups = {key: FAMILY if key in live else RENEWED_FAMILY_READ for key in spec.read({}) if key not in others}
    if spec.place or spec.line:
        groups |= dict.fromkeys(PLACE_KEYS, GEOMETRY) | {spec.switch.key: FAMILY_PRESENCE}
    assert {key: table[key] for key in spec.keys if key not in others and key not in spec.markers} == groups
    assert all(table[key] != RENEWED_FAMILY_READ for key in others)           # each has an owner that applies it


def test_the_line_under_the_place_follows_the_page(tab, store):
    """The place, the switch and what makes the card higher are said at once; nothing else asks."""
    store.set("widgets.weather", {**store.get("widgets.weather"), "enabled": True, "position": "Top Left", "monitor": "ALL"})
    tab.load_from_settings()                                # Weather's page stands here, so what it says counts
    page, line = tab.system_stats_page, getattr(tab, SYSTEM_STATS.stack_status_attr)
    page._fields["enabled"].show(True)
    for place in ("Bottom Right", "Top Left", "Bottom Right"):
        page._fields["position"].show(place)
        assert ("Weather" in line.text()) is (place == "Top Left") and line.isHidden() is not bool(line.text())


STANDING_IN_LINE = [spec for spec in SPECS if spec.stack_keys]
SIZED_IN_LINE = [spec for spec in STANDING_IN_LINE if spec.place or spec.line]


@pytest.mark.parametrize("spec", STANDING_IN_LINE, ids=lambda spec: spec.widget_id)
def test_only_what_can_move_the_line_asks_for_it(tab, spec):
    """The line costs more than the whole rest of a tick, so a key without a say in the card's size asks for nothing."""
    page, said = _page(tab, spec), []
    tab._update_stack_status = lambda: said.append(True)
    for control in spec.page_controls:
        said.clear()
        _hand(page, control, _another(control, page._fields[control.key].said()))
        if page._fields[control.key].typed:                 # once it is typed and stored, not at every letter
            assert not said, control.key
            tab._save_settings_now()
        assert bool(said) is (control.key in spec.stack_keys), control.key
    for key, value in (("position", CUSTOM_POSITION_OPTION_LABEL), ("position", "Top Left"), ("monitor", "3"), ("monitor", "ALL")):
        if key not in page._fields:                         # Clock 2's position is not on the page, Steam is no card
            assert spec.place is None
            continue
        said.clear()
        page._fields[key].show(value)
        assert said, key


@pytest.mark.parametrize("spec", SIZED_IN_LINE, ids=lambda spec: spec.widget_id)
def test_a_key_that_changes_the_cards_size_is_named_as_one(tab, monkeypatch, spec):
    """Every key is asked against the prediction, at both its ends and beside large and small neighbours: one the spec
    forgot would leave the line behind."""
    from ui.widget_stack_predictor import build_widget_estimates

    monkeypatch.setattr("core.gpu_load.driver_present", lambda: True)
    plain = {**spec.read({}), "position": "Top Left", "monitor": "ALL", "feed_url": "https://example.invalid/rss",
             **{control.key: True for control in spec.page_controls if isinstance(control, Toggle)}}

    def size(values):
        cards = build_widget_estimates({spec.widget_id: values, "steam": {"enabled": True}, "family_activation": {"feeds": True, "steam": True}}, defaults=tab._widget_defaults)
        return [(card.widget_type, card.estimated_width, card.estimated_height) for card in cards]

    small = {**plain, **{control.key: control.low for control in spec.page_controls if isinstance(control, Slider)}}
    choices = {control.key: _another(control, plain[control.key]) for control in spec.page_controls if isinstance(control, Choice)}
    none = {control.key: False for control in spec.page_controls if isinstance(control, Toggle) and control is not spec.switch}
    moving = {control.key for beside in (plain, small, {**small, **choices}, {**plain, **choices, **none})
              for control in spec.page_controls
              for value in ((control.low, control.high) if isinstance(control, Slider) else ([],) if isinstance(control, Several)
                            else (_another(control, beside[control.key]),))
              if size({**beside, control.key: value}) != size(beside)}
    assert moving == spec.stack_keys - set(PLACE_KEYS)


def test_a_change_estimates_the_cards_once_however_many_lines_there_are(tab, monkeypatch):
    """Each line estimated every card anew: a tick on Media's page took 30 ms on the GUI thread, on its old page 3."""
    import ui.tabs.widgets_tab as widgets_tab
    import ui.widget_stack_predictor as predictor
    from rendering.widget_descriptors import collect_widget_stack_status_targets

    assert len(collect_widget_stack_status_targets(tab)) > 1
    real, asked = predictor.build_widget_estimates, []

    def counted(*args, **kwargs):
        asked.append(True)
        return real(*args, **kwargs)

    monkeypatch.setattr(predictor, "build_widget_estimates", counted)
    monkeypatch.setattr(widgets_tab, "build_widget_estimates", counted)
    for page in (tab.media_page, tab.system_stats_page):
        asked.clear()
        page._fields["enabled"].widget.click()
        assert len(asked) == 1


def test_the_line_under_the_place_counts_what_the_page_says_before_it_is_stored(tab, store, monkeypatch):
    """System Stats' card is higher with all five rows than with four, where the GPU can be read."""
    from rendering.quick.widgets.system_stats import AUTHORED_HEIGHT, EXTRA_ROW_HEIGHT
    from rendering.widget_descriptors import build_widget_stack_preview_config
    from ui.widget_stack_predictor import WidgetType, build_widget_estimates

    monkeypatch.setattr("core.gpu_load.driver_present", lambda: True)

    def height():
        estimates = build_widget_estimates(build_widget_stack_preview_config(tab), defaults=tab._widget_defaults)
        return next(card.estimated_height for card in estimates if card.widget_type is WidgetType.SYSTEM_STATS)

    page = tab.system_stats_page
    for control in page.spec.page_controls:
        if control.key.startswith("show_") or control.key == "enabled":
            page._fields[control.key].show(True)
    assert height() == AUTHORED_HEIGHT + EXTRA_ROW_HEIGHT
    page._fields["show_uptime"].show(False)
    assert store.get("widgets.system_stats.show_uptime") is True and height() == AUTHORED_HEIGHT


def test_the_margin_is_one_number_of_its_own(tab, store):
    page = tab.media_page
    page._fields["margin"].show(41)
    assert page.changed == {"margin": 41}
    tab.flush_pending_changes()
    assert store.get("widgets.media.margin") == 41
    for stored, shown in (("wide", MEDIA.margin.box.admit(None, tab._widget_default("media", "margin"))), (900, 100)):
        store.set("widgets.media.margin", stored)
        tab.load_from_settings()
        assert page._fields["margin"].said() == shown and page.changed == {}


def test_what_another_control_greys_or_hides_follows_it_in_chains_and_when_it_loads(tab, store):
    page = tab.media_page

    def free(key):
        return page._fields[key].widget.isEnabledTo(page.widget)

    def hidden(key):
        widget = page._fields[key].widget
        while widget is not page._rows:
            if widget.property("settingsBucketBody") is None and widget.isHidden() and widget in ruled:
                return True
            widget = widget.parentWidget()
        return False

    ruled = [rule.widget for rule in page._ruled if rule.when]
    for load in (False, True):
        for bar in (False, True):
            for part in (False, True):
                said = {"playback_progress_enabled": bar, "playback_progress_shadow_enabled": part,
                        "playback_progress_glow_enabled": not part, "show_background": part}
                if load:
                    store.set_many({f"widgets.media.{key}": value for key, value in said.items()})
                    tab.load_from_settings()
                else:
                    for key, value in said.items():
                        page._fields[key].show(value)
                    tab.flush_pending_changes()
                assert free("playback_progress_height") is free("playback_progress_track_color") is bar
                assert free("playback_progress_shadow_enabled") is bar
                assert free("playback_progress_shadow_color") is (bar and part)
                assert free("playback_progress_glow_color") is (bar and not part)
                assert hidden("bg_color") is hidden("border_opacity") is (not part)


def test_edit_and_the_switch_both_grey_a_size_and_neither_undoes_the_other(tab):
    """The old page set the box free by itself while Edit owned it, or left it grey after the bar was turned on."""
    page = tab.media_page
    bar, height, place = (page._fields[key] for key in ("playback_progress_enabled", "playback_progress_height", "position"))
    place.show("Top Right")
    bar.show(False)
    tab.flush_pending_changes()
    bar.show(True)
    tab.flush_pending_changes()
    assert height.widget.isEnabledTo(page.widget)
    place.show(CUSTOM_POSITION_OPTION_LABEL)
    tab.flush_pending_changes()
    bar.show(False)
    bar.show(True)
    assert not height.widget.isEnabledTo(page.widget)


def test_a_player_this_system_does_not_have_is_kept_and_named(tab, store):
    page = tab.media_page
    player, volume = page._fields["provider"], page._fields["spotify_volume_enabled"].widget
    store.set("widgets.media.provider", "of another system")
    tab.load_from_settings()
    assert player.said() == "of another system" and "of another system" in player.widget.currentText()
    assert page.changed == {} and not volume.isEnabledTo(page.widget)
    page._fields["show_album"].show(not page._fields["show_album"].said())
    tab.flush_pending_changes()
    assert store.get("widgets.media.provider") == "of another system"
    player.show("spotify")
    assert volume.isEnabledTo(page.widget) and player.widget.findData("of another system") < 0


@pytest.mark.parametrize("key, attr, stored", [
    (control.key, attr, stored)
    for keys, attr, values in (
        ("font_size", "font_size", (4, 9, 19.6, "21", 200, 900, "wide")),
        ("artwork_size", "artwork_size", (10, 60, 400, 900, None)),
        ("playback_progress_height", "playback_progress_height", (1, 6.7, 40)),
        ("spotify_volume_border_width_px", "app_volume_border_width_px", (-1, 3.25, 99)),
        ("mute_button_enabled", "system_mute_enabled", ("yes", "rubbish", [1])),
        ("provider", "provider", ("SPOTIFY", "of another system", "")))
    for control in MEDIA.page_controls if control.key == keys for stored in values])
def test_medias_card_draws_what_its_page_says(media_tab, store, key, attr, stored):
    """One reading: the page shows the same number, only held in its own box, and reading it writes nothing."""
    from rendering.quick.widgets.media import MediaPresentationConfig

    control = next(control for control in MEDIA.page_controls if control.key == key)
    store.set(f"widgets.media.{key}", stored)
    widgets = store.get("widgets")
    media_tab.load_from_settings()
    drawn = getattr(MediaPresentationConfig.from_mapping(widgets["media"]), attr)
    assert drawn == MEDIA.read(widgets)[key] == MEDIA.value(widgets, key)
    said = media_tab.media_page.field(key).said()
    if isinstance(control, Slider):
        places = 0 if control.integer else control.decimals
        assert said == pytest.approx(max(control.low, min(control.high, round(drawn, places))), abs=10.0 ** -places)
        low = control.low if control.admission_low is None else control.admission_low
        high = control.high if control.admission_high is None else control.admission_high
        assert low <= drawn <= high
        if isinstance(stored, (int, float)) and low <= stored <= high:
            assert abs(drawn - stored) <= 0.5                   # beyond the box but not beyond the card: drawn as stored
    else:
        assert said == drawn
    media_tab.flush_pending_changes(force=True)
    assert store.get(f"widgets.media.{key}") == stored


def _steam_configs() -> dict:
    """Those that read the section they share beside their own."""
    from rendering.quick.widgets.abandonment_issues import AbandonmentIssuesPresentationConfig
    from rendering.quick.widgets.achievement_pulse import AchievementPulsePresentationConfig
    from rendering.quick.widgets.friend_pulse import FriendPulsePresentationConfig

    return {ABANDONMENT_ISSUES: AbandonmentIssuesPresentationConfig, ACHIEVEMENT_PULSE: AchievementPulsePresentationConfig,
            FRIEND_PULSE: FriendPulsePresentationConfig}


def _card_config(spec):
    from rendering.quick.widgets.clock import ClockPresentationConfig
    from rendering.quick.widgets.games_you_follow import FollowedPresentationConfig
    from rendering.quick.widgets.media import MediaPresentationConfig
    from rendering.quick.widgets.reddit import RedditPresentationConfig
    from rendering.quick.widgets.weather import WeatherPresentationConfig

    if spec is CLOCK:
        return lambda values: ClockPresentationConfig.from_mapping("clock", values)
    if spec is STEAM_PROGRESS:
        return lambda values: FollowedPresentationConfig.from_widgets_mapping({"steam_progress": values})
    if steam := _steam_configs().get(spec):
        return lambda values: steam.from_values(spec.read({spec.widget_id: values}), STEAM.read({}))
    return {MEDIA: MediaPresentationConfig, REDDIT: RedditPresentationConfig, WEATHER: WeatherPresentationConfig}[spec].from_mapping


def _drawn(config) -> dict:
    """The card's values by name; the fields it lists together, each by its own switch."""
    fields = dict(vars(config))
    return fields | {f"show_{name}": shown for name, shown in fields.pop("field_visibility", ())}


#: What Steam's cards have from the section they share, and from the theme alone.
_OF_STEAM = {"refresh_minutes", "show_connection_info_icon", "semantic_palette"}


@pytest.mark.parametrize("spec, shared", [
    (MEDIA, {"controls_surface_material"}), (WEATHER, set()), (CLOCK, set()), (REDDIT, set()),              # the bar's surface is all cards'
    (STEAM_PROGRESS, set()), (ACHIEVEMENT_PULSE, _OF_STEAM), (ABANDONMENT_ISSUES, _OF_STEAM), (FRIEND_PULSE, {"refresh_minutes", "privacy_mode", "semantic_palette"}),
], ids=lambda one: getattr(one, "widget_id", ""))
def test_each_setting_reaches_its_own_place_on_the_card_and_no_other(spec, shared):
    own = {"color": "text_color", "bg_color": "background_color", "bg_opacity": "background_opacity",
           "mute_button_enabled": "system_mute_enabled", "format": "time_format", "timezone": "timezone_name",
           "show_latest_achievement_artwork": "show_latest_artwork", "headline_truncation_chars": "headline_chars",
           "visible_row_capacity": "capacity", "preferred_height": "base_height",
           "preferred_width": "base_width" if spec is STEAM_PROGRESS else "authored_width"}
    counted = {"preferred_max_playtime_hours": ("preferred_max_playtime_minutes", 60),
               "minimum_inactivity_weeks": ("minimum_inactivity_days", 7),
               "preferred_minimum_inactivity_weeks": ("preferred_minimum_inactivity_days", 7)}
    config = _card_config(spec)
    first, plain = spec.read({}), _drawn(config({}))
    moved_by: dict[str, str] = {}
    for control in (*spec.page_controls, *spec.offpage):
        # The family's switch, the frame every card has, and the faces by display (their own test below).
        if control.key in ("enabled", "surface_material", "display_mode_overrides"):
            continue
        if spec is REDDIT and control.key in ("provider", "exit_on_click"):     # its service's and its links'
            continue
        if spec is STEAM_PROGRESS and control.key in _ITS_FRAME:                 # its own test below
            continue
        value = _another(control, first[control.key])
        now = _drawn(config({control.key: value}))
        place, times = counted.get(control.key, (own.get(control.key, control.key.replace("spotify_volume", "app_volume")), 1))
        assert now[place] == (tuple(value) if isinstance(value, list) else value * times if times > 1 else value), control.key
        for field in (field for field in now if now[field] != plain[field]):
            assert moved_by.setdefault(field, control.key) == control.key, field
    assert set(plain) - set(moved_by) == ({"widget_id"} & set(plain)) | shared


_ITS_FRAME = {"show_background", "bg_color", "bg_opacity", "border_color", "border_opacity", "color"}


def test_the_frame_of_games_you_follow_takes_its_colours_and_opacities():
    from rendering.quick.widgets.games_you_follow import GamesYouFollowPresentationModel

    def look(**stored):
        style, *_header, text, _palette = GamesYouFollowPresentationModel(widgets={"steam_progress": stored}).theme_projection
        return style.card_style.shell_enabled, style.card_style.background_color.getRgb(), style.card_style.border_color.getRgb(), text

    shown, _ground, _border, _text = look()
    assert look(show_background=not shown)[0] is not shown
    drawn = look(bg_color=[10, 20, 30, 200], bg_opacity=0.5, border_color=[40, 50, 60, 100], border_opacity=0.5, color=[7, 8, 9, 10])
    assert drawn == (shown, (10, 20, 30, 100), (40, 50, 60, 50), (7, 8, 9, 10))


def test_what_the_steam_cards_share_reaches_each_of_them_and_their_services():
    from rendering.widget_runtime_services import get_runtime_service_spec

    def services(**steam):
        widgets = {"steam": steam, "friend_pulse": {"visible_row_capacity": "11"}}
        return [get_runtime_service_spec(card).build(card, widgets)._config for card in ("friend_pulse", "steam_progress")]

    def cards(**steam):
        return [config.from_widgets_mapping({"steam": steam}) for config in _steam_configs().values()]

    typed = {"refresh_minutes": "19.6", "privacy_mode": " strict ", "show_connection_info_icon": "off"}
    assert [(card.refresh_minutes, getattr(card, "show_connection_info_icon", False)) for card in cards(**typed)] == [(20, False)] * 3
    friends, news = services(**typed)
    assert (friends.refresh_minutes, friends.privacy_mode, friends.capacity, news.refresh_minutes) == (20, "Strict", 11, 20)
    assert [one.refresh_minutes for one in services(refresh_minutes=1440)] == [240, 240], "these two never wait longer"


def test_every_reader_of_medias_player_takes_the_one_reading():
    from core.settings.widget_family_catalog import given_widget_names
    from rendering import widget_runtime_services as services
    from rendering.quick.widgets.logos import provider_logo, widget_logo

    for stored in ("MUSICBEE", " musicbee ", None, "of another system"):
        widgets = {"media": {"provider": stored}}
        player = MEDIA.read(widgets)["provider"]
        assert services._media_provider(widgets) == player
        assert widget_logo("media", widgets, (0, 0, 0, 255)) == provider_logo(player)
        assert given_widget_names(widgets) == given_widget_names({"media": {"provider": player}})


def test_edit_sizes_the_weathers_icons_with_its_words():
    assert {"font_size", "icon_size"} <= set(WEATHER.sizes)     # else Settings lets both be set where Edit has them


def test_the_words_beside_a_slider_follow_a_value_that_is_loaded(tab, store):
    """A page loads with its signals silent, so the slider alone would move."""
    spec, control = next((spec, control) for spec in SPECS for control in spec.page_controls
                         if isinstance(control, Slider) and control.percent)
    field = _page(tab, spec)._fields[control.key]
    for wanted in (0.37, 0.81):
        store.set(f"widgets.{spec.widget_id}.{control.key}", wanted)
        tab.load_from_settings()
        assert field.value.text() == control.text(control.position(wanted))


def test_the_studio_names_the_style_a_card_draws_and_not_the_one_that_is_stored():
    from ui.studio.appearance.own_styles import own_styles

    beyond, held = ({"media": {"show_background": True, "bg_opacity": opacity}} for opacity in (7, MEDIA.read(
        {"media": {"bg_opacity": 7}})["bg_opacity"]))
    assert own_styles(beyond, {}) == own_styles(held, {}) != {}


def test_the_studio_names_every_card_that_an_own_colour_is_drawn_on():
    from core.settings.default_settings import DEFAULT_SETTINGS
    from ui.studio.appearance.own_styles import own_styles

    widgets = DEFAULT_SETTINGS["widgets"]
    for first, cards in (("reddit", ("Reddit 1", "Reddit 2")), ("clock", ("Clock", "Clock 2", "Clock 3")), ("gmail", ("Gmail",))):
        said = own_styles({**widgets, first: {**widgets[first], "color": [1, 2, 3, 4]}}, {})["widgets.colors.card.text"]
        assert [set(style.widgets) for style in said] == [set(cards)]


def test_an_own_style_of_a_broken_value_is_what_the_card_draws():
    from ui.studio.appearance.own_styles import _general_styles

    said = dict(_general_styles({"media": {"spotify_volume_border_width_px": 90}}))
    assert said["widgets.roles.media.volume.outline.width"] == 8.0
    assert "widgets.roles.media.volume.outline.width" not in dict(
        _general_styles({"media": {"spotify_volume_border_width_px": "rubbish"}}))


@pytest.mark.parametrize("key, stored", [
    *(("font_size", value) for value in (4, 9, 19.6, "21", 100, 900, "wide")),
    *(("icon_size", value) for value in (1, 140.5, 200, 900, None)),
    *(("icon_alignment", value) for value in ("left", " RIGHT ", "NONE", 7)),
    *(("location", value) for value in ("  Cape Town ", "", None, 90210, ["Lima"], "S\u00e3o Paulo")),
])
def test_weathers_card_draws_what_its_page_says(weather_tab, store, key, stored):
    from rendering.quick.widgets.weather import WeatherPresentationConfig

    store.set(f"widgets.weather.{key}", stored)
    widgets = store.get("widgets")
    weather_tab.load_from_settings()
    drawn = getattr(WeatherPresentationConfig.from_widgets_mapping(widgets), key)
    control = next(control for control in WEATHER.page_controls if control.key == key)
    shown = max(control.low, min(control.high, drawn)) if isinstance(control, Slider) else drawn
    assert drawn == WEATHER.value(widgets, key) and weather_tab.weather_page.field(key).said() == shown
    weather_tab.flush_pending_changes(force=True)
    assert store.get(f"widgets.weather.{key}") == stored                # reading writes nothing


def test_a_written_line_is_stored_without_the_blanks_around_it_and_stays_as_it_is_being_written(tab, store):
    line = tab.weather_location
    line.setText("Cape ")
    tab.flush_pending_changes()
    assert store.get("widgets.weather.location") == "Cape" and line.text() == "Cape "
    line.setText("Cape Town")
    tab.flush_pending_changes()
    assert store.get("widgets.weather.location") == "Cape Town"


def test_weathers_icon_row_and_card_colours_go_with_their_switches(tab, store):
    page = tab.weather_page
    for load in (False, True):
        for shown in (False, True):
            if load:
                store.set_many({f"widgets.weather.{key}": shown for key in ("show_condition_icon", "show_background")})
                tab.load_from_settings()
            else:
                for key in ("show_condition_icon", "show_background"):
                    page.field(key).show(shown)
                tab.flush_pending_changes()
            for key in ("icon_alignment", "icon_size", "bg_color", "border_opacity"):
                hosts = [rule.widget for rule in page._ruled if rule.when and rule.widget.isAncestorOf(page.field(key).widget)]
                assert [host.isHidden() for host in hosts] == [not shown], key


def test_a_stored_margin_is_what_weathers_page_shows(tab, store):
    """The old page never read it: its box stood on the default whatever was stored."""
    store.set("widgets.weather.margin", 111)
    tab.load_from_settings()
    assert tab.weather_page.field("margin").said() == 111 and tab.weather_page.changed == {}


# Three clocks, three stored sections, one page -------------------------------------------------------------------------

def _clock(widgets, widget_id, display=None):
    from rendering.quick.widgets.clock import ClockPresentationConfig

    return vars(ClockPresentationConfig.from_widgets_mapping(widget_id, widgets, display_signature=display))


def test_a_further_clock_looks_like_the_first_and_keeps_its_own_zone_and_faces():
    first = {control.key: _another(control, CLOCK.read({})[control.key]) for control in CLOCK.page_controls}
    widgets = {"clock": {**first, "display_mode_overrides": {"serial:A": first["display_mode"]}},
               "clock2": {"timezone": "UTC+3", "display_mode_overrides": {"serial:A": "analog", "serial:B": " DIGITAL ", "serial:C": 7}},
               "clock3": "broken"}
    shown = _clock(widgets, "clock")
    for widget_id, zone in (("clock2", "UTC+3"), ("clock3", "local")):
        assert _clock(widgets, widget_id) == {**shown, "widget_id": widget_id, "timezone_name": zone}
    assert [_clock(widgets, "clock2", f"serial:{name}")["display_mode"] for name in "ABC"] == ["analog", "digital", first["display_mode"]]


@pytest.mark.parametrize("load", (False, True))
def test_what_clocks_page_shows_follows_the_day_the_date_and_the_face(tab, store, load):
    page = tab.clock_page

    def there(key):
        """Whether every host of the control that a rule can hide is shown."""
        widget = page.field(key).widget
        return not any(rule.widget.isHidden() for rule in page._ruled if rule.when and rule.widget.isAncestorOf(widget))

    for day in (False, True):
        for date in (True, False):
            for line in (True, False):
                for face in ("digital", "analog"):
                    said = {"show_day_of_week": day, "show_date": date, "show_separator": line, "display_mode": face}
                    if load:
                        store.set_many({f"widgets.clock.{key}": value for key, value in said.items()})
                        tab.load_from_settings()
                    else:
                        for key, value in said.items():
                            page.field(key).show(value)
                    assert there("calendar_font_size") is (day or date) and there("calendar_layout") is (day and date)
                    assert page.field("show_separator").widget.isEnabledTo(page.widget) is (day or date)
                    assert page.field("separator_thickness").widget.isEnabledTo(page.widget) is ((day or date) and line)
                    assert there("show_numerals") is there("analog_face_shadow") is (face == "analog")


def test_a_timezone_that_is_not_in_the_list_is_shown_and_kept(tab, store):
    """The button and the setup guide store the zone the system names; the old page then stood on the default."""
    for widget_id in ("clock", "clock3"):
        store.set(f"widgets.{widget_id}.timezone", "Africa/Nairobi")
        tab.load_from_settings()
        page = getattr(tab, f"{widget_id}_page")
        assert page.field("timezone").said() == "Africa/Nairobi" and page.changed == {}
        assert "Africa/Nairobi" in page.field("timezone").widget.currentText()


@pytest.mark.parametrize("found", ("Europe/Paris", "Africa/Nairobi"))
def test_auto_detect_stores_this_computers_zone_for_the_first_clock_alone(tab, store, monkeypatch, found):
    from PySide6.QtWidgets import QPushButton

    monkeypatch.setattr("ui.tabs.clock_rows.get_local_timezone", lambda: found)
    others = {name: store.get(f"widgets.{name}.timezone") for name in ("clock2", "clock3")}
    next(button for button in tab.clock_page.widget.findChildren(QPushButton) if button.text() == "Auto-Detect").click()
    tab.flush_pending_changes()
    assert store.get("widgets.clock.timezone") == found
    assert {name: store.get(f"widgets.{name}.timezone") for name in others} == others


def test_a_further_clock_is_counted_where_it_stands_and_as_large_as_it_is(tab, store):
    """Its place is its own, on no page; the old page counted it in the first clock's corner, or with a size of its own."""
    from rendering.quick.widgets.geometry_resolver import OverlayAnchor, resolve_overlay_geometry_policy
    from rendering.widget_descriptors import build_widget_stack_preview_config
    from ui.widget_stack_predictor import build_widget_estimates

    store.set_many({"widgets.clock.enabled": True, "widgets.clock.position": "Top Left", "widgets.clock2.enabled": True,
                    "widgets.clock2.position": "Middle Right"})
    tab.load_from_settings()
    widgets = build_widget_stack_preview_config(tab)
    cards = {card.widget_type.value: card for card in build_widget_estimates(widgets, defaults=tab._widget_defaults)}
    assert (cards["clock"].position, cards["clock2"].position) == ("Top Left", "Middle Right")
    assert resolve_overlay_geometry_policy("clock2", widgets).anchor is OverlayAnchor.from_setting("Middle Right")
    assert (cards["clock"].estimated_width, cards["clock"].estimated_height) == (
        cards["clock2"].estimated_width, cards["clock2"].estimated_height)
    tab.clock_page.field("position").show(CUSTOM_POSITION_OPTION_LABEL)             # Edit lays them out together
    estimates = build_widget_estimates(build_widget_stack_preview_config(tab), defaults=tab._widget_defaults)
    assert not {"clock", "clock2"} & {card.widget_type.value for card in estimates}


def test_the_words_over_the_further_clocks_are_no_row_of_the_fold(tab):
    from PySide6.QtWidgets import QLabel

    words = [label for label in tab.clock_page.widget.findChildren(QLabel) if label.text().startswith("Additional Clocks (")]
    assert [label.property("settingsAnnotation") for label in words] == [True]


#: Of each page with further cards: the heading that always stays, those that are the first card's, and its own rows
#: under the headings the cards share.
SHARING = {CLOCK: ("Additional Clocks", set(), ("position", "margin", "timezone")), REDDIT: ("Reddit 2", {"Reddit 1"}, ("margin",))}
SOME_ON = [(spec, set(on)) for spec in SHARING for names in [[section.widget_id for section in spec.sections]]
           for count in range(len(names) + 1) for on in combinations(names, count)]


@pytest.mark.parametrize("load", (False, True))
@pytest.mark.parametrize("spec, on", SOME_ON, ids=["+".join(sorted(on)) or f"no {spec.widget_id}" for spec, on in SOME_ON])
def test_what_two_cards_share_stays_while_one_of_them_is_on(tab, store, spec, on, load):
    """The further cards can always be reached; what is the first one's alone goes with it."""
    page, (always, of_the_first, rows) = _page(tab, spec), SHARING[spec]
    for section in spec.sections:
        if load:
            store.set(f"widgets.{section.widget_id}.enabled", section.widget_id in on)
        else:
            _page(tab, section).field("enabled").show(section.widget_id in on)
    if load:
        tab.load_from_settings()

    def shown(widget) -> bool:
        return widget.isVisibleTo(page.widget)
    headings = {button.text(): shown(button) for button in page.widget.findChildren(QToolButton) if button.text()}
    first_on = spec.widget_id in on
    assert headings.pop(always) and {headings.pop(title) for title in of_the_first} <= {first_on}
    assert set(headings.values()) == {bool(on)}
    if spec is REDDIT:                                      # it stands under no heading
        assert shown(page.field("provider").widget) is bool(on)
    own = [rule.widget for rule in page._ruled if rule.when == (("enabled", (True,)),)]
    for key in rows:
        host = next(host for host in own if host.isAncestorOf(page.field(key).widget))
        assert host.isHidden() is not first_on, key


@pytest.mark.parametrize("spec", CLOCK.sections[1:], ids=lambda spec: spec.widget_id)
def test_a_further_clocks_position_is_its_own_and_moves_its_line(tab, store, spec):
    page, others = _page(tab, spec), [section for section in CLOCK.sections if section is not spec]
    before = [store.get(f"widgets.{section.widget_id}.position") for section in others]
    said = page.field("position").said()
    combo = page.field("position").widget
    assert said == store.get(f"widgets.{spec.widget_id}.position")
    wanted = next(text for text in get_widget_position_option_labels(spec.widget_id) if text not in (said, CUSTOM_POSITION_OPTION_LABEL))
    combo.setCurrentText(wanted)
    assert page.changed == {"position": wanted} and "position" in spec.stack_keys
    tab.flush_pending_changes()
    assert store.get(f"widgets.{spec.widget_id}.position") == wanted
    assert [store.get(f"widgets.{section.widget_id}.position") for section in others] == before


@pytest.mark.parametrize("spec", REDDIT.sections, ids=lambda spec: spec.widget_id)
def test_a_reddit_tick_writes_one_value_and_leaves_the_other_cards_alone(tab, store, spec):
    other = next(section for section in REDDIT.sections if section is not spec)
    for section in REDDIT.sections:
        store.set(f"widgets.{section.widget_id}.enabled", True)
    tab.load_from_settings()
    told: dict = {}
    store.settings_changed.connect(lambda changed, value: told.__setitem__(changed, value))
    for on in (False, True):
        told.clear()
        _page(tab, spec).field("enabled").widget.setChecked(on)
        tab.flush_pending_changes()
        assert told == {f"widgets.{spec.widget_id}.enabled": on}
        assert store.get(f"widgets.{other.widget_id}.enabled") is True and _page(tab, other).on


def test_the_second_reddit_card_takes_from_the_first_what_it_has_no_setting_for():
    from rendering.quick.widgets.reddit import RedditPresentationConfig

    first = {"font_family": "Consolas", "font_size": 33, "show_separators": False, "subreddit": "one", "limit": 7,
             "color": [1, 2, 3, 200], "bg_color": [4, 5, 6, 255], "border_color": [7, 8, 9, 255], "border_opacity": 0.4,
             "bg_opacity": 0.9, "show_background": False, "header_fill_color": [9, 9, 9, 9]}
    widgets = {"reddit": first, "reddit2": {"subreddit": "two", "limit": 9}}
    shown, card = (vars(RedditPresentationConfig.from_widgets_mapping(widgets, widget_id=name)) for name in ("reddit", "reddit2"))
    own = {"widget_id": "reddit2", "subreddit": card["subreddit"], "limit": 9}
    assert card == {**shown, **own} and "two" in card["subreddit"]
    assert (card["font_family"], card["font_size"], card["show_background"]) == ("Consolas", 33, False)


def test_a_page_that_opens_only_after_the_saver_is_said_beside_its_button(tab, monkeypatch):
    from PySide6.QtWidgets import QLabel, QPushButton

    from core.windows.secure_url_launcher import LINK_OPENS_AFTER_SAVER
    from ui.tabs import media_player_row

    page = tab.media_page
    page.field("provider").show("musicbee")
    button = next(one for one in page.widget.findChildren(QPushButton) if one.text() == "Get GSMTC Plugin")
    note = next(one for one in page.widget.findChildren(QLabel) if one.text() == LINK_OPENS_AFTER_SAVER)
    opened = []
    monkeypatch.setattr(media_player_row, "open_url", lambda url, **more: opened.append(more) or True)
    for secure in (False, True):
        monkeypatch.setattr(media_player_row, "on_secure_desktop", lambda secure=secure: secure)
        button.click()
        assert note.isHidden() is not secure
    assert opened == [{"prefer_direct": True, "source": "media_settings"}] * 2
    page.field("provider").show("spotify_desktop")
    assert note.isHidden()
