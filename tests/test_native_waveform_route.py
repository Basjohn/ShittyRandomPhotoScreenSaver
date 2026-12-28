"""Waveform's route pieces (N5.4, unregistered): one program per backdrop holding every stage, each stage gated by its
counts; the route sends the floor's meshes and maps once per floor (again on a lost texture), and each size to its
kind (a storage image's or a target's). Test-owned frames only (``tests.test_waveform_pulse_rim``'s); no preset."""
from __future__ import annotations

import contextlib

from dataclasses import replace
from types import SimpleNamespace

import pytest

from tests.test_waveform_pulse_rim import _settled, _state


@pytest.fixture(autouse=True)
def _no_kept_floor_maps(monkeypatch):
    """The prepared floor maps are kept while a consumer exists (plan 13.2t): each test starts without either."""
    import gc

    from rendering.quick.scene3d import waveform_prefetch

    gc.collect()                      # an earlier test's dropped item releases its hold now, not inside this test
    monkeypatch.setattr(waveform_prefetch, "_CONSUMERS", 0, raising=False)
    monkeypatch.setattr(waveform_prefetch, "_PREPARED", None, raising=False)
    monkeypatch.setattr(waveform_prefetch, "_RESERVED", None)
    yield
    gc.collect()                      # and this test's own, while its counts are still in place


def _snapshot(**overrides):
    values, configuration, _model, snapshot = _settled(floor_give=.6, strands_enabled=True)
    state = replace(_state(values, configuration, snapshot), framed_view=(1.5, 1.0, 1.0))
    if overrides:
        state = replace(state, scene=replace(state.scene, **overrides))
    return SimpleNamespace(logical=SimpleNamespace(mode_state=state, mode_id="waveform_ribbon"), presentation=None)


def test_what_a_picture_asks_of_the_interfaces_thread_stays_small():
    """27 Dec: Rain Slick drew 49 pictures a second. Its card, its sizes and its record took the interface's thread 8
    ms, 5 of them over the same few stones, so the next frame was due before Qt could ask for this one. Counted in
    calls, the same on every computer: 9,800 for this frame then, 4,900 now, its camera moving in both."""
    import sys

    from core.visualizer_engine import waveform_native_schema as schema
    from rendering.quick.visualizer.native_route import waveform_settings_values, waveform_sizes

    state = _snapshot().logical.mode_state
    state = replace(state, scene=replace(state.scene, floor=replace(state.scene.floor, stones=1.0)))
    asked, size, pictures = [0], (3840, 2160), 5

    def counting(_frame, event, _argument):
        asked[0] += event in ("call", "c_call")

    def picture(zoom):
        shown = SimpleNamespace(logical=SimpleNamespace(mode_state=replace(state, zoom=zoom), mode_id="waveform_ribbon"))
        waveform_settings_values(shown, size)
        waveform_sizes(shown, size)
        return schema.encode(shown.logical)

    first = picture(1.0)
    sys.setprofile(counting)
    try:
        drawn = [picture(1.0 + 0.01 * step) for step in range(1, pictures + 1)]
    finally:
        sys.setprofile(None)
    assert len({first, *drawn}) == pictures + 1                  # each its own camera, so its own record
    assert asked[0] / pictures < 6000


class _Item:
    """A native item recording what the route hands it."""

    def __init__(self) -> None:
        self.calls: list = []
        self.composite = SimpleNamespace()
        self.lost = None

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return record

    def on_textures_lost(self, callback) -> None:
        self.lost = callback


def test_one_program_holds_every_stage_with_nothing_unread():
    from rendering.native.mode import program_json
    from rendering.gl_programs.waveform_shader_files import PASS_FILES
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    variant = waveform_variant(_snapshot())
    # The backdrop, the VRS toggle and a shadow cast or not: any other Setting turning a stage off builds nothing.
    assert len(variant) == 3 and isinstance(variant[1], bool) and variant[2] is False
    program = waveform_program((*variant[:2], True))
    names = {p.name for p in program["passes"]}
    assert {pass_id for _file, _body, pass_id in PASS_FILES} - {"ribbon"} <= names
    assert {"ribbon_body", "ribbon_light", "ribbon_resolve", "waveform_bloom", "waveform_show"} <= names
    assert program["unread"] == []
    declared, _packs = program_json(program["passes"], program["targets"], program["streams"],
                                    images=program["images"])
    assert '"passes"' in declared
    # Negative control: another backdrop is another program (its clear is declared).
    other = waveform_program(((0.5, 0.0, 0.0), variant[1], True))
    assert program_json(other["passes"], other["targets"], other["streams"], images=other["images"])[0] != declared


