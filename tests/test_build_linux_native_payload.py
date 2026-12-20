"""The Linux packager ships every file the native module's manifest lists (20 Dec 2026: the Linux Dashboard build
copied only the module and its shaders, so the packaged probe found DLSS's runtime missing). The artifact here is a
fake built by the test; its file names are test input, never the real runtime list."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import linux_build

PREFIX = linux_build.NATIVE_PAYLOAD_PREFIX


def _artifact(root: Path, names: list[str], *, missing: str | None = None) -> Path:
    files = {}
    for name in names:
        path = root / name
        if name != missing:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
        files[name] = {"bytes": len(name), "sha256": "x"}
    files["reports/build.log"] = {"bytes": 1, "sha256": "x"}               # provenance, never shipped
    (root / "remote_build_manifest.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    return root


NAMES = [PREFIX + "_srpss_native_core.abi3.so", PREFIX + "shaders/a.qsb", PREFIX + "libtest-runtime.so.1",
         PREFIX + "libbridge.so", PREFIX + "licences/test/LICENSE.txt"]


def test_every_listed_file_ships_beside_the_module(tmp_path):
    artifact = _artifact(tmp_path / "artifact", NAMES)
    dest = tmp_path / "dist" / "rendering" / "native"
    linux_build.stage_native_payload(artifact, dest)
    shipped = sorted(str(path.relative_to(dest)).replace("\\", "/") for path in dest.rglob("*") if path.is_file())
    assert shipped == sorted(name.removeprefix(PREFIX) for name in NAMES)


def test_a_listed_file_the_artifact_lacks_refuses(tmp_path):
    artifact = _artifact(tmp_path / "artifact", NAMES, missing=PREFIX + "libtest-runtime.so.1")
    with pytest.raises(SystemExit, match="libtest-runtime"):
        linux_build.stage_native_payload(artifact, tmp_path / "dest")


def test_a_manifest_without_the_module_refuses(tmp_path):
    artifact = _artifact(tmp_path / "artifact", [PREFIX + "libtest-runtime.so.1"])
    with pytest.raises(SystemExit, match="extension module"):
        linux_build.stage_native_payload(artifact, tmp_path / "dest")
