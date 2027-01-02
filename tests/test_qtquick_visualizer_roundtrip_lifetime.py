"""Isolated real-Qt hop/deferred-deletion regression (fresh process target)."""
import pytest
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.widgets.host import OverlayWidgetGeometry
from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation
from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
from widgets.spotify_visualizer.render_state import BubbleFrame, VisualizerCommonState, VisualizerLogicalFrame
from tests.test_qtquick_custom_layout_owner import _configure_visualizer, _LiveCommitEngine


def test_visualizer_custom_transfer_retargets_same_owner_publication(qt_app) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent

    # Isolation: an earlier test's retired display windows may still await their deferred deletion, and the shared
    # QScreen wrapper is a Shiboken child of any window whose screen() Python read (a test may still call it), so that
    # deletion would invalidate the wrapper protected below (R-278). Flush them before taking it.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    source = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=814,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    target = QuickDisplayRuntime(
        screen_index=1,
        runtime_generation=814,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    owner = QuickDisplayVisualizerOwner(
        source,
        bar_count=24,
        initial_mode="bubble",
        card_shadow_kwargs={
            "background_color": (0, 0, 0, 0), "border_color": (255, 255, 255, 255),
            "border_width": 4., "corner_radius": 6., "content_inset": 14.,
            "shadow_enabled": False, "shadow_color": (0, 0, 0, 0),
            "shadow_blur": 0., "shadow_offset": (0., 0.), "shadow_spread": 0.,
            "shadow_extensions": (0., 0., 0., 0.),
        },
        engine_factory=lambda _count: _LiveCommitEngine(),
    )
    try:
        _configure_visualizer(owner)
        owner.place.configure_committed_layout(
            local_rect=(120.0, 80.0, 630.0, 280.0),
            viewport_extent=(630.0, 280.0),
        )
        # Recreation regression: an intermediate construction publication in canonical
        # metrics is refused (nothing is bound yet), and the persisted CUSTOM extent
        # still hydrates the first retained presentation. A cold app restart was
        # masking this by rebuilding directly from persisted truth.
        early = VisualizerLogicalFrame(
            runtime_generation=814, engine_generation=3, activation_id=5, source_generation=-1,
            source_activation_id=-1, mode_id="bubble", playing=False, logical_timestamp=1., source_timestamp=None,
            changed=True, present_frame=True, mode_reveal_ready=False,
            common=VisualizerCommonState(bars=(0., 0.), bar_count=2), mode_state=BubbleFrame(), protected_edges=())
        canonical = resolve_visualizer_presentation(
            policy=owner.controller.presentation_policy, display_size=(1920.0, 1080.0),
            viewport_extent=(420.0, 280.0), **owner.place._card)
        assert owner.controller.publish_render_snapshot(early, canonical, logical_revision=1) is False
        owner.bind(engine_generation=3, activation_id=5)
        first = owner.place.resolve_ordinary_presentation()
        assert first.viewport_extent == (630.0, 280.0)
        owner.place.apply_presentation(first)
        admission = object()
        middle_admission = object()
        source.admit_visualizer_input(double_click=admission, middle_click=middle_admission,
                                      volume_wheel=lambda _step: True)

        source.scene_controller.visualizer_surface.hand_to(target.scene_controller.visualizer_surface)
        assert owner.set_host(target) is True
        assert owner.host is target
        second = resolve_visualizer_presentation(
            policy=owner.controller.presentation_policy,
            display_size=(1920.0, 1080.0),
            outer_origin=(260.0, 190.0),
            viewport_extent=(630.0, 280.0),
            **owner.place._card,
        )
        owner.place.apply_presentation(second)

        assert source.scene_controller.visualizer_surface.item.render_identity is None
        assert target.scene_controller.visualizer_surface.item is not None
        assert target.scene_controller.visualizer_surface.item.presentation is second
        assert target.scene_controller.visualizer_surface._double_click is admission
        assert (
            target.scene_controller.visualizer_surface._middle_click
            is middle_admission
        )
        assert owner.controller.committed_viewport_extent == (630.0, 280.0)
        from PySide6.QtCore import QCoreApplication, QEvent, QRect
        from shiboken6 import isValid
        from rendering.custom_layout_session import CustomLayoutSession
        from tests.test_qtquick_custom_layout_overlay import _item
        import gc

        protected = [screen]
        probes = []
        for index, runtime in enumerate((source, target)):
            scene = runtime.scene_controller
            protected.extend([scene._scene_root, scene.visualizer_surface.shell.parentItem(),
                              scene.custom_layout_overlay.item])
            probe = scene.ordinary_widget_host.create_widget(model_identity="weather",
                geometry=OverlayWidgetGeometry(10., 10., 100., 100.))
            protected.append(probe.item)
            session = CustomLayoutSession()
            session.add_item(_item("weather", str(index), QRect(10, 10, 100, 100), resizable=True))
            scene.bind_custom_layout_session(session, display_identity=str(index))
            probes.append(probe)
        current = target
        shells = [runtime.scene_controller.visualizer_surface.item for runtime in (source, target)]
        for destination in (source, target, source, target):
            current.scene_controller.visualizer_surface.hand_to(destination.scene_controller.visualizer_surface)
            assert owner.set_host(destination)
            owner.place.apply_presentation(second)
            assert all(isValid(obj) for obj in protected), "transfer"
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            assert all(isValid(obj) for obj in protected), "deferred deletion"
            qt_app.processEvents()
            assert all(isValid(obj) for obj in protected), "events"
            factory._engine.collectGarbage()
            assert all(isValid(obj) for obj in protected), "QML GC"
            gc.collect()
            assert all(isValid(obj) for obj in protected)
            assert [runtime.scene_controller.visualizer_surface.item for runtime in (source, target)] == shells
            current.scene_controller.set_custom_layout_guides()
            destination.scene_controller.set_custom_layout_guides()
            for runtime, probe in zip((source, target), probes):
                model = runtime.scene_controller.custom_layout_overlay.model
                model.moveItem(0, 40., 50., 45., 55.)
                assert (probe.item.x(), probe.item.y()) == (40., 50.)
                model.finishMove()
            current = destination
    finally:
        owner.retire()
        source.close_runtime()
        target.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("old_call", [False, True])
def test_a_retired_display_windows_deletion_leaves_the_shared_screen_wrapper_valid(qt_app, old_call) -> None:
    """R-278's residual (14 Dec): the next generation binds the one shared QScreen wrapper while the retired windows
    still await their deferred deletion. The product never calls ``window.screen()`` (its callers read
    ``bound_screen``; the wake check reads the screen Qt delivered), so that deletion leaves the wrapper valid.
    Negative control: the old ``window.screen()`` read parents the wrapper to the retired window, and its deletion kills
    it for the newer holder."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from shiboken6 import isValid
    from tests.test_qtquick_custom_layout_owner import _clock_unit, _clock_widgets

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    screen = qt_app.primaryScreen()
    retired, old_factory = _clock_unit(qt_app, _clock_widgets(), generation=931)
    window = retired.runtime.window
    assert window.bound_screen is screen
    window.revalidate_bound_screen_geometry()        # the wake check (it read self.screen() before)
    if old_call:
        window.screen()
    newer, new_factory = _clock_unit(qt_app, _clock_widgets(), generation=932)
    try:
        assert newer.runtime.window.bound_screen is screen      # the next generation holds the same wrapper
        retired.retire()
        old_factory.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert isValid(screen) is (not old_call)
        if not old_call:
            assert newer.runtime.window.bound_screen.geometry().isValid()
    finally:
        newer.retire()
        new_factory.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
