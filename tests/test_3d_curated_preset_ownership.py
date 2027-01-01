"""Test-owned 3D preset files own their consumed values, independent of the shipped catalogue."""
from __future__ import annotations

import json
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings.default_contract import get_raw_default_settings
from core.settings.models import VisualizerSettings
from core.settings.visualizer_preset_indices import preset_choice
from core.settings.visualizer_presets import (
    apply_preset_to_config, get_custom_preset_index, get_preset_file_path,
    get_presets, resolve_visualizer_activation_payload,
    build_normalized_custom_snapshot, restore_visualizer_snapshot,
)
from core.settings.visualizer_settings_snapshot import normalize_visualizer_mode_payload
from widgets.spotify_visualizer.source_config_applier import resolve_mode_source_config
from widgets.spotify_visualizer.config_applier import apply_logical_vis_mode_kwargs
from core.settings.stored_values import thaw
from tests._display_manager_doubles import visualizer_host_double


_BASE = get_raw_default_settings()["widgets"]["spotify_visualizer"]
_MODES = ("extruded_spectrum", "shockwave_grid")
_RECIPES = ("low", "high", "optional_legacy")
_CASES = tuple(pytest.param(mode, index, id=f"{mode}-{recipe}")
               for mode in _MODES for index, recipe in enumerate(_RECIPES))
_CATALOGUE_ROOT: Path | None = None


def _owned(mode):
    from core.settings.visualizer_mode_registry import get_visualizer_view_pose_keys
    view_keys = set(get_visualizer_view_pose_keys(mode))
    return {key for key in _BASE if key.startswith(mode + "_") and key not in view_keys}


def _live_camera_position(mode):
    """The framed camera's position: saved by the live-view owner, so ordinary hydration keeps the live value and
    only an explicit selection seeds the preset's (``apply_preset_to_config`` / ``apply_preset_starting_view``)."""
    from core.settings.framed_camera import spec_for_mode
    camera = spec_for_mode(mode)
    return camera.key("camera_position") if camera is not None else None


def _raw(mode, index):
    path = get_preset_file_path(mode, index)
    assert path is not None and _CATALOGUE_ROOT is not None
    assert path.resolve().is_relative_to(_CATALOGUE_ROOT.resolve())
    recipe = _RECIPES[index] if mode in _MODES else f"lender_{index}"
    assert path.name == f"preset_{index + 1}_{recipe}.json"
    return json.loads(path.read_text(encoding="utf-8"))["snapshot"]["widgets"]["spotify_visualizer"]


def _fixture_payload(mode, variant):
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    held = frozen_visualizer_settings(mode)
    raw = {key: deepcopy(held.get(key, _BASE[key])) for key in _owned(mode)}
    raw["mode"] = mode
    # Distinct test-owned response/shape/finish inputs, never copies of the operator's art.
    for suffix, values in {
        "bar_count": (23, 41, 33), "audio_block_size": (256, 1024, 512),
        "input_gain": (0.71, 1.43, 1.12), "manual_floor": (0.13, 0.41, 0.29),
        "visual_smoothing_enabled": (False, True, False), "visual_smoothing": (0.17, 0.73, 0.42),
        "mirrored": (False, True, False), "wave_amplitude": (0.23, 0.77, 0.51),
        "profile_floor": (0.11, 0.27, 0.23), "drop_speed": (0.71, 1.81, 1.13),
        "bar_fill_color": ([21, 97, 172, 101], [201, 43, 81, 191], [51, 137, 201, 143]),
        "bar_border_color": ([31, 71, 111, 151], [191, 131, 71, 211], [81, 121, 161, 201]),
        "ghost_alpha": (0.12, 0.26, 0.19), "ghost_decay": (0.31, 0.71, 0.51),
        "gloss": (0.17, 0.79, 0.43), "reflection": (0.11, 0.67, 0.37),
        "face_mirror": (0.0, 0.8, 0.4),
    }.items():
        key = f"{mode}_{suffix}"
        if key in raw:
            raw[key] = deepcopy(values[variant])
    raw[f"{mode}_shape_nodes"] = ([[0.0, 0.17], [0.4, 0.81], [1.0, 0.29]],
                                     [[0.0, 0.73], [0.6, 0.23], [1.0, 0.61]],
                                     [[0.0, 0.31], [0.5, 0.67], [1.0, 0.43]])[variant]
    if mode == "spectrum":
        raw["spectrum_render_mode"] = ("segment", "bars", "bars")[variant]
    position = _live_camera_position(mode)
    if position is not None:
        raw[position] = ([1.5, 0.3, -2.0], [-1.0, 0.7, 1.3], [0.4, -0.2, 0.9])[variant]
    if mode == "extruded_spectrum":
        raw["extruded_spectrum_colouring"] = ("Spectral Faces", "Bar Colours", "Spectral Faces")[variant]
    if variant == 2:
        # Missing non-profile leaves resolve through the schema. Missing temporal
        # profile leaves have their separate persisted-lender migration checks below.
        optional = ("gloss", "reflection", "face_mirror") if mode == "extruded_spectrum" else (
            "cloud_coverage", "cloud_opacity", "cloud_scale")
        for suffix in optional:
            assert raw.pop(f"{mode}_{suffix}", None) is not None
        raw["shockwave_grid_splashes"] = True
    return raw


