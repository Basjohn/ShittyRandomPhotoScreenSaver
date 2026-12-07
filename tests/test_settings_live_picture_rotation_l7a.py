"""L7-a: the photo rotation's own settings (interval, scaling, shuffle, same image) apply from the next picture, so the
Settings exit keeps the generation for them; which displays are shown is named as the labelled rebuild.

The engine applies the interval, the scaling and the shuffle through its own ``settings.changed`` route as they are
written, a Settings session open or not (``ScreensaverEngine._on_settings_changed``, bridged here to the real store as
the engine bridges it); every image load reads same-image from the store. The real display manager (two offscreen
displays, never shown) through the real session over a real store. Controls: without the table entries the close
rebuilds; without the engine's route the kept generation would keep the old scaling (what the route carries).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QTimer

from rendering.display_modes import DisplayMode
from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_ROTATION_KEYS = ("timing.interval", "display.mode", "queue.shuffle", "display.same_image_all_monitors")


@pytest.fixture
def engine_route(frig):
    """The engine's bridge of the store's signal to its own route, over this rig's display manager, a real rotation timer
    (stopped, as while Settings is open) and an image queue recording its shuffle switch."""
    from engine.screensaver_engine import ScreensaverEngine

    store = frig.rig.manager
    timer = QTimer()
    timer.setInterval(int(store.get("timing.interval")) * 1000)
    shuffles: list[bool] = []
    engine = SimpleNamespace(settings_manager=store, display_manager=frig.manager, _rotation_timer=timer,
                             image_queue=SimpleNamespace(set_shuffle_enabled=shuffles.append), _settings_session=None)
    for name in ("_update_rotation_interval", "_update_display_mode", "_update_shuffle_mode"):
        setattr(engine, name, getattr(ScreensaverEngine, name).__get__(engine))

    def route(key, value):
        ScreensaverEngine._on_settings_changed(engine, SimpleNamespace(data={"key": key, "value": value}))

    store.settings_changed.connect(route)
    try:
        yield SimpleNamespace(timer=timer, shuffles=shuffles)
    finally:
        store.settings_changed.disconnect(route)
        timer.stop()


def _other_values(store) -> dict:
    mode = DisplayMode.FIT if DisplayMode.from_string(store.get("display.mode")) != DisplayMode.FIT else DisplayMode.FILL
    return {"timing.interval": int(store.get("timing.interval")) + 7, "display.mode": mode.value,
            "queue.shuffle": not store.get_bool("queue.shuffle"),
            "display.same_image_all_monitors": not store.get_bool("display.same_image_all_monitors")}


def _session_writing(m, values, *, live_while_open: bool = True) -> None:
    m.rig.open()
    for key, value in values.items():
        m.rig.manager.set(key, value)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)


def test_the_rotation_settings_apply_from_the_next_picture_and_the_close_keeps_the_generation(frig, engine_route):
    m = frig
    values = _other_values(m.rig.manager)
    _session_writing(m, values)
    assert m.rig.stops == []
    assert engine_route.timer.interval() == values["timing.interval"] * 1000 and not engine_route.timer.isActive()
    wanted = DisplayMode.from_string(values["display.mode"])
    assert m.manager.display_mode == wanted
    assert {descriptor.display_mode for descriptor in m.manager.snapshot_processing_descriptors()} == {wanted}
    assert engine_route.shuffles == [values["queue.shuffle"]]


def test_negative_control_without_the_entries_the_rotation_settings_rebuild(frig, engine_route, monkeypatch):
    m = frig
    for key in _ROTATION_KEYS:
        monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, key)
    _session_writing(m, _other_values(m.rig.manager), live_while_open=False)
    assert m.rig.stops == REBUILD


def test_control_without_the_engines_route_the_kept_generation_keeps_the_old_scaling(frig):
    m = frig
    before = m.manager.display_mode
    _session_writing(m, {"display.mode": _other_values(m.rig.manager)["display.mode"]})
    assert m.rig.stops == [] and m.manager.display_mode == before


def test_the_displays_shown_are_named_as_the_labelled_rebuild(tmp_path):
    from core.settings.settings_manager import SettingsManager

    store = SettingsManager(application=f"l7a_{tmp_path.name}", storage_base_dir=tmp_path / "profile")
    written: list[tuple[list[str], dict]] = []
    store.observe_store_changes(lambda keys, previous: written.append((list(keys), dict(previous))))
    store.set("display.show_on_monitors", [1])
    keys = sorted({key for keys, _previous in written for key in keys})
    assert keys, written
    for key in keys:
        previous = next(previous[key] for keys_, previous in written if key in keys_)
        plan, why = live.classify_changes({key: (previous, store.peek_store_key(key))})
        assert plan is None and why.endswith("change the display windows (the compositor)"), (key, why)
    assert store.flush(timeout=5.0)
