"""Prove through the actual Windows product artifacts that each carries its native modules, without showing windows and
without a sound: the native core, and the module that plays the app's own sounds (``github_remote_build.CARRIED``).

The expected bytes are those of the staged modules below ``release/``, read first. The product is then launched with
their staging trees and the ignored build-tree copies hidden, so a probe that passes can only have loaded its module from
the product's own payload; all are restored before this tool returns or raises, and the report records what was hidden and
where each product loaded its modules from.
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
from tools.github_remote_build import CARRIED, TARGETS, loaded_from_own_payload, sha256_file

HIDDEN_SUFFIX = ".probe_hidden"


def _hidden_name(path: Path) -> Path:
    return path.with_name("." + path.name + HIDDEN_SUFFIX)


@contextlib.contextmanager
def _out_of_sight(root: Path):
    """Move the staging trees and the build-tree copies aside for the product launches; always move them back."""
    candidates = [root / path for one in CARRIED for path in (f"release/{one.folder}", one.packaged)]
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
    modules = {one: sha256_file(root / "release" / one.module) for one in CARRIED}
    products = []
    report.parent.mkdir(parents=True, exist_ok=True)
    artifacts = [artifact] if artifact is not None else [root / "release" / relative for relative in (definition.primary, *definition.companions)]
    hashes = {executable: sha256_file(executable) for executable in artifacts}
    details = {}
    for executable in artifacts:
        for one in CARRIED:
            detail = report.with_name(f"{report.stem}_{executable.stem}_{one.field}.json")
            if detail.exists():
                raise ValueError(f"refusing stale product probe report: {detail}")
            details[executable, one] = detail
    with _out_of_sight(root) as hidden:
        for (executable, one), detail in details.items():
            screenless = ["--platform", "offscreen"] if one.field == "probe" else []    # the other one has no Qt at all
            runner([str(executable), one.probe, str(detail), *screenless], check=True, timeout=120)
    for executable in artifacts:
        probes = {}
        for one, module_hash in modules.items():
            probes[one.field] = probe = json.loads(details[executable, one].read_text(encoding="utf-8"))
            if (probe.get("ok") is not True or probe.get("frozen") is not True
                    or probe.get("module_sha256") != module_hash):
                raise ValueError(f"{executable} did not load its required packaged {one.module}: {probe}")
            if not loaded_from_own_payload(probe, (root / "release" / one.folder, root / one.packaged)):
                raise ValueError(f"{executable} did not load {one.module} from its own payload "
                                 f"(runtime_root={probe.get('runtime_root')!r}, module_path={probe.get('module_path')!r})")
            if sha256_file(executable) != hashes[executable] or sha256_file(root / "release" / one.module) != module_hash:
                raise ValueError("product/native bytes changed during actual-product probing")
            if target == "dashboard" and sha256_file(executable.parent / one.packaged) != module_hash:
                raise ValueError(f"Dashboard packaged bytes differ from the validated {one.module}")
        products.append({"artifact": executable.relative_to(root).as_posix(), "artifact_sha256": hashes[executable], **probes})
    result = {"ok": True, "frozen": True, "modules": {one.module: module_hash for one, module_hash in modules.items()},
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
