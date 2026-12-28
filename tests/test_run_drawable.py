"""What this run can draw (``Docs/Contracts.md``): one declared need, and everything that follows from it.

Everything here is invented: a mode or transition is made Vulkan only, or a switch is lent a need, for one test; the
presets are test-owned lists. No operator preset is read. Which switch is lent is found in the specs, never named.
"""
from __future__ import annotations

from copy import deepcopy
import dataclasses

import pytest

from core.settings import visualizer_drawable as drawable
from core.settings import visualizer_mode_registry as modes
from core.settings import visualizer_mode_settings as specs
from core.settings import visualizer_presets as presets
from core.settings.controls import control_condition
from core.settings.default_contract import require_canonical_default
from core.settings.graphics_abilities import MESH_SHADERS, VULKAN, Needs
from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
from rendering import transition_registry as transitions
from rendering.quick import bootstrap


def _switch_with_followers():
    """A spec, a switch that is not held back itself, and the controls that wait for it to be on."""
    for spec in specs.iter_mode_settings():
        for control in spec.body_controls:
            if not isinstance(control, specs.Toggle) or control.when or control.enabled_when or control.source:
                continue
            followers = [other for other in spec.body_controls
                         if (control.key, (True,)) in control_condition(other, "enabled_when")]
            if followers:
                return spec, control, followers
    raise AssertionError("no spec has a switch other controls wait on")


def _lend_spec(monkeypatch, spec) -> None:
    monkeypatch.setattr(specs, "_BY_MODE", {**specs._BY_MODE, spec.mode_id: spec})


@pytest.fixture
def effect(monkeypatch):
    """A real switch standing in for a new effect: ``effect(**needs)`` lends it the need and returns
    (mode, key, follower)."""
    spec, switch, followers = _switch_with_followers()

    def lend(ability: str = VULKAN, *, optional: bool = False):
        needy = dataclasses.replace(switch, needs=Needs(ability, off=False, optional=optional))
        lent = dataclasses.replace(spec, entries=tuple(needy if entry is switch else entry for entry in spec.entries))
        _lend_spec(monkeypatch, lent)
        return spec.mode_id, switch.key, followers[0]
    return lend


def _catalogue(monkeypatch, mode: str, *settings: dict) -> None:
    """``mode``'s presets, test-owned: one per settings mapping, then Custom."""
    listed = [presets.VisualizerPreset(name=f"Preset {i + 1} (Invented {i + 1})", description="", settings=dict(values))
              for i, values in enumerate(settings)]
    monkeypatch.setitem(presets._PRESETS, mode, [*listed, presets._custom_preset()])
    monkeypatch.setitem(presets._PRESET_SOURCE_PATHS, mode, [])


def _section(mode: str, index: int) -> dict:
    section = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    section.update({"mode": mode, modes.get_preset_key(mode): index})
    section.pop("preset_references", None)
    return section


# ---------------------------------------------------------------------------------------------- modes and transitions


def test_a_mode_or_transition_that_names_no_backend_is_vulkan_only(run_on):
    def default(cls, name):
        return next(field.default for field in dataclasses.fields(cls) if field.name == name)

    assert default(type(modes.iter_all_visualizer_mode_descriptors()[0]), "renderer_backends") == (VULKAN,)
    assert default(transitions.TransitionDescriptor, "renderer_backends") == (VULKAN,)


def _make(monkeypatch, mode_id: str, **changes) -> None:
    monkeypatch.setattr(modes, "_ALL_DESCRIPTORS", tuple(
        dataclasses.replace(d, **changes) if d.mode_id == mode_id else d for d in modes._ALL_DESCRIPTORS))


def test_a_vulkan_only_mode_is_skipped_on_opengl_with_its_reason_and_drawn_on_vulkan(run_on, monkeypatch):
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id, visualizer_mode_cycle_order

    enabled = modes.resolve_admissible_enabled_modes(None)
    new, following = enabled[0], enabled[1]
    _make(monkeypatch, new, renderer_backends=(VULKAN,))
    run_on("opengl")
    assert new not in visualizer_mode_cycle_order(following, None)
    assert next_visualizer_mode_id(enabled[-1], None) != new
    assert modes.resolve_backend_mode(new, None) == following
    assert "Vulkan" in modes.mode_unmet_reason(new) and "OpenGL" in modes.mode_unmet_reason(new)
    run_on("vulkan")
    assert modes.resolve_backend_mode(new, None) == new and modes.mode_unmet_reason(new) == ""
    assert new in visualizer_mode_cycle_order(following, None)


