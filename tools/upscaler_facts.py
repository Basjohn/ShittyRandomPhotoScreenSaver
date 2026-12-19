"""Whether NVIDIA DLSS and AMD FSR are built into the native core and available on this machine's GPU (stage 1 of
Docs/Guides/Upscalers_DLSS_FSR.md): the Vulkan backend started through its owner, the core's hidden host opened
(hidden, never shown), and the core's ``upscaler_facts`` asked about that host's VkDevice, the runtimes looked for in
the module's own folder.

    python tools/upscaler_facts.py [--module-dir release/native_module] [--out <evidence folder>]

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


def facts(module_dir: Path) -> dict:
    from PySide6.QtWidgets import QApplication

    from rendering.native.loader import load
    from rendering.quick import bootstrap

    app = QApplication.instance() or QApplication([])
    core = load(module_dir)
    backend = bootstrap.start_quick_backend(load_core=lambda: core)
    if backend.api != "vulkan" or bootstrap.native_core() is not core:
        return {"error": f"the Vulkan backend did not start (api {backend.api!r})"}
    try:
        host = bootstrap.native_hidden_host(64, 64)
        state = host.state()
        handle = (state.get("device") or {}).get("vk_device")
        if not handle:
            return {"error": "the hidden host reports no Vulkan device", "state_keys": sorted(state)}
        raw = core.module.upscaler_facts(int(handle), str(module_dir.resolve()))
        result = json.loads(raw) if isinstance(raw, str) else dict(raw)
        device = core.module.vulkan_device_facts(int(handle))
        device = json.loads(device) if isinstance(device, str) else dict(device)
        result["device"] = {key: device.get(key) for key in ("device_name", "driver_version", "api_version",
                                                             "enabled_device_extensions")}
        result["abi"] = core.info.get("abi")
        return result
    finally:
        bootstrap.close_native_hidden_host()
        app.processEvents()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--module-dir", type=Path, default=ROOT / "release" / "native_module")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    result = facts(args.module_dir)
    text = json.dumps(result, indent=1, default=str)
    print(text)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "upscaler_facts.json").write_text(text + "\n", encoding="utf-8")
    return 1 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main())
