"""Extruded Bubble's whole-scene upscale, P1 (Docs/Guides/Upscalers_DLSS_FSR.md, Steps 3): the scaled scene's one size
rule, the switch carried only while on, the on-variant program and geometry, the hidden quality feature, and the core's
own parse of the on-variant program (ABI 69's ``scale``)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import MODULE_DIR  # noqa: E402


def test_the_scaled_scene_rounds_each_side_half_up():
    from rendering.native.scene_targets import scaled_scene_pixels

    assert scaled_scene_pixels(3840, 2112, (2, 3)) == (2560, 1408)       # DLSS Quality's input of a 4K expanded card
    assert scaled_scene_pixels(1001, 501, (2, 3)) == (667, 334)
    assert scaled_scene_pixels(1, 1, (1, 8)) == (1, 1)


def test_a_target_scale_is_declared_only_when_given():
    from rendering.native.mode import ModeTarget, TargetAttachment

    colour = (TargetAttachment("colour", "rgba16f"),)
    assert "scale" not in ModeTarget("a", colour).declaration()
    assert ModeTarget("a", colour, scale=(2, 3)).declaration()["scale"] == [2, 3]
    for bad in ({"scale": (3, 3)}, {"scale": (2, 9)}, {"scale": (2, 3), "size": (8, 8)},
                {"scale": (2, 3), "allocation": "exact"}):
        with pytest.raises(ValueError):
            ModeTarget("a", colour, **bad)


def _built(variant):
    from rendering.native.extruded_bubble_program import program

    built = program(variant)
    return {getattr(p, "name", ""): p for p in built["passes"]}, {t.name: t for t in built["targets"]}


def test_off_the_program_has_no_scale_and_no_lift():
    passes, targets = _built((4, True, False))
    assert "scene_lift" not in passes and "upscaled" not in targets
    assert all(getattr(t, "scale", None) is None for t in targets.values())
    assert passes["scene_show"].declaration()["scene"] == "scene.colour"


def test_on_the_scene_is_scaled_single_sampled_and_upscaled_by_dlss():
    passes, targets = _built((4, True, False, "upscale"))
    assert targets["scene"].scale == (2, 3) and int(targets["scene"].samples) == 1
    assert targets["motion"].scale == (2, 3)
    assert targets["upscaled"].scale is None and targets["upscaled"].size is None and targets["upscaled"].depth
    lift = passes["scene_lift"]           # the glow's emission and the card's depth: DLSS writes the colour
    assert lift.target == "upscaled" and [o.write for o in lift.outputs] == [False, True]
    assert (lift.depth_test, lift.depth_write) == ("always", True)
    assert {s.name: s.texture for s in lift.samplers}["uDepth"] == "scene.depth"
    dlss = passes["scene_dlss"].declaration()
    assert (dlss["upscale"], dlss["colour"], dlss["depth"], dlss["motion"], dlss["out"]) == (
        "dlss", "scene.colour", "scene.depth", "motion.colour", "upscaled.colour")
    assert "bias" not in dlss                 # DLSS's current models ignore it (the SDK guide 3.15)
    order = list(passes)
    assert (order.index("backdrop") < order.index("scene_motion") < order.index("scene_lift")
            < order.index("scene_dlss") < order.index("scene_bloom"))
    # The bloom's glow is the card's, less what the glass covers of it.
    assert {s.texture for name in ("glow_behind", "glow_shown") for s in passes[name].samplers} == {"upscaled.emission"}
    assert passes["scene_bloom"].declaration()["bloom"] == f"{passes['glow_shown'].target}.colour"
    assert passes["scene_show"].declaration()["scene"] == "upscaled.colour"


def test_what_moves_on_its_own_draws_on_the_card_after_dlss():
    """P2.3: the specks, the refraction's copy, the glass and the near layer draw on the card at its size after DLSS,
    as they draw on the scene without it; DLSS antialiases the kelp, so its edge pass is not drawn."""
    passes, targets = _built((4, True, False, "upscale"))
    order = list(passes)
    dlss = order.index("scene_dlss")
    for name in ("specks", "background", "shells", "clusters", "beads", "trails", "kelp_near", "glass_resolve",
                 "near", "near_defocus"):
        assert order.index(name) > dlss, name
    assert passes["specks"].target == "upscaled"
    assert passes["background"].target == "upscaled"
    assert targets["glass"].declaration()["transparency"]["of"] == "upscaled"
    assert targets["near"].scale is None
    assert passes["near_defocus"].onto == "upscaled"
    assert "kelp_edges" not in passes
    native, native_targets = _built((4, True, False))           # off: the scene itself, as today
    assert native["specks"].target == "scene" and "kelp_edges" in native
    assert native_targets["glass"].declaration()["transparency"]["of"] == "scene"


def test_the_jitter_moves_raster_and_rays_together():
    """Every scene program's projection (column 2: ndc = P0 x / -z - P8, so minus) and lens shift (a ray's ndc is the
    pixel's less it, so plus), none of the probe's."""
    from rendering.native.extruded_bubble_upscale import jitter_members

    entries = jitter_members()
    assert entries and all(not name.startswith("probe_") for name, *_ in entries)
    for name, x, y, sign in entries:
        assert (x, y, sign) == ((8, 9, -1) if name.endswith("_u_projection") else (0, 1, 1)), name
    assert {"habitat_u_projection", "backdrop_u_lens_shift", "specks_u_projection"} <= {n for n, *_ in entries}


def test_the_jitter_names_what_the_texts_read_and_makes_no_text_for_it(monkeypatch):
    """Every projection and lens shift any native text reads, the probe's and last frame's aside. The names come from the
    blocks: making the texts takes over a second, and the route asks on the GUI thread at the mode's first picture."""
    import re

    from rendering.native import extruded_bubble_shaders as shaders
    from rendering.native.extruded_bubble_upscale import jitter_members

    read = {name for text in shaders.shader_files().values()
            for name in re.findall(r"\b(\w+_u_projection|\w+_u_lens_shift)\b", text)}

    def refused():
        raise AssertionError("the shader texts were made to name the jitter's members")

    monkeypatch.setattr(shaders, "shader_files", refused)
    jitter_members.cache_clear()
    assert {name for name, *_ in jitter_members()} == {n for n in read if not n.startswith(("probe_", "prev_"))}


