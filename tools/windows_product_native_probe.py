"""Prove native import through the actual Windows product artifacts, without showing windows.

The expected native bytes are the staged ``release/native_module`` core, read first. The product is then launched with
that staging tree and the ignored build-tree copy (``rendering/native/_srpss_native_core.pyd``) hidden, so a probe that
passes can only have loaded the core from the product's own payload; both are restored before this tool returns or
raises, and the report records what was hidden and where each product loaded its core from.
"""
from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.github_remote_build import TARGETS, loaded_from_own_payload, sha256_file

SIBLING = "release/native_module"
BUILD_COPY = "rendering/native/_srpss_native_core.pyd"
HIDDEN_SUFFIX = ".probe_hidden"


def _hidden_name(path: Path) -> Path:
    return path.with_name("." + path.name + HIDDEN_SUFFIX)


@contextlib.contextmanager
def _out_of_sight(root: Path):
    """Move the staging tree and the build-tree copy aside for the product launches; always move them back."""
    candidates = [root / SIBLING, root / BUILD_COPY]
    for path in candidates:
        if _hidden_name(path).exists():
            raise ValueError(f"a previous probe left {_hidden_name(path)}; restore or remove it deliberately first")
    moved: list[tuple[Path, Path]] = []
    try:
        for path in candidates:
            if path.exists():
                moved.append((path, _hidden_name(path)))
                path.rename(moved[-1][1])
        yield [path.relative_to(root).as_posix() for path, _hidden in moved]
    finally:
        problems = []
        for path, hidden in reversed(moved):
            try:
                hidden.rename(path)
            except OSError as exc:
                problems.append(f"{hidden} -> {path}: {exc}")
        if problems:
            raise ValueError("could not restore the hidden native files: " + "; ".join(problems))


def prove(root: Path, target: str, report: Path, *, artifact: Path | None = None, runner=subprocess.run) -> dict:
    definition = TARGETS[target]
    module = root / SIBLING / "_srpss_native_core.pyd"
    module_hash = sha256_file(module)
    products = []
    report.parent.mkdir(parents=True, exist_ok=True)
    artifacts = [artifact] if artifact is not None else [root / "release" / relative for relative in (definition.primary, *definition.companions)]
    hashes = {executable: sha256_file(executable) for executable in artifacts}
    details = {}
    for executable in artifacts:
        detail = report.with_name(report.stem + "_" + executable.stem + ".json")
        if detail.exists():
            raise ValueError(f"refusing stale product probe report: {detail}")
        details[executable] = detail
    with _out_of_sight(root) as hidden:
        for executable in artifacts:
            runner([str(executable), "--native-core-probe", str(details[executable]), "--platform", "offscreen"],
                   check=True, timeout=120)
    for executable in artifacts:
        probe = json.loads(details[executable].read_text(encoding="utf-8"))
        if (probe.get("ok") is not True or probe.get("frozen") is not True
                or probe.get("module_sha256") != module_hash):
            raise ValueError(f"{executable} did not load its required packaged native module: {probe}")
        if not loaded_from_own_payload(probe, (root / SIBLING, root / BUILD_COPY)):
            raise ValueError(f"{executable} did not load the native core from its own payload "
                             f"(runtime_root={probe.get('runtime_root')!r}, module_path={probe.get('module_path')!r})")
        if sha256_file(executable) != hashes[executable] or sha256_file(module) != module_hash:
            raise ValueError("product/native bytes changed during actual-product probing")
        if target == "dashboard":
            packaged = executable.parent / "rendering/native/_srpss_native_core.pyd"
            if sha256_file(packaged) != module_hash:
                raise ValueError("Dashboard packaged native bytes differ from the validated module")
        products.append({"artifact": executable.relative_to(root).as_posix(), "artifact_sha256": hashes[executable],
                         "probe": probe})
    result = {"ok": True, "frozen": True, "module_sha256": module_hash,
              "isolation": {"hidden": hidden, "restored": True}, "products": products}
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--target", choices=tuple(TARGETS), required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, help="pre-publication worker artifact; otherwise probe the published product and companions")
    args = parser.parse_args()
    prove(args.root.resolve(), args.target, args.report.resolve(), artifact=args.artifact.resolve() if args.artifact else None)


if __name__ == "__main__":
    main()
