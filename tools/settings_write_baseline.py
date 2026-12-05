"""Settings write baseline: what one settings change costs end to end through the real manager/store/writer.

Builds a synthetic, real-sized profile (canonical defaults plus padding, about 795 KB with the Visualizer section
at 700+ keys) in a temporary directory through the real ``SettingsManager``; never touches an operator profile.
Times five cases through the public seam only (``SettingsManager`` calls, then ``flush()`` for durability), so the
cases stay valid when the storage layout changes:

* ``single_key``      one changed ``set`` of a widget leaf
* ``unchanged``       the same ``set`` repeated with the value already stored
* ``visualizer``      the Settings tab's save: the widgets map with one changed Visualizer leaf (``set_widgets_map``)
* ``visualizer_custom`` the runtime preset result: Visualizer section plus Custom cache in one call
                      (``replace_visualizer_runtime_preset_state``)
* ``set_many``        ``set_many`` across several roots (widgets, transitions, display, input)

Per repetition it records wall time (call to durable), time inside serialisation (``json.dumps`` in the writer),
bytes serialised, files whose size/mtime changed or appeared in the profile folder, store revision movement,
writer writes started and the writer's ``coalesced`` counter. Output is JSON with median/min/max per figure plus
the machine load (``tools/bench_stability.SystemSampler``).

    PY tools/settings_write_baseline.py [--repo DIR] [--reps N] [--out FILE] [--keep-profile]
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

TARGET_BYTES = 795_000
PAD_KEY_PREFIX = "bench_padding"


def _profile_files(root: Path) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for path in root.rglob("*"):
        if path.is_file():
            stat = path.stat()
            out[str(path.relative_to(root))] = (stat.st_size, stat.st_mtime_ns)
    return out


class _TimedJson:
    """Stands in for the writer module's ``json``: times and sizes every ``dumps``."""

    def __init__(self) -> None:
        self.seconds = 0.0
        self.bytes = 0
        self.calls = 0

    def reset(self) -> None:
        self.seconds, self.bytes, self.calls = 0.0, 0, 0

    def dumps(self, *args: Any, **kwargs: Any) -> str:
        start = time.perf_counter()
        text = json.dumps(*args, **kwargs)
        self.seconds += time.perf_counter() - start
        self.bytes += len(text.encode("utf-8"))
        self.calls += 1
        return text

    def __getattr__(self, name: str) -> Any:
        return getattr(json, name)


def _spread(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    median = statistics.median(ordered)
    return {"median": round(median, 4), "min": round(ordered[0], 4), "max": round(ordered[-1], 4),
            "p90": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.9))], 4),
            "spread_pct": round(100.0 * (ordered[-1] - ordered[0]) / median, 1) if median else 0.0}


def profile_bytes(main_path: Path) -> int:
    """Size of the whole profile: every owner file (the main file alone once the layout is split)."""
    from core.settings.owner_files import owner_paths

    return sum(p.stat().st_size for p in owner_paths(main_path).values() if p.exists())


