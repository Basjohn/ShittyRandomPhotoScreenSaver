"""Devices made and ended while NVIDIA's NGX starts on another one (vulkan_context.cpp, upscalers.h UpscaleDriverScope).

NVIDIA's driver takes the lock of its Vulkan part and the one of its CUDA part in one order where a device is made and in
the other where NGX starts on one: on 26 Dec a test run stood still for good in both. An RTX card's matter, and a minute.

Rounds, each in hidden processes of its own; no window is ever shown:
  apart     devices made and ended at every point of NGX's starts, in ``PROCESSES`` processes. A process that says
            nothing for ``SILENT_S`` seconds hangs: it is ended here and the round fails.
  second    from the process's start until the second of two windows made one after the other has its device: as a
            first start does it (``plain``), with DLSS asked for before (``asked``: every start after the first), and
            with a turn of the event loop between the two (``turn``: a display that comes while NGX starts; it may wait
            for the start, so it is told and not judged). The figures of two modules are held against each other by hand.
  running   DLSS draws while another thread makes and ends devices: no frame of it is the plainly enlarged scene. How
            long a frame takes beside a making, beside an ending and apart from both is told, and the same for Native,
            which calls no upscaler and takes no lock of theirs: what holds both is the driver's own.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/device_start_check.py [--rounds apart second running] [--label <name>]
Evidence: .artifacts/evidence/native_core/device_start/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import random
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ROUNDS = ("apart", "second", "running")
PROCESSES, PROCESS_S = 3, 14.0
SILENT_S = 20.0
STARTS = 5
CARD = (900, 540)


# ------------------------------------------------------------------------------------------------------- the processes

def _start():
    from rendering.quick import bootstrap

    bootstrap.configure_quick_graphics(reason="device-start-check", backend="vulkan")
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    began = time.perf_counter()
    if bootstrap.start_quick_backend().api != "vulkan":
        _say(error="no Vulkan here")
        os._exit(0)
    return bootstrap.native_core(), app, began


def _say(**what) -> None:
    print(json.dumps(what), flush=True)


def _window(core):
    from PySide6.QtQuick import QQuickWindow

    window = QQuickWindow()                            # never shown: the host gives it its device at once
    return window, core.attach_host(window)


def _end(made) -> None:
    import shiboken6

    window, host = made
    host.close()
    shiboken6.delete(window)


def _holds(core) -> list[dict]:
    return [held for held in json.loads(core.module.upscale_state())["devices"] if held["method"] == "dlss"]


def child_apart(seed: int) -> None:
    core, app, _began = _start()
    core.keep_window_devices(0)                        # an ended window's device ends with it
    core.module.upscale_prepare("dlss")
    chance, until, devices, beside = random.Random(seed), time.monotonic() + PROCESS_S, 0, 0
    while time.monotonic() < until:
        reach = chance.choice((0.0, 0.05, 0.3, 1.5))   # NGX's first start takes about two seconds, a later one far less
        first = _window(core)
        app.processEvents()
        time.sleep(chance.uniform(0.0, reach))
        beside += any(held["state"] == "pending" for held in _holds(core))
        second = _window(core)
        app.processEvents()
        time.sleep(chance.uniform(0.0, reach))
        _end(second)
        beside += any(held["state"] == "pending" for held in _holds(core))
        _end(first)
        devices += 2
        _say(devices=devices, beside_a_start=beside)
    _say(done=True)


def child_second(kind: str) -> None:
    core, app, began = _start()
    if kind == "asked":
        core.module.upscale_prepare("dlss")
    first, first_ms = _window(core), (time.perf_counter() - began) * 1000.0
    if kind == "turn":
        app.processEvents()
        time.sleep(0.05)
    second, second_ms = _window(core), (time.perf_counter() - began) * 1000.0
    _say(first_ms=round(first_ms, 1), second_ms=round(second_ms, 1), started_between=bool(_holds(core)),
         windows=len((first, second)), done=True)


def child_running(method: str) -> None:
    from tools.visualizer_replay.upscale_resize_cost import Player

    core, _app, _began = _start()
    player, makings, stop = Player(method, core), [], threading.Event()
    player.make_ready(CARD)
    _say(ready=player.counts())

    def make() -> None:
        try:
            while not stop.is_set() and len(makings) < 16:
                begun = time.perf_counter()
                core.module.prepare_open()             # a device without a window, on the thread that asks
                made = time.perf_counter()
                core.module.prepare_close()
                makings.append((begun, made, time.perf_counter()))
                time.sleep(0.15)
        finally:
            stop.set()

    maker, frames, before = threading.Thread(target=make, daemon=True), [], player.counts()
    maker.start()
    while not stop.is_set():
        begun = time.perf_counter()
        player.frame(CARD)
        now = player.counts()
        frames.append((begun, time.perf_counter(), now["lifted"] - before["lifted"]))
        before = now
        if len(frames) % 30 == 0:
            _say(frames=len(frames), devices=len(makings))
    maker.join()
    parts = {"apart": [], "making": [], "ending": []}
    for frame in frames:                               # each frame to the part it shares the most time with
        shared = {part: max((min(frame[1], m[at + 1]) - max(frame[0], m[at]) for m in makings), default=0.0)
                  for at, part in enumerate(("making", "ending"))}
        most = max(shared, key=shared.get)
        parts[most if shared[most] > 0.0 else "apart"].append(frame)
    times = {part: [(ended - begun) * 1e3 for begun, ended, _lifted in rows] for part, rows in parts.items()}
    _say(devices=len(makings), making_ms=round(statistics.median((m[1] - m[0]) * 1e3 for m in makings), 1),
         ending_ms=round(statistics.median((m[2] - m[1]) * 1e3 for m in makings), 1), frames=len(frames),
         frames_beside=len(parts["making"]) + len(parts["ending"]), lifted=sum(f[2] for f in frames),
         lifted_beside={part: sum(f[2] for f in parts[part]) for part in ("making", "ending")},
         frame_ms={part: {"frames": len(ms), "median": round(statistics.median(ms), 1), "longest": round(max(ms), 1)}
                   for part, ms in times.items() if ms}, done=True)


# --------------------------------------------------------------------------------------------------------- the watchdog

def _end_tree(pid: int) -> None:
    import psutil

    root = psutil.Process(pid)
    for process in [*root.children(recursive=True), root]:       # the interpreter stands under the venv's launcher
        process.kill()


def watched(name: str, argument: str) -> dict:
    """The last things the process said, merged; ``hung`` where it stopped saying anything, ``exit`` its code."""
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--child", name, argument], cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                             errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines: queue.Queue = queue.Queue()
    said, tail = {}, []
    readers = [threading.Thread(target=lambda: [lines.put(line) for line in child.stdout] + [lines.put(None)], daemon=True),
               threading.Thread(target=lambda: tail.extend(child.stderr), daemon=True)]
    for reader in readers:
        reader.start()
    while not said.get("done"):
        try:
            line = lines.get(timeout=SILENT_S * (6 if name == "running" and not said else 1))  # its programs compile first
        except queue.Empty:
            _end_tree(child.pid)
            return {**said, "hung": True}
        if line is None:
            break
        if line.startswith("{"):
            said |= json.loads(line)
    try:
        said["exit"] = child.wait(timeout=SILENT_S)
    except subprocess.TimeoutExpired:
        _end_tree(child.pid)
        return {**said, "hung": True}
    if not said.get("done") and not said.get("error"):
        said["error"] = "".join(tail)[-2000:]
    return said


def round_apart() -> dict:
    runs = [watched("apart", str(seed)) for seed in range(PROCESSES)]
    return {"runs": runs, "checks": {
        "no_process_stood_still": not any(run.get("hung") for run in runs),
        "every_process_ran_to_its_end": all(run.get("done") or run.get("hung") for run in runs),
        "devices_were_made_and_ended_beside_a_start": sum(run.get("beside_a_start", 0) for run in runs) > 0}}


def round_second() -> dict:
    kinds = {kind: [] for kind in ("plain", "asked", "turn")}
    for _ in range(STARTS):
        for kind, runs in kinds.items():
            runs.append(watched("second", kind))
    whole = all(run.get("done") for runs in kinds.values() for run in runs)
    facts = {kind: {key: round(statistics.median(run[key] for run in runs), 1) for key in ("first_ms", "second_ms")}
             for kind, runs in kinds.items()} if whole else {}
    return {"median": facts, "runs": kinds, "checks": {
        "every_start_ran": whole,
        "ngx_starts_on_no_device_of_a_start": whole and not any(run["started_between"] for run in kinds["asked"])}}


def round_running() -> dict:
    runs = {method: watched("running", method) for method in ("DLSS", "Native")}
    return {"runs": runs, "checks": {
        "the_picture_ran_beside_the_makings": all(run.get("done") and run["frames_beside"] > 0 for run in runs.values()),
        "no_frame_was_the_plain_enlargement": runs["DLSS"].get("lifted") == 0}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", nargs="+", default=list(ROUNDS), choices=ROUNDS)
    parser.add_argument("--label", default="device_start")
    parser.add_argument("--child", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        name, argument = args.child
        {"apart": lambda: child_apart(int(argument)), "second": lambda: child_second(argument),
         "running": lambda: child_running(argument)}[name]()
        os._exit(0)

    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", "device_start", args.label)
    out.mkdir(parents=True, exist_ok=True)
    results, failed = {}, []
    for name in args.rounds:
        began = time.monotonic()
        results[name] = {"apart": round_apart, "second": round_second, "running": round_running}[name]()
        results[name]["seconds"] = round(time.monotonic() - began, 1)
        bad = [check for check, ok in results[name]["checks"].items() if not ok]
        failed += [f"{name}: {check}" for check in bad]
        told = results[name].get("median") or results[name]["runs"]
        print(f"{name:8} {'FAIL ' + ', '.join(bad) if bad else 'pass'} in {results[name]['seconds']} s\n  "
              f"{json.dumps(told)[:1500]}", flush=True)
    (out / "summary.json").write_text(json.dumps({"results": results, "failed": failed}, indent=2), encoding="utf-8")
    print("DEVICE START VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
