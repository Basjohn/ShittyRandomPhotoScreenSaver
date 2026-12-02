"""GPU-free falsifiers for explicit process metric capabilities and matched lifecycle controls."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native/core/python"))
import host_check as host  # noqa: E402


SPECS = {"descriptors": ("count", "descriptor observation"), "workers": ("count", "worker observation"),
         "resident": ("MiB", "private page observation"), "rss": ("MiB", "resident page observation")}


def series(rows):
    return host.measurement_series(rows, SPECS)


def readings(descriptors=(7, 7, 7, 7), workers=(3, 3, 3, 3), memory=(10, 12, 11, 13)):
    rows = []
    for index in range(len(descriptors)):
        values = {"descriptors": descriptors[index], "workers": workers[index],
                  "rss": memory[index] + 20, "resident": memory[index]}
        rows.append({"metrics": {
            name: {"state": "available", "value": values[name], "unit": unit, "source": source}
            for name, (unit, source) in SPECS.items()}})
    return rows


def compare(a, b):
    return host.compare_measurements(a, b, count="descriptors", threads="workers", memory="resident")


def test_available_measurements_keep_semantics_and_compute_the_full_series():
    rows = readings()
    measured = series(rows)
    assert measured["valid"] and measured["samples"] == len(rows)
    assert measured["metrics"]["resident"] == {
        "slope": 0.8, "delta": 3, "trough_growth": 1, "range": 3, "first": 10, "last": 13}
    assert compare(measured, measured)["measurements_valid"]


@pytest.mark.parametrize("bad", [None, True, -1, float("nan"), float("inf"), 10**1000, "0"])
def test_invalid_values_never_produce_partial_summaries_or_success(bad):
    rows = readings()
    rows[1]["metrics"]["rss"]["value"] = bad
    measured = series(rows)
    assert not measured["valid"] and not measured["metrics"] and measured["errors"]
    result = compare(measured, series(readings()))
    assert not result["measurements_valid"] and not any(result[key] for key in SPECS if key != "rss")


@pytest.mark.parametrize("mutation", ["missing", "null_metrics", "unsupported", "error", "unit", "source", "fractional_count", "empty", "one"])
def test_missing_and_incompatible_capabilities_fail_closed(mutation):
    rows = readings()
    entry = rows[1]["metrics"]["descriptors"]
    if mutation == "missing":
        del rows[1]["metrics"]["descriptors"]
    elif mutation == "null_metrics":
        rows[1]["metrics"] = None
    elif mutation in ("unsupported", "error"):
        entry.update(state=mutation, value=None, reason="explicit observation failure")
    elif mutation == "unit":
        entry["unit"] = "MiB"
    elif mutation == "source":
        entry["source"] = "Windows handles"
    elif mutation == "fractional_count":
        entry["value"] = 1.5
    else:
        rows = rows[:0 if mutation == "empty" else 1]
    measured = series(rows)
    assert not measured["valid"] and not measured["metrics"]
    if mutation in ("unsupported", "error"):
        assert "explicit observation failure" in " ".join(measured["errors"])


def test_matched_control_falsifies_each_growth_without_a_windows_floor():
    control = series(readings())
    assert all(compare(control, control)[key] for key in ("measurements_valid", "descriptors", "workers", "resident"))
    for name, kwargs in (("descriptors", {"descriptors": (7, 8, 9, 10)}),
                         ("workers", {"workers": (3, 3, 3, 4)}),
                         ("resident", {"memory": (10, 10, 15, 15)})):
        result = compare(series(readings(**kwargs)), control)
        assert result["measurements_valid"] and result[name] is False
    # A falling control permits a flat candidate, rather than requiring negative resource growth.
    falling = series(readings(descriptors=(10, 9, 8, 7), workers=(4, 4, 3, 3), memory=(15, 15, 10, 10)))
    flat = series(readings(memory=(10, 10, 10, 10)))
    assert all(compare(flat, falling)[key] for key in ("descriptors", "workers", "resident"))


@pytest.mark.parametrize("mutation", ["samples", "semantics", "missing_summary", "null_summary", "nan_summary", "negative_range", "pretend_valid"])
def test_comparison_refuses_incomplete_or_incompatible_series(mutation):
    control = series(readings())
    ours = deepcopy(control)
    if mutation == "samples":
        ours["samples"] += 1
    elif mutation == "semantics":
        ours["specifications"]["descriptors"] = ("count", "different observation")
    elif mutation == "missing_summary":
        del ours["metrics"]["workers"]["delta"]
    elif mutation == "null_summary":
        ours["metrics"] = None
    elif mutation == "nan_summary":
        ours["metrics"]["descriptors"]["slope"] = float("nan")
    elif mutation == "negative_range":
        ours["metrics"]["resident"]["range"] = -1
    else:
        ours = {"valid": True}
    assert compare(ours, control)["measurements_valid"] is False


