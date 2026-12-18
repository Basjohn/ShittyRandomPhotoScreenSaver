"""N3.9's proof (``Current_Plan.md`` N3.9): a display move carries a mode's GPU-held history (its storage buffers) from
the source's native item to the target's inside the core, so Extruded Bubble's drift after the move equals an
uninterrupted run.

It plays a recorded delivery stream (``native_record_identity.py --deliveries``: the records, settings, cards, target
sizes and drift-arena writes the product's route delivered), with the native stream player's own pieces
(``native_stream_player``: the mode's harness, item placement, arena and resource replay). One child process per API
(Vulkan on the module's own instance and device, under validation when its layer is found), two hidden hosts of the same
size (the move's two displays), no window ever shown. Each run starts at input 0 with fresh scenes and arena:

  reference  host A draws every input of the stream's first scene.
  carry      host A draws up to the hop. The capture is asked as input CAPTURE's record is published (the move's fade-out
             starts), and A keeps drawing to HOP (the fade-out) and until the capture has landed (the hold). Host B's item
             takes A's capture (``carry_storage_from``, as the route's adopt does), A's scene closes, and B draws from HOP.
  control    the same move without the capture or the carry: B's drift restarts (run before and after the carry, so
             the target's first frames are timed at the same cache warmth).

Judged on each API: every storage buffer the carry's last record left equal to the reference's, byte for byte; the
carry's frames from HOP equal to the reference's (byte identity; OpenGL's multisampled frames, whose translucent blends
differ by a level between identical runs, within a second reference run's floor and the store's margin, or within that
one level); the control's drift buffers and frames differ (the restart the operator saw). Costs: the capture's buffers and bytes, its wait (records and ms), the source's frame time at the capturing record
against its neighbours, and the target's first frames with and without the seed.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/storage_carry_check.py --deliveries .artifacts/scratch/n3_9/hh1_6s
      [--capture 200 --hop 220] [--layer-path <validation layers>] [--require-validation] [--label n39_carry]
Evidence: .artifacts/evidence/native_core/n3_9/<date>_<label>/summary.json. The verdict is the last printed line
("N39 VERDICT PASS" or "N39 VERDICT FAIL: ..."). The command exits nonzero on failure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
import traceback
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _path in (HERE, ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import host_check  # noqa: E402
import vk_validation  # noqa: E402

APIS = ("opengl", "vulkan")
CHILD_TIMEOUT_S = 1800
#: The hold's own bound in the product is 0.5 s (``_HISTORY_CAPTURE_DEADLINE_S``); the harness waits longer so a slow
#: capture is measured rather than cut, and the verdict judges the measured wait against the product's bound.
CAPTURE_WAIT_S = 5.0
PRODUCT_HOLD_S = 0.5
#: The drift's own buffers (``extruded_bubble_program``): the control must change these.
DRIFT_BUFFERS = ("drift_out",)
#: ``reactivity_store.FLOOR_MARGIN``: frames past the two-run floor allowed (OpenGL multisampled only).
FLOOR_MARGIN = 2
#: OpenGL's multisampled translucent blends differ by a level between identical runs on this driver
#: (``reactivity_store``): a frame past the floor passes when no pixel is more than this many levels off.
OPENGL_NOISE_LEVEL = 1
_ALLOWED_ENV: set[str] = set()


# --------------------------------------------------------------------------------------------------- the stream

def first_scene(inputs: list) -> int:
    """The end (exclusive) of the stream's first scene: contiguous drawn inputs from 0 under one scene key."""
    from tools.visualizer_replay.native_stream_adapters import scene_key

    card = variant = programs = None
    first = None
    for line in inputs:
        card = line.get("card", card)
        variant = line.get("variant", variant)
        programs = line.get("programs", programs)
        if not line["drawn"] or card is None:
            return line["input"]
        key = scene_key(card, variant, line.get("resource_owner"), programs)
        if first is None:
            first = key
        elif key != first:
            return line["input"]
    return len(inputs)


