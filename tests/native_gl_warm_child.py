"""Child process of ``test_native_gl_warm.py`` on the built module (a fresh interpreter: the warmer is process-wide and
its stop is final). Hidden only: the warmer's offscreen surface is the one native object made, no window is shown.
Qt's standard paths run in test mode, so its program binary cache is the test cache, never the product's.

Usage: python tests/native_gl_warm_child.py MODULE_DIR {main|setup_fail|exit}

``main``: duplicates, the built-ins, the lone fragments' triangle, a submit before and after stop, and the first
submit's GUI-thread cost (after one context exists, as the display windows' do in the product: a process's first
context alone costs ~250 ms here). ``setup_fail``: a default format no context can have, so the warmer's setup fails.
``exit``: the application destroyed without exec() or a stop. Prints one JSON object.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DRAIN_S = 120.0
_UV_INPUT = re.compile(rb"\bin\s+(?:highp\s+|mediump\s+)?vec2\s+(vUv|v_uv)\s*;")


def _fragment_uv(pack: bytes) -> str | None:
    """The uv a lone fragment pack reads, from its GLSL text (Qt's own reflection is not bound by PySide)."""
    from PySide6.QtGui import QShader, QShaderKey, QShaderVersion

    shader = QShader.fromSerialized(pack)
    for version in (430, 330, 150):
        code = shader.shader(QShaderKey(QShader.Source.GlslShader, QShaderVersion(version))).shader()
        if code:
            found = _UV_INPUT.search(bytes(code))
            return found.group(1).decode() if found else None
    return None


def _stage_sets() -> list[tuple[bytes, ...]]:
    from rendering.quick.render.native_background import gl_warm_sets, native_transition_renderer

    sets: list[tuple[bytes, ...]] = []
    for transition_id in ("crumble", "crossfade", "burn", "jigsaw", "liquid_lens", "glass_shatter"):
        renderer = native_transition_renderer(transition_id)
        if renderer is not None:
            sets.extend(s for s in gl_warm_sets(renderer) if s not in sets)
    return sets


def _drain(core, deadline_s: float = DRAIN_S) -> dict:
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + deadline_s
    while True:
        state = core.gl_shader_warm_state(True)
        done = state["linked"] + state["failed"] + state["skipped"]
        if (state["pending"] == 0 and done >= state["queued"]) or state["setup_error"] or time.monotonic() > end:
            return state
        QCoreApplication.processEvents()
        time.sleep(0.02)


def _submit(core, sets) -> dict:
    try:
        return {"queued": core.gl_shader_warm(sets), "error": None}
    except RuntimeError as exc:
        return {"queued": None, "error": str(exc)}


def main_scenario(core) -> dict:
    sets = _stage_sets()
    singles = [s for s in sets if len(s) == 1 and _fragment_uv(s[0]) is not None]
    others = [s for s in sets if s not in singles]
    first_set, second_set = others[0], others[1]
    from PySide6.QtGui import QOpenGLContext, QSurfaceFormat

    existing = QOpenGLContext()                    # the windows' contexts in the product: the driver is warm
    existing.setFormat(QSurfaceFormat.defaultFormat())
    existing.create()
    del existing
    began = time.perf_counter()
    first = core.gl_shader_warm([first_set, first_set, second_set])
    first_ms = (time.perf_counter() - began) * 1000.0
    after_first = core.gl_shader_warm_state(False)
    again = core.gl_shader_warm([first_set, second_set])
    changed = (bytes(first_set[0][:-1]) + bytes([first_set[0][-1] ^ 1]),) + tuple(first_set[1:])
    drained = _drain(core)
    # The lone fragments' triangle: each pair's entry in the log is the core's choice (fragmentUv).
    by_uv = {}
    for s in singles:
        by_uv.setdefault(_fragment_uv(s[0]), s)
    pairing_sets = list(by_uv.values())
    pairing_queued = core.gl_shader_warm(pairing_sets)
    paired = _drain(core)
    log = paired.get("log", [])
    entries = log[-len(pairing_sets):] if pairing_sets else []
    pairing = [{"uv": uv, "stages": entry["stages"], "ok": entry["ok"]}
               for uv, entry in zip(by_uv, entries)]
    before_stop = _submit(core, [others[2]])
    off_thread = None
    if "exited" in _drain(core):                   # a module that refuses a stop off the GUI thread (older ones obey it)
        import threading

        caught = []

        def stop_off_thread():
            try:
                core.module.gl_shader_warm_stop()
                caught.append(None)
            except RuntimeError as exc:
                caught.append(str(exc))

        worker = threading.Thread(target=stop_off_thread)
        worker.start()
        worker.join(30)
        off_thread = {"error": caught[0] if caught else "no answer",
                      "stopped_after": core.gl_shader_warm_state(False)["stopped"]}
    began = time.perf_counter()
    core.module.gl_shader_warm_stop()
    stop_ms = (time.perf_counter() - began) * 1000.0
    stopped = core.gl_shader_warm_state(False)
    after_stop = _submit(core, [others[3]])
    return {"first": first, "first_submit_ms": round(first_ms, 3), "again": again, "after_first": after_first,
            "changed_is_new": changed != first_set, "drained": {k: v for k, v in drained.items() if k != "log"},
            "pairing_queued": pairing_queued, "pairing": pairing, "before_stop": before_stop, "off_thread": off_thread,
            "stop_ms": round(stop_ms, 3), "stopped": stopped, "after_stop": after_stop}


def setup_fail_scenario(core) -> dict:
    from PySide6.QtGui import QSurfaceFormat

    sets = [s for s in _stage_sets()]
    impossible = QSurfaceFormat.defaultFormat()
    # Windows' OpenGL makes no OpenVG context (a 9.9 or stereo request falls back to 4.6): the warmer's setup fails.
    impossible.setRenderableType(QSurfaceFormat.RenderableType.OpenVG)
    QSurfaceFormat.setDefaultFormat(impossible)
    first = core.gl_shader_warm(sets[:2])
    failed = _drain(core)
    later = _submit(core, sets[2:3])
    return {"first": first, "failed": {k: v for k, v in failed.items() if k != "log"}, "later": later,
            "after": core.gl_shader_warm_state(False)}


def exit_scenario(core, app) -> dict:
    """The application destroyed with no exec() (so no aboutToQuit) and no stop: the warmer is joined anyway."""
    first = core.gl_shader_warm(_stage_sets()[:1])
    drained = _drain(core)
    app.shutdown()                                 # the QGuiApplication's destructor, here and now
    return {"first": first, "linked": drained["linked"], "after_exit": core.gl_shader_warm_state(False)}


def run(module_dir: Path, scenario: str) -> dict:
    from rendering.quick.bootstrap import configure_quick_graphics

    configure_quick_graphics(reason="gl-warm-child", backend="opengl")
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtGui import QGuiApplication

    QStandardPaths.setTestModeEnabled(True)        # Qt's shader cache under its test location, not the product's
    app = QGuiApplication([sys.argv[0]])
    from rendering import native

    core = native.load(module_dir)
    if core.gl_shader_warm_state() is None:
        return {"skip": "the module has no OpenGL warmer"}
    if scenario == "exit":
        result = exit_scenario(core, app)
    else:
        result = main_scenario(core) if scenario == "main" else setup_fail_scenario(core)
        del app
    result["module_path"] = str(core.path)
    return result


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2])))
