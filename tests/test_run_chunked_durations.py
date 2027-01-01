"""The chunked runner learns precise complete phase totals, independently of human logs."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("run_chunked_under_test", Path(__file__).with_name("run_chunked.py"))
run_chunked = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = run_chunked
_SPEC.loader.exec_module(run_chunked)


def _timings(path, values, **edits):
    record = dict(version=1, complete=True, collected=len(values), finished=len(values),
                  deselected=0, per_test=values)
    record.update(edits)
    path.write_text(json.dumps(record), encoding='utf-8')
    return path


def test_batch_reports_aggregate_into_ranked_per_file_and_per_test_tables(tmp_path):
    first = _timings(tmp_path / 'batch_01.timings.json', {
        'tests\\test_a.py::test_one': 5.500123,
        'tests/test_b.py::test_two[x-1]': .000123,
    })
    second = _timings(tmp_path / 'batch_02.timings.json', {'tests/test_c.py::test_three': 9.0})
    (tmp_path / 'batch_01.log').write_text('9000.00s call tests/test_b.py::test_two[x-1]')
    _timings(tmp_path / 'stale.timings.json', {'tests/stale.py::test_not_submitted': 1000.0})
    table = run_chunked._aggregate_durations([first, second])
    assert list(table['per_file']) == ['tests/test_c.py', 'tests/test_a.py', 'tests/test_b.py']
    assert table['per_file']['tests/test_a.py'] == 5.500123
    assert table['per_test']['tests/test_a.py::test_one'] == 5.500123
    assert table['per_file']['tests/test_b.py'] == .000123
    assert table['unavailable'] == [] and table['min_phase_seconds'] == 0


def test_duration_labels_preserve_the_entire_parameter_suffix(tmp_path):
    path = _timings(tmp_path / 'batch_01.timings.json', {
        'tests\\test_a.py::test_direction[Centre In/x::y\\z]': 2.500001,
        'tests/test_a.py::test_direction[Centre Out]': 3.750002,
    })
    table = run_chunked._aggregate_durations([path])
    assert table['per_test'] == {
        'tests/test_a.py::test_direction[Centre Out]': 3.750002,
        'tests/test_a.py::test_direction[Centre In/x::y\\z]': 2.500001,
    }
    assert table['per_file'] == {'tests/test_a.py': 2.500001 + 3.750002}


@pytest.mark.parametrize('edits', [
    {'complete': False}, {'finished': 0}, {'collected': True},
    {'per_test': {'test_a.py::test': float('nan')}},
    {'per_test': {'test_a.py::test': float('inf')}},
    {'per_test': {'test_a.py::test': -.1}},
    {'per_test': {'test_a.py::test': True}},
    {'per_test': {'test_a.py::test': 10**400}},
    {'collected': 2, 'finished': 2},
    {'collected': 2, 'finished': 2, 'per_test': {'test_a.py::one': 1e308, 'test_a.py::two': 1e308}},
    {'per_test': []}, {'version': 2}, {'version': True}, {'collected': 0, 'finished': 0},
])
def test_bad_or_incomplete_timing_reports_cannot_supply_weights(tmp_path, capsys, edits):
    path = _timings(tmp_path / 'batch_01.timings.json', {'test_a.py::test': .01}, **edits)
    table = run_chunked._aggregate_durations([path])
    assert table['per_file'] == table['per_test'] == table['per_batch'] == {}
    assert table['unavailable'] == [str(path)]
    assert 'WARNING: test timings unavailable' in capsys.readouterr().err


def test_missing_and_truncated_reports_are_visible_and_leave_good_data_intact(tmp_path, capsys):
    missing = tmp_path / 'missing.timings.json'
    broken = tmp_path / 'broken.timings.json'
    broken.write_text('{')
    good = _timings(tmp_path / 'good.timings.json', {'test_good.py::test': .000321})
    table = run_chunked._aggregate_durations([missing, broken, good])
    assert table['per_file'] == {'test_good.py': .000321}
    assert table['unavailable'] == [str(missing), str(broken)]
    assert capsys.readouterr().err.count('WARNING: test timings unavailable') == 2


def _run_of(tmp_path, monkeypatch, exit_codes, extra=(), timing_edits=None, timed_out=False):
    """A balanced run of test_a (3 s) and test_b (40 s), each in its own batch, without pytest."""
    learned = tmp_path / "learned.json"
    folder = tmp_path / "tests"
    folder.mkdir(exist_ok=True)
    monkeypatch.setattr(run_chunked, "TESTS_DIR", folder)
    learned.write_text('{"test_a.py": 9.0, "test_old.py": 7.0}', encoding="utf-8")
    monkeypatch.setattr(run_chunked, "LOG_DIR", tmp_path)
    monkeypatch.setattr(run_chunked, "_DURATIONS", learned)
    monkeypatch.setattr(run_chunked, "_BASELINE_DURATIONS", tmp_path / "none.json")
    seconds = {"test_a.py": 3, "test_b.py": 40}
    for name in seconds:
        (folder / name).write_text("", encoding="utf-8")

    def ran(batch, *, run_dir, **_):
        _timings(run_dir / f"batch_{batch.number:02d}.timings.json",
                 {f.name + '::test_one': seconds[f.name] for f in batch.files}, **(timing_edits or {}))
        return batch, exit_codes[batch.files[0].name], 1.0, timed_out

    monkeypatch.setattr(run_chunked, "_run_balanced_batch", ran)
    run_chunked._run_balanced([str(folder / name) for name in seconds], chunks=2, jobs=2, extra=list(extra),
                              timeout_seconds=None, verbose=False)
    return run_chunked._load_durations()


def test_a_balanced_run_remembers_how_long_its_files_take(tmp_path, monkeypatch):
    known = _run_of(tmp_path, monkeypatch, {"test_a.py": 0, "test_b.py": 0})
    assert known == {"test_a.py": 3.0, "test_b.py": 40.0, "test_old.py": 7.0}
    assert not list(tmp_path.glob("*.tmp"))


def test_a_failed_batch_and_a_part_of_the_tests_teach_no_time(tmp_path, monkeypatch):
    assert _run_of(tmp_path, monkeypatch, {"test_a.py": 0, "test_b.py": 1}) == {"test_a.py": 3.0, "test_old.py": 7.0}
    assert _run_of(tmp_path, monkeypatch, {"test_a.py": 0, "test_b.py": 0}, ("-k", "one")) == {
        "test_a.py": 9.0, "test_old.py": 7.0}


@pytest.mark.parametrize('edits,timed_out', [({'deselected': 1}, False), ({'complete': False}, False), ({}, True)])
def test_partial_or_interrupted_batches_retain_previous_weights(tmp_path, monkeypatch, edits, timed_out):
    assert _run_of(tmp_path, monkeypatch, {'test_a.py': 0, 'test_b.py': 0},
                   timing_edits=edits, timed_out=timed_out) == {'test_a.py': 9.0, 'test_old.py': 7.0}


def test_duplicate_basenames_never_teach_an_ambiguous_weight(tmp_path, monkeypatch):
    folder = tmp_path / 'tests'
    folder.mkdir()
    files = [folder / label / 'test_same.py' for label in ('left', 'right')]
    for path in files:
        path.parent.mkdir()
        path.write_text('')
    learned = tmp_path / 'learned.json'
    learned.write_text('{"test_same.py": 7.0}')
    monkeypatch.setattr(run_chunked, 'TESTS_DIR', folder)
    monkeypatch.setattr(run_chunked, 'LOG_DIR', tmp_path)
    monkeypatch.setattr(run_chunked, '_DURATIONS', learned)
    monkeypatch.setattr(run_chunked, '_BASELINE_DURATIONS', tmp_path / 'absent')
    def ran(batch, *, run_dir, **kwargs):
        path = batch.files[0]
        _timings(run_dir / f'batch_{batch.number:02d}.timings.json', {str(path) + '::test': 40.0})
        return batch, 0 if path.parent.name == 'left' else 1, 1.0, False
    monkeypatch.setattr(run_chunked, '_run_balanced_batch', ran)
    assert run_chunked._run_balanced(list(map(str, files)), chunks=2, jobs=1, extra=[],
                                     timeout_seconds=None, verbose=False) == 1
    assert json.loads(learned.read_text()) == {'test_same.py': 7.0}


def test_zero_or_out_of_cache_range_totals_preserve_prior_weight_while_healthy_file_learns(tmp_path, monkeypatch):
    assert _run_of(tmp_path, monkeypatch, {'test_a.py': 0, 'test_b.py': 0}, timing_edits={
        'per_test': {'test_a.py::one': 0.0, 'test_b.py::two': .000123}, 'collected': 2, 'finished': 2,
    }) == {'test_a.py': 9.0, 'test_b.py': .000123, 'test_old.py': 7.0}
    run_chunked._remember_durations({'test_a.py': 1e6, 'test_b.py': 10**400},
                                    [Path('test_a.py'), Path('test_b.py')])
    assert run_chunked._load_durations() == {'test_a.py': 9.0, 'test_b.py': .000123, 'test_old.py': 7.0}


def test_partial_report_cannot_replace_a_complete_file_weight(tmp_path, monkeypatch, capsys):
    assert _run_of(tmp_path, monkeypatch, {'test_a.py': 0, 'test_b.py': 0},
                   timing_edits={'collected': 2, 'finished': 2}) == {'test_a.py': 9.0, 'test_old.py': 7.0}
    assert capsys.readouterr().err.count('WARNING: test timings unavailable') == 2


def test_reporter_sums_all_phases_and_write_failure_does_not_change_exit(tmp_path, capsys):
    from types import SimpleNamespace
    from tests._test_timings import _Reporter
    path = tmp_path / 'timings.json'
    reporter = _Reporter(path)
    node = 'test_a.py::TestGroup::test_one[Centre In/x::y]'
    for phase, seconds in [('setup', .000111), ('call', .000222), ('teardown', .000333)]:
        reporter.pytest_runtest_logreport(SimpleNamespace(nodeid=node, when=phase, duration=seconds))
    session = SimpleNamespace(exitstatus=1, testscollected=1)
    reporter.pytest_sessionfinish(session, 1)
    record = json.loads(path.read_text())
    assert record['per_test'][node] == .000111 + .000222 + .000333
    assert record['complete'] and record['finished'] == 1
    reporter.path = tmp_path  # Cannot replace a directory with a report.
    reporter.pytest_sessionfinish(session, 1)
    assert 'WARNING: test timings unavailable' in capsys.readouterr().err


@pytest.mark.parametrize('exitstatus,finished,expected', [(0, 1, True), (1, 1, True), (2, 1, False), (0, 0, False)])
def test_reporter_marks_interrupted_items_and_deselection(tmp_path, exitstatus, finished, expected):
    from types import SimpleNamespace
    from tests._test_timings import _Reporter
    reporter = _Reporter(tmp_path / 'timings.json')
    reporter.pytest_deselected([object(), object()])
    reporter.pytest_runtest_logreport(SimpleNamespace(nodeid='test_a.py::test', when='setup', duration=.0001))
    if finished:
        reporter.pytest_runtest_logreport(SimpleNamespace(nodeid='test_a.py::test', when='teardown', duration=.0002))
    reporter.pytest_sessionfinish(SimpleNamespace(exitstatus=exitstatus, testscollected=1), exitstatus)
    record = json.loads(reporter.path.read_text())
    assert record['complete'] is expected
    assert record['deselected'] == 2 and record['finished'] == finished


def test_real_child_reports_skip_failures_and_precise_phases_without_parsing_stdout(tmp_path):
    target = tmp_path / 'test_child.py'
    target.write_text("""
