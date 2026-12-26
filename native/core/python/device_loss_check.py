"""N3.6's lifetime proofs: the device-loss rebuild and the release timing (Current_Plan.md item 8b, "N3.6 Lifetime";
research ``Docs/Future_Work/Native_Core_QRhi_Research_N3.md`` sections 11 and 12; ``native/core/src/host_adapter.cpp``,
``frame_driver.cpp``, ``vulkan_context.cpp``).

The core owns the ``VkDevice`` Qt adopts and Qt's recovery re-adopts the device it was given, so after a loss the core
hands the window a new device from ``sceneGraphInvalidated`` (the render thread) before Qt's next QRhi, destroys the lost
one once Qt's QRhi on it is gone, and every core object is made again by its owner. A real loss cannot be caused here
(a TDR resets the whole GPU), so the hidden host's harness-only entry ``HiddenHost.force_device_loss`` sends a frame
down the same path a lost device takes (no environment flag). The scene is N4.a's Crossfade item at progress 0.5
(``fullscreen_pass_check``'s scene: two real photos, so both textures show), never a window on a screen.

Rounds (one child process per API):
  rebuild   LOSSES forced losses in a row on one host. Each: the frame after the loss is drawn with nothing published
            (the stream's last record), the item's textures reported lost once to their owner, which sends them again
            (the product owner's lost edge), and the next frame equals the frame before the loss exactly. Vulkan: each
            loss handed the window a new device from the invalidation on the render thread, Qt's new QRhi runs on it
            (``setGraphicsDevice`` from that slot takes effect for the rebuild: the threading the plan asked settled
            first), the lost device was destroyed (its job service stopped first), one device and one job service live
            after every loss, and the images sent again went through the new device's job service. The frame driver
            stays attached and records again.
  control   (Vulkan) the same loss with ``swap_device=False``: Qt's new QRhi adopts the old device again. With the
            rebuild round this shows that the slot's store is what moves Qt's rebuild to the new device.
  release   (each API; the release-timing box, research section 12, ``rhi_owned.h``) the GPU timer timing the probe
            pass every frame, then a detach released inside the next frame (``detach(at_frame_edge=True)``, a window
            host's release): no wait inside that frame, and on Vulkan the timer's raw query pool handed to the device's
            deferred queue; a driver attached again destroys it at a later edge, once Qt's frames waited for its last
            use; a second pool left with no later frame goes at the host's close, its device idle; the scene graph
            invalidated outside any frame (no frame follows) is met by QRhi::finish() at that edge. On Vulkan the
            round's power is pool_deferred_not_destroyed with the frames really overlapping (Qt's offscreen frame waits
            only for readbacks, so two are in flight and validation would see a pool destroyed early); the tests hold
            each reading changed. No older module was run as its control (ABI 29 has no in-frame detach). On OpenGL no
            frame ever waits for a queue, so the timer's release_waits there is a fact (opengl_release_waits), not a
            check (checkpoint audit 11 L4).
  scenes    (checkpoint audit 11 M3) the same forced losses, LOSSES in a row, across the owners the Crossfade never
            crosses one with, each frame after a loss equal to the frame before (nothing published): "program", one mode
            program with a compute kernel writing mode storage, a scene target with depth, a mesh, a bloom step and the
            composite (mix_spec; the mesh sent again by its owner, which has no lost edge; the storage's lost edge told
            once a loss); "spectrum", the native Spectrum on a frame the product route delivered (``delivered_records``,
            taken by the OpenGL child and shared with the Vulkan child); "background", the background layer with a
            backdrop pyramid and material cards over it (the layer sends its photo again through its own lost edge).
  lost      (Vulkan; checkpoint audit 11 M1) the rebuild round's LOSSES losses, each a real one Qt's own QRhi reports
            (``HiddenHost.inject_device_loss``: Qt's queue answers its next ``vkQueueSubmit`` with
            ``VK_ERROR_DEVICE_LOST``, harness only): the frame after the injected submit takes the lost path by itself
            (reason "lost", ``qrhi_lost``), the ``VK_EXT_device_fault`` report runs once for the lost device, the frame
            driver skips its finish on the lost QRhi, and the lost device's job service is told before its stop (L2:
            ``told_device_lost``, its cache save skipped); every check of the rebuild round holds too.
  retry     (Vulkan; M2) a sticky injected loss (every submit lost, as a really lost device's) with RETRY_FAILURES
            forced device creation failures: each frame until the replacement is made fails with its reason (the host
            stays open, the lost device never handed to Qt again), then the replacement is made, the lost device goes
            (its job service told), and the frame after the re-send equals the frame before the loss.
  mesh      (Vulkan; D6 / N6.7 mesh-shader readiness, ABI 50) a hidden host's device reports VK_EXT_mesh_shader's
            supported and enabled state apart (enabled: created with it and vkCmdDrawMeshTasksEXT resolving on it), its
            output and workgroup limits, and the host draws the probe exactly; after a real (injected) loss the
            replacement device probes again with the same answer. Negative control: ``device_without_mesh_shader`` (the
            extension treated as not offered): the next device starts and draws the probe as exactly, reports the
            extension neither supported nor enabled with the reason, and the draw command does not resolve on it.
  lists     (Vulkan; ABI 90) a list of extensions that fails (``NativeCore.extension_list_failures``): the process
            instance is refused with that reason and made at the next asking; so is a hidden host's device, which leaves
            nothing behind. One that says it grew between its two calls (VK_INCOMPLETE) is asked again, three times at
            most: once and three times over, the device has the same extensions as any other and draws the probe exactly.
  window_lost  (Vulkan; checkpoint audit 11 M1 on Qt's threaded render loop, ABI 50) a real Qt Quick window, shown but
            never visible (host_check's off-screen window) and never on the primary display: its device answers Qt's
            next submit with VK_ERROR_DEVICE_LOST (``WindowHost.inject_device_loss``), and Qt's own loop meets it: the
            window record's sceneGraphInvalidated slot (render thread) replaces the device, Qt's new QRhi runs on it,
            the lost device is destroyed at the next sceneGraphInitialized with its job service told it was lost (L2),
            the fault report runs once, and the probe drawn after equals the probe before byte for byte.
  window_retry  (Vulkan; M2 on Qt's loop) the same with a sticky loss and RETRY_FAILURES forced creation failures: each
            failure is one invalidation that keeps the lost device (no frame of ours is lost for good: Qt makes its
            next QRhi on it, meets the loss again, and the slot retries), then the replacement is made, the window
            draws again, and the probe equals the one before.
Every round with a loss also checks L1: no core wrapper (``rhi_owned.h``) is live on the old QRhi right after its scene
graph's invalidation (``core_wrappers_live_after_invalidation``), where it held some before.
On Vulkan the instance has the Khronos validation layer with synchronisation validation (``--layer-path``); every message
is attributed (``vk_validation.py``).

Not proved here: a TDR itself (the injected submit leaves the device alive; the queue is let idle first, since a lost
device runs nothing; on a really lost device Qt's QRhi made on it again may also fail to be made at all, which no
injection here reaches), and OpenGL's real loss (a failed ``makeCurrent``). The window rounds show Qt's threaded loop
recovering on a shown, invisible window; a visible window's swapchain on a real display is the Display 1 session's.

Usage (repository venv, from the checkout holding the built module):
  python native/core/python/device_loss_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers
  [--apis opengl vulkan] [--rounds rebuild control release scenes lost retry mesh lists window_lost window_retry]
  [--scenes program spectrum background]
  [--photos A.png B.png] [--label n36_device_loss]
Evidence: .artifacts/evidence/native_core/n3_6/<date>_<label>/ (summary.json; one PNG sheet per API: the frame before
each loss, the lost frame, the frame after). Exit 0 for PASS, 1 for FAIL; the verdict is the last printed line
("N36 LOSS VERDICT PASS" or "N36 LOSS VERDICT FAIL: ...").
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

APIS = ("opengl", "vulkan")
ROUNDS = ("rebuild", "control", "release", "scenes", "lost", "retry", "mesh", "lists", "window_lost", "window_retry")
VULKAN_ONLY = ("control", "lost", "retry", "mesh", "lists", "window_lost", "window_retry")
WINDOW_WAIT_S = 20.0    # a window loss round's wait for Qt's render loop to meet the loss and rebuild
RETRY_FAILURES = 2      # the retry round's forced device creation failures (frames refused before the replacement)
CHILD_TIMEOUT_S = 900
LOSSES = 2              # in a row on one host: a second loss proves the first rebuild left a host that can lose again
TIMED_FRAMES = 8        # the release round's frames with the timer writing its pool
EDGE_FRAMES = 4         # frames after the detach: more than Vulkan's two frames in flight
RELEASE_HOST = (64, 64)
PROGRESS = 0.5          # both pictures show
LOST_EDGE_FRAMES = 4    # frames waited for the lost edge's queued call to reach the owner
SHEET_TILE = (320, 180)
_ALLOWED_ENV: set[str] = set()


def _fsc():
    import fullscreen_pass_check

    return fullscreen_pass_check


def teardown_ok(steps) -> bool:
    """A destroyed device's steps: its job service stopped first (when it had one), then the device itself."""
    steps = [str(s) for s in (steps or [])]
    tail = [s for s in steps if not s.startswith("job service stopped: ")]
    stopped_first = all(not s.startswith("job service stopped: ") for s in steps[1:])
    return (stopped_first and len(tail) == 3 and tail[0].startswith("vkDeviceWaitIdle: ")
            and tail[1] == "vkDestroyDevice" and tail[2] == "resetDeviceFunctions")


