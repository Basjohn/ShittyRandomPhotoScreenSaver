"""Build an AppImage from a verified common AppDir stage and explicit pinned tools."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.linux_build import PROFILES, package_runtime_paths
from tools.linux_package_stage import file_inventory
from rendering.native.elf_check import parse_elf


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pinned(path: Path, expected: str) -> Path:
    path = path.resolve(strict=True)
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or not path.is_file() or _sha(path) != expected:
        raise ValueError(f"tool hash mismatch or invalid SHA-256: {path}")
    return path


def _verified_stage(stage: Path) -> tuple[dict, bytes]:
    raw = (stage / "stage_manifest.json").read_bytes()
    manifest = json.loads(raw)
    profile = manifest.get("profile")
    if (manifest.get("kind") != "linux_package_stage" or manifest.get("schema_version") != 1
            or manifest.get("layout") != "appdir" or profile not in PROFILES
            or manifest.get("binary") != PROFILES[profile][1]):
        raise ValueError("expected canonical AppDir stage")
    binary = PROFILES[profile][1]
    if (manifest.get("runtime_entries") != ["usr", "AppRun", f"{binary}.desktop", f"{binary}.png"]
            or manifest.get("audit_only_entries") != ["proof", "stage_manifest.json"]):
        raise ValueError("unexpected AppDir stage entries")
    inventory = file_inventory(stage)
    inventory.pop("stage_manifest.json")
    if inventory != manifest.get("stage_inventory"):
        raise ValueError("stage bytes or links differ from manifest")
    payload = (stage / package_runtime_paths(profile)[2]).parent
    if file_inventory(payload) != manifest.get("payload_inventory"):
        raise ValueError("payload differs from stage manifest")
    for relative in manifest["payload_inventory"]:
        name = Path(relative).name
        if name in ("libc.so.6", "ld-linux-x86-64.so.2") or re.match(r"^(?:libGLX_mesa|libEGL_mesa|libvulkan_(?:intel|radeon|lvp|nouveau|nvidia))\.so", name):
            raise ValueError(f"host libc or graphics driver bundled in payload: {relative}")
    for name in (binary, "rendering/native/_srpss_native_core.abi3.so"):
        parse_elf((payload / name).read_bytes())  # canonical ELF parser requires Linux x86-64
    return manifest, raw


def package(stage: Path, output: Path, *, appimagetool: Path, tool_sha256: str,
            runtime: Path, runtime_sha256: str, tool_extract_and_run: bool = False, runner=subprocess.run) -> dict:
    stage = stage.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"output already exists: {output}")
    if output.resolve().is_relative_to(stage):
        raise ValueError("output must be outside stage")
    tool = _pinned(appimagetool, tool_sha256)
    runtime = _pinned(runtime, runtime_sha256)
    manifest, raw = _verified_stage(stage)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".srpss-appimage-", dir=output.parent) as temporary:
        work = Path(temporary)
        appdir = work / "product.AppDir"
        appdir.mkdir()
        for entry in manifest["runtime_entries"]:
            source, destination = stage / entry, appdir / entry
            if source.is_dir():
                shutil.copytree(source, destination, symlinks=True)
            else:
                shutil.copy2(source, destination, follow_symlinks=False)
        expected = {key: value for key, value in manifest["stage_inventory"].items()
                    if key.split("/", 1)[0] in manifest["runtime_entries"]}
        if file_inventory(appdir) != expected:
            raise ValueError("copied runtime differs from stage")
        if _verified_stage(stage) != (manifest, raw):
            raise ValueError("stage changed during copy")
        built = work / "product.AppImage"
        command = [str(tool)]
        if tool_extract_and_run:
            command.append("--appimage-extract-and-run")
        command.extend(["--no-appstream", "--runtime-file", str(runtime),
                        "--mksquashfs-opt=-processors", "--mksquashfs-opt=2", str(appdir), str(built)])
        runner(command, check=True, stdout=sys.stderr)
        if not built.is_file() or built.stat().st_size == 0:
            raise ValueError("appimagetool did not produce an image")
        if _sha(tool) != tool_sha256 or _sha(runtime) != runtime_sha256 or _verified_stage(stage) != (manifest, raw):
            raise ValueError("tool, runtime or stage changed during build")
        built.chmod(0o755)
        os.link(built, output)
    return {"profile": manifest["profile"], "version": manifest["version"],
            "source_identity": manifest["source_identity"], "stage_manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "appimagetool_sha256": tool_sha256, "runtime_sha256": runtime_sha256, "image_sha256": _sha(output)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stage", "output", "appimagetool", "runtime"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--tool-sha256", help="override the checked-in toolchain pin")
    parser.add_argument("--runtime-sha256", help="override the checked-in toolchain pin")
    parser.add_argument("--tool-extract-and-run", action="store_true",
                        help="explicitly extract and run the pinned appimagetool AppImage")
    parser.add_argument("--receipt", type=Path, help="write an exclusive JSON receipt outside the stage")
    args = parser.parse_args(argv)
    try:
        if args.receipt is not None:
            receipt_path = args.receipt.absolute()
            if receipt_path.exists() or receipt_path.is_symlink():
                raise FileExistsError(f"receipt already exists: {receipt_path}")
            if receipt_path.resolve().is_relative_to(args.stage.resolve()):
                raise ValueError("receipt must be outside stage")
            if receipt_path.resolve() == args.output.resolve():
                raise ValueError("receipt and output must differ")
        pins = json.loads((ROOT / "tools/linux_appimage_toolchain.json").read_text(encoding="utf-8"))
        if pins.get("schema_version") != 1 or pins.get("architecture") != "x86_64":
            raise ValueError("invalid AppImage toolchain authority")
        tool_sha = args.tool_sha256 or pins["appimagetool"]["sha256"]
        runtime_sha = args.runtime_sha256 or pins["runtime"]["sha256"]
        receipt = package(args.stage, args.output, appimagetool=args.appimagetool, tool_sha256=tool_sha,
                          runtime=args.runtime, runtime_sha256=runtime_sha,
                          tool_extract_and_run=args.tool_extract_and_run)
        receipt["toolchain_pin_source"] = "explicit override" if args.tool_sha256 or args.runtime_sha256 else "checked-in sidecar"
        if args.receipt is not None:
            receipt_path.parent.mkdir(parents=True, exist_ok=True)
            with receipt_path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(receipt, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"AppImage assembly failed: {exc}\n")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
