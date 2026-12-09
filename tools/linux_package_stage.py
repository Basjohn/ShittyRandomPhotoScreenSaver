"""Stage an already compiled/probed Linux payload; no DEB or AppImage acceptance."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.linux_build import PROFILES, install_script, package_runtime_paths
from tools.linux_payload_inventory import inventory
from tools.linux_product_proof import run_probe


def file_inventory(root: Path) -> dict:
    """Every regular file, directory and internal relative link, without following links twice."""
    root = root.resolve(strict=True)
    entries = {}

    def walk(directory: Path) -> None:
        for path in sorted(directory.iterdir()):
            relative = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            if path.is_symlink():
                target = os.readlink(path)
                if (PurePosixPath(target).is_absolute() or PureWindowsPath(target).drive
                        or not path.resolve(strict=True).is_relative_to(root)):
                    raise ValueError(f"escaping or absolute payload link: {relative} -> {target}")
                entries[relative] = {"type": "symlink", "target": target}
            elif path.is_junction():
                raise ValueError(f"unsupported directory junction: {relative}")
            elif stat.S_ISDIR(mode):
                entries[relative] = {"type": "directory", "mode": stat.S_IMODE(mode)}
                walk(path)
            elif stat.S_ISREG(mode):
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                entries[relative] = {"type": "file", "bytes": path.stat().st_size,
                                     "sha256": digest.hexdigest(), "mode": stat.S_IMODE(mode)}
            else:
                raise ValueError(f"unsupported payload entry: {relative}")
    walk(root)
    return entries


def _write(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    if executable:
        path.chmod(0o755)


def _launcher(binary: str) -> str:
    return f'''#!/usr/bin/env bash
set -euo pipefail
SELF="$(readlink -f -- "${{BASH_SOURCE[0]}}")"
HERE="$(cd -- "$(dirname -- "$SELF")" && pwd -P)"
"$HERE/../lib/{binary}/deploy.sh" --seed-missing-data
if (( $# == 0 )); then set -- /s; fi
exec "$HERE/../lib/{binary}/payload/{binary}" "$@"
'''


def _desktop(profile: str, binary: str, *, settings: bool = False) -> str:
    label = f"SRPSS {profile.title()}" + (" Settings" if settings else "")
    return (f"[Desktop Entry]\nType=Application\nName={label}\n"
            f"Exec={binary} {'/c' if settings else '/s'}\nIcon={binary}\n"
            "Categories=Graphics;Settings;\nTerminal=false\n")


def _deb_copyright(notices: str, licence: Path) -> str:
    return ("ShittyRandomPhotoScreenSaver (SRPSS)\n"
            "Source: https://github.com/Basjohn/ShittyRandomPhotoScreenSaver\n\n"
            f"SRPSS itself is MIT-licensed:\n\n{licence.read_text(encoding='utf-8').rstrip()}\n\n"
            "This package also contains third-party software (Python, Qt for Python, FFmpeg and others).\n"
            f"Their licences and notices are in {notices}/ (start with README.txt).\n")


def _publish(source: Path, destination: Path) -> None:
    """Atomic no-replace directory publication, including an existing empty directory."""
    if os.name == "nt":
        os.rename(source, destination)  # Windows refuses an existing destination.
        return
    if sys.platform != "linux":
        raise OSError("atomic no-replace staging requires Windows or Linux renameat2")
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise OSError("renameat2 is required for atomic no-replace staging")
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def stage(payload: Path, profile: str, layout: str, output: Path, *,
          readelf: str = "readelf", validator=run_probe, inventory_reader=inventory) -> dict:
    if profile not in PROFILES or layout not in ("deb", "appdir"):
        raise ValueError("invalid profile or stage layout")
    payload = payload.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"stage destination already exists: {output}")
    output = output.resolve()
    if not payload.is_dir() or output.is_relative_to(payload):
        raise ValueError("stage output must be outside the source payload")
    _entrypoint, binary, _install_id = PROFILES[profile]
    launcher_path, deployment_path, executable_path = package_runtime_paths(profile)
    name = re.fullmatch(rf"SRPSS-([0-9][0-9A-Za-z.+_-]*)-linux-{profile}-x86_64", payload.name)
    if name is None:
        raise ValueError("payload must retain its canonical version/profile directory name")
    for relative in (binary, "install.sh", "srpss.png", "resources/tutuogg.ogg", "resources/jedimodeyall.mp3",
                     "rendering/native/_srpss_native_core.abi3.so", "rendering/native/remote_build_manifest.json",
                     "rendering/native/product_native_identity.json", "third_party_notices/README.txt",
                     "third_party_notices/SRPSS/LICENSE.txt"):
        path = payload / relative
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"required payload file missing/empty: {relative}")
    if (payload / binary).is_symlink():
        raise ValueError("canonical profile binary must be a regular file")
    for relative in ("themes", "presets/visualizer_modes"):
        if not (payload / relative).is_dir():
            raise ValueError(f"required payload directory missing: {relative}")
    before = file_inventory(payload)
    elf = inventory_reader(payload, profile, readelf=readelf)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{output.name}.stage-", dir=output.parent) as temporary:
        work = Path(temporary).resolve()
        if work.parent != output.parent or work.is_relative_to(payload):
            raise ValueError("unsafe owned staging directory")
        staged = work / "stage"
        staged.mkdir()
        proof = staged / "proof" / "native.json"
        proof.parent.mkdir()
        identity = validator(payload / binary, proof)
        destination = (staged / executable_path).parent
        destination.parent.mkdir(parents=True)
        shutil.copytree(payload, destination, symlinks=True)
        if before != file_inventory(payload) or before != file_inventory(destination):
            raise ValueError("source payload changed during validation/copy or copied bytes differ")
        _write(staged / deployment_path, install_script(profile, payload_relative="payload"), executable=True)
        _write(staged / launcher_path, _launcher(binary), executable=True)
        applications = staged / "usr" / "share" / "applications"
        for settings in (False, True):
            _write(applications / f"{binary}{'-settings' if settings else ''}.desktop",
                   _desktop(profile, binary, settings=settings))
        if layout == "deb":
            # Debian's copyright file points at the payload's notices, which the AppImage and tarball carry too.
            _write(staged / "usr" / "share" / "doc" / binary / "copyright", _deb_copyright(
                "/" + (destination / "third_party_notices").relative_to(staged).as_posix(),
                (destination / "third_party_notices" / "SRPSS" / "LICENSE.txt")))
        icon = staged / "usr" / "share" / "pixmaps" / f"{binary}.png"
        icon.parent.mkdir(parents=True)
        shutil.copy2(destination / "srpss.png", icon)
        if layout == "appdir":
            _write(staged / "AppRun", f'''#!/usr/bin/env bash
set -euo pipefail
SELF="$(readlink -f -- "${{BASH_SOURCE[0]}}")"
exec "$(dirname -- "$SELF")/usr/bin/{binary}" "$@"
''', executable=True)
            shutil.copy2(applications / f"{binary}.desktop", staged / f"{binary}.desktop")
            shutil.copy2(icon, staged / f"{binary}.png")
        runtime_entries = ["usr"] + (["AppRun", f"{binary}.desktop", f"{binary}.png"] if layout == "appdir" else [])
        receipt = {"schema_version": 1, "kind": "linux_package_stage", "layout": layout,
                   "stage_only": True, "format_acceptance": False, "profile": profile, "binary": binary,
                   "version": name.group(1), "version_source": "canonical_payload_directory_name",
                   "source_payload": str(payload), "source_payload_name": payload.name,
                   "source_identity": identity, "elf_inventory": elf, "payload_inventory": before,
                   "stage_inventory": file_inventory(staged), "inventory_excludes": ["stage_manifest.json"],
                   "runtime_entries": runtime_entries, "audit_only_entries": ["proof", "stage_manifest.json"]}
        _write(staged / "stage_manifest.json", json.dumps(receipt, indent=2) + "\n")
        _publish(staged, output)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", required=True, type=Path)
    parser.add_argument("--profile", required=True, choices=tuple(PROFILES))
    parser.add_argument("--layout", required=True, choices=("deb", "appdir"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--readelf", default="readelf", help="Explicit readelf executable or private inspection wrapper")
    args = parser.parse_args(argv)
    try:
        stage(args.payload, args.profile, args.layout, args.output, readelf=args.readelf)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Linux package staging failed: {exc}\n")
    print(f"[LINUX-STAGE] Stage only: {args.output}; not a DEB/AppImage acceptance", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
