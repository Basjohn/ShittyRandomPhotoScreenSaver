"""Frozen reactivity settings and explicitly declared production setting edges."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from typing import Any
from pathlib import Path

@dataclass(frozen=True, slots=True)
class ColourAlpha:
    """A named proof edge replaces only alpha; the selected fixture owns RGB."""
    alpha: int


@dataclass(frozen=True, slots=True)
class TerrainOrigin:
    """Finite interpretation of the selected static Neon terrain, never a replacement grid."""
    policy: str

    def __post_init__(self) -> None:
        if type(self.policy) is not str or self.policy not in ('stored', 'whole'):
            raise ValueError('terrain origin policy must be stored or whole')


from tools.visualizer_replay.pairwise_sets import (ES_LEVELS as _ES_LEVELS, NEON_LEVELS as _NEON_LEVELS,  # noqa: E402
                                                    es_drawn as _es_drawn, es_name, neon_name, pairs_of,
                                                    pairwise_rows, uncovered_pairs)


def _es_edges(full: bool = False) -> dict[str, dict]:
    """The Extruded Spectrum branch runs: a pairwise covering set of its five switches (smooth edges, bar fill,
    reflection, ghost, cast shadow) over the classes that draw something; ``full`` is all 40 classes, kept only to prove
    every one is reachable from settings. Finite predicate representatives, not an arbitrary setting parser."""
    from tools.visualizer_replay.pairwise_sets import es_rows

    edges = {}
    for smooth, bars, reflection, ghost, shadow in es_rows(full):
        name = es_name((smooth, bars, reflection, ghost, shadow))
        edge = {'extruded_spectrum_smooth_edges': smooth,
                'extruded_spectrum_bar_fill_color': ColourAlpha({'opaque': 255, 'translucent': 128, 'none': 0}[bars]),
                'extruded_spectrum_reflection': 1.0 if reflection else 0.0,
                'extruded_spectrum_ghosting_enabled': ghost,
                'extruded_spectrum_ghost_alpha': 1.0 if ghost else 0.0,
                'extruded_spectrum_shadow_enabled': shadow,
                'extruded_spectrum_shadow_strength': 1.0 if shadow else 0.0}
        if bars == 'none':
            edge.update(extruded_spectrum_colouring='Bar Colours', extruded_spectrum_bar_border_opacity=0.0)
        edges[name] = edge
    return edges


def _neon_edges(full: bool = False) -> dict[str, dict]:
    """The Neon Lake branch runs: a pairwise covering set of its eight switches; ``full`` is the whole product of 384,
    kept only to prove every program variant is reachable from settings. Finite representatives; origin interpretation
    never replaces or grows the selected grid."""
    from rendering.gl_programs.neon_lake_basin_options import BASIN_SURFACE_STYLES
    from tools.visualizer_replay.pairwise_sets import neon_rows

    styles = {marks: next(name for name, bits in BASIN_SURFACE_STYLES.items() if bool(bits & 2) == marks)
              for marks in (False, True)}
    edges = {}
    for glow, sky, celestial, marks, lines, reflection, origin, rain in neon_rows(full):
        name = neon_name((glow, sky, celestial, marks, lines, reflection, origin, rain))
        edges[name] = {'shockwave_grid_glow': 1.0 if glow else 0.0,
                       'shockwave_grid_sky_enabled': sky, 'shockwave_grid_sun_enabled': celestial != 'off',
                       'shockwave_grid_sun_rays_enabled': celestial == 'rays',
                       'shockwave_grid_sun_rays_strength': 1.0 if celestial == 'rays' else 0.0,
                       'shockwave_grid_wire_display': styles[marks],
                       'shockwave_grid_water_lines': 1.0 if lines else 0.0,
                       'shockwave_grid_water_reflection': 1.0 if reflection else 0.0,
                       'shockwave_grid_rain': 0.6 if rain else 0.0,
                       'shockwave_grid_terrain': TerrainOrigin(origin)}
    return edges


# A fixed branch declaration, not a general-purpose setting override interface.
SETTING_EDGES = {'bubble': {':bubble_particle_glow_brightness=4': {'bubble_particle_glow_brightness': 4.0}},
                 'oscilloscope': {':osc_glow=0': {'osc_glow': 0.0}}, 'extruded_spectrum': _es_edges(),
                 'extruded_bubble': {':eb_deep_light': {'extruded_bubble_light_type': 'Deep Light'}},
                 'waveform_ribbon': {':waveform_key_shadow': {
                     'waveform_ribbon_key_enabled': True, 'waveform_ribbon_key_light': 4.0,
                     'waveform_ribbon_key_shadow': 0.9, 'waveform_ribbon_floor_style': 'Mirror'}},
                 'shockwave_grid': _neon_edges()}


def load_settings_fixture(path: Path, mode: str) -> dict:
    """Read a frozen acceptance fixture, refusing the wrong mode or malformed contents."""
    from tools.visualizer_replay import reactivity_store as rs

    document = json.loads(Path(path).read_text(encoding='utf-8'))
    if document.get('mode') != mode or document.get('acceptance_fixture', {}).get('tier') != rs.tier(mode):
        raise ValueError(f'{path}: fixture mode or tier does not match {mode}')
    values = document.get('snapshot', {}).get('widgets', {}).get('spotify_visualizer')
    if not isinstance(values, dict) or not values:
        raise ValueError(f'{path}: missing visualizer settings')
    # A stored-section fixture is loaded input: migrated here, once, as a stored profile is (proposal 5).
    from core.settings.visualizer_migrations import migrate_visualizer_section
    return migrate_visualizer_section(values)


def _validate_edge(mode: str, edge: dict, *, settings: dict | None = None) -> dict:
    from core.settings.visualizer_mode_settings import Choice, Colour, Slider, Toggle, require_mode_settings

    controls = {control.key: control for control in require_mode_settings(mode).controls if hasattr(control, 'key')}
    projected = {}
    for key, value in edge.items():
        if isinstance(value, TerrainOrigin):
            projected[key] = _terrain_origin_edge(mode, key, value, settings)
            continue
        control = controls.get(key)
        if isinstance(control, Colour) and isinstance(value, ColourAlpha):
            if not control.alpha or type(value.alpha) is not int or not 0 <= value.alpha <= 255:
                raise ValueError(f'{mode}: invalid alpha edge for {key}')
            original = None if settings is None else settings.get(key)
            if (not isinstance(original, (list, tuple)) or len(original) != 4
                    or any(type(channel) is not int or not 0 <= channel <= 255 for channel in original)):
                raise ValueError(f'{mode}: alpha edge needs the selected fixture RGBA for {key}')
            value = [*original[:3], value.alpha]
        elif isinstance(control, Toggle):
            if type(value) is not bool:
                raise ValueError(f'{mode}: invalid toggle edge for {key}')
        elif isinstance(control, Choice):
            if (control.indexed and (type(value) is not int or not 0 <= value < len(control.choices))
                    or not control.indexed and value not in control.choices):
                raise ValueError(f'{mode}: invalid choice edge for {key}')
        elif isinstance(control, Slider):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f'{mode}: invalid edge value for {key}')
        else:
            raise ValueError(f'{mode}: unknown or unsupported edge control {key!r}')
        if control.admit(value, value) != value:
            raise ValueError(f'{mode}: edge value for {key} is changed by admission')
        projected[key] = value
    return projected


def _terrain_origin_edge(mode: str, key: str, edge: TerrainOrigin, settings: dict | None) -> dict:
    """The one supported Custom edge, validated strictly before the product's repairing admission hook."""
    from copy import deepcopy
    from importlib import import_module
    from core.settings.visualizer_mode_settings import Custom, require_mode_settings
    from rendering.gl_programs.heightfield import heightfield_origin, normalize_heightfield

    if mode != 'shockwave_grid' or key != 'shockwave_grid_terrain' or settings is None:
        raise ValueError('terrain origin edge requires the selected Neon terrain')
    original = settings.get(key)
    candidate = normalize_heightfield(original)  # malformed proof input never reaches repair/fallback
    if candidate != original:
        raise ValueError('terrain origin edge requires canonical authored terrain')
    if edge.policy == 'stored' and heightfield_origin(candidate) == (0, 0, candidate['size'] - 1):
        raise ValueError('stored terrain origin requires an extended authored fixture')
    if edge.policy == 'whole':
        candidate.pop('origin', None)
    candidate = normalize_heightfield(candidate)
    owners = [entry for entry in require_mode_settings(mode).entries
              if isinstance(entry, Custom) and entry.keys == (key,) and entry.admit]
    if len(owners) != 1:
        raise ValueError('terrain origin edge has no unique spec-owned Custom admission')
    module, separator, name = owners[0].admit.partition(':')
    if not separator:
        raise ValueError('terrain origin edge has no valid Custom admission hook')
    admitted = getattr(import_module(module), name)(key, deepcopy(candidate), deepcopy(candidate))
    if normalize_heightfield(admitted) != candidate:
        raise ValueError('terrain origin edge is changed by Custom admission')
    return candidate