def test_a_scene_that_casts_no_shadow_has_nothing_of_it():
    """Off costs nothing: no pass, no target and no sampler of the key light's shadow, and the floor's plain shader."""
    from rendering.quick.visualizer.native_route import WAVEFORM_SHADOW, waveform_program, waveform_variant

    variant = waveform_variant(_snapshot())
    plain, casting = waveform_program(variant), waveform_program((*variant[:2], True))
    for program, casts in ((plain, False), (casting, True)):
        passes = {p.name: p for p in program["passes"]}
        assert ("ribbon_shadow" in passes) is casts
        assert (WAVEFORM_SHADOW in {t.name for t in program["targets"]}) is casts
        assert any(s.texture.startswith(f"{WAVEFORM_SHADOW}.") for p in passes.values() for s in getattr(p, "samplers", ())) is casts
        assert program["unread"] == ([] if casts else ["ribbon_shadow_u_shadow"])
    floors = [next(p for p in program["passes"] if p.name == "floor") for program in (plain, casting)]
    assert floors[0].pack != floors[1].pack
    assert len(plain["passes"]) == len(casting["passes"]) - 1 and len(plain["targets"]) == len(casting["targets"]) - 1


def test_turning_the_key_light_on_live_builds_its_program_before_it_is_sized(monkeypatch):
    """Operator's question, 21 Dec ("Could I enable on select presets?"): switched on while a scene was drawing, the
    shadow's map was sized on the program that had none, and the route failed."""
    from core.waveform_ribbon_scene import KeyLight, key_light_direction
    from rendering.quick.visualizer import native_route as route

    key = KeyLight(light=(1.0, 1.0, 1.0), direction=key_light_direction(30.0, 25.0), shadow=0.7)
    plain, casting = _snapshot(), _snapshot(key=key)
    sizes = {route.WAVEFORM_SHADOW: (2048, 1024)}
    monkeypatch.setitem(route.GENERIC_MODE_TARGET_SIZES, "waveform_ribbon",
                        lambda snapshot, _values: sizes if snapshot is casting else {})
    monkeypatch.setitem(route.GENERIC_MODE_RESOURCES, "waveform_ribbon", lambda *_args: None)
    monkeypatch.setattr(route._ModeContent, "_resources_for", lambda *_args: None)
    item = _Item()
    content = route._ModeContent(SimpleNamespace(mode=lambda _host: item), None)
    content._pack = ("waveform_ribbon", b"")
    content._program("waveform_ribbon", {}, plain, route.waveform_variant(plain))
    assert not content.program_changed(plain) and content.program_changed(casting)
    item.calls.clear()
    content.settings({}, casting)                                  # what the route does when either changed
    assert [name for name, _args, _kwargs in item.calls][:2] == ["program", "target_size"]
    declared = {target.name for target in item.calls[0][2]["targets"]}
    assert route.WAVEFORM_SHADOW in declared and item.calls[1][1] == (route.WAVEFORM_SHADOW, (2048, 1024))
    assert not content.program_changed(casting) and content.program_changed(plain)      # and off again


def test_the_floor_prepass_placeholder_reads_the_reflection_with_its_own_mips():
    """Operator, 8 Dec: OpenGL's Fullscreen floor (the pre-pass engaged past 1080 rows) was sharp stacked copies of the
    ribbons: the pre-pass bound the reflection mipped as uReflection and unmipped as its unread uSpecular, and OpenGL
    keeps one sampler state per texture. The floor's own uSpecular is the pre-pass target, unmipped."""
    from rendering.quick.visualizer.native_route import WAVEFORM_PREPASS, WAVEFORM_REFLECTION, waveform_program, \
        waveform_variant

    passes = {p.name: p for p in waveform_program(waveform_variant(_snapshot()))["passes"]}
    state = lambda s: (s.texture, s.filter, s.wrap, s.mips)  # noqa: E731
    prepass = {s.name: s for s in passes["floor_prepass"].samplers}
    assert state(prepass["uSpecular"]) == state(prepass["uReflection"]) \
        == (f"{WAVEFORM_REFLECTION}.colour", "linear", "clamp", "linear")
    floor = {s.name: s for s in passes["floor"].samplers}
    assert state(floor["uSpecular"]) == (f"{WAVEFORM_PREPASS}.colour", "linear", "clamp", "none")
    assert state(floor["uReflection"]) == state(prepass["uReflection"])


def test_a_frame_is_published_only_for_its_drawn_cards_view(monkeypatch):
    """Item 2's design (D5.5): the route publishes a Waveform frame only when its framed view is the drawn card's;
    before the scene's first view and across a resize edge the frame is held."""
    from rendering.quick.visualizer import framed_view
    from rendering.quick.visualizer import native_route as route

    snapshot = _snapshot()                                         # its framed view (1.5, 1.0, 1.0)
    monkeypatch.setattr(framed_view, "resolve_framed_view", lambda _presentation: (1.5, 1.0, 1.0))
    assert route.waveform_frame_ready(snapshot)
    assert route.GENERIC_MODE_FRAME_GATES["waveform_ribbon"] is route.waveform_frame_ready
    # Negative controls: another card's view, no view yet, and a card covering no pixel all hold the frame.
    monkeypatch.setattr(framed_view, "resolve_framed_view", lambda _presentation: (1.6, 1.0, 1.0))
    assert not route.waveform_frame_ready(snapshot)
    monkeypatch.setattr(framed_view, "resolve_framed_view", lambda _presentation: None)
    assert not route.waveform_frame_ready(snapshot)
    monkeypatch.setattr(framed_view, "resolve_framed_view", lambda _presentation: (1.5, 1.0, 1.0))
    state = replace(snapshot.logical.mode_state, framed_view=())
    assert not route.waveform_frame_ready(SimpleNamespace(logical=SimpleNamespace(mode_state=state),
                                                          presentation=None))


