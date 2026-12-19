"""The selected native delivery stream drawn on Vulkan (routine diagnostic), with every judged frame hashed.

    python tools/visualizer_replay/native_stream_player.py --deliveries <folder> --out <evidence dir>
        [--apis vulkan] [--against <an earlier native_stream_player.json>]

``--apis opengl vulkan`` explicitly requests the cross-API diagnostic judge (rule (b)); it is not the routine default.

The delivery stream is what the product's route delivered to the native core per input of a production owner tick
(``native_record_identity.py --deliveries``, CPU only): the record the core holds, the settings, the card and the
target sizes. Each API runs in its own child process (Qt Quick's API is process-wide) on the module's hidden host, with
the generic mode harness's own item placement (``native/core/python/devcurve_check.py``'s ``Scene`` and ``Stream``,
with the mode's ``program_item``: ``bubble_check.py`` for Bubble). The item is drawn over a transparent root, so a
frame's alpha is the native item's own translucency (rule (b)'s mask). Per frame, as it is drawn, one progress line:
its hash. Then:

- **rule (b)**: every frame drawn on both APIs, Vulkan against OpenGL under the mode's ``VULKAN_RULE_B`` (the shared
  tolerance), the mask the OpenGL frame's translucent pixels, every failing frame recorded, per half;
- **native before against native after**: with ``--against``, each API's hashes against that report's, every changed
  frame listed (no tolerance).

The selected mode's canonical program/schema and actual ordered resource deliveries are replayed; Spectrum uses its
dedicated item/placement adapter, while generic modes reuse the generic scene. Extruded Bubble's drift arena remains
independent. Older resourceful deliveries require regeneration. Hidden only, no window is shown. Adapter support
does not admit a mode's expanded presentation into acceptance P.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import subprocess
import sys
import time
import traceback
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "native" / "core" / "python"
for path in (ROOT, HARNESS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from tools import artifact_paths, evidence_media  # noqa: E402

APIS = ("opengl", "vulkan")
#: mode id -> the generic mode harness module whose ``Scene``, ``Stream`` and ``program_item`` place its item.
MODES = {"devcurve": "devcurve_check", "bubble": "bubble_check", "oscilloscope": "oscilloscope_check",
         "waveform_ribbon": "waveform_check", "extruded_bubble": "eb_stream_check",
         "extruded_spectrum": None, "sphere": None, "shockwave_grid": None, "spectrum": None}
CHILD_TIMEOUT_S = 7200
PROBE_TIMEOUT_S = 20  # Below the caller's 30 s bound, so this launcher reaps its native child first.
#: The method proof's shader controls (guide section 7: the selected windows must catch a one-ulp shader change):
#: mode -> name -> (shader file, the line, its replacement). ``ulp_ring``: every bubble outline's coverage one float
#: ulp up (x 1.00000012), a change each antialiased ring edge carries. A control must change pixels on the full run
#: first: the background gradient's offset (0.5 -> 0.50000006) changed none of nightsolong's 5,313 frames (21 Nov),
#: because the take's light and dark gradient colours are equal, so grad_t reaches no pixel.
SHADER_CONTROLS = {
    "bubble": {"ulp_ring": ("bubble.frag",
                            "        ring_alpha *= balpha;\n",
                            "        ring_alpha *= balpha * 1.00000012;\n"),
               # The tile pass's controls (Current_Plan.md 8.2; each must change frames, so the card's pass reads the
               # tiles and each part of a bubble's box is needed): ``tiles_drop_first`` clears bubble 0 of every
               # word (0, 32, ...) in every tile; ``tiles_no_wake`` and ``tiles_no_ghost`` leave the wake's or the
               # ghost's square out of the union box.
               "tiles_drop_first": ("bubble_tiles.frag",
                                    "            bits |= 1u << uint(i - first);\n",
                                    "            bits |= uint(i != first) << uint(i - first);\n"),
               "tiles_no_wake": ("bubble_tiles.frag",
                                 "    bool wake_on = u_trail_strength > 0.001 && u_tail_opacity > 0.001;\n",
                                 "    bool wake_on = false;\n"),
               "tiles_no_ghost": ("bubble_tiles.frag",
                                  "    bool ghost_on = u_ghost_alpha > 0.001;\n",
                                  "    bool ghost_on = false;\n"),
               # ``tiles_unread``: the card's pass keeps the tiled loops but never reads the tiles (every live bubble
               # visited): a diagnostic, not a control (8.2: on Vulkan it splits the driver's codegen from the culling).
               "tiles_unread": ("bubble.frag",
                                "    if (srpssConventions.z > 0.5) {\n",
                                "    if (false) {\n")},
    # ``ulp_water``: the backdrop's water colour one float ulp up (x 1.00000012), under every pixel of the scene.
    "extruded_bubble": {"ulp_water": ("eb_backdrop.frag",
                                      "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);\n",
                                      "    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts) * 1.00000012;\n")},
}
REPORT_NAME = "native_stream_player.json"
#: The player's scene: the harness's item at its margin over a transparent root (the frame's alpha is the item's).
SCENE_QML = b"""import QtQuick
Item {
    Item { objectName: "contentHost"; x: %(margin)d; y: %(margin)d; width: 4; height: 4 }
}
"""


def _harness(mode: str):
    import importlib
    from tools.visualizer_replay import native_stream_adapters as adapters

    if mode == "spectrum":
        return adapters.spectrum_harness()
    if mode in ("extruded_spectrum", "sphere", "shockwave_grid"):
        return adapters.generic_harness(mode)
    module = importlib.import_module(MODES[mode])
    if mode == "waveform_ribbon":
        return adapters.generic_harness(mode, module)
    base = getattr(module, "base", module)
    if mode in ("bubble", "oscilloscope", "waveform_ribbon", "extruded_bubble"):
        base.use_mode(SLOT_BYTES=module._slot_bytes())
    return module, base


def _configure(module, inputs: list) -> None:
    """A mode harness whose program follows a Setting (the Oscilloscope's Glow) reads it from the take's first
    delivered settings (``configure_from_settings``), in the child that draws and the parent that judges."""
    configure = getattr(module, "configure_from_settings", None)
    first = next((line["settings"] for line in inputs if "settings" in line), None)
    if configure is not None and first is not None:
        configure(first)


def read_deliveries(folder: Path):
    """(the header, the input lines, the records file)."""
    lines = (Path(folder) / "deliveries.jsonl").read_text(encoding="utf-8").splitlines()
    return json.loads(lines[0]), [json.loads(line) for line in lines[1:]], Path(folder) / "records.bin"


def delivery_presentation(header: dict, scale: str) -> dict | None:
    """Reject malformed or twice-scaled expanded material before creating a native host."""
    if "presentation" not in header:
        return None
    from tools.visualizer_replay.native_record_identity import normalize_delivery_presentation

    value = header["presentation"]
    normalized = normalize_delivery_presentation(header.get("mode"), value)
    if value != normalized:
        raise ValueError("expanded delivery descriptor is not canonical")
    if scale != "card":
        raise ValueError("expanded deliveries require --scale card; rescaling them is invalid")
    return normalized


def render_definition(scale: str, window: tuple[int, int] | None, header: dict) -> dict:
    """The stored P render identity, shared by preflight and the player."""
    from tools.visualizer_replay.native_stream_adapters import warm_policy

    return {"scale": scale, "readback_window": list(window) if window else None,
            "presentation": delivery_presentation(header, scale), "warm_policy": warm_policy(header.get("mode"))}


def readback_window(args, inputs: list) -> tuple[int, int] | None:
    """Validate a warm, contiguous delivery prefix before any GPU work. End is exclusive."""
    start = getattr(args, "readback_start_input", None)
    end = getattr(args, "readback_end_input", None)
    if start is None and end is None:
        return None
    if start is None or end is None or not 0 <= start < end:
        raise ValueError("readback window needs 0 <= --readback-start-input < --readback-end-input")
    if getattr(args, "windows", None):
        raise ValueError("warm readback windows cannot be combined with legacy --windows draw selection")
    if len(inputs) < end or any(row["input"] != index for index, row in enumerate(inputs[:end])):
        raise ValueError("warm readback needs every delivery from input 0 through the window end")
    if not any(row.get("drawn") for row in inputs[start:end]):
        raise ValueError("the readback window contains no drawn frame")
    return int(start), int(end)


def render_input(scene, card: dict, host, index: int, window: tuple[int, int] | None):
    """Draw exactly one frame. Pre-roll advances GPU history without a CPU image transfer."""
    if window is not None and not window[0] <= index < window[1]:
        host.frames(1)
        return None
    return scene.read(card)  # HiddenHost.read renders one frame itself; never render twice for a hash.


def render_verified_input(scene, card: dict, host, index: int, window: tuple[int, int] | None):
    """One existing render must record exactly one native draw, including warm pre-roll."""
    from tools.visualizer_replay.native_stream_adapters import native_item

    item = native_item(scene)
    before = item.composite.content_status()
    if before is None:
        raise RuntimeError(f"native content status unavailable before input {index}")
    pixels = render_input(scene, card, host, index, window)
    after = item.composite.content_status()
    if after is None or after.draws != before.draws + 1:
        raise RuntimeError(f"native draw was not recorded exactly once at input {index}: {before} -> {after}; "
                           f"native_state={json.dumps(draw_failure_state(item), default=str)}")
    return pixels


def draw_failure_state(item) -> dict:
    """Query only after refusal; successful material frames perform no additional state query."""
    try:
        state = item.state()
    except Exception as exc:
        return {"state_query_error": f"{type(exc).__name__}: {exc}"}
    keys = ("ready", "error", "failure", "reason", "last_refusal", "refused_frames", "waiting_kept", "warming_kept",
            "texture_jobs", "textures", "textures_resident", "textures_lost", "mesh_buffers", "fields",
            "diagnostic_warm_all", "warm")
    facts = {key: state[key] for key in keys if key in state}
    facts["program_passes"] = [value.get("name", "?") for value in (state.get("program") or {}).get("passes", [])
                               if isinstance(value, dict)]
    return facts


def runtime_identity(core, host) -> dict:
    """Identity of the device this native host actually selected, before any material is rendered."""
    from PySide6.QtCore import qVersion

    state = host.state()
    handle = (state.get("device") or {}).get("vk_device")
    if str(state.get("backend", "")).lower() != "vulkan" or not handle:
        raise ValueError("runtime provenance requires the selected native Vulkan device")
    raw = core.module.vulkan_device_facts(int(handle))
    facts = json.loads(raw) if isinstance(raw, str) else dict(raw)
    names = ("device_name", "driver_version", "vendor_id", "device_id", "api_version", "pipeline_cache_uuid")
    if any(name not in facts for name in names) or not facts.get("device_name"):
        raise ValueError("native module lacks selected-device driver identity; rebuild the native module")
    for name in names[1:5]:
        value = facts[name]
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not 0 <= value <= 0xffffffff or value != int(value):
            raise ValueError(f"invalid selected-device {name}")
    uuid = facts["pipeline_cache_uuid"]
    if not isinstance(uuid, str) or len(uuid) != 32 or any(c not in "0123456789abcdef" for c in uuid):
        raise ValueError("invalid selected-device pipeline cache UUID")
    return {"backend": "vulkan", "qt_runtime": qVersion(), "module_abi": core.info["abi"],
            "device": {name: facts[name] if name in ("device_name", "pipeline_cache_uuid") else int(facts[name])
                       for name in names}}


def child(args) -> dict:
    # Callbacks hold the Qt owners alive and retire the host before its Vulkan instance, on every exit.
    with contextlib.ExitStack() as cleanup:
        return _child(args, cleanup)


def _child(args, cleanup) -> dict:
    """One API's run: every delivered input drawn and hashed (hash index in the work folder), its frame kept (zlib) in
    the run's scratch folder (``--frames-dir``) for the judge, never in the evidence."""
    api = args.api
    out = Path(args.out_dir)
    probe = getattr(args, "probe_runtime", False)
    if not probe:
        header, inputs, records_path = read_deliveries(Path(args.deliveries))
        from tools.visualizer_replay.native_stream_resources import ResourceReplay

        resources = ResourceReplay(Path(args.deliveries), header, inputs)
    else:
        header, inputs, records_path = {}, [], None
    window = readback_window(args, inputs)
    mode = header.get("mode")
    presentation = None if probe else delivery_presentation(header, getattr(args, "scale", "card"))
    record: dict = {"api": api, "mode": mode, "inputs": len(inputs)}
    if not probe:
        from tools.visualizer_replay.native_stream_adapters import warm_policy

        record.update(presentation=presentation, warm_policy=warm_policy(mode))
    if api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="native-stream-player")
        from PySide6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
    else:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication([sys.argv[0]])
    from PySide6.QtQml import QQmlEngine
    from rendering.native import load

    core = load(ROOT / args.module_dir if not Path(args.module_dir).is_absolute() else Path(args.module_dir))
    record["runtime"] = dict(core.info)
    # Opt-in core stage controls (harness diagnostics, e.g. defocus_sprites_uncull for an exactness A/B), on for
    # the child's whole run and off at its teardown; one the module does not know is refused.
    for control in getattr(args, "stage_control", None) or ():
        if not core.module.stage_control(control, True):
            raise RuntimeError(f"this module has no stage control {control!r}")
        cleanup.callback(core.module.stage_control, control, False)
    record["stage_controls"] = list(getattr(args, "stage_control", None) or ())
    # A take's upscaled frames are DLSS's from its first (ABI 74 initialises NGX off the frame and lifts meanwhile).
    if not core.module.stage_control("upscale_wait_ready", True):
        raise RuntimeError("this module has no upscale_wait_ready")
    cleanup.callback(core.module.stage_control, "upscale_wait_ready", False)
    if api == "vulkan":
        instance = core.vulkan_instance(validation=False)
        if not instance.get("ok"):
            record["error"] = f"the Vulkan instance failed: {instance}"
            return record
        def retire_instance(_app=app):
            record["teardown"] = core.destroy_vulkan_instance()
            if not record["teardown"].get("ok"):
                raise RuntimeError("native Vulkan instance teardown failed")
        cleanup.callback(retire_instance)
    if probe:
        host = core.hidden_host(4, 4)
        cleanup.callback(lambda _app=app: host.close())
        record["runtime_identity"] = runtime_identity(core, host)
        record["material_frames"] = host.state()["frames"]
        return record
    module, base = _harness(mode)
    _configure(module, inputs)
    base.SCENE_QML = SCENE_QML % {b"margin": base.MARGIN}
    if args.control:
        base.CONTROL = args.control                     # read by the mode's control_record
        record["control"] = args.control
    if args.shader_control:
        # The shader control: the mode's pack baked from its source with one line changed, drawn instead of the
        # product's (the product's own baker; no module build).
        import probe_rings
        from rendering.native import program_values

        filename, line, replacement = SHADER_CONTROLS[mode][args.shader_control]
        text = module._shader_text(filename)
        if text.count(line) != 1:
            raise RuntimeError(f"{filename}: the shader control's line is not found exactly once")
        pack = probe_rings.bake(text.replace(line, replacement), filename, out / "work" / "control_packs")
        use = getattr(module, "use_control_pack", None)
        if use is not None:
            use(filename, pack)                           # a mode whose packs are not its one fragment pack
        else:
            original = program_values.mode_fragment_pack
            program_values.mode_fragment_pack = lambda mode_id, _o=original: pack if mode_id == mode else _o(mode_id)
        record["shader_control"] = args.shader_control
    from tools.visualizer_replay.native_stream_cost import SCALES, rescale, rescale_settings

    scale = getattr(args, "scale", "card")
    first_card = next(line["card"] for line in inputs if "card" in line)
    dpr0 = float(first_card["dpr"])
    pixels = SCALES.get(scale, tuple(int(math.ceil(v * dpr0)) for v in first_card["item_size"]))
    host_pixels = tuple(max(base.HOST_PIXELS[i], math.ceil(pixels[i] + 2 * base.MARGIN * dpr0)) for i in (0, 1))
    engine = QQmlEngine()
    host = core.hidden_host(*host_pixels)
    cleanup.callback(lambda _app=app, _engine=engine: host.close())
    record.update(scale=scale, readback_window=list(window) if window else None)
    # ``--tag``: a second run of the same API (the stored baselines' OpenGL noise floor) keeps its own index.
    tag = f"{api}{args.tag or ''}"
    hash_only = bool(args.hash_only)
    # ``--expect`` (a stored byte-identity run's short hashes): the take stops at its first frame that differs.
    expect = json.loads(Path(args.expect).read_text(encoding="utf-8")) if getattr(args, "expect", None) else None
    short = None
    if expect is not None:
        from tools.visualizer_replay.reactivity_store import short
    record["stopped_at"] = None
    progress = out / f"progress_{tag}.jsonl"
    progress.write_text("", encoding="utf-8")
    allowed = None
    if args.windows:
        from tools.visualizer_replay.coverage_windows import window_inputs

        allowed = window_inputs(json.loads(Path(args.windows).read_text(encoding="utf-8")))
        record["window_inputs"] = len(allowed)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    # The frames (compressed, for the judge to read back) live in the run's scratch folder, never in the evidence: the
    # evidence keeps each frame's hash (``index_<api>.json``) and the failing frames' images (``rule_b``).
    frames_dir = Path(args.frames_dir) if args.frames_dir else work
    frames_dir.mkdir(parents=True, exist_ok=True)
    # ``--hash-only`` (the stored baselines): each frame's hash and nothing else, no frame kept for a judge.
    frames_file = None if hash_only else (frames_dir / f"frames_{tag}.bin").open("wb")
    index_rows: list = []
    scene = stream = arena = None
    drawn_count = 0
    started = time.perf_counter()
    try:
        expected_runtime = json.loads(Path(args.meta).read_text(encoding="utf-8")).get("runtime_identity") if args.meta else None
        if expected_runtime is not None:
            record["runtime_identity"] = runtime_identity(core, host)
            if record["runtime_identity"] != expected_runtime:
                raise ValueError("selected Vulkan runtime changed after preflight; material was not rendered")
        if header.get("arena"):
            # Format 2 (N5.6 D3): the drift geometry's arena, each input's recorded writes made before its record.
            arena = module.Arena(header["arena"], Path(args.deliveries) / "geometry.bin")
        records = records_path.open("rb")
        settings = card = sizes = current = variant = None
        placed_key = programs = None
        from tools.visualizer_replay.native_stream_adapters import native_item, prepare, scene_key
        for line in inputs:
            if window is not None and line["input"] >= window[1]:
                break
            for key in ("settings", "card", "sizes", "variant"):
                if key in line:
                    if key == "settings":
                        settings = line[key]
                    elif key == "card":
                        card = line[key]
                    elif key == "variant":
                        variant = line[key]
                    else:
                        sizes = line[key]
            if "record" in line:
                offset, size = line["record"]
                records.seek(offset)
                current = records.read(size)
                if len(current) != size:
                    raise ValueError("truncated delivery record; regenerate deliveries")
            if arena is not None and line.get("geometry"):
                arena.apply(line["geometry"])             # every input's, drawn or not: the banks follow the take
            programs = line.get("programs", programs)    # program edges on undrawn inputs still reset future history
            resources.fence_programs(programs)           # no new-program calls may reach a stale attached item
            eligible = line["drawn"] and current is not None and (allowed is None or line["input"] in allowed)
            key = scene_key(card, variant, line.get("resource_owner"), programs) if eligible else None
            fresh = eligible and (scene is None or key != placed_key)
            if fresh:
                resources.detach()
                if scene is not None:
                    scene.close(app)
                    stream.close()
                placed_key = key
                dpr, _variant, placed_owner, _epoch = key
                host.set_device_pixel_ratio(dpr)
                scene = base.Scene(core, engine, host)
                stream = base.Stream()
                resources.attach(native_item(scene), placed_owner, key[3])  # prior live state, before this input's calls
            resources.advance(line)                    # undrawn and skipped inputs retain the actual call order too
            judged = window is None or window[0] <= line["input"] < window[1]
            pixels = None
            row = {"input": line["input"], "drawn": False}
            if not judged:
                row["skipped"] = True
            if allowed is not None and line["input"] not in allowed:
                row["skipped"] = True                     # outside every window: state kept, nothing drawn
            elif line["drawn"] and current is not None:
                dpr = float(card["dpr"])
                shown, shown_sizes = rescale(card, sizes or {}, scale)
                entry = {"card": shown, "shown": shown, "settings": rescale_settings(settings, card, shown),
                         "sizes": shown_sizes, "variant": variant}
                placed = scene.place(entry, dpr, stream)
                if fresh:
                    prepare(scene)                       # mode-owned policy, never a frame/readback request
                if fresh and arena is not None:
                    native_item(scene).geometry_arena(arena.name)  # after the bind, as the route's DriftStream tells it
                published = current
                if args.control and api == "vulkan":
                    published = module.control_record(current)        # the mode's own record control
                stream.publish(published, float(line["input"]))
                native_item(scene).update()
                pixels = render_verified_input(scene, placed, host, line["input"], window)
                row["drawn"] = True
                if pixels is not None:
                    raw = pixels.tobytes()
                    row.update(hash=hashlib.sha256(raw).hexdigest(), shape=list(pixels.shape))
                    if frames_file is not None:
                        row["offset"] = frames_file.tell()
                        data = zlib.compress(raw, 1)
                        row["size"] = len(data)
                        frames_file.write(data)
                drawn_count += 1
            if judged:
                index_rows.append(row)
            with progress.open("a", encoding="utf-8") as stream_out:
                stream_out.write(json.dumps({k: row.get(k) for k in ("input", "drawn", "hash")}) + "\n")
            if expect is not None and judged:
                at = len(index_rows) - 1
                if at >= len(expect) or short(row.get("hash")) != expect[at]:
                    record["stopped_at"] = at
                    record["stopped_at_input"] = line["input"]
                    if pixels is not None:
                        from PIL import Image

                        failing = out / "failing_frames" / f"input{line['input']}_{api}.png"
                        failing.parent.mkdir(parents=True, exist_ok=True)
                        Image.fromarray(pixels).save(failing)
                        record["first_difference_image"] = str(failing.relative_to(out))
                    break
        records.close()
        if expected_runtime is not None:
            state = host.state()
            if (state.get("device_losses") or state.get("replacement_pending") or state.get("device_lost_marked")
                    or runtime_identity(core, host) != expected_runtime):
                raise ValueError("selected Vulkan device changed or was lost during replay; run cannot be certified")
    finally:
        if frames_file is not None:
            frames_file.close()
        if scene is not None:
            scene.close(app)
        if stream is not None:
            stream.close()
        if arena is not None:
            record["arena_writes"] = arena.writes
            arena.close()
        host.frames(2)
    (work / f"index_{tag}.json").write_text(json.dumps(index_rows), encoding="utf-8")
    record["tag"] = tag
    record["variants"] = sorted({json.dumps(line["variant"]) for line in inputs if "variant" in line})
    record.update(drawn=drawn_count, seconds=round(time.perf_counter() - started, 1))
    del engine, app
    return record