def resent_through_jobs(services: dict, device, count: int) -> bool:
    """The one live job service is the rebuilt QRhi's device's (``vulkan_context.cpp`` labels it ``device <VkDevice>``)
    and it uploaded at least the ``count`` images the owner sent again."""
    live = list((services or {}).get("services") or [])
    if len(live) != 1 or not device:
        return False
    service = live[0]
    return (service.get("label") == f"device {device}"
            and float((service.get("backend") or {}).get("uploads", 0)) >= count
            and float(service.get("published", 0)) >= count)


def job_stop_record(steps) -> dict | None:
    """The job service's stop record in a destroyed device's steps (``job service stopped: <json>``), or None."""
    prefix = "job service stopped: "
    for step in steps or []:
        if isinstance(step, str) and step.startswith(prefix):
            try:
                return json.loads(step[len(prefix):])
            except ValueError:
                return {}
    return None


def queue_count(state: dict) -> int | None:
    """The graphics family's queues in use: Qt's, the uploads' from two on, then the compile threads'."""
    value = (state.get("device") or {}).get("queues")
    return value if type(value) is int and value >= 1 else None


def resent_in_frame(services: dict, counts: dict, after: dict, count: int) -> bool:
    """Prove the no-service path actually uploaded the resent images in the frame."""
    end = after.get("in_frame_uploads")
    return (services.get("services") == [] and counts.get("job_services") == 0
            and type(end) in (int, float) and end >= count and after.get("route") == "in_frame"
            and after.get("pending") == 0)


def judge_loss(loss: dict, state: dict, *, vulkan: bool, swap: bool, reason: str = "forced") -> dict:
    """One loss record (``state["device_losses"][-1]``) and the host's state after its rebuild, judged. GPU-free (the
    tests hold every check against a record with that one fact changed). ``reason``: "forced" (the harness's forced
    path, the device alive) or "lost" (a loss Qt's own QRhi reported: checkpoint audit 11 M1)."""
    checks = {
        "qrhi_recreated": loss.get("qrhi_recreated") is True and not loss.get("error"),
        "invalidated_on_render_thread": loss.get("invalidated_on_render_thread") is True
        and loss.get("invalidated_on_gui_thread") is False,
        "no_lost_device_left": state.get("lost_device_alive") is False,
        # Audit 11 L1: every core wrapper on the old QRhi retired by its scene graph's invalidation (there were some).
        "no_core_wrapper_outlives_the_invalidation": loss.get("core_wrappers_live_after_invalidation") == 0
        and int(loss.get("core_wrappers_live_before") or 0) > 0,
    }
    if reason == "forced":
        checks["forced"] = loss.get("reason") == "forced"
    else:
        checks["lost_reported_by_qrhi"] = loss.get("reason") == "lost" and loss.get("qrhi_lost") is True
    if not vulkan:
        checks["no_device_of_ours"] = "device_swapped" not in loss and not state.get("device_alive")
        return checks
    queues = queue_count(state)
    checks["valid_queue_count"] = queues is not None
    if reason == "lost":
        # The fault detail of the lost device, read once (a replacement retried later meets the same device again).
        fault = loss.get("fault") or {}
        checks["fault_reported"] = fault.get("queried") is True or (
            "fault" in loss and not (state.get("device") or {}).get("device_fault"))
    if swap:
        # Audit 11 L2: the lost device's job service is told whether the device was lost before its stop, and a lost
        # device's teardown saves nothing of it.
        stop = job_stop_record(loss.get("lost_device_teardown"))
        really = loss.get("qrhi_lost") is True
        told = stop is not None and stop.get("told_device_lost") is really and stop.get("device_lost") is really
        if told and really and "pipeline_cache_save" in stop:
            told = str((stop["pipeline_cache_save"] or {}).get("save", "")).startswith("skipped")
        checks["job_service_told_whether_the_device_was_lost"] = (
            False if queues is None else stop is None if queues == 1 else told)
    old, new = loss.get("old_device"), loss.get("new_device")
    before, after = loss.get("qrhi_device_before"), loss.get("qrhi_device")
    checks["one_device_live"] = state.get("vulkan_live_devices") == 1 and state.get("device_alive") is True
    checks["qrhi_before_on_old_device"] = bool(before) and before not in ("0", None) and (not swap or before == old)
    if swap:
        checks["device_swapped"] = loss.get("device_swapped") is True and bool(old) and bool(new) and old != new
        checks["qrhi_rebuilt_on_new_device"] = after == new and loss.get("rebuilt_on_new_device") is True
        checks["host_reports_new_device"] = (state.get("device") or {}).get("vk_device") == new
        checks["lost_device_destroyed"] = teardown_ok(loss.get("lost_device_teardown"))
    else:
        checks["device_kept"] = loss.get("device_swapped") is False and "lost_device_teardown" not in loss
        checks["qrhi_rebuilt_on_same_device"] = after == before and loss.get("rebuilt_on_new_device") is False
    return checks


def _tile(pixels):
    from PIL import Image

    return Image.fromarray(pixels[..., :3].copy(), "RGB").resize(SHEET_TILE)


def _sheet(path: Path, tiles) -> None:
    from PIL import Image

    columns = 3
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGB", (SHEET_TILE[0] * columns, SHEET_TILE[1] * max(rows, 1)))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % columns) * SHEET_TILE[0], (index // columns) * SHEET_TILE[1]))
    sheet.save(path)


def take_lost_path(core, host, mode: str, swap: bool) -> dict:
    """Sends the host down its lost path: "forced" (the harness's forced path), "lost" (M1: Qt's queue answers its next
    submit with VK_ERROR_DEVICE_LOST, and that frame is drawn), "retry" (M2: every submit lost, RETRY_FAILURES device
    creations failing; the frames until the replacement is made are refused). Returns the refused frames' reasons."""
    if mode == "forced":
        host.force_device_loss(swap_device=swap)
        return {}
    if mode == "lost":
        host.inject_device_loss()
        host.frames(1)                          # the frame whose submit meets the loss
        return {}
    core.device_create_failures(RETRY_FAILURES)
    host.inject_device_loss(sticky=True)
    host.frames(1)
    refused = []
    for _ in range(RETRY_FAILURES):             # each frame retries the replacement; each creation fails, forced
        try:
            host.frames(1)
        except RuntimeError as exc:
            refused.append(str(exc))
    return {"refused": refused}


def judge_retry(loss: dict, state: dict, refused: list, remaining: int) -> dict:
    """M2's loss record: the frames refused while the replacement could not be made, each with its reason, then the
    replacement made (the rebuild round's checks hold the rest), the fault reported only at the first attempt."""
    failures = loss.get("replacement_failures") or []
    return {
        "frames_refused_until_replaced": len(refused) == RETRY_FAILURES
        and all("no new device" in r and "forced" in r for r in refused),
        "replacement_retried_until_made": loss.get("replacement_attempts") == RETRY_FAILURES + 1
        and len(failures) == RETRY_FAILURES and loss.get("device_swapped") is True
        and loss.get("replacement_pending") is False,
        "fault_not_reported_again": "fault" in loss and loss.get("device_already_lost") is True,
        "host_not_pending": state.get("replacement_pending") is False and remaining == 0,
    }


def complete_fixture_warming(scene, image):
    """Finish only explicitly reported pipeline warming before judging this fixture's draw.

    No new input is published and a black non-warming result is returned unchanged for the caller's failure gate.
    A unit still pending is compiled on a thread of its own, which takes time and not frames (a busy machine): that is
    waited for by the clock, at most ``host_check.SETTLE_S``. Then the native build-unit count bounds the frames; a
    broken warm-up cannot turn this into an unbounded wait.
    """
    from host_check import SETTLE_S

    observations = []

    def observe():
        state = scene.mode.state()
        warm = dict(state.get("warm") or {})
        observations.append({"max_rgb": int(image[..., :3].max()), "draws": state.get("draws"),
                             "reason": state.get("last_reason"), "warm": warm})
        return state, warm

    state, warm = observe()
    if not str(state.get("last_reason") or "").startswith("warming:"):
        return image, observations
    units = warm.get("build_units")
    if type(units) is not int or not 0 < units <= 32:
        raise RuntimeError(f"loss fixture has invalid/unbounded warm-up units: {units!r}")
    deadline = time.monotonic() + SETTLE_S
    frames = units + 1
    while frames:
        if warm.get("units_pending") and time.monotonic() < deadline:
            time.sleep(0.002)
            observations.pop()      # a wait leaves only the frame that ended it
        else:
            frames -= 1
        scene.mode.update()
        image = scene.read()
        state, warm = observe()
        if not str(state.get("last_reason") or "").startswith("warming:"):
            return image, observations
    raise RuntimeError("loss fixture did not complete its reported pipeline warm-up")


