"""N5.2h Fix 7 follow-up: the OpenGL first frame's stall was the run's own programs compiled and linked on the render
thread at its first record (Qt's program binary disk cache cold: up to ~150 ms for one 3D transition's program). The
layer's warm-up now queues every program a run may link to the core's OpenGL warmer (``gl_warm.h``: its own thread and
QRhi), one GUI-thread unit a transition that only reads the packs, so the run's create() loads the binary.

- Every pipeline a run's program can create on OpenGL (every route variant: the scene programs of each variant, the
  fragment programs with their instanced passes and their fields' compute entries) is one of the warmer's sets for that
  transition (``gl_warm_sets``), as the core pairs it: a pass with its own vertex stage as (vertex, fragment), a pass
  on the core's triangle as its fragment alone, a compute entry alone. Control: the sets a fragment-only enumerator
  gives miss the scene programs.
- The warm-up's last unit for a transition, on OpenGL with a core that has the warmer, queues those sets before any
  run. Controls: on Vulkan, and with a core built before the warmer, no such unit.
- The core's own programs a mode program links only at first use (scene clears and resolves, composite, environment,
  bloom and defocus stages, mips, storage copies; the 2160p cold session's Glass Shatter and Exploding Tiles first
  frames linked them) are not in any program's packs: the warmer queues them itself (``gl_warm.cpp`` kBuiltIns). Every
  shader the core's on-demand sources embed is one of kBuiltIns. Control: the scan of the warmer before them (no
  kBuiltIns) misses them all.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.quick.image_state import PresentationImage

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "native" / "core" / "python"
LOGICAL = (1600.0, 900.0)
PIXELS = (2400, 1350)


def _trc():
    if str(HARNESS) not in sys.path:
        sys.path.insert(0, str(HARNESS))
    import importlib

    return importlib.import_module("transition_route_check")


def _image(identity: str, size: tuple[int, int] = (64, 36)) -> PresentationImage:
    width, height = size
    return PresentationImage(identity=identity, source_path="", logical_size=(float(width), float(height)),
                             device_pixel_ratio=1.0, pixel_size=size, row_stride=width * 4,
                             rgba8=bytes((40, 80, 120, 255)) * (width * height))


def _pipeline_sets(passes) -> set[tuple[bytes, ...]]:
    """Each pipeline the core creates for ``passes`` as the warmer takes it (mode_content.cpp's build: a pass's own
    vertex stage with its fragment, else its fragment on the core's triangle; a compute entry alone). The core's own
    steps (environment, bloom, composite) are its built-ins."""
    from rendering.native.mode import ComputePass, ModePass

    sets: set[tuple[bytes, ...]] = set()
    for p in passes:
        if isinstance(p, ComputePass):
            sets.add((bytes(p.pack),))
        elif isinstance(p, ModePass):
            sets.add((bytes(p.geometry.vertex_pack), bytes(p.pack)) if p.geometry is not None else (bytes(p.pack),))
    return sets


def _run_pipelines(variant: str) -> tuple[object, set[tuple[bytes, ...]]] | None:
    """The renderer and every pipeline of the program the layer builds for ``variant``'s production run (None: the
    core does not draw it)."""
    from rendering.quick.render import native_background as nb
    from rendering.quick.transitions.native_scene import NativeScenePasses

    run = _trc().production_run(variant, [_image("old"), _image("new")], 1)
    request = run.request
    renderer = nb.native_transition_renderer(request.transition_id)
    if renderer is None:
        return None
    if isinstance(renderer, NativeScenePasses):
        scene = renderer.native_scene(run, LOGICAL)
        passes, _targets, _images = nb.scene_program(renderer, scene, nb.TEXTURE, nb.NEXT_TEXTURE, (2560, 1440),
                                                     PIXELS, (2560, 1440))
        return renderer, _pipeline_sets(passes)
    instanced = renderer.native_instanced_passes(request.parameter_dict())
    samplers = tuple(getattr(renderer, "native_samplers", ()))
    sets = _pipeline_sets(nb.transition_program(request.transition_id, nb.TEXTURE, nb.NEXT_TEXTURE,
                                                instanced=instanced, samplers=samplers))
    if hasattr(renderer, "native_fields"):
        folder = nb.transition_pack_path(renderer.transition_id).parent
        for field in renderer.native_fields(run, PIXELS):
            sets.update((bytes(pack),) for pack in field.recipe.with_input(nb.TEXTURE).pack_bytes(folder))
    return renderer, sets


VARIANTS = tuple(_trc().VARIANTS)


@pytest.mark.parametrize("variant", VARIANTS)
def test_every_pipeline_of_a_run_is_a_warm_set(variant):
    from rendering.quick.render.native_background import gl_warm_sets

    found = _run_pipelines(variant)
    if found is None:
        pytest.skip("the core does not draw this variant")
    renderer, pipelines = found
    assert pipelines
    missing = pipelines - set(gl_warm_sets(renderer))
    assert not missing, f"{len(missing)} of {len(pipelines)} pipelines are not warmed"


def test_control_a_fragment_only_enumerator_misses_the_scene_programs():
    """The control: the sets a fragment-only enumerator gives (each transition's fullscreen pack alone, the shape the
    core links for a fragment transition) leave scene programs unwarmed, so the guard above sees a missing pair."""
    from rendering.quick.render.native_background import transition_pack_path

    missed = []
    for variant in VARIANTS:
        found = _run_pipelines(variant)
        if found is None:
            continue
        renderer, pipelines = found
        path = transition_pack_path(renderer.transition_id)
        fragment_only = {(path.read_bytes(),)} if path.is_file() else set()
        if pipelines - fragment_only:
            missed.append(variant)
    scene = set(_trc().SCENE_VARIANTS)
    assert scene and scene <= set(missed)


class _Core:
    """A stand-in core: what the layer queues to the warmer; ``warmer`` False is a module built before it."""

    def __init__(self, warmer: bool = True) -> None:
        self.queued: list[list[tuple[bytes, ...]]] = []
        self.module = SimpleNamespace(gl_shader_warm=(lambda sets: len(sets)) if warmer else None)

    def gl_shader_warm(self, sets):
        self.queued.append([tuple(stage_set) for stage_set in sets])
        return len(self.queued[-1])

    def mode(self, _item):  # pragma: no cover - the warm-up never makes the mode
        raise AssertionError("the warm-up made the mode")


class _Item:
    def width(self) -> float:
        return 64.0

    def height(self) -> float:
        return 36.0

    def window(self):
        return None


def _warm_all(core, transition_id: str, backend: str, monkeypatch) -> int:
    from rendering.quick import bootstrap
    from rendering.quick.render import native_background as nb

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: backend)
    layer = nb.NativeBackgroundLayer(core, _Item())
    units = 0
    while (unit := layer.next_warm_unit(transition_id)) is not None and units < 64:
        unit()
        units += 1
    assert units < 64
    return units


@pytest.mark.parametrize("transition_id", ("crumble", "jigsaw", "capillary_bloom", "burn"))
def test_on_opengl_the_warm_up_queues_the_runs_programs_before_a_run(transition_id, monkeypatch):
    from rendering.quick.render.native_background import gl_warm_sets, native_transition_renderer

    core = _Core()
    _warm_all(core, transition_id, "opengl", monkeypatch)
    assert len(core.queued) == 1
    assert set(core.queued[0]) == set(gl_warm_sets(native_transition_renderer(transition_id)))


@pytest.mark.parametrize("backend, warmer", (("vulkan", True), ("opengl", False)))
def test_control_no_warmer_unit_on_vulkan_or_an_earlier_build(backend, warmer, monkeypatch):
    """The controls: Vulkan (its job QRhi and pipeline cache file) and a core built before the warmer queue nothing,
    and the warm-up ends one unit earlier."""
    _warm_all(_Core(), "crumble", "opengl", monkeypatch)               # the run modules imported first
    warmed = _Core()
    assert _warm_all(warmed, "crumble", "opengl", monkeypatch) == 2 and len(warmed.queued) == 1   # resolve, warmer
    core = _Core(warmer)
    assert _warm_all(core, "crumble", backend, monkeypatch) == 1                                   # the resolve alone
    assert core.queued == []


# The core's sources whose programs a mode program links only when it first uses them; the startup's own (backdrop,
# composite, load, probe, surfaces' pattern, spectrum) link before any run. mode.vert and mode_up.vert are the triangle.
_ON_DEMAND_SOURCES = ("mode_content.cpp", "post_stages.cpp", "mip_chain.cpp", "compute_passes.cpp", "cube_prefilter.cpp")
_TRIANGLE = {"mode_vert", "mode_up_vert"}
_CORE_SRC = ROOT / "native" / "core" / "src"


def _embedded(text: str) -> set[str]:
    return set(re.findall(r"\b([a-z0-9_]+_(?:vert|frag|comp))_qsb\b", text))


def _on_demand_shaders() -> set[str]:
    found: set[str] = set()
    for name in _ON_DEMAND_SOURCES:
        found |= _embedded((_CORE_SRC / name).read_text(encoding="utf-8"))
    return found - _TRIANGLE


def _warmed_built_ins(warm_source: str) -> set[str]:
    table = re.search(r"const BuiltIn kBuiltIns\[\] = \{(.*?)\n\};", warm_source, re.S)
    if table is None:
        return set()
    names: set[str] = set()
    for args in re.findall(r"SRPSS_WARM_(?:ON|COMPUTE)\(([^)]*)\)", table.group(1)):
        names |= {a.strip() for a in args.split(",")}
    return names - _TRIANGLE


def test_every_on_demand_core_shader_is_a_warmer_built_in():
    on_demand = _on_demand_shaders()
    assert {"scene_clear2_frag", "composite_opaque_frag", "bloom_up_frag", "mip_box_rgba8_comp",
            "storage_copy_comp"} <= on_demand  # the scan sees the session's cold links
    warmed = _warmed_built_ins((_CORE_SRC / "gl_warm.cpp").read_text(encoding="utf-8"))
    assert on_demand - warmed == set()


def _pairs_by_the_cores_answer(warm_source: str) -> bool:
    """Whether the warmer picks a lone fragment's triangle by the core's own function (mode_content.h ``fragmentUv``,
    which the core's pass check sets ``pass.uv`` from and ``vertexFor`` reads), with no uv name of its own to drift."""
    return ("fragmentUv(" in warm_source and '"vUv"' not in warm_source and '"v_uv"' not in warm_source)


def test_the_warmers_vertex_pairing_is_the_cores_own_answer():
    """A lone fragment's set is linked with the triangle the core's build pairs it with (mode.vert or mode_up.vert), so
    the program the warmer links is the one a record later loads (Qt's cache key is the stages' text). Control: the
    warmer of switch fix 7 (its own ``readsUp`` over a copied name) fails it."""
    warm = (_CORE_SRC / "gl_warm.cpp").read_text(encoding="utf-8")
    content = (_CORE_SRC / "mode_content.cpp").read_text(encoding="utf-8")
    assert _pairs_by_the_cores_answer(warm)
    assert "pass.uv = fragmentUv(" in content                           # the core's pass check sets the uv from it
    assert re.search(r"vertexFor = .*PassUv::Up \? vsUp : vs", content)  # and its build reads it


def test_control_the_warmer_without_built_ins_misses_them():
    source = (_CORE_SRC / "gl_warm.cpp").read_text(encoding="utf-8")
    without = re.sub(r"const BuiltIn kBuiltIns\[\] = \{.*?\n\};", "", source, flags=re.S)
    assert _on_demand_shaders() - _warmed_built_ins(without) == _on_demand_shaders()
    one_short = source.replace("    SRPSS_WARM_ON(mode_vert, scene_clear2_frag),\n", "", 1)
    assert one_short != source
    assert _on_demand_shaders() - _warmed_built_ins(one_short) == {"scene_clear2_frag"}