def test_a_frame_whose_ribbon_is_not_ready_is_held(monkeypatch):
    """The Python renderer draws nothing while the ribbon's history primes (``state.ready`` false), so the route holds
    those frames: a new model's route shows nothing until its first ready frame (layer L's first run)."""
    from rendering.quick.visualizer import framed_view
    from rendering.quick.visualizer import native_route as route

    snapshot = _snapshot()
    monkeypatch.setattr(framed_view, "resolve_framed_view", lambda _presentation: (1.5, 1.0, 1.0))
    assert snapshot.logical.mode_state.ready and route.waveform_frame_ready(snapshot)
    priming = replace(snapshot.logical.mode_state, ready=False)
    held = SimpleNamespace(logical=SimpleNamespace(mode_state=priming), presentation=snapshot.presentation)
    assert not route.waveform_frame_ready(held)
    # Negative control: the same frame ready again is published.
    ready = SimpleNamespace(logical=SimpleNamespace(mode_state=replace(priming, ready=True)),
                            presentation=snapshot.presentation)
    assert route.waveform_frame_ready(ready)


def test_rule_a_single_samples_the_routes_scene_as_pythons():
    """Rule (a) judges a multisampled scene by its single-sampled form (D8 point 1): inside the owner's
    ``single_sample_scene_targets`` the route's Waveform program declares one sample, as the Python scene target then
    takes; outside it, and after it, the product's four (P's first run compared a 4x route scene with Python's one)."""
    from tools.gl_reference import waveform
    from rendering.quick.visualizer import native_route as route
    from tools.visualizer_replay import owner_render_parity as parity

    def scene_samples():
        program = route.waveform_program(((0.0, 0.0, 0.0), False, False))
        scene = next(t for t in program["targets"] if t.name == route.WAVEFORM_SCENE)
        return scene.samples

    product = waveform.SCENE_SAMPLES
    assert product > 1 and scene_samples() == product
    with parity.single_sample_scene_targets():
        assert scene_samples() == 1
    # Negative control: after the block the product's count is back, so the product never draws single-sampled.
    assert waveform.SCENE_SAMPLES == product and scene_samples() == product


def test_a_variant_program_mode_loads_without_a_fragment_pack(monkeypatch):
    """Waveform builds every pass from its variant's packs: loading it reads no single fragment pack (it has none)."""
    import pytest

    from rendering.quick.visualizer import native_route as route

    content = route._ModeContent.__new__(route._ModeContent)
    content._pack = None
    content.load("waveform_ribbon")
    assert content._pack == ("waveform_ribbon", b"")
    # Negative control: without its program variants, the mode is a single-fragment mode, and it has no such pack.
    content._pack = None
    variants = dict(route.GENERIC_MODE_PROGRAM_VARIANTS)
    del variants["waveform_ribbon"]
    monkeypatch.setattr(route, "GENERIC_MODE_PROGRAM_VARIANTS", variants)
    with pytest.raises(KeyError):
        content.load("waveform_ribbon")


def test_the_scene_is_composited_in_the_core_s_rows():
    """ABI 51: Waveform's scene is drawn top row first like every other program's, so its composite declares no row
    order (tests/test_native_row_order.py refuses one anywhere)."""
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    show = next(p for p in waveform_program(waveform_variant(_snapshot()))["passes"] if p.name == "waveform_show")
    declaration = show.declaration()
    assert "scene_rows" not in declaration
    assert declaration["composite"] == "overlay_glow" and declaration["scene_frame"] == "oriented"


def test_the_beads_glass_is_under_the_ribbons_and_its_glow_over_them():
    """A ribbon behind the glass is hidden and one in front crosses it, so the glass writes depth before them; its glow
    hangs in the air, and its picture of the ribbons is drawn before it."""
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    passes = waveform_program(waveform_variant(_snapshot()))["passes"]
    order = [p.name for p in passes]
    by_name = {p.name: p for p in passes}
    assert order.index("floor") < order.index("beads") < order.index("ribbon_body") < order.index("bead_glow")
    assert order.index("ribbon_behind") < order.index("beads")
    glass, glow, mirror = (by_name[name] for name in ("beads", "bead_glow", "bead_glow_mirror"))
    assert glass.depth_write and glass.depth_test and not glow.depth_test and not glow.depth_write
    assert glass.target == by_name["ribbon_light"].target == glow.target
    assert mirror.target == by_name["bursts_mirror"].target != glow.target
    assert any(sampler.texture.startswith("ribbon_behind.") for sampler in glass.samplers)


