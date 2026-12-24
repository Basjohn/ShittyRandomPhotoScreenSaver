"""Run by ``test_visualizer_engine_paced.py`` in a process of its own: which modules a mode's own steps load.

``python _first_steps_probe.py MODE`` plays half a second of the shipped clip through the engine session's cadence and prints
one line for each import made inside a step that found its module not loaded yet.
"""
from __future__ import annotations

import builtins
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(mode: str) -> None:
    from core.visualizer_engine.engine_worker import EngineSession
    from tools.visualizer_replay import live_engine_gate as gate

    body, load, here, loaded = EngineSession._paced_step_body, builtins.__import__, threading.local(), []

    def watched(name, *args, **kwargs):
        if not getattr(here, "stepping", False):
            return load(name, *args, **kwargs)
        before = set(sys.modules)
        here.stepping = False               # what this one loads in turn is its own
        try:
            return load(name, *args, **kwargs)
        finally:
            here.stepping = True
            new = set(sys.modules) - before
            if new:
                caller = sys._getframe(1)
                loaded.append(f"{Path(caller.f_code.co_filename).name}:{caller.f_lineno} loads {name} ({len(new)})")

    def step(session, now):
        here.stepping = True
        try:
            return body(session, now)
        finally:
            here.stepping = False

    EngineSession._paced_step_body = step
    builtins.__import__ = watched
    try:
        verdict = gate.paced_in_process(*gate.paced_pcm(3.0), mode, seconds=0.5)
    finally:
        builtins.__import__ = load
    print("steps", verdict["steps"])
    print("\n".join(loaded))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main(sys.argv[1])