def test_a_mode_needing_mesh_shaders_is_skipped_only_where_the_device_is_known_to_lack_them(run_on, monkeypatch):
    new = modes.resolve_admissible_enabled_modes(None)[0]
    _make(monkeypatch, new, renderer_backends=(VULKAN,), needs=(MESH_SHADERS,))
    run_on("vulkan", None)                                                       # no device asked yet: nothing is missing
    assert modes.is_mode_available_on_backend(new)
    run_on("vulkan", frozenset())
    assert modes.is_mode_available_on_backend(new)
    run_on("vulkan", frozenset((MESH_SHADERS,)))
    assert not modes.is_mode_available_on_backend(new)
    card = modes.mode_unmet_reason(new)
    run_on("opengl")
    assert card and modes.mode_unmet_reason(new) not in ("", card)            # on OpenGL the backend is what is missing


class _Core:
    """The core's probe of a graphics card: its answers in turn, the last one kept."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def upscale_availability(self, physical_device):
        self.asked.append(physical_device)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


_PENDING = {"available": False, "why": "", "pending": True}


def test_what_the_device_lacks_is_learned_once_and_only_on_vulkan(monkeypatch):
    class Host:
        asked = 0

        def __init__(self, mesh):
            self.mesh = mesh

        def state(self):
            Host.asked += 1
            return {"device": {"mesh_shader": self.mesh, "physical_device": "7"}}

    owner = bootstrap._BackendOwner()
    owner.core = _Core({"dlss": {"available": True, "why": ""}, "fsr": _PENDING})
    monkeypatch.setattr(bootstrap, "_owner", owner)
    owner.backend = bootstrap.QuickBackend("opengl", "opengl")
    bootstrap._learn_device_abilities(Host({"available": False}))
    assert Host.asked == 0 and owner.missing_abilities is None                # OpenGL: no such device
    owner.backend = bootstrap.QuickBackend("vulkan", "vulkan")
    bootstrap._learn_device_abilities(Host({}))
    assert owner.missing_abilities is None                                    # no answer is not "missing"
    bootstrap._learn_device_abilities(Host({"available": False, "why_unavailable": "invented"}))
    assert owner.missing_abilities == {MESH_SHADERS}
    assert MESH_SHADERS not in bootstrap.quick_backend_abilities() and VULKAN in bootstrap.quick_backend_abilities()
    cards = list(owner.core.asked)
    bootstrap._learn_device_abilities(Host({"available": True}))
    assert owner.missing_abilities == {MESH_SHADERS} and owner.core.asked == cards


def test_a_vulkan_only_transition_is_never_picked_on_opengl_and_runs_as_crossfade_when_stored(run_on, monkeypatch):
    new = next(d.setting_name for d in transitions.iter_transition_descriptors()
               if d.setting_name != transitions.BACKEND_FALLBACK_TRANSITION and d.available)
    monkeypatch.setitem(transitions._BY_SETTING_NAME, new,
                        dataclasses.replace(transitions._BY_SETTING_NAME[new], renderer_backends=(VULKAN,)))
    run_on("opengl")
    assert not transitions.is_transition_available_for_hw(new, True)          # the menu's Random, the cycle and the pool
    assert transitions.resolve_backend_transition_name(new) == transitions.BACKEND_FALLBACK_TRANSITION
    assert "Vulkan" in transitions.transition_unavailability_reason(new)
    run_on("vulkan")
    assert transitions.is_transition_available_for_hw(new, True)
    assert transitions.resolve_backend_transition_name(new) == new
    assert transitions.transition_unavailability_reason(new) == ""


# ------------------------------------------------------------------------------------------------ effects and presets


def test_an_effect_this_run_cannot_draw_is_off_in_what_runs_and_still_stored(run_on, effect, monkeypatch):
    mode, key, _follower = effect()
    _catalogue(monkeypatch, mode, {key: False})
    custom = presets.get_custom_preset_index(mode)
    section = {**_section(mode, custom), key: True}
    before = deepcopy(section)
    run_on("vulkan")
    drawn = resolve_visualizer_mode_activation(deepcopy(section), mode)
    assert drawn.activation.resolved_config[key] is True and getattr(drawn.model, key) is True      # control
    run_on("opengl")
    drawn = resolve_visualizer_mode_activation(section, mode)
    assert drawn.activation.resolved_config[key] is False and getattr(drawn.model, key) is False
    assert drawn.activation.preset_index == custom                            # Custom always plays
    assert section == before


def test_presets_that_turn_the_effect_on_are_stepped_over_both_ways_and_custom_never(run_on, effect, monkeypatch):
    mode, key, _follower = effect()
    _catalogue(monkeypatch, mode, {key: False}, {key: True}, {key: True}, {key: False})

    def walk(start: int, direction: int) -> list[int]:
        seen, index = [], start
        for _ in range(presets.get_preset_count(mode)):
            target = resolve_next_visualizer_runtime_preset(_section(mode, index), {}, direction=direction)
            index = target.target_index
            assert target.visualizer_config[modes.get_preset_key(mode)] == index
            seen.append(index)
        return seen

    run_on("vulkan")
    assert walk(0, 1) == [1, 2, 3, 4, 0]                                      # control: every slot, Custom, round again
    run_on("opengl")
    assert walk(0, 1) == [3, 4, 0, 3, 4] and walk(0, -1) == [4, 3, 0, 4, 3]


def test_a_stored_preset_that_cannot_draw_plays_the_next_one_and_stays_stored(run_on, effect, monkeypatch):
    from widgets.spotify_visualizer.expanded_overlays import resolve_active_preset_display_name

    mode, key, _follower = effect()
    _catalogue(monkeypatch, mode, {key: False}, {key: True}, {key: False})
    from core.settings.visualizer_preset_indices import preset_reference

    section = {**_section(mode, 1), "preset_references": {mode: preset_reference(mode, 1)}}
    before = deepcopy(section)
    run_on("opengl")
    playing = resolve_visualizer_mode_activation(section, mode).activation
    assert playing.preset_index == 2 and playing.resolved_config[key] is False
    assert resolve_active_preset_display_name(section) == playing.preset_name
    # A step goes on from the one that plays, not from the one that is stored.
    assert resolve_next_visualizer_runtime_preset(section, {}).target_index == 3
    assert section == before
    run_on("vulkan")
    assert resolve_visualizer_mode_activation(section, mode).activation.preset_index == 1


def test_with_no_preset_left_the_stored_one_plays_without_its_effect(run_on, effect, monkeypatch):
    mode, key, _follower = effect()
    _catalogue(monkeypatch, mode, {key: True}, {key: True})
    run_on("opengl")
    playing = resolve_visualizer_mode_activation(_section(mode, 1), mode).activation
    assert playing.preset_index == 1 and playing.resolved_config[key] is False
    custom = presets.get_custom_preset_index(mode)
    assert resolve_next_visualizer_runtime_preset(_section(mode, 1), {}).target_index == custom
    with pytest.raises(ValueError):
        resolve_next_visualizer_runtime_preset(_section(mode, custom), {})


def test_an_optional_effect_never_costs_its_preset(run_on, effect, monkeypatch):
    mode, key, _follower = effect(optional=True)
    _catalogue(monkeypatch, mode, {key: True}, {key: False})
    run_on("opengl")
    playing = resolve_visualizer_mode_activation(_section(mode, 0), mode).activation
    assert playing.preset_index == 0 and playing.resolved_config[key] is False


def test_a_preset_holding_the_effect_behind_a_closed_switch_does_not_need_it(run_on, monkeypatch):
    spec, switch, followers = _switch_with_followers()
    follower = next((f for f in followers if isinstance(f, specs.Slider)), None)
    if follower is None:
        pytest.skip("no slider waits on the found switch")
    needy = dataclasses.replace(follower, needs=Needs(VULKAN, off=follower.low))
    _lend_spec(monkeypatch, dataclasses.replace(
        spec, entries=tuple(needy if entry is follower else entry for entry in spec.entries)))
    _catalogue(monkeypatch, spec.mode_id, {switch.key: False, follower.key: follower.high},
               {switch.key: True, follower.key: follower.high}, {switch.key: True, follower.key: follower.low})
    run_on("opengl")
    assert [bool(drawable.preset_unmet_reason(spec.mode_id, i)) for i in range(3)] == [False, True, False]


def test_a_mesh_shader_effect_follows_the_device_on_vulkan(run_on, effect, monkeypatch):
    mode, key, _follower = effect(MESH_SHADERS)
    _catalogue(monkeypatch, mode, {key: True}, {key: False})
    run_on("vulkan", frozenset())
    assert not drawable.preset_unmet_reason(mode, 0)
    run_on("vulkan", frozenset((MESH_SHADERS,)))
    assert "mesh shaders" in drawable.preset_unmet_reason(mode, 0)
    assert drawable.drawable_preset_index(mode, 0) == 1


def test_a_kept_activation_is_resolved_again_once_the_device_is_known(run_on, effect, monkeypatch):
    from core.settings.visualizer_mode_activation import VisualizerModeActivationMemo

    mode, key, _follower = effect(MESH_SHADERS)
    _catalogue(monkeypatch, mode, {key: True}, {key: False})
    section, memo = _section(mode, 0), VisualizerModeActivationMemo()
    run_on("vulkan", None)
    memo.remember(section, mode, resolve_visualizer_mode_activation(deepcopy(section), mode))
    assert memo.lookup(section, mode) is not None                             # control: the same inputs, kept
    run_on("vulkan", frozenset((MESH_SHADERS,)))
    assert memo.lookup(section, mode) is None


# ------------------------------------------------------------------------------------------------- what people see


def test_the_studio_greys_the_effect_and_what_waits_on_it_with_the_reason(run_on, effect):
    from ui.studio.schema import control_unavailable_reason

    mode, key, follower = effect()
    spec = specs.require_mode_settings(mode)
    others = [c for c in spec.body_controls if c.key != key and not drawable.control_unmet_reason(spec, c)]
    run_on("vulkan")
    assert control_unavailable_reason(spec, spec.control(key)) == ""
    run_on("opengl")
    reason = control_unavailable_reason(spec, spec.control(key))
    assert "Vulkan" in reason and control_unavailable_reason(spec, spec.control(follower.key)) == reason
    assert others                                                             # the rest of the mode is untouched


def test_the_settings_slider_keeps_a_stored_preset_shown_and_steps_over_the_rest(run_on, effect, monkeypatch, qt_app):
    from ui.tabs.media import preset_slider

    mode, key, _follower = effect()
    _catalogue(monkeypatch, mode, {key: True}, {key: False}, {key: True}, {key: False})
    monkeypatch.setattr(preset_slider, "check_presets_on_disk", lambda _mode, on_reloaded=None: None)
    run_on("opengl")
    slider = preset_slider.VisualizerPresetSlider(mode)
    try:
        chosen: list[int] = []
        slider.preset_changed.connect(chosen.append)
        slider.set_preset_index(2)                                            # what is stored, as Settings loads it
        assert slider.preset_index() == 2 and not slider._value_label.isEnabled()
        assert "Vulkan" in slider._value_label.toolTip() and chosen == []
        slider._slider.setValue(1)                                            # dragged left, one it can draw
        assert slider.preset_index() == 1 and slider._value_label.isEnabled()
        slider._slider.setValue(2)                                            # right, onto one it cannot
        assert slider.preset_index() == 3
        slider._slider.setValue(1)
        slider._slider.setValue(0)                                            # the left end is one it cannot draw
        assert slider.preset_index() == 1
        slider.cycle_previous()                                               # wraps past it to Custom
        assert slider.preset_index() == slider.custom_index()
        assert set(chosen) <= {1, 3, slider.custom_index()}
    finally:
        slider.deleteLater()


def test_the_owner_replay_rig_resolves_activation_as_the_product_does_so_kelp_is_off_on_opengl(run_on):
    """Found 19 Dec: the rig resolved a mode's activation by hand, so an OpenGL run drew Kelp Habitat (Vulkan only)
    when the parity variants switched every Toggle on."""
    from tools.visualizer_replay import owner_worker_gate as gate

    mode = "extruded_bubble"
    section = {"extruded_bubble_kelp": True, modes.get_preset_key(mode): presets.get_custom_preset_index(mode)}
    widgets = {"spotify_visualizer": section}
    run_on("opengl")
    drawn = gate.activation_inputs(widgets, "extruded_bubble")
    assert drawn["resolved_activation"].resolved_config["extruded_bubble_kelp"] is False
    assert drawn["logical_kwargs"]["extruded_bubble_kelp"] is False
    run_on("vulkan")
    assert gate.activation_inputs(widgets, "extruded_bubble")["logical_kwargs"]["extruded_bubble_kelp"] is True
    assert section["extruded_bubble_kelp"] is True                              # the stored section is not changed


class _AskedOnce:
    """A display's host whose whole state (everything it draws, as JSON) may be asked once."""

    def __init__(self, handle=1):
        self.handle, self.asked = handle, 0

    def state(self):
        self.asked += 1
        assert self.asked == 1, "the host's whole state is asked for the upscalers' answer"
        return {"device": {"mesh_shader": {"available": True}, "physical_device": "7"}}

    def close(self):
        pass