@pytest.fixture(scope="module", autouse=True)
def synthetic_catalogue(tmp_path_factory):
    import sys
    from core.settings import visualizer_presets as catalog
    from core.settings import visualizer_preset_indices as indices

    root = tmp_path_factory.mktemp("owned_3d_presets")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys.modules[__name__], "_CATALOGUE_ROOT", root)
        patch.setattr(catalog, "_presets_root", lambda: root)
        patch.setattr(catalog, "_snapshot_presets_root", lambda: root / "no_overrides")
        patch.setattr(catalog, "_PRESETS", {mode: [catalog._custom_preset()] for mode in catalog.MODES})
        for name in ("_PRESET_SOURCE_PATHS", "_PRESET_SOURCE_SLOTS", "_LOADED_SOURCE_PATHS", "_LOADED_FOLDER_STATE"):
            patch.setattr(catalog, name, {mode: type(value)() for mode, value in getattr(catalog, name).items()})
        patch.setattr(indices, "_REPORTED", set())
        for mode in catalog.MODES:
            recipes = _RECIPES if mode in _MODES else tuple(f"lender_{i}" for i in range(2 if mode == "spectrum" else 1))
            for index, recipe in enumerate(recipes):
                raw = _fixture_payload(mode, index) if mode in (*_MODES, "spectrum") else {"mode": mode}
                folder = root / mode
                folder.mkdir(exist_ok=True)
                (folder / f"preset_{index + 1}_{recipe}.json").write_text(json.dumps({
                    "mode": mode, "preset_index": index,
                    "snapshot": {"widgets": {"spotify_visualizer": raw}}}), encoding="utf-8")
        before = {path.relative_to(root): path.read_bytes() for path in root.rglob("*.json")}
        yield root
        assert {path.relative_to(root): path.read_bytes() for path in root.rglob("*.json")} == before


def test_synthetic_catalogue_has_distinct_complete_and_optional_recipes(synthetic_catalogue):
    for mode in _MODES:
        assert len(get_presets(mode)) == len(_RECIPES) + 1
        first, second, optional = (_raw(mode, i) for i in range(len(_RECIPES)))
        for suffix in ("bar_count", "audio_block_size", "shape_nodes", "input_gain"):
            assert first[f"{mode}_{suffix}"] != second[f"{mode}_{suffix}"]
        omitted = "gloss" if mode == "extruded_spectrum" else "cloud_opacity"
        assert f"{mode}_{omitted}" in first and f"{mode}_{omitted}" not in optional
        assert optional["shockwave_grid_splashes"] is True
        assert "shockwave_grid_splashes" not in get_presets(mode)[2].settings
    assert _raw("spectrum", 0)["spectrum_bar_count"] != _raw("spectrum", 1)["spectrum_bar_count"]


@pytest.mark.parametrize("mode", _MODES)
def test_sparse_curated_temporal_fields_use_own_defaults_without_a_lender(mode, tmp_path, monkeypatch):
    from core.settings import visualizer_presets as catalog

    raw = _fixture_payload(mode, 0)
    missing = (f"{mode}_visual_smoothing", f"{mode}_solid_bar_hysteresis_enabled")
    for key in missing:
        raw.pop(key)
    root = tmp_path / "sparse_curated"
    folder = root / mode
    folder.mkdir(parents=True)
    (folder / "preset_1_sparse.json").write_text(json.dumps({
        "mode": mode, "snapshot": {"widgets": {"spotify_visualizer": raw}}}), encoding="utf-8")
    for name in ("_PRESETS", "_PRESET_SOURCE_PATHS", "_PRESET_SOURCE_SLOTS", "_LOADED_SOURCE_PATHS", "_LOADED_FOLDER_STATE"):
        monkeypatch.setattr(catalog, name, dict(getattr(catalog, name)))
    catalog._PRESETS[mode] = [catalog._custom_preset()]
    monkeypatch.setattr(catalog, "_presets_root", lambda: root)
    read = catalog.get_presets

    def no_lender(selected):
        assert selected != "spectrum", "a curated file must not consult the Spectrum catalogue"
        return read(selected)
    monkeypatch.setattr(catalog, "get_presets", no_lender)
    loaded = get_presets(mode)[0].settings
    assert all(key not in raw for key in missing)
    assert {key: loaded[key] for key in missing} == {key: _BASE[key] for key in missing}