def round_losses(core, engine, app, api: str, folder: Path, photo_paths, *, swap: bool, tiles: list,
                 mode: str = "forced") -> dict:
    fsc = _fsc()
    vulkan = api == "vulkan"
    checks: dict = {}
    facts: dict = {"losses": [], "mode": mode}
    images = fsc.photos(photo_paths, fsc.CARD)
    host = core.hidden_host(fsc.CARD[0] + 2 * fsc.MARGIN, fsc.CARD[1] + 2 * fsc.MARGIN)
    scene = None
    try:
        scene = fsc.Scene(core, engine, host, 1.0)
        values = fsc._values("crossfade", {}, images, fsc.CARD, {}, "crossfade")
        _core, settings, record = fsc.split_values("crossfade", values[PROGRESS])
        # The program first: a frame of the item with pictures and no program records the driver's error "the mode has
        # no program", which would then stand for every later reading of the driver's error.
        scene.program("crossfade", fsc.transition_pass("crossfade", folder / "loss"), settings)
        scene.pictures(images)
        before, facts["before_draw"] = complete_fixture_warming(scene, scene.show(record))
        checks["drawn_before_the_loss"] = float(before[..., :3].max()) > 0.0
        checks["no_driver_error_before_the_loss"] = not (host.state().get("driver") or {}).get("error")
        calls: list[list[str]] = []

        def lost(names) -> None:
            # The product owner's lost edge (N5.7a's presenter, N5.2a's transitions): its pixels sent again.
            calls.append(sorted(names))
            scene.pictures(images, settle=False)

        scene.mode.on_textures_lost(lost)
        published = scene.stream.step
        for index in range(LOSSES):
            state_before = host.state()
            jobs_before = dict(scene.mode.state().get("texture_jobs") or {})
            driver_before = state_before.get("driver") or {}
            edges_before = int(driver_before.get("edges", 0))
            met = take_lost_path(core, host, mode, swap)
            lost_frame = scene.read()               # the lost path at this frame's start; nothing is published
            for _ in range(LOST_EDGE_FRAMES):       # the lost edge reaches the owner on the GUI thread (queued)
                app.processEvents()
                if len(calls) > index:
                    break
                host.frames(1)
            scene.settle()                          # the images sent again, handed to their jobs and waited for
            app.processEvents()                     # the jobs' frame requests (queued to the item on the GUI thread)
            scene.mode.update()
            after, draw_observations = complete_fixture_warming(scene, scene.read())
            state = host.state()
            losses = state.get("device_losses") or []
            loss = losses[-1] if losses else {}
            prefix = f"loss_{index}_"
            checks[prefix + "recorded"] = len(losses) == index + 1
            reason = "forced" if mode == "forced" else "lost"
            for key, ok in judge_loss(loss, state, vulkan=vulkan, swap=swap, reason=reason).items():
                checks[prefix + key] = ok
            if mode != "forced":
                # The frame driver met a QRhi that reports its device lost: no finish at its invalidation.
                driver_now = state.get("driver") or {}
                checks[prefix + "frame_driver_skipped_its_finish"] = (
                    driver_now.get("no_frame_finishes") == driver_before.get("no_frame_finishes"))
            if mode == "retry":
                remaining = int(core.device_create_failures().get("remaining", -1))
                for key, ok in judge_retry(loss, state, met.get("refused") or [], remaining).items():
                    checks[prefix + key] = ok
            checks[prefix + "lost_frame_draws_nothing_stale"] = float(lost_frame[..., :3].max()) == 0.0
            checks[prefix + "owner_called_once"] = len(calls) == index + 1 and calls[-1] == ["new", "old"]
            checks[prefix + "drawn_after_the_loss"] = float(after[..., :3].max()) > 0.0
            comparison = fsc.compare(after, before)
            checks[prefix + "frame_equals_the_one_before"] = comparison["equal"]
            driver = state.get("driver") or {}
            checks[prefix + "driver_attached_and_recording"] = (
                driver.get("released") is False and not driver.get("error")
                and int(driver.get("edges", 0)) > edges_before)
            jobs_after = dict(scene.mode.state().get("texture_jobs") or {})
            services = core.job_services_state() if vulkan else {}
            if vulkan:
                queues = queue_count(state)
                counts = core.job_counts()
                checks[prefix + "queue_count_preserved"] = queues is not None and queue_count(state_before) == queues
                checks[prefix + "one_job_service"] = counts.get("job_services") == (-1 if queues is None else int(queues >= 2))
                checks[prefix + "resent_through_the_devices_jobs"] = (
                    False if queues is None else
                    resent_in_frame(services, counts, jobs_after, len(images)) if queues == 1 else
                    resent_through_jobs(services, loss.get("qrhi_device"), len(images)))
            facts["losses"].append({"loss": loss, "comparison": comparison, "draw": draw_observations,
                                    "texture_jobs_before": jobs_before, "texture_jobs": jobs_after, "met": met,
                                    "injection": core.device_create_failures() if vulkan else None,
                                    "driver": {k: driver.get(k) for k in ("released", "error", "edges",
                                                                          "frames_recorded", "detach_requested")},
                                    "edges_before": edges_before,
                                    "job_services": services, "job_counts": core.job_counts(),
                                    "vulkan_live_devices": state.get("vulkan_live_devices")})
            tiles.extend([_tile(before), _tile(lost_frame), _tile(after)])
        checks["nothing_published_across_the_losses"] = scene.stream.step == published
        scene.mode.on_textures_lost(None)
        facts["calls"] = calls
        if vulkan:
            facts["job_services"] = core.job_services_state()
    finally:
        if vulkan:
            core.device_create_failures(0)
        if scene is not None:
            scene.close(app)
        host.frames(1)
        _flush(app)
        core.wait_jobs_idle(20000)
        facts["host_close"] = host.close()
        _flush(app)
    # L1 at the close too: nothing of the core's outlived the closing invalidation.
    checks["no_core_wrapper_outlives_the_close"] = (facts["host_close"] or {}).get(
        "core_wrappers_live_after_invalidation") == 0
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


# ----------------------------------------------------------------------- M3: the other owners across a loss

#: Checkpoint audit 11 M3: the owners the Crossfade round never crosses a loss with. "program": one mode program with
#: mode storage and its compute kernel, a scene target with depth, a mesh, a bloom step and the composite (owners:
#: ModeStorage and compute, SceneTargets, ModeMeshes, PostStages); "spectrum": the native Spectrum (SpectrumContent);
#: "background": the background layer with a backdrop pyramid and material cards over it (BackdropPyramid, the
#: layer's own lost edge); "transition" (N5.2c audit): a Cube Turn run on the background layer, its box mesh told lost
#: once a loss (``mesh:<name>``) and sent again by the layer, with a control that has no listener and stays waiting.
SCENES =("program", "spectrum", "background", "transition")
MIX_CODE = 239                 # outside the product's mode table and every harness scene's code
SCENE_SETTLE_FRAMES = 6        # frames after the re-send: the commit, the pyramid's rebuild, Spectrum's record
SPECTRUM_RECORD_INDEX = 45     # the delivered Spectrum frame (its bars up)


def mix_packs(folder: Path) -> dict:
    """The mix program's four shaders, baked by tools/regen_qrc.py's baker (compute_passes' and mesh_buffers' own)."""
    import compute_passes as cp
    import mesh_buffers as mb
    import probe_rings

    folder.mkdir(parents=True, exist_ok=True)
    return {"field.comp": probe_rings.bake(cp.FIELD_COMP, "field.comp", folder),
            "sample.frag": probe_rings.bake(cp.SAMPLE_FRAG, "sample.frag", folder),
            "box.vert": probe_rings.bake(mb.compose(mb.BOX_VERT), "box.vert", folder),
            "box.frag": probe_rings.bake(mb.compose(mb.BOX_FRAG), "box.frag", folder)}


