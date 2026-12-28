"""Small keyed proofs that a Visualizer mode still draws the picture it drew (Docs/Guides/Visualizer_Proofs.md 2).

    pixel_keys.py check [MODE ..] [--feature NAME ..]    draw the stored pictures again and name every one that moved
    pixel_keys.py take MODE --feature NAME .. --why TEXT take only these keys anew, or for the first time (``all`` too)
    pixel_keys.py drop MODE --feature NAME ..            a feature that is gone takes its key along
    pixel_keys.py list                                   what is stored, and what has no key yet

A mode's proof is a few pictures from recorded music, drawn from the frozen settings of its reactivity proof, never from
a preset; a mode without such a proof (Concrete Rain) keeps its own settings in its store. Each entry is keyed to one feature: ``bare`` has every feature off, a feature's key has that one on (and what it
stands ``under``: clouds need a sky), ``all`` has the frozen settings as they are. So a change to one feature moves its
own key, those under it and ``all``; any other key that moves is damage. Of each picture only the sums of its parts are kept (``PARTS``), a few hundred letters.

A setting that is newer than an entry stays at its off value there (the guide's 11.2), so a new feature adds its own key
and nothing older is taken again. Another card or driver may round differently: the check then says so beside its result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import zlib
from contextlib import nullcontext
from datetime import date
from itertools import islice
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STORE = ROOT / "tools" / "baselines" / "pixels"
SHADERS = ROOT / "widgets" / "spotify_visualizer" / "shaders"
SIZE = (1920, 1080)
#: What the card is drawn over: no black, on which no shadow can be seen.
BEHIND = (112, 124, 132)
#: The card's shadow colour, which Sphere's shadow takes.
SHADOW = (0, 0, 0, 200)
#: Columns and rows a picture is summed in, so that a difference says where it is.
PARTS = (8, 4)
BARE, ALL = "bare", "all"

#: What is recorded: the clip, its first input and the inputs after it that are drawn (90 a second).
MUSIC = ("anything_mixed2", 1620, (180, 300))

class Key(NamedTuple):
    """A feature: its settings when off, those that make it plain to see when on (else the frozen ones), and the feature
    it needs beneath it. ``size``: another than the store's, for what is drawn on larger displays alone."""
    off: dict[str, Any]
    on: dict[str, Any] = {}
    under: str = BARE
    size: tuple[int, int] | None = None


#: Switches with settings of their own and nothing to see in a picture.
NOT_IN_A_PICTURE = {"shockwave_grid_auto_rotate": "it turns the view, and only after a while",
                    "shockwave_grid_sun_orbit_enabled": "it moves the sun, slowly",
                    "waveform_ribbon_auto_rotate": "it turns the view, and only after a while",
                    "waveform_ribbon_smoke_enabled": "it grows from picture to picture, and these are drawn alone (tests/test_waveform_smoke.py)"}

#: Where a mode's frozen settings make a poor picture, what every one of its entries wears instead. Waveform's burn its ribbons
#: white, and white hides whatever moves in them: its light, lines and lens are quieter here.
LOOK: dict[str, dict[str, Any]] = {
    "waveform_ribbon": {f"waveform_ribbon_{name}": value for name, value in {
        "light": [0.8, 1.0], "bloom": [0.15, 0.15], "highlights": [0.3, 0.3], "height_mode": "Dynamic Height Shift", "height": [1.0, 1.6], "width": [1.0, 1.4], "scene_scale": 1.0,
        "camera_fov": 5, "lift": [0.5, 1.0], "material_glow": [1.0, 1.0], "material_rim_light": [2.5, 2.5], "material_rim_half_width": [0.01, 0.01],
        "material_rim_glow_light": [0.35, 0.35], "material_rim_glow_width": [0.05, 0.05], "material_strands": [40, 40],
        "material_strand_light": [1.4, 1.4], "material_strand_half_width": [0.02, 0.02], "material_fill_light": [0.04, 0.04],
        "material_body_alpha": [0.1, 0.1], "material_hot": [0.03, 0.03], "floor_reflection": [1.4, 1.4], "floor_brightness": [2.0, 2.0],
        "floor_wetness": [0.02, 0.02]}.items()},
}