@pytest.mark.parametrize("method", [(), ("fsr",)])
def test_last_frames_camera_is_never_jittered(method):
    """The motion pass draws into a scaled target, so the step's jitter reaches every member it names there: last frame's
    projection among them put the frame's jitter into every motion vector, and no history settled (22 Dec)."""
    passes, _ = _built((4, True, False, "upscale", *method))
    step = next(p for name, p in passes.items() if name in ("scene_dlss", "scene_fsr"))
    assert step.jitter and [name for name, *_ in step.jitter if name.startswith("prev_")] == []


@pytest.mark.parametrize("ground, flags", [("kelp", ()), ("shelf", ("shelf:map",)), ("shelf", ("shelf:none",))])
def test_the_kelp_tells_the_upscaler_its_own_motion(ground, flags):
    """The camera's motion first, then each kelp draw's own over it, as many leaves and stalks as the scene draws, before
    the step that reads it; without a habitat or an upscale there is none."""
    passes, _ = _built((4, True, False, *flags, "upscale"))
    order = list(passes)
    for name in ("leaf", "stem"):
        moved, drawn = passes[f"kelp_move_{name}"], passes[f"kelp_{name}"]
        assert moved.target == "motion" and moved.pack == _pack(f"eb_{ground}_move.frag")
        assert (moved.geometry.vertices, moved.geometry.instances) == (drawn.geometry.vertices, drawn.geometry.instances)
        assert order.index("scene_motion") < order.index(moved.name) < order.index("scene_dlss")
    for variant in ((4, True, False, *flags), (4, False, False, "upscale")):
        assert not [name for name in _built(variant)[0] if name.startswith("kelp_move")]