@dataclass(frozen=True, slots=True)
class AcceptancePresentation:
    """A concrete diagnostic tier, separate from logical Visualizer settings."""
    mode: str
    scene3d_detail: str

    def __post_init__(self) -> None:
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
        get_visualizer_mode_descriptor(self.mode)
        if self.scene3d_detail not in SCENE3D_DETAIL_TIERS:
            raise ValueError(f'unknown 3D Detail tier {self.scene3d_detail!r}')

    def parameters(self, model: Any, mode: str) -> dict:
        if mode != self.mode:
            raise ValueError(f'acceptance presentation for {self.mode} cannot configure {mode}')
        return {**model.kwargs(), 'scene3d_detail': self.scene3d_detail}


@dataclass(frozen=True, slots=True)
class AcceptanceConfiguration:
    visualizer: dict
    presentation: AcceptancePresentation

    def provenance(self) -> dict:
        return {'visualizer': dict(self.visualizer), 'presentation': asdict(self.presentation)}

    def settings_model(self) -> Any:
        """What an activation of the presentation's mode draws from these settings (the production owner's
        ``VisualizerSettings``: the shared model, the mode's model and its lenders', the keys it borrows)."""
        from core.settings.models.visualizer import VisualizerSettings, activation_modes

        return VisualizerSettings.from_mapping(self.visualizer, apply_preset_overlay=False, resolve_preset_indices=False,
                                               modes=activation_modes(self.presentation.mode))


