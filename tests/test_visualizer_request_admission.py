"""Deepest current request-admission gate at the DisplayManager seam.

``VisualizerChange.request_mode`` must itself refuse a canonical, dev-active but
*disabled* (false in ``mode_activation``) mode for a normal runtime/UI request,
without routing to it or re-enabling it. An enabled mode must pass the guard into
activation. Startup/stale-persisted substitution is handled separately by the
startup resolver, not here.
"""
from __future__ import annotations

from types import SimpleNamespace
import logging

import pytest

import core.settings.visualizer_presets as visualizer_presets
from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    build_visualizer_mode_activation,
    resolve_effective_enabled_modes,
)
from engine.display_manager import DisplayManager
from tests._display_manager_doubles import bare_display_manager


class _Owner:
    controller = SimpleNamespace(mode_id="spectrum")          # every real one has it

    def __init__(self) -> None:
        self.is_retired = False
        self.request_calls: list[tuple[str, dict]] = []

    mode_change = property(lambda self: self)

    def request_mode(self, target, **kwargs):  # noqa: D401 - test double
        self.request_calls.append((target, kwargs))
        return True

    def keep_awake(self, *_who) -> None:
        pass


class _SectionSettings:
    """The stored Visualizer section, read per key, and its uncached activation (SettingsManager's seam)."""

    def __init__(self, section: dict) -> None:
        self.section = section

    def get(self, key, default=None):
        prefix = "widgets.spotify_visualizer."
        return self.section.get(key[len(prefix):], default) if key.startswith(prefix) else default

    def resolve_visualizer_mode_activation(self, mode):
        return resolve_visualizer_mode_activation(dict(self.section), mode)


def _make_manager(section: dict, owner: _Owner) -> DisplayManager:
    return bare_display_manager(visualizer=owner, settings_manager=_SectionSettings(section))


def test_request_rejects_disabled_mode_without_activation():
    owner = _Owner()
    section = {"mode": "spectrum", "mode_activation": build_visualizer_mode_activation(("spectrum", "bubble"))}
    mgr = _make_manager(section, owner)

    # oscilloscope is dev-active and canonical but NOT enabled -> rejected before
    # any activation/model build, and the owner is never asked to change mode.
    assert mgr.visualizer_change.request_mode("oscilloscope") is False
    assert owner.request_calls == []


@pytest.mark.parametrize("expanded", [False, True])
@pytest.mark.parametrize("accepted", [False, True])
def test_semantic_cycle_consumes_owned_hit_and_reports_refusal_once(monkeypatch, caplog, expanded, accepted):
    from rendering.quick.visualizer.double_click_admission import (
        QuickVisualizerDoubleClickAdmission,
    )

    activation = build_visualizer_mode_activation(("spectrum", "bubble"))
    owner = _Owner()
    owner.controller = SimpleNamespace(mode_id="spectrum", settings_model=SimpleNamespace(mode_activation=activation))
    manager = _make_manager({"mode": "spectrum", "mode_activation": activation}, owner)
    requested = []

    def request(target, **_kwargs):
        requested.append(target)
        return accepted

    monkeypatch.setattr(manager.visualizer_change, "request_mode", request)
    if expanded:
        manager._expanded_display_coordinator = SimpleNamespace(
            mode_cycle_requested=lambda order, forward: forward(order[0]))
    admission = QuickVisualizerDoubleClickAdmission(region_contains=lambda _pos: True,
                                                     is_active=lambda: True,
                                                     cycle_mode=manager.visualizer_change.cycle_mode)
    caplog.set_level(logging.INFO)
    assert admission.handles_semantic_double_click_at(object()) is True           # so the next image is not asked for
    assert requested == ["bubble"]
    refusals = [record for record in caplog.records if "mode cycle refused" in record.message]
    assert len(refusals) == int(not accepted)


def test_request_admits_enabled_mode_into_activation(monkeypatch):
    owner = _Owner()
    section = {"mode": "spectrum", "mode_activation": build_visualizer_mode_activation(("spectrum", "bubble"))}
    mgr = _make_manager(section, owner)

    class _ReachedActivation(RuntimeError):
        pass

    def _boom(_section):
        raise _ReachedActivation

    # Short-circuit the heavy activation build: reaching it proves the enabled
    # target passed the admission guard (we assert admission, not the full build).
    monkeypatch.setattr(
        visualizer_presets, "resolve_visualizer_activation_payload", _boom
    )

    with pytest.raises(_ReachedActivation):
        mgr.visualizer_change.request_mode("bubble")


