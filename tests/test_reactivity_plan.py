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
    assert result['quality_scope']['detail'] == plan.rs.CANONICAL_DETAIL
    assert result['coverage_blockers']['variants']
    assert not result['p_policy']['admitted']
    assert 'not checked' in result['preflight']


def test_selected_material_cost_unknown_without_store(tmp_path):
    result = plan.describe_selection('oscilloscope', recording='nightsolong_acousticsoft1', store_dir=tmp_path)
    assert len(result['selected']) == 1 and result['selected'][0]['role'] == 'canonical'
    assert result['estimate']['total_s'] is None
    assert result['estimate']['runs'][0]['parts_s']['L'] is None


def test_deferred_mode_inventory_is_honest_and_execution_refuses_before_replay(monkeypatch, capsys):
    import tools.visualizer_replay as package
    from types import SimpleNamespace
    monkeypatch.setattr(package, 'native_record_identity',
                        SimpleNamespace(main=lambda _argv: pytest.fail('deferred replay started')), raising=False)
    result = plan.describe_selection('sphere')
    assert 'intentionally unprotected placeholder' in result['deferred']
    assert result['selected'] is None
    assert plan.main(['--mode', 'sphere', '--case', 'canonical', '--execute']) == 2
    assert 'unprotected placeholder' in capsys.readouterr().err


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


def test_case_resolves_unique_material_and_command(tmp_path):
    result = plan.describe_selection('oscilloscope', case='canonical', layers=('L', 'P'), out=tmp_path,
                                     store_dir=tmp_path / 'store')
    assert result['selected'][0]['role'] == 'canonical'
    assert result['compare_argv'] == ['--mode', 'oscilloscope', '--recording', 'nightsolong_acousticsoft1',
        '--store', 'compare', '--layers', 'L', 'P', '--role', 'canonical', '--out', str(tmp_path),
        '--store-dir', str(tmp_path / 'store')]


def test_ambiguous_case_and_mixed_selectors_fail_before_recorder_import(monkeypatch, capsys):
    import sys
    monkeypatch.delitem(sys.modules, 'tools.visualizer_replay.native_record_identity', raising=False)
    assert plan.main(['--mode', 'bubble', '--case', 'canonical', '--execute']) == 2
    assert 'matched' in json.loads(capsys.readouterr().err)['error']
    assert 'tools.visualizer_replay.native_record_identity' not in sys.modules
    with pytest.raises(ValueError, match='--case'):
        plan.describe_selection('bubble', case='canonical', window='x')
    with pytest.raises(ValueError, match='matched 0'):
        plan.describe_selection('bubble', case='nonexistent')
    assert plan.describe_selection('bubble', case='canonical', recording='human_heavy1')['selected'][0]['recording'] == 'human_heavy1'


def test_execute_forwards_exact_command_and_return_code(monkeypatch, tmp_path, capsys):
    import sys
    from types import SimpleNamespace
    calls = []
    import tools.visualizer_replay as package
    fake = SimpleNamespace(main=lambda argv: calls.append(argv) or 7)
    monkeypatch.setitem(sys.modules, 'tools.visualizer_replay.native_record_identity', fake)
    monkeypatch.setattr(package, 'native_record_identity', fake, raising=False)
    result = plan.main(['--mode', 'oscilloscope', '--case', 'canonical', '--layers', 'L', 'P',
                        '--out', str(tmp_path), '--store-dir', str(tmp_path / 'store'), '--execute'])
    report = json.loads(capsys.readouterr().out)
    assert result == 7 and calls == [report['compare_argv']]
    assert 'inventory' not in report
    assert report['inventory_count'] >= len(report['selected'])
    assert report['coverage_status'] == 'not_evaluated'
    assert report['coverage_blocker_counts'] == {'material': None, 'variants': None}
    assert report['inventory_argv'] == ['--mode', 'oscilloscope']
    assert '--store' in calls[0] and calls[0][calls[0].index('--store')+1] == 'compare'


@pytest.mark.parametrize('args', [['--stored', '--execute'], ['--execute'],
                                  ['--case', 'canonical', '--action', 'capture', '--execute']])
def test_execute_refuses_bulk_unselected_and_capture(args, capsys):
    assert plan.main(['--mode', 'oscilloscope', *args]) == 2
    assert '--execute' in json.loads(capsys.readouterr().err)['error']


def test_execute_without_out_supplies_unique_valid_evidence_destination(monkeypatch, capsys):
    import sys
    from pathlib import Path
    from types import SimpleNamespace
    import tools.visualizer_replay as package
    from tools import artifact_paths

    calls = []
    fake = SimpleNamespace(main=lambda argv: calls.append(argv) or 0)
    monkeypatch.setitem(sys.modules, 'tools.visualizer_replay.native_record_identity', fake)
    monkeypatch.setattr(package, 'native_record_identity', fake, raising=False)
    for _ in range(2):
        assert plan.main(['--mode', 'oscilloscope', '--case', 'canonical', '--execute']) == 0
        capsys.readouterr()
    paths = [Path(args[args.index('--out') + 1]) for args in calls]
    assert paths[0] != paths[1]
    assert all(artifact_paths.evidence_arg(str(path)).resolve() == path.resolve() for path in paths)
