"""A capture of a program the graphics driver has never compiled (24 Dec, the drawing core's audit, finding 5).

The capture asked the core to make its whole program in the first record, so the render thread compiled every shader
inside one hidden frame while the core's own compile threads worked on the same ones. After a bake of a heavy mode that
frame outlived its 60 s, the process's one hidden host was wedged, every later capture refused, and the process ended
under the driver (Concrete Rain's tests, 23 Dec). Now the first record queues the compiles and the program is made once
they are done.

Cold without touching a cache: Bubble's own fragment, baked with a number no driver has seen. Control: the capture
before the change, where the render thread's longest create is as long as the compile itself.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys

import pytest


def _salted_pack(source, folder) -> bytes:
    """``source`` baked with a constant of this run in it, which its picture never shows."""
    from tools.regen_qrc import _bake_quick_shader, quick_shader_baker, quick_shader_targets
    from widgets.spotify_visualizer.shaders import compose_shader_source

    text, entry = compose_shader_source(source), "void main() {"
    assert text.count(entry) == 1
    salted = folder / source.name
    salted.write_text(text.replace(entry, f"{entry}\n    if (gl_FragCoord.x < -{1 + secrets.randbelow(1 << 30)}.0) discard;"),
                      encoding="utf-8")
    baked = folder / f"{source.name}.qsb"
    _bake_quick_shader(quick_shader_baker(sys.executable), salted, baked, quick_shader_targets(), subprocess.run)
    return baked.read_bytes()


def _compiled_ms(core) -> float:
    """What the core's compile threads have compiled so far, every device."""
    return sum(float(service["primes"]["prime_ms"]) for service in core.job_services_state()["services"])


@pytest.mark.qt
def test_a_cold_program_is_compiled_beside_the_captures_frames_not_in_them(native_core, monkeypatch, tmp_path):
    from rendering.native import program_values, shader_packs
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from tests.test_native_bubble import _logical
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    pack = program_values.mode_fragment_pack_path("bubble")
    known = os.stat(pack)
    salted = _salted_pack(pack.with_suffix(""), tmp_path)
    monkeypatch.setitem(shader_packs._PACKS, pack, ((known.st_mtime_ns, known.st_size), salted))
    assert program_values.mode_fragment_pack("bubble") == salted

    size, capture = (520, 280), NativeFrameCapture()
    snapshot = studio_snapshot(_logical(ambient=False), studio_presentation("bubble", size, None, (), dpr=1.0), 1)
    before = _compiled_ms(native_core)
    try:
        rows = capture.capture(snapshot, CaptureIdentity("bubble"), size)
        status = capture.route.trace_composite.content_status()
        if not native_core.job_services_state()["services"]:
            pytest.skip("this device has no compile thread")
    finally:
        capture.close()
    compiled, longest = _compiled_ms(native_core) - before, status.max_create_ns / 1e6
    assert rows.any() and status.warm_pending == 0
    assert compiled > 20.0, compiled                                  # the salt made the driver work
    assert longest < 0.25 * compiled, (longest, compiled)
