"""L7-a: the display, 3D Detail and start-time keys no longer take the full rebuild at the Settings exit.

Read at use, so the close keeps the generation and the next reader runs them:

* ``display.resample_filter`` and ``.sharpen_downscale``: each picture's processing request reads both
  (``image_pipeline._get_display_quality_settings``) and the derivative's cache key carries them, so the next picture
  is processed with them and nothing prepared before is reused (``PICTURE_ROTATION``).
* ``display.hw_accel``: every rotation and request, the menu's transition rows and the C key's cycle read the hardware
  gate (``TRANSITION_MENU``).
* ``scene3d.*``: the transitions' tier is read by every transition request (``TRANSITION_READ``); the general,
  Visualizers and per-mode tiers by the Visualizer's admission, which the renewal runs (``VISUALIZER_ADMISSION_READ``).

Read once at the process's or the engine's start (``NEXT_START_KEYS``: the graphics backend and surface format, the
worker processes, the image cache, the prefetch depth and the queue's history): the full rebuild applied none of them
for their own sake (it re-read the cache and the queue only with a source change, as the in-place source rebuild still
does), so the close keeps the generation and the store holds them for the next start.

The real display manager (two offscreen displays, never shown) through the real session over a real store; the
Visualizer tier case uses L3-b's stand-in owner (the real ``construct``). Expectations are the stored values and the
readers' own results (the quality and cache key, the rotation pool, the next request, a fresh start's admission), never
pinned. Controls: without the entries the close rebuilds.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_transitions_l7a import _runnable
from tests.test_settings_live_visualizer_presence_l3b import (  # noqa: F401  (fixture)
    _admit_at_start,
    _assert_the_store_runs,
    _running,
    vrig,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _session_writing(m, values: dict, *, live_while_open: bool = True) -> None:
    m.rig.open()
    for key, value in values.items():
        m.rig.manager.set(key, value)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)


def _other_choice(current, choices) -> str:
    return next(choice for choice in sorted(choices) if choice != current)


# --- the photo's resample filter and sharpening --------------------------------------------------------------------------

def test_the_resample_filter_and_sharpening_reach_the_next_pictures_request_and_the_close_keeps_the_generation(frig):
    from engine.image_pipeline import _build_scaled_cache_key, _get_display_quality_settings
    from rendering.display_modes import DisplayMode
    from rendering.image_quality import RESAMPLE_FILTERS

    m = frig
    store = m.rig.manager
    engine = SimpleNamespace(settings_manager=store)
    before = _get_display_quality_settings(engine)
    wanted = (_other_choice(store.get("display.resample_filter"), RESAMPLE_FILTERS),
              not store.get_bool("display.sharpen_downscale"))
    _session_writing(m, {"display.resample_filter": wanted[0], "display.sharpen_downscale": wanted[1]})
    assert m.rig.stops == []
    assert _get_display_quality_settings(engine) == wanted != before
    # A derivative prepared before the close is keyed by the old values, so the next picture's request never reuses it.
    key = lambda quality: _build_scaled_cache_key("picture.jpg", 1920, 1080, DisplayMode.FILL, *quality)  # noqa: E731
    assert key(wanted) != key(before)


# --- the hardware gate -----------------------------------------------------------------------------------------------------

def test_the_hardware_gate_reaches_the_rotation_and_the_menu_and_the_close_keeps_the_generation(frig, monkeypatch):
    from engine.context_menus import rows as menu_rows
    from engine.screensaver_engine import _transition_rotation_pool
    from rendering.transition_registry import get_transition_descriptor

    m = frig
    store = m.rig.manager
    store.set("transitions.random_always", True)
    assert store.get_bool("display.hw_accel")
    gated = [name for name in _runnable(store) if get_transition_descriptor(name).requires_hw_accel]
    assert gated, "no pooled transition needs the hardware gate"
    rebuilt: list = []
    real = menu_rows.build_quick_context_menu_entries
    monkeypatch.setattr(menu_rows, "build_quick_context_menu_entries", lambda **kw: rebuilt.append(kw) or real(**kw))
    _session_writing(m, {"display.hw_accel": False})
    assert m.rig.stops == []
    _fixed, available = _transition_rotation_pool(store)
    assert available and not set(gated) & set(available)
    assert rebuilt                                             # the apply rebuilt the menu rows from the store


# --- 3D Detail -------------------------------------------------------------------------------------------------------------

def _tier_choice(store, leaf: str) -> str:
    from core.settings.scene3d_quality import SCENE3D_FAMILY_CHOICES
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES

    current = store.get(f"scene3d.{leaf}")
    return _other_choice(current, SCENE3D_DETAIL_NAMES if leaf == "detail" else
                         set(SCENE3D_FAMILY_CHOICES) - {"General"})


def test_the_transitions_tier_reaches_the_next_request_and_the_close_keeps_the_generation(frig):
    from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec

    detail = "detail"                  # a 3D transition's resolved tier (``parameter_resolution.resolve_scene_quality``)

    m = frig
    store = m.rig.manager
    store.set("transitions.random_always", False)
    tier = _tier_choice(store, "transitions_detail")
    for name in _runnable(store):
        store.set("transitions.type", name)
        if detail in dict(resolve_quick_transition_spec(store).parameters):
            break
    else:
        pytest.fail("no runnable transition carries the 3D Detail tier")
    before = dict(resolve_quick_transition_spec(store).parameters)[detail]
    _session_writing(m, {"scene3d.transitions_detail": tier})
    assert m.rig.stops == []
    after = dict(resolve_quick_transition_spec(store).parameters)[detail]
    assert after == tier != before


@pytest.mark.parametrize("leaf", ["detail", "visualizers_detail"])
def test_a_visualizer_tier_is_carried_by_the_renewed_owner_as_a_fresh_start_admits_it(vrig, leaf):
    m = vrig
    store = m.rig.manager
    store.set("scene3d.visualizers_detail", "General")              # the general tier reaches the Visualizers
    owner = _admit_at_start(m)
    before = owner.configured["presentation_kwargs"]["scene3d_detail"]       # a resolved tier name
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES
    tier = _other_choice(before, SCENE3D_DETAIL_NAMES)
    _session_writing(m, {f"scene3d.{leaf}": tier})
    _assert_the_store_runs(m)                    # the generation kept; the owner is what construct builds now
    assert _running(m).configured["presentation_kwargs"]["scene3d_detail"] == tier != before


def test_every_3d_detail_key_is_classified():
    from core.settings.default_contract import require_canonical_default

    for leaf in require_canonical_default("scene3d"):
        assert f"scene3d.{leaf}" in live.FLAT_APPEARANCE_KEYS, leaf


# --- the keys read once at the start ----------------------------------------------------------------------------------------

def _changed(store, key):
    value = store.get(key)
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if key == "display.render_backend_mode":
        from core.settings.render_backend import RENDER_BACKENDS
        return _other_choice(value, RENDER_BACKENDS)
    if key == "workers.max_workers":
        return 2 if value == "auto" else "auto"
    raise AssertionError(f"no test value for {key}={value!r}")


def test_the_start_keys_keep_the_generation_and_the_store_holds_them_for_the_next_start(frig):
    m = frig
    store = m.rig.manager
    values = {key: _changed(store, key) for key in sorted(live.NEXT_START_KEYS)}
    _session_writing(m, values)
    assert m.rig.stops == []
    assert {key: store.get(key) for key in values} == values


@pytest.mark.parametrize("key", ["display.resample_filter", "display.hw_accel", "scene3d.transitions_detail",
                                 "scene3d.visualizers_detail", "cache.max_items"])
def test_negative_control_without_the_entry_the_key_rebuilds(frig, monkeypatch, key):
    from rendering.image_quality import RESAMPLE_FILTERS

    m = frig
    store = m.rig.manager
    monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, key)
    if key == "display.resample_filter":
        value = _other_choice(store.get(key), RESAMPLE_FILTERS)
    elif key.startswith("scene3d."):
        value = _tier_choice(store, key.split(".", 1)[1])
    else:
        value = _changed(store, key)
    _session_writing(m, {key: value}, live_while_open=False)
    assert m.rig.stops == REBUILD