def _pack(name):
    from rendering.native.extruded_bubble_shaders import pack

    return pack(name)


@pytest.mark.parametrize("ground", ["kelp", "shelf"])
@pytest.mark.parametrize("name", ["stem", "leaf"])
def test_the_motion_runs_the_scenes_own_bend(ground, name):
    """A stalk or leaf bends in the motion pass by the very text that bends it in the scene, once with each frame's
    current: a second copy of the bend could part from the picture."""
    from rendering.gl_programs import extruded_bubble_habitat as kelp
    from rendering.gl_programs.extruded_bubble_motion import moving
    from rendering.gl_programs.extruded_bubble_shelf import shelf_vertices

    drawn = (kelp.HABITAT_SOURCES if ground == "kelp" else shelf_vertices())[f"{name}_vertex"]
    text = moving(drawn)
    body = drawn[drawn.index("void main() {") + len("void main() {"):]
    assert body in text and text.count("kelpMain();") == 2
    assert text.index("kelpNow = prev_habitat_u_kelp_current;") < text.index("kelpNow = uKelpCurrent;")
    assert "uKelpCurrent." not in text                    # every bend reads the current of the run it is in
    with pytest.raises(ValueError):
        moving(drawn.replace("uKelpCurrent.x", "uKelpCurrent"))


def test_the_ice_tells_the_upscaler_its_own_motion():
    """The camera's motion with the floes' drift in it where ice hangs under the surface, then the drifting lumps' over it,
    before the step that reads it; without that ice, or without an upscale, neither."""
    passes, _ = _built((4, True, False, "sheet", "lumps", "upscale"))
    order, moved = list(passes), passes["ice_lumps_move"]
    assert passes["scene_motion"].pack == _pack("eb_motion_floes.frag")
    assert moved.target == "motion" and moved.geometry.instances == passes["ice_lumps"].geometry.instances
    assert order.index("scene_motion") < order.index("ice_lumps_move") < order.index("scene_dlss")
    bare, _ = _built((4, True, False, "upscale"))
    assert "ice_lumps_move" not in bare and bare["scene_motion"].pack == _pack("eb_motion.frag")
    assert "ice_lumps_move" not in _built((4, True, False, "sheet", "lumps"))[0]


def test_a_lump_moves_by_the_scenes_own_text():
    """Where a lump stands and how it is turned are worked out by the very text that draws it, with last frame's values and
    with this one's: a second copy of its way could part from the picture. Each run reads nothing of the other's frame."""
    import re

    from rendering.gl_programs.extruded_bubble_ice_lumps import LUMP_VERTEX
    from rendering.gl_programs.extruded_bubble_motion import lump_texts

    vertex, fragment = lump_texts()
    ran = vertex[vertex.index("void lumpMain() {"):vertex.index("void main() {")]
    drawn = LUMP_VERTEX[LUMP_VERTEX.index("void main() {"):]
    assert re.sub(r"\s+", "", ran.split("{", 1)[1].replace("held_", "")).startswith(re.sub(r"\s+", "", drawn.split("{", 1)[1])[:-1])
    assert not re.search(r"(?<!held_)\b(?:ice_now|ice_drift|specks_u_eye|specks_u_world_to_view)\b", ran)
    assert vertex.count("lumpMain();") == 2
    assert vertex.index("held_ice_drift = prev_ice_drift;") < vertex.index("held_ice_drift = ice_drift;")
    assert "prev_specks_u_projection" in fragment and "u_upscale_jitter" in fragment


