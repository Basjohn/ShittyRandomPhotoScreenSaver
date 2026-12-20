"""``NativeHiddenScene`` is the native core's hidden host's resident while it lives.

A capture that makes the host again at its own size (a mode's own frame, ``native_capture.reserve_hidden_host``) would
close the host under a live scene. The scene holding the host as its resident makes that fail at the request, with a
reason, instead of a closed-host error at the scene's next frame depending on call order; once the scene is closed the
capture runs again.
"""
from __future__ import annotations

import pytest


def test_a_capture_that_would_remake_the_host_is_refused_while_the_scene_lives(qt_app, native_core) -> None:
    from rendering.quick.visualizer import native_capture
    from tools.surface_material_capture import NativeHiddenScene

    scene = NativeHiddenScene(320, 180, dpr=2.0)
    try:
        with pytest.raises(RuntimeError, match="resident"):
            native_capture.reserve_hidden_host(64, 64)
        scene.render()                                  # the host is still the scene's and open
        assert not scene.native.closed
    finally:
        scene.close()
    native_capture.reserve_hidden_host(64, 64)          # released: the capture takes the host again


def test_a_second_scene_waits_for_the_first(qt_app, native_core) -> None:
    from tools.surface_material_capture import NativeHiddenScene

    first = NativeHiddenScene(320, 180)
    try:
        with pytest.raises(RuntimeError, match="resident"):
            NativeHiddenScene(320, 180)
    finally:
        first.close()
    NativeHiddenScene(320, 180).close()


def test_a_scene_that_fails_part_way_releases_its_claim(qt_app, native_core, monkeypatch) -> None:
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.visualizer import native_capture
    from tools.surface_material_capture import NativeHiddenScene

    def refuse(self, **kwargs):
        raise RuntimeError("the scene did not come up")

    monkeypatch.setattr(QuickSceneFactory, "create_display_root", refuse)
    with pytest.raises(RuntimeError, match="did not come up"):
        NativeHiddenScene(320, 180)
    monkeypatch.undo()
    native_capture.reserve_hidden_host(64, 64)          # not held by the failed scene
    NativeHiddenScene(320, 180).close()


def test_a_close_step_that_raises_still_releases_the_claim(qt_app, native_core, monkeypatch) -> None:
    from rendering.quick.visualizer import native_capture
    from tools.surface_material_capture import NativeHiddenScene

    scene = NativeHiddenScene(320, 180)

    def broken():
        raise RuntimeError("retire failed")

    monkeypatch.setattr(scene.host, "retire_all", broken)
    with pytest.raises(RuntimeError, match="retire failed"):
        scene.close()
    monkeypatch.undo()
    native_capture.reserve_hidden_host(64, 64)          # the claim did not outlive the failed close


def test_a_resident_whose_host_was_closed_elsewhere_holds_nothing(qt_app, native_core) -> None:
    from rendering.quick import bootstrap
    from rendering.quick.visualizer import native_capture
    from tools.surface_material_capture import NativeHiddenScene

    scene = NativeHiddenScene(320, 180)
    try:
        bootstrap.close_native_hidden_host()            # the host goes under the scene (a tool's or test's choice)
        native_capture.reserve_hidden_host(64, 64)      # its resident is gone with it: nothing is held
    finally:
        scene.close()