class Delivery:
    """One run's replay of the delivered inputs, in the player's order: settings, card, sizes, variant, the record, the
    arena's writes (every input's), the program fence and the resource calls."""

    def __init__(self, folder: Path, header: dict, inputs: list, records_path: Path, module) -> None:
        from tools.visualizer_replay.native_stream_resources import ResourceReplay

        self.inputs = inputs
        self.arena = module.Arena(header["arena"], folder / "geometry.bin") if header.get("arena") else None
        self.resources = ResourceReplay(folder, header, inputs)
        self.records = records_path.open("rb")
        self.settings = self.card = self.sizes = self.current = self.variant = None
        self.programs = None

    def take(self, line: dict) -> None:
        for key in ("settings", "card", "sizes", "variant"):
            if key in line:
                setattr(self, key, line[key])
        if "record" in line:
            offset, size = line["record"]
            self.records.seek(offset)
            self.current = self.records.read(size)
            if len(self.current) != size:
                raise ValueError("truncated delivery record; regenerate deliveries")
        if self.arena is not None and line.get("geometry"):
            self.arena.apply(line["geometry"])
        self.programs = line.get("programs", self.programs)
        self.resources.fence_programs(self.programs)

    def owner(self, line: dict):
        from tools.visualizer_replay.native_stream_adapters import scene_key

        return scene_key(self.card, self.variant, line.get("resource_owner"), self.programs)

    def close(self) -> None:
        self.records.close()
        if self.arena is not None:
            self.arena.close()


class Placed:
    """One item on one host: the harness scene, its stream and whether it has drawn."""

    def __init__(self, core, engine, host, base) -> None:
        self.host = host
        self.scene = base.Scene(core, engine, host)
        self.stream = base.Stream()
        self.fresh = True

    @property
    def mode(self):
        return self.scene.mode

    def close(self, app) -> None:
        self.scene.close(app)
        self.stream.close()


def draw(placed: Placed, run: Delivery, line: dict, *, read: bool, placed_hook=None) -> tuple[bytes | None, float]:
    """One delivered input drawn on ``placed`` (one native draw, checked); its pixels when ``read``, and the wall time
    of the frame. ``placed_hook``: called once the item holds its program and stream, before the record is published
    (the route's order: the pending bind, then the move's carry, in one GUI-thread call)."""
    from tools.visualizer_replay import native_stream_player as player
    from tools.visualizer_replay.native_stream_adapters import prepare
    from tools.visualizer_replay.native_stream_cost import rescale, rescale_settings

    key = run.owner(line)
    if placed.fresh:
        _dpr, _variant, owner, epoch = key
        placed.host.set_device_pixel_ratio(float(run.card["dpr"]))
        run.resources.detach()
        run.resources.attach(placed.mode, owner, epoch)
    run.resources.advance(line)
    shown, shown_sizes = rescale(run.card, run.sizes or {}, "card")
    entry = {"card": shown, "shown": shown, "settings": rescale_settings(run.settings, run.card, shown),
             "sizes": shown_sizes, "variant": run.variant}
    card = placed.scene.place(entry, float(run.card["dpr"]), placed.stream)
    if placed.fresh:
        prepare(placed.scene)
        if run.arena is not None:
            placed.mode.geometry_arena(run.arena.name)
        placed.fresh = False
    if placed_hook is not None:
        placed_hook()
    placed.stream.publish(run.current, float(line["input"]))
    placed.mode.update()
    window = None if read else (-2, -1)        # outside the window: one frame drawn, nothing read back
    started = time.perf_counter()
    pixels = player.render_verified_input(placed.scene, card, placed.host, line["input"], window)
    elapsed = (time.perf_counter() - started) * 1000.0
    return (None if pixels is None else pixels.tobytes()), elapsed


def read_storage(placed: Placed, timeout_s: float = 10.0) -> dict[str, dict]:
    """Every storage buffer as the item's last record left it (the harness readback, a record that dispatches nothing)."""
    placed.mode.read_storage()
    placed.mode.update()
    deadline = time.monotonic() + timeout_s
    data = None
    while data is None and time.monotonic() < deadline:
        placed.host.frames(1)
        data = placed.mode.storage_data()
    if data is None:
        raise RuntimeError("the storage readback did not complete")
    return {d["name"]: {"kind": d.get("kind"), "size": d.get("size"), "data": bytes(d["data"])} for d in data}