def mix_spec(packs: dict, api: str):
    """compute_passes' field (a compute kernel writing a storage image from a stream) sampled into a scene target with
    depth, mesh_buffers' box bars (a mesh, instances from a stream) drawn over it with the depth test, a bloom chain of
    the target and the composite of both onto the card."""
    import compute_passes as cp
    import mesh_buffer_check as mbc
    import mesh_buffers as mb
    import post_stages as ps
    from rendering.native.mode import (BloomStep, CompositeStep, ComputeBinding, ComputePass, ModePass, ModeStream,
                                       ModeTarget, PassGeometry, PassSampler, StorageImage, TargetAttachment)

    target = ModeTarget("scene", (TargetAttachment("colour", "rgba8"),), depth=True)
    box = PassGeometry(packs["box.vert"], mesh="box", instances="bar_count", storage=(("Bars", "bars"),), cull="back",
                       front_face="u_front_cw")
    passes = (
        ComputePass("field", packs["field.comp"], bindings=(ComputeBinding("Knots", "knots", "stream"),
                                                            ComputeBinding("uField", "field", "image", "write")),
                    over="field"),
        ModePass("sample", packs["sample.frag"], "replace", target="scene",
                 samplers=(PassSampler("uImage", "field", filter="nearest"),)),
        ModePass("box", packs["box.frag"], "replace", target="scene", depth_test="less", depth_write=True, geometry=box),
        BloomStep("bloom", "scene.colour"),
        CompositeStep("show", "opaque_glow", "scene.colour", "bloom.glow"))
    entries = (("knot_rows", "f32", 4 * cp.KNOTS), ("knot_floats", "u32", 1), ("u_frame", "f64", 1),
               ("bar_rows", "f32", 4 * 64), ("bar_count", "u32", 1), ("bar_floats", "u32", 1))
    checks = (("knot_floats", "at_most", 4 * cp.KNOTS), ("bar_count", "at_most", 64), ("bar_floats", "at_most", 4 * 64))
    settings = {"u_field": [0.5, 0.25, 0.0, 0.0], "u_scale": [0.125, 0.125, 0.125, 0.0],
                "u_box": [11.3, 249.71, 0.6, 0.55], "u_light": [0.4, -0.6, 0.7, 0.0], "u_front_cw": mbc._front_cw(api),
                "u_bloom_strength": ps.SETTINGS["u_bloom_strength"]}
    record = {"knot_rows": cp._f32(cp.knots()), "knot_floats": 4 * cp.KNOTS, "u_frame": 0.0,
              "bar_rows": mb._f32(mb.bars()), "bar_count": mb.BARS, "bar_floats": 4 * mb.BARS}
    return cp.SceneSpec("loss_mix", passes, (target,),
                        (ModeStream("knots", "knot_rows", used="knot_floats"),
                         ModeStream("bars", "bar_rows", used="bar_floats")),
                        settings, mb.schema("loss_mix", entries, checks, code=MIX_CODE), record,
                        images=(StorageImage("field", cp.FIELD_SIZE, "rgba32f"),),
                        meshes=(("box", mb.box_mesh(), mb.box_layout(), None, None),))


def _item_rows(host, card, margin: int):
    """The item's device pixels in one frame the host renders and reads (nothing published)."""
    from dataclasses import asdict

    from composite_analysis import frame_rows

    rows = frame_rows(asdict(host.read()))
    return rows[margin:margin + card[1], margin:margin + card[0]].copy()


def cross_losses(host, app, *, read, resend, settle, vulkan: bool, tiles: list) -> tuple[dict, dict]:
    """LOSSES forced losses in a row on a drawn scene: after each, the owner's re-send (``resend``: what no lost edge
    sends by itself), ``settle`` and a frame that must equal the frame before the losses (nothing published), the loss
    judged as the rebuild round judges it."""
    fsc = _fsc()
    checks: dict = {}
    facts: dict = {"losses": []}
    before = read()
    checks["drawn_before_the_loss"] = float(before[..., :3].max()) > 0.0
    checks["no_driver_error_before_the_loss"] = not (host.state().get("driver") or {}).get("error")
    for index in range(LOSSES):
        prefix = f"loss_{index}_"
        edges_before = int((host.state().get("driver") or {}).get("edges", 0))
        host.force_device_loss(swap_device=True)
        lost_frame = read()
        for _ in range(LOST_EDGE_FRAMES):        # queued lost edges reach their owners on the GUI thread
            app.processEvents()
            host.frames(1)
        resend()
        settle()
        after = read()
        state = host.state()
        losses = state.get("device_losses") or []
        loss = losses[-1] if losses else {}
        checks[prefix + "recorded"] = len(losses) == index + 1
        for key, ok in judge_loss(loss, state, vulkan=vulkan, swap=True).items():
            checks[prefix + key] = ok
        comparison = fsc.compare(after, before)
        checks[prefix + "frame_equals_the_one_before"] = comparison["equal"]
        driver = state.get("driver") or {}
        checks[prefix + "driver_attached_and_recording"] = (
            driver.get("released") is False and not driver.get("error") and int(driver.get("edges", 0)) > edges_before)
        facts["losses"].append({"loss": loss, "comparison": comparison, "lost_frame_lit": float(lost_frame[..., :3].max()),
                                "driver": {k: driver.get(k) for k in ("released", "error", "edges", "frames_recorded")},
                                "vulkan_live_devices": state.get("vulkan_live_devices")})
        tiles.extend([_tile(before), _tile(lost_frame), _tile(after)])
    return checks, facts


def scene_program(core, engine, app, api: str, folder: Path, tiles: list) -> dict:
    import compute_pass_check as cpc
    import compute_passes as cp
    import mesh_buffer_check as mbc

    spec = mix_spec(mix_packs(folder / "mix_packs"), api)
    host = mbc._host(core, 1.0, cp.CARD)
    scene = None
    facts: dict = {}
    try:
        scene = cpc.Scene(core, engine, host, spec)
        scene.send_meshes()                        # the mesh owner's copy, uploaded at the next record
        states_lost: list = []
        textures_lost: list = []
        scene.mode.on_state_lost(lambda names: states_lost.append(sorted(names)))
        scene.mode.on_textures_lost(lambda names: textures_lost.append(sorted(names)))
        scene.draw(1)
        host.frames(2)

        def resend() -> None:
            scene.send_meshes()                    # meshes have no lost edge: their owner sends them again
            scene.mode.update()

        import host_check

        def settle():
            host.frames(SCENE_SETTLE_FRAMES)
            host_check.settle_build(app, host, scene.mode.composite)    # ABI 59: the rebuilt program's units are primed first

        checks, facts = cross_losses(host, app, read=lambda: _item_rows(host, cp.CARD, mbc.MARGIN), resend=resend,
                                     settle=settle, vulkan=api == "vulkan", tiles=tiles)
        state = scene.mode.state()
        facts.update(states_lost=states_lost, textures_lost=textures_lost, records_published=scene.step,
                     storage=state.get("storage"), meshes=state.get("meshes"), scene_targets=state.get("scene_targets"),
                     last_reason=state.get("last_reason"))
        # The storage's owner was told once per loss that its contents went (zeroed, dispatched fresh).
        checks["storage_lost_edge_each_loss"] = len(states_lost) == LOSSES and all(
            "field" in "".join(names) for names in states_lost)
        checks["nothing_published_across_the_losses"] = scene.step == 1
    finally:
        if scene is not None:
            mbc._close(scene, host, app)
        core.wait_jobs_idle(20000)
        facts["host_close"] = host.close()
        _flush(app)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


def spectrum_capture(out: Path) -> Path:
    """One delivered Spectrum frame (``delivered_records``: the product route's records on the shipped clip, GPU-free;
    the frame SPECTRUM_RECORD_INDEX): the record and the card with its settings, saved for both APIs' children (the
    OpenGL child takes it)."""
    import base64

    import delivered_records

    entries = delivered_records.delivered("spectrum", out / "work" / "deliveries")
    entry = entries[min(SPECTRUM_RECORD_INDEX, len(entries) - 1)]
    found = {"card": entry["card"], "record": base64.b64encode(entry["record"]).decode("ascii")}
    path = out / "work" / "spectrum_frame.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, default=list), encoding="utf-8")
    return path


def scene_spectrum(core, engine, app, api: str, out: Path, tiles: list) -> dict:
    import base64

    import spectrum_check as sc

    path = out / "work" / "spectrum_frame.json"
    if api == "opengl" or not path.is_file():
        path = spectrum_capture(out)
    captured = json.loads(path.read_text(encoding="utf-8"))
    record = base64.b64decode(captured["record"])
    host = core.hidden_host(*sc.HOST_PIXELS)
    scene = stream = None
    facts: dict = {}
    try:
        card = sc._card_for_item(captured["card"])
        host.set_device_pixel_ratio(float(card["dpr"]))
        scene = sc.Scene(core, engine, host)
        stream = sc.Stream()
        scene.spectrum.bind(stream.name, expect=stream.expect)
        scene.place(card)
        stream.publish(record, 1.0)
        scene.spectrum.update()
        host.frames(2)
        checks, facts = cross_losses(host, app, read=lambda: scene.read(card).copy(), resend=lambda: None,
                                     settle=lambda: (scene.spectrum.update(), host.frames(SCENE_SETTLE_FRAMES)),
                                     vulkan=api == "vulkan", tiles=tiles)
        facts["spectrum_state"] = {k: v for k, v in scene.spectrum.composite.state().items()
                                   if k in ("refused_frames", "last_refusal", "content_failures", "shown")}
        checks["one_record_published"] = stream.consumed() >= 1
    finally:
        if stream is not None:
            stream.close()
        if scene is not None:
            scene.close(app)
        host.frames(2)
        _flush(app)
        core.wait_jobs_idle(20000)
        facts["host_close"] = host.close()
        _flush(app)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


