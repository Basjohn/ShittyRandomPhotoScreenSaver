"""The proof that a product has the module for its own sounds and can play both (``--app-sound-probe REPORT.json``, a worker of
``main.main()``). It takes the module from the product's own folder and lets both sounds play into memory. Nothing is heard:
no device is asked for, and a worker is never admitted (``admission.py``).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from array import array
from pathlib import Path

from core.audio import core_module
from core.audio.news import wait
from core.audio.sound_paths import DEFAULT_NOTIFICATION_SOUND_RELATIVE, JEDI_MODE_SOUND_RELATIVE
from core.build_profile import is_compiled_runtime

RATE, SECONDS = 48000, 5        # longer than either sound


def _heard(core: core_module.AudioCore, path: Path) -> str:
    """"ok", or why this file is not heard from its beginning to its end."""
    engine = core.module.Engine(rate=RATE)
    try:
        engine.command(1, "track", track=1, path=str(path))
        state = engine.state()          # the engine may not even have looked at the command yet
        while state["phase"] in ("empty", "opening") and all(one["kind"] == "done" for one in state["results"]):
            if not wait(engine.event(), 20):
                return "FAILED: it is not opened"
            state = engine.state()
        if state["phase"] != "paused":
            return f"FAILED: {[one['reason'] for one in state['results']]}"
        engine.command(2, "play")
        loudest = max(map(abs, array("f", engine.advance(RATE * SECONDS))))
        if loudest < 0.05:
            return f"FAILED: its loudest sample is {loudest}"
        return "ok" if engine.state()["phase"] == "ended" else "FAILED: it does not end"
    finally:
        engine.close()


def probe() -> dict:
    root = Path(__file__).resolve().parents[2]
    report: dict = {"frozen": is_compiled_runtime(), "executable": sys.executable, "runtime_root": str(root)}
    try:
        core = core_module.load()
    except core_module.AudioCoreUnavailable as exc:
        return {**report, "checks": {"load": f"FAILED: {exc.reason}"}, "ok": False}
    checks = {"load": "ok", **{Path(sound).name: _heard(core, root / sound)
                               for sound in (DEFAULT_NOTIFICATION_SOUND_RELATIVE, JEDI_MODE_SOUND_RELATIVE)}}
    if report["frozen"]:
        checks["module inside the build"] = "ok" if core.path.resolve().is_relative_to(root) else f"FAILED: {core.path}"
    return {**report, "checks": checks, "ok": set(checks.values()) == {"ok"}, "runtime_info": dict(core.info),
            "module_path": str(core.path.resolve()), "module_sha256": hashlib.sha256(core.path.read_bytes()).hexdigest()}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report", type=Path)
    path = parser.parse_args(argv).report
    try:
        report = probe()
    except Exception as exc:            # the probe itself broke: the report says so
        report = {"frozen": is_compiled_runtime(), "ok": False, "checks": {"probe": f"FAILED: {type(exc).__name__}: {exc}"}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["ok"] else 1