def _frames(out: Path, api: str, frames_dir: Path | None = None):
    """(each input's row, a reader of one row's pixels). The rows are in the evidence (``work/index_<api>.json``); the
    pixels are in ``frames_dir`` (the run's scratch; default ``out/work``) and exist only while the run lasts."""
    import numpy as np

    rows = json.loads((out / "work" / f"index_{api}.json").read_text(encoding="utf-8"))
    path = Path(frames_dir if frames_dir is not None else out / "work") / f"frames_{api}.bin"

    def pixels(row):
        with path.open("rb") as stream:
            stream.seek(row["offset"])
            return np.frombuffer(zlib.decompress(stream.read(row["size"])), np.uint8).reshape(row["shape"])

    return rows, pixels


#: At most this many failing frames get images (both APIs' frames and the difference x64); every failing frame is
#: recorded in the report whatever.
MAX_FAILING_IMAGES = 24


def write_failing_images(images_dir: Path, index: int, gl, vk) -> list[str]:
    """One failing frame's images: OpenGL's, Vulkan's and their difference x64 (the only pixels the guard keeps)."""
    import numpy as np
    from PIL import Image

    images_dir.mkdir(parents=True, exist_ok=True)
    delta = np.abs(gl[..., :3].astype(np.int16) - vk[..., :3])
    written = []
    for label, picture in (("opengl", gl[..., :3]), ("vulkan", vk[..., :3]),
                           ("difference_x64", np.clip(delta * 64, 0, 255).astype(np.uint8))):
        path = images_dir / f"input{index}_{label}.png"
        Image.fromarray(np.ascontiguousarray(picture), "RGB").save(path)
        written.append(path.name)
    return written