# --------------------------------------------------------------------------------------------------- the runs

def play(core, engine, app, hosts, folder, header, inputs, records_path, module, base, end, read_from, *,
         capture=None, hop=None, carry=False) -> dict:
    """One run, its frames read from ``read_from``. Without ``hop``: host A draws [0, end). With it: A draws [0, hop)
    (asking the capture at ``capture`` when given), then B draws [hop, end), taking A's capture first when ``carry``."""
    run = Delivery(folder, header, inputs, records_path, module)
    source = target = None
    out: dict = {"frames": {}, "pixels": {}, "times_ms": {}}
    try:
        source = Placed(core, engine, hosts[0], base)
        current = source
        asked_at = None
        for line in inputs[:end]:
            index = line["input"]
            run.take(line)
            if hop is not None and index == hop:
                if asked_at is not None:
                    # The hold: the source stays (drawn at no new record) until its capture lands.
                    waits = 0
                    deadline = time.monotonic() + CAPTURE_WAIT_S
                    while source.mode.storage_capture_state() != "landed" and time.monotonic() < deadline:
                        source.host.frames(1)
                        waits += 1
                    if "landed_ms" not in out and source.mode.storage_capture_state() == "landed":
                        out["landed_ms"] = round((time.perf_counter() - asked_at) * 1000.0, 2)
                        out["landed_at_input"] = index
                    out["hold_extra_frames"] = waits
                    out["capture_state_at_hop"] = source.mode.storage_capture_state()
                    out["source_carry_state"] = source.mode.state().get("storage_carry")
                target = Placed(core, engine, hosts[1], base)
                current = target
                if carry:
                    giver = source

                    def hook(_target=target, _giver=giver):
                        out["carried_buffers"] = _target.mode.carry_storage_from(_giver.mode)
                else:
                    hook = None
                pixels, elapsed = draw(target, run, line, read=index >= read_from, placed_hook=hook)
                out["times_ms"][index] = round(elapsed, 3)
                if pixels is not None:
                    out["frames"][index] = hashlib.sha256(pixels).hexdigest()
                    out["pixels"][index] = zlib.compress(pixels, 1)
                source.close(app)                 # the source item outlives the carry (its route keeps it)
                host_check._flush_deletes(app)
                source = None
                continue
            if capture is not None and index == capture:
                current.mode.capture_storage()
                asked_at = time.perf_counter()
            pixels, elapsed = draw(current, run, line, read=index >= read_from)
            out["times_ms"][index] = round(elapsed, 3)
            if pixels is not None:
                out["frames"][index] = hashlib.sha256(pixels).hexdigest()
                out["pixels"][index] = zlib.compress(pixels, 1)
            if asked_at is not None and source is not None and "landed_ms" not in out \
                    and source.mode.storage_capture_state() == "landed":
                out["landed_ms"] = round((time.perf_counter() - asked_at) * 1000.0, 2)
                out["landed_at_input"] = index
        out["last_state_carry"] = current.mode.state().get("storage_carry")
        out["storage"] = read_storage(current)
    finally:
        for placed in (source, target):
            if placed is not None:
                placed.close(app)
        run.close()
        host_check._flush_deletes(app)
    return out


def _digest(storage: dict) -> dict:
    return {name: {"kind": b["kind"], "bytes": len(b["data"]), "sha256": hashlib.sha256(b["data"]).hexdigest()[:16]}
            for name, b in sorted(storage.items())}


def _pixel_difference(a: bytes, b: bytes) -> dict:
    """Two frames' difference: the pixels (RGBA8) that differ and the largest level step."""
    import numpy as np

    x = np.frombuffer(zlib.decompress(a), dtype=np.uint8).astype(np.int16).reshape(-1, 4)
    y = np.frombuffer(zlib.decompress(b), dtype=np.uint8).astype(np.int16).reshape(-1, 4)
    step = np.abs(x - y)
    return {"pixels": int(np.count_nonzero(step.max(axis=1))), "max_level": int(step.max())}


