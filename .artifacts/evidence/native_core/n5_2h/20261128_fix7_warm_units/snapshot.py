"""Dump every upper-case shader name of the heavy program modules and each transition's native scene passes.

Usage: python snapshot.py <out.json>
"""
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
PROGRAMS = ("crumble_program", "exploding_tiles_program", "glass_shatter_program", "blockspin_program",
            "pixel_accretion_program", "jigsaw_program", "blinds_slats_program")
TRANSITIONS = ("crumble", "exploding_tiles", "glass_shatter", "block_spins", "pixel_accretion", "jigsaw", "blinds")
out = {}
for name in PROGRAMS:
    text = (ROOT / "rendering" / "gl_programs" / f"{name}.py").read_text(encoding="utf-8")
    module = importlib.import_module(f"rendering.gl_programs.{name}")
    for attr in sorted(set(re.findall(r"\b([A-Z][A-Z0-9_]*)\b", text))):
        try:
            value = getattr(module, attr)
        except AttributeError:
            continue
        if isinstance(value, (str, tuple, int, float)) or type(value).__name__ == "Scene3DBlockLayout":
            out[f"{name}.{attr}"] = repr(value)
from rendering.quick.transitions import implementation_registry as registry  # noqa: E402

for tid in TRANSITIONS:
    module = importlib.import_module(registry._BY_ID[tid].module_name)
    renderer = module.create_transition_renderer()
    out[f"passes.{tid}"] = repr(type(renderer).native_scene_passes())
Path(sys.argv[1]).write_text(json.dumps(out, indent=0, sort_keys=True))
print(len(out), "entries")
