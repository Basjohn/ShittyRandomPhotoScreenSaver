"""The general half of a settings table (``core/settings/section_spec.py``) and its page (``ui/tabs/spec_page.py``): they serve
any owner, a widget's or the music player's, and know none of them."""
from __future__ import annotations

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from core.settings.controls import Choice, Slider, Text, Toggle
from core.settings.section_spec import Checks, Folded, Note, Rows, Section, Several, words_of

ROOT = Path(__file__).resolve().parents[1]


def _modules(program: str) -> set[str]:
    """What a fresh process has loaded after ``program``."""
    asked = f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n{program}\nprint('\\n'.join(sys.modules))"
    return set(subprocess.run([sys.executable, "-c", asked], capture_output=True, text=True, check=True, timeout=60).stdout.split())


def _foreign(modules: set[str]) -> set[str]:
    """What the music's process must not load for a table: Qt, and anything that is a widget's."""
    ours = {"core", "core.settings", "core.settings.controls", "core.settings.graphics_abilities", "core.settings.section_spec"}
    packages = {path.parent.name for path in ROOT.glob("*/__init__.py")} | {"PySide6", "shiboken6", "numpy"}
    return {name for name in modules if name.partition(".")[0] in packages} - ours


def test_the_general_half_loads_neither_qt_nor_anything_of_a_widget():
    assert not _foreign(_modules("import core.settings.section_spec"))
    assert "core.settings.widget_settings" in _foreign(_modules(                        # the control: an import put back
        "import core.settings.section_spec\nimport core.settings.widget_settings"))


def test_the_settings_of_one_card_do_not_bring_the_feeds_publishers():
    asked = "from core.settings.widget_settings import MEDIA"
    assert "core.feeds.news" not in _modules(asked)
    assert "core.feeds.news" in _modules(asked + ", WIDGET_SETTINGS")


INNER = Section("in.ner", "Inner", Toggle("on", "", "Inner on"), rows=(Text("name", "Name:"),))
OUTER = Section("outer", "Outer", Toggle("on", "", "Outer on"), rows=(
    Folded("first", "First", (
        Note("words"),
        (Slider("size", "Size:", 1, 9, scale=1, decimals=0, integer=True), Toggle("loud", "", "Show Loud")),
        Checks("", (Toggle("a", "", "A"), Toggle("b", "", "B", enabled_when=("a", True)))),
        Rows((Choice("kind", "Kind:", ("x", "y")),), when=("loud", True)),
    )),
    Folded("second", "Second", (INNER,), while_on=()),
), offpage=(Several("many", ("p", "q")),))
DEFAULTS = {"outer": {"on": True, "size": 4, "loud": False, "a": False, "b": True, "kind": "x", "many": ["q"]},
            "in.ner": {"on": False, "name": "nobody"}}


def test_a_section_is_given_its_values_and_its_defaults():
    assert set(OUTER.keys) == set(DEFAULTS["outer"]) and [one.section_id for one in OUTER.sections] == ["outer", "in.ner"]
    assert OUTER.admitted(None, DEFAULTS["outer"]) == DEFAULTS["outer"]
    stored = {"size": 400, "kind": "never heard of", "many": ["q", "p", "z"], "new": 1}
    said = OUTER.admitted(stored, DEFAULTS["outer"])
    assert said == {**DEFAULTS["outer"], "size": 9, "many": ["p", "q"]}
    assert all(OUTER.admitted_one(stored, DEFAULTS["outer"], key) == value for key, value in said.items())


def test_a_closed_heading_names_what_is_in_it():
    first, second = OUTER.rows
    assert words_of(first) == "Size, Loud, A, B, Kind"
    assert words_of(second) == "Inner"


class _Store:
    """A page's store of nobody's: two dicts."""

    def __init__(self):
        self.stored, self.told, self.open = {"in.ner": {"name": "Ada"}}, [], {"first": True}

    def values(self, section):
        return self.stored.get(section, {})

    def defaults(self, section):
        return DEFAULTS[section]

    def done(self, section, key, before, after):
        self.told.append((section, key, before, after))

    def heading_open(self, heading):
        return self.open.get(heading, False)

    def set_heading(self, heading, is_open):
        self.open[heading] = is_open


@pytest.fixture
def page(qt_app):
    from ui.tabs.spec_page import SpecPage

    made = SpecPage(OUTER, _Store())
    yield made
    made.widget.deleteLater()


def test_a_page_of_anybodys_shows_what_its_store_has_and_tells_it_what_a_hand_did(page):
    store, (inner,) = page._store, page._sections
    assert page.said() == {key: value for key, value in DEFAULTS["outer"].items() if key != "many"}
    assert inner.said() == {"on": False, "name": "Ada"} and store.told == []
    page.field("size").show(7)
    page.field("size").show(8)
    inner.field("name").show("Grace")
    assert store.told == [("outer", "size", 4, 7), ("outer", "size", 7, 8), ("in.ner", "name", "Ada", "Grace")]


def test_a_page_whose_showing_fails_once_still_tells_what_a_hand_did(page):
    def breaks(_value):
        raise RuntimeError("one control cannot show it")

    size = page.field("size")
    page._fields["size"] = replace(size, show=breaks)
    with pytest.raises(RuntimeError):
        page.show()
    page._fields["size"] = size
    page.field("size").show(7)
    assert page._store.told == [("outer", "size", 4, 7)]


def test_what_the_page_shows_by_itself_is_no_hands_doing(page):
    store, (inner,) = page._store, page._sections
    store.stored = {"outer": {"size": 2, "loud": True}, "in.ner": {"on": True}}
    page.show()
    assert page.said()["size"] == 2 and inner.said() == {"on": True, "name": "nobody"} and store.told == []
    page.field("size").show(3)
    assert store.told == [("outer", "size", 2, 3)]


def test_rules_and_headings_go_by_the_page_alone(page):
    assert not page.field("b").widget.isEnabled()
    page.field("a").show(True)
    assert page.field("b").widget.isEnabled()
    heading, _body, _names = page._kept[1]
    heading.setChecked(True)
    assert page._store.open["second"] is True
