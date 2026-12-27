"""Assemble a DEB from a verified common stage and its linked-dependency receipt."""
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

from tools.linux_build import BINARY, PRODUCT
from tools.linux_deb_dependencies import _verified_stage, parse_depends
from tools.linux_package_stage import file_inventory

# Linux monitor capture uses parec and pactl; Pulse volume controls use pactl. The app's own sounds go to the sound server
# through libpulse, which their module opens by name when the first one is played: no linked library tells of it.
REQUIRED_RUNTIME_PACKAGES = ("pulseaudio-utils", "libpulse0")


def package(stage: Path, receipt_path: Path, output: Path, *, maintainer: str,
            runner=subprocess.run) -> None:
    stage = stage.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"output already exists: {output}")
    if output.resolve().is_relative_to(stage):
        raise ValueError("output must be outside stage")
    if not maintainer.strip() or re.search(r"[\r\n\x00]", maintainer):
        raise ValueError("maintainer must be a nonempty single line")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    manifest, manifest_bytes, _payload, files = _verified_stage(stage)
    expected = {"kind": "linux_deb_linked_dependencies", "schema_version": 1, "profile": PRODUCT,
                "package": BINARY, "version": manifest["version"],
                "source_identity": manifest["source_identity"],
                "stage_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                "elf_files": [{"path": item["path"], "sha256": item["sha256"]} for item in files]}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("dependency receipt does not match the verified stage")
    depends = receipt.get("depends")
    if depends != parse_depends(receipt.get("substitution_output")):
        raise ValueError("dependency receipt Depends differs from substitution output")
    linked_names = {match.group(1).lower() for clause in depends.split(",") if "|" not in clause
                    if (match := re.match(r"\s*([a-z0-9][a-z0-9+.-]*)(?::[a-z0-9-]+)?(?:\s|\(|$)", clause, re.I))}
    runtime_depends = ", ".join((depends, *(name for name in REQUIRED_RUNTIME_PACKAGES if name not in linked_names)))
    if manifest.get("runtime_entries") != ["usr"] or manifest.get("audit_only_entries") != ["proof", "stage_manifest.json"]:
        raise ValueError("unexpected DEB runtime entries")
    runner(["dpkg", "--validate-version", manifest["version"]], check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".srpss-deb-", dir=output.parent) as temp:
        root = Path(temp) / "root"
        root.mkdir()
        for entry in manifest["runtime_entries"]:
            shutil.copytree(stage / entry, root / entry, symlinks=True)
            if file_inventory(root / entry) != file_inventory(stage / entry):
                raise ValueError("copied runtime differs from stage")
        after, after_bytes, _, _ = _verified_stage(stage)
        if after != manifest or after_bytes != manifest_bytes:
            raise ValueError("stage changed during copy")
        control = root / "DEBIAN"
        control.mkdir()
        inventory = file_inventory(root / "usr")
        size = (sum(item["bytes"] for item in inventory.values() if item.get("type") == "file") + 1023) // 1024
        (control / "control").write_text(
            f"Package: {expected['package']}\nVersion: {manifest['version']}\nArchitecture: amd64\n"
            f"Maintainer: {maintainer.strip()}\nInstalled-Size: {size}\nDepends: {runtime_depends}\n"
            f"Description: SRPSS {PRODUCT}\n", encoding="utf-8", newline="\n")
        checksums = []
        for path in sorted((root / "usr").rglob("*")):
            if path.is_file() and not path.is_symlink():
                digest = hashlib.md5()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                checksums.append(f"{digest.hexdigest()}  {path.relative_to(root).as_posix()}\n")
        (control / "md5sums").write_text("".join(checksums), encoding="utf-8", newline="\n")
        built = Path(temp) / "package.deb"
        runner(["dpkg-deb", "--root-owner-group", "--build", str(root), str(built)], check=True)
        if not built.is_file() or built.stat().st_size == 0:
            raise ValueError("dpkg-deb did not produce a package")
        os.link(built, output)  # atomic no-replace publication on the same filesystem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--dependencies", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--maintainer", required=True)
    args = parser.parse_args(argv)
    try:
        package(args.stage, args.dependencies, args.output, maintainer=args.maintainer)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"DEB assembly failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