import pytest
@pytest.fixture
def skipped(): pytest.skip('owned setup skip')
@pytest.fixture
def broken_teardown():
    yield
    raise RuntimeError('owned teardown error')
@pytest.mark.parametrize('case', ['Centre In/x::y', 'Centre Out'])
def test_pass(case): print('9999.00s call test_child.py::test_pass')
def test_skip(skipped): pass
def test_fail(): assert False, 'owned call failure'
def test_error(broken_teardown): pass
""")
    (tmp_path / 'conftest.py').write_text("""
import json
from pathlib import Path
import pytest
reference = {}
@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    report = yield
    report.duration = {'setup': .000111, 'call': .000222, 'teardown': .000333}[report.when]
    reference.setdefault(report.nodeid, []).append(report.duration)
    return report
@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    Path(__file__).with_name('reference.json').write_text(json.dumps(reference))
""")
    config = tmp_path / 'pytest.ini'
    config.write_text('[pytest]')
    report = tmp_path / 'child.timings.json'
    result = subprocess.run([sys.executable, '-m', 'pytest', '-c', str(config), '-p', 'no:pytest-qt',
                             '-p', 'no:cacheprovider', '-p', 'tests._test_timings',
                             f'--test-timings-report={report}', str(target), '-q', '-s'],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=30)
    assert result.returncode == 1, result.stdout + result.stderr
    record = json.loads(report.read_text())
    reference = json.loads((tmp_path / 'reference.json').read_text())
    assert record['complete'] and record['finished'] == record['collected'] == 5
    assert record['per_test'] == {node: sum(values) for node, values in reference.items()}
    assert sorted(map(len, reference.values())) == [2, 3, 3, 3, 3]
    table = run_chunked._aggregate_durations([report])
    assert sum(table['per_file'].values()) == pytest.approx(sum(map(sum, reference.values())))
    assert any('Centre In/x::y' in node for node in table['per_test'])


@pytest.mark.skipif(sys.platform != "win32", reason="the native dump is Windows'")
def test_a_hang_dump_holds_the_interpreter_and_not_the_launcher(tmp_path):
    """A virtual environment's python.exe is a launcher waiting on the real interpreter: a dump of the process the
    runner started showed nothing of the hang."""
    child = subprocess.Popen([sys.executable, "-c", "import time; print('up', flush=True); time.sleep(60)"],
                             stdout=subprocess.PIPE)
    try:
        assert child.stdout.readline().strip() == b"up"
        path = tmp_path / "hang.dmp"
        said = run_chunked._write_windows_timeout_dump(child, path)
        assert path.exists(), said
        library = f"python{sys.version_info.major}{sys.version_info.minor}.dll"
        assert library.encode("utf-16-le") in path.read_bytes().lower(), said
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], capture_output=True, timeout=15)
        child.stdout.close()


def test_a_split_file_deals_every_test_once(tmp_path):
    path = tmp_path / "test_slow.py"
    names = [f"test_a[{i}-x/y::z]" for i in range(7)]
    listing = "\n".join(["noise", *(f"tests/test_slow.py::{name}" for name in names), "", "7 tests collected in 0.1s"])
    dealt = run_chunked._split_ids(path, listing, 3)
    assert len(dealt) == 3 and max(map(len, dealt)) - min(map(len, dealt)) <= 1
    assert sorted(test for part in dealt for test in part) == sorted(f"{path}::{name}" for name in names)
    assert len(run_chunked._split_ids(path, listing, 20)) == 7


@pytest.mark.parametrize("count", (1, 2, 3, 9))
@pytest.mark.parametrize("names", (("a", "b", "c"), ("studio_a", "studio_b"), ("studio_a", "b", "c")))
def test_every_selected_file_is_in_exactly_one_batch(count, names):
    """One batch over files of both lanes ran the GPU lane's alone and reported a pass for all of them."""
    files = [Path(f"test_{name}.py") for name in names]
    batches = run_chunked._make_balanced_batches(files, count, {})
    assert sorted(path for batch in batches for path in batch.files) == sorted(files)
    assert all(batch.gpu_exclusive for batch in batches
               if any(run_chunked._gpu_exclusive(path) for path in batch.files))
