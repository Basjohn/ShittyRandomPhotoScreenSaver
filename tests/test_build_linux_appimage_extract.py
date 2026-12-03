import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import linux_appimage_extract as tool


def setup(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    stage.mkdir()
    image = tmp_path / "image.AppImage"
    image.write_bytes(b"image")
    manifest = {"profile": "dashboard", "version": "1", "source_identity": {"commit": "a"},
                "binary": "srpss-dashboard", "runtime_entries": ["usr"],
                "stage_inventory": {"usr": {"type": "directory", "mode": 493}}}
    raw = b"stage"
    monkeypatch.setattr(tool, "_verified_stage", lambda _stage: (manifest, raw))
    receipt = {"profile": manifest["profile"], "version": "1", "source_identity": manifest["source_identity"],
               "stage_manifest_sha256": hashlib.sha256(raw).hexdigest(), "image_sha256": tool._sha(image)}
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(receipt))
    return stage, image, receipt_path, manifest


def test_extraction_verifies_runtime_and_writes_external_receipt(tmp_path, monkeypatch):
    stage, image, receipt, manifest = setup(tmp_path, monkeypatch)
    actual = {"usr": {"type": "directory", "mode": 0o700},
              ".DirIcon": {"type": "symlink", "target": "srpss-dashboard.png"}}
    monkeypatch.setattr(tool, "file_inventory", lambda _root: dict(actual))
    def run(_command, *, cwd, **_kwargs):
        (Path(cwd) / "squashfs-root").mkdir()
        return SimpleNamespace(returncode=0)
    output = tmp_path / "extracted"
    result = tool.extract(image, stage, receipt, output, runner=run)
    assert output.is_dir() and "FUSE" in result["limitation"]
    assert result["directory_mode_normalization_count"] == 1
    assert result["directory_mode_normalizations"][0]["stage_mode"] == 0o755
    assert (tmp_path / "extracted.extract.log").exists()
    assert json.loads((tmp_path / "extracted.json").read_text())["image_sha256"] == tool._sha(image)
    with pytest.raises(FileExistsError):
        tool.extract(image, stage, receipt, output, runner=run)


@pytest.mark.parametrize("change", ["binding", "extra", "icon", "unsafe_directory", "file"])
def test_extraction_refuses_mismatch(tmp_path, monkeypatch, change):
    stage, image, receipt, manifest = setup(tmp_path, monkeypatch)
    actual = {**manifest["stage_inventory"], ".DirIcon": {"type": "symlink", "target": "srpss-dashboard.png"}}
    if change == "binding":
        image.write_bytes(b"different")
    elif change == "extra":
        actual["proof"] = {"type": "directory", "mode": 493}
    elif change == "icon":
        actual[".DirIcon"]["target"] = "other.png"
    elif change == "unsafe_directory":
        actual["usr"] = {"type": "directory", "mode": 0o777}
    else:
        manifest["stage_inventory"]["usr/file"] = {"type": "file", "mode": 0o644, "bytes": 1, "sha256": "a"}
        actual["usr/file"] = {"type": "file", "mode": 0o600, "bytes": 1, "sha256": "b"}
    monkeypatch.setattr(tool, "file_inventory", lambda _root: dict(actual))
    def run(_command, *, cwd, **_kwargs):
        (Path(cwd) / "squashfs-root").mkdir()
        return SimpleNamespace(returncode=0)
    with pytest.raises(ValueError):
        tool.extract(image, stage, receipt, tmp_path / "extracted", runner=run)
    assert not (tmp_path / "extracted").exists()
