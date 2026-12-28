"""Phase B gates for Quick display-runtime lifecycle and recreate ownership."""

from __future__ import annotations

import ast
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from PySide6.QtCore import QObject

from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.state import capture_display_identity


ROOT = Path(__file__).resolve().parents[1]


def _non_primary(qt_app) -> list[int]:
    """The Qt screen indices the smoke opens its windows on: every non-primary screen (Display 0, the operator's
    primary, is never used by a test)."""
    primary = qt_app.primaryScreen()
    return [index for index, screen in enumerate(qt_app.screens()) if screen is not primary]


def test_the_smoke_never_opens_a_window_on_the_primary_display():
    """The smoke's screens are the non-primary ones (or the ``--screens`` given, the primary refused), and its
    topology plan is the first and second of them, never Qt's screens 0 and 1."""
    from argparse import Namespace

    from tools.qtquick_render_node_smoke import _SmokeRunner, selectable_screen_indices

    primary, second, third = object(), object(), object()
    screens = [primary, second, third]
    assert selectable_screen_indices(screens, primary) == ([1, 2], None)
    assert selectable_screen_indices(screens, primary, [2]) == ([2], None)
    assert selectable_screen_indices(screens, primary, [0, 1])[1]          # the primary refused
    assert selectable_screen_indices(screens, primary, [5])[1]             # not a screen
    assert selectable_screen_indices([primary], primary) == ([], None)     # nothing to open: the smoke errors
    # The runner's own selection (a QObject: its methods called on a stand-in holding its state).
    runner = Namespace(_args=Namespace(topology_recreate=False), _window_count=1, _generation=0, _screens=[1])
    runner._topology_plan = lambda: _SmokeRunner._topology_plan(runner)
    assert _SmokeRunner._selected_screen_indices(runner) == [1]
    runner._args.topology_recreate, runner._window_count, runner._screens = True, 2, [1, 2]
    plan = []
    for runner._generation in range(3):
        plan.append(_SmokeRunner._selected_screen_indices(runner))
    assert plan == [[1, 2], [2], [1, 2]]


def test_the_smokes_primary_check_fails_closed_and_is_checked_again_each_generation(monkeypatch):
    """With no primary, or none of the screens the primary, the smoke refuses every screen (it used to exclude none
    and open on all of them, Display 0 included). Each generation checks again against the screens and primary of
    that moment, so a topology change that moves the primary onto a chosen index stops the run before any window.
    Control, seen: the switch fix 7 check selected [0, 1, 2] for an unmatched primary and opened generation 1 on the
    new primary."""
    from argparse import Namespace

    import tools.qtquick_render_node_smoke as smoke

    a, b, c = object(), object(), object()
    assert smoke.selectable_screen_indices([a, b, c], object())[0] == []          # a stale or rewrapped primary
    assert smoke.selectable_screen_indices([a, b, c], object())[1]
    assert smoke.selectable_screen_indices([a, b, c], None)[1]
    assert smoke.selectable_screen_indices([a, b, c], object(), [1])[1]
    assert smoke.selectable_screen_indices([a, b, c], a) == ([1, 2], None)       # the matched case still selects

    now = {"screens": [b, a, c], "primary": a}                                  # generation 1: the primary is index 1

    class Gui:
        @staticmethod
        def screens():
            return now["screens"]

        @staticmethod
        def primaryScreen():
            return now["primary"]

    monkeypatch.setattr(smoke, "QGuiApplication", Gui)
    finished, created = [], []
    runner = Namespace(_generation=1, _runtime_root_destruction_barriers=[], _cycle_token=0, _errors=[],
                       _selected_screen_indices=lambda: [1, 2], _finish_report=lambda: finished.append(True),
                       _create_window=lambda *args, **kwargs: created.append(args))
    smoke._SmokeRunner._start_generation(runner)
    assert finished and not created
    assert runner._errors and "generation1" in runner._errors[0]