def test_the_water_behind_a_lump_bends_by_the_pixels_it_is_drawn_in():
    """The trough bends the scene by so many pixels, and under an upscaler it stands in the scaled one: with the card's pixel
    a bright place of the floe behind a lump showed a second time. What draws on the card keeps the card's."""
    from rendering.native.extruded_bubble_values import settings_values
    from tests.test_extruded_bubble_ice_scene import _parameters

    parameters = {**_parameters(ice=True, ice_chunks=[0.2, 0.5]), "scene3d_detail": "High"}
    whole = {"size": (3840, 2160), "aperture": 1.0, "allocation": (3840, 2160), "shafts": (1920, 1080)}
    scaled = {**whole, "size": (2560, 1440), "allocation": (2560, 1440), "shafts": (1280, 720), "card_size": (3840, 2160),
              "card_allocation": (3840, 2160)}
    native, under = settings_values(parameters, whole), settings_values(parameters, scaled)
    assert not [name for name in native if name.endswith("@ice_troughs")]           # Native: the one pixel there is
    assert under["specks_u_pixel"] == native["specks_u_pixel"]
    assert under["specks_u_pixel@ice_troughs"] == pytest.approx(native["specks_u_pixel"] * 1.5)


def test_vrs_and_the_upscale_are_told_apart():
    passes, targets = _built((4, True, False, "upscale"))       # upscale alone: no coarse rate anywhere
    assert all(getattr(p, "shading_rate", None) is None for p in passes.values())
    _passes, targets = _built((4, True, False, True))           # VRS alone: no scale
    assert all(getattr(t, "scale", None) is None for t in targets.values())


def _snapshot(parameters: dict):
    return SimpleNamespace(logical=SimpleNamespace(mode_state=SimpleNamespace(parameters=parameters)))


def test_the_switch_is_carried_only_while_not_native():
    from rendering.native.extruded_bubble_upscale import upscale_method, upscale_on

    assert upscale_on({"scene3d_render_method": "DLSS"}) and not upscale_on({})
    assert not upscale_on({"scene3d_render_method": "Native"}) and not upscale_on(None)
    assert upscale_method({"scene3d_render_method": "DLSS"}) == "dlss"     # ABI 79: the step's method each draws with
    assert upscale_method({"scene3d_render_method": "FSR"}) == "fsr" and upscale_method({}) is None


def test_the_scaled_geometry_keeps_the_cards_aspect(monkeypatch):
    from rendering.native import extruded_bubble_values as values

    monkeypatch.setattr("rendering.quick.visualizer.native_route.waveform_card_size", lambda _p: (3840, 2112))
    monkeypatch.setattr("widgets.spotify_visualizer.presentation_geometry.framed_aperture_scale", lambda _p: 1.0)
    presentation = SimpleNamespace(content_rotation_quarters=0)
    plain = values.card_geometry(presentation)
    scaled = values.card_geometry(presentation, scaled=True)
    assert set(plain) == {"size", "aperture", "allocation", "shafts"}
    assert scaled["size"] == (2560, 1408) and scaled["card_size"] == (3840, 2112)
    assert scaled["allocation"] == (2560, 1408) and scaled["shafts"] == (1280, 704)


def test_render_method_is_the_modes_row_native_by_default_and_dlss_only_where_the_run_has_it(monkeypatch):
    from core.settings import graphics_abilities
    from core.settings.graphics_abilities import DLSS, MESH_SHADERS, VULKAN
    from core.settings.scene3d_quality_features import QUALITY_FEATURES, resolve_method_feature
    from ui.tabs.scene3d_tab import scene3d_feature_entries

    method = QUALITY_FEATURES["render_method"]
    assert method.shown and method.kind == "method" and method.choices == ("Native", "DLSS", "FSR")  # Quality only
    assert any(feature == "render_method" for _key, mode, _name, feature, _recipe in scene3d_feature_entries()
               if mode == "extruded_bubble")
    monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((VULKAN, MESH_SHADERS, DLSS)))
    assert resolve_method_feature({}, "extruded_bubble", "render_method") == "Native"          # stored explicitly
    assert resolve_method_feature({"extruded_bubble_render_method": "DLSS"}, "extruded_bubble", "render_method") == "DLSS"
    assert resolve_method_feature({"extruded_bubble_render_method": "Auto"}, "extruded_bubble", "render_method") == "Native"
    assert resolve_method_feature({"spectrum_render_method": "DLSS"}, "spectrum", "render_method") == "Native"  # unadmitted
    # Control: a run without DLSS draws the stored DLSS as Native.
    monkeypatch.setattr(graphics_abilities, "_run_abilities", lambda: frozenset((VULKAN, MESH_SHADERS)))
    assert resolve_method_feature({"extruded_bubble_render_method": "DLSS"}, "extruded_bubble", "render_method") == "Native"


