"""Response capture shares accepted L; only failed L spends one ordinary no-packing diagnostic replay."""
from pathlib import Path

import pytest

from tools.visualizer_replay import native_record_identity as identity
from tools.visualizer_replay.response_view import compare_views, ResponseView


def test_real_ordinary_response_capture_and_no_l_diagnostic_agree(qt_app, tmp_path, monkeypatch):
    import tools.expanded_visualizer_evidence as evidence
    import rendering.native.mode as mode_api

    clip = evidence.shipped_clip(0.2)
    monkeypatch.setattr(evidence, 'load_recording', lambda *_args: clip)
    end = len(clip.frames) - 2  # the loaded recording also has an unrequested suffix
    captured = identity.run('oscilloscope', recording='owned', seconds=0.2, acceptance=True,
                            collect_response=True, window=(2, end))
    assert captured['complete']

    def forbidden(*args, **kwargs):
        pytest.fail('response-only invoked an L packer/digest or renderer JSON serializer')

    with monkeypatch.context() as patch:
        for name in ('NativeBlocks', 'NativeDigests'):
            patch.setattr(identity, name, forbidden)
        for name in ('_card', '_settings'):
            patch.setattr(mode_api, name, forbidden)
        patch.setattr(evidence, 'frame_digest', forbidden)
        current = identity.run('oscilloscope', recording='owned', seconds=0.2, response_only=True,
                               window=(2, end), out=tmp_path)
    assert current['complete'] and 'digests' not in current
    assert compare_views(captured['response_view'], current['response_view'])['identical']
    assert current['inputs'] == end and current['response_view']['end_input'] == end


def test_missing_or_malformed_accepted_view_never_starts_replay(monkeypatch, tmp_path):
    monkeypatch.setattr(identity, 'run', lambda *a, **k: pytest.fail('unusable reference started a replay'))
    kwargs = dict(recording='take', seconds=1, run_key='', window=(4, 8), fixture=Path('fixture'),
                  controls=(), out=tmp_path)
    missing = identity._response_failure('bubble', None, **kwargs)
    assert not missing['available'] and 'no diagnostic replay' in missing['reason']
    bad = identity._response_failure('bubble', {'raw': 'forbidden'}, **kwargs)
    assert bad['refused'] and not bad['available']


def test_failure_replays_only_selected_material_and_filters_packing_controls(monkeypatch, tmp_path):
    view = ResponseView('bubble', 4, 8)
    for index in range(4, 8):
        view.add(index, {'drawn': False})
    accepted = view.entry()
    seen = []

    def run(mode, **kwargs):
        seen.append((mode, kwargs))
        assert kwargs == dict(recording='take', seconds=2, run_key=':branch', window=(4, 8),
            settings_file=Path('fixture'), controls=(('drop', 5),), response_only=True, out=tmp_path)
        return {'complete': True, 'response_view': accepted}

    monkeypatch.setattr(identity, 'run', run)
    result = identity._response_failure('bubble', accepted, recording='take', seconds=2, run_key=':branch',
        window=(4, 8), fixture=Path('fixture'), controls=(('drop', 5), ('block', 5)), out=tmp_path)
    assert len(seen) == 1 and result['available'] and result['identical']
    assert result['excluded_packing_controls'] == [['block', 5]]


@pytest.mark.parametrize('extra', [dict(delivery_only=True), dict(module_dir=Path('module')),
    dict(controls=(('block', 1),)), dict(deliveries=Path('delivery')), dict(expect={}), dict(variant='b')])
def test_response_only_refuses_ignored_selections_before_loading_recording(monkeypatch, extra):
    import tools.expanded_visualizer_evidence as evidence
    monkeypatch.setattr(evidence, 'load_recording', lambda *_: pytest.fail('invalid request reached audio'))
    with pytest.raises(ValueError):
        identity.run('bubble', recording='owned', response_only=True, **extra)


@pytest.mark.parametrize('extra', [['--store', 'compare'], ['--delivery-only'], ['--module-dir', 'other'],
                                  ['--control', 'block@1'], ['--dpr', '1']])
def test_response_cli_refuses_conflicting_selectors_before_replay(monkeypatch, extra):
    monkeypatch.setattr(identity, 'run', lambda *a, **k: pytest.fail('invalid selection started replay'))
    with pytest.raises(SystemExit) as error:
        identity.main(['--mode', 'bubble', '--recording', 'owned', '--response-only', '--out',
            str(identity.ROOT / '.artifacts/scratch/response_cli'), *extra])
    assert error.value.code == 2


def test_a_plain_run_refuses_a_settings_fixture_it_would_ignore(tmp_path):
    """A plain run takes the code variant's settings; a fixture there was silently dropped (19 Dec), so it refuses."""
    with pytest.raises(ValueError, match="settings-file"):
        identity.run("bubble", recording="take", seconds=2, settings_file=tmp_path / "fixture.json")
