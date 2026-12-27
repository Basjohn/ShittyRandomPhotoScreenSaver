"""Acceptance of the packaged Linux native probes against their carried build identities: the native core's, and that of the
module that plays the app's own sounds.

The build and installed-product smoke use this same gate. The original manifests remain unchanged; product/native source
compatibility is admitted by github_remote_build before freezing, not reconstructed from runtime claims.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path


#: Where the audio workflow's build is placed and how its manifest names it; and where a product has it.
APP_SOUND_PREFIX, APP_SOUND_FOLDER = "release/linux/app_sound/", "core/audio"


def validate_sound_probe(binary: Path, report: dict, product_commit: str) -> dict:
    """The product carries this commit's module for its own sounds, unchanged, loads that one, and it plays both sounds
    (into memory: ``core/audio/probe.py``)."""
    binary = binary.resolve()
    module = binary.parent / APP_SOUND_FOLDER / "_srpss_app_sound.abi3.so"
    manifest = json.loads((module.parent / "remote_build_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("target") != "audio_module_linux" or manifest.get("commit") != product_commit:
        raise ValueError("the packaged module for the app's sounds is of another commit than the product")
    listed = manifest.get("files", {}).get(APP_SOUND_PREFIX + module.name, {}).get("sha256")
    if hashlib.sha256(module.read_bytes()).hexdigest() != listed:
        raise ValueError("the packaged module for the app's sounds has other bytes than its manifest")
    if report.get("ok") is not True or report.get("frozen") is not True:
        raise ValueError(f"the packaged sounds did not play as a compiled executable: {report.get('checks')}")
    if (Path(report.get("executable", "")).resolve() != binary
            or Path(report.get("module_path", "")).resolve() != module.resolve() or report.get("module_sha256") != listed):
        raise ValueError("the probe of the app's sounds came from another executable or module")
    runtime = report.get("runtime_info") or {}
    if runtime.get("abi") != manifest.get("native_abi") or runtime.get("module") != "_srpss_app_sound":
        raise ValueError("the packaged module for the app's sounds differs from the admitted one")
    return {"app_sound_sha256": listed, "app_sound_abi": runtime["abi"]}


def validate_probe(binary: Path, report: dict) -> dict:
    binary = binary.resolve()
    native = binary.parent / "rendering/native"
    manifest = json.loads((native / "remote_build_manifest.json").read_text(encoding="utf-8"))
    identity = json.loads((native / "product_native_identity.json").read_text(encoding="utf-8"))
    if (not all(isinstance(identity.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", identity[key])
                for key in ("native_commit", "product_commit"))
            or not all(isinstance(identity.get(key), str) and re.fullmatch(r"[1-9][0-9]*", identity[key])
                       for key in ("native_run_id", "native_run_attempt"))):
        raise ValueError("packaged native product identity is incomplete")
    if (manifest.get("target") != "native_module_linux"
            or identity.get("native_commit") != manifest.get("commit")
            or identity.get("native_run_id") != manifest.get("github_run_id")
            or identity.get("native_run_attempt") != manifest.get("github_run_attempt")):
        raise ValueError("packaged native manifest and product identity disagree")
    if report.get("ok") is not True or report.get("frozen") is not True:
        raise ValueError("packaged native probe did not pass as a compiled executable")
    if Path(report.get("executable", "")).resolve() != binary:
        raise ValueError("native probe came from another executable")
    prefix = "release/linux/native_module/"
    files = manifest.get("files", {})
    module = native / "_srpss_native_core.abi3.so"
    if prefix + module.name not in files:
        raise ValueError("native manifest does not identify the module")
    for name, entry in files.items():
        if not name.startswith(prefix):
            continue  # Build logs are provenance, not shipped runtime files.
        relative = Path(name.removeprefix(prefix))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("unsafe native payload manifest path")
        path = native / relative
        if (path.stat().st_size != entry["bytes"]
                or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]):
            raise ValueError(f"packaged native bytes differ: {relative}")
    if (Path(report.get("module_path", "")).resolve() != module.resolve()
            or report.get("module_sha256") != files[prefix + module.name]["sha256"]):
        raise ValueError("native probe loaded another module")
    runtime = report.get("runtime_info") or {}
    for actual, expected in (("abi", "native_abi"), ("qt_compiled", "qt_version"),
                             ("qt_runtime", "qt_runtime"), ("py_limited_api", "py_limited_api")):
        if runtime.get(actual) != manifest.get(expected) or expected not in manifest:
            raise ValueError(f"packaged native {actual} differs from admitted artifact")
    if runtime.get("platform") != "linux" or runtime.get("with_quick") is not True:
        raise ValueError("packaged native platform/Quick contract is absent")
    loaded = runtime.get("loaded_modules") or {}
    for component in ("Core", "Gui", "Qml", "Quick"):
        name = f"libQt6{component}.so.6"
        if Path(loaded.get(name) or "").resolve() != (binary.parent / name).resolve():
            raise ValueError(f"packaged native Qt origin differs: {name}")
    return {**identity, "module_sha256": report["module_sha256"],
            "abi": runtime["abi"], "qt": runtime["qt_runtime"]}


def _probe(launch: Path, arguments: list[str], report_path: Path, env: dict | None) -> dict:
    report_path.unlink(missing_ok=True)  # A failed child must never accept an older receipt.
    result = subprocess.run([str(launch), arguments[0], str(report_path), *arguments[1:]], env=env, capture_output=True, timeout=45)
    report_path.with_suffix(".stdout.txt").write_bytes(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError(f"packaged {arguments[0]} exited {result.returncode}; see {report_path}")
    return json.loads(report_path.read_text(encoding="utf-8"))


def run_probe(binary: Path, report_path: Path, *, env: dict | None = None,
              launch_path: Path | None = None) -> dict:
    """Both probes of a finished product; the sounds' report lies beside the native core's."""
    report_path, launch = report_path.resolve(), (launch_path or binary).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    identity = validate_probe(binary, _probe(launch, ["--native-core-probe", "--platform", "offscreen"], report_path, env))
    sounds = report_path.with_name(f"{report_path.stem}_sounds.json")
    return {**identity, **validate_sound_probe(binary, _probe(launch, ["--app-sound-probe"], sounds, env), identity["product_commit"])}