def test_request_absent_activation_follows_canonical_mode_defaults(monkeypatch):
    # Absent mode_activation resolves through canonical activation; this test must
    # not silently turn today's enabled set into a second product-default authority.
    owner = _Owner()
    section = {"mode": "spectrum"}
    mgr = _make_manager(section, owner)

    class _ReachedActivation(RuntimeError):
        pass

    monkeypatch.setattr(
        visualizer_presets,
        "resolve_visualizer_activation_payload",
        lambda _section: (_ for _ in ()).throw(_ReachedActivation()),
    )

    enabled = set(resolve_effective_enabled_modes(None))
    assert enabled, "canonical mode defaults must admit at least one visualizer mode"
    for mode in VISUALIZER_MODE_IDS:
        if mode in enabled:
            with pytest.raises(_ReachedActivation):
                mgr.visualizer_change.request_mode(mode)
        else:
            assert mgr.visualizer_change.request_mode(mode) is False


def test_cross_profile_request_preserves_active_custom_edit_until_hidden_activation(monkeypatch):
    # The one CUSTOM session now retains sibling geometry across mode swaps.
    # Do not reject an enabled target or Save/Cancel the draft prematurely.
    owner = _Owner()
    owner.controller = SimpleNamespace(mode_id="spectrum")
    section = {
        "mode": "spectrum",
        "mode_activation": build_visualizer_mode_activation(
            ("spectrum", "extruded_spectrum")
        ),
    }
    mgr = _make_manager(section, owner)
    draft = SimpleNamespace(is_editing=True, is_direct=False, is_active=True)
    mgr._quick_custom_layout_owner = draft
    mgr.visualizer_view.finish = lambda: pytest.fail("Edit draft was prematurely committed")

    class _ReachedActivation(RuntimeError):
        pass

    def resolve(candidate):
        assert candidate["mode"] == "extruded_spectrum"
        assert draft.is_editing and draft.is_active
        raise _ReachedActivation

    monkeypatch.setattr(visualizer_presets, "resolve_visualizer_activation_payload", resolve)
    with pytest.raises(_ReachedActivation):
        mgr.visualizer_change.request_mode("extruded_spectrum")
    assert owner.request_calls == []


def test_cross_profile_request_finishes_direct_save_before_target_activation(monkeypatch):
    owner = _Owner()
    owner.controller = SimpleNamespace(mode_id="extruded_spectrum")
    mgr = _make_manager({"mode": "extruded_spectrum", "mode_activation": build_visualizer_mode_activation(("spectrum", "extruded_spectrum"))}, owner)
    layout = SimpleNamespace(is_editing=False, is_direct=True, is_active=True)
    mgr._quick_custom_layout_owner = layout
    boundaries = []
    def finish():
        boundaries.append("save_original_profile")
        layout.is_direct = layout.is_active = False
        return True
    layout.finish_direct_visualizer_gesture = finish
    class _ReachedActivation(RuntimeError):
        pass
    def resolve(_section):
        boundaries.append("target_activation")
        assert not layout.is_active
        raise _ReachedActivation
    monkeypatch.setattr(visualizer_presets, "resolve_visualizer_activation_payload", resolve)
    with pytest.raises(_ReachedActivation):
        mgr.visualizer_change.request_mode("spectrum")
    assert boundaries == ["save_original_profile", "target_activation"]


def test_same_profile_request_can_activate_without_finishing_edit(monkeypatch):
    owner = _Owner()
    owner.controller = SimpleNamespace(mode_id="spectrum")
    mgr = _make_manager({"mode": "spectrum", "mode_activation": build_visualizer_mode_activation(("spectrum", "bubble"))}, owner)
    mgr._quick_custom_layout_owner = SimpleNamespace(is_editing=True, is_direct=False, is_active=True)
    mgr.visualizer_view.finish = lambda: pytest.fail("same-family change must keep Edit transaction")
    class _ReachedActivation(RuntimeError):
        pass
    monkeypatch.setattr(visualizer_presets, "resolve_visualizer_activation_payload", lambda _section: (_ for _ in ()).throw(_ReachedActivation()))
    with pytest.raises(_ReachedActivation):
        mgr.visualizer_change.request_mode("bubble")