def test_extruded_curated_presets_preserve_their_own_response_without_live_organs_borrowing():
    """Each editable Extruded preset must retain its *own* authored response.

    The old Spectrum/Organs lender cannot override curated Extruded ownership.
    Neither canonical defaults nor the current shipped artistic values are
    frozen regression oracles; only the round-trip/ownership contract is tested.
    """
    suffixes = (
        "visual_smoothing_enabled", "visual_smoothing",
        "ghosting_enabled", "ghost_alpha", "ghost_decay",
        "mirrored", "shape_nodes", "notch_positions_mirrored",
        "notch_positions_linear", "lane_strengths_mirrored",
        "lane_strengths_linear", "wave_amplitude", "profile_floor", "drop_speed",
        "bar_fill_color", "bar_border_color", "bar_border_opacity",
        "dynamic_floor", "manual_floor", "dynamic_range_enabled", "agc_strength",
        "input_gain", "kick_lane_gain", "transient_pulse_gain", "transient_clamp",
        "audio_block_size", "adaptive_sensitivity", "sensitivity", "bar_count",
        "lane_transient_mix", "solid_bar_hysteresis_enabled",
    )
    for index, preset in enumerate(get_presets("extruded_spectrum")):
        if preset.is_custom:
            continue
        raw = _raw("extruded_spectrum", index)
        # The preset is operator-authored: every key is optional. Verify that
        # any keys actually authored here survive activation instead of being
        # borrowed from the old Spectrum lender. Missing keys are resolved by
        # the canonical schema and must not be forced into the preset file.
        expected = {}
        for suffix in suffixes:
            key = f"extruded_spectrum_{suffix}"
            if key in raw:
                expected[key] = deepcopy(raw[key])

        poisoned = deepcopy(_BASE)
        poisoned.update(
            spectrum_shape_nodes=[[0.0, 0.01], [1.0, 0.99]],
            spectrum_lane_strengths_mirrored={"Bass": 0.99, "Mid": 0.01},
            spectrum_audio_block_size=512, spectrum_bar_count=17,
            spectrum_lane_transient_mix=0.01,
        )
        applied = apply_preset_to_config("extruded_spectrum", index, poisoned)
        assert applied["spectrum_shape_nodes"] == poisoned["spectrum_shape_nodes"]
        assert applied["spectrum_bar_count"] == 17
        assert applied["spectrum_lane_transient_mix"] == pytest.approx(0.01)
        for key, value in expected.items():
            assert applied[key] == value, key


class _ActivationAudioWorker:
    def __init__(self) -> None:
        self.block_size = None
        self.kick_lane_gain = None
        self.transient_mix = None
        self.transient_clamp = None

    def set_audio_block_size(self, value: int) -> None:
        self.block_size = int(value)


class _ActivationEngine:
    """Production-shaped source + Technical destination for activation proof."""

    def __init__(self) -> None:
        self._audio_worker = _ActivationAudioWorker()
        self.mirrored = None
        self.shape_nodes = None
        self.notches = None
        self.shape_config = None
        self.drop_speed = None
        self.spectrum_shaping_enabled = None
        self.bar_count = None
        self.floor = None
        self.sensitivity = None
        self.energy_boost = None
        self.agc_strength = None
        self.input_gain = None

    def set_raw_musical_signals(self, enabled: bool) -> None:
        self.raw_musical_signals = bool(enabled)

    def set_spectrum_shaping_enabled(self, enabled: bool) -> None:
        self.spectrum_shaping_enabled = bool(enabled)

    def set_spectrum_mirrored(self, value: bool) -> None:
        self.mirrored = bool(value)

    def set_spectrum_shape_nodes(self, value: list) -> None:
        self.shape_nodes = deepcopy(value)

    def set_notch_positions(self, value: list) -> None:
        self.notches = deepcopy(value)

    def set_spectrum_shape_config(self, value) -> None:
        self.shape_config = value

    def set_drop_speed(self, value: float) -> None:
        self.drop_speed = float(value)

    def reconfigure_bar_count(self, value: int) -> None:
        self.bar_count = int(value)

    def set_floor_config(self, dynamic: bool, manual: float) -> None:
        self.floor = (bool(dynamic), float(manual))

    def set_sensitivity_config(self, adaptive: bool, value: float) -> None:
        self.sensitivity = (bool(adaptive), float(value))

    def set_energy_boost(self, value: float) -> None:
        self.energy_boost = float(value)

    def set_agc_strength(self, value: float) -> None:
        self.agc_strength = float(value)

    def set_input_gain(self, value: float) -> None:
        self.input_gain = float(value)

    def set_transient_lane_config(
        self,
        kick_lane_gain: float,
        spectrum_lane_transient_mix: float,
        transient_clamp: float = 0.0,
    ) -> None:
        self._audio_worker.kick_lane_gain = float(kick_lane_gain)
        self._audio_worker.transient_mix = float(spectrum_lane_transient_mix)
        self._audio_worker.transient_clamp = float(transient_clamp)


