"""The core's spared work, picture for picture (Docs/Tasks/Vulkan_Waste_Audit.md, 21 Dec; ABI 82): each thing the core no
longer does, against the same scene with it done. Every comparison is byte for byte. The wiring is
``tests/test_native_core_spared_work.py``'s; this is the GPU's side, about a minute an API.

Rounds (each API, one hidden child process each; Vulkan under the validation layer):
  tiles     a defocus step's gather over its lit tiles against the whole frame (``defocus_gather_whole``): a near layer
            with nothing in it, small and large discs over tile edges, corners and the frame's edge, radii from under a
            tile to past the neighbours looked at, one and four samples, and a card that is no whole tiles. OpenGL draws
            the whole frame both ways.
  runs      a run whose one pass draws no instance: not opened (counted), its frame the program's without that pass, a
            later reader of the depth and of the mipped colour served; an instance drawn opens it and changes the frame.
  capture   a capture's colour with and without a reader of its depth: the same, the depth read back only with one.
  levels    a reflection cube's levels: to the deepest read, exactly the whole chain's; past it, made once and held.
  resolves  a scene drawn in several runs with every run resolving all that is read against only what is read before the
            next run: whole, without its transparency and without its near blur, at one, two and four samples; how many
            resolves a record leaves out is the number worked out by hand.
  weld      a lattice sent welded against as sent: the same frame from fewer vertices; a shader reading its vertex
            index, and one drawn from a vertex past the mesh, refused by name.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/spared_work_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\Temp\\Scratch\\SRPSS\\native_spike\\validation_layers\\extracted [--apis vulkan opengl]
Evidence: .artifacts/evidence/native_core/spared_work/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import round_harness  # noqa: E402
from round_harness import APIS, CARD, Bench, Run, same  # noqa: E402
import post_stage_check as psc  # noqa: E402
import scene_target_check as stc  # noqa: E402

# ------------------------------------------------------------------------------------------------- the harness's shaders

QUADS_VERT = """#version 440
// A strip of quads across the card, one an instance.
void main()
{
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1));
    vec2 at = vec2(-0.8 + 0.5 * float(gl_InstanceIndex), -0.4);
    gl_Position = vec4(at + corner * vec2(0.4, 0.8), 0.2, 1.0);
}
"""
QUADS_FRAG = """#version 440
layout(location = 0) out vec4 colour;
layout(location = 1) out vec4 emission;
void main() { colour = vec4(0.9, 0.2, 0.1, 1.0); emission = vec4(0.4); }
"""
OTHER_FRAG = """#version 440
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
void main() { colour = vec4(vUv, 0.5, 1.0); }
"""
#: Reads the scene's colour (a mip of the other target too) and its depth: what a run left to the ones after it.
READ_FRAG = """#version 440
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_scene;
layout(binding = 2) uniform sampler2D u_depth;
void main()
{
    ivec2 at = ivec2(gl_FragCoord.xy);
    colour = vec4(texelFetch(u_scene, at, 0).rgb, texelFetch(u_depth, at, 0).r);
}
"""
LOOK_FRAG = """#version 440
// The scene's colour on the surface, so the scene is a target something reads.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_scene;
void main() { colour = vec4(texelFetch(u_scene, ivec2(gl_FragCoord.xy), 0).rgb, 1.0); }
"""
FACE_FRAG = """#version 440
// Face %(face)d: a pattern that turns with u_turn.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
layout(std140, binding = 18) uniform Face { float u_turn; };
void main()
{
    colour = vec4(fract(vUv * 3.0 + u_turn), 0.15 * float(%(face)d) + 0.1 * u_turn, 1.0);
}
"""
LATTICE = 24
WAVE_VERT = """#version 440
// A lattice standing in waves; a facet's flat colour is its last vertex's, so the order of the vertices is in the frame.
layout(location = 0) in vec2 aUv;
layout(location = 0) out vec3 vColour;
layout(location = 1) flat out vec3 vFacet;
void main()
{
    float height = 0.25 * sin(9.0 * aUv.x) * cos(7.0 * aUv.y);
    vColour = vec3(aUv, 0.5 + height);
    vFacet = fract(vec3(aUv * 13.7, aUv.x * 5.1 + aUv.y * 3.3)%(index)s);
    gl_Position = vec4(aUv.x * 1.8 - 0.9, aUv.y * 1.6 - 0.8 + height, 0.5 + 0.5 * height, 1.0);
}
"""
WAVE_FRAG = """#version 440
layout(location = 0) in vec3 vColour;
layout(location = 1) flat in vec3 vFacet;
layout(location = 0) out vec4 colour;
layout(location = 1) out vec4 emission;
void main() { colour = vec4(mix(vColour, vFacet, 0.4), 1.0); emission = vec4(0.0); }
"""


def lattice_vertices(cells: int = LATTICE) -> bytes:
    """``cells`` x ``cells`` quads as separate triangles: six vertices a quad, each corner in up to six of them."""
    values: list[float] = []
    for row in range(cells):
        for column in range(cells):
            u0, u1, v0, v1 = column / cells, (column + 1) / cells, row / cells, (row + 1) / cells
            values += [u0, v0, u0, v1, u1, v1, u0, v0, u1, v1, u1, v0]
    return struct.pack(f"<{len(values)}f", *values)


def bake(folder: Path, rounds: tuple[str, ...]) -> dict:
    """The packs by name; ``"scene"``: the scene targets' own set, for the capture's round."""
    import post_stages
    import probe_rings

    texts = {"quads.vert": QUADS_VERT, "quads.frag": QUADS_FRAG, "other.frag": OTHER_FRAG, "read.frag": READ_FRAG,
             "look.frag": LOOK_FRAG,
             "wave.vert": WAVE_VERT % {"index": ""},
             "wave_index.vert": WAVE_VERT % {"index": " + vec3(float(gl_VertexIndex) * 0.01)"},
             "wave.frag": WAVE_FRAG, **{f"face{f}.frag": FACE_FRAG % {"face": f} for f in range(6)}}
    packs = {name: probe_rings.bake(text, f"spared_{name}", folder) for name, text in texts.items()}
    # Only the EB scene's own fragments of the post stages' set.
    packs |= {name: probe_rings.bake(text, f"spared_{name}.frag", folder) for name, text in post_stages.texts().items()
              if name in ("backdrop", "near") or name.startswith("eb_layer")}
    if "capture" in rounds:
        import scene_targets

        packs["scene"] = scene_targets.bake_all(folder / "scene")
    return packs


def _layout():
    from rendering.native.mode import MeshAttribute, RecordLayout

    return RecordLayout(8, (MeshAttribute("aUv", 2, 0),))


# --------------------------------------------------------------------------------------------------------- the rounds

def round_tiles(bench: Bench) -> dict:
    import post_stages as ps

    # (disc: centre, radius, circle; spot: centre, radius, light); the gather's radius. One 32-pixel tile is 0.083 of
    # the card's height.
    near = {
        "empty": ([-5.0, -5.0, 0.0, 0.0], [-5.0, -5.0, 0.0, 0.0]),
        "small": ([0.31, 0.47, 0.01, 6.0], [-5.0, -5.0, 0.0, 0.0]),
        "corner": ([0.0, 0.0, 0.05, 9.0], [1.0, 1.0, 0.012, 6.0]),
        "edge": ([0.5, 1.0, 0.08, 14.0], [0.049, 0.0835, 0.004, 8.0]),
        "large": ([0.55, 0.45, 0.4, 11.0], [0.2, 0.2, 0.02, 4.0]),
    }
    cases = [(name, radius, 1, CARD) for name in near for radius in (3.0, 12.0, 47.0)]
    cases += [(name, 12.0, 4, CARD) for name in near] + [("large", 24.0, 1, (600, 350)), ("small", 24.0, 1, (600, 350))]
    cases += [("small", 118.0, 1, CARD), ("corner", 150.0, 1, CARD)]     # past the neighbours looked at: drawn whole
    checks, facts = {}, {}
    programs: dict = {}
    try:
        for name, radius, samples, card in cases:
            key = (samples, card)
            level = min(ps.read_level(radius), ps.read_level_cap((640, 384)))
            disc, spot = near[name]
            if key not in programs:
                passes, targets = ps.eb_program(bench.packs, samples=samples, variant="no_transparency", capture=False)
                programs[key] = (Run(bench, passes, targets, ps.values_for(passes), card=card), passes)
            run, passes = programs[key]
            # The backdrop is dark and flat: the gather is what differs.
            values = ps.values_for(passes, None, u_near_disc=disc, u_near_spot=spot, u_defocus_radius=radius,
                                   u_defocus_level=level)
            tiled = run.read(values)
            psc._controls(bench.core, ("defocus_gather_whole",), True)
            try:
                run.scene.mode.settings(dict(values, u_back_gain=values["u_back_gain"] * 0.9))
                run.read()
                whole = run.read(values)
            finally:
                psc._controls(bench.core, ("defocus_gather_whole",), False)
            label = f"{name}_r{radius:g}_{samples}x" + ("" if card == CARD else "_part_tiles")
            found = same(tiled, whole)
            facts[label] = found
            checks[label] = found["compared"] >= 3 and not found["differ"]
            if name == "large" and card == CARD and samples == 1 and radius == 12.0:
                bare = run.read(ps.values_for(passes, None, u_near_disc=near["empty"][0], u_near_spot=near["empty"][1],
                                              u_defocus_radius=radius, u_defocus_level=level))
                checks["the_gather_is_in_the_picture"] = bool(same(tiled, bare, only=("scene.colour",))["differ"])
    finally:
        for run, _passes in programs.values():
            run.__exit__()
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_runs(bench: Bench) -> dict:
    import post_stages as ps
    from rendering.native.mode import ModePass, ModeTarget, PassGeometry, PassOutput, PassSampler, TargetAttachment

    packs = bench.packs
    checks, facts = {}, {}
    for samples in (1, 4):
        scene = ModeTarget("scene", (TargetAttachment("colour", "rgba16f"), TargetAttachment("emission", "rgba16f")),
                           depth=True, samples=samples)
        other = ModeTarget("other", (TargetAttachment("colour", "rgba8"),))
        seen = ModeTarget("seen", (TargetAttachment("colour", "rgba16f"),))
        backdrop = ModePass("backdrop", packs["backdrop"], "replace", target="scene",
                            outputs=(PassOutput(True, "replace"), PassOutput(True, "replace")), depth_test="always",
                            depth_write=True)
        between = ModePass("other", packs["other.frag"], "replace", target="other")
        quads = ModePass("quads", packs["quads.frag"], "replace", target="scene",
                         outputs=(PassOutput(True, "replace"), PassOutput(True, "replace")), depth_test="less",
                         depth_write=True,
                         geometry=PassGeometry(packs["quads.vert"], topology="triangle_strip", vertices=4,
                                               instances="u_quads"))
        read = ModePass("read", packs["read.frag"], "replace", target="seen", samplers=(
            PassSampler("u_scene", "scene.colour", "nearest"), PassSampler("u_depth", "scene.depth", "nearest")))
        show = ModePass("show", packs["other.frag"], "replace")
        targets = (scene, other, seen)
        values = {k: v for k, v in ps.SETTINGS.items() if k.startswith("u_back_")}
        values |= {"u_back_near": 0.7, "u_back_far": 0.9}       # behind the quads in either API's clip depth
        with Run(bench, (backdrop, between, read, show), targets, values) as run:
            without = run.read()
        before = bench.live("mode_empty_runs")
        with Run(bench, (backdrop, between, quads, read, show), targets, dict(values, u_quads=0)) as run:
            none = run.read()
            skipped = bench.live("mode_empty_runs") - before
            drawn = run.read(dict(values, u_quads=2))
            after = bench.live("mode_empty_runs")
            again = run.read(dict(values, u_quads=2, u_back_gain=1.0))
            opened = bench.live("mode_empty_runs") == after
            back = run.read(dict(values, u_quads=0))
        facts[f"{samples}x"] = {"skipped": skipped, "none": same(none, without), "back": same(back, without)}
        checks[f"{samples}x_an_empty_run_is_not_opened"] = skipped > 0
        checks[f"{samples}x_the_picture_is_the_same_without_it"] = (
            not same(none, without)["differ"] and not same(back, without)["differ"]
            and same(none, without)["compared"] >= 4)
        checks[f"{samples}x_a_run_that_draws_is_opened"] = opened and bool(same(drawn, without)["differ"]) \
            and bool(same(again, drawn)["differ"])
        # The later reader saw the quads through the run's own resolves (colour) and the nearest depth.
        checks[f"{samples}x_a_later_pass_reads_what_the_run_left"] = "seen.colour" in same(drawn, without)["differ"]
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_capture(bench: Bench) -> dict:
    import scene_targets as st

    checks, facts = {}, {}
    for samples in (1, 4):
        got = {}
        for label, with_show in (("read", True), ("unread", False)):
            passes = st.passes(bench.packs["scene"], with_show=with_show)
            values = st.settings(ambient_size=stc.AMBIENT, with_show=with_show)
            with Run(bench, passes, st.targets(samples=samples, ambient_size=stc.AMBIENT), values) as run:
                got[label] = run.read()
        found = same(got["read"], got["unread"], only=[n for n in got["read"] if n != "frame"])
        facts[f"{samples}x"] = {**found, "read": sorted(got["read"]), "unread": sorted(got["unread"])}
        checks[f"{samples}x_the_depth_is_captured_for_its_reader"] = "scene.capture_depth" in got["read"]
        checks[f"{samples}x_and_for_no_one_else"] = "scene.capture_depth" not in got["unread"]
        checks[f"{samples}x_the_captured_colour_is_the_same"] = (
            "scene.capture_colour" in got["unread"] and not found["differ"])
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_levels(bench: Bench) -> dict:
    from rendering.native.mode import ModePass, ModeTarget, PrefilterStep, TargetAttachment

    side, levels = 32, 6
    cube = ModeTarget("probe", (TargetAttachment("colour", "rgba16f"),), size=(side, side), cube=True,
                      allocation="exact")
    faces = [ModePass(f"face{f}", bench.packs[f"face{f}.frag"], "replace", target="probe", face=f) for f in range(6)]
    show = ModePass("show", bench.packs["other.frag"], "replace")

    def names(low, high):
        return [f"probe.colour#{f}" + (f"@{level}" if level else "") for f in range(6) for level in range(low, high)]

    def program(deepest):
        return (*faces, PrefilterStep("filter", "probe", deepest=deepest), show)

    checks, facts = {}, {}
    with Run(bench, program(None), (cube,), {"u_turn": 0.1}) as run:
        first, second = run.read(), run.read({"u_turn": 0.6})
    checks["the_turn_changes_every_level"] = len(same(first, second)["differ"]) >= 6 * levels
    for deepest in (0, 2, levels - 1):
        with Run(bench, program("u_deepest"), (cube,), {"u_turn": 0.1, "u_deepest": deepest}) as run:
            made, turned = run.read(), run.read({"u_turn": 0.6, "u_deepest": deepest})
            whole = run.read({"u_turn": 0.6, "u_deepest": levels - 1})
        label = f"deepest_{deepest}"
        facts[label] = {"first": same(made, first)["differ"], "turned": same(turned, second)["differ"]}
        checks[f"{label}_the_first_record_makes_every_level"] = not same(made, first)["differ"]
        checks[f"{label}_the_levels_read_are_the_whole_chains"] = \
            not same(turned, second, only=names(0, deepest + 1))["differ"]
        if deepest < levels - 1:
            checks[f"{label}_the_rest_are_left_alone"] = \
                not same(turned, first, only=names(deepest + 1, levels))["differ"]
        checks[f"{label}_a_deeper_reader_gets_them_again"] = not same(whole, second)["differ"]
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


#: The resolves one record leaves out at more than one sample, by variant (Vulkan; the scene's colour and emission are
#: read at the end). "full": the first run's emission (the capture reads its colour), then both of the transparency's
#: run (the near blur's run follows with no reader between). "no_transparency": the first run's emission.
#: "no_defocus": the same, the transparency's run being the last. OpenGL clears the first run by its pass, on a render
#: target of its own that resolves everything.
SPARED_RESOLVES = {"full": 3, "no_transparency": 1, "no_defocus": 1}


def round_resolves(bench: Bench) -> dict:
    import post_stages as ps

    checks, facts = {}, {}
    records = 4
    for variant, spared in SPARED_RESOLVES.items():
        for samples in (1, 2, 4):
            passes, targets = ps.eb_program(bench.packs, samples=samples, variant=variant)
            values = ps.values_for(passes, None)
            other = dict(values, u_back_gain=values["u_back_gain"] * 0.9)
            with Run(bench, passes, targets, values) as run:
                run.read(values)
                counts, frames = {}, {}
                for label, every in (("only_what_is_read", False), ("every_run", True)):
                    psc._controls(bench.core, ("resolve_every_run",), every)
                    try:
                        before = bench.live("scene_target_resolves_spared")
                        for i in range(records):
                            run.scene.mode.settings(values if i % 2 else other)
                            run.host.frames(1)
                        counts[label] = bench.live("scene_target_resolves_spared") - before
                        run.read(other)
                        frames[label] = run.read(values)
                    finally:
                        psc._controls(bench.core, ("resolve_every_run",), False)
            label = f"{variant}_{samples}x"
            found = same(frames["only_what_is_read"], frames["every_run"])
            expected = 0 if samples == 1 else records * (spared if bench.vulkan else spared - 1)
            facts[label] = {"same": found, "spared": counts, "expected": expected}
            checks[f"{label}_same_picture"] = found["compared"] >= 3 and not found["differ"]
            checks[f"{label}_resolves_left_out"] = counts == {"only_what_is_read": expected, "every_run": 0}
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


def round_weld(bench: Bench) -> dict:
    from rendering.native.mode import ModePass, ModeTarget, PassGeometry, PassOutput, PassSampler, TargetAttachment

    vertices, layout = lattice_vertices(), _layout()
    show = ModePass("show", bench.packs["look.frag"], "replace", samplers=(
        PassSampler("u_scene", "scene.colour", "nearest"),))

    def program(vertex, **geometry):
        return (ModePass("wave", bench.packs["wave.frag"], "replace", target="scene",
                         outputs=(PassOutput(True, "replace"), PassOutput(True, "replace")), depth_test="less",
                         depth_write=True, geometry=PassGeometry(bench.packs[vertex], mesh="lattice",
                                                                 **({"vertices": "mesh"} | geometry))), show)

    checks, facts = {}, {}
    for samples in (1, 4):
        target = ModeTarget("scene", (TargetAttachment("colour", "rgba16f"), TargetAttachment("emission", "rgba16f")),
                            depth=True, samples=samples)
        got = {}
        for label, weld in (("sent", False), ("welded", True)):
            with Run(bench, program("wave.vert"), (target,), {},
                     meshes=(("lattice", vertices, layout, {"weld": weld}),)) as run:
                got[label] = run.read()
                facts[f"{samples}x_{label}"] = run.state["mesh_buffers"]["meshes"][0]
        checks[f"{samples}x_the_same_picture"] = not same(got["sent"], got["welded"])["differ"]
        checks[f"{samples}x_something_is_drawn"] = bool(got["sent"]["scene.colour"]["array"][..., :3].any())
    sent, welded = facts["1x_sent"], facts["1x_welded"]
    checks["its_corners_once_its_count_as_sent"] = (
        (welded["own_vertices"], welded["vertex_count"]) == ((LATTICE + 1) ** 2, 6 * LATTICE ** 2)
        and welded["bytes"] == 8 * (LATTICE + 1) ** 2 + 4 * 6 * LATTICE ** 2)
    checks["as_sent_nothing_is_welded"] = (sent["own_vertices"], sent["vertex_count"]) == (0, 6 * LATTICE ** 2)
    target = ModeTarget("scene", (TargetAttachment("colour", "rgba16f"), TargetAttachment("emission", "rgba16f")),
                        depth=True)
    for label, vertex, geometry, reason in (("vertex_index", "wave_index.vert", {}, "welded mesh"),
                                            ("past_the_mesh", "wave.vert", {"vertices": 6 * LATTICE ** 2 + 3},
                                             "draws to vertex")):
        with Run(bench, program(vertex, **geometry), (target,), {},
                 meshes=(("lattice", vertices, layout, {"weld": True}),)) as run:
            refused = run.read()
            facts[label] = str(run.state.get("last_reason"))
        checks[f"{label}_is_refused_by_name"] = reason in facts[label] \
            and not refused["scene.colour"]["array"][..., :3].any()
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------------------------------------------------------- the run

HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="SPARED WORK", evidence="spared_work", bake=bake,
    rounds={"tiles": (round_tiles, APIS), "runs": (round_runs, APIS), "capture": (round_capture, APIS),
            "levels": (round_levels, APIS), "resolves": (round_resolves, APIS), "weld": (round_weld, APIS)})


def main(argv: list[str] | None = None) -> int:
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
