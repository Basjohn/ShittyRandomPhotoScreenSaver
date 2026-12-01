"""Filter reproduction metrics distinguish rise/fall dynamics and uncaptured reversals; no authored-value pins."""
import math

import pytest

from tools.visualizer_replay.spectrum_filter_diagnostic import metrics


def _rows(targets, tau=.025, dt=.01):
    shown = targets[0]
    rows = []
    for index, target in enumerate(targets):
        if index:
            shown += (target - shown) * (1 - math.exp(-dt / tau))
        rows.append({'ts': 1 + index * dt, 'target': [target], 'display': [shown],
                     'playing': True, 'ready': True, 'first_frame': index == 0})
    return rows


def test_fit_recovers_both_directional_constants_without_conflating_them_with_event_latency():
    result = metrics(_rows([0] * 3 + [1] * 15 + [0] * 15))
    for direction in ('rise', 'fall'):
        tau = result['effective_tau'][direction]
        assert tau['count'] > 0 and tau['median_ms'] == pytest.approx(25)
        assert tau['derived_t50_ms'] == pytest.approx(25 * math.log(2))
        assert tau['derived_t90_ms'] == pytest.approx(25 * math.log(10))
    assert result['variation_display_over_target'] < 1


def test_unfollowed_short_reversals_are_censored_instead_of_reported_as_zero_delay():
    rows = _rows([.2, .8, .2, .8, .2, .8, .2])
    for row in rows:
        row['display'] = [.2]
    result = metrics(rows)
    assert result['target_reversals'] > 0 and result['display_reversals'] == 0
    assert result['resolved_reversal_delay']['count'] == 0
    assert result['resolved_reversal_delay']['median_ms'] is None
    assert result['censored_reversals'] == result['target_reversals']


def test_reset_idle_and_unready_rows_do_not_fit_a_fake_filter_constant():
    rows = _rows([0, 1, 0, 1])
    rows[1]['first_frame'] = True
    rows[2]['ready'] = False
    rows[3]['playing'] = False
    result = metrics(rows)
    assert result['stable_steps'] == 0
    assert all(value['count'] == 0 for value in result['effective_tau'].values())


def test_solid_piece_output_is_not_misidentified_as_the_one_pole_stage():
    rows = _rows([0, 1, 0, 1])
    for row in rows:
        row['single_piece'] = True
    assert all('unavailable' in value for value in metrics(rows)['effective_tau'].values())


def test_reversal_direction_threshold_does_not_scale_with_target_amplitude():
    rows = _rows([.5, .5, .5001, .5])
    rows[2]['display'] = [.50001]
    rows[3]['display'] = [.500005]
    result = metrics(rows)
    assert result['reversal_delay_by_direction']['fall']['count'] == 1
    assert result['reversal_delay_by_direction']['fall']['median_ms'] == 0


def test_tiny_countermove_does_not_cancel_a_pending_direction_follow():
    rows = _rows([.5, .5, .6, .5, .5000001, .5])
    for row in rows:
        row['display'] = [.55]
    rows[5]['display'] = [.54]
    result = metrics(rows)['reversal_delay_by_direction']['fall']
    assert result['count'] == 1 and result['censored'] == 0
    assert result['median_ms'] == pytest.approx(20)


@pytest.mark.parametrize('invalid', ['playing', 'ready', 'first_frame'])
def test_previous_idle_unready_or_reset_interval_is_not_an_observed_filter_step(invalid):
    rows = _rows([0, 1, 0, 1])
    rows[1][invalid] = True if invalid == 'first_frame' else False
    assert metrics(rows)['stable_steps'] == 1
    assert metrics(rows)['target_reversals'] == 0


def test_activation_snapshot_retains_the_resolved_settings_and_author_file_identity(tmp_path):
    from types import SimpleNamespace
    from tools.visualizer_replay.spectrum_filter_diagnostic import activation_facts
    preset = tmp_path / 'preset.json'
    preset.write_text('{"diagnostic":"test-owned"}')
    payload = SimpleNamespace(mode='spectrum', preset_index=0, preset_name='test', is_custom=False,
                              preset_path=str(preset), resolved_config={'test_setting': .42})
    before = activation_facts(payload)
    assert before['resolved_settings'] == payload.resolved_config
    payload.resolved_config['test_setting'] = .43
    assert activation_facts(payload)['settings_sha256'] != before['settings_sha256']


def test_selected_window_warms_original_contiguous_prefix():
    from types import SimpleNamespace
    from tools.visualizer_replay.spectrum_filter_diagnostic import selected_prefix
    frames = [SimpleNamespace(timestamp_us=i * 1_000_000) for i in range(15)]
    assert selected_prefix(frames, 5, 12) == frames[:12]
    for start, end in [(-1, 2), (2, 2), (0, 16), (0, 12)]:
        with pytest.raises(ValueError):
            selected_prefix(frames, start, end)
    frames[4].timestamp_us = frames[3].timestamp_us
    with pytest.raises(ValueError, match='strictly increasing'):
        selected_prefix(frames, 5, 12)


