"""What a Visualizer's first drawn record loads and reads is there before the GUI thread draws it: it falls into the
start's own transition, where it held one frame for 80 to 150 ms (``native_route.prepare_mode``)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

ROOT = Path(__file__).resolve().parents[1]


class _Pool:
    """An IO pool that runs its work when told to."""

    def __init__(self):
        self.work = []

    def submit_io_task(self, work):
        self.work.append(work)


def _parameters(mode_id):
    from core.settings.visualizer_preset_file import canonical_mode_defaults

    return {**canonical_mode_defaults(mode_id), "scene3d_detail": "Balanced"}


@pytest.mark.parametrize("mode_id", ("extruded_bubble", "shockwave_grid"))
def test_the_first_program_reads_no_pack_once_the_pool_has_prepared_the_mode(mode_id, monkeypatch):
    from rendering.native import shader_packs
    from rendering.quick.visualizer import native_route

    monkeypatch.setattr(shader_packs, "_PACKS", {})
    reads: list = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self.name) or real(self))
    parameters, pool = _parameters(mode_id), _Pool()
    assert native_route.prepare_mode(mode_id, pool, parameters) is False       # nothing held, nothing to give back
    assert not reads                                                           # and nothing done on the caller's thread
    pool.work.pop()()
    assert reads
    reads.clear()
    variant_of, program = native_route.GENERIC_MODE_PROGRAM_VARIANTS[mode_id]
    program(variant_of(native_route.parameters_snapshot(parameters)))
    assert reads == []


@pytest.mark.skipif(not BUILT, reason=NOT_BUILT)
@pytest.mark.parametrize("mode_id", ("extruded_bubble", "shockwave_grid", "waveform_ribbon"))
def test_the_first_program_unpacks_no_shader_once_the_pool_has_prepared_the_mode(mode_id, monkeypatch):
    from rendering.native import loader
    from rendering.native.mode import program_json
    from rendering.quick import bootstrap
    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route

    core = loader.load(MODULE_DIR)
    monkeypatch.setattr(bootstrap, "native_core", lambda: core)
    monkeypatch.setattr(waveform_prefetch, "reserve", lambda: None)            # its pictures are another test's
    variant_of, program = native_route.GENERIC_MODE_PROGRAM_VARIANTS[mode_id]
    if mode_id == "waveform_ribbon":
        parameters, variant = None, ((0.0, 0.0, 0.0), True, False)
    else:
        parameters = _parameters(mode_id)
        variant = variant_of(native_route.parameters_snapshot(parameters))
    made = program(variant)
    declared = program_json(made["passes"], made["targets"], made["streams"], made.get("buffers", ()), made.get("images", ()),
                            unread=made.get("unread", ()))

    def unpacked():
        ((held, itself),) = core.module.mode_program_unpacked_counts([declared])
        assert held > 10
        return itself

    unpacked()                                                                 # whatever another test left is taken
    assert unpacked() > 10
    pool = _Pool()
    native_route.prepare_mode(mode_id, pool, parameters)
    pool.work.pop()()
    assert unpacked() == 0


def test_every_module_named_for_a_first_draw_is_one_the_route_has_not_loaded_yet():
    """In a process of its own: a name that no module has any more, or one the route now loads itself, is a dead entry."""
    code = """
import importlib.util, json, sys
from rendering.quick.visualizer import native_route as route
names = {name for names in (route.FIRST_DRAW_MODULES, *route.MODE_FIRST_DRAW_MODULES.values()) for name in names}
print(json.dumps({"loaded": sorted(names & set(sys.modules)),
                  "gone": sorted(name for name in names - set(sys.modules) if importlib.util.find_spec(name) is None)}))
"""
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout.splitlines()[-1]) == {"loaded": [], "gone": []}


def test_a_mode_s_own_preparation_that_fails_leaves_the_rest_done(monkeypatch):
    from rendering.quick.visualizer import native_route

    done, pool = [], _Pool()

    def broken():
        raise RuntimeError("no such picture")

    monkeypatch.setitem(native_route.MODE_PREPARE, "extruded_bubble", lambda: broken)
    monkeypatch.setattr(native_route, "_prepare_first_draw", lambda mode, parameters: done.append((mode, parameters)))
    assert native_route.prepare_mode("extruded_bubble", pool, {"a": 1}) is True
    pool.work.pop()()
    assert done == [("extruded_bubble", {"a": 1})]
    assert native_route.prepare_mode("extruded_bubble", None) is False and not pool.work


def test_the_owner_hands_over_the_settings_its_presentation_holds(monkeypatch):
    from types import SimpleNamespace

    from rendering.quick.visualizer import native_route
    from widgets.spotify_visualizer.presentation_state import (
        VisualizerPresentationState, install_default_presentation_state)
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    controller = SimpleNamespace(mode_id="extruded_bubble")
    state = controller.presentation_state = VisualizerPresentationState(controller)
    install_default_presentation_state(state)
    state._extruded_bubble_kelp = not state._extruded_bubble_kelp
    asked = []
    monkeypatch.setattr(native_route, "prepare_mode", lambda *a: asked.append(a) or False)
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    owner._controller = controller
    pool = object()
    controller.thread_manager = pool
    owner._prepare_first_mode()
    (mode, given, parameters), = asked
    assert (mode, given) == ("extruded_bubble", pool)
    assert parameters["extruded_bubble_kelp"] == state._extruded_bubble_kelp
    variant_of, _program = native_route.GENERIC_MODE_PROGRAM_VARIANTS["extruded_bubble"]
    assert variant_of(native_route.parameters_snapshot(parameters))


def test_a_mode_is_named_as_needing_a_frame_exactly_where_its_program_is_not_known_without_one():
    """28 Dec: the attempt was made at every start of Extruded Spectrum, and its failure stood in the log as an error."""
    from rendering.quick.visualizer import native_route

    unknown = set()
    for mode_id, (variant_of, _program) in native_route.GENERIC_MODE_PROGRAM_VARIANTS.items():
        try:
            variant_of(native_route.parameters_snapshot(_parameters(mode_id)))
        except (AttributeError, KeyError, TypeError):
            unknown.add(mode_id)
    assert unknown == native_route.VARIANT_NEEDS_A_FRAME