def test_the_sky_follows_the_floor_in_its_run_where_the_floor_left_the_clear_depth():
    """The scene's sky draws right after the floor, in the same run, at the far plane under less_equal: early depth
    keeps it off every pixel the floor drew, and its emission (always zero) is not written. Its mirror keeps its own
    depth."""
    from rendering.gl_programs.waveform_shader_files import FILE_DEFINES
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    passes = waveform_program(waveform_variant(_snapshot()))["passes"]
    order = [p.name for p in passes]
    by_name = {p.name: p for p in passes}
    sky, floor = by_name["sky"], by_name["floor"]
    assert order.index("sky") == order.index("floor") + 1 and sky.target == floor.target
    assert floor.depth_write and sky.depth_test == "less_equal" and not sky.depth_write
    assert [output.write for output in sky.outputs] == [True, False]
    assert "SRPSS_SKY_FAR" in FILE_DEFINES["waveform_sky.vert"]
    assert "SRPSS_SKY_FAR" not in FILE_DEFINES.get("waveform_sky_mirror.vert", ())


def test_a_stage_off_draws_nothing_through_its_counts():
    from rendering.quick.visualizer.native_route import waveform_settings_values, waveform_stages

    on = waveform_settings_values(_snapshot(), (320, 200))
    assert waveform_stages(_snapshot(), (320, 200))[0] and on["fog_draws"] == 1.0
    assert all(on[f"medium_groups_{axis}"] > 0 for axis in "xyz") and on["floor_prepass_draws"] == 0.0
    tall = waveform_settings_values(_snapshot(), (420, 1260))
    assert tall["floor_prepass_draws"] == 1.0 and tall["floor_u_spec_mode"] == 2.0
    off = waveform_settings_values(_snapshot(fog=None), (320, 200))
    assert off["fog_draws"] == 0.0
    assert all(off[f"{name}_groups_{axis}"] == 0.0 for name in ("medium", "medium_mirror") for axis in "xyz")
    assert off["integrate_groups_x"] == 0.0 and off["integrate_mirror_groups_y"] == 0.0
    # Every pass's members are filled whichever stages are on (the program declares them all).
    assert set(off) == set(on) == set(tall)


def test_sheets_that_are_all_cloth_are_drawn_once():
    """Cloth paints its light on itself and gives its bloom with it: only a sheet with light left over draws the pass."""
    from rendering.quick.visualizer.native_route import waveform_settings_values

    material = _snapshot().logical.mode_state.scene.material
    drawn = {body: waveform_settings_values(_snapshot(material=replace(material, strand_body=body)), (320, 200))["light_draws"]
             for body in (0.0, 0.7, 1.0, 1.0 - 1e-9)}
    assert drawn[0.0] == drawn[0.7] > 0.0
    assert drawn[1.0] == 0.0
    assert drawn[1.0 - 1e-9] == 0.0                 # the shaders see 32 bits: 1


def test_a_yielding_floor_asks_how_far_its_dents_reach_before_it_searches():
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    variant = waveform_variant(_snapshot())
    for casts in (False, True):
        passes = {p.name: p for p in waveform_program((*variant[:2], casts))["passes"]}
        order = list(passes)
        assert order.index("give_blur") < order.index("give_reach") < order.index("floor_prepass") < order.index("floor")
        assert passes["give_reach"].groups == passes["give_blur"].groups       # nothing of it while the floor is rigid
        for name in ("floor_prepass", "floor"):
            assert ("FloorGiveReach", "give_reach") in passes[name].geometry.storage


def test_the_route_sends_the_floor_once_and_each_size_to_its_kind(monkeypatch):
    import rendering.quick.visualizer.native_route as route

    sent: list = []

    def resources(snapshot):
        floor = snapshot.logical.mode_state.scene.floor
        return (str(floor.albedo),), lambda item: sent.append(item)

    monkeypatch.setattr(route, "GENERIC_MODE_RESOURCES", {"waveform_ribbon": resources})
    content = route._ModeContent.__new__(route._ModeContent)
    content.item = _Item()
    content._resources, content._sizes, content._images = None, {}, frozenset({"fog_volume"})
    snapshot = _snapshot()
    content._resources_for("waveform_ribbon", snapshot)
    content._resources_for("waveform_ribbon", snapshot)
    # The sender writes onto the item (through the route's name recorder, checkpoint audit 13 F3).
    assert [s.item for s in sent] == [content.item]                  # once per floor
    content.item.lost(["albedo"])
    assert [s.item for s in sent] == [content.item, content.item]    # again on a lost texture
    content._send_sizes({"fog_volume": (4, 3, 96), "reflection": (160, 100)})
    kinds = [(name, args[0]) for name, args, _kw in content.item.calls if name in ("image_size", "target_size")]
    assert kinds == [("image_size", "fog_volume"), ("target_size", "reflection")]
    content._send_sizes({"fog_volume": (4, 3, 96), "reflection": (160, 101)})
    kinds = [(name, args[0]) for name, args, _kw in content.item.calls if name in ("image_size", "target_size")]
    assert kinds[2:] == [("target_size", "reflection")]          # only what changed
    # Negative control: another floor is sent again.
    content._resources_for("waveform_ribbon", _snapshot(floor=replace(snapshot.logical.mode_state.scene.floor,
                                                                        albedo="other.png")))
    assert len(sent) == 3