FEATURES: dict[str, dict[str, Key]] = {
    "spectrum": {
        "glow": Key({"spectrum_glow_enabled": False}),
        "ghost": Key({"spectrum_ghosting_enabled": False}),
        "peak_caps": Key({"spectrum_peak_caps": False}),
        "fill_gradient": Key({"spectrum_fill_gradient": False},
                             {"spectrum_fill_gradient": True, "spectrum_rainbow_fill": False,
                              "spectrum_fill_tip_color": [60, 160, 255, 255]}),
        "rainbow": Key({"spectrum_rainbow_enabled": False}),
        "pattern": Key({"spectrum_pattern": "Off"}),
    },
    "bubble": {
        "particle_glow": Key({"bubble_particle_glow": False}, {}, "particles"),
        "ghost": Key({"bubble_ghosting_enabled": False}),
        "rainbow": Key({"bubble_rainbow_enabled": False}, {"bubble_rainbow_enabled": True}),
        "particles": Key({"bubble_particle_stream": False, "bubble_particle_drift": False}),
        "microbubbles": Key({"bubble_microbubble_stream": False, "bubble_microbubble_drift": False}),
    },
    "oscilloscope": {
        "glow": Key({"osc_glow": 0.0}),
        "graticule": Key({"osc_graticule": "Off"}),
        "afterglow": Key({"osc_afterglow": 0.0}),
        "ring": Key({"osc_display": "Trace"}, {"osc_display": "Ring"}),
        "phase": Key({"osc_display": "Trace"}, {"osc_display": "Phase"}),
    },
    "devcurve": {
        "shadow": Key({"devcurve_foreground_shadow_enabled": False}),
        "specular": Key({"devcurve_foreground_specular_enabled": False}),
        "rainbow": Key({"devcurve_rainbow_enabled": False}),
    },
    "extruded_spectrum": {
        "smooth_edges": Key({"extruded_spectrum_smooth_edges": False}),
        "shadow": Key({"extruded_spectrum_shadow_enabled": False}),
        "ghost": Key({"extruded_spectrum_ghosting_enabled": False}),
        "reflection": Key({"extruded_spectrum_reflection": 0.0}),
    },
    "shockwave_grid": {
        "glow": Key({"shockwave_grid_glow": 0.0}),
        "sky": Key({"shockwave_grid_sky_enabled": False},
                   {"shockwave_grid_sky_enabled": True, "shockwave_grid_sky_color": [16, 22, 60, 255]}),
        "clouds": Key({"shockwave_grid_volumetric_clouds": False},
                      {"shockwave_grid_volumetric_clouds": True, "shockwave_grid_cloud_opacity": 1.0,
                       "shockwave_grid_cloud_coverage": 0.7, "shockwave_grid_cloud_color": [225, 230, 240, 255]}, "sky"),
        "nebula": Key({"shockwave_grid_nebula_enabled": False},
                      {"shockwave_grid_nebula_enabled": True, "shockwave_grid_nebula_intensity": 1.0,
                       "shockwave_grid_nebula_color_a": [90, 60, 230, 255],
                       "shockwave_grid_nebula_color_b": [230, 60, 160, 255]}, "sky"),
        "star_beat": Key({"shockwave_grid_starscape_beat": False},
                         {"shockwave_grid_starscape_beat": True, "shockwave_grid_star_glow_strength": 2.0,
                          "shockwave_grid_star_glow_reactivity": 2.0, "shockwave_grid_star_size": 1.0,
                          "shockwave_grid_star_color": [255, 255, 255, 255],
                          "shockwave_grid_star_glow_color": [160, 200, 255, 255]}, "sky"),
        "sun": Key({"shockwave_grid_sun_enabled": False}, {"shockwave_grid_sun_enabled": True, "shockwave_grid_sun_mode": "Sun"}),
        "moon": Key({"shockwave_grid_sun_enabled": False}, {"shockwave_grid_sun_enabled": True, "shockwave_grid_sun_mode": "Moon"}),
        "celestial_glow": Key({"shockwave_grid_celestial_glow_enabled": False}, {}, "sun"),
        "rays": Key({"shockwave_grid_sun_rays_enabled": False}, {}, "sun"),
        "glass": Key({"shockwave_grid_wire_display": "Vertices"}),
        "water_lines": Key({"shockwave_grid_water_lines": 0.0}),
        "reflection": Key({"shockwave_grid_water_reflection": 0.0}),
        "rain": Key({"shockwave_grid_rain": 0.0}, {"shockwave_grid_rain": 0.6}),
        "terrain_reaction": Key({"shockwave_grid_terrain_reaction_enabled": False}),
    },
    "concrete_rain": {
        "waves": Key({"concrete_rain_waves": 0.0, "concrete_rain_surge": 0.0, "concrete_rain_voice_ripples": 0.0}),
        "rain": Key({"concrete_rain_rain": 0.0, "concrete_rain_rain_reactivity": 0.0}, {"concrete_rain_rain": 0.6}),
        "splashes": Key({"concrete_rain_splashes": 0.0}, {}, "rain"),
        "leaves": Key({"concrete_rain_leaves": 0.0}, {"concrete_rain_leaves": 1.0}),
        "grass": Key({"concrete_rain_grass": 0}, {"concrete_rain_grass": 3}),
        "haze": Key({"concrete_rain_haze": 0.0}, {"concrete_rain_haze": 1.0}),
        "lamps": Key({"concrete_rain_flares": 0.0, "concrete_rain_window_beat": 0.0, "concrete_rain_glitter": 0.0}),
        "silhouette": Key({"concrete_rain_silhouette": "None"}, {"concrete_rain_silhouette": "Human"}),
        "alley": Key({"concrete_rain_street": "Corner"}, {"concrete_rain_street": "Alley"}),
    },
    # ``bare`` is ribbons of light alone, over a dry floor that draws their light out into streaks.
    "waveform_ribbon": {
        "rotation": Key({"waveform_ribbon_rotation_enabled": False}),
        "mist": Key({"waveform_ribbon_mist_enabled": False}, {"waveform_ribbon_mist_enabled": True, "waveform_ribbon_fog_density": [0.2, 0.3]}),
        "sparks": Key({"waveform_ribbon_sparks_enabled": False}),
        "strands": Key({"waveform_ribbon_strands_enabled": False},      # one that outlives the drawn path is never let off
                       {"waveform_ribbon_strands_enabled": True, "waveform_ribbon_strand_chance": [1.0, 1.0], "waveform_ribbon_strand_count": [8.0, 8.0],
                        "waveform_ribbon_strand_eol": [2.0, 2.0], "waveform_ribbon_strand_length": [12.0, 12.0], "waveform_ribbon_strand_light": [8.0, 8.0],
                        "waveform_ribbon_sparkle": [1.0, 1.0]}),
        "cloth": Key({"waveform_ribbon_material_strand_body": [0.0, 0.0]}, {"waveform_ribbon_material_strand_body": [1.0, 1.0]}),
        "half_cloth": Key({"waveform_ribbon_material_strand_body": [0.0, 0.0]}, {"waveform_ribbon_material_strand_body": [0.6, 0.6]}),
        "mirror": Key({"waveform_ribbon_floor_style": "Streaks"}, {"waveform_ribbon_floor_style": "Mirror"}),
        "soft_mirror": Key({"waveform_ribbon_floor_style": "Streaks"}, {"waveform_ribbon_floor_style": "Soft Mirror"}),
        "puddles": Key({"waveform_ribbon_floor_puddles": 0.0}, {"waveform_ribbon_floor_puddles": 0.5}, "soft_mirror"),
        "stones": Key({"waveform_ribbon_floor_stones": 0.0}, {"waveform_ribbon_floor_stones": 1.0}, "puddles"),
        "yielding_floor": Key({"waveform_ribbon_floor_give": 0.0}, {"waveform_ribbon_floor_give": 1.0, "waveform_ribbon_height": [2.6, 2.6], "waveform_ribbon_lift": [0.0, 0.0]}),
        "key_light": Key({"waveform_ribbon_key_enabled": False}, {"waveform_ribbon_key_enabled": True}, "cloth"),
        "bead": Key({"waveform_ribbon_bead_enabled": False}, {"waveform_ribbon_bead_enabled": True, "waveform_ribbon_bead_size": 0.9}),
        "bead_echoes": Key({"waveform_ribbon_bead_echoes": 0}, {"waveform_ribbon_bead_echoes": 2}, "bead"),
        "bead_breathing": Key({"waveform_ribbon_bead_breathing": False}, {"waveform_ribbon_bead_breathing": True}, "bead"),
        "gathering": Key({"waveform_ribbon_gather": 0.0}, {"waveform_ribbon_gather": 1.0}),
        "tilt_shift": Key({"waveform_ribbon_tilt_shift": False}),
        # Above 1080 lines the floor's reflection is drawn first, smaller, and read back (``specular_max_height``).
        "large_display": Key({}, size=(2560, 1440)),
    },
    # ``bare`` is still water, dark, without a body in it.
    "extruded_bubble": {
        "surface": Key({"extruded_bubble_surface_brightness": 0.0}),
        "rays": Key({"extruded_bubble_rays_enabled": False}, {"extruded_bubble_rays_enabled": True, "extruded_bubble_rays": [0.6, 0.9]}),
        "glass": Key({"extruded_bubble_large_bubbles": [0, 0], "extruded_bubble_mid_bubbles": [0, 0]}),
        "film": Key({"extruded_bubble_iridescence": 0.0}, {"extruded_bubble_iridescence": 1.0}, "glass"),
        "clear_glass": Key({"extruded_bubble_atmosphere": 0.0}, {"extruded_bubble_atmosphere": 0.6}, "glass"),
        "lit_glass": Key({"extruded_bubble_lit_glass": 0.0}, {"extruded_bubble_lit_glass": 1.0}, "clear_glass"),
        "fused": Key({"extruded_bubble_doublets": 0.0}, {"extruded_bubble_doublets": 1.0}, "glass"),
        "near_layer": Key({"extruded_bubble_aperture": 0.0}, {"extruded_bubble_aperture": 1.0, "extruded_bubble_large_size": 2.0}, "glass"),
        "trails": Key({"extruded_bubble_wake_trails": 0.0}, {"extruded_bubble_wake_trails": 1.0}, "glass"),
        "chains": Key({"extruded_bubble_bead_chains": [0, 0]}),
        "particles": Key({"extruded_bubble_particles": [0.0, 0.0]}, {"extruded_bubble_particles": [0.6, 0.9]}),
        "kelp": Key({"extruded_bubble_kelp": False}, {"extruded_bubble_kelp": True}),
        "shelf": Key({"extruded_bubble_kelp_ground": "Valley"}, {"extruded_bubble_kelp_ground": "Shelf"}, "kelp"),
        "lanterns": Key({"extruded_bubble_lanterns": False}, {"extruded_bubble_lanterns": True, "extruded_bubble_lanterns_glow": [0.8, 1.4]}),
        "ice_chunks": Key({"extruded_bubble_ice": False, "extruded_bubble_ice_chunks": [0.0, 0.0], "extruded_bubble_ice_sheet": 0.0,
                           "extruded_bubble_ice_dust": 0.0, "extruded_bubble_frost": [0.0, 0.0]},
                          {"extruded_bubble_ice": True, "extruded_bubble_ice_chunks": [0.5, 0.7]}),
        "ice_sheet": Key({"extruded_bubble_ice": False}, {"extruded_bubble_ice": True, "extruded_bubble_ice_sheet": 1.0,
                                                         "extruded_bubble_surface_brightness": 1.0}),
        "frost": Key({"extruded_bubble_ice": False}, {"extruded_bubble_ice": True, "extruded_bubble_frost": [0.7, 0.9],
                                                     "extruded_bubble_atmosphere": 0.6}, "glass"),
    },
    "sphere": {
        "rainbow": Key({"sphere_taste_the_rainbow_enabled": False}),
        "incoming": Key({"sphere_fade_incoming_blocks": False},
                        {"sphere_fade_incoming_blocks": True, "sphere_particle_energy_floor": 0.0}),
        "outtake": Key({"sphere_particle_outtake_enabled": False}, {}, "incoming"),
        "shadow": Key({"sphere_shadow_enabled": False}),
        "depth_shading": Key({"sphere_depth_shading_enabled": False}),
        "cel_shading": Key({"sphere_cel_shading": False}),
        "light_tracer": Key({"sphere_light_tracer_enabled": False}),
    },
}