def test_the_applier_carries_the_render_method():
    from widgets.spotify_visualizer import config_applier

    host = SimpleNamespace()
    config_applier.apply_presentation_vis_mode_kwargs(host, {"scene3d_render_method": "DLSS"})
    assert host._scene3d_render_method == "DLSS"
    config_applier.apply_presentation_vis_mode_kwargs(host, {"scene3d_render_method": "Native"})
    assert host._scene3d_render_method == "Native"


def test_the_core_parses_the_on_variant_with_its_scale():
    from rendering import native
    from rendering.native.extruded_bubble_program import program
    from rendering.native.mode import program_json

    core = native.load(MODULE_DIR)
    built = program((4, True, False, "upscale"))
    declared, packs = program_json(built["passes"], built["targets"], built["streams"], built["buffers"],
                                   built["images"], unread=built["unread"])
    layout = json.loads(core.module.mode_program_layout(declared, packs))
    scales = {t["name"]: t.get("scale") for t in layout["targets"]}
    assert scales["scene"] == [2, 3] and scales["near"] is None and scales["upscaled"] is None   # P2.3: near on the card


def test_the_lifts_sizes_are_the_cores_never_a_setting():
    """The lift's frame is the core's ``u_scene_item`` and the scaled scene's pixels follow the core's rule: a setting
    computed for another card (a take redrawn at 4K kept the delivered card's) lifted a corner of the card (19 Dec)."""
    import math
    import re

    from rendering.native.extruded_bubble_upscale import SCALE, content_rule, shader_files
    from rendering.native.scene_targets import scaled_scene_pixels

    fragment = shader_files()["eb_lift.frag"]
    block = fragment[fragment.index("uniform EbLift {"):fragment.index("} blk_EbLift;")]
    assert set(re.findall(r"\b(u_\w+);", block)) == {"u_scene_item", "u_target_px", "u_upscale_jitter"}  # the core's
    assert content_rule() in fragment and "frame = floor(blk_EbLift.u_scene_item.zw)" in fragment
    assert "clamp(p / frame * content, vec2(0.5), content - 0.5)" in fragment     # never into the bucket's slack
    twice_n, d, twice_d = (float(v) for v in re.findall(r"frame \* ([\d.]+) \+ ([\d.]+)\) / ([\d.]+)", content_rule())[0])
    for width in (1, 2, 3, 627, 1001, 2560, 3840, 7680):
        glsl = max(math.floor((width * twice_n + d) / twice_d), 1)
        assert glsl == scaled_scene_pixels(width, width, SCALE)[0]


def test_the_motion_pass_reads_the_shells_pose_and_the_cores_jitter():
    """P2.2: the motion pass samples the scaled scene's depth and reads the shells' pose by its record names and their
    projection by its setting's name, each with its prev_ copy, and the frame's jitter from the core (never a setting:
    every earlier take's settings would lack it)."""
    from rendering.native.extruded_bubble_upscale import shader_files
    from rendering.native.extruded_bubble_values import state_fields

    passes, _ = _built((4, True, False, "upscale"))
    motion = passes["scene_motion"]
    assert motion.target == "motion" and [s.texture for s in motion.samplers] == ["scene.depth"]
    text = shader_files()["eb_motion.frag"]
    for name in ("shells_u_projection", "shells_u_world_to_view", "shells_u_eye"):
        assert name in text and f"prev_{name}" in text
    assert "u_upscale_jitter" in text
    recorded = {field for field, _program, _member in state_fields()}
    assert {"shells_u_world_to_view", "shells_u_eye"} <= recorded and "shells_u_projection" not in recorded