class _HeldPool:
    """An IO pool that holds its work until the test runs it (a queue the send overtakes)."""

    def __init__(self) -> None:
        self.work: list = []

    def submit_io_task(self, func):
        self.work.append(func)


def test_a_prefetched_floor_decode_is_taken_once_and_waited_for_in_flight(monkeypatch, thread_manager):
    """Step 6: Waveform's preparation decodes the floor maps on the app's IO pool (never a raw thread); the send takes that decode once (the
    same arrays), waits for it while it runs (never decoding twice), and decodes itself when nothing was prefetched."""
    import threading

    import numpy as np

    from core.waveform_ribbon_scene import Floor
    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route

    calls: list = []
    release = threading.Event()
    real = plan._decode_floor_images
    waveform_prefetch.acquire()                               # a consumer (an item drawing Waveform) holds the maps

    def slow(floor):
        calls.append(threading.current_thread().name)
        release.wait(10)
        return real(floor)

    monkeypatch.setattr(plan, "_decode_floor_images", slow)
    # An earlier activation's untaken reservation is the hand-off this test exercises: start without one.
    monkeypatch.setattr(waveform_prefetch, "_RESERVED", None)
    assert native_route.prepare_mode("waveform_ribbon", None) is False   # no manager: nothing starts (the program decodes)
    threading.Event().wait(0.2)
    assert not calls and not waveform_prefetch.pending()
    assert native_route.prepare_mode("waveform_ribbon", thread_manager)  # the pool: imports, then the decode (held)
    for _ in range(200):
        if calls:
            break
        threading.Event().wait(0.05)
    assert calls and calls[0] != threading.main_thread().name
    taken: list = []
    taker = threading.Thread(target=lambda: taken.append(plan.floor_images(Floor())))
    taker.start()
    threading.Event().wait(0.2)
    assert taker.is_alive() and not taken                    # waiting for the decode in flight, not decoding again
    release.set()
    taker.join(10)
    assert len(calls) == 1 and taken and not waveform_prefetch.pending()
    assert plan.floor_images(Floor()) is taken[0] and len(calls) == 1      # kept (plan 13.2t): never decoded again
    monkeypatch.setattr(waveform_prefetch, "_PREPARED", None, raising=False)
    inline = plan.floor_images(Floor())                       # nothing reserved or kept now: decoded here
    assert len(calls) == 2 and set(inline) == set(taken[0]) == {"albedo", "roughness", "slope"}
    for name in inline:
        assert np.array_equal(inline[name][0], taken[0][name][0]) and inline[name][1:] == taken[0][name][1:]
    assert native_route.prepare_mode("devcurve", thread_manager) is False     # no preparation: nothing starts
    assert len(calls) == 2 and not waveform_prefetch.pending()


def test_a_prepared_decode_never_runs_after_its_send_or_outlives_its_request(monkeypatch):
    """Audit 8 Dec. M2: a send that overtakes the pool's queue cancels the reservation and decodes itself; the queued
    fill then does nothing (never a second decode, never maps held after the send). M1: a reservation is dropped when
    another mode's activation is requested or the owner releases it (its transition settled), and its fill does nothing."""
    from core.waveform_ribbon_scene import Floor
    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route

    calls: list = []
    monkeypatch.setattr(plan, "_decode_floor_images", lambda floor: calls.append(floor) or {"albedo": None})
    monkeypatch.setattr(waveform_prefetch, "_RESERVED", None)
    pool = _HeldPool()
    assert native_route.prepare_mode("waveform_ribbon", pool) and waveform_prefetch.pending()
    assert native_route.prepare_mode("waveform_ribbon", pool)            # a repeat request reserves nothing more
    assert plan.floor_images(Floor()) == {"albedo": None} and len(calls) == 1   # the send overtook the queue
    assert not waveform_prefetch.pending()
    for work in pool.work:
        work()                                                            # the queued preparations run late
    assert len(calls) == 1 and not waveform_prefetch.pending()           # imports only: the fill was cancelled

    pool.work.clear()
    monkeypatch.setattr(waveform_prefetch, "_PREPARED", None)             # (the send's decode is kept: start afresh)
    assert native_route.prepare_mode("waveform_ribbon", pool) and waveform_prefetch.pending()
    native_route.release_preparations()                                   # the request settled without a send
    assert not waveform_prefetch.pending()
    assert native_route.prepare_mode("waveform_ribbon", pool) is True    # a fresh request after the release reserves
    assert native_route.prepare_mode("devcurve", pool) is False and not waveform_prefetch.pending()   # superseded
    for work in pool.work:
        work()
    assert len(calls) == 1 and not waveform_prefetch.pending()           # neither dropped reservation decoded