def _frames_against(run: dict, reference: dict, judged: list[int]) -> dict:
    unequal = [i for i in judged if run["frames"].get(i) != reference["frames"].get(i)]
    worst = [(i, _pixel_difference(run["pixels"][i], reference["pixels"][i])) for i in unequal
             if i in run["pixels"] and i in reference["pixels"]]
    return {"unequal": unequal, "differences": {str(i): d for i, d in worst[:24]},
            "max_level": max((d["max_level"] for _i, d in worst), default=0),
            "max_pixels": max((d["pixels"] for _i, d in worst), default=0)}


def _near(times: dict, at: int, span: int = 6) -> dict:
    around = [times[i] for i in range(at - span, at + span + 1) if i in times and i != at]
    return {"at_ms": times.get(at), "neighbours_median_ms": round(statistics.median(around), 3) if around else None}


def round_carry(core, engine, app, args) -> dict:
    from tools.visualizer_replay import native_stream_player as player

    folder = Path(args.deliveries)
    header, inputs, records_path = player.read_deliveries(folder)
    mode = header["mode"]
    module, base = player._harness(mode)
    player._configure(module, inputs)
    base.SCENE_QML = player.SCENE_QML % {b"margin": base.MARGIN}
    end = first_scene(inputs)
    capture = args.capture if args.capture is not None else end // 2
    hop = args.hop if args.hop is not None else capture + 20
    if not 0 < capture < hop < end - 8:
        raise ValueError(f"need 0 < capture ({capture}) < hop ({hop}) < the first scene's end ({end}) - 8")
    import math

    first_card = next(line["card"] for line in inputs if "card" in line)
    dpr0 = float(first_card["dpr"])
    pixels = tuple(int(math.ceil(v * dpr0)) for v in first_card["item_size"])
    size = tuple(max(base.HOST_PIXELS[i], math.ceil(pixels[i] + 2 * base.MARGIN * dpr0)) for i in (0, 1))
    hosts = (core.hidden_host(*size), core.hidden_host(*size))
    facts: dict = {"mode": mode, "inputs": end, "capture": capture, "hop": hop, "host_pixels": list(size)}
    checks: dict = {}
    try:
        common = (core, engine, app, hosts, folder, header, inputs, records_path, module, base, end, hop)
        reference = play(*common)
        # OpenGL's multisampled translucent blends differ by a level between identical runs on this driver
        # (``reactivity_store``): its frames are judged against a second reference, the two-run noise floor.
        variant = next((line["variant"] for line in inputs if "variant" in line), None)
        repeat = play(*common) if args.api == "opengl" and module.multisampled(variant) else None
        # The controls bracket the carry, so the target's first frames are timed at the same cache warmth.
        control = play(*common, hop=hop)
        carried = play(*common, capture=capture, hop=hop, carry=True)
        control_after = play(*common, hop=hop)
    finally:
        for host in hosts:
            host.close()
        host_check._flush_deletes(app)

    ref_storage, carry_storage, control_storage = (r["storage"] for r in (reference, carried, control))
    facts["storage"] = _digest(ref_storage)
    facts["carry_storage"] = _digest(carry_storage)
    facts["control_storage"] = _digest(control_storage)
    seedable = sorted(ref_storage)
    facts["captured_buffers"] = carried.get("carried_buffers")
    facts["storage_bytes"] = sum(len(b["data"]) for b in ref_storage.values())
    facts["capture"] = {key: carried.get(key) for key in ("landed_ms", "landed_at_input", "hold_extra_frames",
                                                          "capture_state_at_hop", "source_carry_state")}
    facts["capture"]["records_waited"] = (None if carried.get("landed_at_input") is None
                                          else carried["landed_at_input"] - capture)
    facts["capture"]["source_frame"] = _near(carried["times_ms"], capture)
    facts["capture"]["reference_frame"] = _near(reference["times_ms"], capture)
    first = [carried["times_ms"].get(hop + i) for i in range(3)]
    unseeded = [[run["times_ms"].get(hop + i) for i in range(3)] for run in (control, control_after)]
    facts["seed"] = {"target_first_frames_ms_seeded": first, "target_first_frames_ms_unseeded": unseeded,
                     "first_frame_over_unseeded_ms": round(first[0] - statistics.mean(u[0] for u in unseeded), 3),
                     "target_state": carried.get("last_state_carry")}
    judged = [i for i in range(hop, end)]
    against = _frames_against(carried, reference, judged)
    against_control = _frames_against(control, reference, judged)
    facts["frames_judged"] = len(judged)
    facts["carry_frames"] = against
    facts["control_frames"] = {k: v for k, v in against_control.items() if k != "unequal"}
    facts["control_frames"]["unequal"] = len(against_control["unequal"])
    if repeat is not None:
        floor = _frames_against(repeat, reference, judged)
        outside = [i for i in against["unequal"] if carried["frames"].get(i) != repeat["frames"].get(i)]
        facts["frame_rule"] = {"rule": "OpenGL multisampled: within the two-run floor (the store's 2x margin), "
                                       f"or no pixel more than {OPENGL_NOISE_LEVEL} level off",
                               "floor_frames": len(floor["unequal"]), "floor_max_level": floor["max_level"],
                               "floor_max_pixels": floor["max_pixels"], "outside_floor": outside,
                               "allowed": FLOOR_MARGIN * len(floor["unequal"])}
        within_floor = len(outside) <= FLOOR_MARGIN * len(floor["unequal"]) < len(judged)
        frames_ok = within_floor or against["max_level"] <= max(OPENGL_NOISE_LEVEL, floor["max_level"])
    else:
        facts["frame_rule"] = {"rule": "byte identity"}
        frames_ok = not against["unequal"]
    facts["drift_buffers"] = [name for name in DRIFT_BUFFERS if name in ref_storage]
    facts["buffers_unequal_carry"] = [n for n in seedable if carry_storage.get(n, {}).get("data") != ref_storage[n]["data"]]
    facts["buffers_unequal_control"] = [n for n in seedable
                                        if control_storage.get(n, {}).get("data") != ref_storage[n]["data"]]

    checks["the_capture_landed_and_was_carried"] = (
        bool(carried.get("carried_buffers")) and carried.get("capture_state_at_hop") == "landed"
        and (carried.get("last_state_carry") or {}).get("seeds_applied") == 1)
    # The records the hold waited past the fade-out, at the slowest display's 60 Hz, inside the product's hold.
    checks["the_capture_landed_within_the_products_hold"] = (
        carried.get("hold_extra_frames") is not None
        and carried["hold_extra_frames"] * 1000.0 / 60.0 <= PRODUCT_HOLD_S * 1000.0)
    checks["every_storage_buffer_equals_the_uninterrupted_run"] = (
        bool(seedable) and not facts["buffers_unequal_carry"])
    checks["every_frame_after_the_hop_equals_the_uninterrupted_run"] = frames_ok and len(judged) > 0
    control_floor = max(OPENGL_NOISE_LEVEL, facts["frame_rule"].get("floor_max_level", 0))
    checks["control_the_drift_restarts_without_the_carry"] = (
        bool(facts["drift_buffers"]) and all(n in facts["buffers_unequal_control"] for n in facts["drift_buffers"])
        and len(against_control["unequal"]) > FLOOR_MARGIN * facts["frame_rule"].get("floor_frames", 0)
        and against_control["max_level"] > control_floor)
    checks["control_nothing_seeded_without_the_carry"] = (
        (control.get("last_state_carry") or {}).get("seeds_applied", 0) == 0)
    return {"pass": all(checks.values()), "checks": checks, "facts": facts}