def rule_b(out: Path, mode: str, switch_input: int | None, windows: dict | None = None,
           inputs: list | None = None, frames_dir: Path | None = None, images_dir: Path | None = None) -> dict:
    """Vulkan against OpenGL, frame by frame, under the mode's ``VULKAN_RULE_B``; every failing frame recorded; with
    ``windows`` (a coverage_windows.json), each window's figures with its position in the take. ``inputs``: the
    delivery stream's lines (a harness configured by its settings, ``_configure``). ``frames_dir``: where the drawn
    frames are (``_frames``). ``images_dir``: where a failing frame's images go (the first ``MAX_FAILING_IMAGES``)."""
    from tools import pixel_tolerance as pt

    module, base = _harness(mode)
    _configure(module, inputs or [])
    tolerance = getattr(module, "VULKAN_RULE_B", base.VULKAN_RULE_B)
    # Rule (b) judges two peers, neither the reference: its mask is the union of each frame's class (the lead, 21 Nov;
    # ``pt.peer_mask``): the translucent pixels of either frame, and the mode's own frame-side class where it has one.
    frame_mask = getattr(module, "peer_frame_mask", None) or getattr(base, "peer_frame_mask", None)
    gl_rows, gl_pixels = _frames(out, "opengl", frames_dir)
    vk_rows, vk_pixels = _frames(out, "vulkan", frames_dir)
    judged, failed = [], []
    compared = equal = 0
    drawn_mismatch = []
    for a, b in zip(gl_rows, vk_rows):
        if a["drawn"] != b["drawn"]:
            drawn_mismatch.append(a["input"])
            continue
        if not a["drawn"]:
            continue
        compared += 1
        if a["hash"] == b["hash"]:
            equal += 1
            continue
        gl, vk = gl_pixels(a), vk_pixels(b)
        sides = [frame_mask(frame) for frame in (gl, vk)] if frame_mask is not None else []
        verdict = pt.judge(vk[..., :3], gl[..., :3], tolerance,
                           mask=pt.peer_mask(pt.translucent_by_alpha(gl), pt.translucent_by_alpha(vk), *sides))
        verdict["input"] = a["input"]
        judged.append(verdict)
        if not verdict["pass"]:
            failed.append({k: verdict.get(k) for k in ("input", "reasons", "max_level", "scatter", "ties",
                                                       "scatter_group", "scatter_window")})
            if images_dir is not None and len(failed) <= MAX_FAILING_IMAGES:
                failed[-1]["images"] = write_failing_images(images_dir, a["input"], gl, vk)
    summary = pt.summarise(judged)
    halves = None
    if switch_input:
        half = switch_input // 2
        halves = {name: pt.summarise([v for v in judged if lo <= v["input"] < hi])
                  for name, lo, hi in (("first", 0, half), ("second", half, switch_input))}
    result = {"pass": compared > 0 and not drawn_mismatch and summary["pass"] and len(gl_rows) == len(vk_rows),
              "bound": tolerance.bound(), "frames": [len(gl_rows), len(vk_rows)], "compared": compared,
              "hash_equal": equal, "judged": len(judged), "drawn_on_one_api": drawn_mismatch, "summary": summary,
              "halves": halves, "failed_frames": failed}
    if windows is not None:
        drawn_inputs = {row["input"] for row in gl_rows if row["drawn"]}
        result["windows"] = []
        for window in windows["windows"]:
            lo, hi = window["inputs"]
            inside = [v for v in judged if lo <= v["input"] < hi]
            result["windows"].append({
                "inputs": [lo, hi], "seconds": window.get("seconds"), "reasons": window["reasons"],
                "drawn": sum(1 for i in range(lo, hi) if i in drawn_inputs),
                "failed": [v["input"] for v in inside if not v["pass"]], "summary": pt.summarise(inside)})
    return result