def test_the_owner_releases_its_preparation_once_its_transition_settles(monkeypatch):
    """M1's owner side: an owner holding a preparation releases it at its first idle sync (the request committed and
    its program took the maps, or it was abandoned); one holding none releases nothing (never another owner's)."""
    from rendering.quick.visualizer import native_route
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    released: list = []
    monkeypatch.setattr(native_route, "release_preparations", lambda: released.append(True))
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    owner._retired, owner._worker, owner._worker_identity = False, None, None
    owner._sync = SimpleNamespace(sync_latest=lambda: True)
    owner._preparation_held = True
    owner._mode_transition_phase = "idle"
    assert owner._sync_present_transaction() is True
    assert released == [True] and owner._preparation_held is False
    assert owner._sync_present_transaction() is True and released == [True]


def test_the_prepared_floor_maps_equal_the_synchronous_decode_and_are_reused(monkeypatch):
    """Plan 13.2t (a): the pool's prepared maps are byte-identical to the synchronous decode. (b): the send's
    ``floor_images`` takes them with no decode, however often it is called; a send that finds nothing prepared decodes
    once and keeps it."""
    import numpy as np

    from core.waveform_ribbon_scene import Floor
    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch

    reference = plan._decode_floor_images(Floor())
    waveform_prefetch.acquire()
    calls: list = []
    real = plan._decode_floor_images
    monkeypatch.setattr(plan, "_decode_floor_images", lambda floor: calls.append(1) or real(floor))
    reservation = waveform_prefetch.reserve()
    waveform_prefetch.fill(reservation, lambda: plan.prefetched_floor_images(Floor()))
    assert len(calls) == 1
    first = plan.floor_images(Floor())
    second = plan.floor_images(Floor())
    assert len(calls) == 1 and second is first                   # taken, never decoded on the sending thread
    assert set(first) == set(reference)
    for name in reference:
        assert np.array_equal(first[name][0], reference[name][0]) and first[name][1:] == reference[name][1:]
        assert first[name][0].dtype == reference[name][0].dtype
    assert waveform_prefetch.reserve() is None                   # the process holds them: no second preparation

    monkeypatch.setattr(waveform_prefetch, "_PREPARED", None, raising=False)
    cold = plan.floor_images(Floor())                            # nothing prepared: decoded here, once, then kept
    again = plan.floor_images(Floor())
    assert len(calls) == 2 and again is cold


def test_nothing_is_kept_without_a_consumer_or_from_a_dropped_request(monkeypatch):
    """Plan 13.2t: maps decoded for nobody (the Python renderer, a request dropped while its fill ran) are not kept."""
    from core.waveform_ribbon_scene import Floor
    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch

    calls: list = []
    monkeypatch.setattr(plan, "_decode_floor_images", lambda floor: calls.append(1) or {"albedo": None})
    plan.floor_images(Floor())
    plan.floor_images(Floor())
    assert len(calls) == 2 and waveform_prefetch.prepared(plan.floor_maps(Floor())) is None
    reservation = waveform_prefetch.reserve()
    assert reservation.set_running_or_notify_cancel()            # the pool's fill is running...
    waveform_prefetch.take()                                     # ...when its request is dropped
    reservation.set_result(plan.prefetched_floor_images(Floor()))
    assert waveform_prefetch.prepared(plan.floor_maps(Floor())) is None


class _CoreStub:
    def mode(self, _host):
        return _Item()


def _waveform_item():
    from rendering.quick.visualizer import native_route

    return native_route._ModeContent(_CoreStub(), None, {})


def test_the_floor_maps_go_when_the_last_consumer_leaves_and_re_entry_prepares_on_the_pool(monkeypatch):
    """Plan 13.2t, memory: two items draw Waveform and share the maps; the first leaving (its program changed) keeps
    them, the last leaving (a mode switch, a close, a collected item) drops them. The next activation request decodes
    them on the pool and the item's send then decodes nothing on the GUI thread."""
    import gc
    import threading

    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route

    snapshot = _snapshot()
    key = plan.floor_maps(snapshot.logical.mode_state.scene.floor)
    decoded_on: list = []
    real = plan._decode_floor_images
    monkeypatch.setattr(plan, "_decode_floor_images",
                        lambda floor: decoded_on.append(threading.current_thread()) or real(floor))
    main = threading.current_thread()

    first, second = _waveform_item(), _waveform_item()
    assert first._resources_for("waveform_ribbon", snapshot) and second._resources_for("waveform_ribbon", snapshot)
    assert waveform_prefetch.consumers() == 2 and waveform_prefetch.prepared(key) is not None
    assert len(decoded_on) == 1                                  # the second item took the first's maps
    first._release_resources("bubble")                           # a mode switch on one item
    assert waveform_prefetch.consumers() == 1 and waveform_prefetch.prepared(key) is not None
    second.release_hold()                                        # the last consumer leaves
    assert waveform_prefetch.consumers() == 0 and waveform_prefetch.prepared(key) is None

    class Pool:                                                  # the app's IO pool: work on another thread, joined
        def submit_io_task(self, func):
            worker = threading.Thread(target=func)
            worker.start()
            worker.join(60)

    assert native_route.prepare_mode("waveform_ribbon", Pool())  # the re-entry's request
    assert len(decoded_on) == 2 and decoded_on[1] is not main
    third = _waveform_item()
    assert third._resources_for("waveform_ribbon", snapshot)
    assert len(decoded_on) == 2                                  # the GUI thread's send decoded nothing
    del third
    gc.collect()                                                 # a dropped item is a consumer gone (the backstop)
    assert waveform_prefetch.consumers() == 0 and waveform_prefetch.prepared(key) is None


