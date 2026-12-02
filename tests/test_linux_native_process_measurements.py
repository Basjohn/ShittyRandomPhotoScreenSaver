"""GPU-free falsifiers for explicit process metric capabilities and matched lifecycle controls."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native/core/python"))
import host_check as host  # noqa: E402


def readings(fds=(7, 7, 7, 7), threads=(3, 3, 3, 3), memory=(10, 12, 11, 13)):
    rows = []
    for index in range(len(fds)):
        values = {"fds": fds[index], "threads": threads[index],
                  "rss_mib": memory[index] + 20, "private_resident_mib": memory[index]}
        rows.append({"platform": "linux", "metrics": {
            name: {"state": "available", "value": values[name], "unit": unit, "source": source}
            for name, (unit, source) in host.LINUX_PROCESS_METRICS.items()}})
    return rows


@pytest.mark.parametrize("mutation", ["metric_error", "wrong_platform"])
def test_existing_linux_series_and_lifecycle_owner_cannot_pass_invalid_readings(monkeypatch, mutation):
    monkeypatch.setattr(host, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(host, "_flush_deletes", lambda app: None)
    monkeypatch.setattr(host, "LIFECYCLE_WARMUP_CYCLES", 0)
    rows = readings()
    if mutation == "metric_error":
        rows[1]["metrics"]["fds"].update(state="error", value=None, reason="read failed")
    else:
        rows[1]["platform"] = "win32"
    iterator = iter(rows)
    core = SimpleNamespace(process_counters=lambda: next(iterator), live_hosts=lambda: {})
    series = host._series(core, None, lambda: True, len(rows))
    assert not series["valid"] and all(series["cycles_ok"])
    monkeypatch.setattr(host, "_series", lambda *args: series)
    result = host.round_lifecycle(core, None, None, "opengl", len(rows))
    assert result["pass"] is False
    assert all(value is False for key, value in result["checks"].items() if "measurements_valid" in key)