def _acceptance_presentation(mode: str, run_key: str | None) -> AcceptancePresentation:
    from core.settings.scene3d_quality import resolve_visualizer_tier, scene3d_entry_key
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    from tools.visualizer_replay import reactivity_store as rs
    requested = run_key[len(rs.TIER_RUN):] if run_key and run_key.startswith(rs.TIER_RUN) else rs.CANONICAL_DETAIL
    if requested not in SCENE3D_DETAIL_TIERS:
        raise ValueError(f'unknown 3D Detail tier {requested!r}')
    if requested != rs.CANONICAL_DETAIL:
        raise ValueError(f'acceptance quality is {rs.CANONICAL_DETAIL}; {requested} is outside the proof scope')
    # Use the production section resolver with every applicable level explicit;
    # no Auto, desktop settings or detected GPU can choose acceptance quality.
    section = {'detail': requested, 'visualizers_detail': requested, scene3d_entry_key(mode): requested}
    resolved = resolve_visualizer_tier(section, mode, gpu=None)
    if resolved != requested:
        raise ValueError(f'{mode}: scene3d resolver changed acceptance tier {requested!r} to {resolved!r}')
    return AcceptancePresentation(mode, resolved)


#: The run that moves every control of a mode (``owner_render_parity.VARIANTS['b']``).
GENERATED_RUN = ':b'
#: The Visualizer keys every mode read on 20 Dec 2026, when the stored runs were admitted. Never rewritten.
ADMITTED_SETTINGS_KEYS = Path(__file__).resolve().parents[2] / 'tools/baselines/reactivity/settings_keys_20261220.json'


def admitted_settings_keys(mode: str) -> set[str]:
    return set(json.loads(ADMITTED_SETTINGS_KEYS.read_text(encoding='utf-8'))['modes'][mode])


def acceptance_settings(mode: str, run_key: str | None, fixture_settings: dict | None) -> dict:
    from core.settings.visualizer_mode_registry import filter_mode_read_settings
    from core.settings.visualizer_presets import get_custom_preset_index
    from tools.visualizer_replay import reactivity_store as rs

    if fixture_settings is None:
        from tools.visualizer_replay import owner_render_parity as parity
        settings = dict(parity.section_settings(mode, rs.CODE_VARIANT))
    else:
        settings = dict(fixture_settings)
    _acceptance_presentation(mode, run_key)  # validate the separately owned tier run
    if not (run_key and run_key.startswith(rs.TIER_RUN)):
        if run_key:
            edge = SETTING_EDGES.get(mode, {}).get(run_key)
            if edge is not None:
                settings.update(_validate_edge(mode, edge, settings=settings))
            else:
                from tools import conventions_identity
                runs = dict(conventions_identity.mode_runs(mode, True))
                if run_key not in runs:
                    raise ValueError(f'unknown acceptance sentinel {run_key!r}')
                base = runs['']
                moved = {key: value for key, value in runs[run_key].items() if base.get(key) != value}
                if run_key == GENERATED_RUN:
                    # Every control moved, but only those there when the run was admitted: a newer one stays off and gets
                    # a sentinel of its own (Fast_Reactivity_Baselines.md 11.2).
                    newer = set(filter_mode_read_settings(mode, moved)) - admitted_settings_keys(mode)
                    moved = {key: value for key, value in moved.items() if key not in newer}
                settings.update(moved)
    settings.pop('scene3d_detail', None)  # retired Visualizer key is never a logical acceptance input
    # A proof selects its mode explicitly. Frozen authoring state may disable it;
    # leaving that map intact lets the real binding substitute another mode.
    settings['mode'] = mode
    if 'mode_activation' in settings:
        activation = settings['mode_activation']
        if not isinstance(activation, dict):
            raise ValueError(f'{mode}: acceptance mode_activation must be a mapping')
        settings['mode_activation'] = {**activation, mode: True}
    settings[f'preset_{mode}'] = get_custom_preset_index(mode)
    return settings


