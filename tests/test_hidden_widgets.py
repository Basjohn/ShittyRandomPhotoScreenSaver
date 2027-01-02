"""Z hides every widget and the Visualizer with a fade, and brings them back (``engine/hidden_widgets.py``).

Real displays, hosts and gates (the layout load's rig); the test steps the fade's own timeline."""
from __future__ import annotations

import pytest

from engine import hidden_widgets
from tests.test_layout_load import _gates, _load, lrig  # noqa: F401  (fixture)
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)


@pytest.fixture
def z(lrig, monkeypatch):  # noqa: F811
    """The rig with every widget on show. ``z.press()`` presses Z; the fade stands until ``z.step(part)`` moves it."""
    m, monkeypatched = lrig, monkeypatch
    monkeypatched.setattr(hidden_widgets, "takes_a_press", lambda source: True)
    real = hidden_widgets.generation_fade

    def standing(*args):
        fade = real(*args)
        start = fade.start
        fade.start = lambda: (start(), fade._timeline.pause())
        m.fades.append((args[2], fade))
        return fade

    m.fades = []
    monkeypatched.setattr(hidden_widgets, "generation_fade", standing)
    m.owner = m.manager.hidden_widgets
    m.press = lambda: m.owner.press_key(m.manager.displays[0])
    m.step = lambda part=1.0: m.fades[-1][1]._timeline.setCurrentTime(int(m.fades[-1][1]._timeline.duration() * part))
    assert _gates(m) == {1.0}
    return m


def _visualizer_gates(m):
    return {unit.runtime.scene_controller.visualizer_surface._startup_reveal_opacity for unit in m.manager.displays}


def test_z_fades_every_display_s_layer_out_and_in_again(z):
    assert z.press() is True and z.owner.is_hidden and _gates(z) == {1.0}
    z.step(0.5)
    (halfway,) = _gates(z)
    assert 0.0 < halfway < 1.0
    z.step()
    assert _gates(z) == {0.0} and _visualizer_gates(z) == {0.0} and z.owner._fade is None
    assert z.press() is True and not z.owner.is_hidden
    z.step()
    assert _gates(z) == {1.0} and _visualizer_gates(z) == {1.0}
    assert [length for length, _fade in z.fades] == [hidden_widgets.HIDE_MS, hidden_widgets.SHOW_MS]


def test_z_in_the_middle_of_a_fade_turns_round_without_a_jump(z):
    z.press()
    z.step(0.5)
    (halfway,) = _gates(z)
    z.press()
    assert _gates(z) == {halfway}
    assert 0 < z.fades[-1][0] < hidden_widgets.SHOW_MS             # only what is left of the way
    z.step()
    assert _gates(z) == {1.0}


def test_a_gate_that_opens_meanwhile_shows_nothing_until_z_is_pressed_again(z):
    z.press()
    z.step()
    z.manager.startup_reveal.set_gates(0.3)
    z.manager.startup_reveal.set_gates(1.0)
    assert _gates(z) == {0.0} and z.manager.startup_reveal.gate(z.manager.displays[0].screen_index) == 1.0
    z.press()
    z.step()
    assert _gates(z) == {1.0}


def test_a_layout_load_brings_the_widgets_back(z):
    z.press()
    z.step()
    _load(z, "3")
    assert not z.owner.is_hidden and _gates(z) == {1.0}


def test_v_and_edit_bring_them_back_and_nothing_else_runs_for_it(z):
    z.press()
    z.step()
    z.owner.show()                                                  # what V asks for
    z.step()
    assert not z.owner.is_hidden and _gates(z) == {1.0}
    z.owner.show()
    assert len(z.fades) == 2                                        # shown already: no fade

    z.press()
    z.step(0.5)
    assert z.manager.layout_edit._open(lambda: _gates(z) == {1.0}, ordinary=False) is True     # Edit captures them whole
    assert not z.owner.is_hidden and z.owner._fade is None


def test_z_does_nothing_in_edit_or_where_a_press_does_not_count(z, monkeypatch):
    with monkeypatch.context() as during:
        during.setattr(type(z.manager._quick_custom_layout_owner), "is_active", property(lambda self: True))
        assert z.press() is False
    monkeypatch.setattr(hidden_widgets, "takes_a_press", lambda source: False)
    assert z.press() is False and z.fades == [] and _gates(z) == {1.0}


def test_a_generation_that_ends_forgets_it(z):
    z.press()
    z.step()
    z.manager.cleanup()
    assert not z.owner.is_hidden and z.manager.startup_reveal.shown == 1.0
