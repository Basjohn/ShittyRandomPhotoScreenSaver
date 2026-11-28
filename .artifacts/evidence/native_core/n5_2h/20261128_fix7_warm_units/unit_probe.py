"""Fix 7 probe: per transition, in a fresh interpreter with bytecode cached, every product warm unit's GUI-thread cost,
whether OpenGL got loaded (and by which unit), and the run's start / first-frame cost after the warm-up.

Usage: python unit_probe.py <out.json>            (driver: compileall, then one child per transition)
       python unit_probe.py --child <transition_id>
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


def _env() -> dict:
    env = dict(os.environ)
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def child(transition_id: str) -> None:
    import transition_warm_first_run_child as base

    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    from rendering.quick.render import native_background
    from rendering.quick.render.background_item import BackgroundRenderItem
    from rendering.quick.transitions.state import TransitionRun
    from tools.transition_contact_sheet import production_transition_spec

    base._count_builds()
    native_background.NativeBackgroundLayer._arm = lambda self, signal: None
    native_background._fade_ms = lambda: 0
    from types import SimpleNamespace

    layer = native_background.NativeBackgroundLayer(SimpleNamespace(mode=lambda _item: base._Mode()), base._Item())
    source, destination = base._image("a", 40), base._image("b", 200)
    layer.present(source)
    spec = production_transition_spec(transition_id, 1000)
    request = spec.build_request(runtime_generation=0, source_image=source, destination_image=destination)
    run = TransitionRun.start(run_id=1, request=request, start_ns=1_000_000_000)
    gl_before = "OpenGL" in sys.modules
    item = BackgroundRenderItem()
    item._native_layer = layer
    units = []
    while (unit := item._gui_warm_unit(transition_id)) is not None and len(units) < 64:
        before, started = set(sys.modules), time.perf_counter()
        unit()
        ms = (time.perf_counter() - started) * 1000.0
        new = sorted(set(sys.modules) - before)
        units.append({"ms": round(ms, 2), "first": next((n for n in new if n.startswith("rendering.")), new[:1]),
                      "n": len(new), "gl": "OpenGL" in new})
    now = {"ns": run.start_ns}
    layer._clock_ns = lambda: now["ns"]
    started = time.perf_counter()
    layer.transition(run)
    start_ms = (time.perf_counter() - started) * 1000.0
    ticks = []
    for step in range(1, 6):
        now["ns"] = run.start_ns + (run.end_ns - run.start_ns) * step // 6
        started = time.perf_counter()
        layer.tick()
        ticks.append(round((time.perf_counter() - started) * 1000.0, 2))
    drawn = layer.runs == 1 and layer.ticks == 5
    layer.close()
    del app
    print(json.dumps({"id": transition_id, "gl_at_start": gl_before, "gl_end": "OpenGL" in sys.modules,
                      "units": units, "start_ms": round(start_ms, 2), "ticks": ticks, "drawn": drawn}))


def main() -> None:
    out = Path(sys.argv[1])
    subprocess.run([sys.executable, "-m", "compileall", "-q", str(ROOT / "rendering"), str(ROOT / "core"),
                    str(ROOT / "engine"), str(ROOT / "tools"), str(ROOT / "tests" / "transition_warm_first_run_child.py")],
                   env=_env(), cwd=str(ROOT), capture_output=True)
    from rendering.quick.transitions import implementation_registry as registry

    ids = sorted(registry._BY_ID)
    results = []
    for transition_id in ids:
        rows = []
        for _ in range(2):           # the first child also writes any missing bytecode
            done = subprocess.run([sys.executable, __file__, "--child", transition_id], env=_env(), cwd=str(ROOT),
                                  capture_output=True, text=True, timeout=300)
            if done.returncode != 0:
                rows.append({"id": transition_id, "error": done.stderr[-800:]})
                break
            rows.append(json.loads(done.stdout.strip().splitlines()[-1]))
        results.append(rows[-1])
    out.write_text(json.dumps(results, indent=1))
    for row in results:
        if "error" in row:
            print(row["id"], "ERROR", row["error"][-200:].replace("\n", " | "))
            continue
        worst = max(row["units"], key=lambda u: u["ms"]) if row["units"] else {"ms": 0, "first": "-"}
        gl = [u["first"] for u in row["units"] if u["gl"]]
        print(f"{row['id']:22s} units={len(row['units']):2d} max={worst['ms']:7.2f} ({worst['first']}) "
              f"start={row['start_ms']:7.2f} tick_max={max(row['ticks']):6.2f} gl={row['gl_end']} via={gl} drawn={row['drawn']}")


if __name__ == "__main__":
    if sys.argv[1] == "--child":
        child(sys.argv[2])
    else:
        main()
