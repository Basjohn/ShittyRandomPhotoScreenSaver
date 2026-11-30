import json

import pytest

from tools.visualizer_replay import reactivity_plan as plan


def test_inventory_is_one_mode_and_reports_unselected_material(monkeypatch):
    calls = []
    real = plan.rs.material

    def material(mode, manifest=None):
        calls.append(mode)
        return real(mode, manifest)

    monkeypatch.setattr(plan.rs, 'material', material)
    result = plan.describe_selection('sphere')
    assert set(calls) == {'sphere'}
    assert result['selected'] is None and result['estimate'] is None
    assert any(item['window'] and item['start_input'] is None for item in result['inventory'])
    assert result['coverage_blockers']['variants']
    assert not result['p_policy']['admitted']
    assert 'not checked' in result['preflight']


def test_selected_material_cost_unknown_without_store(tmp_path):
    result = plan.describe_selection('sphere', recording='nightsolong_acousticsoft1', store_dir=tmp_path)
    assert len(result['selected']) == 1 and result['selected'][0]['role'] == 'canonical'
    assert result['estimate']['total_s'] is None
    assert result['estimate']['runs'][0]['parts_s']['L'] is None


@pytest.mark.parametrize('kwargs', [
    {'window': 'missing'}, {'role': 'canonical'}, {'run': ':b'},
    {'stored': True, 'recording': 'nightsolong_acousticsoft1'},
    {'recording': 'not-a-recording'}, {'layers': ('L', 'L')},
])
def test_invalid_selector_refused(kwargs):
    with pytest.raises(ValueError):
        plan.describe_selection('sphere', **kwargs)


def test_cli_errors_and_json_inventory(capsys):
    assert plan.main(['--mode', 'sphere', '--window', 'missing']) == 2
    assert 'error' in json.loads(capsys.readouterr().err)
    assert plan.main(['--mode', 'sphere']) == 0
    assert json.loads(capsys.readouterr().out)['mode'] == 'sphere'


def test_inventory_does_not_open_native_or_replay(monkeypatch):
    import rendering.native

    def forbidden(*_args, **_kwargs):
        pytest.fail('planner attempted native loading or replay')

    monkeypatch.setattr(rendering.native, 'load', forbidden)
    monkeypatch.setattr(plan.rs, 'estimate', forbidden)
    plan.describe_selection('waveform_ribbon')


def test_selected_plan_never_reads_recording_content_or_starts_qt(monkeypatch, tmp_path):
    import subprocess
    import sys

    code = """
from pathlib import Path
real_open = Path.open
def checked_open(path, *args, **kwargs):
    if path.suffix == '.jsonl':
        raise AssertionError('planner opened audio recording content')
    return real_open(path, *args, **kwargs)
Path.open = checked_open
from tools.visualizer_replay.reactivity_plan import describe_selection
result = describe_selection('oscilloscope', recording='nightsolong_acousticsoft1', layers=('L', 'P'))
from PySide6.QtWidgets import QApplication
assert QApplication.instance() is None
import sys
assert 'tools.visualizer_replay.native_record_identity' not in sys.modules
assert 'tools.visualizer_replay.native_stream_player' not in sys.modules
assert len(result['selected']) == 1
"""
    proc = subprocess.run([sys.executable, '-c', code], cwd=plan.rs.STORE.parents[2],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stdout + proc.stderr