def against(out: Path, api: str, baseline: dict, window: tuple[int, int] | None = None) -> dict:
    old = baseline.get("hashes", {}).get(api)
    if old is None:
        return {"compared": False, "identical": False, "reason": f"the baseline has no {api} hashes"}
    rows, _pixels = _frames(out, api)
    new = [row.get("hash") for row in rows]
    skipped = {i for i, row in enumerate(rows) if row.get("skipped")}      # a windowed run's undrawn inputs
    indices = baseline.get("input_indices", list(range(len(old))))
    old_by_input = dict(zip(indices, old))
    changed = [row["input"] for i, row in enumerate(rows)
               if i not in skipped and (row["input"] not in old_by_input or old_by_input[row["input"]] != new[i])]
    expected = list(range(*window)) if window is not None else indices
    complete = [row["input"] for row in rows] == expected
    return {"compared": True, "frames": [len(old), len(new)], "judged": len(new) - len(skipped), "changed": changed,
            "complete": complete, "identical": complete and not changed and len(new) > len(skipped)}


def _checked(document: dict, args) -> dict:
    """``rs.check`` of a stored document, also against the API the deliveries' settings were drawn under when the
    identity run named one (``--drawn-on``)."""
    from tools.visualizer_replay import reactivity_store as rs
    drawn_on = getattr(args, "drawn_on", None)
    return rs.check(document) if drawn_on is None else rs.check(document, drawn_on=drawn_on)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--deliveries", type=Path)
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    parser.add_argument("--apis", nargs="+", default=["vulkan"], choices=APIS,
                        help="selected backends (default: vulkan; name opengl explicitly for cross-API diagnostics)")
    parser.add_argument("--drawn-on", choices=("opengl", "vulkan"), default=None,
                        help="with --store: the graphics API the deliveries' settings were drawn under; a store made "
                             "under the other one is refused (the identity run passes it)")
    parser.add_argument("--against", type=Path, default=None)
    parser.add_argument("--switch-input", type=int, default=None,
                        help="the take's mode-switch input (the layer L report's switch_input): halves of rule (b)")
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--scale", choices=("card", "1440p", "4k"), default=None,
                        help="use the delivered card or resize target allocation (4k: 3840 x 2112); "
                             "settings remain delivered except the supported content-rect adjustment")
    parser.add_argument("--readback-start-input", type=int, default=None,
                        help="first hashed input; every preceding input is still rendered from input 0")
    parser.add_argument("--readback-end-input", type=int, default=None,
                        help="exclusive last hashed input; requires --readback-start-input")
    parser.add_argument("--windows", type=Path, default=None,
                        help="a coverage_windows.json: only its windows' inputs (with their warm-up) are drawn; the "
                             "delivered state is still followed through every input")
    parser.add_argument("--control", default=None,
                        help="a negative control: one of the mode harness's record controls (bubble_check's "
                             "position_nudged or big_class_bit) applied on the Vulkan child; rule (b) must FAIL")
    parser.add_argument("--stage-control", action="append", default=[],
                        help="a core stage control set on in every child (repeatable; diagnostics, e.g. "
                             "defocus_sprites_uncull)")
    parser.add_argument("--shader-control", default=None,
                        help="a shader control (SHADER_CONTROLS, e.g. ulp_ring) drawn on every API's child: with "
                             "--against a native-before run, the changed frames show it")
    parser.add_argument("--store", choices=("capture", "compare"), default=None,
                        help="the stored reactivity baselines (tools/visualizer_replay/reactivity_store.py): hashes "
                             "only, no rule (b); capture writes this run's frame hashes per API into "
                             "<mode>_P_<api>.json.xz (OpenGL twice: a multisampled run keeps its noise floor), "
                             "compare judges them against the stored run (needs --key)")
    parser.add_argument("--store-dir", type=Path, default=None,
                        help="with --store: the store's folder (default tools/baselines/reactivity)")
    parser.add_argument("--key", default=None,
                        help="with --store: the run's key, <take>|<variant>|<placement> (reactivity_store.run_key)")
    parser.add_argument("--meta", type=Path, default=None,
                        help="with --store capture: a JSON file of the run's facts stored beside its hashes")
    parser.add_argument("--reason", default=None, help="with --store capture: why this run is (re-)baselined")
    parser.add_argument("--probe-runtime", action="store_true",
                        help="report selected native Vulkan GPU/driver/Qt identity without rendering material")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--hash-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--tag", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--expect", type=Path, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--out-dir", help=argparse.SUPPRESS)
    parser.add_argument("--frames-dir", help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.store == "capture" and args.drawn_on is None:
        # The player draws what the deliveries hold; only the identity run knows the API their settings were drawn under.
        print("[PLAYER] warning: --store capture without --drawn-on: the store will not record the API its settings were "
              "drawn under and will read as OpenGL-made (the identity run passes it)", file=sys.stderr, flush=True)
    if args.deliveries is None and not args.probe_runtime:
        parser.error("--deliveries is required unless --probe-runtime is selected")
    args.scale = args.scale or ("4k" if args.store else "card")
    if args.child:
        try:
            record = child(args)
        except Exception:
            text = traceback.format_exc()
            record = {"api": args.api, "error": text.strip().splitlines()[-1], "traceback": text}
        args.child_json.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        return 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.probe_runtime:
        record = _run_child(args, out, "vulkan", None)
        (out / REPORT_NAME).write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(json.dumps(record.get("runtime_identity") or {"error": record.get("error")}), flush=True)
        return 2 if record.get("error") else 0
    header, inputs, _records = read_deliveries(args.deliveries)
    try:
        readback_window(args, inputs)
        delivery_presentation(header, args.scale)
    except ValueError as exc:
        parser.error(str(exc))
    mode = header["mode"]
    if mode not in MODES:
        parser.error(f"the player draws the generic modes {sorted(MODES)}, not {mode!r}")
    if args.store is not None:
        if not args.key:
            parser.error("--store needs --key (reactivity_store.run_key)")
        from tools.visualizer_replay import reactivity_store

        try:
            return store_play(args, out, mode, inputs, header=header)
        except reactivity_store.Refused as refused:
            print(f"[PLAYER] refused: {refused}", flush=True)
            return 2
    # The drawn frames and the failing frames' images are made in a scratch folder (deleted when the run ends); the
    # evidence keeps the hashes per frame and only the failing frames' images, never a full-take frame store.
    with artifact_paths.scratch("native_stream_player") as scratch:
        return _play(args, out, mode, inputs, scratch / "frames", scratch / "failing")


def _run_child(args, out: Path, api: str, frames_dir: Path | None, *, tag: str = "",
               hash_only: bool = False, expect: Path | None = None) -> dict:
    """One API's child process (Qt Quick's API is process-wide); its record."""
    child_json = out / f"child_{api}{tag}.json"
    child_json.unlink(missing_ok=True)
    command = [sys.executable, str(Path(__file__).resolve()), "--child", "--api", api,
               "--module-dir", args.module_dir, "--out-dir", str(out),
               "--child-json", str(child_json), "--out", str(out)]
    if getattr(args, "probe_runtime", False):
        command += ["--probe-runtime"]
    else:
        command += ["--deliveries", str(Path(args.deliveries).resolve())]
    if args.meta:
        command += ["--meta", str(args.meta)]
    command += ["--scale", getattr(args, "scale", "card")]
    if getattr(args, "readback_start_input", None) is not None:
        command += ["--readback-start-input", str(args.readback_start_input),
                    "--readback-end-input", str(args.readback_end_input)]
    if frames_dir is not None:
        command += ["--frames-dir", str(frames_dir)]
    if tag:
        command += ["--tag", tag]
    if hash_only:
        command += ["--hash-only"]
    if expect is not None:
        command += ["--expect", str(expect)]
    if args.control:
        command += ["--control", args.control]
    if args.windows:
        command += ["--windows", str(Path(args.windows).resolve())]
    if args.shader_control:
        command += ["--shader-control", args.shader_control]
    for control in getattr(args, "stage_control", None) or ():
        command += ["--stage-control", control]
    started = time.monotonic()
    try:
        timeout = PROBE_TIMEOUT_S if getattr(args, "probe_runtime", False) else CHILD_TIMEOUT_S
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
        code, stderr = proc.returncode, proc.stderr
    except subprocess.TimeoutExpired as exc:
        code, stderr = "timeout", str(exc.stderr or "")
    record = json.loads(child_json.read_text(encoding="utf-8")) if child_json.exists() else {
        "api": api, "error": f"the child ended without a record ({code})"}
    child_json.unlink(missing_ok=True)
    record.update(exit_code=code, wall_s=round(time.monotonic() - started, 1))
    if code != 0 or record.get("error"):
        record["stderr_tail"] = (stderr or "")[-4000:]
        record["error"] = record.get("error") or f"the child exited unsuccessfully ({code})"
    return record


def _hashes(out: Path, tag: str) -> list:
    rows = json.loads((out / "work" / f"index_{tag}.json").read_text(encoding="utf-8"))
    return [row.get("hash") for row in rows]


def capture_rows(out: Path, tag: str, inputs: list, window: tuple[int, int] | None,
                 stopped_at: int | None = None) -> list:
    """Validate the whole judged sequence, or exactly the prefix ending at its first difference."""
    rows = json.loads((out / "work" / f"index_{tag}.json").read_text(encoding="utf-8"))
    selected = [line for line in inputs if window is None or window[0] <= line["input"] < window[1]]
    if stopped_at is not None:
        if not isinstance(stopped_at, int) or not 0 <= stopped_at < len(selected):
            raise ValueError("invalid first-difference input offset")
        selected = selected[:stopped_at + 1]
    if not selected or [row["input"] for row in rows] != [line["input"] for line in selected]:
        raise ValueError("capture did not return the complete judged input sequence")
    if any(bool(row.get("drawn")) != bool(line.get("drawn")) or
           (line.get("drawn") and not row.get("hash")) for row, line in zip(rows, selected)):
        raise ValueError("capture did not hash every drawn input")
    if stopped_at is None and not any(row.get("hash") for row in rows):
        raise ValueError("capture returned no pixel hashes")
    return rows


def multisampled(mode: str, inputs: list) -> bool:
    """Whether the take's program draws a multisampled target (the mode harness's ``multisampled(variant)``)."""
    module, _base = _harness(mode)
    judge = getattr(module, "multisampled", None)
    return judge is not None and any(judge(line["variant"]) for line in inputs if "variant" in line)


def store_play(args, out: Path, mode: str, inputs: list, *, header: dict | None = None) -> int:
    """``--store``: the take drawn per API, hashes only (no frame kept, no rule (b)); ``capture`` puts them into the
    store (OpenGL drawn twice: a multisampled run keeps the second as its noise floor; a single-sampled run whose two
    runs differ is kept the same way and reported), ``compare`` judges them (``reactivity_store.compare_p``)."""
    from tools.visualizer_replay import reactivity_store as rs

    # A backend the mode is not judged on, or a stored floor run that cannot fail, is refused before it draws.
    rs.refuse_unjudged(mode, args.store, [args.key], args.apis, args.store_dir)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8")) if args.meta else {}
    window = readback_window(args, inputs)
    render = render_definition(args.scale, window, header or {"mode": mode})
    if args.store == "capture" and not (args.reason or "").strip():
        raise rs.Refused("capture needs an explicit --reason before drawing")
    # A different target/window is a different oracle; never pay for drawing an incomparable run.
    if args.store == "compare":
        for api in args.apis:
            file = rs.path(mode, "P", api, args.store_dir)
            entry = _checked(rs.load(file), args)["runs"].get(args.key) if file.is_file() else None
            if entry is None or entry.get("render") != render:
                raise rs.Refused(f"{file.name}: missing run or incompatible render scale/window; explicit capture needed")
    sampled = multisampled(mode, inputs)
    # Accepted speckle (``rs.ACCEPTED_SPECKLE``): a Vulkan take plays whole, so isolated frames can be judged.
    speckle = rs.speckle_frames(mode)
    report: dict = {"mode": mode, "deliveries": str(args.deliveries), "store": args.store, "key": args.key,
                    "multisampled": sampled, "render": render, "children": {}, "results": {}}
    failed = False
    for api in args.apis:
        file = rs.path(mode, "P", api, args.store_dir)
        stored = None
        expect = None
        if args.store == "compare" and file.is_file():
            stored = _checked(rs.load(file), args)["runs"].get(args.key)
            if stored is not None and not stored.get("repeat") and not speckle:
                # A byte-identity run stops at its first differing frame (an OpenGL floor run is judged whole).
                expect = out / f"expect_{api}.json"
                expect.write_text(json.dumps(rs.split(stored["hashes"])), encoding="utf-8")
        record = _run_child(args, out, api, None, hash_only=True, expect=expect)
        if expect is not None:
            expect.unlink(missing_ok=True)
        report["children"][api] = record
        if record.get("error"):
            failed = True
            report["results"][api] = {"pass": False, "error": record["error"]}
            print(f"[PLAYER] {api}: ERROR {record['error']}", flush=True)
            break
        try:
            rows = capture_rows(out, api, inputs, window,
                                record.get("stopped_at") if args.store == "compare" else None)
        except (OSError, ValueError, KeyError) as error:
            report["results"][api] = {"pass": False, "error": str(error)}
            failed = True
            break
        hashes = [rs.short(row.get("hash")) for row in rows]
        result: dict = {"frames": len(hashes), "drawn": record.get("drawn"), "seconds": record.get("seconds"),
                        "wall_s": record.get("wall_s"), "file": str(file)}
        if args.store == "capture":
            entry = {**meta, "render": render, "inputs": len(hashes), "hashes": "".join(hashes), "multisampled": sampled,
                     "wall_s": record.get("wall_s"),                   # one draw, the measured time plans go by
                     "module": rs.module_identity(record.get("runtime") or {}, ROOT / args.module_dir),
                     "variants": record.get("variants")}
            if api in APIS:
                repeat_expect = out / f"expect_{api}_repeat.json" if api == "vulkan" and not speckle else None
                if repeat_expect is not None:
                    repeat_expect.write_text(json.dumps(hashes), encoding="utf-8")
                try:
                    again = _run_child(args, out, api, None, tag="_repeat", hash_only=True, expect=repeat_expect)
                finally:
                    if repeat_expect is not None:
                        repeat_expect.unlink(missing_ok=True)
                report["children"][f"{api}_repeat"] = again
                if again.get("error"):
                    failed = True
                    result.update({"pass": False, "error": again["error"]})
                    report["results"][api] = result
                    print(f"[PLAYER] {api} repeat: ERROR {again['error']}", flush=True)
                    break
                try:
                    stopped = again.get("stopped_at") if api == "vulkan" else None
                    repeat_rows = capture_rows(out, f"{api}_repeat", inputs, window, stopped)
                    repeat = [rs.short(row.get("hash")) for row in repeat_rows]
                    if stopped is not None and (repeat[:-1] != hashes[:stopped] or repeat[-1] == hashes[stopped]
                                                or again.get("stopped_at_input") != repeat_rows[-1]["input"]):
                        raise ValueError("repeat returned an invalid first-difference prefix")
                    if stopped is None and api == "vulkan" and repeat != hashes:
                        if not speckle:
                            raise ValueError("repeat differed without reporting its first difference")
                        judged = rs.compare_p({"hashes": "".join(hashes)}, repeat, speckle=speckle)
                        if not judged["pass"]:
                            stopped = judged["first_differing_frame"]
                            repeat_rows = repeat_rows[:stopped + 1]
                            again = {**again, "stopped_at_input": repeat_rows[-1]["input"]}
                        else:
                            result["repeat_accepted_speckle_frames"] = judged["accepted_speckle_frames"]
                except (OSError, ValueError, KeyError) as error:
                    report["results"][api] = {"pass": False, "error": str(error)}
                    failed = True
                    break
                result["repeat_wall_s"] = again.get("wall_s")
                if api == "vulkan" and stopped is not None:
                    result.update({"pass": False, "error": "Vulkan capture is not deterministic; baseline not written",
                                   "first_difference_input": repeat_rows[-1]["input"],
                                   "first_difference_image": again.get("first_difference_image")})
                    report["results"][api] = result
                    failed = True
                    break
                floor = sum(1 for a, b in zip(hashes, repeat) if a != b) + abs(len(hashes) - len(repeat))
                if api == "opengl":
                    result["floor_frames"] = floor
                if api == "opengl" and (sampled or floor):
                    entry["repeat"] = "".join(repeat)
                    entry["floor_frames"] = floor
                if floor and not sampled:
                    result["single_sampled_not_deterministic"] = True       # a finding: reported, kept as a floor
            result["stored_bytes"] = rs.store_run(file, mode=mode, layer="P", api=api, key=args.key, entry=entry,
                                                  reason=args.reason, drawn_on=getattr(args, "drawn_on", None))
            result["pass"] = True
            print(f"[PLAYER] {api}: stored {len(hashes)} frames as {args.key}"
                  + (f" ({api} repeat differences {result['floor_frames']} frames)" if "floor_frames" in result else "")
                  + f", {file.name} {result['stored_bytes']} bytes", flush=True)
        else:
            stopped = record.get("stopped_at")
            if stored is None:
                result.update({"pass": False, "error": f"{file.name} holds no run {args.key!r}"})
                failed = True
            else:
                against = stored
                if stopped is not None:
                    # Judged over the frames it drew: the first differing one and the count up to it.
                    against = {"hashes": stored["hashes"][:2 * rs.DIGEST_BYTES * len(hashes)]}
                result.update(rs.compare_p(against, hashes, speckle=speckle if api == "vulkan" else 0),
                              stored_module=stored.get("module"), stopped_at=stopped)
                if stopped is not None:
                    result.update(first_difference_input=rows[-1]["input"],
                                  first_difference_image=record.get("first_difference_image"))
                result["pass"] = result["pass"] and stopped is None
                failed = failed or not result["pass"]
            print(f"[PLAYER] {api} against the store: {json.dumps(result)[:400]}", flush=True)
        report["results"][api] = result
        if failed:
            break
    (out / REPORT_NAME).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    # The hashes are in the store or the report now: the per-frame index and progress files go.
    if not failed:
        for tag in [*args.apis, *(f"{api}_repeat" for api in args.apis)]:
            (out / "work" / f"index_{tag}.json").unlink(missing_ok=True)
            (out / f"progress_{tag}.jsonl").unlink(missing_ok=True)
    return 1 if failed else 0


def _play(args, out: Path, mode: str, inputs: list, frames_dir: Path, images_dir: Path) -> int:
    window = readback_window(args, inputs)
    report: dict = {"mode": mode, "deliveries": str(args.deliveries), "children": {}, "hashes": {}}
    for api in args.apis:
        record = _run_child(args, out, api, frames_dir)
        report["children"][api] = record
        print(f"[PLAYER] {api}: {record.get('drawn')} frames drawn in {record.get('seconds')} s"
              + (f"; ERROR {record['error']}" if record.get("error") else ""), flush=True)
        if not record.get("error"):
            if not args.windows:
                try:
                    capture_rows(out, api, inputs, window)
                except (OSError, ValueError, KeyError) as error:
                    record["error"] = str(error)
                    continue
            rows, _ = _frames(out, api)
            report["hashes"][api] = [row.get("hash") for row in rows]
            report["input_indices"] = [row["input"] for row in rows]
    if all(api in report["hashes"] for api in APIS):
        windows = json.loads(Path(args.windows).read_text(encoding="utf-8")) if args.windows else None
        report["rule_b"] = rule_b(out, mode, args.switch_input, windows, inputs, frames_dir, images_dir)
        rb = report["rule_b"]
        evidence_media.publish(images_dir, out / "failing_frames")
        print(f"[PLAYER] rule (b): {rb['compared']} frames compared ({rb['hash_equal']} hash-equal), "
              f"{len(rb['failed_frames'])} failing; {'PASS' if rb['pass'] else 'FAIL'}", flush=True)
    if args.against is not None:
        baseline = json.loads(Path(args.against).read_text(encoding="utf-8"))
        report["against"] = {api: against(out, api, baseline, window) for api in report["hashes"]}
        for api, entry in report["against"].items():
            print(f"[PLAYER] {api} against the baseline: {json.dumps(entry)[:300]}", flush=True)
    (out / REPORT_NAME).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    ok = all(not c.get("error") for c in report["children"].values())
    ok = ok and report.get("rule_b", {"pass": True})["pass"]
    ok = ok and all(e.get("identical", True) for e in report.get("against", {}).values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
