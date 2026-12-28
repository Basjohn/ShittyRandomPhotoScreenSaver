"""N3.1's scene targets (decision D14), GPU-free.

- The rules in Python (``rendering.native.scene_targets``, the reference the module is held to): the bucket is the
  Python renderer's; the allocation grows at once and shrinks only two or more buckets below (a drag across one bucket
  boundary does not thrash; control: a rule that re-buckets at every change thrashes); the content viewport puts the
  content at the image's bottom rows on OpenGL (F1's flipped core targets) and Vulkan alike (control: one viewport for
  both backends puts it at the top on OpenGL); the clamp.
- The one sampling request owner (``rendering.gl_programs.scene3d.scene_samples``): every Visualizer's request is one the
  core draws, for every tier; fixed requests ignore the tier.
- The Python face's declarations (``rendering.native.mode``): targets, passes on targets, captures.
- On the built module (``release/native_module``, compiled only on GitHub; these skip without it): its GPU-free rules
  equal the Python reference, and the program admission's refusals with their reasons.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
from pathlib import Path

import pytest

from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS, SCENE_SAMPLES_MAX, scene_samples
from rendering.native import loader
from rendering.native.mode import CapturePass, ModePass, ModeTarget, PassOutput, PassSampler, TargetAttachment, \
    program_json
from rendering.native.scene_targets import (SCENE_BUCKET, bucket_pixels,
                                            next_allocation)

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT
HARNESS = ROOT / "native" / "core" / "python"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))


# ------------------------------------------------------------------------------------------------- the rules

def test_a_bucket_is_the_least_whole_number_of_steps_that_holds_the_pixels():
    for pixels in range(1, 4400, 7):
        bucket = bucket_pixels(pixels)
        assert bucket % SCENE_BUCKET == 0 and bucket - SCENE_BUCKET < pixels <= bucket


def _drag(rule, sizes):
    """Reallocations of a target dragged through ``sizes`` (each the content's (w, h)) under ``rule``."""
    current, count = (0, 0), 0
    for size in sizes:
        allocation, reason = rule(current, size)
        assert allocation[0] >= size[0] and allocation[1] >= size[1], "an allocation always covers its content"
        if allocation != current:
            count += 1
        current = allocation
    return count


def _rebucket_every_change(current, needed):
    """The control: an allocation that follows the needed size's bucket both ways at once."""
    bucketed = (bucket_pixels(needed[0]), bucket_pixels(needed[1]))
    return bucketed, "" if bucketed == tuple(current) else "changed"


def test_the_allocation_grows_at_once_and_shrinks_only_two_buckets_below():
    assert next_allocation((0, 0), (100, 70)) == ((128, 128), "made")
    assert next_allocation((128, 128), (129, 70)) == ((192, 128), "grown")      # one axis past: grown at once
    assert next_allocation((128, 128), (128, 128)) == ((128, 128), "")
    assert next_allocation((256, 256), (130, 250)) == ((256, 256), "")          # one bucket below: kept
    assert next_allocation((256, 256), (128, 250)) == ((128, 256), "shrunk")    # two buckets below on one axis
    # Each axis on its own (audit 2, L1): one bucket below on the width is kept while the height shrinks.
    assert next_allocation((1024, 640), (900, 100)) == ((1024, 128), "shrunk")


def _both_axes_at_once(current, needed):
    """The control: the rule before audit 2's L1, a grow or shrink on either axis re-bucketing both."""
    bucketed = (bucket_pixels(needed[0]), bucket_pixels(needed[1]))
    if current[0] <= 0 or current[1] <= 0:
        return bucketed, "made"
    if needed[0] > current[0] or needed[1] > current[1]:
        return bucketed, "grown"
    if current[0] - bucketed[0] >= 2 * SCENE_BUCKET or current[1] - bucketed[1] >= 2 * SCENE_BUCKET:
        return bucketed, "shrunk"
    return tuple(current), ""


def test_a_grow_on_one_axis_keeps_the_other_axis():
    """Audit 2, L1 (the auditor's sizes): a diagonal resize whose height dips one bucket while the width grows keeps
    the height's allocation, so the next small move reallocates nothing."""
    sizes = [(1000, 1000), (1030, 950), (1030, 970)]
    assert next_allocation((1024, 1024), (1030, 950)) == ((1088, 1024), "grown")
    assert _drag(next_allocation, sizes) == 2                                   # made, then grown once
    # The control: re-bucketing both axes at a grow reallocates again at the dip's return (1088 x 960, then x 1024).
    assert _drag(_both_axes_at_once, sizes) == 3


def test_a_drag_across_one_bucket_boundary_does_not_thrash():
    width = 1024                                                                # a bucket boundary
    across = [(w, 500) for w in range(width - 20, width + 21)] * 3 + [(w, 500) for w in range(width + 20, width - 21, -1)]
    assert _drag(next_allocation, across) == 2                                  # made, then grown once; never shrunk
    # The control: re-bucketing at every change reallocates at every crossing of 1024 (the plan's thrash).
    assert _drag(_rebucket_every_change, across) > 4
    # A long drag reallocates at bucket crossings only (800 -> 1000 px, 1 px steps): at most one per bucket passed.
    grow = [(w, 600) for w in range(800, 1001)]
    assert _drag(next_allocation, grow) <= 1 + (bucket_pixels(1000) - bucket_pixels(800)) // SCENE_BUCKET


# The rules the core module draws by (``native/core/src``), written down a second time here to hold it to them.
def content_viewport(y_up_in_framebuffer, allocation, content):
    """QRhi's viewport (x, y from the framebuffer's bottom-left, w, h) of ``content`` in ``allocation``."""
    width, height = min(content[0], allocation[0]), min(content[1], allocation[1])
    return 0, (allocation[1] - height) if y_up_in_framebuffer else 0, width, height


def clamp_samples(supported, requested):
    """The largest count in ``supported`` not above ``requested``; 1 when there is none."""
    return max((count for count in supported if count <= requested), default=1)


def _memory_rows(y_up: bool, allocation, viewport) -> tuple[int, int]:
    """The memory rows (row 0 first) a QRhi viewport covers on a core target: on OpenGL the viewport's y counts from
    memory row 0 (F1 flips the core's targets, so memory row 0 is the image's top); elsewhere QRhi turns it into
    allocation height - (y + h) from the top."""
    _x, y, _w, h = viewport
    top = y if y_up else allocation[1] - (y + h)
    return top, top + h


@pytest.mark.parametrize("allocation,content", [((128, 128), (100, 70)), ((1920, 1088), (1900, 1080)),
                                                ((64, 64), (64, 64)), ((320, 192), (301, 131))])
def test_the_content_lies_at_the_images_bottom_rows_on_both_backends(allocation, content):
    rows = (allocation[1] - content[1], allocation[1])                          # the image's last ones, top first
    for y_up in (True, False):                                                  # OpenGL, Vulkan (and D3D)
        viewport = content_viewport(y_up, allocation, content)
        assert viewport[0] == 0 and viewport[2:] == content
        assert _memory_rows(y_up, allocation, viewport) == rows
    # The control: one viewport for every backend (y 0) puts OpenGL's content at the image's top rows.
    if content[1] < allocation[1]:
        assert _memory_rows(True, allocation, (0, 0, *content)) != rows


def test_the_clamp_takes_the_largest_supported_count_not_above_the_request():
    assert clamp_samples([1, 2, 4, 8], 8) == 8
    assert clamp_samples([1, 2, 4], 8) == 4                                     # 8 removed: drawn as 4
    assert clamp_samples([1, 2, 4, 8], 3) == 2
    assert clamp_samples([1], 4) == 1
    assert clamp_samples([], 4) == 1


# ------------------------------------------------------------------------------------------------- the request owner

@pytest.mark.parametrize("tier", list(SCENE3D_DETAIL_TIERS))
def test_every_visualizer_asks_for_samples_the_core_draws_at_every_tier(tier):
    from rendering.quick.visualizer.implementations.extruded_bubble import _scene_samples
    from rendering.quick.visualizer.implementations.extruded_spectrum import extruded_quality
    from rendering.quick.visualizer.implementations.sphere_voxel import sphere_samples

    detail = SCENE3D_DETAIL_TIERS[tier]
    wanted = max(1, detail.overlay_samples)                 # no samples at all is refused, and nothing is drawn
    assert scene_samples(detail) == wanted                                      # Neon Lake's (shockwave_quality)
    assert _scene_samples({"scene3d_detail": tier}) == sphere_samples({"scene3d_detail": tier}) == wanted
    for smooth in (False, True):
        parameters = {"scene3d_detail": tier, "extruded_spectrum_smooth_edges": smooth,
                      "extruded_spectrum_face_mirror": 0.5, "backdrop": None}
        assert extruded_quality(parameters)[0] == (wanted if smooth else 1)
    # Declared fixed requests ignore the tier (D14 choice D); every request is at most SCENE_SAMPLES_MAX (8 Dec).
    assert scene_samples(detail, fixed=2) == 2 and scene_samples(detail, fixed=1) == 1
    assert scene_samples(detail, fixed=8) == SCENE_SAMPLES_MAX == 2 and detail.overlay_samples <= SCENE_SAMPLES_MAX


def test_the_fixed_requests_are_declared_once_through_the_owner():
    from rendering.quick.scene3d import waveform_plan

    assert waveform_plan.SCENE_SAMPLES == scene_samples(None, fixed=2) == 2
    with pytest.raises(ValueError):
        scene_samples(None)                                                     # a tier request needs its tier


# ------------------------------------------------------------------------------------------------- the declarations

def test_the_program_declares_its_targets_and_captures():
    scene = ModeTarget("scene", (TargetAttachment("colour", "rgba16f"), TargetAttachment("emission", "rgba16f",
                                                                                         (0.0, 0.0, 0.0, 1.0))),
                       depth=True, samples=4)
    ambient = ModeTarget("ambient", (TargetAttachment("coverage"),), size=(300, 170))
    passes = (ModePass("draw", b"a", "replace", target="scene", outputs=(PassOutput(), PassOutput(False)),
                       depth_test="less", depth_write=True),
              CapturePass("background", "scene"),
              ModePass("show", b"b", "alpha", samplers=(PassSampler("u_scene", "scene.capture_colour"),)))
    declared, packs = program_json(passes, (scene, ambient))
    program = json.loads(declared)
    assert packs == [b"a", b"", b"b"]                                           # a capture has no fragment
    assert program["targets"][0] == {"name": "scene", "size": "surface",
                                     "colour": [{"name": "colour", "format": "rgba16f"},
                                                {"name": "emission", "format": "rgba16f", "clear": [0.0, 0.0, 0.0, 1.0]}],
                                     "depth": True, "samples": 4}
    assert program["targets"][1]["size"] == [300, 170] and "depth" not in program["targets"][1]
    assert program["passes"][0]["target"] == "scene"
    assert program["passes"][0]["attachments"] == [{"write": True}, {"write": False}]
    assert program["passes"][0]["depth"] == {"test": "less", "write": True}
    assert program["passes"][1] == {"name": "background", "capture": "scene"}
    assert "target" not in program["passes"][2]
    # A program with no targets declares as N2.9's did.
    assert set(json.loads(program_json((ModePass("x", b"c"),))[0])) == {"passes"}


def test_the_face_refuses_what_it_can_tell():
    with pytest.raises(ValueError):
        TargetAttachment("colour", "rg16f")                                     # QRhi has no RG16F
    with pytest.raises(ValueError):
        ModeTarget("scene", ())
    with pytest.raises(ValueError):
        ModeTarget("scene", (TargetAttachment("a"),), samples=16)
    with pytest.raises(ValueError):
        ModePass("p", b"", depth_test="sometimes")
    with pytest.raises(ValueError):
        PassOutput(True, "screen")
    with pytest.raises(ValueError):
        TargetAttachment("lin", "r32f", resolve="median")
    with pytest.raises(ValueError):
        TargetAttachment("lin", "rgba16f", resolve="nearest")               # the minimum of one float channel


def test_a_nearest_attachment_declares_its_resolve():
    """D14 point 10 (b): an R32F attachment resolved to the nearest sample says so; the average is the default."""
    target = ModeTarget("lin", (TargetAttachment("colour"), TargetAttachment("lin", "r32f", (1.0, 1.0, 1.0, 1.0),
                                                                             resolve="nearest")), depth=True, samples=4)
    colour, lin = target.declaration()["colour"]
    assert "resolve" not in colour
    assert lin == {"name": "lin", "format": "r32f", "clear": [1.0, 1.0, 1.0, 1.0], "resolve": "nearest"}


# ------------------------------------------------------------------------------------------------- the built module

built = pytest.mark.skipif(
    not BUILT, reason=NOT_BUILT)


@pytest.fixture(scope="module")
def core():
    from rendering import native

    loaded = native.load(MODULE_DIR)
    if loaded.abi < 17:
        pytest.skip(f"the built module speaks ABI {loaded.abi}; scene targets are ABI 17")
    return loaded


@built
def test_the_modules_rules_are_the_python_reference(core):
    for current in ((0, 0), (128, 128), (256, 192), (1024, 640), (1024, 1024)):
        for needed in ((1, 1), (100, 70), (129, 70), (130, 250), (128, 250), (900, 100), (1025, 641), (1030, 950)):
            assert core.scene_target_next_allocation(current, needed) == next_allocation(current, needed)
    for allocation, content in (((128, 128), (100, 70)), ((320, 192), (301, 131)), ((64, 64), (64, 64))):
        for y_up in (True, False):
            assert core.scene_target_viewport(y_up, allocation, content) == content_viewport(y_up, allocation, content)
    for supported in ([1, 2, 4, 8], [1, 2, 4], [1], []):
        for requested in range(1, 9):
            assert core.scene_target_clamp(supported, requested) == clamp_samples(supported, requested)


@built
def test_the_modules_one_pixel_control_changes_the_real_allocation_rule(core):
    sizes = [(width, 70) for width in range(100, 108)] + [(width, 70) for width in range(106, 99, -1)]
    current = expected = (0, 0)
    try:
        core.scene_target_control("one_pixel_bucket", 1)
        for needed in sizes:
            expected = tuple(need if have <= 0 or need > have or have - need >= 2 else have
                             for have, need in zip(expected, needed))
            current, _reason = core.scene_target_next_allocation(current, needed)
            assert current == expected
        assert current != next_allocation((0, 0), sizes[-1])[0]  # the normal rule rejects this broken form
        for name, value in (("missing_control", 1), ("content_at_top", 2), ("allocation_steps", -1)):
            with pytest.raises(ValueError):
                core.scene_target_control(name, value)
    finally:
        core.scene_target_control("one_pixel_bucket", 0)
    assert core.scene_target_next_allocation((0, 0), sizes[0]) == next_allocation((0, 0), sizes[0])


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    import scene_targets

    return scene_targets.bake_all(tmp_path_factory.mktemp("scene_targets"))


@built
@pytest.mark.qt
def test_the_harness_program_is_admitted_with_its_reads(core, packs, qt_app):
    import scene_targets

    layout = core.mode_program_layout(scene_targets.passes(packs), scene_targets.targets(samples=4))
    scene, ambient = layout["targets"]
    assert scene["capture"] and scene["depth_read"] and scene["colour"][0]["read"]
    assert not scene["colour"][1]["read"]                                       # emission: never sampled
    assert ambient["colour"][0]["read"] and ambient["colour"][1]["read"]
    by_name = {p["name"]: p for p in layout["passes"]}
    assert by_name["planes"]["frag_depth"] and by_name["planes"]["target"] == "scene"
    assert by_name["background"]["capture"]
    assert by_name["show"]["target"] == "surface"
    assert [a["blend"] for a in by_name["ambient"]["attachments"]] == ["premultiplied", "additive"]


def _refused(core, passes, targets, fragment: str):
    with pytest.raises(ValueError) as caught:
        core.mode_program_layout(passes, targets)
    assert fragment in str(caught.value), str(caught.value)


@built
@pytest.mark.qt
def test_the_admission_refuses_with_its_reasons(core, packs, qt_app):
    import scene_targets

    scene, ambient = scene_targets.targets()
    no_depth = ModeTarget("scene", scene.colour)
    planes = ModePass("planes", packs["planes"], "replace", target="scene", depth_test="always", depth_write=True)
    # Admitted as declared (the control of every refusal below).
    core.mode_program_layout((planes,), (scene,))
    _refused(core, (ModePass("planes", packs["planes"], "replace", target="nowhere"),), (scene,), "no declared target")
    _refused(core, (planes,), (no_depth,), "depth")                             # a depth state without a depth
    _refused(core, (ModePass("planes", packs["planes"], "replace", target="scene"),), (no_depth,), "gl_FragDepth")
    _refused(core, (ModePass("planes", packs["planes"], "replace"),), (scene,), "one vec4 at location 0")
    _refused(core, (ModePass("planes", packs["planes"], "replace", target="scene", outputs=(PassOutput(),),
                             depth_test="always", depth_write=True),), (scene,), "attachments")
    _refused(core, (CapturePass("background", "scene"), planes), (scene,), "before any pass drew")
    show = scene_targets.passes(packs)[-1]
    ambient_pass = next(p for p in scene_targets.passes(packs) if getattr(p, "target", None) == "ambient")
    # The ambient pass draws its target first, so only the missing capture step is wrong (audit 2, M4 refuses an
    # undrawn target's read before it gets that far).
    _refused(core, (planes, ambient_pass, show), (scene, ambient), "before a capture step")
    reads_own = ModePass("planes", packs["planes"], "replace", target="scene", depth_test="always", depth_write=True,
                         samplers=(PassSampler("u_x", "scene.colour"),))
    _refused(core, (reads_own,), (scene,), "the target the pass draws into")     # never its own target's attachment
    _refused(core, (planes, ModePass("show", packs["show"], "replace", samplers=(
        PassSampler("u_scene", "scene.colour", mips="linear"), PassSampler("u_depth", "scene.depth"),
        PassSampler("u_cover", "ambient.coverage"), PassSampler("u_light", "ambient.light")))), (scene, ambient),
             "reads mips of")
    _refused(core, (planes, ModePass("show", packs["show"], "replace", samplers=(
        PassSampler("u_scene", "scene.velocity"), PassSampler("u_depth", "scene.depth"),
        PassSampler("u_cover", "ambient.coverage"), PassSampler("u_light", "ambient.light")))), (scene, ambient),
             "has no attachment")


def test_a_persistent_target_declares_itself_single_sampled_without_mips_or_previous_frame():
    """ABI 60 (8.W): the face's ``persistent`` (the Waveform floor cache's target)."""
    colour = (TargetAttachment("colour", "rgba8"),)
    assert ModeTarget("cache", colour, size=(8, 8), persistent="key").declaration()["persistent"] == "key"
    assert "persistent" not in ModeTarget("cache", colour, size=(8, 8)).declaration()
    for refused in ({"samples": 4}, {"mips": True}, {"previous_frame": True}):
        with pytest.raises(ValueError, match="persistent target"):
            ModeTarget("cache", colour, size=(8, 8), persistent="key", **refused)


@built
@pytest.mark.qt
def test_a_pass_takes_at_most_sixteen_samplers(core, packs, qt_app):
    """ABI 61 (8.W): 16 samplers a pass (the Waveform floor's eight maps and its cache's four; the floor cache's
    pass is the admitted case on both APIs); 17 are refused at the parse, before the pack is read."""
    import scene_targets

    scene, ambient = scene_targets.targets()
    passes = list(scene_targets.passes(packs))
    many = dataclasses.replace(passes[-1], samplers=tuple(PassSampler(f"u_s{i}", "scene.colour") for i in range(17)))
    _refused(core, passes[:-1] + [many], (scene, ambient), "samplers is a list of at most 16")


def _with(entry, **keys):
    """``entry`` with raw keys added to its declaration, its class kept (``program_json`` still finds its packs)."""
    import copy

    base = type(entry)
    cls = type(f"With{base.__name__}", (base,), {"declaration": lambda self: dict(base.declaration(self), **keys)})
    made = copy.copy(entry)
    object.__setattr__(made, "__class__", cls)
    return made


@built
@pytest.mark.qt
def test_a_persistent_target_is_one_run_of_draw_passes_without_when(core, packs, qt_app):
    """ABI 60 (8.W): admitted with its key and its passes consecutive; refused with a ``when`` on its pass, with its
    passes split by a capture, multisampled, and with a key that is not an identifier (the core's own checks, past the
    face's). The key's field is checked against the record at the accept (the harness's round)."""
    import scene_targets

    scene, ambient = scene_targets.targets()
    passes = list(scene_targets.passes(packs))
    at = next(i for i, p in enumerate(passes) if getattr(p, "name", "") == "ambient")
    kept = ModeTarget("ambient", ambient.colour, size=ambient.size, persistent="ambient_key")
    layout = core.mode_program_layout(passes, (scene, kept))
    assert layout["targets"][1]["persistent"] == "ambient_key" and layout["targets"][0]["persistent"] is None
    timed = list(passes)
    timed[at] = _with(passes[at], when="w")
    _refused(core, timed, (scene, kept), "persistent target 'ambient'")         # a "when" on its pass
    _refused(core, passes, (_with(scene, persistent="scene_key"), ambient),      # planes, nearer | capture | after
             "persistent target 'scene'")
    _refused(core, passes, (scene, _with(ModeTarget("ambient", ambient.colour, size=ambient.size, samples=4),
                                         persistent="k")), "a persistent target is single-sampled")
    _refused(core, passes, (scene, _with(ambient, persistent="Not-a-field")), "persistent names a record u32 field")


@built
@pytest.mark.qt
def test_a_target_read_before_any_pass_drew_it_is_declared_and_single_sampled(core, packs, qt_app):
    """Audit 2, M4: a pass sampling a target before any pass of the frame drew it reads the frame before (at more than
    one sample, resolves nothing wrote). Refused unless the target declares ``previous_frame``; the declaration is
    refused on a multisampled target and on one no pass draws."""
    import scene_targets

    passes, targets, _values = scene_targets.previous_frame_program(packs)
    layout = core.mode_program_layout(passes, targets)                             # declared, one sample: admitted
    assert layout["targets"][0]["previous_frame"] is True
    _refused(core, *scene_targets.previous_frame_program(packs, declared=False)[:2], "before any pass of the frame drew")
    _refused(core, *scene_targets.previous_frame_program(packs, samples=4)[:2], "only single-sampled")
    # A target declared and read but never drawn is refused alike: undeclared, then declared.
    scene, probe = targets
    undrawn = ModeTarget("scene", scene.colour, depth=True)
    _refused(core, passes[:1], (undrawn, probe), "before any pass of the frame drew")
    _refused(core, passes[:1], (scene, probe), "no pass draws into it")
    # The control: the harness program reads its targets after their passes and declares nothing.
    core.mode_program_layout(scene_targets.passes(packs), scene_targets.targets(samples=4))
    assert ModeTarget("scene", scene.colour).declaration().get("previous_frame") is None


@built
@pytest.mark.qt
def test_a_new_program_clears_the_sizes_set_before_it(core, packs, qt_app):
    """Audit 2, M3: an explicit size set through ``target_size`` holds until the next program, whose declarations size
    its targets (before the fix the old size went on being drawn: the audit's probe drew 400 x 220 for a program
    declaring 500 x 280)."""
    import scene_targets
    from PySide6.QtQuick import QQuickItem

    parent = QQuickItem()
    mode = core.mode(parent)
    try:
        mode.still()
        settings = scene_targets.settings(ambient_size=(300, 170))
        mode.program(scene_targets.passes(packs), settings, targets=scene_targets.targets(ambient_size=(300, 170)))
        assert mode.state()["target_sizes"] == {}
        mode.target_size("ambient", (400, 220))
        assert mode.state()["target_sizes"] == {"ambient": [400, 220]}       # the control: the size is held
        mode.program(scene_targets.passes(packs), settings, targets=scene_targets.targets(ambient_size=(500, 280)))
        assert mode.state()["target_sizes"] == {}
        declared = {t["name"]: t["size"] for t in mode.state()["program"]["targets"]}
        assert declared["ambient"] == [500, 280]
        # A refused program keeps the program and the sizes set for it.
        mode.target_size("ambient", (410, 230))
        with pytest.raises(ValueError):
            mode.program(scene_targets.passes(packs), {"u_no_such_member": 1.0},
                         targets=scene_targets.targets(ambient_size=(520, 290)))
        assert mode.state()["target_sizes"] == {"ambient": [410, 230]}
    finally:
        mode.composite.destroy()


@built
@pytest.mark.qt
def test_the_nearest_resolve_is_admitted_where_it_applies(core, packs, qt_app):
    """D14 point 10: the lin program (a nearest R32F attachment and a sampled depth) is admitted with both read; a
    nearest attachment in first place (the capture's averaged colour) is refused with its reason."""
    import scene_targets

    passes, targets, _values = scene_targets.lin_program(packs, samples=4, mask_band=0.08)
    (lin,) = core.mode_program_layout(passes, targets)["targets"]
    assert lin["depth_read"] and lin["depth_sampled"]
    assert lin["colour"][1]["read"] and lin["colour"][1]["resolve"] == "nearest"
    assert not lin["colour"][0]["read"] and lin["colour"][0]["resolve"] == "average"
    first = ModeTarget("lin", (TargetAttachment("lin", "r32f", resolve="nearest"), TargetAttachment("colour")),
                       depth=True, samples=4)
    _refused(core, passes[:1], (first,), "past the first")
