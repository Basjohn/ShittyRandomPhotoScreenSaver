"""Canonical native import/origin and unshown host-entry proof.

The separate native build probe delegates here. Products expose the same proof
through ``--native-core-probe REPORT.json`` before Settings or ordinary startup.
The canonical loader validates ABI, Qt and platform runtime origins. This probe
also records module bytes and build-local origins; no window is shown or GPU
device opened. Exit zero only when every check passes. Source checks may name an
explicit module directory; compiled probes require their packaged module.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path

QT_DLLS = ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Qml.dll", "Qt6Quick.dll")


def _loading_diagnostics(module_dir: Path | None = None) -> dict:
    """Discovery observations only: never execute a candidate or try an alternate import."""
    from rendering.native import loader

    packaged = Path(loader.__file__).resolve().parent
    result = {"packaged_directory": str(packaged), "requested_module_directory": str(module_dir) if module_dir else None,
              "runtime_extension_suffixes": list(importlib.machinery.EXTENSION_SUFFIXES),
              "accepted_linux_module_filenames": sorted(loader.linux_module_filenames())}
    try:
        result["packaged_candidate_files"] = sorted(path.name for path in packaged.glob(f"{loader.MODULE_NAME}*")
                                                     if path.is_file())
    except OSError as exc:
        result["packaged_candidate_error"] = f"{type(exc).__name__}: {exc}"
    try:
        spec = importlib.util.find_spec(loader.PACKAGE_MODULE)
        result["default_spec_origin"] = getattr(spec, "origin", None)
    except Exception as exc:
        result["default_spec_error"] = f"{type(exc).__name__}: {exc}"
    return result


def probe(module_dir: Path | None = None, *, platform: str | None = None) -> dict:
    import PySide6.QtQuick  # noqa: F401  Qt's DLLs load before the module binds to them

    from rendering.native import NativeCoreUnavailable, load

    frozen = "__compiled__" in globals()
    report: dict = {"frozen": frozen, "executable": sys.executable, "python": sys.version, "checks": {}}
    checks = report["checks"]
    try:
        core = load(module_dir)
    except NativeCoreUnavailable as exc:
        checks["load"] = f"FAILED: {exc.reason}"
        report["module_discovery"] = _loading_diagnostics(module_dir)
        report["ok"] = False
        return report
    checks["load"] = "ok"
    info = dict(core.info)
    report["runtime_info"] = info
    report["module_path"] = str(core.path.resolve())
    report["module_sha256"] = hashlib.sha256(core.path.read_bytes()).hexdigest()
    # A onefile launcher lives outside its extracted runtime. The compiled
    # package's __file__ anchors the actual payload on both onefile and onedir.
    home = Path(__file__).resolve().parents[2] if frozen else Path(sys.executable).resolve().parent
    report["runtime_root"] = str(home)
    if frozen:                                         # everything from the frozen build's own folder
        checks["module inside the build"] = home in core.path.resolve().parents
        loaded = info.get("loaded_modules") or {}
        qt_files = tuple(f"libQt6{name}.so.6" for name in ("Core", "Gui", "Qml", "Quick")) if sys.platform == "linux" else QT_DLLS
        for dll in qt_files:
            path = loaded.get(dll)
            checks[f"{dll} inside the build"] = bool(path) and home in Path(path).resolve().parents
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow

    qt_args = [sys.argv[0], "-platform", platform] if platform else [sys.argv[0]]
    app = QGuiApplication.instance() or QGuiApplication(qt_args)
    window = QQuickWindow()                            # never shown
    try:
        host = core.attach_host(window)                # the frame driver connects; no frame is ever rendered
        host.close()
        checks["host entry"] = "ok"
    except (TypeError, ValueError, RuntimeError) as exc:
        checks["host entry"] = f"FAILED: {exc}"
    finally:
        window.deleteLater()
        del app
    report["ok"] = all(value is True or value == "ok" for value in checks.values())
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--module-dir", type=Path, help="source proof only; frozen probes use the packaged module")
    parser.add_argument("--platform", help="explicit Qt platform for the unshown diagnostic host")
    args = parser.parse_args(argv)
    if args.module_dir is not None and "__compiled__" in globals():
        parser.error("frozen native probes must use the packaged module")
    try:
        report = probe(args.module_dir, platform=args.platform)
    except Exception as exc:                           # the probe itself broke: say so in the report
        report = {"frozen": "__compiled__" in globals(), "ok": False,
                  "checks": {"probe": f"FAILED: {type(exc).__name__}: {exc}"}}
        try:
            report["module_discovery"] = _loading_diagnostics(args.module_dir)
        except Exception as diagnostic_error:
            report["module_discovery_error"] = f"{type(diagnostic_error).__name__}: {diagnostic_error}"
    text = json.dumps(report, indent=2)
    print(text)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text + "\n", encoding="utf-8")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
