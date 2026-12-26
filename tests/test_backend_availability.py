"""The "available on this backend" answer of the capability registries (``Docs/Contracts.md``, "What this run can draw").

A mode without a renderer on the process's backend is not offered there (never started, activated or cycled to);
a transition without one runs as Crossfade; the background and backdrop come from the native core on
every backend (N5.2h). The process's backend is the one owner's (``rendering.quick.bootstrap``);
these tests answer "vulkan" from it without changing Qt. What each mode and transition draws on is read from its
descriptor, never listed here. Device abilities, effects and presets: ``tests/test_run_drawable.py``.
"""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from core.settings import visualizer_mode_registry as modes
from rendering import transition_registry as transitions


@pytest.fixture
def on_vulkan(monkeypatch):
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")


@pytest.fixture
def on_opengl(monkeypatch):
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "opengl")


def _ported_modes(monkeypatch, ported: set[str]) -> None:
    """Exactly ``ported`` have a Vulkan renderer (whatever the registry says today)."""
    patched = tuple(dataclasses.replace(d, renderer_backends=("opengl", "vulkan") if d.mode_id in ported
                                        else ("opengl",)) for d in modes._ALL_DESCRIPTORS)
    monkeypatch.setattr(modes, "_ALL_DESCRIPTORS", patched)


def _ported_transitions(monkeypatch, ported: set[str]) -> None:
    patched = {d.setting_name: dataclasses.replace(d, renderer_backends=("opengl", "vulkan")
                                                   if d.setting_name in ported else ("opengl",))
               for d in transitions.iter_transition_descriptors()}
    monkeypatch.setattr(transitions, "_BY_SETTING_NAME", patched)
    monkeypatch.setattr(transitions, "_BY_STABLE_ID", {d.stable_id: d for d in patched.values()})


def _enabled() -> tuple[str, ...]:
    enabled = modes.resolve_admissible_enabled_modes(None)
    assert len(enabled) >= 2, "the canonical activation enables at least two modes"
    return enabled


# ---------------------------------------------------------------------------------------------------------- OpenGL


def test_on_opengl_what_declares_it_is_offered_and_nothing_about_it_changes(on_opengl):
    # New modes and transitions are Vulkan only.
    kept = [d for d in modes.iter_all_visualizer_mode_descriptors() if "opengl" in d.renderer_backends]
    assert kept, "the OpenGL fallback draws no mode at all"
    for descriptor in modes.iter_all_visualizer_mode_descriptors():
        assert modes.is_mode_available_on_backend(descriptor.mode_id) == (descriptor in kept)
    for descriptor in kept:
        effective = modes.resolve_effective_mode(descriptor.mode_id, None)[0]
        if modes.is_mode_available_on_backend(effective):
            assert modes.resolve_backend_mode(descriptor.mode_id, None) == effective
    for descriptor in transitions.iter_transition_descriptors():
        runs = transitions.resolve_backend_transition_name(descriptor.setting_name)
        assert runs == (descriptor.setting_name if "opengl" in descriptor.renderer_backends
                        else transitions.BACKEND_FALLBACK_TRANSITION)
    assert not modes.is_mode_available_on_backend("no_such_mode", "opengl")


@pytest.mark.parametrize("backend", ["opengl", "vulkan"])
def test_the_background_is_native_on_every_backend(backend):
    # N5.2h: one route per API; the background comes from the native core on both.
    from rendering.quick.render.native_background import native_background_wanted

    assert native_background_wanted(backend)
    assert not native_background_wanted("no_such_backend")                                  # control


def test_each_descriptor_answers_for_itself_on_vulkan(on_vulkan):
    for descriptor in modes.iter_all_visualizer_mode_descriptors():
        assert modes.is_mode_available_on_backend(descriptor.mode_id) == ("vulkan" in descriptor.renderer_backends)
    for descriptor in transitions.iter_transition_descriptors():
        assert transitions.is_transition_available_on_backend(descriptor.setting_name) == (
            "vulkan" in descriptor.renderer_backends)


# ----------------------------------------------------------------------------------------------------------- modes


def test_without_a_ported_mode_no_visualizer_starts_on_vulkan(on_vulkan, monkeypatch):
    _ported_modes(monkeypatch, set())
    for mode_id in modes.VISUALIZER_MODE_IDS:
        assert modes.resolve_backend_mode(mode_id, None) is None
    assert modes.resolve_backend_mode(modes.VISUALIZER_MODE_IDS[0], None, "opengl") is not None   # control


def test_an_unported_mode_starts_the_next_enabled_ported_one_and_never_a_disabled_one(on_vulkan, monkeypatch):
    enabled = _enabled()
    requested, ported = enabled[0], enabled[-1]
    _ported_modes(monkeypatch, {ported})
    assert modes.resolve_backend_mode(requested, None) == ported
    assert modes.resolve_backend_mode(ported, None) == ported
    disabled = {mode_id: mode_id != ported for mode_id in modes.VISUALIZER_MODE_IDS}
    assert modes.resolve_backend_mode(requested, disabled) is None


