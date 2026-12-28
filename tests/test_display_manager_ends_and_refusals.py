"""What ends with an Edit, a layout slot or a generation, and what is refused meanwhile. No display is built."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests._display_manager_doubles import bare_display_manager

pytestmark = pytest.mark.usefixtures("qt_app")


def _edit(**names) -> SimpleNamespace:
    return SimpleNamespace(**{"is_active": True, "is_fullscreen": False, "fullscreen_draft_pending": False,
                              "retire": lambda: None, **names})


@pytest.mark.parametrize("fullscreen, saved, placed_again", [
    (False, False, True),           # the cards stack as before the Edit
    (False, True, False),           # the stored Custom places them now
    (True, False, False),           # Fullscreen Edit left them alone
])
def test_only_a_cancelled_edit_brings_the_authored_layout_back(monkeypatch, fullscreen, saved, placed_again) -> None:
    from engine import layout_edit

    monkeypatch.setattr(layout_edit, "takeover_edit_exited", lambda _manager, saved: None)
    asked = []
    session = _edit(is_fullscreen=fullscreen, cancel=lambda closing=False: True, save=lambda: True)
    manager = bare_display_manager(_quick_custom_layout_owner=session,
                                   layout_edit={"resume_authored_layout": lambda: asked.append(True)},
                                   expanded_overlays={"publish": lambda: None})
    assert manager.layout_edit.save() if saved else manager.layout_edit.cancel()
    assert asked == ([True] if placed_again else [])


def test_an_edit_that_refuses_to_end_moves_nothing() -> None:
    asked = []
    manager = bare_display_manager(_quick_custom_layout_owner=_edit(cancel=lambda closing=False: False),
                                   layout_edit={"resume_authored_layout": lambda: asked.append(True)})
    assert manager.layout_edit.cancel() is False and asked == []


@pytest.mark.parametrize("act", ["save", "load"])
def test_a_layout_slot_leaves_the_fullscreen_edits_draft_alone(act) -> None:
    asked = []

    def touched(*_said, **_named):
        asked.append(True)

    session = _edit(is_fullscreen=True, fullscreen_draft_pending=True, save=touched, cancel=touched)
    settings = SimpleNamespace(peek_store_key=touched, get_widgets_map=touched, set_widgets_map=touched, save=touched)
    manager = bare_display_manager(_quick_custom_layout_owner=session, settings_manager=settings)
    assert not getattr(manager.layout_slots, act)("1")
    assert asked == []                                      # neither the draft nor what is stored


def test_a_retired_manager_ends_no_visualizer_and_shows_no_slot() -> None:
    ended = []
    manager = bare_display_manager(disconnect_monitor_detection=lambda: None,
                                   visualizer_admission={"binding": SimpleNamespace(retire=lambda: ended.append("visualizer"))})
    manager.layout_slots.previews.retire = lambda: ended.append("slots")
    assert manager.visualizer_admission.leave() and ended == ["visualizer"]
    manager.retire_runtime()
    assert ended == ["visualizer", "slots"]
    assert manager.visualizer_admission.leave() is False
    assert ended == ["visualizer", "slots"]
