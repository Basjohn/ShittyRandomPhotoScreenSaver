"""Neon Lake drawn after a change of land is the new land's picture whole: its shoreline and Growth's sites follow the
heights (R-302).

The heights reach the card by an upload job, records after the record that names them; the work the core does once per
land (``neon_shore``, ``neon_growth_sites``) ran at that first record, over the land before it, and was kept: the live
card showed the last preset's lake in the new land. Captures prepare a frame whole and never showed it, so the child
process here (Vulkan, whose job service the product uploads through) turns that off. Test-owned land, hidden host,
nothing shown.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SIZE = (480, 300)
_T = "shockwave_grid_terrain"


def _lake(at_u: float, at_v: float, radius: float) -> dict:
    """Level land with one round lake and a hill on its far side from the middle."""
    import numpy as np

    from rendering.gl_programs.heightfield import normalize_heightfield

    n = 65
    v, u = np.meshgrid(np.linspace(0.0, 1.0, n), np.linspace(0.0, 1.0, n), indexing="ij")
    land = 0.12 + 0.5 * np.exp(-((u - (1.0 - at_u)) ** 2 + (v - 0.75) ** 2) / 0.01)
    land[np.hypot(u - at_u, v - at_v) < radius] = 0.0
    return normalize_heightfield({"version": 1, "size": n, "heights": np.clip(land, 0.0, 1.0).ravel().tolist()})


def _snapshot(land: dict):
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot

    settings = {**frozen_visualizer_settings("shockwave_grid"), _T: land, f"{_T}_reaction_enabled": True,
                f"{_T}_reaction_strength": 1.0, f"{_T}_growth": 1.0, "shockwave_grid_sky_enabled": False}
    return _build_spectrum_preview_snapshot(width=SIZE[0], height=SIZE[1], mode="shockwave_grid", settings=settings)


def _child() -> dict:
    import numpy as np

    from rendering.quick import bootstrap

    bootstrap.configure_quick_graphics(backend="vulkan", reason="neon land switch test")
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication(["neon-land-switch"])
    bootstrap.start_quick_backend()
    from tools.neon_lake_capture import _draw, open_capture

    first, second = _snapshot(_lake(0.3, 0.35, 0.16)), _snapshot(_lake(0.7, 0.45, 0.2))

    def drawn(capture, snapshot, times):
        for _ in range(times):
            rows = _draw(capture, snapshot, *SIZE, SIZE)
        return rows[..., :3].astype(int)

    capture = open_capture(SIZE, 1.0)
    before = drawn(capture, first, 2)
    item = capture._route._content.item
    item.diagnostic_warm_all(False)                                     # the product's way: an upload job
    switched = drawn(capture, second, 12)
    jobs = item.state()["texture_jobs"]
    capture.close()
    capture = open_capture(SIZE, 1.0)
    alone = drawn(capture, second, 3)
    capture.close()
    bootstrap.close_native_hidden_host()
    del app
    return {"submitted": jobs["submitted"], "committed": jobs["committed"],
            "changed": float((np.abs(before - alone).max(axis=2) > 24).mean()),
            "stale": float((np.abs(switched - alone).max(axis=2) > 24).mean())}


def test_a_new_land_is_drawn_as_if_it_had_been_the_first():
    from rendering.native import loader

    if os.name != "nt" or not (ROOT / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd").is_file():
        pytest.skip("the native core module is not built here")
    done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=90)
    assert done.returncode == 0, done.stderr[-3000:]
    found = json.loads(done.stdout.strip().splitlines()[-1])
    assert found["submitted"] and found["committed"], f"the land must arrive by a job for this to mean anything: {found}"
    assert found["changed"] > 0.05, f"the two lands must look different for this to mean anything: {found}"
    assert found["stale"] < 0.02 * found["changed"], f"the card still shows the land before: {found}"


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    print(json.dumps(_child()), flush=True)
