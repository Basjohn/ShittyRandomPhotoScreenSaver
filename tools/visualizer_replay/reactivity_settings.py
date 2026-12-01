"""Frozen reactivity settings and explicitly declared production setting edges."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from typing import Any
from pathlib import Path

# A fixed branch declaration, not a general-purpose setting override interface.
SETTING_EDGES = {'oscilloscope': {':osc_glow=0': {'osc_glow': 0.0}}}


def load_settings_fixture(path: Path, mode: str) -> dict:
    """Read a frozen acceptance fixture, refusing the wrong mode or malformed contents."""
    from tools.visualizer_replay import reactivity_store as rs

    document = json.loads(Path(path).read_text(encoding='utf-8'))
    if document.get('mode') != mode or document.get('acceptance_fixture', {}).get('tier') != rs.tier(mode):
        raise ValueError(f'{path}: fixture mode or tier does not match {mode}')
    values = document.get('snapshot', {}).get('widgets', {}).get('spotify_visualizer')
    if not isinstance(values, dict) or not values:
        raise ValueError(f'{path}: missing visualizer settings')
    return dict(values)


def _validate_edge(mode: str, edge: dict) -> dict:
    from core.settings.visualizer_mode_settings import Slider, require_mode_settings

    controls = {control.key: control for control in require_mode_settings(mode).controls if hasattr(control, 'key')}
    for key, value in edge.items():
        control = controls.get(key)
        if not isinstance(control, Slider):
            raise ValueError(f'{mode}: unknown or unsupported edge control {key!r}')
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f'{mode}: invalid edge value for {key}')
        if control.admit(value, value) != value:
            raise ValueError(f'{mode}: edge value for {key} is changed by admission')
    return dict(edge)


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
        return {**asdict(model), 'scene3d_detail': self.scene3d_detail}


@dataclass(frozen=True, slots=True)
class AcceptanceConfiguration:
    visualizer: dict
    presentation: AcceptancePresentation

    def provenance(self) -> dict:
        return {'visualizer': dict(self.visualizer), 'presentation': asdict(self.presentation)}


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


def acceptance_settings(mode: str, run_key: str | None, fixture_settings: dict | None) -> dict:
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
                settings.update(_validate_edge(mode, edge))
            else:
                from tools import conventions_identity
                runs = dict(conventions_identity.mode_runs(mode, True))
                if run_key not in runs:
                    raise ValueError(f'unknown acceptance sentinel {run_key!r}')
                base = runs['']
                settings.update({key: value for key, value in runs[run_key].items() if base.get(key) != value})
    settings.pop('scene3d_detail', None)  # retired Visualizer key is never a logical acceptance input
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
    if edge is not None and any(resolved.get(key) != value for key, value in _validate_edge(mode, edge).items()):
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
    from core.settings.models import SpotifyVisualizerSettings
    from widgets.spotify_visualizer.config_applier import apply_presentation_vis_mode_kwargs
    from widgets.spotify_visualizer.presentation_state import VisualizerPresentationState, install_default_presentation_state
    from widgets.spotify_visualizer.source_config_applier import resolve_mode_source_config

    mode = configuration.presentation.mode
    state = VisualizerPresentationState(SimpleNamespace(mode_id=mode))
    install_default_presentation_state(state)
    model = SpotifyVisualizerSettings.from_mapping(configuration.visualizer, apply_preset_overlay=False,
                                                   resolve_preset_indices=False)
    kwargs = resolve_mode_source_config(mode, configuration.presentation.parameters(model, mode))
    apply_presentation_vis_mode_kwargs(state, kwargs)
    return state