# --------------------------------------------------------------------------------------------------- the process

def child(args) -> dict:
    root = host_check._root(args.repo)
    record: dict = {"api": args.api, "rounds": ["carry"], "module_loaded": False, "instance_created": False}
    if args.api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="storage-carry-check")
        from PySide6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
    else:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication([sys.argv[0]])
    from PySide6.QtQml import QQmlEngine
    from rendering.native import NativeCoreUnavailable, load

    try:
        core = load((root / args.module_dir) if not Path(args.module_dir).is_absolute() else Path(args.module_dir))
    except NativeCoreUnavailable as exc:
        record["error"] = f"the module did not load: {exc.reason}"
        return record
    record["module_loaded"] = True
    record["runtime"] = dict(core.info)
    vulkan = args.api == "vulkan"
    if vulkan:
        instance = core.vulkan_instance(validation=True)
        record["instance"] = instance
        if not instance.get("ok"):
            record["error"] = f"the Vulkan instance failed: {instance.get('instance', {}).get('error')}"
            return record
        record["instance_created"] = True
        core.set_vulkan_phase("n39 carry")
    engine = QQmlEngine()
    try:
        try:
            record["carry"] = round_carry(core, engine, app, args)
        except Exception:
            record["carry"] = {"pass": False, "error": traceback.format_exc()}
    finally:
        host_check._flush_deletes(app)
        record["live_hosts_at_end"] = core.live_hosts()
        record["composites_at_end"] = core.composite_live()
        if vulkan:
            teardown = core.destroy_vulkan_instance()
            messages = teardown.pop("messages", {}) if isinstance(teardown, dict) else {}
            summary = vk_validation.validation_summary(messages)
            record["instance_teardown"] = teardown
            record["validation"] = {"layer_loaded": bool(record["instance"].get("validation_layer_loaded")),
                                    "per_phase": messages.get("per_phase"),
                                    **{k: v for k, v in summary.items() if k != "groups"},
                                    "attribution": summary["groups"]}
        del engine
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--deliveries", required=True, help="a delivery stream (native_record_identity --deliveries)")
    parser.add_argument("--capture", type=int, default=None, help="the input whose record serves the capture")
    parser.add_argument("--hop", type=int, default=None, help="the first input the target draws")
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--apis", nargs="+", default=list(APIS), choices=APIS)
    parser.add_argument("--label", default="n39_carry")
    parser.add_argument("--layer-path", type=Path, default=None)
    parser.add_argument("--require-validation", action="store_true")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        try:
            record = child(args)
        except Exception:
            text = traceback.format_exc()
            record = {"api": args.api, "error": text.strip().splitlines()[-1], "traceback": text}
        args.child_json.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        return 0

    vk_validation.use_layer_path(args.layer_path, _ALLOWED_ENV)
    root = host_check._root(args.repo)
    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", "n3_9", args.label)
    out.mkdir(parents=True, exist_ok=True)
    environment = vk_validation.environment_record(_ALLOWED_ENV)
    results: dict = {}
    for api in [a for a in APIS if a in args.apis]:
        child_json = out / f"child_{api}.json"
        child_json.unlink(missing_ok=True)
        command = [sys.executable, str(Path(__file__).resolve()), "--child", "--api", api, "--repo", str(root),
                   "--module-dir", args.module_dir, "--deliveries", str(Path(args.deliveries).resolve()),
                   "--child-json", str(child_json)]
        for flag, value in (("--capture", args.capture), ("--hop", args.hop)):
            if value is not None:
                command += [flag, str(value)]
        started = time.monotonic()
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, cwd=str(root))
            exit_code, stderr = proc.returncode, proc.stderr
        except subprocess.TimeoutExpired as exc:
            exit_code, stderr = "timeout", str(exc.stderr or "")
        record = json.loads(child_json.read_text(encoding="utf-8")) if child_json.exists() else {
            "api": api, "rounds": ["carry"], "error": f"the child process ended without a record ({exit_code})"}
        child_json.unlink(missing_ok=True)
        record["exit_code"] = exit_code
        record["seconds"] = round(time.monotonic() - started, 1)
        record["stderr_tail"] = (stderr or "")[-4000:]
        results[api] = record
    verdicts = {api: host_check.api_verdict(api, record, args.require_validation) for api, record in results.items()}
    failed = [reason for _ok, reasons in verdicts.values() for reason in reasons]
    if not environment["clean"]:
        failed.append(f"environment: {', '.join(environment['contaminating_set'])} set")
    summary = {"apis": args.apis, "deliveries": str(args.deliveries), "environment": environment,
               "require_validation": args.require_validation,
               "verdicts": {api: {"pass": ok, "failed": reasons} for api, (ok, reasons) in verdicts.items()},
               "results": results, "pass": not failed}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    for api, (ok, reasons) in verdicts.items():
        print(f"{api}: {'PASS' if ok else 'FAIL'}" + ("" if ok else " (" + "; ".join(reasons)[:2000] + ")"))
    print(f"evidence: {out / 'summary.json'}")
    print("N39 VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(failed)[:4000]))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