def scene_background(core, engine, app, api: str, photo_paths, tiles: list) -> dict:
    import background_layer_check as blc
    import backdrop_pyramid_check as bpc

    photo = blc.processed(Path(photo_paths[0]), "fill", blc.DISPLAY)[0]
    host = bpc._host(core, blc.WINDOW, 1.0)
    scene = None
    facts: dict = {}
    try:
        scene = bpc.BackdropScene(core, engine, host, 1.0, blc.DISPLAY, background="layer", backdrop="native")
        scene.add_cards()                          # the material cards read the backdrop's pyramid
        scene.present(photo)
        scene.settle()
        scene.frames(2)
        checks, facts = cross_losses(host, app, read=scene.read, resend=lambda: None,   # the layer's own lost edge
                                     settle=lambda: (scene.settle(), scene.frames(SCENE_SETTLE_FRAMES)),
                                     vulkan=api == "vulkan", tiles=tiles)
        layer = scene.base.layer
        facts["layer_resent"] = getattr(layer, "resent", None)
        facts["backdrop_state"] = scene.native.state() if scene.native is not None else None
        checks["layer_sent_its_image_again_each_loss"] = int(getattr(layer, "resent", 0) or 0) >= LOSSES
    finally:
        if scene is not None:
            scene.close(app)
        facts["host_close"] = bpc._close_host(app, host)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


def _transition_scene(core, engine, photo_paths):
    """A Cube Turn run (single-sampled, its box a mesh of the run) held at half way on the background layer."""
    import background_layer_check as blc
    import transition_route_check as trc

    photos = [blc.processed(Path(path), "fill", blc.DISPLAY) for path in photo_paths[:2]]
    host = blc._host(core, blc.WINDOW, 1.0)
    scene = blc.Scene(core, engine, host, 1.0, blc.DISPLAY, kind="layer")
    clock = trc.Clock()
    scene.layer._clock_ns = clock
    run = trc.production_run("cube_turn_options", [image for image, _rows in photos], 1)
    scene.present(photos[0][0])
    scene.settle()
    clock.at(run, PROGRESS)
    scene.layer.transition(run)
    scene.settle()
    scene.frames(2)
    return host, scene


def scene_transition(core, engine, app, api: str, photo_paths, tiles: list) -> dict:
    """N5.2c (audit): a content made again mid-run tells the run's owner, once a loss, the one mesh it has nothing to
    upload from (``mesh:<name>`` on the lost edge); the background layer sends it again and the frame after the resend is
    the frame before. Control: with no ``on_meshes_lost`` listener the content stays waiting for the mesh."""
    facts: dict = {}
    host, scene = _transition_scene(core, engine, photo_paths)
    try:
        layer = scene.layer
        told: list = []

        def listener(names) -> None:
            told.append(list(names))
            layer._meshes_lost(names)              # the layer's own handler: the scene's meshes sent again

        layer.mode.on_meshes_lost(listener)
        read = lambda: scene.display_rows(scene.read())                                   # noqa: E731
        checks, facts = cross_losses(host, app, read=read, resend=lambda: None,   # the layer's own lost edges
                                     settle=lambda: (scene.settle(), scene.frames(SCENE_SETTLE_FRAMES)),
                                     vulkan=api == "vulkan", tiles=tiles)
        meshes = sorted(layer._meshes)
        facts.update(meshes_told=told, run_meshes=meshes, layer_resent=layer.resent)
        checks["one_mesh_lost_edge_each_loss"] = len(told) == LOSSES and all(sorted(n) == meshes for n in told)
        checks["the_run_has_exactly_one_mesh"] = len(meshes) == 1
        checks["run_still_drawn"] = layer.state().get("run") is not None
    finally:
        scene.close(app)
        facts["host_close"] = _close_host(app, host)
    # Control: the same loss with no listener: nothing sends the mesh, the content waits for it (named), undrawn.
    host, scene = _transition_scene(core, engine, photo_paths)
    try:
        scene.layer.mode.on_meshes_lost(None)
        before = scene.display_rows(scene.read())
        host.force_device_loss(swap_device=True)
        for _ in range(LOST_EDGE_FRAMES):
            app.processEvents()
            host.frames(1)
        scene.settle()
        after = scene.display_rows(scene.read())
        reason = str(scene.mode_state().get("last_reason") or "")
        facts["control"] = {"last_reason": reason}
        checks["control_without_a_listener_waits_for_the_mesh"] = reason.startswith("lost: mesh(es)")
        checks["control_without_a_listener_is_not_drawn_again"] = not _fsc().compare(after, before)["equal"]
    finally:
        scene.close(app)
        facts["control_host_close"] = _close_host(app, host)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


def _close_host(app, host) -> dict:
    import background_layer_check as blc

    return blc._close_host(app, host)


def round_scenes(core, engine, app, api: str, out: Path, folder: Path, photo_paths, scenes) -> dict:
    """M3: each scene of ``scenes`` across LOSSES forced losses, each frame after a loss equal to the frame before."""
    results: dict = {}
    for name in scenes:
        tiles: list = []
        try:
            if name == "program":
                results[name] = scene_program(core, engine, app, api, folder, tiles)
            elif name == "spectrum":
                results[name] = scene_spectrum(core, engine, app, api, out, tiles)
            elif name == "transition":
                results[name] = scene_transition(core, engine, app, api, photo_paths, tiles)
            else:
                results[name] = scene_background(core, engine, app, api, photo_paths, tiles)
        except Exception:
            results[name] = {"pass": False, "checks": {"ran": False}, "error": traceback.format_exc()}
        if tiles:
            _sheet(out / f"device_loss_{api}_{name}.png", tiles)
    checks = {f"{name}_{key}": ok for name, result in results.items() for key, ok in result.get("checks", {}).items()}
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "scenes": results}


def _counts_delta(after: dict, before: dict) -> dict:
    return {key: after.get(key, 0) - before.get(key, 0) for key in after if key != "raw_vulkan_pending"}


def judge_release(steps: dict, *, vulkan: bool) -> dict:
    """The release round's readings, judged (GPU-free: the tests change one reading per check). ``steps``: the
    previous driver's state after the in-frame detach (``detached``), the raw counts' deltas and pending after it
    (``deferred``), after the edges of a driver attached again (``edges``), after a host's close (``closed``), and the
    driver's state after an invalidation outside any frame (``invalidated``)."""
    detached = steps.get("detached") or {}
    last = detached.get("gpu_timer_last") or {}
    checks = {
        "released_inside_the_next_frame": detached.get("released") is True
        and str(detached.get("release_reason", "")).startswith("detached: released at the frame edge"),
        "finish_where_no_frame_follows": (steps.get("invalidated") or {}).get("no_frame_finishes") == 1,
    }
    if vulkan:
        # Audit 11 L4: only Vulkan's release could wait for its queue; OpenGL never does (round_release keeps its count
        # as the fact opengl_release_waits).
        checks["no_wait_inside_the_frame"] = last.get("release_waits") == 0
        deferred, edges, closed = (steps.get(k) or {} for k in ("deferred", "edges", "closed"))
        checks["pool_deferred_not_destroyed"] = (last.get("deferred_releases") == 1
                                                 and deferred.get("raw_vulkan_deferred") == 1
                                                 and deferred.get("pending") == 1)
        checks["pool_destroyed_at_a_later_edge"] = (edges.get("raw_vulkan_released_at_edges") == 1
                                                    and edges.get("pending") == 0
                                                    and edges.get("driver_raw_vulkan_released") == 1)
        checks["pool_left_goes_at_the_close"] = (closed.get("raw_vulkan_released_at_idle") == 1
                                                 and closed.get("pending") == 0)
    return checks


def round_release(core, app, api: str) -> dict:
    vulkan = api == "vulkan"
    facts: dict = {}
    steps: dict = {}
    host = core.hidden_host(*RELEASE_HOST)
    try:
        start = core.raw_vulkan_counts()
        host.set_probe()
        host.set_gpu_timer(True)
        host.frames(TIMED_FRAMES)
        host.detach(at_frame_edge=True)
        host.frames(1)                                   # the old driver's release, inside this frame
        steps["detached"] = host.state().get("previous_driver") or {}
        after_detach = core.raw_vulkan_counts()
        steps["deferred"] = dict(_counts_delta(after_detach, start), pending=after_detach.get("raw_vulkan_pending"))
        host.attach()                                    # a driver on the same window: its edges drain the queue
        host.frames(EDGE_FRAMES)
        after_edges = core.raw_vulkan_counts()
        steps["edges"] = dict(_counts_delta(after_edges, after_detach), pending=after_edges.get("raw_vulkan_pending"),
                              driver_raw_vulkan_released=(host.state().get("driver") or {}).get("raw_vulkan_released"))
        # A second pool, left with no later frame: it goes at the host's close (its device idle).
        host.set_probe()
        host.set_gpu_timer(True)
        host.frames(TIMED_FRAMES)
        host.detach(at_frame_edge=True)
        host.frames(1)
        before_close = core.raw_vulkan_counts()
        facts["pending_before_close"] = before_close.get("raw_vulkan_pending")
        facts["host_close"] = host.close()
        after_close = core.raw_vulkan_counts()
        steps["closed"] = dict(_counts_delta(after_close, before_close), pending=after_close.get("raw_vulkan_pending"))
        # No frame follows: the scene graph invalidated outside any frame, the driver still attached.
        host = core.hidden_host(*RELEASE_HOST)
        host.set_probe()
        host.frames(2)
        host.invalidate_scene_graph()
        steps["invalidated"] = host.state().get("driver") or {}
    finally:
        if not host.closed:
            facts["last_host_close"] = host.close()
        _flush(app)
    checks = judge_release(steps, vulkan=vulkan)
    if not vulkan:
        facts["opengl_release_waits"] = ((steps.get("detached") or {}).get("gpu_timer_last") or {}).get("release_waits")
    facts["steps"] = steps
    facts["raw_counts_at_end"] = core.raw_vulkan_counts()
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------------- D6 / N6.7: mesh-shader readiness (ABI 50)

