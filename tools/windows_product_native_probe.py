"""Prove native import through the actual Windows product artifacts, without showing windows."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.github_remote_build import TARGETS, sha256_file


def prove(root: Path, target: str, report: Path, *, artifact: Path | None = None, runner=subprocess.run) -> dict:
    definition = TARGETS[target]
    module = root / "release/native_module/_srpss_native_core.pyd"
    module_hash = sha256_file(module)
    products = []
    report.parent.mkdir(parents=True, exist_ok=True)
    artifacts = [artifact] if artifact is not None else [root / "release" / relative for relative in (definition.primary, *definition.companions)]
    for executable in artifacts:
        before = sha256_file(executable)
        detail = report.with_name(report.stem + "_" + executable.stem + ".json")
        if detail.exists():
            raise ValueError(f"refusing stale product probe report: {detail}")
        runner([str(executable), "--native-core-probe", str(detail), "--platform", "offscreen"],
               check=True, timeout=120)
        probe = json.loads(detail.read_text(encoding="utf-8"))
        if (probe.get("ok") is not True or probe.get("frozen") is not True
                or probe.get("module_sha256") != module_hash):
            raise ValueError(f"{executable} did not load its required packaged native module: {probe}")
        if sha256_file(executable) != before or sha256_file(module) != module_hash:
            raise ValueError("product/native bytes changed during actual-product probing")
        if target == "dashboard":
            packaged = executable.parent / "rendering/native/_srpss_native_core.pyd"
            if sha256_file(packaged) != module_hash:
                raise ValueError("Dashboard packaged native bytes differ from the validated module")
        products.append({"artifact": executable.relative_to(root).as_posix(), "artifact_sha256": before, "probe": probe})
    result = {"ok": True, "frozen": True, "module_sha256": module_hash, "products": products}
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
