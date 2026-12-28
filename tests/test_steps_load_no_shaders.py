"""No step loads a ``*_glsl`` module or ``portable``: the numbers steps share with the shaders live in modules of their own.

The engine's process draws nothing, and turning shader text into its portable form takes longer than several steps: a click on the
Visualizer for Extruded Bubble let the fading picture stand still for it (``Docs/Tasks/QoL.md``,
``numbers-without-shaders``). A new interpreter for each mode does what the engine's process does for a click, loads
what the mode steps with, and then ticks real frames of a recording, so an import inside a step is seen too."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

ROOT = Path(__file__).resolve().parents[1]

#: What a mode's own settings are changed to for a scene whose steps go another way.
_SCENES = {
    "extruded_bubble": {
        "as frozen": {},
        "on the shelf": {"extruded_bubble_light_type": "Sunlit Surface", "extruded_bubble_kelp": True,
                         "extruded_bubble_kelp_ground": "Shelf"},
        "lumps of ice, one bubble leads": {"extruded_bubble_ice": True, "extruded_bubble_ice_chunks": [0.5, 1.0],
                                           "extruded_bubble_leader": True, "extruded_bubble_emission_geometry": "SCENE"},
    },
}

_PROBE = r"""
import json, sys

mode, scenes = sys.argv[1], json.loads(sys.argv[2])


def texts():
    return sorted(name for name in sys.modules if name.endswith("_glsl") or name == "rendering.gl_programs.portable")


from core.framed_view import VIEW_MESSAGE_VERSION
from core.visualizer_engine.engine_worker import EngineSession
from core.visualizer_engine.packet_mailbox import PacketMailbox
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from tools.expanded_visualizer_evidence import shipped_clip

clip, report = shipped_clip(1.0), {"at first": {"texts": texts()}}
for scene, changed in scenes.items():
    settings = {**frozen_visualizer_settings(mode), **changed}
    reader = PacketMailbox(role="reader")
    session = EngineSession(mapping=reader.mapping_name, mode=mode, runtime_generation=1, settings=settings)
    try:
        session.prepare_mode(mode)
        loaded = texts()
        session.set_view(version=VIEW_MESSAGE_VERSION, extent=(400.0, 300.0), rotations={}, display_motion_span_px=300.0)
        frames = 0
        for feature in clip.frames:
            session.tick(feature)
            frames += reader.take() is not None
    finally:
        session.close()
        reader.close()
    report[scene] = {"texts": loaded, "frames": frames, "texts after its steps": texts()}
    if mode == "extruded_bubble":
        from core.extruded_ice import ice_leads
        from core.extruded_shelf import on_shelf

        report[scene]["is"] = [on_shelf(settings), ice_leads(settings)]
print(json.dumps(report))
"""


def _run(mode: str) -> dict:
    scenes = _SCENES.get(mode, {"as frozen": {}})
    out = subprocess.run([sys.executable, "-c", _PROBE, mode, json.dumps(scenes)], cwd=ROOT, capture_output=True,
                         text=True, timeout=300)
    assert out.returncode == 0, (mode, out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_no_modes_steps_load_glsl_modules_or_the_conversion():
    modes = [entry.mode_id for entry in iter_all_visualizer_mode_descriptors()]
    assert set(_SCENES) <= set(modes)
    with ThreadPoolExecutor(3) as pool:
        reports = dict(zip(modes, pool.map(_run, modes)))
    brought = {(mode, scene, when): names for mode, report in reports.items() for scene, found in report.items()
               for when, names in found.items() if when.startswith("texts") and names}
    assert not brought, brought
    for mode, report in reports.items():
        for scene, found in report.items():
            assert scene == "at first" or found["frames"] > 30, (mode, scene, found)
    bubble = reports["extruded_bubble"]
    assert bubble["on the shelf"]["is"][0] and bubble["lumps of ice, one bubble leads"]["is"][1]     # the scenes are those