#: The device facts' ``mesh_shader`` object (vulkan_context.cpp); ``limits`` only where the properties were read.
MESH_FACTS = ("extension_advertised", "artificially_absent", "extension_supported", "device_api_1_2",
              "mesh_shader_supported", "task_shader_supported", "multiview_mesh_shader_supported",
              "primitive_fragment_shading_rate_mesh_shader_supported", "mesh_shader_queries_supported",
              "extension_enabled", "mesh_shader_enabled", "task_shader_enabled", "draw_command_resolves", "available",
              "why_unavailable")
MESH_LIMITS_POSITIVE = ("max_mesh_output_vertices", "max_mesh_output_primitives", "max_mesh_work_group_invocations",
                        "max_mesh_work_group_total_count", "max_task_work_group_invocations", "max_task_payload_size")


def judge_mesh(mesh, *, absent: bool) -> dict:
    """A device's ``mesh_shader`` facts, judged (GPU-free: the tests change one fact per check). ``absent``: the
    negative control's device (``device_without_mesh_shader``), which reports the extension neither supported nor
    enabled, with the reason, and whose draw command does not resolve."""
    mesh = mesh if isinstance(mesh, dict) else {}
    checks = {"facts_reported": all(key in mesh for key in MESH_FACTS)}
    enabled = mesh.get("extension_enabled") is True
    why = str(mesh.get("why_unavailable") or "")
    checks["available_only_enabled_and_resolving"] = mesh.get("available") is (
        enabled and mesh.get("mesh_shader_enabled") is True and mesh.get("draw_command_resolves") is True)
    checks["reason_only_when_unavailable"] = bool(why) is (mesh.get("available") is not True)
    if absent:
        checks["artificially_absent"] = mesh.get("artificially_absent") is True
        checks["not_supported_not_enabled"] = (mesh.get("extension_supported") is False and not enabled
                                               and mesh.get("mesh_shader_supported") is False
                                               and mesh.get("mesh_shader_enabled") is False
                                               and mesh.get("task_shader_enabled") is False)
        checks["draw_command_does_not_resolve"] = mesh.get("draw_command_resolves") is False
        checks["unavailable_with_its_reason"] = mesh.get("available") is False and bool(why)
        checks["no_limits_read"] = "limits" not in mesh
        return checks
    supported = (mesh.get("extension_supported") is True and mesh.get("device_api_1_2") is True
                 and mesh.get("mesh_shader_supported") is True)
    checks["not_artificially_absent"] = mesh.get("artificially_absent") is False
    checks["supported_only_where_offered"] = mesh.get("extension_supported") is (
        mesh.get("extension_advertised") is True)
    checks["enabled_exactly_where_supported"] = enabled is supported and mesh.get("mesh_shader_enabled") is supported
    checks["task_shader_enabled_where_supported"] = mesh.get("task_shader_enabled") is (
        supported and mesh.get("task_shader_supported") is True)
    checks["draw_command_resolves_only_when_enabled"] = mesh.get("draw_command_resolves") is enabled
    limits = mesh.get("limits")
    if mesh.get("extension_supported") is True and mesh.get("device_api_1_2") is True:
        checks["limits_read"] = isinstance(limits, dict) and all(
            float(limits.get(key) or 0) > 0 for key in MESH_LIMITS_POSITIVE) and all(
            float(v) > 0 for v in (limits.get("max_mesh_work_group_size") or [0]))
    else:
        checks["no_limits_read"] = "limits" not in mesh
    return checks


def _module_facts(core, device) -> dict:
    raw = core.module.vulkan_device_facts(int(device)) if device else {}
    return json.loads(raw) if isinstance(raw, str) else dict(raw or {})


def _mesh_host(core, engine, app, analyse) -> tuple:
    """A hidden probe host on a new device, its probe drawn and analysed: (host, item, state, analysis)."""
    import host_check

    item, _component = host_check._content(engine)
    host = core.hidden_host(*host_check.HOST_SIZE)
    host.set_content(item)
    host.set_probe()
    host.frames(4)
    _readback, analysis = host_check._probe_hidden(host, analyse)
    return host, item, host.state(), analysis


def round_mesh(core, engine, app) -> dict:
    """D6 / N6.7: the mesh-shader readiness facts on a hidden host's device, reprobed after a real (injected) loss, and
    the extension treated as absent (the negative control: the device still starts and draws)."""
    import host_check
    from probe_analysis import analyse

    checks: dict = {}
    facts: dict = {}
    host, item = None, None
    try:
        host, item, state, analysis = _mesh_host(core, engine, app, analyse)
        device = state.get("device") or {}
        mesh = device.get("mesh_shader")
        module = _module_facts(core, device.get("vk_device"))
        facts["default"] = {"mesh_shader": mesh, "probe": analysis}
        checks["extension_advertised_on_this_machine"] = (mesh or {}).get("extension_advertised") is True
        for key, ok in judge_mesh(mesh, absent=False).items():
            checks[f"default_{key}"] = ok
        checks["default_host_facts_are_the_devices"] = mesh == module.get("mesh_shader") and bool(mesh)
        checks["default_probe_matches"] = bool(analysis.get("pass"))
        host.inject_device_loss()
        host.frames(1)                       # the submit that meets the loss
        host.frames(2)                       # the lost path, the rebuild on the replacement
        after = host.state()
        losses = after.get("device_losses") or []
        loss = losses[-1] if losses else {}
        again = (after.get("device") or {}).get("mesh_shader")
        _readback, analysis_after = host_check._probe_hidden(host, analyse)
        facts["after_loss"] = {"mesh_shader": again, "loss": loss, "probe": analysis_after}
        checks["loss_replaced_the_device"] = (loss.get("qrhi_lost") is True and loss.get("device_swapped") is True
                                              and loss.get("new_device") == (after.get("device") or {}).get("vk_device")
                                              and loss.get("old_device") == device.get("vk_device"))
        checks["reprobed_on_the_new_device"] = again == _module_facts(core, loss.get("new_device")).get("mesh_shader")
        checks["reprobed_the_same_answer"] = bool(again) and again == mesh
        checks["probe_after_the_loss_matches"] = bool(analysis_after.get("pass"))
        facts["default_close"] = host.close()
        host_check._drop_item(app, item)
        host, item = None, None

        if not core.module.stage_control("device_without_mesh_shader", True):
            raise RuntimeError("the module has no stage control device_without_mesh_shader")
        try:
            host, item, control_state, control_analysis = _mesh_host(core, engine, app, analyse)
        finally:
            core.module.stage_control("device_without_mesh_shader", False)
        control_device = control_state.get("device") or {}
        control = control_device.get("mesh_shader")
        facts["control"] = {"mesh_shader": control, "probe": control_analysis}
        for key, ok in judge_mesh(control, absent=True).items():
            checks[f"control_{key}"] = ok
        checks["control_still_advertised"] = (control or {}).get("extension_advertised") is (
            (mesh or {}).get("extension_advertised") is True)
        checks["control_device_starts_and_draws"] = (control_state.get("device_alive") is True
                                                     and bool(control_analysis.get("pass")))
        checks["control_changes_the_answer"] = (mesh or {}).get("available") is True and (
            control or {}).get("available") is False
        checks["control_host_facts_are_the_devices"] = control == _module_facts(
            core, control_device.get("vk_device")).get("mesh_shader") and bool(control)
    finally:
        if host is not None and not host.closed:
            facts["last_close"] = host.close()
        if item is not None:
            host_check._drop_item(app, item)
        _flush(app)
    # The control is a process-wide switch read at a device's creation: the next device is the default again.
    check_host = None
    try:
        check_host = core.hidden_host(16, 16)
        restored = (check_host.state().get("device") or {}).get("mesh_shader") or {}
        checks["control_switched_off_after"] = restored.get("artificially_absent") is False
    finally:
        if check_host is not None:
            check_host.close()
        _flush(app)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------------------- ABI 90: lists of extensions that fail

#: Answers that say the list grew, in a row: one is asked again, after three what was given is taken.
LIST_GROWTHS = (1, 3)


def refused_instance(core) -> dict:
    """Before the process instance: one asked for while the list of the instance's extensions fails."""
    core.extension_list_failures(failures=1)
    try:
        return core.vulkan_instance(validation=True)
    finally:
        core.extension_list_failures(failures=0)


