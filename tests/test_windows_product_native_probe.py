"""Actual-product probe orchestration with bounded fake processes, no GUI/build."""
import json
from pathlib import Path

import pytest

from tools.github_remote_build import TARGETS, sha256_file
from tools.windows_product_native_probe import prove


@pytest.mark.parametrize("target", ["dashboard", "screensaver"])
def test_actual_products_are_invoked_and_bound_to_native_and_artifact_bytes(tmp_path, target):
    module = tmp_path / "release/native_module/_srpss_native_core.pyd"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"native")
    definition = TARGETS[target]
    invoked = []
    for relative in (definition.primary, *definition.companions):
        artifact = tmp_path / "release" / relative
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(b"product")
    if target == "dashboard":
        packaged = tmp_path / "release/dashboard/rendering/native/_srpss_native_core.pyd"
        packaged.parent.mkdir(parents=True)
        packaged.write_bytes(module.read_bytes())

    def run(command, **kwargs):
        assert command[1] == "--native-core-probe"
        assert command[-2:] == ["--platform", "offscreen"]
        assert kwargs == {"check": True, "timeout": 120}
        invoked.append(Path(command[0]))
        Path(command[2]).write_text(json.dumps({"ok": True, "frozen": True, "module_sha256": sha256_file(module)}))

    result = prove(tmp_path, target, tmp_path / "logs/report.json", runner=run)
    assert invoked == [tmp_path / "release" / name for name in (definition.primary, *definition.companions)]
    assert len(result["products"]) == len(invoked)
    assert result["module_sha256"] == sha256_file(module)


@pytest.mark.parametrize("evidence", [{"ok": True, "frozen": True}, {"ok": True, "frozen": False, "module_sha256": "bad"}])
def test_independent_or_wrong_native_probe_cannot_admit_a_product(tmp_path, evidence):
    module = tmp_path / "release/native_module/_srpss_native_core.pyd"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"native")
    artifact = tmp_path / "build/product.exe"
    artifact.parent.mkdir()
    artifact.write_bytes(b"product")
    def run(command, **kwargs):
        Path(command[2]).write_text(json.dumps(evidence))
    with pytest.raises(ValueError, match="required packaged native"):
        prove(tmp_path, "screensaver", tmp_path / "logs/report.json", artifact=artifact, runner=run)
