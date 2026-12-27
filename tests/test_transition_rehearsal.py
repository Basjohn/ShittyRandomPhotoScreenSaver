"""The next transition's rehearsal (``rendering/quick/render/transition_rehearsal.py``), GPU-free: what it draws, when it
ends, and its place in the idle warm-up. That a run drawn once makes the next one's pipelines cheap is measured on the
device (the native core's transition checks)."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from rendering.quick.render import native_background, transition_rehearsal
from rendering.quick.render.background_item import BackgroundRenderItem
from rendering.quick.render.transition_rehearsal import TransitionRehearsal, rehearsal_key
from rendering.quick.transitions.state import TransitionRun
from tests.test_native_background_layer import _image, _Mode

SIZE = (2560.0, 1440.0)
#: One drawn as a fragment, one with fields, one as a scene of meshes with a table of its own.
KINDS = ("burn", "capillary_bloom", "crumble")


def _spec(transition_id: str, **changes):
    from tools.transition_contact_sheet import production_transition_spec

    return replace(production_transition_spec(transition_id, 1000), **changes)


@pytest.fixture
def stage(qt_app, monkeypatch):
    """A display's item, the core's stand-in (a mode for every layer) and what a layer armed."""
    armed: list = []
    monkeypatch.setattr(native_background.NativeBackgroundLayer, "_arm", lambda self, signal: armed.append(signal))
    item = BackgroundRenderItem()
    item.setSize(transition_rehearsal.QSizeF(*SIZE))
    modes: list = []

    def mode(_item):
        modes.append(_Mode([]))
        return modes[-1]

    return SimpleNamespace(item=item, core=SimpleNamespace(mode=mode, module=None), modes=modes, armed=armed)


def _drawn_with(calls) -> dict:
    """What of a run a pipeline is made from: its programs' passes, targets and samplers, its meshes' layouts and its
    fields' packs. Sizes, values and pictures are not."""
    programs = [([(type(p).__name__, getattr(p, "name", ""), getattr(p, "pack", b""), getattr(p, "vertex_pack", b""),
                   tuple((s.name, s.texture, s.filter, s.wrap, s.mips) for s in getattr(p, "samplers", ()) or ()))
                  for p in c[1]],
                 [(t.name, t.colour, t.samples, t.depth) for t in (c[3] if len(c) > 3 else {}).get("targets", ())])
                for c in calls if c[0] == "program"]
    return {"programs": programs, "meshes": [(c[1], c[3], c[4].get("instance_layout")) for c in calls if c[0] == "mesh"],
            "fields": [c[2:4] for c in calls if c[0] == "field"], "labels": [c[1] for c in calls if c[0] == "label"]}


@pytest.mark.parametrize("transition_id", KINDS)
def test_a_rehearsal_asks_for_every_pipeline_its_run_will(stage, transition_id):
    """The run itself, by the display's own layer, against the rehearsal of its spec: the same passes from the same packs
    into the same targets, the same meshes' layouts and the same fields, so nothing is left to make at its start."""
    spec = _spec(transition_id)
    rehearsal = TransitionRehearsal(stage.core, stage.item, spec)
    small = stage.modes[-1]
    layer = native_background.NativeBackgroundLayer(stage.core, stage.item)
    old, new = _image("a", (64, 36)), _image("b", (64, 36))
    layer.present(old)
    layer.transition(TransitionRun.start(run_id=5, start_ns=0, waiting=True, request=spec.build_request(
        runtime_generation=0, source_image=old, destination_image=new)))
    large = stage.modes[-1]
    assert small is not large
    for mode in (small, large):
        names = [o["texture"] for c in mode.calls if c[0] == "field" for o in c[1]["outputs"]]
        if names:
            mode.ready(names)
    drawn = _drawn_with(small.calls)
    assert drawn == _drawn_with(large.calls) and len(drawn["programs"]) == 2      # the photo's, then the run's
    assert bool(drawn["fields"]) == (transition_id == "capillary_bloom")
    assert bool(drawn["meshes"]) == (transition_id == "crumble")
    rehearsal.close()
    layer.close()


def test_a_rehearsal_is_out_of_the_picture_small_and_of_the_displays_own_shape(stage):
    rehearsal = TransitionRehearsal(stage.core, stage.item, _spec("burn"))
    (child,) = [c for c in stage.item.childItems()]
    assert child.x() + child.width() <= 0.0                       # left of everything the window shows
    assert child.width() * child.height() <= SIZE[0] * SIZE[1] / 100.0    # its frames cost next to nothing to fill
    assert child.width() / child.height() == SIZE[0] / SIZE[1]    # to the bit: the prepared geometry is kept by it
    configs = [c[1] for c in stage.modes[-1].calls if c[0] == "set"]
    assert configs[0]["layer"] == "content"                       # the display's background is one layer
    assert [c["fade_ms"] for c in configs if "fade_ms" in c] == [0]
    assert rehearsal._trace is None and rehearsal._clock_window is None
    rehearsal.close()
    assert not stage.item.childItems() and stage.modes[-1].composite.destroyed