def test_the_cycle_never_reaches_a_mode_without_a_renderer(monkeypatch, run_on):
    from rendering.quick import bootstrap
    from rendering.quick.visualizer.double_click_admission import (
        next_visualizer_mode_id,
        visualizer_mode_cycle_order,
    )

    enabled = _enabled()
    first, last = enabled[0], enabled[-1]
    _ported_modes(monkeypatch, {first, last})
    run_on("opengl")                       # the control's run: every mode has a renderer on OpenGL
    on_opengl = visualizer_mode_cycle_order(first, None)
    assert len(on_opengl) == len(modes.iter_visualizer_mode_descriptors()) - 1               # control: every mode
    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    assert next_visualizer_mode_id(first, None) == last
    assert visualizer_mode_cycle_order(first, None) == (last,)


def test_an_activation_request_for_a_mode_without_a_renderer_is_refused(on_vulkan, monkeypatch):
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    current, target = _enabled()[0], _enabled()[-1]
    owner = SimpleNamespace(
        _retired=False, _started=True, _controller=SimpleNamespace(mode_id=current), _mode_transition_phase="idle",
        _pending_mode_activation=None, _mode_transition_fade=1.0, _transition_clock=lambda: 0.0,
        _transition_request_serial=0, _transition_recovery_issued=False, _arm_transition_deadline=lambda: None,
        _prepare_requested_mode=lambda _target, _current: None,
    )

    def request() -> bool:
        return QuickDisplayVisualizerOwner._request_visualizer_activation(
            owner, kind="mode", target_mode=target, settings_model=None, resolved_activation=None,
            technical_cache={}, logical_kwargs={}, presentation_kwargs={}, on_complete=None)

    _ported_modes(monkeypatch, {current})
    assert request() is False and owner._pending_mode_activation is None
    _ported_modes(monkeypatch, {current, target})                                            # control: once ported
    assert request() is True and owner._pending_mode_activation["mode"] == target


def test_a_studio_is_offered_only_where_its_mode_has_a_renderer_and_its_preview_draws(monkeypatch):
    from rendering.quick import bootstrap
    from ui.studio import registry
    from ui.studio.registry import has_studio, studio_modes

    with_studio = [entry.mode_id for entry in studio_modes()]
    assert with_studio and all(has_studio(mode_id) for mode_id in with_studio)                 # control: OpenGL
    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    _ported_modes(monkeypatch, {with_studio[0]})
    # The Studio's preview draws through the native core on Vulkan too (N5.8): exactly the ported mode's Studio is
    # offered there, an unported mode's is not (D10).
    assert [mode_id for mode_id in with_studio if has_studio(mode_id)] == [with_studio[0]]
    # Control: a preview that drew on OpenGL alone (the Python render node) offered none on Vulkan.
    monkeypatch.setattr(registry, "STUDIO_PREVIEW_BACKENDS", ("opengl",))
    assert [mode_id for mode_id in with_studio if has_studio(mode_id)] == []


# ----------------------------------------------------------------------------------------------------- transitions


def test_on_vulkan_an_unported_transition_is_crossfade(on_vulkan, monkeypatch):
    names = [d.setting_name for d in transitions.iter_transition_descriptors()
             if d.setting_name != transitions.BACKEND_FALLBACK_TRANSITION]
    _ported_transitions(monkeypatch, set())
    for name in names:
        assert transitions.resolve_backend_transition_name(name) == transitions.BACKEND_FALLBACK_TRANSITION
    _ported_transitions(monkeypatch, {names[0]})
    assert transitions.resolve_backend_transition_name(names[0]) == names[0]
    assert transitions.resolve_backend_transition_name(names[1]) == transitions.BACKEND_FALLBACK_TRANSITION


def test_the_resolved_transition_on_vulkan_is_crossfade_with_its_own_duration(monkeypatch):
    from rendering.quick import bootstrap
    from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec
    from tests.test_qtquick_transition_request_resolution import _Settings

    settings = _Settings({"type": "Slide", "random_always": False, "durations": {"Slide": 321, "Crossfade": 654},
                          "slide": {"direction": "Right to Left"}})
    on_opengl = resolve_quick_transition_spec(settings)
    assert (on_opengl.transition_id, on_opengl.duration_ms) == ("slide", 321)                 # control
    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    _ported_transitions(monkeypatch, set())
    spec = resolve_quick_transition_spec(settings)
    assert (spec.transition_id, spec.duration_ms, spec.requested_name) == ("crossfade", 654, "Slide")