def test_runtime_is_a_narrow_qobject_owner_with_queued_window_retirement():
    assert issubclass(QuickDisplayRuntime, QObject)
    source = (ROOT / "rendering" / "quick" / "runtime.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)

    assert "QuickDisplayWindow(" in source
    assert "QuickSceneController(" in source
    assert "QuickFramePacer(" in source
    assert "QuickTransitionController(" in source
    assert "self.window.queue_close()" in source
    assert "self.window.close(" not in source
    assert "self.window.releaseResources(" not in source
    direct_release_calls = [
        ast.unparse(node.func)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "releaseResources"
    ]
    close_calls = [
        ast.unparse(node.func)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "close"
    ]
    assert direct_release_calls == []
    assert close_calls == [
        "self.context_menu_model.close",
        "self.layout_slot_preview.close",
        "self.auxiliary_controller.close",
        "self.cursor_controller.close",
        "self.transition_controller.close",
        "self.frame_pacer.close",
        "self.context_menu_model.close",
        "self.layout_slot_preview.close",
        "self.auxiliary_controller.close",
        "self.cursor_controller.close",
    ]
    assert source.index("self.transition_controller.close()") < source.index(
        "self.frame_pacer.close()"
    )
    assert source.index("self.frame_pacer.close()") < source.index(
        "self.scene_controller.quiesce_for_retirement()"
    )
    assert source.index("self.input_controller.close_input()") < source.index(
        "self.frame_pacer.close()"
    )
    assert source.index("self.auxiliary_controller.close()") < source.index(
        "self.scene_controller.quiesce_for_retirement()"
    )
    assert source.index("self.scene_controller.quiesce_for_retirement()") < source.index(
        "self.window.queue_close()"
    )
    # A window that has drawn goes only when its scene is gone (``abandon`` ends one that was never shown).
    retires = inspect.getsource(QuickDisplayRuntime._maybe_queue_window_deletion)
    for waited_for in ("not self._scene_readiness.qml_objects_retired", "window.isSceneGraphInitialized()"):
        assert retires.index(waited_for) < retires.index("window.deleteLater()")
    for forbidden in (
        "QWidget",
        "QQuickWidget",
        "DisplayWidget",
        "WidgetManager",
        "GLCompositorWidget",
        "SettingsManager",
    ):
        assert forbidden not in source


def _needs_a_second_display(completed) -> None:
    """The smoke is a fresh process and sees the displays as they are now. This one's own list can be older: on the hidden
    test desktop Windows tells it nothing when a display is switched off, and only the primary one is left."""
    if "no screen but the primary display" in completed.stdout:
        pytest.skip("only the primary display is on now (it is never used)")


def test_threaded_runtime_teardown_recreates_generation_zero_to_one(qt_app):
    if not _non_primary(qt_app):
        pytest.skip("a non-primary display is required (the primary is never used)")
    env = os.environ.copy()
    env["QSG_RENDER_LOOP"] = "basic"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.qtquick_render_node_smoke",
            "--windows",
            "1",
            "--generations",
            "2",
            "--hide-show-cycles",
            "1",
            "--size",
            "240x135",
            "--phase-delay-ms",
            # Keep a real midpoint render opportunity on the slowest selected
            # physical screen; 125 ms allowed a loaded 60 Hz display to jump
            # from the first transition sample straight to its deadline.
            "500",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    _needs_a_second_display(completed)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    report = json.loads(completed.stdout[completed.stdout.index("{") :])
    assert report["valid"] is True
    assert report["completed_generations"] == 2
    assert report["created_windows"] == 2
    assert report["requested_hide_show_cycles"] == 1
    assert [window["generation"] for window in report["windows"]] == [0, 1]
    barriers = report["runtime_root_destruction_barriers"]
    assert [barrier["generation"] for barrier in barriers] == [0, 1]
    assert all(barrier["crossed"] is True for barrier in barriers)
    assert all(barrier["expected_runtime_roots"] == 1 for barrier in barriers)
    assert all(barrier["destroyed_runtime_roots"] == 1 for barrier in barriers)
    assert barriers[0]["next_generation_started"] is True
    assert barriers[0]["next_generation_started_after_crossing"] is True
    assert barriers[1]["next_generation_started"] is False
    assert report["native_core_loaded"] is True
    assert all(barrier["native_resources_released"] is True for barrier in barriers)

    object_names = []
    for generation, window in enumerate(report["windows"]):
        runtime = window["runtime_state"]
        object_names.append(window["window_state"]["object_name"])
        assert window["runtime_type"] == "QuickDisplayRuntime"
        assert window["display_identity"]["runtime_generation"] == generation
        assert runtime["phase"] == "retired"
        assert runtime["close_meta_calls_queued"] is True
        assert runtime["window_delete_queued"] is True
        assert runtime["retirement_completed"] is True
        assert runtime["frame_pacer"]["closed"] is True
        assert runtime["transition"]["closed"] is True
        assert runtime["transition"]["completion_count"] == 1
        assert runtime["input"]["admission_open"] is False
        assert runtime["input"]["runtime_generation"] == generation
        assert len(window["hide_show_cycles"]) == 1
        cycle = window["hide_show_cycles"][0]
        assert cycle["hidden_runtime_state"]["phase"] == "paused"
        assert cycle["hidden_runtime_state"]["window"]["visible"] is False
        assert cycle["hidden_runtime_state"]["frame_pacer"]["paused"] is True
        # The smoke harness holds a genuine continuous transition demand
        # across hide/show. Visualizer presentation is publication-driven and
        # must never reappear as a frame-pacer reason.
        assert cycle["hidden_runtime_state"]["frame_pacer"]["demands"] == ["transition"]
        assert cycle["hidden_runtime_state"]["scene_readiness"][
            "qml_objects_retired"
        ] is False
        assert cycle["resumed_runtime_state"]["phase"] == "visible"
        assert cycle["resumed_runtime_state"]["window"]["visible"] is True
        assert cycle["resumed_runtime_state"]["frame_pacer"]["active"] is True
        resumed_readiness = cycle["resumed_runtime_state"]["scene_readiness"]
        assert resumed_readiness["frame_presented"] is True
        assert resumed_readiness["scene_graph_initialized"] is True
        assert resumed_readiness["scene_graph_invalidated"] is False
        # The hide invalidates the scene graph: the layer's node goes and a new one draws the photo at the show.
        assert cycle["hidden"]["nodes"] == 0
        assert cycle["resumed"]["nodes"] == 1
        assert cycle["resumed"]["draws"] > cycle["hidden"]["draws"]
        assert cycle["qml_root_preserved_while_hidden"] is True
        assert cycle["qml_root_preserved_after_resume"] is True
        assert cycle["resumed_runtime_state"]["runtime_generation"] == generation
        assert window["final_scene_state"]["readiness"]["qml_objects_retired"] is True
        # N5.2h: the background is the core's native layer; its close and the core's live counts replace the
        # deleted Python node's GL initialise/release counts.
        assert window["final"]["layer_kept"] is True
        assert window["final"]["layer_closed"] is True
        assert window["final"]["layer_mode_released"] is True
        assert window["final"]["item_dropped_layer"] is True

    screen = _non_primary(qt_app)[0]
    assert report["selected_screen_indices"] == [screen]
    assert object_names == [
        f"srpss-quick-display-{screen}-generation-0",
        f"srpss-quick-display-{screen}-generation-1",
    ]


def test_threaded_runtime_input_exit_retires_complete_display_set(qt_app):
    if not _non_primary(qt_app):
        pytest.skip("a non-primary display is required (the primary is never used)")
    env = os.environ.copy()
    env["QSG_RENDER_LOOP"] = "basic"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.qtquick_render_node_smoke",
            "--windows",
            "2",
            "--generations",
            "1",
            "--exit-via-input",
            "--size",
            "240x135",
            "--phase-delay-ms",
            # Preserve a real midpoint opportunity on the selected 60 Hz
            # display while the input-exit probe drives both physical windows.
            "500",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    _needs_a_second_display(completed)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    report = json.loads(completed.stdout[completed.stdout.index("{") :])
    assert report["valid"] is True
    assert report["requested_exit_via_input"] is True
    assert report["completed_generations"] == 1
    assert report["created_windows"] == report["concurrent_windows"]
    barriers = report["runtime_root_destruction_barriers"]
    assert len(barriers) == 1
    assert barriers[0]["crossed"] is True
    assert barriers[0]["expected_runtime_roots"] == report["concurrent_windows"]
    assert barriers[0]["destroyed_runtime_roots"] == report["concurrent_windows"]
    assert barriers[0]["next_generation_started"] is False
    assert barriers[0]["native_resources_released"] is True

    exit_sequence = report["exit_sequence"]
    assert report["selected_screen_indices"] == _non_primary(qt_app)[: report["concurrent_windows"]]
    assert exit_sequence["source_screen_index"] == report["selected_screen_indices"][0]
    assert exit_sequence["source_runtime_generation"] == 0
    assert exit_sequence["source_event_accepted"] is True
    assert exit_sequence["request_count"] == 1
    assert exit_sequence["retirement_deferred"] is True
    assert exit_sequence["runtime_phases_at_request"] == [
        "visible"
    ] * report["concurrent_windows"]
    assert exit_sequence["runtime_state_at_request"]["input"]["exiting"] is True
    assert (
        exit_sequence["runtime_state_at_request"]["input"]["admission_open"]
        is True
    )
    assert exit_sequence["coordinated_runtime_count"] == report["concurrent_windows"]
    assert exit_sequence["post_close_event_accepted"] is True
    assert exit_sequence["request_count_after_post_close_event"] == 1

    retiring_states = exit_sequence["runtime_states_after_admission_close"]
    assert len(retiring_states) == report["concurrent_windows"]
    for state in retiring_states:
        assert state["phase"] == "retiring"
        assert state["input"]["admission_open"] is False
        assert state["close_meta_calls_queued"] is True

    for window in report["windows"]:
        runtime = window["runtime_state"]
        assert runtime["phase"] == "retired"
        assert runtime["retirement_completed"] is True
        assert runtime["transition"]["closed"] is True
        assert runtime["transition"]["completion_count"] == 1
        assert runtime["input"]["admission_open"] is False
        # N5.2h: the background is the core's native layer; its close and the core's live counts replace the
        # deleted Python node's GL initialise/release counts.
        assert window["final"]["layer_kept"] is True
        assert window["final"]["layer_closed"] is True
        assert window["final"]["layer_mode_released"] is True
        assert window["final"]["item_dropped_layer"] is True


def test_threaded_runtime_uses_exact_identity_for_two_physical_displays(qt_app):
    screens = list(qt_app.screens())
    selected = _non_primary(qt_app)[:2]
    if len(selected) < 2:
        pytest.skip("two non-primary displays are required for the multi-display gate (the primary is never used)")
    expected = [
        capture_display_identity(
            screen_index=index,
            runtime_generation=0,
            screen=screens[index],
        )
        for index in selected
    ]

    env = os.environ.copy()
    env["QSG_RENDER_LOOP"] = "basic"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.qtquick_render_node_smoke",
            "--windows",
            "2",
            "--generations",
            "1",
            "--size",
            "240x135",
            "--phase-delay-ms",
            "250",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    _needs_a_second_display(completed)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    report = json.loads(completed.stdout[completed.stdout.index("{") :])
    assert report["valid"] is True
    assert report["concurrent_windows"] == 2
    assert report["created_windows"] == 2
    assert report["physical_screens"] >= 2
    assert report["requested_hide_show_cycles"] == 0
    assert all(
        barrier["native_resources_released"] is True
        for barrier in report["runtime_root_destruction_barriers"]
    )

    assert report["selected_screen_indices"] == selected
    for index, window, identity in zip(selected, report["windows"], expected):
        actual = window["display_identity"]
        assert window["index"] == index
        assert actual["screen_index"] == index
        assert actual["runtime_generation"] == 0
        assert actual["screen_key"] == identity.screen_key
        assert actual["geometry"] == list(identity.geometry)
        assert actual["available_geometry"] == list(identity.available_geometry)
        assert actual["device_pixel_ratio"] == pytest.approx(
            identity.device_pixel_ratio,
            abs=1e-6,
        )
        assert actual["refresh_rate_hz"] == pytest.approx(
            identity.refresh_rate_hz,
            abs=0.1,
        )
        assert window["hide_show_cycles"] == []
        assert window["runtime_state"]["phase"] == "retired"
        # N5.2h: the background is the core's native layer; its close and the core's live counts replace the
        # deleted Python node's GL initialise/release counts.
        assert window["final"]["layer_kept"] is True
        assert window["final"]["layer_closed"] is True
        assert window["final"]["layer_mode_released"] is True
        assert window["final"]["item_dropped_layer"] is True


def test_threaded_runtime_recreates_removed_and_added_physical_topology(qt_app):
    screens = list(qt_app.screens())
    selected = _non_primary(qt_app)[:2]
    if len(selected) < 2:
        pytest.skip("two non-primary displays are required for the topology gate (the primary is never used)")
    first, second = selected
    expected = {
        (generation, index): capture_display_identity(
            screen_index=index,
            runtime_generation=generation,
            screen=screens[index],
        )
        for generation in range(3)
        for index in selected
    }

    env = os.environ.copy()
    env["QSG_RENDER_LOOP"] = "basic"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.qtquick_render_node_smoke",
            "--windows",
            "2",
            "--generations",
            "3",
            "--topology-recreate",
            "--size",
            "240x135",
            "--phase-delay-ms",
            "250",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    _needs_a_second_display(completed)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    report = json.loads(completed.stdout[completed.stdout.index("{") :])
    assert report["valid"] is True
    assert report["requested_topology_recreate"] is True
    assert report["completed_generations"] == 3
    assert report["created_windows"] == 5
    assert report["concurrent_windows"] == 2

    topology = report["topology_generations"]
    assert [record["selected_screen_indices"] for record in topology] == [
        [first, second],
        [second],
        [first, second],
    ]
    assert [
        record["construction_after_completed_generations"] for record in topology
    ] == [0, 1, 2]
    assert [record["construction_after_root_barriers"] for record in topology] == [
        0,
        1,
        2,
    ]
    assert all(record["retirement_complete"] is True for record in topology)
    assert all(record["render_resources_released"] is True for record in topology)
    assert all(record["runtime_root_barrier_crossed"] is True for record in topology)

    displacement = report["topology_displacement"]
    expected_original = expected[(0, first)].as_dict()
    expected_original["geometry"] = list(expected_original["geometry"])
    expected_original["available_geometry"] = list(
        expected_original["available_geometry"]
    )
    expected_fallback = expected[(0, second)].as_dict()
    expected_fallback["geometry"] = list(expected_fallback["geometry"])
    expected_fallback["available_geometry"] = list(
        expected_fallback["available_geometry"]
    )
    assert displacement["generation"] == 0
    assert displacement["displaced_screen_index"] == first
    assert displacement["fallback_screen_index"] == second
    assert displacement["topology_loss_signal_count"] == 1
    assert displacement["identity_change_signal_count"] == 0
    assert displacement["duplicate_callbacks_ignored"] is True
    assert displacement["expected_identity_before"] == expected_original
    assert displacement["identity_after_loss"] == expected_original
    assert displacement["topology_loss"] == {
        "screen_index": first,
        "runtime_generation": 0,
        "expected_screen_key": expected_original["screen_key"],
        "observed_screen_key": expected_fallback["screen_key"],
        "observed_screen_name": expected_fallback["name"],
    }
    assert displacement["pacer_before"]["target_hz"] == pytest.approx(
        expected_original["refresh_rate_hz"],
        abs=0.1,
    )
    assert displacement["pacer_after_loss"]["target_hz"] == pytest.approx(
        displacement["pacer_before"]["target_hz"],
        abs=1e-6,
    )
    assert displacement["fallback_refresh_rate_hz"] == pytest.approx(
        expected_fallback["refresh_rate_hz"],
        abs=0.1,
    )
    assert displacement["pacer_after_loss"]["paused"] is True
    assert displacement["pacer_after_loss"]["active"] is False
    assert displacement["pacer_after_loss"]["demands"] == ["transition"]
    assert displacement["runtime_state_after_loss"]["phase"] == "paused"
    assert displacement["runtime_state_after_loss"]["window"]["visible"] is False
    assert displacement["runtime_state_after_loss"]["binding_loss"] == displacement[
        "topology_loss"
    ]
    assert (
        displacement["runtime_state_after_loss"]["input"]["admission_open"]
        is False
    )
    assert displacement["runtime_state_after_loss"]["close_meta_calls_queued"] is False
    assert displacement["runtime_state_after_loss"]["window_delete_queued"] is False
    assert displacement["runtime_state_after_loss"]["retirement_completed"] is False
    assert (
        displacement["runtime_state_after_loss"]["scene_readiness"][
            "qml_objects_retired"
        ]
        is False
    )
    assert displacement["displaced_presenter_active"] is False
    assert displacement["visible_presenters_on_fallback"] == [
        displacement["fallback_window_object_name"]
    ]

    screen_records: dict[tuple[int, int], dict[str, object]] = {}
    window_names: list[str] = []
    for generation_record in topology:
        generation = generation_record["generation"]
        for screen_record in generation_record["screens"]:
            index = screen_record["screen_index"]
            actual = screen_record["display_identity"]
            identity = expected[(generation, index)]
            screen_records[(generation, index)] = screen_record
            window_names.append(screen_record["window_object_name"])
            assert actual["screen_index"] == index
            assert actual["runtime_generation"] == generation
            assert actual["screen_key"] == identity.screen_key
            assert actual["geometry"] == list(identity.geometry)
            assert actual["available_geometry"] == list(identity.available_geometry)
            assert actual["device_pixel_ratio"] == pytest.approx(
                identity.device_pixel_ratio,
                abs=1e-6,
            )
            assert actual["refresh_rate_hz"] == pytest.approx(
                identity.refresh_rate_hz,
                abs=0.1,
            )
            assert screen_record["qml_runtime_generation"] == generation
    assert len(window_names) == len(set(window_names))

    generation0_screen0 = screen_records[(0, first)]
    generation0_screen1 = screen_records[(0, second)]
    generation1_screen1 = screen_records[(1, second)]
    generation2_screen0 = screen_records[(2, first)]
    generation2_screen1 = screen_records[(2, second)]
    assert topology[0]["unexpected_screen_displacement"] == displacement
    assert generation1_screen1["replayed_from_generation"] == 0
    assert (
        generation1_screen1["presentation_identity_on_construction"]
        == generation0_screen1["retired_presentation_identity"]
    )
    assert generation2_screen0["replayed_from_generation"] == 0
    assert (
        generation2_screen0["presentation_identity_on_construction"]
        == generation0_screen0["retired_presentation_identity"]
    )
    assert generation2_screen1["replayed_from_generation"] == 1
    assert (
        generation2_screen1["presentation_identity_on_construction"]
        == generation1_screen1["retired_presentation_identity"]
    )

    removal, addition = report["topology_replacements"]
    screen0_key = expected[(0, first)].screen_key
    screen1_key = expected[(0, second)].screen_key
    assert removal["removed_screen_keys"] == [screen0_key]
    assert removal["added_screen_keys"] == []
    assert removal["replayed_screen_keys"] == [screen1_key]
    assert addition["removed_screen_keys"] == []
    assert addition["added_screen_keys"] == [screen0_key]
    assert sorted(addition["replayed_screen_keys"]) == sorted(
        [screen0_key, screen1_key]
    )
    assert removal["old_generation_retired"] is True
    assert removal["old_runtime_root_barrier_crossed"] is True
    assert addition["old_generation_retired"] is True
    assert addition["old_runtime_root_barrier_crossed"] is True

    barriers = report["runtime_root_destruction_barriers"]
    assert [barrier["expected_runtime_roots"] for barrier in barriers] == [2, 1, 2]
    assert all(barrier["crossed"] is True for barrier in barriers)
    assert all(barrier["native_resources_released"] is True for barrier in barriers)
    assert all(
        barrier["destroyed_runtime_roots"]
        == barrier["expected_runtime_roots"]
        for barrier in barriers
    )
    for window in report["windows"]:
        assert window["runtime_state"]["phase"] == "retired"
        # N5.2h: the background is the core's native layer; its close and the core's live counts replace the
        # deleted Python node's GL initialise/release counts.
        assert window["final"]["layer_kept"] is True
        assert window["final"]["layer_closed"] is True
        assert window["final"]["layer_mode_released"] is True
        assert window["final"]["item_dropped_layer"] is True
    displaced_final = next(
        window
        for window in report["windows"]
        if window["generation"] == 0 and window["index"] == 0
    )
    assert displaced_final["runtime_state"]["binding_loss"] == displacement[
        "topology_loss"
    ]
    assert displaced_final["runtime_state"]["close_meta_calls_queued"] is True
    assert displaced_final["runtime_state"]["window_delete_queued"] is True
    assert displaced_final["runtime_state"]["retirement_completed"] is True