@pytest.mark.parametrize("end", ["drawn", "failing", "never"])
def test_a_rehearsal_ends_with_the_frame_that_drew_it_or_when_it_cannot_be(stage, monkeypatch, end):
    monkeypatch.setattr(transition_rehearsal, "_FRAMES", 5)
    rehearsal = TransitionRehearsal(stage.core, stage.item, _spec("burn"))
    composite = stage.modes[-1].composite
    for _ in range(3):
        stage.armed.clear()
        rehearsal._verdict()
        assert not rehearsal.closed and stage.armed == ["afterRendering"]      # it looks again at the next frame
    composite.program_drawn, composite.failing = end == "drawn", end == "failing"
    rehearsal._verdict()
    assert rehearsal.closed is (end != "never")
    rehearsal._verdict() if not rehearsal.closed else None
    assert rehearsal.closed and composite.destroyed


def test_a_rehearsal_with_fields_is_not_drawn_before_they_are_in(stage):
    rehearsal = TransitionRehearsal(stage.core, stage.item, _spec("capillary_bloom"))
    stage.modes[-1].composite.program_drawn = True                # the plain picture's program
    rehearsal._verdict()
    assert not rehearsal.closed
    rehearsal.close()


def test_a_rehearsal_that_cannot_start_says_nothing_aloud_and_leaves_nothing(stage, monkeypatch, caplog):
    monkeypatch.setattr(TransitionRehearsal, "_start_run", lambda _s, _r: (_ for _ in ()).throw(RuntimeError("no")))
    rehearsal = TransitionRehearsal(stage.core, stage.item, _spec("burn"))
    assert rehearsal.closed and not stage.item.childItems()
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]


# --------------------------------------------------------------------------------------------- its place in the warm-up


class _Layer:
    """The display's layer, all its other units done."""

    def __init__(self, core) -> None:
        self.core, self.ready = core, True

    def next_warm_unit(self, _transition_id):
        return None

    def rehearses(self) -> bool:
        return self.ready

    def transition(self, _run) -> None:
        pass

    def close(self) -> None:
        pass


@pytest.fixture
def chain(stage, monkeypatch):
    from rendering.quick.transitions import implementation_registry as registry

    monkeypatch.setattr(registry, "next_quick_transition_warm_unit", lambda _transition_id: None)
    stage.item._native_layer = _Layer(stage.core)
    yield stage
    stage.item.close_native_layer()


def test_the_rehearsal_is_the_last_unit_and_comes_once_for_a_transition_and_its_settings(chain, monkeypatch):
    item = chain.item
    spec = _spec("crumble")
    earlier = [lambda: None]
    monkeypatch.setattr(item._native_layer, "next_warm_unit", lambda _tid: earlier[0] if earlier else None)
    assert item._gui_warm_unit(spec) is earlier[0]                # whatever else is left goes first
    earlier.clear()
    item._gui_warm_unit(spec)()
    assert item._rehearsal is not None and not item._rehearsal.closed
    assert item._gui_warm_unit(spec) is None                      # and the chain is done, the stage still at work
    seeds = {"seed": 77}
    again = replace(spec, parameters=tuple((k, seeds.get(k, v)) for k, v in spec.parameters))
    assert again != spec and rehearsal_key(again) == rehearsal_key(spec) and item._gui_warm_unit(again) is None
    (name, value), *_ = [p for p in spec.parameters if isinstance(p[1], bool)]
    other = replace(spec, parameters=tuple((k, (not v) if k == name else v) for k, v in spec.parameters))
    assert item._gui_warm_unit(other) is not None                 # other settings may draw other passes


def test_a_run_ends_the_rehearsal_and_the_managers_cancel_does_not(chain):
    item = chain.item
    spec = _spec("burn")
    item._gui_warm_unit(spec)()
    rehearsal = item._rehearsal
    item.cancel_warm_up()                                         # the manager does so as its chain is done
    assert not rehearsal.closed
    old, new = _image("a"), _image("b")
    run = TransitionRun.start(run_id=1, start_ns=0, request=spec.build_request(
        runtime_generation=0, source_image=old, destination_image=new))
    item.set_transition_run(run)
    assert rehearsal.closed and item._rehearsal is None


def test_another_window_has_rehearsed_nothing_and_a_layer_that_cannot_draw_rehearses_nothing(chain):
    item = chain.item
    spec = _spec("burn")
    item._gui_warm_unit(spec)()
    rehearsal = item._rehearsal
    item._window_changed()
    assert rehearsal.closed and item._gui_warm_unit(spec) is not None
    item._native_layer.ready = False
    assert item._gui_warm_unit(spec) is None
