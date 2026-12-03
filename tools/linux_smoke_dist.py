"""Smoke-test an installed frozen Linux screensaver or Dashboard build without enabling release logging.

Runs the actual installed binary on isolated Xvfb, checks its native module and
Qt origins against the carried manifest, and requires native draw/swap cycles
across a completed transition in a clean frame trace. Framebuffer detail, /s
clean exit and /c liveness remain separate checks. Vulkan is default; explicitly
selected OpenGL additionally requires a GL 4.6 Core capability probe.

No logging configuration is written beside the frozen executable. Production
logging remains disabled, as authored.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))

import linux_headless as lh  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import artifact_paths, evidence_media  # noqa: E402
from tools.linux_build import PROFILES  # noqa: E402
from tools.linux_product_proof import run_probe  # noqa: E402

# Dedicated Xvfb with one virtual display. Enough time for first-use Qt/QML
# initialization, without relying on the production logger's startup messages.
SHOT_SECONDS = (6, 11, 16)


def _native_draw_proof(trace: Path) -> dict:
    """Require a clean trace, real native draw/swap cycles and a completed transition."""
    from tools.frame_trace_report import HEADER, RECORD, _read_trace_capture
    from core.performance.frame_trace import FrameTraceEvent as E

    raw, _segments, health = _read_trace_capture(trace)
    if health["status"] != "clean":
        raise ValueError(f"native draw trace is not complete: {health}")
    records = list(RECORD.iter_unpack(raw[HEADER.size:]))
    draws = {(screen, cycle, generation): stamp for stamp, event, screen, cycle, _logical, generation in records
             if event == E.NATIVE_VISUALIZER_DRAW}
    swaps = {(screen, cycle, generation): stamp for stamp, event, screen, cycle, _logical, generation in records
             if event == E.NATIVE_VISUALIZER_SWAP}
    presented = [draws[key] for key in draws.keys() & swaps]
    runs = {}
    for stamp, event, screen, _revision, _logical, run in records:
        if event in (E.NATIVE_TRANSITION_TICK, E.NATIVE_TRANSITION_END,
                     E.NATIVE_TRANSITION_DRAW, E.NATIVE_TRANSITION_OUTCOME):
            runs.setdefault((screen, run), []).append((stamp, event, _revision))
    completed = [key for key, events in runs.items()
                 if sum(event == E.NATIVE_TRANSITION_TICK for _, event, _ in events) >= 2
                 and len({draws for _, event, draws in events if event == E.NATIVE_TRANSITION_DRAW}) >= 2
                 and any(event == E.NATIVE_TRANSITION_END for _, event, _ in events)
                 and events[-1][1:] == (E.NATIVE_TRANSITION_OUTCOME, 1)
                 and any(screen == key[0] and events[0][0] <= stamp <= swaps[(screen, cycle, generation)] <= events[-1][0]
                         for (screen, cycle, generation), stamp in draws.items()
                         if (screen, cycle, generation) in swaps)]
    if len(presented) < 2 or not completed:
        raise ValueError("trace lacks repeated native draw/swap cycles across a completed transition")
    return {"capture_health": health, "native_presented_cycles": len(presented),
            "completed_transition_runs": [list(key) for key in completed]}


def _has_rendered_scene(blank: Path, shot: Path) -> tuple[bool, str]:
    """Reject black/flat frames and small incidental X11 cursor/OSD changes.

    The fixture seeds actual, detailed artwork. Its rendered screen should
    differ substantially from a blank Xvfb framebuffer and exhibit detail.
    Normalize resolution so the thresholds are independent of runner DPI.
    """
    with Image.open(blank) as before, Image.open(shot) as after:
        size = (192, 108)
        background = before.convert("RGB").resize(size, Image.Resampling.BILINEAR)
        rendered = after.convert("RGB").resize(size, Image.Resampling.BILINEAR)
    difference = ImageChops.difference(background, rendered).convert("L")
    changed = sum(difference.histogram()[16:]) / (size[0] * size[1])
    detail = ImageStat.Stat(rendered.convert("L")).stddev[0]
    return (changed >= 0.05 and detail >= 10.0,
            f"changed={changed:.1%} detail_stddev={detail:.1f}")


def _xvfb_gl46_available(env: dict[str, str]) -> tuple[bool, str]:
    """Check the test X server's GL capability, not production log messages.

    This probes the same isolated DISPLAY/Mesa environment as the frozen app;
    visible pixels from the app are checked separately. A glxinfo capability
    probe alone does not claim the app initialized the correct GL context.
    """
    import re

    try:
        probe = subprocess.run(["glxinfo", "-B"], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"glxinfo unavailable: {exc}"
    output = probe.stdout.decode(errors="replace")
    match = re.search(r"OpenGL core profile version string:\s*(\d+)\.(\d+)", output)
    version = tuple(map(int, match.groups())) if match else None
    return (probe.returncode == 0 and version is not None and version >= (4, 6),
            f"glxinfo exit={probe.returncode}, core={version}; {output[-800:]}")


def _fail(message: str, log: Path | None = None, *, stdout: bytes = b"") -> int:
    print(f"[SMOKE] FAIL: {message}", flush=True)
    if log is not None:
        if log.is_file():
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            print(f"[SMOKE] Main log: {log} ({len(lines)} lines)")
            print("\n".join(lines[-60:]))
        else:
            print(f"[SMOKE] Main log missing: {log}")
        available = sorted(path.name for path in log.parent.glob("*.log"))
        print(f"[SMOKE] Available log files: {available}")
    if stdout:
        print("[SMOKE] Child stdout/stderr tail:")
        print(stdout.decode(errors="replace")[-4000:])
    return 1


def main(argv: list[str]) -> int:
    lh.require_linux()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", type=Path)
    parser.add_argument("--profile", choices=tuple(PROFILES))
    parser.add_argument("--launcher", type=Path, help="installed package launcher; product is its payload directory")
    parser.add_argument("--backend", choices=("vulkan", "opengl"), default="vulkan")
    parser.add_argument("--display", default=":95")
    args = parser.parse_args(argv)
    if args.launcher is not None and args.profile is None:
        parser.error("--launcher requires --profile")
    product = args.product.resolve()
    profile_name = args.profile or ("dashboard" if "-linux-dashboard-" in product.name else "screensaver")
    _, binary, install_id = PROFILES[profile_name]
    app_profile = profile_name.title()
    if not (product / binary).is_file() or not (product / "install.sh").is_file():
        return _fail(f"{product} lacks expected {binary} or install.sh")

    # Logs are published as evidence; home, profile and images stay in the scratch run (deleted on success).
    from types import SimpleNamespace

    out = evidence_media.redirect_output(
        SimpleNamespace(out=artifact_paths.evidence_dir("display", "linux_smoke_dist", artifact_paths.run_label("run"))),
        "out", "linux_smoke_dist")
    work = out.parent / "work"
    work.mkdir(parents=True)
    home, profile, logs = work / "home", work / "profile", out / "logs"
    home.mkdir()
    display = args.display
    env = lh.child_env(display, profile, logs)
    env["HOME"] = str(home)
    if args.launcher is None:
        subprocess.run([str(product / "install.sh")], env=env, check=True)
        installed = home / ".local" / "opt" / install_id / binary
        launch = installed
    else:
        installed = product / binary
        launch = args.launcher.resolve(strict=True)
        if not launch.is_file():
            return _fail(f"package launcher is not a file: {launch}")
    data = profile / "data" / "SRPSS"

    xvfb = lh.start_xvfb(display)
    child = None
    log = logs / "screensaver.log"  # Optional. Do not enable frozen logging.
    frozen_output = out / "frozen_stdout.txt"
    try:
        lh.copy_repo_images(work / "images")
        identity = run_probe(installed, out / "native_probe.json", env=env, launch_path=launch)
        for required in (installed, data / "themes", data / "presets" / "visualizer_modes", data / "sounds"):
            if not required.exists():
                return _fail(f"deployment did not produce {required}")
        lh.seed_profile(env, work / "images", 4, application=app_profile, native_smoke=True)
        gl_fact = "not requested (Vulkan)"
        if args.backend == "opengl":
            gl_ok, gl_fact = _xvfb_gl46_available(env)
            if not gl_ok:
                return _fail(f"Xvfb lacks required GL 4.6 Core support: {gl_fact}", log)

        # Xvfb is a dedicated, otherwise empty display. Capture it before
        # starting the frozen application, so a drawn scene is unmistakable.
        blank = work / "blank_xvfb.png"
        lh.grab_screen(display, blank)
        shots = out / "shots"
        shots.mkdir(parents=True, exist_ok=True)
        diagnostics = []
        rendered_scene = False
        with frozen_output.open("wb") as stdout_file:
            child = subprocess.Popen(
                [str(launch), "/s", "--exit-after", "20", lh.log_dir_arg(logs),
                 "--frame-trace", f"--graphics-backend={args.backend}", "-platform", "xcb"],
                env=env, stdout=stdout_file, stderr=subprocess.STDOUT,
            )
            started = time.monotonic()
            for second in SHOT_SECONDS:
                time.sleep(max(0.0, started + second - time.monotonic()))
                if child.poll() is not None:
                    diagnostics.append(f"process exited before {second}s screenshot")
                    break
                shot = shots / f"scene_{second:02d}s.png"
                lh.grab_screen(display, shot)
                visible, result = _has_rendered_scene(blank, shot)
                diagnostics.append(f"{second}s: {result}")
                rendered_scene |= visible
            try:
                exit_code = child.wait(timeout=50)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                return _fail("/s failed to honour --exit-after", log,
                             stdout=frozen_output.read_bytes())
        stdout = frozen_output.read_bytes()
        if exit_code != 0:
            return _fail(f"/s exited {exit_code}; " + "; ".join(diagnostics), log, stdout=stdout)
        if not rendered_scene:
            return _fail("/s never produced a detailed Xvfb framebuffer; " + "; ".join(diagnostics),
                         log, stdout=stdout)
        try:
            drawn = _native_draw_proof(logs / "screensaver_frame_trace.bin")
        except (OSError, ValueError, SystemExit) as exc:
            return _fail(f"native drawing acceptance failed: {exc}", log, stdout=stdout)
        (out / "native_acceptance.json").write_text(json.dumps(
            {"profile": profile_name, "requested_backend": args.backend, "identity": identity, **drawn}, indent=2), encoding="utf-8")
        print(f"[SMOKE] /s rendered: {'; '.join(diagnostics)}; Xvfb GL: {gl_fact.splitlines()[0]}")

        settings = subprocess.Popen([str(launch), "/c", lh.log_dir_arg(logs), "-platform", "xcb"],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        try:
            time.sleep(12)
            alive = settings.poll() is None
        finally:
            if settings.poll() is None:
                settings.terminate()
            try:
                settings.wait(15)
            except subprocess.TimeoutExpired:
                settings.kill()
                settings.wait()
        if not alive:
            return _fail(f"/c exited early with {settings.returncode}", log)
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.wait()
        xvfb.terminate()
        xvfb.wait(timeout=5)
    print(f"[SMOKE] OK: installed {binary} passed native identity, draw/swap + transition, /s pixels and /c ({args.backend})")
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main(sys.argv[1:])))