def packs_sum(mode: str) -> str:
    """One sum over the mode's own shader packs and the core's ABI: what a stored proof was last held against."""
    folder = SHADERS / mode
    files = sorted(p for p in (folder.iterdir() if folder.is_dir() else SHADERS.glob(f"{mode}*"))
                   if p.suffix in (".qsb", ".spv"))
    if not files:
        raise ValueError(f"{mode}: no shader packs in {SHADERS}")
    return files_sum(files)


def files_sum(files: list[Path]) -> str:
    """One sum over these packs, by name and content, and the core's ABI."""
    from rendering.native.loader import EXPECTED_ABI

    total = hashlib.sha256(f"abi {EXPECTED_ABI}".encode())
    for path in files:
        total.update(path.name.encode() + hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()[:16]


def picture_sums(rows) -> str:
    """The sums of a picture's parts, left to right and top to bottom, eight letters each. ``rows``: numpy, colour."""
    import numpy

    colour = rows[..., :3]
    height, width = colour.shape[:2]
    return "".join(f"{zlib.crc32(numpy.ascontiguousarray(colour[y * height // PARTS[1]:(y + 1) * height // PARTS[1], x * width // PARTS[0]:(x + 1) * width // PARTS[0]])):08x}"
                   for y in range(PARTS[1]) for x in range(PARTS[0]))


def moved_parts(before: str, now: str) -> list[tuple[int, int]]:
    """(column, row) of every part whose sum is another."""
    return [(k % PARTS[0], k // PARTS[0]) for k in range(PARTS[0] * PARTS[1]) if before[8 * k:8 * k + 8] != now[8 * k:8 * k + 8]]


def mode_keys(mode: str) -> list[str]:
    """Every Visualizer setting the mode reads today."""
    from tools.visualizer_replay.native_record_identity import run_settings
    from tools.visualizer_replay.reactivity_settings import resolved_configuration

    return sorted(run_settings(mode, resolved_configuration(mode)))


def entry_settings(mode: str, feature: str, known: list[str] | None = None) -> dict:
    """The complete settings of the entry ``feature``; a setting that is not in ``known`` is held at its off value."""
    from tools.visualizer_replay.native_record_identity import _UNSET, setting_off
    from tools.visualizer_replay.reactivity_settings import resolved_settings

    settings = dict(resolved_settings(mode))
    if path_of(mode).is_file():
        settings.update(stored(mode).get("own", {}))
    settings.update(LOOK.get(mode, {}))
    table = FEATURES[mode]
    if feature != ALL:
        frozen, own = dict(settings), []
        while feature != BARE:
            own.append(table[feature])
            feature = table[feature].under
        for key in table.values():
            settings.update(key.off)
        for key in reversed(own):                               # what is beneath first
            settings.update({**{name: frozen[name] for name in key.off}, **key.on})
    for key in set(mode_keys(mode)) - set(known if known is not None else mode_keys(mode)):
        value = setting_off(key)
        if value is not _UNSET:
            settings[key] = value
    return settings


def drawn(mode: str, wanted: dict[str, list[str] | None], music, pictures: Path | None = None) -> tuple[dict, dict]:
    """(entry -> the sums of its pictures, the card and driver) of ``wanted``: entry -> the settings it knows. ``music``:
    as in ``MUSIC``."""
    from tools.visualizer_live_check import isolate_profile_paths

    with tempfile.TemporaryDirectory(prefix="srpss_pixel_keys_", ignore_cleanup_errors=True) as profile:
        isolate_profile_paths(Path(profile))
        from rendering.quick import bootstrap
        from tools.visualizer_replay.light_flicker import draw_clip
        from widgets.spotify_visualizer.feature_frame import FeatureClip, FeatureFrame

        name, first, moments = music
        with (ROOT / "logs" / "visualizer_recordings" / f"{name}.jsonl").open(encoding="utf-8") as lines:
            clip = FeatureClip(name, tuple(FeatureFrame.from_dict(json.loads(line))
                                           for line in islice(lines, first, first + moments[-1] + 1)))
        sums: dict[str, list[str]] = {}
        for feature, known in wanted.items():
            sums[feature] = []

            def keep(index, _seconds, rows, feature=feature):
                sums[feature].append(picture_sums(rows))
                if pictures is not None:
                    from PIL import Image
                    pictures.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(rows[..., :3].copy()).save(pictures / f"{mode}_{feature}_{index}.png")

            own = FEATURES[mode].get(feature)
            size = own and own.size or SIZE
            window = bootstrap.native_hidden_host_size()
            if window is not None and window[:2] != size:       # in a larger one a picture's last digits round otherwise
                bootstrap.close_native_hidden_host()
            draw_clip(clip, mode, entry_settings(mode, feature, known), start=0.0, seconds=1e9, size=size,
                      on_frame=keep, wanted=set(moments), background=BEHIND, shadow_color=SHADOW,
                      quality={"scene3d_detail": "High", "scene3d_vrs": True})
        return sums, card()


def card() -> dict:
    """The graphics card and its driver, as the core names those of the hidden host."""
    from rendering.quick import bootstrap

    handle = bootstrap._owner.hidden_host.state()["device"]["vk_device"]
    facts = bootstrap.native_core().module.vulkan_device_facts(int(handle))
    facts = json.loads(facts) if isinstance(facts, str) else facts
    return {key: facts[key] for key in ("device_name", "driver_version")}


def path_of(mode: str) -> Path:
    return STORE / f"{mode}.json"


def stored(mode: str) -> dict:
    return json.loads(path_of(mode).read_text(encoding="utf-8"))


def write(mode: str, store: dict) -> None:
    STORE.mkdir(parents=True, exist_ok=True)
    path_of(mode).write_text(json.dumps(store, indent=1) + "\n", encoding="utf-8", newline="\n")


def held_today(name: str, store: dict, packs: str, on: dict) -> None:
    """After a whole check that moved nothing: the store is good for these shaders and this core, and it names the card
    if it had no name for it."""
    now = {**store, "packs": packs, "card": store["card"] if store["card"].get("device_name") else on}
    if now != store:
        write(name, now)
        print("   held against today's shaders and core from now on: commit the store along with them")


def unseen(mode: str, store: dict) -> list[str]:
    """The features whose stored pictures are all the same as those of what they stand under."""
    entries = store["entries"]
    return [name for name, key in FEATURES[mode].items()
            if name in entries and key.under in entries and entries[name]["pictures"] == entries[key.under]["pictures"]]


def known_to(store: dict, entry: dict) -> list[str]:
    """The settings there were when ``entry`` was taken: the list only grows at its end."""
    return store["settings"][:entry["settings"]]


def check(mode: str, features: list[str], pictures: Path | None) -> int:
    store, begun = stored(mode), time.perf_counter()
    asked = features or list(store["entries"])
    sums, on = drawn(mode, {f: known_to(store, store["entries"][f]) for f in asked}, store["music"], pictures)
    moved = {f: [(store["music"][2][k], moved_parts(a, b)) for k, (a, b) in enumerate(zip(store["entries"][f]["pictures"], sums[f], strict=True)) if a != b]
             for f in asked}
    moved = {f: what for f, what in moved.items() if what}
    count = sum(len(sums[f]) for f in asked)
    print(f"{mode}: {'SAME' if not moved else 'MOVED: ' + ', '.join(moved)}; {len(asked)} keys, {count} pictures, {time.perf_counter() - begun:.0f} s")
    for feature, what in moved.items():
        print("   " + feature + ": " + "; ".join(f"picture {k}, {len(parts)} of {PARTS[0] * PARTS[1]} parts, first {parts[:4]}" for k, parts in what))
    if moved and on != store["card"]:
        print(f"   drawn on {on}, taken on {store['card']}: draw the tree before the change here to know which of the two it is")
    if not moved and not features:
        held_today(mode, store, packs_sum(mode), on)
    return len(moved)


def take(mode: str, features: list[str], why: str, pictures: Path | None) -> int:
    from tools.visualizer_replay import reactivity_store

    today, begun = mode_keys(mode), time.perf_counter()
    store = stored(mode) if path_of(mode).is_file() else {"mode": mode, "music": [MUSIC[0], MUSIC[1], list(MUSIC[2])], "size": list(SIZE),
                                                          "parts": list(PARTS), "card": {}, "packs": "", "settings": [], "entries": {}}
    if features == ["every"]:
        features = [BARE, *FEATURES[mode], ALL]
    store["settings"] += [key for key in today if key not in store["settings"]]
    if reactivity_store.fixture(mode) is None:                  # no frozen settings anywhere: they are kept here, else a new default would move every key
        now = entry_settings(mode, ALL)
        store["own"] = {key: now[key] for key in store["settings"] if key.startswith(mode + "_")}
    sums, on = drawn(mode, dict.fromkeys(features), store["music"], pictures)
    for feature in features:
        store["entries"][feature] = {"taken": date.today().isoformat(), "why": why, "settings": len(store["settings"]), "pictures": sums[feature]}
    order = [BARE, *FEATURES[mode], ALL]
    store["entries"] = dict(sorted(store["entries"].items(), key=lambda item: order.index(item[0]) if item[0] in order else len(order)))
    if set(features) >= set(store["entries"]):
        store.update(card=on, packs=packs_sum(mode))
    write(mode, store)
    hidden = unseen(mode, store)
    if hidden:
        print(f"   {', '.join(hidden)}: the same picture as without it; its key protects nothing until ``on`` makes it plain")
    print(f"{mode}: took {', '.join(features)}; {time.perf_counter() - begun:.0f} s, {path_of(mode).stat().st_size} bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("do", choices=("check", "take", "drop", "list"))
    parser.add_argument("modes", nargs="*")
    parser.add_argument("--feature", nargs="+", default=[], help="keys: bare, a feature's name, all; for take also every")
    parser.add_argument("--why", default="", help="take: what changed the look, in a few words")
    parser.add_argument("--pictures", type=Path, help="keep the drawn pictures here, to look at")
    args = parser.parse_args(argv)
    modes = args.modes or [mode for mode in FEATURES if path_of(mode).is_file()]
    if args.do == "list":
        for mode in FEATURES:
            has = stored(mode)["entries"] if path_of(mode).is_file() else {}
            print(f"{mode}: {', '.join(has) or 'nothing stored'}" + "".join(f"; no key yet: {name}" for name in FEATURES[mode] if name not in has))
        return 0
    if args.do == "drop":
        for mode in modes:
            store = stored(mode)
            store["entries"] = {name: entry for name, entry in store["entries"].items() if name not in args.feature}
            write(mode, store)
        return 0
    if args.do == "take" and not (args.modes and args.feature and args.why):
        parser.error("take names its mode, its --feature and --why")
    from tools.evidence_media import evidence_workspace

    with evidence_workspace("pixel_keys", args.pictures) if args.pictures else nullcontext() as pictures:
        if args.do == "take":
            return sum(take(mode, args.feature, args.why, pictures) for mode in modes)
        return min(sum(check(mode, args.feature, pictures) for mode in modes), 1)


if __name__ == "__main__":
    raise SystemExit(main())