@pytest.mark.parametrize("mode", ("extruded_spectrum", "shockwave_grid", "sphere"))
def test_current_3d_activation_reaches_live_owner_without_spectrum_borrowing(mode):
    """Settings/preset resolution must survive the final Quick-owner apply seam.

    This is intentionally beyond model/source projection tests: construct the
    retained owner with the same activation/model/Technical pipeline used by
    DisplayManager and prove the active 3D mode reaches logical, presentation,
    BeatEngine source and Technical destinations without reading poisoned live
    Spectrum authoring.
    """
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tests._visualizer_presentation import make_visualizer_owner
    from widgets.spotify_visualizer.technical_config import (
        build_technical_cache,
        resolve_technical_config,
    )

    config = deepcopy(_BASE)
    config.update(
        mode=mode,
        **{
            f"preset_{mode}": get_custom_preset_index(mode),
            f"{mode}_bar_count": 27,
            f"{mode}_dynamic_floor": False,
            f"{mode}_manual_floor": 0.27,
            f"{mode}_adaptive_sensitivity": False,
            f"{mode}_sensitivity": 0.44,
            f"{mode}_audio_block_size": 256,
            f"{mode}_dynamic_range_enabled": False,
            f"{mode}_agc_strength": 0.31,
            f"{mode}_input_gain": 0.74,
            f"{mode}_kick_lane_gain": 1.22,
            f"{mode}_transient_pulse_gain": 0.58,
            f"{mode}_transient_clamp": 1.37,
        },
        # Poison the former lender. None of these values may become the active
        # Extruded/Shockwave authored profile. Sphere has no Spectrum visual
        # shaping seam; it projects only its own analysis-zone boundaries.
        spectrum_mirrored=True,
        spectrum_shape_nodes=[[0.0, 0.97], [1.0, 0.03]],
        spectrum_notch_positions_mirrored=[[0.0, "Bass"], [1.0, "Treble"]],
        spectrum_notch_positions_linear=[[0.0, "Treble"], [1.0, "Bass"]],
        spectrum_wave_amplitude=0.03,
        spectrum_profile_floor=0.29,
        spectrum_drop_speed=2.91,
    )

    if mode in {"extruded_spectrum", "shockwave_grid"}:
        config.update(
            {
                f"{mode}_mirrored": False,
                f"{mode}_shape_nodes": [[0.0, 0.18], [0.55, 0.79], [1.0, 0.41]],
                f"{mode}_notch_positions_linear": [
                    [0.0, "Bass"], [0.41, "Vocal"], [1.0, "Treble"]
                ],
                f"{mode}_notch_positions_mirrored": [
                    [0.0, "Mid"], [0.58, "Low-Mid"], [1.0, "Bass"]
                ],
                f"{mode}_wave_amplitude": 0.63,
                f"{mode}_profile_floor": 0.17,
                f"{mode}_drop_speed": 1.73,
            }
        )
    if mode == "extruded_spectrum":
        config.update(
            extruded_spectrum_depth=2.13,
            extruded_spectrum_bar_fill_color=[31, 61, 99, 107],
            extruded_spectrum_reflection=0.0,
            extruded_spectrum_colouring="Bar Colours",
        )
    elif mode == "shockwave_grid":
        config.update(
            shockwave_grid_wave_height=0.67,
            shockwave_grid_density=0.38,
            shockwave_grid_line_color=[11, 22, 33, 44],
        )
    else:
        config.update(
            sphere_gloss=0.73,
            sphere_fill_color=[10, 20, 30, 40],
            sphere_analysis_notch_positions=[
                [0.0, "Bass"], [0.24, "Mid"], [0.72, "Treble"], [1.0, "End"]
            ],
        )

    activation = resolve_visualizer_activation_payload(config)
    model = VisualizerSettings.from_mapping(
        activation.resolved_config,
        apply_preset_overlay=False,
        resolve_preset_indices=False,
    )
    technical_cache = build_technical_cache(None, model)
    engine = _ActivationEngine()
    factory_bar_counts: list[int] = []

    def engine_factory(bar_count: int):
        # Production get_shared_spotify_beat_engine(bar_count) configures the
        # shared engine to this count at acquisition. Keep the fake faithful to
        # that seam rather than requiring configure() to redundantly reapply an
        # already-matching controller count.
        factory_bar_counts.append(int(bar_count))
        engine.reconfigure_bar_count(bar_count)
        return engine

    owner = make_visualizer_owner(
        visualizer_host_double(runtime_generation=41),
        bar_count=model.resolve_bar_count(mode),
        initial_mode=mode,
        engine_factory=engine_factory,
    )
    owner.controller.settings_model = model
    owner.controller.record_resolved_activation(activation)
    owner.controller.technical_config_cache = technical_cache
    owner.configure(
        logical_kwargs=model.kwargs(),
        presentation_kwargs=model.kwargs(),
        technical_config=resolve_technical_config(technical_cache, mode),
        playing=False,
    )

    state = owner.controller.logical_tick_state
    presentation = owner.controller.presentation_state
    assert owner.controller.bar_count == 27
    assert factory_bar_counts == [27]
    assert engine.bar_count == 27
    assert engine.floor == (False, pytest.approx(0.27))
    assert engine.sensitivity == (False, pytest.approx(0.44))
    assert engine.input_gain == pytest.approx(0.74)
    assert engine._audio_worker.block_size == 256
    assert state._transient_clamp == pytest.approx(1.37)
    if mode == "sphere":
        # Sphere deliberately owns only the Technical controls it consumes.
        # AGC, kick-lane gain and transient-pulse gain are not Sphere Settings
        # keys, so the shared engine must receive canonical Spectrum baselines
        # rather than invented ``sphere_*`` values from this poisoned mapping.
        assert engine.agc_strength == pytest.approx(_BASE["spectrum_agc_strength"])
        assert engine._audio_worker.kick_lane_gain == pytest.approx(
            _BASE["spectrum_kick_lane_gain"]
        )
        assert state._transient_pulse_gain == pytest.approx(
            _BASE["spectrum_transient_pulse_gain"]
        )
    else:
        assert engine.agc_strength == pytest.approx(0.31)
        assert engine._audio_worker.kick_lane_gain == pytest.approx(1.22)
        assert state._transient_pulse_gain == pytest.approx(0.58)

    if mode in {"extruded_spectrum", "shockwave_grid"}:
        assert engine.spectrum_shaping_enabled is True
        assert engine.mirrored is False
        assert engine.shape_nodes == config[f"{mode}_shape_nodes"]
        assert engine.notches == config[f"{mode}_notch_positions_linear"]
        assert engine.drop_speed == pytest.approx(1.73)
        assert engine.shape_config.wave_amplitude == pytest.approx(0.63)
        assert engine.shape_config.profile_floor == pytest.approx(0.17)
        assert engine.shape_nodes != config["spectrum_shape_nodes"]
    else:
        # Sphere owns the analysis splits, not a Spectrum shape. No shaper
        # configuration call may reach its source engine on activation.
        assert engine.spectrum_shaping_enabled is False
        assert engine.shape_nodes is None
        assert engine.shape_config is None
        assert engine.mirrored is None
        assert engine.drop_speed is None
        assert engine.notches == config["sphere_analysis_notch_positions"]

    if mode == "extruded_spectrum":
        assert presentation._extruded_spectrum_depth == pytest.approx(2.13)
        assert presentation._extruded_spectrum_colouring == "Bar Colours"
    elif mode == "shockwave_grid":
        assert presentation._shockwave_grid_wave_height == pytest.approx(0.67)
        assert presentation._shockwave_grid_density == pytest.approx(0.38)
        assert presentation._shockwave_grid_line_color == [11, 22, 33, 44]
    else:
        assert state._sphere_gloss == pytest.approx(0.73)
        assert state._sphere_fill_color == (10, 20, 30, 40)
        assert state._sphere_parameters["sphere_gloss"] == pytest.approx(0.73)