def test_window_rejects_prefix_over_budget():
    from types import SimpleNamespace
    from tools.visualizer_replay.spectrum_filter_diagnostic import selected_prefix
    frames = [SimpleNamespace(timestamp_us=i * 1_000_000) for i in range(62)]
    with pytest.raises(ValueError, match='warm prefix'):
        selected_prefix(frames, 55, 62)


def test_unknown_or_nonlinear_filter_never_reports_pole_fit():
    rows = _rows([0, 1, 0, 1])
    for kind in ('unknown', 'shared_display_radius'):
        assert all('unavailable' in item for item in metrics(rows, filter_kind=kind)['effective_tau'].values())


def test_frozen_fixture_uses_custom_activation_despite_catalog_preset_changes(tmp_path, monkeypatch):
    import json
    from core.settings import visualizer_presets as presets
    from tools.visualizer_replay import native_record_identity as identity
    from tools.visualizer_replay.owner_worker_gate import activation_inputs

    # A valid non-default control is test-owned, not an assertion about an authored preset.
    path = tmp_path / 'fixture.json'
    values = {'spectrum_visual_smoothing_enabled': True, 'spectrum_visual_smoothing': .23}
    path.write_text(json.dumps({'mode': 'spectrum', 'acceptance_fixture': {'tier': 2},
                                'snapshot': {'widgets': {'spotify_visualizer': values}}}))
    settings = identity.acceptance_settings('spectrum', None, identity.load_settings_fixture(path, 'spectrum'))
    first = activation_inputs({'spotify_visualizer': settings}, 'spectrum')['resolved_activation']
    original = presets.apply_preset_to_config
    def changed_catalog(mode, index, config):
        if mode == 'spectrum' and index != presets.get_custom_preset_index(mode):
            config['spectrum_visual_smoothing'] = .91
        return original(mode, index, config)
    monkeypatch.setattr(presets, 'apply_preset_to_config', changed_catalog)
    second = activation_inputs({'spotify_visualizer': settings}, 'spectrum')['resolved_activation']
    assert first.is_custom and second.is_custom
    assert first.resolved_config['spectrum_visual_smoothing'] == values['spectrum_visual_smoothing']
    assert second.resolved_config['spectrum_visual_smoothing'] == values['spectrum_visual_smoothing']


def test_main_stdout_is_compact_and_detailed_summary_is_preserved(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from types import SimpleNamespace
    from tools import artifact_paths
    from tools.visualizer_replay import spectrum_filter_diagnostic as diagnostic

    monkeypatch.setattr(artifact_paths, 'evidence_arg', lambda value: tmp_path)
    monkeypatch.setitem(sys.modules, 'PySide6.QtWidgets',
                        SimpleNamespace(QApplication=SimpleNamespace(instance=lambda: object())))
    owner = {'filter_kind': 'shared_display_radius', 'filter_heights': [280], 'motion_spans_px': [100],
             'strengths': [.5], 'extra_calm': [0], 'native_drawn_inputs': 2,
             'variation_display_over_target': .8, 'second_difference_display_over_target': .7,
             'target_reversals': 2, 'display_reversals': 1,
             'reversal_delay_by_direction': {'rise': {'count': 1}, 'fall': {'count': 1}},
             'resolved_activation': {'settings_sha256': 'settings-hash', 'resolved_settings': {'large': 'secret-detail'}}}
    result = {'recording': 'take', 'recording_sha256': 'recording-hash', 'input_clip_sha256': 'clip-hash',
              'window': {'start_input': 1, 'end_input': 3}, 'inputs': 3, 'elapsed_s': 2,
              'settings_file_sha256': 'fixture-hash', 'source_targets_identical': True,
              'display_outputs_identical': False, 'source_sha256': {'large': 'source-detail'},
              'results': {'ordinary': owner, 'expanded': owner}}
    def fake_run(*args, **kwargs):
        (tmp_path / 'summary.json').write_text(json.dumps(result))
        return result
    monkeypatch.setattr(diagnostic, 'run', fake_run)
    assert diagnostic.main(['--recording', 'take', '--out', 'ignored']) == 0
    text = capsys.readouterr().out
    printed = json.loads(text)
    assert printed['out'] == str(tmp_path) and printed['window'] == result['window']
    assert printed['results']['ordinary']['settings_sha256'] == 'settings-hash'
    assert printed['results']['ordinary']['reversal_delay_by_direction'] == owner['reversal_delay_by_direction']
    assert 'secret-detail' not in text and 'source-detail' not in text
    assert json.loads((tmp_path / 'summary.json').read_text()) == result
