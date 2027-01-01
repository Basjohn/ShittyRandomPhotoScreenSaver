"""The chunked runner folds each batch's pytest ``--durations`` into per-file and per-test tables."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("run_chunked_under_test", Path(__file__).with_name("run_chunked.py"))
run_chunked = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = run_chunked
_SPEC.loader.exec_module(run_chunked)


def test_batch_logs_aggregate_into_ranked_per_file_and_per_test_tables(tmp_path):
    (tmp_path / "batch_01.log").write_text(
        "noise\n"
        "============ slowest 0.5s durations ============\n"
        "4.00s call     tests\\test_a.py::test_one\n"
        "1.50s setup    tests\\test_a.py::test_one\n"
        "0.60s call     tests/test_b.py::test_two[x-1]\n"
        "not a duration line\n", encoding="utf-8")
    (tmp_path / "batch_02.log").write_text("9.00s call     tests/test_c.py::test_three\n", encoding="utf-8")
    table = run_chunked._aggregate_durations(tmp_path)
    assert list(table["per_file"]) == ["tests/test_c.py", "tests/test_a.py", "tests/test_b.py"]
    assert table["per_file"]["tests/test_a.py"] == 5.5
    assert table["per_test"]["tests/test_a.py::test_one"] == 5.5
    assert "tests/test_b.py::test_two[x-1]" in table["per_test"]


def test_duration_labels_with_spaces_stay_distinct_and_keep_all_their_phases(tmp_path):
    (tmp_path / "batch_01.log").write_text(
        "2.00s call     tests/test_a.py::test_direction[Centre In]\n"
        "0.50s setup    tests/test_a.py::test_direction[Centre In]\n"
        "3.00s call     tests/test_a.py::test_direction[Centre Out]\n"
        "0.75s teardown tests/test_a.py::test_direction[Centre Out]  \n", encoding="utf-8")
    table = run_chunked._aggregate_durations(tmp_path)
    assert table["per_test"] == {
        "tests/test_a.py::test_direction[Centre Out]": 3.75,
        "tests/test_a.py::test_direction[Centre In]": 2.5,
    }
    assert table["per_file"] == {"tests/test_a.py": 6.25}


def _run_of(tmp_path, monkeypatch, exit_codes, extra=()):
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
        (run_dir / f"batch_{batch.number:02d}.log").write_text(
            "".join(f"{seconds[f.name]:.2f}s call     {f.name}::test_one\n" for f in batch.files), encoding="utf-8")
        return batch, exit_codes[batch.files[0].name], 1.0, False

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


def test_every_balanced_batch_asks_pytest_for_its_durations():
    source = Path(run_chunked.__file__).read_text(encoding="utf-8")
    assert '"--durations=0"' in source and "--durations-min=" in source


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