@pytest.mark.parametrize(("mode", "index"), _CASES)
def test_every_curated_3d_file_normalizes_without_requiring_any_authored_value(mode, index):
    raw = _raw(mode, index)
    # Test-owned recipes include complete and optional/legacy files. Verify
    # the real loader returns their normalized owned configuration.
    assert raw.get("mode") == mode  # identity/schema, not an artistic value
    # A freely edited legacy preset may still carry a *retired* leaf until
    # the importer migrates it.  Test post-migration ownership, never require
    # the operator to clean up historical JSON by hand.
    from core.settings.visualizer_retired_modes import strip_retired_visualizer_settings

    migrated = strip_retired_visualizer_settings(raw)
    assert set(migrated) <= _owned(mode) | {"mode"}
    from core.settings.visualizer_migrations import migrate_preset_section
    normalized = normalize_visualizer_mode_payload(mode, migrate_preset_section(mode, raw))
    assert normalized == get_presets(mode)[index].settings
    assert not (set(raw) - set(migrated)) & set(normalized)


@pytest.mark.parametrize(("mode", "index"), _CASES)
def test_curated_3d_apply_model_activation_and_source_projection_ignore_poisoned_custom_and_spectrum(mode, index):
    raw = _raw(mode, index)
    # Runtime resolves optional newly-added mode keys through the canonical
    # schema without silently changing the shipped curated JSON file.
    from core.settings.visualizer_migrations import migrate_preset_section
    normalized = normalize_visualizer_mode_payload(mode, migrate_preset_section(mode, raw))
    original = deepcopy(_BASE)
    original.update(mode=mode)
    original.update(preset_choice(original, mode, index))
    original["preset_spectrum"] = get_custom_preset_index("spectrum")
    # A previously edited Custom profile and its former Spectrum lender are
    # deliberately far from every curated 3D reaction/colour profile.
    for family in (mode, "spectrum"):
        original.update({
            f"{family}_bar_count": 61,
            f"{family}_manual_floor": 0.72,
            f"{family}_sensitivity": 0.03,
            f"{family}_input_gain": 0.25,
            f"{family}_shape_nodes": [[0.0, 0.05], [1.0, 0.05]],
            f"{family}_wave_amplitude": 0.01,
            f"{family}_mirrored": False,
        })
    if mode == "extruded_spectrum":
        original.update({
            "extruded_spectrum_bar_fill_color": [241, 37, 91, 23],
            "extruded_spectrum_bar_border_color": [11, 72, 31, 19],
            "extruded_spectrum_ghost_decay": 0.94,
            "extruded_spectrum_shadow_enabled": True,
        })
    untouched = deepcopy(original)
    applied = apply_preset_to_config(mode, index, original)
    assert original == untouched
    position = _live_camera_position(mode)
    preset_owned = _owned(mode) - {position}
    for key in preset_owned:
        assert applied[key] == normalized[key], key
    for key in _owned("spectrum"):
        assert applied[key] == original[key], key

    model = VisualizerSettings.from_mapping(original)
    serialized = model.to_dict()
    activation = resolve_visualizer_activation_payload(original)
    assert activation.mode == mode and activation.preset_index == index
    for key in preset_owned:
        assert serialized[f"widgets.spotify_visualizer.{key}"] == normalized[key], key
        assert activation.resolved_config[key] == normalized[key], key
    if position is not None:
        # The live camera position survives hydration (this config carries the full live view).
        assert applied[position] == original[position]
        assert activation.resolved_config[position] == original[position]
    projected = resolve_mode_source_config(mode, activation.resolved_config)
    for suffix in ("mirrored", "shape_nodes", "notch_positions_mirrored", "notch_positions_linear",
                   "lane_strengths_mirrored", "lane_strengths_linear", "wave_amplitude", "profile_floor", "drop_speed"):
        assert projected[f"spectrum_{suffix}"] == raw[f"{mode}_{suffix}"], suffix
    if mode == "extruded_spectrum":
        for suffix in ("bar_fill_color", "bar_border_color", "bar_border_opacity"):
            assert projected[suffix] == raw[f"{mode}_{suffix}"]
        for suffix in ("ghosting_enabled", "ghost_alpha", "ghost_decay"):
            assert projected[f"spectrum_{suffix}"] == raw[f"{mode}_{suffix}"]