def test_what_draws_on_the_card_reads_the_cards_pixels_and_the_scene_its_own():
    """P2.3: with the scene scaled, the glass, the trails and the specks (on the card after DLSS) are given exactly the
    unscaled card's pixel values, while the opaque scene (the backdrop) keeps the scaled scene's; without the upscale
    nothing moves."""
    from rendering.native.extruded_bubble_shaders import member_name
    from rendering.native.extruded_bubble_values import card_geometry, settings_values
    from tests.test_native_eb_program_record import _snapshot

    snapshot = _snapshot(extent=(1280.0, 720.0))
    parameters = snapshot.logical.mode_state.parameters
    plain = settings_values(parameters, card_geometry(snapshot.presentation))
    scaled = settings_values(parameters, card_geometry(snapshot.presentation, scaled=True))
    on_card = [member_name(p, m) for p, m in (("shells", "uFrameSize"), ("shells", "uPixel"), ("shells", "uTargetSize"),
                                               ("shells", "uNearCoc"), ("shells", "uSunScreen"), ("trails", "uTargetSize"),
                                               ("specks", "uPixel"))]
    for name in on_card:
        if name in plain:
            assert scaled[name] == plain[name], name
    assert any(name in plain for name in on_card)
    backdrop = member_name("backdrop", "uFrameSize")
    assert scaled[backdrop][0] < plain[backdrop][0] and scaled[backdrop][1] < plain[backdrop][1]
    # What the backdrop lays out in pixels (the embers) it lays out in the card's, so every method shows the same ones.
    height = member_name("backdrop", "uCardHeight")
    assert scaled[height] == plain[height] == plain[backdrop][1]
    assert scaled["u_defocus_radius"] == plain["u_defocus_radius"] if "u_defocus_radius" in plain else True


def _skip_where_the_driver_has_no_dlss(core) -> None:
    """The core's own answer: an NVIDIA card on a driver without what NGX asks for (WSL2's) has no DLSS to draw with."""
    import time

    from PySide6.QtCore import QCoreApplication

    from rendering.quick.visualizer.native_capture import product_capture_extent, reserve_hidden_host

    card = int(reserve_hidden_host(*product_capture_extent()).state()["device"]["physical_device"])
    deadline = time.monotonic() + 30.0
    while (answer := core.upscale_availability(card)["dlss"]).get("pending"):
        assert time.monotonic() < deadline, "the core never said whether the card has DLSS"
        QCoreApplication.processEvents()             # the probe starts from the event loop
        time.sleep(0.01)
    if "driver lacks" in answer["why"]:
        pytest.skip(answer["why"])


def test_each_upscaler_draws_the_whole_scene_at_a_size_off_the_bucket(native_core):
    """Real frames at 1000 x 600 (two thirds: 667 x 400, no multiple of 64): what the upscaler reads is allocated at
    that size, the step refuses nothing, and the card shows the native frame's scene. On 22 Dec the step refused every
    such frame, and the card showed its bubbles over black."""
    import json

    import numpy as np

    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from rendering.native.extruded_bubble_upscale import SCALE
    from rendering.native.scene_targets import scaled_scene_pixels
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from ui.studio.adapter import fill_extent
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from ui.studio.registry import create_adapter
    from widgets.spotify_visualizer.presentation_geometry import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    _skip_where_the_driver_has_no_dlss(native_core)
    mode, size = "extruded_bubble", (1000, 600)
    values = dict(resolve_visualizer_activation_payload({"mode": mode}, mode=mode).resolved_config)
    extent = fill_extent(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE, size[0] / size[1])
    presentation = studio_presentation(mode, tuple(map(float, size)), extent, (), dpr=1.0)
    evaluator = create_adapter(mode).create_evaluator()
    evaluator.select(evaluator.fixtures()[0].id)
    module = native_core.module
    capture, shown = NativeFrameCapture(), {}
    module.stage_control("upscale_wait_ready", True)
    try:
        for start, method in enumerate(("Native", "DLSS", "FSR")):
            for step in range(4):                                  # an upscaler's first frames gather its history
                frame = evaluator.evaluate(2.0 + step / 90.0, {**values, "scene3d_render_method": method})
                rows = capture.capture(studio_snapshot(frame, presentation, start * 10 + step + 1), CaptureIdentity(mode),
                                       size, dpr=1.0)
            shown[method] = np.asarray(rows[..., :3], np.float32).copy()
            state = capture.route._content.item.state()
            assert not state.get("last_reason"), (method, state["last_reason"])
            targets = {t["name"]: t for t in state["scene_targets"]["targets"]}
            assert ("motion" in targets) is (method != "Native")
            if method != "Native":
                assert tuple(targets["scene"]["allocation"]) == scaled_scene_pixels(*size, SCALE), method
        assert json.loads(module.upscale_state())["evaluated"] > 0
    finally:
        module.stage_control("upscale_wait_ready", False)
        capture.close()
        evaluator.release()
    level = shown["Native"].mean()
    assert level > 2.0
    for method in ("DLSS", "FSR"):
        assert abs(shown[method].mean() - level) < 0.1 * level, method
        assert np.abs(shown[method] - shown["Native"]).mean() < 0.25 * level, method


