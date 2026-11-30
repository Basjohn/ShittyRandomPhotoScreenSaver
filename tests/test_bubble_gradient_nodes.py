"""Production two-node input, persistence, recipe isolation and Settings gesture undo."""
import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.models import SpotifyVisualizerSettings
from core.settings.visualizer_settings_snapshot import normalize_visualizer_mode_payload
from tests.test_bubble_spec_ui import body
from ui.settings_undo import SettingsUndo
from ui.tabs.media.bubble_settings_binding import collect_bubble_mode_settings, load_bubble_mode_settings


def test_custom_nodes_roundtrip_model_snapshot_import_and_runtime_projection():
    from core.gradient_geometry import project_linear_gradient
    from types import SimpleNamespace
    points = [.12, .77, .83, .21]
    config = {'bubble_gradient_direction': 'custom', 'bubble_gradient_endpoints': points,
              'bubble_gradient_semantics_version': 2}
    model = SpotifyVisualizerSettings.from_mapping(config, apply_preset_overlay=False)
    assert model.bubble_gradient_direction == 'custom'
    assert model.bubble_gradient_endpoints == points
    saved = model.to_dict()
    reloaded = SpotifyVisualizerSettings.from_mapping(saved, apply_preset_overlay=False)
    assert reloaded.bubble_gradient_endpoints == points
    normalized = normalize_visualizer_mode_payload('bubble', config)
    assert normalized['bubble_gradient_endpoints'] == points
    assert normalize_visualizer_mode_payload('bubble', normalized) == normalized
    from rendering.quick.visualizer.implementations import bubble as bubble_module
    from core.settings.bubble_gradient_semantics import project_bubble_gradient
    with pytest.raises(ValueError, match='endpoint projection'):
        project_bubble_gradient('custom')
    for aspect in (.5, 2., 4.):
        assert bubble_module._gradient_values(config, SimpleNamespace(aspect_ratio=aspect)) == (
            *project_linear_gradient(points, aspect), 0.)


@pytest.mark.parametrize('value', (None, [0., 0., 0., 0.], [1., 2.], [float('nan'), 0., 1., 1.]))
def test_bad_nodes_use_the_single_canonical_default(value):
    model = SpotifyVisualizerSettings.from_mapping({'bubble_gradient_endpoints': value}, apply_preset_overlay=False)
    assert model.bubble_gradient_endpoints == require_canonical_default('widgets.spotify_visualizer.bubble_gradient_endpoints')


@pytest.mark.qt
def test_recipe_switch_and_hydration_preserve_latent_custom_nodes_without_undo(body):
    tab, _manager, config = body
    points = [.1, .7, .6, .2]
    owner = SettingsUndo(tab)
    for direction in ('custom', 'left', 'center_out_reverse', 'custom'):
        load_bubble_mode_settings(tab, {**config, 'bubble_gradient_direction': direction,
                                      'bubble_gradient_semantics_version': 2,
                                      'bubble_gradient_endpoints': points})
        values = collect_bubble_mode_settings(tab)
        assert values['bubble_gradient_endpoints'] == points
        assert values['bubble_gradient_direction'] == direction
        assert not owner.can_undo