def _vulkan_owner(monkeypatch, core):
    owner = bootstrap._BackendOwner()
    owner.core, owner.backend = core, bootstrap.QuickBackend("vulkan", "vulkan")
    monkeypatch.setattr(bootstrap, "_owner", owner)
    return owner


def test_an_upscaler_unanswered_when_the_last_display_goes_is_still_answered(monkeypatch):
    """Every display can go within the probe's two seconds (a monitor asleep, a changed layout). The answer is the
    card's: it is learned with no display at all, and the next one is not asked for it."""
    from core.settings.graphics_abilities import DLSS, FSR

    none_here = {"available": False, "why": "none here"}
    core = _Core({"dlss": _PENDING, "fsr": _PENDING}, {"dlss": _PENDING, "fsr": _PENDING},
                 {"dlss": none_here, "fsr": none_here})
    owner = _vulkan_owner(monkeypatch, core)
    first, second = _AskedOnce(1), _AskedOnce(2)
    owner.window_hosts[first.handle] = first
    bootstrap._learn_device_abilities(first)
    assert {DLSS, FSR} <= bootstrap.quick_backend_abilities()                  # pending: not missing
    bootstrap._close_window_host(first.handle)
    assert not {DLSS, FSR} & bootstrap.quick_backend_abilities() and not owner.upscalers_pending
    bootstrap._learn_device_abilities(second)
    answered = len(core.asked)
    assert set(core.asked) == {7} and first.asked == 1
    bootstrap._learn_device_abilities(_AskedOnce(3))        # each display says only which device is its own
    assert len(core.asked) == answered and owner.missing_abilities is not None


def test_an_upscaler_pending_counts_as_present_until_its_probe_answers(monkeypatch):
    """ABI 76, 79: the core asks NGX and FFX on a thread of its own from the device's start, so the first answer may be
    pending; an upscaler is not missing then, and the abilities ask again until it answers (here: DLSS no, FSR yes),
    never through the host's whole state."""
    from core.settings.graphics_abilities import DLSS, FSR

    core = _Core({"dlss": _PENDING, "fsr": _PENDING},
                 {"dlss": {"available": False, "why": "this graphics card has no DLSS (it needs an NVIDIA RTX card)"},
                  "fsr": {"available": True, "why": ""}})
    owner = _vulkan_owner(monkeypatch, core)
    bootstrap._learn_device_abilities(_AskedOnce())
    assert owner.upscalers_pending == {DLSS, FSR} and not (owner.missing_abilities or frozenset()) & {DLSS, FSR}
    abilities = bootstrap.quick_backend_abilities()                 # the probe's answers arrive with this ask
    assert DLSS not in abilities and FSR in abilities
    assert not owner.upscalers_pending and owner.missing_abilities == {DLSS}
    asked = len(core.asked)
    assert bootstrap.quick_backend_abilities() == abilities and len(core.asked) == asked      # answered: never again
