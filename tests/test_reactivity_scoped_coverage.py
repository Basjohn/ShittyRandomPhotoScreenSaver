"""Selected planning avoids whole-mode resolution; capture admission remains complete."""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tools.visualizer_replay import reactivity_plan as plan


def test_selected_neon_preview_never_imports_settings_qt_native_or_audio():
    code = """
import sys
from pathlib import Path
from tools.visualizer_replay import reactivity_plan as plan
import copy
manifest = copy.deepcopy(plan.recording_corpus.load_manifest())
manifest['recordings']['human_heavy1']['windows']['test_neon_branch'] = {
    'start_input': 2, 'length': 3, 'modes': {'shockwave_grid': ['L', 'P']},
    'selection': 'test-owned scoped planning interval',
}
plan.recording_corpus.load_manifest = lambda: manifest
plan.rs.SENTINELS['shockwave_grid'] = (
    plan.rs.Sentinel('test_neon_branch', ':test_neon_branch',
                     ('human_heavy1', 'test_neon_branch'), ('L', 'P')),
)
def forbidden(*args, **kwargs):
    raise AssertionError('selected preview performed whole-mode coverage work')
plan.rs.uncovered_variants = plan.rs.material_problems = forbidden
real_open = Path.open
def checked_open(path, *args, **kwargs):
    if path.suffix == '.jsonl':
        raise AssertionError('selected preview read recorded audio')
    return real_open(path, *args, **kwargs)
Path.open = checked_open
report = plan.describe_selection('shockwave_grid',
    case='test_neon_branch', layers=('P',))
assert len(report['selected']) == 1
assert report['selected'][0]['window'] == 'test_neon_branch'
assert report['selected'][0]['run'] == ':test_neon_branch'
assert report['coverage_status'] == 'not_evaluated'
assert report['coverage_blockers'] == {'material': None, 'variants': None}
for name in ('PySide6', 'rendering.native', 'tools.visualizer_replay.reactivity_settings',
             'tools.visualizer_replay.native_record_identity', 'tools.visualizer_replay.native_stream_player'):
    assert name not in sys.modules, name
"""
    result = subprocess.run([sys.executable, '-c', code], cwd=plan.rs.STORE.parents[2],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('stored', [False, True])
def test_inventory_and_stored_plan_retain_complete_coverage(monkeypatch, stored):
    calls = []
    monkeypatch.setattr(plan.rs, 'material_problems', lambda mode, manifest: calls.append(('material', mode)) or ['missing window'])
    monkeypatch.setattr(plan.rs, 'uncovered_variants', lambda mode: calls.append(('variants', mode)) or ['missing program'])
    report = plan.describe_selection('oscilloscope', stored=stored)
    assert calls == [('material', 'oscilloscope'), ('variants', 'oscilloscope')]
    assert report['coverage_status'] == 'evaluated'
    assert report['coverage_blockers'] == {'material': ['missing window'], 'variants': ['missing program']}


def test_selected_execute_forwards_without_claiming_or_resolving_coverage(monkeypatch, capsys):
    import tools.visualizer_replay as package
    def forbidden(*args, **kwargs):
        pytest.fail('selected execute scanned unrelated configurations')
    monkeypatch.setattr(plan.rs, 'uncovered_variants', forbidden)
    monkeypatch.setattr(plan.rs, 'material_problems', forbidden)
    calls = []
    backend = SimpleNamespace(main=lambda argv: calls.append(argv) or 0)
    monkeypatch.setattr(package, 'native_record_identity', backend, raising=False)
    assert plan.main(['--mode', 'oscilloscope', '--case', 'canonical', '--execute']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['coverage_status'] == 'not_evaluated'
    assert report['coverage_blocker_counts'] == {'material': None, 'variants': None}
    assert calls == [report['compare_argv']]


@pytest.mark.parametrize('blocker', ['material', 'variants'])
@pytest.mark.parametrize('layers', [('L',), ('P',)])
def test_any_capture_refuses_incomplete_coverage_before_native_budget_or_replay(
        tmp_path, monkeypatch, blocker, layers):
    from tools.visualizer_replay import native_record_identity as identity
    from tools.visualizer_replay import reactivity_store as rs
    import rendering.native as native
    mode = 'oscilloscope'
    selected = rs.select_material(mode, recording='nightsolong_acousticsoft1', layers=layers)
    calls = []
    monkeypatch.setattr(rs, 'material_problems', lambda *args: calls.append('material') or
                        (['missing declared window'] if blocker == 'material' else []))
    monkeypatch.setattr(rs, 'uncovered_variants', lambda *args: calls.append('variants') or
                        (['uncovered actual program tuple'] if blocker == 'variants' else []))
    def forbidden(*args, **kwargs):
        pytest.fail('incomplete capture reached fixture/module/budget/probe/replay/publication')
    for owner, names in ((rs, ('fixture', 'guard', 'save')), (native, ('load',)),
                         (identity, ('run', '_probe_runtime'))):
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    store = tmp_path / 'store'
    store.mkdir()
    existing = store / 'unrelated.json.xz'
    existing.write_bytes(b'preserve reference')
    with pytest.raises(rs.Refused, match='capture requires complete mode material/program coverage'):
        identity.baseline_runs(mode, 'capture', selected, out=tmp_path / 'out', module_dir=tmp_path,
                               store=store, layers=layers, reason='test explicit capture')
    assert calls == ['material', 'variants']
    assert existing.read_bytes() == b'preserve reference'
    assert sorted(path.name for path in store.iterdir()) == [existing.name]
    assert not (tmp_path / 'out').exists()
