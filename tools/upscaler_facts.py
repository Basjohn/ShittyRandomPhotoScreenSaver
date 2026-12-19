"""Whether NVIDIA DLSS and AMD FSR are built into the native core and available on this machine's GPU (stage 1 of
Docs/Guides/Upscalers_DLSS_FSR.md): the core's own Vulkan instance and a 4x4 hidden host opened
(hidden, never shown; the native stream player's --probe-runtime route), and the core's ``upscaler_facts`` asked about that host's VkDevice, the runtimes looked for in
the module's own folder.

    python tools/upscaler_facts.py [--module-dir release/native_module] [--out <evidence folder>]
        [--benchmark [--size 3840x2160] [--frames 96]]

--benchmark adds stage 2: each built-in upscaler at each quality mode upscaling synthetic inputs to --size, the
evaluate GPU-timed (``upscaler_benchmark``) on the idle hidden host's device.

Prints the facts as JSON (and writes ``upscaler_facts.json`` under ``--out``). Exit status 0 when the query ran, whatever
it found; 1 when the backend or the host could not start.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def facts(module_dir: Path, benchmark: tuple | None = None) -> dict:
    import contextlib

    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

    from rendering.native.loader import load

    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    core = load(module_dir)
    # The native stream player's route (its --probe-runtime): the core's own Vulkan instance, then a 4x4 hidden host,
    # retired host first, instance last, on every exit.
    with contextlib.ExitStack() as cleanup:
        instance = core.vulkan_instance(validation=False)
        if not instance.get("ok"):
            return {"error": f"the Vulkan instance failed: {instance}"}
        cleanup.callback(core.destroy_vulkan_instance)
        host = core.hidden_host(4, 4)
        cleanup.callback(lambda _app=app: (host.close(), _app.processEvents()))
        state = host.state()
        handle = (state.get("device") or {}).get("vk_device")
        if str(state.get("backend", "")).lower() != "vulkan" or not handle:
            return {"error": "the hidden host reports no Vulkan device", "backend": state.get("backend")}
        raw = core.module.upscaler_facts(int(handle), str(module_dir.resolve()))
        result = json.loads(raw) if isinstance(raw, str) else dict(raw)
        device = core.module.vulkan_device_facts(int(handle))
        device = json.loads(device) if isinstance(device, str) else dict(device)
        result["device"] = {key: device.get(key) for key in ("device_name", "driver_version", "api_version",
                                                             "enabled_device_extensions")}
        result["abi"] = core.info.get("abi")
        if benchmark is not None:
            width, height, frames = benchmark
            raw = core.module.upscaler_benchmark(int(handle), width, height, frames)
            result["benchmark"] = json.loads(raw) if isinstance(raw, str) else dict(raw)
        return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--module-dir", type=Path, default=ROOT / "release" / "native_module")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--benchmark", action="store_true", help="GPU-time each upscaler's evaluate (stage 2)")
    parser.add_argument("--size", default="3840x2160", help="the output size WxH (default 4K)")
    parser.add_argument("--frames", type=int, default=96)
    args = parser.parse_args(argv)
    benchmark = None
    if args.benchmark:
        width, height = (int(v) for v in args.size.lower().split("x"))
        benchmark = (width, height, args.frames)
    result = facts(args.module_dir, benchmark)
    text = json.dumps(result, indent=1, default=str)
    print(text)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "upscaler_facts.json").write_text(text + "\n", encoding="utf-8")
    return 1 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main())