@pytest.fixture
def resized_card(native_core):
    """``(player, level)`` for a method: Extruded Bubble on the hidden host, its method drawing a card of ``CARD``; a
    picture's mean brightness."""
    import numpy as np

    from tools.visualizer_replay.upscale_resize_cost import Player

    players = []

    def make(method):
        if method == "DLSS":
            _skip_where_the_driver_has_no_dlss(native_core)
        player = Player(method, native_core)
        players.append(player)
        player.make_ready(CARD)

        def level(**more):
            shown = []
            player.frame(more.pop("size"), shown, **more)
            rows = np.frombuffer(shown[0].rgba, np.uint8).reshape(shown[0].height, shown[0].width, 4)
            return float(rows[..., :3].mean())

        return player, level

    yield make
    native_core.module.stage_control("upscale_refuse_feature", False)
    for player in players:
        player.close()


CARD = (900, 540)


def _drag(start, steps):
    return [(start[0] + 10 * n, start[1] + 6 * n) for n in range(1, steps + 1)]


def _hold(player, size, frames, draw=None):
    """Frames of one size until the method has drawn ``frames`` of them; what ``draw`` gave for each."""
    import time

    drawn, before, deadline = [], player.counts()["evaluated"], time.monotonic() + 20.0
    while player.counts()["evaluated"] < before + frames:
        drawn.append((draw or player.frame)(size=size))
        assert time.monotonic() < deadline, f"the method never came back: {player.counts()} {player.reason()}"
    return drawn


@pytest.mark.parametrize("method", ["DLSS", "FSR"])
def test_a_resized_card_shows_its_scene_and_gets_one_feature_when_it_stops(resized_card, method):
    """Every step of a resize made a feature on the render thread, 32 ms each. Now the scene is lifted until the size
    holds, and the method takes over without the card growing brighter, darker or black in any frame."""
    player, level = resized_card(method)
    before = player.counts()
    sizes = _drag(CARD, 6)
    for size in sizes:
        player.frame(size)
    during = player.counts()
    assert (during["made"], during["evaluated"]) == (before["made"], before["evaluated"])
    assert during["lifted"] >= before["lifted"] + len(sizes)
    _hold(player, sizes[-1], 3)
    assert player.counts()["made"] == before["made"] + 1
    levels = [level(size=sizes[-1])]                               # and once more, every frame looked at
    levels += [level(size=size) for size in _drag(sizes[-1], 4)]
    levels += _hold(player, _drag(sizes[-1], 4)[-1], 20, draw=level)
    assert levels[0] > 2.0
    steps = [abs(b - a) / levels[0] for a, b in zip(levels, levels[1:])]
    assert max(steps) < 0.03, [round(v, 2) for v in levels]