def judge_lists(facts: dict) -> dict:
    """The lists round's facts, judged (GPU-free: the tests change one fact per check)."""
    instance = facts.get("instance_refused") or {}
    refused = facts.get("device_refused") or {}
    plain = facts.get("plain") or {}
    grown = [facts.get(f"grown_{count}") or {} for count in LIST_GROWTHS]
    return {
        "instance_refused_with_its_reason": instance.get("ok") is False
        and "extension list" in str((instance.get("instance") or {}).get("error")),
        "device_refused_with_its_reason": "extension list" in str(refused.get("error")),
        "refusal_left_nothing": refused.get("live_hosts") == 0 and refused.get("job_services") == 0,
        "next_device_draws": plain.get("probe") is True and bool(plain.get("extensions")),
        "grown_lists_were_asked_again": [run.get("forced") for run in grown] == list(LIST_GROWTHS),
        "grown_lists_make_the_same_device": all(run.get("extensions") == plain.get("extensions") for run in grown),
        "grown_lists_draw": all(run.get("probe") is True for run in grown),
    }


def round_lists(core, engine, app, instance_refused: dict) -> dict:
    """Failing and growing lists of extensions on hidden hosts' devices (``instance_refused``: the instance's own)."""
    import host_check
    from probe_analysis import analyse

    facts: dict = {"instance_refused": instance_refused}

    def device_facts() -> dict:
        host, item = None, None
        try:
            host, item, state, analysis = _mesh_host(core, engine, app, analyse)
            device = _module_facts(core, (state.get("device") or {}).get("vk_device"))
            return {"probe": bool(analysis.get("pass")), "extensions": device.get("enabled_device_extensions")}
        finally:
            if host is not None and not host.closed:
                host.close()
            if item is not None:
                host_check._drop_item(app, item)
            _flush(app)

    core.extension_list_failures(failures=1)
    try:
        core.hidden_host(16, 16).close()
        facts["device_refused"] = {"error": None}
    except RuntimeError as exc:
        facts["device_refused"] = {"error": str(exc)}
    finally:
        core.extension_list_failures(failures=0)
    facts["device_refused"].update(live_hosts=core.live_hosts(), job_services=core.job_counts().get("job_services"))
    facts["plain"] = device_facts()
    for count in LIST_GROWTHS:
        before = core.extension_list_failures(incomplete=count)["incomplete"]["forced"]
        try:
            facts[f"grown_{count}"] = device_facts()
        finally:
            after = core.extension_list_failures(incomplete=0)["incomplete"]["forced"]
        facts[f"grown_{count}"]["forced"] = after - before
    checks = judge_lists(facts)
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


# ------------------------------------------------------------- M1 and M2 on Qt's threaded render loop (ABI 50)

def judge_window_losses(losses: list, state: dict, before: dict, *, failures: int) -> dict:
    """A window's loss records (one per scene-graph invalidation Qt's loop made) and its state after the rebuild,
    judged against its state before the loss (GPU-free: the tests change one fact per check). ``failures``: the forced
    creation failures, each one invalidation that kept the lost device, before the one that replaced it."""
    losses = [dict(loss or {}) for loss in losses or []]
    last = losses[-1] if losses else {}
    first = losses[0] if losses else {}
    old = (before.get("device") or {}).get("vk_device")
    new = last.get("new_device")
    device = state.get("device") or {}
    fault = first.get("fault") or {}
    stop = job_stop_record(last.get("lost_device_teardown"))
    told = stop is not None and stop.get("told_device_lost") is True and stop.get("device_lost") is True
    if told and "pipeline_cache_save" in stop:
        told = str((stop["pipeline_cache_save"] or {}).get("save", "")).startswith("skipped")
    mesh_before = (before.get("device") or {}).get("mesh_shader")
    return {
        "one_invalidation_per_attempt": len(losses) == failures + 1,
        "each_reported_lost_by_qrhi": bool(losses) and all(
            loss.get("reason") == "lost" and loss.get("qrhi_lost") is True for loss in losses),
        "each_on_qts_render_thread": bool(losses) and all(
            loss.get("invalidated_on_gui_thread") is False for loss in losses),
        "each_met_on_the_lost_device": bool(old) and all(
            loss.get("old_device") == old and loss.get("qrhi_device_before") == old for loss in losses),
        "fault_reported_once": (fault.get("queried") is True or ("fault" in first and not device.get("device_fault")))
        and "device_already_lost" not in first
        and all("fault" not in loss and loss.get("device_already_lost") is True for loss in losses[1:]),
        "failures_kept_the_lost_device": all(
            loss.get("device_swapped") is False and "new_device" not in loss and "forced" in str(loss.get("error"))
            and len(loss.get("replacement_failures") or []) == 1 for loss in losses[:-1]),
        "replacement_made": last.get("device_swapped") is True and bool(new) and new != old and not last.get("error"),
        # Qt's scene graph initialised again after the swap (the record's sceneGraphInitialized slot ran and destroyed
        # the lost device there). Its reading of the QRhi's device (qrhi_device) is 0 on Qt's threaded loop at that
        # signal (ABI 50's run, 29 Nov: window->rhi() is not yet the window's there), so it is a fact, not this check;
        # that Qt's QRhi runs on the new device is held by one_device_live with the probe drawn after.
        "scene_graph_initialised_after_the_swap": "qrhi_device" in last and "rebuilt_on_new_device" in last,
        "lost_device_destroyed": teardown_ok(last.get("lost_device_teardown")),
        "job_service_told_the_device_was_lost": told,
        "no_lost_device_left": state.get("lost_device_alive") is False,
        "one_device_live": state.get("vulkan_live_devices") == 1 and state.get("device_alive") is True,
        "host_reports_the_new_device": device.get("vk_device") == new and state.get("device_lost_marked") is False,
        "mesh_facts_reprobed": bool(mesh_before) and device.get("mesh_shader") == mesh_before,
    }


SKIP_NO_SECONDARY_SCREEN = ("skipped: no secondary display is connected (Display 1 is present only when the operator "
                            "connects it); a window loss round never shows a window on the primary display")


def secondary_screen(app):
    """A screen that is not the primary one (never Display 0), or None."""
    primary = app.primaryScreen()
    others = [s for s in app.screens() if s is not primary and s.name() != (primary.name() if primary else "")]
    return others[0] if others else None


def round_window_loss(core, engine, app, out: Path, *, failures: int, tiles: list) -> dict:
    """M1 (``failures`` 0) or M2 on Qt's threaded loop: a real invisible window on a secondary screen loses its device
    at a submit of Qt's; the probe after the rebuild equals the probe before."""
    import numpy as np
    import shiboken6
    import host_check
    from probe_analysis import analyse

    checks: dict = {}
    facts: dict = {"failures": failures}
    screen = secondary_screen(app)
    if screen is None:
        # The lead's rule (29 Nov): no secondary display connected is a skipped round, recorded with its reason, never
        # a failure; the window is never shown on the primary display instead.
        return {"pass": True, "skipped": SKIP_NO_SECONDARY_SCREEN, "checks": {}, "facts": facts}
    facts["screen"] = {"name": screen.name(), "geometry": list(screen.geometry().getRect())}
    item, _component = host_check._content(engine)
    window = host_check._off_screen_window()
    window.setScreen(screen)
    window.setPosition(screen.geometry().topLeft())
    item.setParentItem(window.contentItem())
    host = core.attach_host(window)             # before the first show: the module's device (D6)
    try:
        host.set_probe()
        host_check._show(window)
        checks["frames_arrive"] = host_check._wait_until(
            app, lambda: window.isExposed() and host_check._driver(host.state()).get("edges", 0)
            >= host_check.WINDOW_FRAMES)
        checks["shown_on_the_secondary_screen"] = window.screen() is screen
        readback, analysis = host_check._window_probe(app, host, analyse)
        before = host.state()
        facts["before"] = {"probe": analysis, "device": before.get("device")}
        checks["probe_before_matches"] = bool(analysis.get("pass"))
        if failures:
            core.device_create_failures(failures)
        host.inject_device_loss(sticky=bool(failures))

        def rebuilt() -> bool:
            window.update()                      # the harness asks for frames; Qt's loop meets the loss in one
            state = host.state()
            losses = state.get("device_losses") or []
            return bool(losses) and losses[-1].get("device_swapped") is True and state.get("lost_device_alive") is False

        checks["rebuilt_within_the_wait"] = host_check._wait_until(app, rebuilt, WINDOW_WAIT_S)
        remaining = int(core.device_create_failures().get("remaining", -1))
        checks["every_forced_failure_taken"] = remaining == 0
        readback_after, analysis_after = host_check._window_probe(app, host, analyse)
        state = host.state()
        losses = state.get("device_losses") or []
        facts["after"] = {"probe": analysis_after, "state": state}
        for key, ok in judge_window_losses(losses, state, before, failures=failures).items():
            checks[key] = ok
        checks["probe_after_matches"] = bool(analysis_after.get("pass"))
        same = (readback is not None and readback_after is not None and readback.width == readback_after.width
                and readback.height == readback_after.height and readback.rgba == readback_after.rgba)
        checks["probe_after_equals_the_one_before"] = same
        driver = host_check._driver(state)
        checks["driver_records_on_the_new_qrhi"] = driver.get("released") is False and not driver.get("error")
        for shot in (readback, readback_after):
            if shot is not None:
                rgba = np.frombuffer(shot.rgba, dtype=np.uint8)[: shot.width * shot.height * 4]
                tiles.append(_tile(rgba.reshape(shot.height, shot.width, 4)))
        label = "retry" if failures else "lost"
        facts["probe_png_before"] = host_check._save_png(readback, out / f"device_loss_window_{label}_before.png")
        facts["probe_png_after"] = host_check._save_png(readback_after, out / f"device_loss_window_{label}_after.png")
    finally:
        core.device_create_failures(0)
        if window is not None and shiboken6.isValid(window):
            shiboken6.delete(window)
        _flush(app)
        closed = host.state()
        facts["destroyed"] = {k: closed.get(k) for k in ("window_destroyed", "device_alive", "lost_device_alive",
                                                         "device_teardown", "vulkan_live_devices")}
        facts["close"] = host.close()
        host_check._drop_item(app, item)
    checks["device_destroyed_with_the_window"] = (closed.get("device_alive") is False
                                                  and closed.get("lost_device_alive") is False
                                                  and teardown_ok(closed.get("device_teardown")))
    return {"pass": bool(checks) and all(checks.values()), "checks": checks, "facts": facts}