def test_a_closed_route_releases_its_hold():
    """Plan 13.2t: the route's close releases the item's hold."""
    from types import SimpleNamespace

    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route

    holder = _waveform_item()
    holder._hold_maps("waveform_ribbon")
    holder.composite = SimpleNamespace(destroy=lambda: None)
    assert waveform_prefetch.consumers() == 1
    route = object.__new__(native_route.NativeVisualizerRoute)
    route.closed, route._identity, route._contents, route._edges = False, None, {"mode": holder}, {}
    route._carried = None
    route.close()
    assert waveform_prefetch.consumers() == 0


def test_the_worker_path_prepares_the_first_mode_too(monkeypatch):
    """Plan 13.2t: ``configure`` on the engine-worker path returns early; the draw is on this GUI thread whichever side
    runs the engine, so the owner prepares the first mode there too."""
    from types import SimpleNamespace

    from rendering.quick.visualizer import native_route
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    prepared: list = []
    monkeypatch.setattr(native_route, "prepare_mode",
                        lambda mode, pool, parameters=None: prepared.append((mode, pool)) or True)
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    owner._retired, owner._configured, owner._engine_worker_admitted = False, False, True
    owner._controller = SimpleNamespace(mode_id="waveform_ribbon", presentation_state=SimpleNamespace())
    owner._configure_on_engine_worker = lambda inputs, playing: True
    pool = object()
    owner.configure(logical_kwargs={}, presentation_kwargs={}, thread_manager=pool, activation={"x": 1})
    assert owner._configured and prepared == [("waveform_ribbon", pool)] and owner._first_preparation_held
    prepared.clear()
    owner._engine_worker_admitted, owner._configured = False, False       # the in-process path, for parity
    monkeypatch.setattr("widgets.spotify_visualizer.quick_display_visualizer_owner.configure_logical_controller",
                        lambda *args, **kwargs: None)
    owner.configure(logical_kwargs={}, presentation_kwargs={}, thread_manager=pool, activation={"x": 1})
    assert prepared == [("waveform_ribbon", pool)]


def test_the_shader_packs_are_read_from_disk_once_and_the_pool_warms_them(monkeypatch):
    """Plan 13.2t (a)(b): ``_shader_pack`` returns the file's bytes, reads each file once per process, and the
    Waveform preparation's work builds the program on the pool so the GUI thread's build reads none."""
    from pathlib import Path

    from rendering.quick.visualizer import native_route
    from widgets.spotify_visualizer import shaders

    monkeypatch.setattr(native_route, "_SHADER_PACKS", {})
    reads: list = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self.name) or real(self))
    name = "waveform_floor.frag"
    direct = real(Path(shaders.__file__).resolve().parent / f"{name}.qsb")
    assert native_route._shader_pack(name) == direct
    assert native_route._shader_pack(name) is native_route._shader_pack(name) and reads.count(f"{name}.qsb") == 1

    reads.clear()
    native_route._prepare_waveform()()                           # the pool's work (the decode is skipped here)
    warmed = len(reads)
    assert warmed > 0
    reads.clear()
    native_route.waveform_program(((0.0, 0.0, 0.0), True, False))   # the GUI thread's build
    assert reads == []


def _route_with_stub_core(route_class=None):
    from types import SimpleNamespace

    from rendering.quick.visualizer import native_route

    class Core:
        def mode(self, _host):
            item = _Item()
            item.composite = SimpleNamespace(set=lambda **_k: None, destroy=lambda: None)
            return item

        def spectrum(self, _host):
            return self.mode(_host)

    return (route_class or native_route.NativeVisualizerRoute)(Core(), None)


def _identity(mode_id, activation=1):
    from types import SimpleNamespace

    return SimpleNamespace(mode_id=mode_id, runtime_generation=1, engine_generation=1, activation_id=activation)


def test_a_bind_of_another_content_kind_releases_the_waveform_hold():
    """Plan 13.2t: a route that binds a mode of another content kind (Spectrum's own item) releases the generic item's
    Waveform hold; the same route binding Waveform again takes it again with no resend."""
    from rendering.quick.scene3d import waveform_prefetch

    route = _route_with_stub_core()
    from rendering.quick.visualizer import native_route

    generic = route._content_of(native_route._content_kind("waveform_ribbon"))
    generic._hold_maps("waveform_ribbon")
    assert waveform_prefetch.consumers() == 1
    route.bind(_identity("spectrum"))
    assert waveform_prefetch.consumers() == 0
    route.close()