@pytest.mark.parametrize(("mode", "index"), _CASES)
def test_raw_curated_3d_normalization_cannot_borrow_changed_spectrum_catalogue(mode, index, monkeypatch):
    import core.settings.visualizer_presets as catalog

    from core.settings.visualizer_migrations import migrate_preset_section
    before = normalize_visualizer_mode_payload(mode, migrate_preset_section(mode, _raw(mode, index)))
    read = catalog.get_preset_settings

    def hostile_lender(selected_mode, preset_index):
        if selected_mode == "spectrum":
            # Section normalization may migrate absent *other* modes while
            # constructing its full model. None of these changed lender values
            # may enter the already-complete target curated payload.
            changed = deepcopy(read(selected_mode, preset_index))
            changed.update(
                spectrum_bar_count=61, spectrum_manual_floor=0.72,
                spectrum_shape_nodes=[[0.0, 0.02], [1.0, 0.02]],
                spectrum_wave_amplitude=0.01, spectrum_input_gain=0.25,
                spectrum_bar_fill_color=[237, 19, 83, 61],
            )
            return changed
        return read(selected_mode, preset_index)

    monkeypatch.setattr(catalog, "get_preset_settings", hostile_lender)
    assert normalize_visualizer_mode_payload(mode, migrate_preset_section(mode, _raw(mode, index))) == before


@pytest.mark.parametrize("variant", (0, 1))
def test_extruded_curated_schema_accepts_independently_authored_response_and_finish(variant):
    """Synthetic editability proof, never an artistic golden for shipped presets.

    A curated 3D payload may have any valid response and material combination.
    Runtime normalization must preserve both independently and must not absorb
    persistent view-pose settings into a curated preset.
    """
    # Start from a structurally complete payload, then substitute *test-owned*
    # authored values to prevent an accidentally frozen catalogue expectation.
    index = next(i for i, preset in enumerate(get_presets("extruded_spectrum")) if not preset.is_custom)
    synthetic = deepcopy(_raw("extruded_spectrum", index))
    synthetic["extruded_spectrum_wave_amplitude"] = (0.14, 0.67)[variant]
    synthetic["extruded_spectrum_input_gain"] = (0.83, 1.27)[variant]
    synthetic["extruded_spectrum_bar_count"] = (23, 31)[variant]
    synthetic["extruded_spectrum_ghost_alpha"] = (0.12, 0.26)[variant]
    synthetic["extruded_spectrum_turn"] = (17.0, -21.0)[variant]
    synthetic["extruded_spectrum_tilt"] = (3.0, 9.0)[variant]

    normalized = normalize_visualizer_mode_payload("extruded_spectrum", synthetic)
    for key in (
        "extruded_spectrum_wave_amplitude", "extruded_spectrum_input_gain",
        "extruded_spectrum_bar_count", "extruded_spectrum_ghost_alpha",
    ):
        assert normalized[key] == synthetic[key], key
    assert "extruded_spectrum_turn" not in normalized
    assert "extruded_spectrum_tilt" not in normalized
    # Material/finish settings must survive too, without requiring uniqueness
    # or equality between distinct operator-authored curated files.
    for key in (
        "extruded_spectrum_colouring", "extruded_spectrum_gloss",
        "extruded_spectrum_reflection", "extruded_spectrum_face_mirror",
    ):
        assert normalized[key] == synthetic[key], key