def build_profile(base: Path):
    from core.settings.settings_manager import SettingsManager

    manager = SettingsManager(application="SettingsWriteBaseline", storage_base_dir=base)
    assert manager.flush(timeout=30.0)
    path = Path(manager._storage_path) if hasattr(manager, "_storage_path") else None
    path = path if path is not None and path.suffix == ".json" else None
    if path is None:
        from core.settings.json_store import determine_storage_path
        path = determine_storage_path("SettingsWriteBaseline", base_dir=base)
    # Padding through the real seam: flat leaves under one unstructured section until the file is real-sized.
    index = 0
    while profile_bytes(path) < TARGET_BYTES:
        for _ in range(500):
            manager.set(f"{PAD_KEY_PREFIX}.k{index:05d}", f"padding-value-{index:05d}-" + "x" * 48, emit_change=False)
            index += 1
        assert manager.flush(timeout=60.0)
    return manager, path, index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".", help="repository root (default: current directory)")
    parser.add_argument("--reps", type=int, default=30, help="repetitions per case (default 30)")
    parser.add_argument("--out", default="", help="JSON result file (default: stdout only)")
    parser.add_argument("--keep-profile", action="store_true", help="keep the synthetic profile folder")
    args = parser.parse_args(argv)

    sys.path.insert(0, os.path.abspath(args.repo))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from tools import artifact_paths
    artifact_paths.repository_root(args.repo)
    if args.out:
        args.out = artifact_paths.checked_output(args.out)     # an evidence folder/file in the layout, else refused
    from tools.bench_stability import SystemSampler, summarise_environment
    from core.settings import persistence as persistence_module
    from core.settings.persistence import get_settings_persistence

    base = artifact_paths.run_scratch("settings_write_baseline", "profile")     # deleted below unless --keep-profile
    base.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {}
    try:
        sampler = SystemSampler()
        env_samples = [sampler.sample()]
        manager, path, pad_keys = build_profile(base)
        profile_dir = path.parent
        timed = _TimedJson()
        from core.settings import owner_files as owner_files_module
        owner_files_module.json = timed          # the writer's serialiser (owner payloads), timed; restored below
        section = manager.get("widgets.spotify_visualizer")
        result["profile"] = {"file_bytes": profile_bytes(path), "main_bytes": path.stat().st_size, "visualizer_keys": len(section),
                             "padding_keys": pad_keys, "path_name": path.name,
                             "custom_cache_keys": len(manager.get("visualizer_custom_presets") or {})}

        counter = {"n": 0}

        def flip(low: int, high: int) -> int:
            counter["n"] += 1
            return low if counter["n"] % 2 else high

        def case_single() -> None:
            manager.set("widgets.clock.font_size", 60 + flip(0, 1))

        def case_unchanged() -> None:
            manager.set("widgets.clock.font_size", manager.get("widgets.clock.font_size"))

        def case_visualizer() -> None:
            widgets = manager.get("widgets")
            widgets["spotify_visualizer"]["spectrum_bar_count"] = 32 + flip(0, 1)
            manager.set_widgets_map(widgets)

        def case_visualizer_custom() -> None:
            current = dict(manager.get("widgets.spotify_visualizer"))
            current["spectrum_bar_count"] = 32 + flip(0, 1)
            custom = dict(manager.get("visualizer_custom_presets") or {})
            manager.replace_visualizer_runtime_preset_state(current, custom)

        def case_set_many() -> None:
            step = flip(0, 1)
            manager.set_many({"widgets.clock.font_size": 70 + step, "transitions.duration_ms": 3000 + step,
                              "display.mode": "fill" if step else "fit", "input.interaction_mode": bool(step)})

        cases: list[tuple[str, Callable[[], None]]] = [
            ("single_key", case_single), ("unchanged", case_unchanged), ("visualizer", case_visualizer),
            ("visualizer_custom", case_visualizer_custom), ("set_many", case_set_many)]

        writer = get_settings_persistence()
        for name, action in cases:
            action()                                   # warm: first call may normalise or memoise
            assert manager.flush(timeout=30.0)
            rows: list[dict[str, float]] = []
            for _ in range(args.reps):
                files_before = _profile_files(profile_dir)
                metrics_before = writer.metrics_snapshot()
                revision_before = manager.persistence_snapshot()["state_revision"]
                timed.reset()
                start = time.perf_counter()
                action()
                call_done = time.perf_counter()
                ok = manager.flush(timeout=30.0)
                end = time.perf_counter()
                metrics_after = writer.metrics_snapshot()
                revision_after = manager.persistence_snapshot()["state_revision"]
                files_after = _profile_files(profile_dir)
                touched = [n for n, v in files_after.items() if files_before.get(n) != v]
                rows.append({
                    "ok": float(bool(ok)),
                    "wall_ms": (end - start) * 1000.0,
                    "call_ms": (call_done - start) * 1000.0,
                    "serialise_ms": timed.seconds * 1000.0,
                    "serialise_calls": float(timed.calls),
                    "bytes_serialised": float(timed.bytes),
                    "files_touched": float(len(touched)),
                    "revision_moves": float(revision_after - revision_before),
                    "writes_started": float(metrics_after["writes_started"] - metrics_before["writes_started"]),
                    "coalesced": float(metrics_after["coalesced"] - metrics_before["coalesced"]),
                })
                env_samples.append(sampler.sample())
            result[name] = {key: _spread([row[key] for row in rows]) for key in rows[0]}
            result[name]["reps"] = len(rows)
        owner_files_module.json = json
        result["environment"] = summarise_environment(env_samples)
        result["machine"] = {"platform": platform.platform(), "python": platform.python_version(),
                             "cpu_count": os.cpu_count(), "date": time.strftime("%Y-%m-%d %H:%M:%S")}
        manager.flush(timeout=30.0)
    finally:
        from core.settings import owner_files as owner_files_module
        owner_files_module.json = json
        if args.keep_profile:
            result["kept_profile"] = str(base)
        else:
            try:
                from core.settings.persistence import flush_and_close_settings_persistence
                flush_and_close_settings_persistence()
            except Exception:
                pass
            shutil.rmtree(base, ignore_errors=True)
            artifact_paths.discard_run_scratch("settings_write_baseline")
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
