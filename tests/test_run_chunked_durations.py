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