@pytest.mark.parametrize("mode", _MODES)
def test_custom_source_colour_and_material_state_survives_all_curated_round_trips(mode):
    current = deepcopy(_BASE)
    current.update(mode=mode)
    current[f"preset_{mode}"] = get_custom_preset_index(mode)
    current[f"{mode}_shape_nodes"] = [[0.0, 0.18], [0.4, 0.84], [1.0, 0.29]]
    current[f"{mode}_input_gain"] = 0.71
    current[f"{mode}_mirrored"] = False
    if mode == "extruded_spectrum":
        current.update(
            extruded_spectrum_bar_fill_color=[21, 97, 172, 101],
            extruded_spectrum_ghost_alpha=0.16,
        )
    custom = build_normalized_custom_snapshot(mode, current)
    preserved = deepcopy(custom)
    sibling = next(other for other in _MODES if other != mode)
    sibling_values = {key: deepcopy(current[key]) for key in _owned(sibling)}
    for index, preset in enumerate(get_presets(mode)):
        if preset.is_custom:
            continue
        current = apply_preset_to_config(mode, index, current)
        current[f"preset_{mode}"] = index
        assert {key: current[key] for key in sibling_values} == sibling_values
        current = restore_visualizer_snapshot(mode, current, custom)
        assert current is not None
        current[f"preset_{mode}"] = get_custom_preset_index(mode)
        activation = resolve_visualizer_activation_payload(current)
        assert activation.is_custom
        assert {key: activation.resolved_config[key] for key in _owned(mode)} == {
            key: preserved[key] for key in _owned(mode)
        }
        assert custom == preserved


@pytest.mark.parametrize("mode", _MODES)
def test_each_3d_mode_owns_the_smoothing_values_consumed_by_the_shared_frame_runtime(mode):
    keys = (f"{mode}_visual_smoothing_enabled", f"{mode}_visual_smoothing")
    assert all(key in _BASE for key in keys), "Consumed smoothing must have a 3D-owned canonical namespace"
    config = deepcopy(_BASE)
    config.update({
        "mode": mode, f"preset_{mode}": get_custom_preset_index(mode),
        keys[0]: False, keys[1]: 0.17,
        "preset_spectrum": get_custom_preset_index("spectrum"),
        "spectrum_visual_smoothing_enabled": True, "spectrum_visual_smoothing": 0.91,
    })
    activation = resolve_visualizer_activation_payload(config)
    projected = resolve_mode_source_config(mode, activation.resolved_config)
    state = SimpleNamespace()
    apply_logical_vis_mode_kwargs(state, projected)
    # These exact fields are consumed by _capture_spectrum_family; checking
    # only newly added UI/default keys would miss a missing projection caller.
    assert state._spectrum_visual_smoothing_enabled is False
    assert state._spectrum_visual_smoothing == pytest.approx(0.17)


@pytest.mark.parametrize("mode", _MODES)
def test_persisted_startup_promotes_missing_owned_temporal_and_profile_keys_before_default_fill(mode, tmp_path, qt_app):
    from core.settings.json_store import determine_storage_path
    from core.settings.settings_manager import SettingsManager
    app = "Owned3DProfile"
    path = determine_storage_path(app, base_dir=tmp_path)
    path.parent.mkdir(parents=True)
    # The last synthetic Spectrum lender deliberately differs from the first:
    # startup must promote the selected recipe rather than silently choosing slot zero.
    source_index = get_custom_preset_index("spectrum") - 1
    legacy = {"mode": mode, "preset_spectrum": source_index,
              f"preset_{mode}": get_custom_preset_index(mode),
              f"{mode}_visual_smoothing": 0.23}
    # Independent expected recipe: a wrong first-slot selection must not poison both sides of the comparison.
    expected = normalize_visualizer_mode_payload("spectrum", _raw("spectrum", source_index))
    path.write_text(json.dumps({"version": 2, "snapshot": {
        "widgets": {"spotify_visualizer": legacy}}}), encoding="utf-8")
    manager = SettingsManager(application=app, storage_base_dir=tmp_path)
    current = thaw(manager.get("widgets.spotify_visualizer"))
    for suffix in ("bar_count", "audio_block_size", "shape_nodes", "visual_smoothing_enabled"):
        assert current[f"{mode}_{suffix}"] == expected[f"spectrum_{suffix}"]
    assert current[f"{mode}_visual_smoothing"] == pytest.approx(0.23)
    assert current[f"{mode}_solid_bar_hysteresis_enabled"] == (expected["spectrum_render_mode"] == "bars")
    owned = {key: deepcopy(current[key]) for key in _owned(mode)}
    current.update(preset_spectrum=get_custom_preset_index("spectrum"),
                   spectrum_render_mode="segment", spectrum_visual_smoothing=0.99,
                   spectrum_bar_count=61)
    manager.set("widgets.spotify_visualizer", current)
    assert manager.flush()
    # Force disk reload before constructing another production manager.
    manager._settings.load()
    reopened = SettingsManager(application=app, storage_base_dir=tmp_path)
    assert {key: reopened.get("widgets.spotify_visualizer")[key] for key in owned} == owned


