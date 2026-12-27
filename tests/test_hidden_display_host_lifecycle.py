"""The hidden production display (``tools/expanded_visualizer_evidence.HiddenDisplayHost``) leaves nothing behind.

It is a resident scene in the process's one hidden host of the native core (facts J1: the host is kept, the scene is
not). Across 20 create/destroy cycles each display's scene controller and factory are collectable, the host's window
holds no more QObjects than before the first, the window's product hooks are taken off, the host is made once, and a
second live display is refused. Structural only: weakrefs and counts of objects, never a memory size (the RSS across
the same cycles on Vulkan is the migration's evidence, ``Docs/Historical_Work/Vulkan_Tool_Migration.md``).

Mutation control: a close that leaves the controller undeleted is seen by the same census.
"""
from __future__ import annotations

import gc
import weakref

import pytest

pytestmark = pytest.mark.qt

CYCLES = 20
DISPLAY = (320, 180)


def _cycle(record: list) -> None:
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(*DISPLAY, dpr=1.25)
    try:
        host.set_wallpaper((40, 60, 90, 255), "lifecycle-wallpaper")
        host.render()
        frame = host.read()
        assert frame.shape == (round(DISPLAY[1] * 1.25), round(DISPLAY[0] * 1.25), 4)
        record.append((weakref.ref(host.scene), weakref.ref(host.factory), host.window))
    finally:
        host.close()


def _census(window) -> int:
    from PySide6.QtCore import QObject

    gc.collect()
    return len(window.findChildren(QObject))


def _cycles(count: int) -> tuple[list, int, int, int]:
    from rendering.quick import bootstrap

    record: list = []
    _cycle(record)                                  # the first makes the host and its window
    window = record[0][2]
    baseline = _census(window)
    made = bootstrap._owner.hidden_hosts_created
    for _ in range(count):
        _cycle(record)
    return record, baseline, _census(window), bootstrap._owner.hidden_hosts_created - made


def test_twenty_displays_leave_nothing_behind(qt_app, native_core):
    from tools.expanded_visualizer_evidence import _INERT_WINDOW_HOOKS

    record, baseline, after, made = _cycles(CYCLES)
    gc.collect()
    alive = [index for index, (scene, factory, _window) in enumerate(record) if scene() is not None
             or factory() is not None]
    assert alive == []
    assert after == baseline
    assert made == 0                                # one kept host (facts J1)
    window = record[-1][2]
    assert all(window is entry[2] for entry in record)
    assert not {"screen_index", "scene_rect_changed", *_INERT_WINDOW_HOOKS} & set(vars(window))


def test_a_second_live_display_is_refused(qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    first = HiddenDisplayHost(*DISPLAY, dpr=1.25)
    try:
        with pytest.raises(RuntimeError, match="another resident scene"):
            HiddenDisplayHost(*DISPLAY, dpr=1.25)
    finally:
        first.close()
    HiddenDisplayHost(*DISPLAY, dpr=1.25).close()  # and taken once the first is closed


def test_mutation_control_an_undeleted_controller_is_seen(qt_app, native_core, monkeypatch):
    """A close that skips deleting the controller (the mutation) leaves a scene alive and the window one child more
    per cycle: the census above sees both."""
    import shiboken6

    from tools import expanded_visualizer_evidence as evidence

    real_is_valid = shiboken6.isValid

    def keeps_the_controller(obj):
        return False if type(obj).__name__ == "QuickSceneController" else real_is_valid(obj)

    monkeypatch.setattr(shiboken6, "isValid", keeps_the_controller)
    record, baseline, after, _made = _cycles(3)
    monkeypatch.setattr(shiboken6, "isValid", real_is_valid)
    gc.collect()
    alive = [scene for scene, _factory, _window in record[1:] if scene() is not None]
    try:
        assert len(alive) == 3 and after > baseline
    finally:
        for scene in alive:                         # the mutation's leftovers go before the next test
            if scene() is not None:
                scene().deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent

        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_scene_that_fails_part_way_is_torn_down_as_a_closed_one(qt_app, native_core, monkeypatch):
    """The controller's construction fails after the window was dressed and the factory made: the hooks come off, the
    factory and its owner go, and the host takes the next display (the resident is released)."""
    import weakref as weak

    from tools import expanded_visualizer_evidence as evidence
    from tools.expanded_visualizer_evidence import HiddenDisplayHost, _INERT_WINDOW_HOOKS

    made: dict = {}
    real_factory = __import__("rendering.quick.scene_controller", fromlist=["QuickSceneFactory"]).QuickSceneFactory

    class Recorded(real_factory):
        def __init__(self, owner):
            super().__init__(owner)
            made["factory"] = weak.ref(self)

    def refuse(**_kwargs):
        raise RuntimeError("the controller failed part way")

    monkeypatch.setattr("rendering.quick.scene_controller.QuickSceneFactory", Recorded)
    monkeypatch.setattr("rendering.quick.scene_controller.QuickSceneController", refuse)
    with pytest.raises(RuntimeError, match="part way"):
        HiddenDisplayHost(*DISPLAY, dpr=1.25)
    monkeypatch.undo()
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture

    window = native_capture.hidden_window(bootstrap._owner.hidden_host)
    assert not {"screen_index", "scene_rect_changed", *_INERT_WINDOW_HOOKS} & set(vars(window))
    gc.collect()
    assert made["factory"]() is None
    HiddenDisplayHost(*DISPLAY, dpr=1.25).close()               # the resident was released
    assert not evidence._LIVE


def test_the_exit_hooks_register_the_display_close_after_the_host_close(monkeypatch):
    """atexit runs the later registration first: the displays' close must be registered after the host's, so it
    runs before it (the resident released before the host closes under it). A swapped order fails here."""
    import atexit

    from rendering.quick import bootstrap
    from tools import expanded_visualizer_evidence as evidence
    from tools import native_transition_capture as capture

    registered = []
    monkeypatch.setattr(atexit, "register", lambda fn, *a, **k: registered.append(fn) or fn)
    monkeypatch.setattr(evidence, "_EXIT_HOOK", [])
    monkeypatch.setattr(capture, "_EXIT_HOOK", [])
    evidence._close_host_at_exit()
    assert registered == [bootstrap.close_native_hidden_host, evidence._close_live_displays]


def test_the_display_close_at_exit_releases_every_live_display(qt_app, native_core):
    """The exit hook's display close closes every display still open, releasing the resident (its order before
    the host's close is the test above)."""
    from rendering.quick.visualizer import native_capture
    from tools import expanded_visualizer_evidence as evidence

    display = evidence.HiddenDisplayHost(*DISPLAY, dpr=1.25)
    assert native_capture._resident is not None and native_capture._resident.owner is display
    evidence._close_live_displays()
    assert display._closed and native_capture._resident is None and not evidence._LIVE