def test_a_studio_route_bind_of_waveform_requests_the_pool_preparation_and_its_send_decodes_nothing(monkeypatch):
    """Plan 13.2t: the route, not the owner, requests the preparation (the Studio never calls ``prepare_mode``): a
    ``StudioVisualizerRoute`` bind of Waveform with nothing held submits the pool job; once it finished, the first send
    decodes nothing on the GUI thread. A bind with the maps held or pending requests nothing more."""
    import threading

    from core.threading.manager import ThreadManager
    from rendering.quick.scene3d import waveform_plan as plan
    from rendering.quick.scene3d import waveform_prefetch
    from rendering.quick.visualizer import native_route
    from ui.studio.native_viewport import StudioVisualizerRoute

    decoded_on: list = []
    real = plan._decode_floor_images
    monkeypatch.setattr(plan, "_decode_floor_images",
                        lambda floor: decoded_on.append(threading.current_thread()) or real(floor))
    submitted: list = []

    class Pool:
        def submit_io_task(self, func):
            submitted.append(1)
            worker = threading.Thread(target=func)
            worker.start()
            worker.join(60)

    monkeypatch.setattr(ThreadManager, "get_app_shared", classmethod(lambda cls: Pool()))
    route = _route_with_stub_core(StudioVisualizerRoute)
    route.bind(_identity("waveform_ribbon"))
    assert submitted == [1] and len(decoded_on) == 1 and decoded_on[0] is not threading.current_thread()
    snapshot = _snapshot()
    content = route._content
    assert content._resources_for("waveform_ribbon", snapshot)
    assert len(decoded_on) == 1                                  # the send took the pool's maps
    route.bind(_identity("waveform_ribbon", activation=2))      # a preset cycle: held, nothing more requested
    assert submitted == [1]
    route.close()
    assert waveform_prefetch.consumers() == 0 and waveform_prefetch.prepared(
        plan.floor_maps(snapshot.logical.mode_state.scene.floor)) is None


def test_a_route_drops_its_own_untaken_request_when_it_closes(monkeypatch):
    """Plan 13.2t: a route that requested the preparation and never sent releases the reservation at close."""
    from core.threading.manager import ThreadManager
    from rendering.quick.scene3d import waveform_prefetch

    held = _HeldPool()
    monkeypatch.setattr(ThreadManager, "get_app_shared", classmethod(lambda cls: held))
    route = _route_with_stub_core()
    route.bind(_identity("waveform_ribbon"))
    assert waveform_prefetch.pending()
    route.close()
    assert not waveform_prefetch.pending()


def test_the_owners_first_mode_reservation_is_released_when_it_settles_or_the_display_parks(monkeypatch):
    """Plan 13.2t (audit A): the first mode's early reservation is dropped at the first idle sync when the first mode is
    not Waveform or an item holds the maps, and when the display parks; one still waiting for its Waveform item stays."""
    from rendering.quick.scene3d import waveform_prefetch
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    def owner(mode_id):
        from tests._display_manager_doubles import bare_visualizer_owner

        made = bare_visualizer_owner()
        made._retired, made._worker, made._worker_identity = False, None, None
        made._started = True
        made._sync = SimpleNamespace(sync_latest=lambda: True)
        made._preparation_held, made._first_preparation_held = False, True
        made._mode_transition_phase = "idle"
        made._controller = SimpleNamespace(mode_id=mode_id)
        return made

    waveform_prefetch.reserve()
    waiting = owner("waveform_ribbon")
    assert waiting._sync_present_transaction() is True and waiting._first_preparation_held and waveform_prefetch.pending()
    other = owner("spectrum")                                    # the first mode was not Waveform after all
    assert other._sync_present_transaction() is True
    assert not other._first_preparation_held and not waveform_prefetch.pending()
    waveform_prefetch.reserve()
    waveform_prefetch.acquire()                                  # an item holds the maps now: its send took over
    assert waiting._sync_present_transaction() is True and not waiting._first_preparation_held
    assert not waveform_prefetch.pending()
    waveform_prefetch.release()
    waveform_prefetch.reserve()
    parked = owner("waveform_ribbon")
    parked._unparked, parked._recovery_stage = True, 0
    parked._project_expanded_overlays = lambda: None
    parked._set_unparked_on_worker = lambda on: True
    parked._worker = object()
    parked.set_park_reason("settings_session", True)             # the warm park (6B-1: a pause ends the session)
    assert not parked._first_preparation_held and not waveform_prefetch.pending()
    waveform_prefetch.reserve()
    retiring = owner("waveform_ribbon")
    retiring._preparation_held = False
    with contextlib.suppress(AttributeError):                    # retire's first act is the release; the rest is unstubbed
        retiring.retire()
    assert not retiring._first_preparation_held and not waveform_prefetch.pending()