@pytest.mark.parametrize("mode", _MODES)
def test_missing_custom_stabilization_preserves_segmented_spectrum_once(mode):
    from core.settings.visualizer_settings_contract import migrate_profile_lender_owned_settings
    source = {"preset_spectrum": get_custom_preset_index("spectrum"),
              "spectrum_render_mode": "segment", "spectrum_visual_smoothing_enabled": False,
              "spectrum_visual_smoothing": 0.82}
    migrated = migrate_profile_lender_owned_settings(source)
    assert migrated[f"{mode}_solid_bar_hysteresis_enabled"] is False
    assert migrated[f"{mode}_visual_smoothing_enabled"] is False
    assert migrated[f"{mode}_visual_smoothing"] == pytest.approx(0.82)
    migrated["spectrum_render_mode"] = "bars"
    assert migrate_profile_lender_owned_settings(migrated)[f"{mode}_solid_bar_hysteresis_enabled"] is False


@pytest.mark.parametrize("mode", _MODES)
def test_replay_real_capture_consumes_owned_temporal_state_and_engine_shape(mode, monkeypatch, qt_app):
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_frame import FeatureClip
    from tests.test_visualizer_replay_real_scale import _frame
    from widgets.spotify_visualizer.spectrum_frame_runtime import SpectrumFrameRuntime
    from tools.visualizer_replay.engine import ReplayBeatEngine
    calls = []
    original = SpectrumFrameRuntime.resolve
    def observe(runtime, bars, **kwargs):
        calls.append(kwargs)
        return original(runtime, bars, **kwargs)
    monkeypatch.setattr(SpectrumFrameRuntime, "resolve", observe)
    shapes = []
    shape_method = ReplayBeatEngine.set_spectrum_shape_nodes
    def shape(engine, nodes):
        shapes.append(deepcopy(nodes))
        return shape_method(engine, nodes)
    monkeypatch.setattr(ReplayBeatEngine, "set_spectrum_shape_nodes", shape)
    config = deepcopy(_BASE)
    config.update({"mode": mode, f"preset_{mode}": get_custom_preset_index(mode),
                   f"{mode}_visual_smoothing_enabled": False,
                   f"{mode}_visual_smoothing": 0.17,
                   f"{mode}_solid_bar_hysteresis_enabled": False,
                   f"{mode}_shape_nodes": [[0, 0.2], [1, 0.8]],
                   "spectrum_visual_smoothing_enabled": True, "spectrum_visual_smoothing": 0.94,
                   "spectrum_render_mode": "bars", "spectrum_ghosting_enabled": True,
                   "spectrum_shape_nodes": [[0, 0.9], [1, 0.1]]})
    clip = FeatureClip("owned_3d_temporal", tuple(_frame(index, loudness=9.0, presence=1.0) for index in range(3)))
    result = replay_clip(clip, mode, settings=config)
    assert len(result["logical_series"]) == 3
    assert calls and all(not call["smoothing_enabled"] and not call["single_piece"]
                         and call["smoothing_strength"] == pytest.approx(0.17) for call in calls)
    assert shapes == [config[f"{mode}_shape_nodes"]]
    if mode == "shockwave_grid":
        assert all(call["ghosting_enabled"] is False for call in calls)


def test_recorder_applies_source_projection_before_its_engine_configuration(monkeypatch, qt_app):
    from tools.visualizer_replay import record
    from widgets.spotify_visualizer import source_config_applier
    # Own the copied-profile boundary too: no operator files or themes are copied by this test.
    @contextmanager
    def test_profile(_purpose):
        yield SimpleNamespace(get=lambda _: deepcopy(_BASE), flush=lambda timeout=0.0: True)
    monkeypatch.setattr("tools.profile_copy.copied_settings_manager", test_profile)
    projected = []
    original = source_config_applier.resolve_mode_source_config
    expected_nodes = [[0.0, 0.13], [1.0, 0.71]]
    def observe(mode, values):
        projected.append(mode)
        resolved = original(mode, values)
        resolved["spectrum_shape_nodes"] = expected_nodes
        return resolved
    monkeypatch.setattr(source_config_applier, "resolve_mode_source_config", observe)
    controller, engine = record._configured_engine()
    try:
        assert projected == ["sphere"]
        # The injected Spectrum nodes must not be applied by a Sphere recorder.
        assert engine._audio_worker._spectrum_shaping_enabled is False
        assert engine._audio_worker._spectrum_shape_nodes is None
    finally:
        record._close_configured_engine(controller, engine)