def acceptance_configuration(mode: str, run_key: str | None, fixture_settings: dict | None) -> AcceptanceConfiguration:
    return AcceptanceConfiguration(acceptance_settings(mode, run_key, fixture_settings),
                                   _acceptance_presentation(mode, run_key))


def resolved_configuration(mode: str, run: str = '') -> AcceptanceConfiguration:
    """One frozen logical activation and its explicit presentation-tier fact."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay import reactivity_store as rs
    path = rs.fixture(mode)
    fixture = load_settings_fixture(path, mode) if path is not None else None
    selected = acceptance_configuration(mode, run, fixture)
    resolved = resolve_visualizer_activation_payload(selected.visualizer, mode=mode).resolved_config
    edge = SETTING_EDGES.get(mode, {}).get(run)
    if edge is not None and any(resolved.get(key) != value for key, value in
                                _validate_edge(mode, edge, settings=selected.visualizer).items()):
        raise ValueError(f'{mode}: resolved activation changed declared edge {run}')
    return AcceptanceConfiguration(dict(resolved), selected.presentation)


def resolved_settings(mode: str, run: str = '') -> dict:
    """Logical settings only; presentation is owned by resolved_configuration."""
    return resolved_configuration(mode, run).visualizer


def projected_presentation(configuration: AcceptanceConfiguration):
    """Apply a resolved acceptance configuration at the real frame-parameter boundary.

    No owner, cadence, Qt application or renderer starts. The explicit quality
    fact replaces initialization defaults before any parameter is inspected.
    """
    from types import SimpleNamespace
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.presentation_state import VisualizerPresentationState, install_default_presentation_state
    from widgets.spotify_visualizer.source_config_applier import resolve_mode_source_config

    mode = configuration.presentation.mode
    state = VisualizerPresentationState(SimpleNamespace(mode_id=mode))
    install_default_presentation_state(state)
    model = configuration.settings_model()
    kwargs = resolve_mode_source_config(mode, configuration.presentation.parameters(model, mode))
    apply_presentation_vis_mode_kwargs(state, kwargs)
    return state


def projected_capture_host(configuration: AcceptanceConfiguration):
    """The production logical/presentation appliers without ticking or creating a mode owner.

    This host supplies the existing frame-capture helpers; it contains configuration only, never invented bars,
    peaks or timing. Actual record/draw eligibility still belongs to a production-owner material run.
    """
    from types import SimpleNamespace
    from widgets.spotify_visualizer.config_applier import apply_logical_vis_mode_kwargs
    from widgets.spotify_visualizer.source_config_applier import resolve_mode_source_config

    mode = configuration.presentation.mode
    model = configuration.settings_model()
    kwargs = resolve_mode_source_config(mode, configuration.presentation.parameters(model, mode))
    host = SimpleNamespace(presentation_config_host=projected_presentation(configuration),
                           _bar_count=model.resolve_bar_count(mode))
    apply_logical_vis_mode_kwargs(host, kwargs)
    return host


def projected_waveform_configuration(configuration: AcceptanceConfiguration):
    """Compile Waveform through its actual capture reads, without advancing its logical clock."""
    from core.settings.visualizer_mode_settings import require_mode_settings
    from widgets.spotify_visualizer.waveform_ribbon_capture import _reads
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime
    from widgets.spotify_visualizer.waveform_ribbon_parameters import detached

    if configuration.presentation.mode != 'waveform_ribbon':
        raise ValueError('Waveform projection requires its own presentation')
    host = projected_capture_host(configuration)
    reads, configuration_keys, _camera_keys = _reads(require_mode_settings('waveform_ribbon'))
    values = {key: getattr(host if logical else host.presentation_config_host, attribute)
              for key, logical, attribute in reads if key in configuration_keys}
    if any(detached(values[key]) != detached(configuration.visualizer[key]) for key in configuration_keys):
        raise ValueError('Waveform capture changed resolved configuration')
    runtime = WaveformRibbonFrameRuntime()
    try:
        compiled = runtime.configure(values)
        if compiled is None:
            raise ValueError('Waveform compiler did not admit configuration')
        return compiled
    finally:
        runtime.retire()