def _flush(app) -> None:
    import host_check

    host_check._flush_deletes(app)


# --------------------------------------------------------------------------------------------------- the child

def child(args) -> dict:
    import host_check
    import vk_validation

    root = host_check._root(args.repo)
    out = Path(args.out_dir)
    photo_paths = tuple(Path(p) for p in args.photos)
    rounds = [r for r in args.rounds if r not in VULKAN_ONLY or args.api == "vulkan"]
    record: dict = {"api": args.api, "rounds": rounds, "module_loaded": False, "instance_created": False,
                    "photos": [p.name for p in photo_paths]}
    if args.api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="device-loss-check")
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
    instance_refused = refused_instance(core) if vulkan and "lists" in rounds else {}
    if vulkan:
        instance = core.vulkan_instance(validation=True)
        record["instance"] = instance
        if not instance.get("ok"):
            record["error"] = f"the Vulkan instance failed: {instance.get('instance', {}).get('error')}"
            return record
        record["instance_created"] = True
    engine = QQmlEngine()
    tiles: list = []
    with tempfile.TemporaryDirectory(prefix="srpss_n36_") as scratch:
        folder = Path(scratch)
        if vulkan:
            # The job QRhi's pipeline cache file (N3.6) in the run's own directory, never the user's cache.
            record["pipeline_cache_directory"] = core.pipeline_cache_directory(folder / "pipeline_cache")
        try:
            for name in rounds:
                if vulkan:
                    core.set_vulkan_phase(f"n36 {name}")
                try:
                    if name == "release":
                        record[name] = round_release(core, app, args.api)
                    elif name == "scenes":
                        record[name] = round_scenes(core, engine, app, args.api, out, folder, photo_paths,
                                                    args.scenes)
                    elif name == "mesh":
                        record[name] = round_mesh(core, engine, app)
                    elif name == "lists":
                        record[name] = round_lists(core, engine, app, instance_refused)
                    elif name in ("window_lost", "window_retry"):
                        window_tiles: list = []
                        record[name] = round_window_loss(core, engine, app, out, tiles=window_tiles,
                                                         failures=RETRY_FAILURES if name == "window_retry" else 0)
                        if window_tiles:
                            _sheet(out / f"device_loss_{args.api}_{name}.png", window_tiles)
                    else:
                        record[name] = round_losses(core, engine, app, args.api, folder, photo_paths,
                                                    swap=name != "control", tiles=tiles,
                                                    mode=name if name in ("lost", "retry") else "forced")
                except Exception:
                    record[name] = {"pass": False, "error": traceback.format_exc()}
        finally:
            _flush(app)
            record["live_hosts_at_end"] = core.live_hosts()
            record["composites_at_end"] = core.composite_live()
            record["jobs_at_end"] = core.job_counts()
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
    if tiles:
        _sheet(out / f"device_loss_{args.api}.png", tiles)
    return record


def api_verdict(api: str, record: dict, require_validation: bool) -> tuple[bool, list[str]]:
    import host_check

    ok, failed = host_check.api_verdict(api, record, require_validation)
    if record.get("module_loaded") and (api != "vulkan" or record.get("instance_created")):
        if not _fsc()._nothing_left(record.get("composites_at_end") or {}):
            failed.append(f"{api}: composites or textures left at the end ({record.get('composites_at_end')})")
        jobs = record.get("jobs_at_end") or {}
        left = {k: v for k, v in jobs.items() if k in ("job_services", "job_threads", "jobs_queued", "jobs_running",
                                                        "job_images", "job_releases_pending", "job_images_retiring")
                and v}
        if left:
            failed.append(f"{api}: job work left at the end ({left})")
    return not failed, failed


def main(argv: list[str] | None = None) -> int:
    import host_check
    import vk_validation

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--repo", default=".", help="the repository root (default: the current directory)")
    parser.add_argument("--apis", nargs="+", default=list(APIS), choices=APIS)
    parser.add_argument("--rounds", nargs="+", default=list(ROUNDS), choices=ROUNDS)
    parser.add_argument("--scenes", nargs="+", default=list(SCENES), choices=SCENES,
                        help="the scenes round's scenes (checkpoint audit 11 M3)")
    parser.add_argument("--photos", nargs=2, default=[str(p) for p in _fsc().PHOTOS],
                        help="two real photos (default: fullscreen_pass_check's PERSONALSET pair)")
    parser.add_argument("--label", default="n36_device_loss")
    parser.add_argument("--layer-path", type=Path, default=None,
                        help="the folder holding VkLayer_khronos_validation.json (VK_ADD_LAYER_PATH for this run only)")
    parser.add_argument("--require-validation", action="store_true",
                        help="a Vulkan run whose validation layer did not load is a FAIL, never a pass")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--api", choices=APIS, help=argparse.SUPPRESS)
    parser.add_argument("--out-dir", help=argparse.SUPPRESS)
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

    missing = [p for p in args.photos if not Path(p).is_file()]
    if missing:
        print(f"N36 LOSS VERDICT FAIL: the photos are missing ({', '.join(missing)})")
        return 1
    vk_validation.use_layer_path(args.layer_path, _ALLOWED_ENV)
    root = host_check._root(args.repo)
    from tools import artifact_paths

    out = artifact_paths.evidence_dir("native_core", "n3_6", args.label)
    out.mkdir(parents=True, exist_ok=True)
    environment = vk_validation.environment_record(_ALLOWED_ENV)
    results: dict = {}
    for api in [a for a in APIS if a in args.apis]:
        child_json = out / f"child_{api}.json"
        child_json.unlink(missing_ok=True)
        command = [sys.executable, str(Path(__file__).resolve()), "--child", "--api", api, "--repo", str(root),
                   "--module-dir", args.module_dir, "--out-dir", str(out), "--child-json", str(child_json),
                   "--rounds", *args.rounds, "--scenes", *args.scenes, "--photos", *args.photos]
        started = time.monotonic()
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, cwd=str(root))
            exit_code, stderr = proc.returncode, proc.stderr
        except subprocess.TimeoutExpired as exc:
            exit_code, stderr = "timeout", str(exc.stderr or "")
        record = json.loads(child_json.read_text(encoding="utf-8")) if child_json.exists() else {
            "api": api, "rounds": list(args.rounds), "error": f"the child process ended without a record ({exit_code})"}
        child_json.unlink(missing_ok=True)
        record["exit_code"] = exit_code
        record["seconds"] = round(time.monotonic() - started, 1)
        if exit_code != 0 or record.get("error"):
            record["stderr_tail"] = (stderr or "")[-4000:]
        results[api] = record

    import shutil

    shutil.rmtree(out / "work", ignore_errors=True)   # the captured Spectrum frame the children shared
    verdicts = {api: api_verdict(api, record, args.require_validation) for api, record in results.items()}
    failed = [reason for _ok, reasons in verdicts.values() for reason in reasons]
    if not environment["clean"]:
        failed.append(f"environment: {', '.join(environment['contaminating_set'])} set")
    summary = {"apis": args.apis, "rounds": args.rounds, "photos": args.photos, "environment": environment,
               "require_validation": args.require_validation,
               "verdicts": {api: {"pass": ok, "failed": reasons} for api, (ok, reasons) in verdicts.items()},
               "results": results, "pass": not failed}
    skipped = {f"{api} {name}": record[name]["skipped"] for api, record in results.items()
               for name in record.get("rounds") or [] if isinstance(record.get(name), dict)
               and record[name].get("skipped")}
    summary["skipped"] = skipped
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    for api, (ok, reasons) in verdicts.items():
        print(f"{api}: {'PASS' if ok else 'FAIL'}" + ("" if ok else " (" + "; ".join(reasons)[:2000] + ")"))
    for name, reason in skipped.items():
        print(f"{name}: {reason}")
    print(f"evidence: {out / 'summary.json'}")
    print("N36 LOSS VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(failed)[:4000]))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
