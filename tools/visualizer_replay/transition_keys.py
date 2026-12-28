"""Small keyed proofs that every transition still draws the picture it drew: ``pixel_keys.py`` for transitions.

    transition_keys.py check [KEY ..]             draw the stored pictures again and name every one that moved
    transition_keys.py take KEY .. --why TEXT     take only these keys anew, or for the first time (``every`` too)
    transition_keys.py list                       what is stored, and what has no key yet

Each key is one transition, or one of its styles or directions that is a picture of its own (``KEYS``), drawn by the core
on Vulkan as the product draws it (``tools/native_transition_capture.py``, hidden) between two pictures made in code, at
three points of its way. The store holds the complete parameters it is drawn with, its seed among them, so no default and
no preset moves a key; a transition's parameters are written once, and a variant lays its row of ``KEYS`` over them. Of
each picture only the sums of its parts are kept.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from contextlib import nullcontext
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.visualizer_replay.pixel_keys import PARTS, card, files_sum, held_today, moved_parts, path_of, picture_sums, stored, write  # noqa: E402

STORE = "transitions"
SHADERS = ROOT / "rendering" / "quick" / "qml" / "shaders"
SIZE, POINTS, DURATION_MS, SEED = (1280, 720), (0.2, 0.45, 0.75), 2400, 713
MOVING = {"motion_blur": True, "motion_trails": True}

#: A key's name begins with its transition's id; ``to`` is the run's direction, the rest its parameters.
KEYS: dict[str, dict] = {
    "beam": {"sparks": True}, "beam_plain": {"to": "up", "sparks": False, "scorch": 1.0},
    "blinds": {"to": "horizontal", "style": "slats", "slats": 16, "gloss": 0.5, "detail": "High", "samples": 4},
    "blinds_vertical": {"to": "vertical", "style": "slats", "slats": 40, "gloss": 1.0, "detail": "High", "samples": 4},
    "blinds_flat": {"to": "diagonal", "style": "flat", "feather": 0.3},
    "block_spins": {"to": "left", "edge_glass": "Off"}, "block_spins_glass": {"to": "up", "edge_glass": "Both", **MOVING},
    "burn": {"direction": 0, "flames": False, "ember_veins": False, "smoke_enabled": False, "ash_enabled": False},
    "burn_all": {"direction": 4, "flames": True, "ember_veins": True, "smoke_enabled": True, "ash_enabled": True},
    "capillary_bloom": {"sources": 1}, "capillary_bloom_six": {"sources": 6, "fibres": 1.0},
    "chromatic_shear": {"to": "horizontal"}, "chromatic_shear_diagonal": {"to": "diagonal", "slices": 14},
    "crossfade": {},
    "crumble": {}, "crumble_moving": {"collisions": True, "debris": 1.0, **MOVING},
    "cube_turn": {"to": "left"}, "cube_turn_up": {"to": "up", "gloss": 1.0},
    "cube_turn_plain": {"to": "right", "detail": "Low", "samples": 1},
    "depth_cascade": {"shadows": True}, "depth_cascade_up": {"to": "up", "cards": 14, "shadows": False},
    "disintegrate": {"to": "right"}, "disintegrate_diagonal": {"to": "diag_tl_br", "grain_size": 2, "wind": 2.0},
    "edge_bloom": {"color_source": "each", "glow": 1.0}, "edge_bloom_next": {"color_source": "next", "glow": 1.0},
    "edge_bloom_custom": {"color_source": "custom", "color": [0.2, 0.8, 1.0], "glow": 1.0},
    "exploding_tiles": {"bloom": 0.0}, "exploding_tiles_bloom": {"to": "center_out", "bloom": 1.0, **MOVING},
    "glass_shatter": {}, "glass_shatter_moving": {"to": "center_out", "refraction": 1.0, "dispersion": 1.0, **MOVING},
    "jigsaw": {"order": "top_left"}, "jigsaw_unordered": {"order": "unordered", "pieces": 150},
    "liquid_lens": {}, "liquid_lens_flood": {"stops": 1, "refraction": 1.0, "dispersion": 1.0},
    "liquid_lens_stops": {"stops": 8, "refraction": 0.0, "dispersion": 0.0},
    "melt_drip": {"to": "top_left"}, "melt_drip_center_in": {"to": "center_in", "gloss": 1.0, "depth": 1.0},
    "membrane": {"to": "right"}, "membrane_up": {"to": "up", "gloss": 1.0},
    "page_curl": {"to": "top_left"}, "page_curl_edge": {"to": "right"},
    "particle": {"mode": 0, "direction": 0}, "particle_swirl": {"mode": 1, "swirl_order": 1, "wobble": True},
    "particle_converge": {"mode": 2, "use_3d_shading": False, "texture_mapping": False},
    "pixel_accretion": {"to": "right"}, "pixel_accretion_moving": {"to": "diag_tr_bl", "tile_size": 32, **MOVING},
    "ripple": {},
    "slide": {"to": "left", "motion_style": "Linear"}, "slide_elastic": {"to": "right", "motion_style": "Elastic"},
    "slide_wobble": {"to": "down", "motion_style": "Wobble"}, "slide_flex": {"to": "left", "motion_style": "Flex"},
    "slide_push": {"to": "up", "motion_style": "Perspective Push"},
    "surface_tension": {}, "surface_tension_pools": {"pools": 20, "gloss": 1.0},
    "vhs": {"to": "down", "noise": 1.0}, "vhs_tracking": {"to": "down", "tracking": 1.0, "bleed": 1.0, "noise": 1.0},
    "volumetric_dissolve": {"to": "right"}, "volumetric_dissolve_center": {"to": "center_out", "mist": 1.0, "depth": 1.0},
    "warp_dissolve": {}, "wipe": {"to": "left_to_right"}, "wipe_diagonal": {"to": "diag_tr_bl"},
}


def transition_of(key: str) -> str:
    from rendering.transition_registry import iter_transition_descriptors

    return max((item.stable_id for item in iter_transition_descriptors() if f"{key}_".startswith(f"{item.stable_id}_")), key=len)


def packs_sum() -> str:
    """One sum over what a transition is drawn with: its shader packs, the background's and the core's ABI."""
    return files_sum([*sorted((SHADERS / "transitions").glob("*.qsb")), SHADERS / "background_layer.frag.qsb"])


def drawn(store: dict, keys: list[str], pictures: Path | None = None) -> tuple[dict, dict]:
    """(key -> the sums of its pictures, the card and driver); a transition the store does not know yet gets its
    parameters written there from the product's own resolver."""
    from tools.visualizer_live_check import isolate_profile_paths

    with tempfile.TemporaryDirectory(prefix="srpss_transition_keys_", ignore_cleanup_errors=True) as profile:
        isolate_profile_paths(Path(profile))
        import numpy
        from rendering.quick.transitions.state import TransitionRequest, TransitionRun
        from tools.native_transition_capture import NativeTransitionCapture

        if pictures is not None:
            pictures.mkdir(parents=True, exist_ok=True)
        capture, sums = NativeTransitionCapture(*store["size"]), {}
        try:
            for number, key in enumerate(keys, 1):
                name = transition_of(key)
                if name not in store["parameters"]:
                    asked = capture.production_run(name, DURATION_MS, seed=SEED).request
                    store["parameters"][name] = {"to": asked.direction, **asked.parameter_dict()}
                values = {k: tuple(v) if isinstance(v, list) else v for k, v in {**store["parameters"][name], **KEYS[key]}.items()}
                request = TransitionRequest(0, name, name, False, store["duration_ms"], values.pop("to"), values,
                                            *capture._presentation_images("transition_keys"))
                run, sums[key] = TransitionRun.start(run_id=number, request=request, start_ns=0), []
                for point in store["points"]:
                    image, _ms = capture.render(run, point)
                    sums[key].append(picture_sums(numpy.asarray(image)))
                    if pictures is not None:
                        image.convert("RGB").save(pictures / f"{key}_{point}.png")
            return sums, card()
        finally:
            capture.close()


