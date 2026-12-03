"""Audit linked DEB dependencies of an immutable common stage; never build a package.

Run on the target Debian baseline, with its installed library symbols/shlibs
metadata. All retained ELF files are analyzed, including dynamically loaded
plugins. Runtime feature tools and installed loader origins remain separate gates.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rendering.native.elf_check import parse_elf
from tools.linux_build import PROFILES, package_runtime_paths
from tools.linux_native_inventory import facts_record
from tools.linux_package_stage import file_inventory


def _verified_stage(stage: Path) -> tuple[dict, bytes, Path, list[dict]]:
    manifest_bytes = (stage / "stage_manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    profile = manifest.get("profile")
    if (manifest.get("kind") != "linux_package_stage" or manifest.get("schema_version") != 1
            or manifest.get("layout") != "deb" or profile not in PROFILES
            or manifest.get("binary") != PROFILES[profile][1]):
        raise ValueError("expected a canonical DEB-layout stage manifest")
    actual = file_inventory(stage)
    actual.pop("stage_manifest.json")
    if actual != manifest.get("stage_inventory"):
        raise ValueError("stage bytes/links differ from stage manifest")
    payload = (stage / package_runtime_paths(profile)[2]).parent
    if file_inventory(payload) != manifest.get("payload_inventory"):
        raise ValueError("staged payload differs from validated source inventory")
    recorded = manifest.get("elf_inventory", {})
    if recorded.get("profile") != profile or recorded.get("schema_version") != 1:
        raise ValueError("missing matching ELF inventory")
    files = recorded.get("files", [])
    by_path = {item["path"]: item for item in files}
    if len(by_path) != len(files) or not files:
        raise ValueError("empty or duplicate ELF inventory")
    if any(name not in by_path for name in (PROFILES[profile][1], "rendering/native/_srpss_native_core.abi3.so")):
        raise ValueError("required profile executable or native module missing from ELF inventory")
    found = set()

    def paths(directory, ancestors=frozenset()):
        resolved = directory.resolve(strict=True)
        if resolved in ancestors or not resolved.is_relative_to(payload):
            raise ValueError(f"cyclic or escaping ELF directory: {directory}")
        for path in sorted(directory.iterdir()):
            if path.is_dir():
                yield from paths(path, ancestors | {resolved})
            else:
                yield path

    for path in paths(payload):
        relative = path.relative_to(payload).as_posix()
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        found.add(relative)
        record = by_path.get(relative)
        data = path.read_bytes()
        facts = facts_record(parse_elf(data))
        if (record is None or record.get("sha256") != hashlib.sha256(data).hexdigest()
                or any(record.get(key) != value for key, value in facts.items())):
            raise ValueError(f"ELF bytes/facts differ from inventory: {relative}")
    if found != set(by_path):
        raise ValueError("ELF inventory does not describe exactly the retained ELF files")
    return manifest, manifest_bytes, payload, files


def _private_inputs(payload: Path, files: list[dict], package: str) -> tuple[str, list[str], dict, list[dict]]:
    providers = {}
    warnings = []
    for entry in files:
        path = payload / entry["path"]
        for field in ("rpath", "runpath"):
            for search in (entry.get(field) or "").split(":"):
                if not search and not entry.get(field):
                    continue
                suffix = re.fullmatch(r"(?:\$ORIGIN|\$\{ORIGIN\})(/[^$]*)?", search)
                if suffix is None:
                    raise ValueError(f"unconfined {field}: {entry['path']}: {search}")
                candidate = path.parent / (suffix[1] or "").lstrip("/")
                resolved = candidate.resolve()
                if not resolved.is_relative_to(payload):
                    # dpkg searches ELF RPATH before -l. Absent wheel-layout
                    # leftovers cannot supply a competing provider; an existing
                    # outside directory or unknown expansion cannot be excused.
                    try:
                        candidate.lstat()
                    except FileNotFoundError:
                        warnings.append({"path": entry["path"], "field": field, "value": search,
                                         "resolved_directory": str(resolved),
                                         "reason": "external ORIGIN directory absent; metadata is not proof of an external load"})
                    else:
                        raise ValueError(f"existing external {field} directory: {entry['path']}: {search}")
        soname = entry.get("soname")
        if soname:
            if not re.fullmatch(r"[A-Za-z0-9_.+\-]+", soname):
                raise ValueError(f"unsafe bundled SONAME: {soname!r}")
            if soname in providers and providers[soname]["sha256"] != entry["sha256"]:
                raise ValueError(f"ambiguous bundled SONAME: {soname}")
            providers[soname] = entry
    names = {Path(item["path"]).name for item in files} | providers.keys()
    # -l resolves actual filenames, not just DT_SONAME declarations. A local
    # shlibs override must never suppress a host provider chosen because the
    # supposed bundled provider has no matching on-disk loader name.
    for soname, provider in providers.items():
        matches = [item for item in files if Path(item["path"]).name == soname]
        if not matches or any(item["sha256"] != provider["sha256"] for item in matches):
            raise ValueError(f"bundled SONAME lacks an unambiguous matching loader filename: {soname}")
    # Some portable consumers request a loader alias different from the
    # provider's DT_SONAME (Qt FFmpeg libbz2.so.1 vs Ubuntu's libbz2.so.1.0).
    # Attribute only a real, needed, bundled filename with identical ELF bytes;
    # never create an alias from a host package or SONAME spelling alone.
    for alias in sorted({name for entry in files for name in entry["needed"]} - providers.keys()):
        matches = [item for item in files if Path(item["path"]).name == alias]
        if not matches:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.+\-]+", alias):
            raise ValueError(f"unsafe bundled loader alias: {alias!r}")
        declared = {item.get("soname") for item in matches}
        if declared == {None}:
            continue  # Ordinary extension/plugin filenames have no public ABI metadata.
        if len(declared) != 1:
            raise ValueError(f"ambiguous bundled loader alias: {alias}")
        canonical = providers.get(next(iter(declared)))
        if canonical is None or any(item["sha256"] != canonical["sha256"] for item in matches):
            raise ValueError(f"bundled loader alias differs from canonical provider: {alias}")
        providers[alias] = matches[0]
    missing_qt = sorted({name for item in files for name in item["needed"]
                         if name.startswith("libQt6") and name not in names})
    if missing_qt:
        raise ValueError(f"unresolved private Qt SONAMEs: {', '.join(missing_qt)}")
    lines = []
    for soname in sorted(providers):
        standard = re.fullmatch(r"(.+)\.so\.([A-Za-z0-9_.+\-]+)", soname)
        alternate = re.fullmatch(r"(.+)-([0-9][A-Za-z0-9_.+\-]*)\.so", soname)
        if standard or alternate:
            match = standard or alternate
            lines.append(f"{match[1]} {match[2]} {package}")
        elif not soname.endswith(".so"):
            raise ValueError(f"unsupported bundled shlibs SONAME format: {soname}")
    directories = sorted({str((payload / item["path"]).parent) for item in files})
    return "\n".join(lines) + ("\n" if lines else ""), directories, providers, warnings


def parse_depends(stdout: str) -> str:
    """Validate dpkg-shlibdeps substitution output and return its linked dependencies."""
    if not isinstance(stdout, str):
        raise ValueError("missing dpkg-shlibdeps substitution output")
    lines = stdout.strip().splitlines()
    if len(lines) != 1 or not lines[0].startswith("shlibs:Depends="):
        raise ValueError(f"unexpected dpkg-shlibdeps substitution output: {stdout!r}")
    depends = lines[0].split("=", 1)[1].strip()
    if not depends:
        raise ValueError("empty linked Depends for the compiled SRPSS payload")
    if re.search(r"(?:^|[,|])\s*(?:libqt6|qt6-)", depends, re.IGNORECASE):
        raise ValueError(f"unexpected host Qt dependency: {depends}")
    return depends


def dependencies(stage: Path, output: Path, *, dpkg_shlibdeps: str = "dpkg-shlibdeps",
                 runner=subprocess.run) -> dict:
    stage = stage.resolve(strict=True)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"dependency receipt already exists: {output}")
    output = output.resolve()
    failure_output = output.with_name(output.name + ".failure.json")
    if failure_output.exists() or failure_output.is_symlink():
        raise FileExistsError(f"dependency failure receipt already exists: {failure_output}")
    if output.is_relative_to(stage):
        raise ValueError("dependency receipt must be outside the immutable stage")
    manifest, manifest_bytes, payload, files = _verified_stage(stage)
    package = PROFILES[manifest["profile"]][1]
    local_shlibs, directories, providers, warnings = _private_inputs(payload, files, package)
    for warning in warnings:
        print(f"[LINUX-DEB] WARNING {warning['path']} {warning['field']}={warning['value']}: {warning['reason']}",
              file=sys.stderr, flush=True)
    version = runner([dpkg_shlibdeps, "--version"], check=True, capture_output=True,
                     text=True, timeout=30)
    with tempfile.TemporaryDirectory(prefix="srpss-deb-dependencies-") as temporary:
        work = Path(temporary)
        (work / "debian").mkdir()
        # Analysis context only. No package is created and no Debian version is invented.
        (work / "debian/control").write_text(
            f"Source: {package}\nSection: graphics\nPriority: optional\n"
            f"Maintainer: SRPSS dependency audit <noreply@example.invalid>\n\n"
            f"Package: {package}\nArchitecture: amd64\nDescription: SRPSS dependency analysis context\n",
            encoding="utf-8")
        local = work / "debian/shlibs.local"
        local.write_text(local_shlibs, encoding="utf-8")
        substitution = work / "substvars"
        command = [dpkg_shlibdeps, f"-O{substitution}", "-v", f"-L{local}", f"-x{package}"]
        command.extend(f"-l{directory}" for directory in directories)
        command.extend(f"-e{payload / item['path']}" for item in files)
        try:
            result = runner(command, cwd=work, check=True, capture_output=True, text=True, timeout=120)
        except subprocess.CalledProcessError as exc:
            failure = {"schema_version": 1, "kind": "linux_deb_dependency_failure", "profile": manifest["profile"],
                       "source_identity": manifest["source_identity"],
                       "stage_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                       "command": command, "returncode": exc.returncode,
                       "stdout": exc.stdout or "", "stderr": exc.stderr or ""}
            failure_output.parent.mkdir(parents=True, exist_ok=True)
            with failure_output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(failure, indent=2) + "\n")
            tail = "\n".join((exc.stderr or "").splitlines()[-20:])[-4000:]
            raise RuntimeError(f"dpkg-shlibdeps refused dependency closure (exit {exc.returncode}); "
                               f"full diagnostics: {failure_output}\n{tail}") from None
        substitution_output = substitution.read_text(encoding="utf-8")
    depends = parse_depends(substitution_output)
    after, after_bytes, _, after_files = _verified_stage(stage)
    if after_bytes != manifest_bytes or after != manifest:
        raise ValueError("stage changed during dependency analysis")
    if _private_inputs(payload, after_files, package)[3] != warnings:
        raise ValueError("external RPATH context changed during dependency analysis")
    receipt = {"schema_version": 1, "kind": "linux_deb_linked_dependencies", "profile": manifest["profile"],
               "package": package, "stage_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
               "source_identity": manifest["source_identity"], "version": manifest["version"],
               "depends": depends, "dpkg_shlibdeps_version": version.stdout.strip(),
               "command": command, "stdout": result.stdout, "stderr": result.stderr,
               "substitution_output": substitution_output,
               "warnings": warnings,
               "local_shlibs": local_shlibs,
               "bundled_sonames": {name: {"path": item["path"], "sha256": item["sha256"],
                                          "declared_soname": item.get("soname")}
                                   for name, item in sorted(providers.items())},
               "elf_files": [{"path": item["path"], "sha256": item["sha256"]} for item in files],
               "format_acceptance": False,
               "limitations": ["Linked dependencies only; runtime dlopen/features and loader origins require separate proof.",
                               "dpkg searches ELF RPATH before -l; absent external ORIGIN paths are warnings, not loader proof.",
                               "Target Debian installed symbols/shlibs metadata determines versioned host dependencies."]}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dpkg-shlibdeps", default="dpkg-shlibdeps", help="Explicit target Debian analysis tool")
    args = parser.parse_args(argv)
    try:
        dependencies(args.stage, args.output, dpkg_shlibdeps=args.dpkg_shlibdeps)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"DEB dependency audit failed: {exc}\n")
    print(f"[LINUX-DEB] Linked-dependency receipt: {args.output}; not package acceptance", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