def test_after_a_resize_the_method_reads_the_targets_that_stand(resized_card, native_core):
    """A resize makes the targets again inside the same texture objects, and no view is asked for while the frames are
    lifted, so an image could come back under the number a view was kept for: the method read and wrote one that was
    gone. DLSS alone holds views. How often a number did come back is in ``view_same_image`` (the driver's matter)."""
    player, _level = resized_card("DLSS")
    larger = _drag(CARD, 1)[0]
    for _ in range(12):
        player.frame(larger)
        player.frame(CARD)
    lifted = player.counts()
    player.frame(larger)
    _hold(player, larger, 3)
    state = json.loads(native_core.module.upscale_state())
    stand = player.capture.route._content.item.state()["scene_targets"]["object_generation"]
    assert player.counts()["evaluated"] > lifted["evaluated"]
    assert state["view_generations"] == [stand] * 4, state["view_same_image"]


def test_dlss_draws_with_the_model_it_is_asked_for_or_with_its_own(resized_card, native_core, monkeypatch):
    """The library names the model it made a feature with. Another choice makes another feature at once, with no frame enlarged
    plainly beyond those while it is made; a model the library has no more (A left it) draws with its own choice."""
    from core.settings import scene3d_quality_features as features

    player, level = resized_card("DLSS")

    def state():
        return json.loads(native_core.module.upscale_state())

    def chosen(model):
        before, refused = player.counts(), state().get("refused")
        player.values["scene3d_dlss_model"] = model
        _hold(player, CARD, 6)
        after = player.counts()
        assert after["made"] == before["made"] + 1 and state().get("refused") == refused, model
        return state()["dlss_model"], level(size=CARD)

    light = features.DLSS_MODEL_LETTERS["Light"]
    assert state()["dlss_model"] == {"asked": light, "runs": light}           # nobody chose: the default
    bright = level(size=CARD)
    own, shown = chosen("Transformer")
    assert own["asked"] == "" and own["runs"] not in ("", light) and abs(shown - bright) < 0.1 * bright
    monkeypatch.setitem(features.DLSS_MODEL_LETTERS, "Light", "a")
    gone, shown = chosen("Light")
    assert gone == {"asked": "a", "runs": own["runs"]} and abs(shown - bright) < 0.1 * bright


@pytest.mark.parametrize("method", ["DLSS", "FSR"])
def test_a_card_that_rests_after_a_resize_ends_sharp_and_then_rests(resized_card, method):
    """Paused, nothing brings another frame: the card's last size step stayed lifted. It records by itself until the
    method's picture is whole, and no longer."""
    player, _level = resized_card(method)
    before = player.counts()
    player.frame(_drag(CARD, 1)[0], rest=2.0)
    after = player.counts()
    assert after["made"] == before["made"] + 1
    assert 18 <= after["evaluated"] - before["evaluated"] < 60       # a whole round of the jitter; not every frame of 2 s


@pytest.mark.parametrize("method", ["DLSS", "FSR"])
def test_a_size_the_method_refuses_is_asked_for_once_and_shows_its_scene(resized_card, native_core, method):
    """Without a feature the step asked for one in every frame, and nobody was told."""
    player, level = resized_card(method)
    shown = level(size=CARD)
    before = player.counts()
    native_core.module.stage_control("upscale_refuse_feature", True)
    refused, other = _drag(CARD, 2)
    assert abs(level(size=refused, rest=0.6) - shown) < 0.1 * shown
    for _ in range(20):
        player.frame(refused)
    after = player.counts()
    assert after["refusals"] == before["refusals"] + 1 and after["evaluated"] == before["evaluated"]
    said = json.loads(native_core.module.upscale_state())["refused"][-1]
    assert said["method"] == method.lower() and said["card"] == list(refused) and said["why"]
    native_core.module.stage_control("upscale_refuse_feature", False)
    _hold(player, other, 3)                                        # another size is another question
    assert player.counts()["made"] == before["made"] + 1
