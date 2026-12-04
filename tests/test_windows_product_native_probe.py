"""Actual-product probe orchestration with bounded fake processes, no GUI/build."""
import json
from pathlib import Path

import pytest

from tools.github_remote_build import TARGETS, sha256_file
from tools.windows_product_native_probe import prove

SIBLING = "release/native_module"
BUILD_COPY = "rendering/native/_srpss_native_core.pyd"


def _evidence(module_hash: str, runtime: Path, *, module_path: Path | None = None, **overrides) -> dict:
    """What the product's own ``--native-core-probe`` writes: its runtime root and where it loaded the core from."""
    evidence = {"ok": True, "frozen": True, "module_sha256": module_hash, "runtime_root": str(runtime),
                "module_path": str(module_path or runtime / "rendering/native/_srpss_native_core.pyd"),
                "checks": {"load": "ok", "module inside the build": True}}
    evidence.update(overrides)
    return evidence


def _tree(tmp_path: Path, target: str = "screensaver", *, build_copy: bool = True) -> Path:
    module = tmp_path / SIBLING / "_srpss_native_core.pyd"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"native")
    (module.parent / "remote_build_manifest.json").write_text("{}", encoding="utf-8")
    if build_copy:
        (tmp_path / BUILD_COPY).parent.mkdir(parents=True)
        (tmp_path / BUILD_COPY).write_bytes(b"native")
    definition = TARGETS[target]
    for relative in (definition.primary, *definition.companions):
        artifact = tmp_path / "release" / relative
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(b"product")
    if target == "dashboard":
        packaged = tmp_path / "release/dashboard/rendering/native/_srpss_native_core.pyd"
        packaged.parent.mkdir(parents=True)
        packaged.write_bytes(module.read_bytes())
    return module


@pytest.mark.parametrize("target", ["dashboard", "screensaver"])
def test_actual_products_are_invoked_and_bound_to_native_and_artifact_bytes(tmp_path, target):
    module = _tree(tmp_path, target)
    definition = TARGETS[target]
    invoked = []

    expected_hash = sha256_file(module)

    def run_with_hash(command, **kwargs):
        assert command[1] == "--native-core-probe"
        assert command[-2:] == ["--platform", "offscreen"]
        assert kwargs == {"check": True, "timeout": 120}
        invoked.append(Path(command[0]))
        Path(command[2]).write_text(json.dumps(_evidence(expected_hash, tmp_path / "extracted")))

    result = prove(tmp_path, target, tmp_path / "logs/report.json", runner=run_with_hash)
    assert invoked == [tmp_path / "release" / name for name in (definition.primary, *definition.companions)]
    assert len(result["products"]) == len(invoked)
    assert result["module_sha256"] == expected_hash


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


def test_the_product_is_probed_while_the_staging_tree_and_build_copy_are_out_of_sight_then_restored(tmp_path):
    # Box 2: a probe that only passes because the product can see ``release/native_module`` (or the ignored
    # build-tree copy) is not proof of the product's own payload. The probe step hides both for the launches.
    module = _tree(tmp_path)
    expected_hash = sha256_file(module)
    seen = []

    def run(command, **kwargs):
        seen.append((( tmp_path / SIBLING).exists(), (tmp_path / BUILD_COPY).exists()))
        Path(command[2]).write_text(json.dumps(_evidence(expected_hash, tmp_path / "extracted")))

    result = prove(tmp_path, "screensaver", tmp_path / "logs/report.json", runner=run)
    assert seen and set(seen) == {(False, False)}
    assert module.read_bytes() == b"native" and (tmp_path / BUILD_COPY).read_bytes() == b"native"
    assert (tmp_path / SIBLING / "remote_build_manifest.json").is_file()
    assert result["isolation"]["hidden"] == [SIBLING, BUILD_COPY]
    assert not list(tmp_path.rglob("*probe_hidden*"))


def test_a_product_that_needs_the_sibling_tree_fails_and_the_tree_is_restored(tmp_path):
    module = _tree(tmp_path)
    expected_hash = sha256_file(module)

    def run(command, **kwargs):                       # a product that loads its core by walking to the staging tree
        sibling = tmp_path / SIBLING / "_srpss_native_core.pyd"
        if not sibling.is_file():
            raise RuntimeError("native core not found")
        Path(command[2]).write_text(json.dumps(_evidence(expected_hash, tmp_path / "x", module_path=sibling)))

    with pytest.raises(RuntimeError, match="not found"):
        prove(tmp_path, "screensaver", tmp_path / "logs/report.json", runner=run)
    assert module.read_bytes() == b"native" and (tmp_path / BUILD_COPY).read_bytes() == b"native"
    assert not list(tmp_path.rglob("*probe_hidden*"))


@pytest.mark.parametrize("where", ["staging_tree", "outside_runtime_root", "no_provenance"])
def test_a_probe_that_loaded_from_anywhere_but_its_own_payload_is_refused(tmp_path, where):
    module = _tree(tmp_path)
    expected_hash = sha256_file(module)
    runtime = tmp_path / "extracted"
    if where == "staging_tree":
        evidence = _evidence(expected_hash, tmp_path / "release", module_path=tmp_path / SIBLING / module.name)
    elif where == "outside_runtime_root":
        evidence = _evidence(expected_hash, runtime, module_path=tmp_path / "elsewhere" / module.name)
    else:
        evidence = _evidence(expected_hash, runtime)
        del evidence["runtime_root"]

    def run(command, **kwargs):
        Path(command[2]).write_text(json.dumps(evidence))

    with pytest.raises(ValueError, match="own payload"):
        prove(tmp_path, "screensaver", tmp_path / "logs/report.json", runner=run)
    assert module.read_bytes() == b"native"


def test_a_hidden_tree_left_by_a_killed_probe_is_never_overwritten_or_ignored(tmp_path):
    _tree(tmp_path)
    left_over = tmp_path / "release/.native_module.probe_hidden"
    left_over.mkdir()
    (left_over / "_srpss_native_core.pyd").write_bytes(b"the operator's real sibling")

    def run(command, **kwargs):
        raise AssertionError("no product may run while a previous probe's hidden tree exists")

    with pytest.raises(ValueError, match="probe_hidden"):
        prove(tmp_path, "screensaver", tmp_path / "logs/report.json", runner=run)
    assert (left_over / "_srpss_native_core.pyd").read_bytes() == b"the operator's real sibling"