def check(keys: list[str], pictures: Path | None) -> int:
    store, begun = stored(STORE), time.perf_counter()
    asked = keys or list(store["entries"])
    sums, on = drawn(store, asked, pictures)
    moved = {key: [(point, len(moved_parts(a, b))) for point, a, b in zip(store["points"], store["entries"][key]["pictures"], sums[key], strict=True) if a != b]
             for key in asked}
    moved = {key: what for key, what in moved.items() if what}
    print(f"transitions: {'SAME' if not moved else 'MOVED: ' + ', '.join(moved)}; {len(asked)} keys, {time.perf_counter() - begun:.0f} s")
    for key, what in moved.items():
        print(f"   {key}: " + "; ".join(f"at {point}, {parts} of {PARTS[0] * PARTS[1]} parts" for point, parts in what))
    if moved and on != store["card"]:
        print(f"   drawn on {on}, taken on {store['card']}: draw the tree before the change here to know which of the two it is")
    if not moved and not keys:
        held_today(STORE, store, packs_sum(), on)
    return min(len(moved), 1)


def take(keys: list[str], why: str, pictures: Path | None) -> int:
    store = stored(STORE) if path_of(STORE).is_file() else {"size": list(SIZE), "points": list(POINTS), "duration_ms": DURATION_MS, "card": {}, "packs": "",
                                                            "parameters": {}, "entries": {}}
    keys = list(KEYS) if keys == ["every"] else keys
    sums, on = drawn(store, keys, pictures)
    entries = {**store["entries"], **{key: {"taken": date.today().isoformat(), "why": why, "pictures": sums[key]} for key in keys}}
    store["entries"] = {key: entries[key] for key in KEYS if key in entries}
    if set(keys) >= set(store["entries"]):
        store.update(card=on, packs=packs_sum())
    write(STORE, store)
    print(f"transitions: took {', '.join(keys)}; {path_of(STORE).stat().st_size} bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("do", choices=("check", "take", "list"))
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--why", default="", help="take: what changed the look, in a few words")
    parser.add_argument("--pictures", type=Path, help="keep the drawn pictures here, to look at")
    args = parser.parse_args(argv)
    if args.do == "list":
        has = stored(STORE)["entries"] if path_of(STORE).is_file() else {}
        print("\n".join(f"{key}: {has[key]['why'] if key in has else 'no key yet'}" for key in KEYS))
        return 0
    if args.do == "take" and not (args.keys and args.why):
        parser.error("take names its keys and --why")
    from tools.evidence_media import evidence_workspace

    with evidence_workspace("transition_keys", args.pictures) if args.pictures else nullcontext() as pictures:
        return take(args.keys, args.why, pictures) if args.do == "take" else check(args.keys, pictures)


if __name__ == "__main__":
    raise SystemExit(main())
