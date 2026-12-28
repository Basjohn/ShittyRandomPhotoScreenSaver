"""``tools/lost_names.py`` finds what a cut left behind, and nothing where nothing was cut."""
from __future__ import annotations

import pytest

from tools.lost_names import lost

BEFORE = {
    "core/__init__.py": "",
    "core/doors.py": "OPEN = 1\n\n\ndef shut():\n    return OPEN\n",
    "ui/page.py": "from core import doors\nfrom core.doors import shut\n\n\ndef ask():\n    return doors.OPEN, shut()\n",
    "ui/near.py": "from .page import ask as asked\nimport os.path\nimport core.doors as hinge\n\nprint(asked, os.path.sep, hinge.OPEN)\n",
}


@pytest.mark.parametrize("cut, left_behind", [
    ({}, []),
    ({"core/doors.py": "OPEN = 1\n"}, [("ui/page.py", "core.doors.shut")]),
    ({"core/doors.py": "def shut():\n    return 2\n"}, [("ui/near.py", "core.doors.OPEN"), ("ui/page.py", "core.doors.OPEN")]),
    ({"core/doors.py": "OPEN = 1\n\n__all__ = [\"OPEN\", \"shut\"]\n"}, [("ui/page.py", "core.doors.shut")]),
    ({"core/doors.py": "OPEN = 1\nglobals()[\"shut\"] = print\n"}, []),
    ({"ui/page.py": ""}, [("ui/near.py", "ui.page.ask")]),
    ({"core/doors.py": "def __getattr__(name):\n    return name\n"}, []),
    ({"core/doors.py": "class Door:\n    def __getattr__(self, name):\n        return name\n\n\nOPEN = 1\n"},
     [("ui/page.py", "core.doors.shut")]),
    ({"core/doors.py": "from os import *\n"}, []),
])
def test_what_a_cut_left_behind_is_found(cut, left_behind) -> None:
    assert lost({**BEFORE, **cut}, BEFORE) == left_behind


@pytest.mark.parametrize("asks", [
    "import core.doors\n\ncore.doors.shut()\n",
    "from core import doors\n\ngetattr(doors, \"shut\")()\n",
    "from core import doors\n\n\ndef test(monkeypatch):\n    monkeypatch.setattr(doors, \"shut\", print)\n",
    "def test(monkeypatch):\n    monkeypatch.setattr(\"core.doors.shut\", print)\n",
])
@pytest.mark.parametrize("still_there", [
    "OPEN = 1\n", "class Door:\n    def shut(self):\n        return 1\n", "def ask():\n    shut = 1\n    return shut\n",
    "NAMES = {\"shut\": 1}\n",
])
def test_every_way_to_ask_is_seen_and_a_namesake_is_no_answer(asks, still_there) -> None:
    assert ("tests/test_it.py", "core.doors.shut") in lost({**BEFORE, "core/doors.py": still_there, "tests/test_it.py": asks}, BEFORE)


def test_a_module_that_is_gone_is_found_at_everyone_who_asks_for_it() -> None:
    here = {name: text for name, text in BEFORE.items() if name != "core/doors.py"}
    assert {name for name, _wanted in lost(here, BEFORE)} == {"ui/page.py", "ui/near.py"}


def test_what_was_never_there_is_not_said() -> None:
    assert lost({**BEFORE, "ui/new.py": "from core.doors import key\n"}, BEFORE) == []
